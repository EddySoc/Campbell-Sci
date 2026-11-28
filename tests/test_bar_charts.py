from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pandas as pd
from matplotlib.figure import Figure

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from i18n import t
from logdef_editor import LogdefEditor, chart_to_line, new_chart
from viewer import CampbellViewer, LINE_COLORS, load_chart_config_file


class LogdefEditorSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        import tkinter as tk

        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "TEST.chtdef"
        charts = [new_chart(index) for index in range(5)]
        for chart, name in zip(charts, ("A", "B", "C", "D", "E")):
            chart.update(name=name, columns=["value"])
        self.path.write_text("\n".join(chart_to_line(chart, "time") for chart in charts) + "\n", encoding="utf-8")
        self.root = tk.Tk()
        self.root.withdraw()
        self.editor = LogdefEditor(self.root, ["time", "value"], "TEST", Path(self.directory.name))
        self.root.update()

    def tearDown(self) -> None:
        self.root.destroy()
        self.directory.cleanup()

    def click(self, index: int, state: int = 0) -> None:
        box = self.editor.chart_list
        x, y, width, height = box.bbox(index)
        box.event_generate("<ButtonPress-1>", x=x + width // 2, y=y + height // 2, state=state)
        box.event_generate("<ButtonRelease-1>", x=x + width // 2, y=y + height // 2, state=state)
        self.root.update()

    def test_remove_first_and_last_selects_nearest(self) -> None:
        self.editor._remove_chart()
        self.assertEqual(self.editor.name_var.get(), "B")
        self.click(3)
        self.editor._remove_chart()
        self.assertEqual(self.editor.name_var.get(), "D")

    def test_shift_removal_selects_next_and_saves(self) -> None:
        self.click(0)
        self.click(2, state=1)
        self.assertEqual(self.editor.chart_list.curselection(), (0, 1, 2))
        self.assertTrue(all(button.instate(["disabled"]) for button in self.editor.move_buttons))
        self.editor._remove_chart()
        self.assertEqual(self.editor.name_var.get(), "D")
        self.editor._save()
        lines = [line for line in self.path.read_text(encoding="utf-8").splitlines()
                 if line and not line.startswith("#")]
        self.assertEqual([line.split(";")[0] for line in lines], ["D", "E"])

    def test_control_selection_preserves_unremoved_edits(self) -> None:
        self.click(0)
        self.editor.name_var.set("A changed")
        self.editor.selected.insert("end", "other")
        self.click(2, state=1)
        self.click(0, state=4)
        self.click(3, state=4)
        self.click(2, state=4)
        self.assertEqual(self.editor.chart_list.curselection(), (1, 3))
        self.editor._remove_chart()
        self.assertEqual([chart["name"] for chart in self.editor.charts], ["A changed", "C", "E"])
        self.assertEqual(self.editor.charts[0]["columns"], ["value", "other"])
        self.assertEqual(self.editor.name_var.get(), "C")
        self.editor._save()
        lines = [line for line in self.path.read_text(encoding="utf-8").splitlines()
                 if line and not line.startswith("#")]
        self.assertEqual([line.split(";")[0] for line in lines], ["A changed", "C", "E"])
        self.assertEqual(lines[0].split(";")[2], "time,value,other")

    def test_removing_selected_chart_columns_selects_nearest_remaining(self) -> None:
        self.editor.selected.insert("end", "other", "third", "fourth")
        self.editor.selected.selection_set(0)
        self.editor.selected.selection_set(2)
        self.editor._unassign()
        self.assertEqual(self.editor.selected.get(0, "end"), ("other", "fourth"))
        self.assertEqual(self.editor.selected.curselection(), (0,))
        self.editor.selected.selection_clear(0, "end")
        self.editor.selected.selection_set(0, "end")
        self.editor._unassign()
        self.assertEqual(self.editor.selected.size(), 0)


class BarChartTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = CampbellViewer.__new__(CampbellViewer)
        self.app.header_row_count = 0
        self.data = pd.DataFrame({"time": ["2025-01-01", "2025-01-02"], "low": [-3, 2],
                                  "mean": [1, 4], "high": [5, 6]})
        self.app.pivot_columns = {}
        self.app.pivot_frames = {}
        self.app.header_row_count = 0
        self.headers = {name.upper(): name for name in self.data.columns}
        self.spec = {"type": "bar_range", "columns": ["time", "low", "mean", "high"],
                     "minimum": None, "maximum": None}

    def test_range_segments_and_mean_marker(self) -> None:
        axes = Figure().add_subplot()
        self.app._draw_special_bars(axes, self.spec, self.headers, self.data)
        self.assertEqual([(p.get_y(), p.get_height()) for p in axes.patches],
                         [(-3, 4), (2, 2), (1, 4), (4, 2)])
        self.assertEqual([p._campbell_target for p in axes.patches],
                         [(0, "low"), (1, "low"), (0, "high"), (1, "high")])
        self.assertEqual(axes.collections[0].get_offsets()[:, 1].tolist(), [1, 4])
        self.assertEqual(axes.collections[0]._campbell_column, "mean")
        zero = axes.get_lines()[0]
        self.assertEqual(list(zero.get_ydata()), [0, 0])
        self.assertGreater(zero.get_zorder(), axes.patches[0].get_zorder())
        self.assertLess(axes.get_ylim()[0], -3)

    def test_per_column_line_colors_and_automatic_fallback(self) -> None:
        spec = {
            "type": "line",
            "columns": ["time", "low@color=#123456", "mean@secondary@color=#654321"],
            "minimum": None,
            "maximum": None,
        }
        figure = Figure()
        axes = figure.add_subplot()
        self.app._draw_lines(figure, axes, spec, self.headers, self.data)
        self.assertEqual(axes.lines[0].get_color(), "#123456")
        self.assertEqual(figure.axes[1].lines[0].get_color(), "#654321")

        figure = Figure()
        axes = figure.add_subplot()
        self.app._draw_lines(figure, axes, {
            "type": "line", "columns": ["time", "low"],
            "minimum": None, "maximum": None,
        }, self.headers, self.data)
        self.assertEqual(axes.lines[0].get_color(), LINE_COLORS[0])

    def test_per_column_color_roundtrips_and_legacy_chart_color_migrates(self) -> None:
        chart = new_chart(1)
        chart.update(name="O3", columns=["low@color=#123456"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "IM.chtdef"
            path.write_text(chart_to_line(chart, "time") + "\n", encoding="utf-8")
            loaded = load_chart_config_file(path)
            legacy_path = Path(directory) / "LEGACY.chtdef"
            legacy_path.write_text("Legacy;line;time,low;;;0.0;;#654321\n", encoding="utf-8")
            legacy_loaded = load_chart_config_file(legacy_path)
        self.assertEqual(loaded[0]["columns"], ["time", "low@color=#123456"])
        self.assertEqual(loaded[0]["trend"], "")
        self.assertEqual(legacy_loaded[0]["columns"], ["time", "low@color=#654321"])

    def test_skipped_chart_warning_groups_definition_file_error_and_columns(self) -> None:
        app = CampbellViewer.__new__(CampbellViewer)
        app.no_definition_set = False
        app.definition_path = Path("WX_GRIM.chtdef")
        app.chart_data = pd.DataFrame({"time": ["2025-01-01"], "O3": [1]})
        app.pivot_columns = {}
        app.removed_columns = set()
        app.notebook = Mock()
        app.notebook.tabs.return_value = ()
        app.root = Mock()
        app.root.after.side_effect = lambda _delay, callback: callback()
        for name in ("_clear_tabs", "_add_data_tab", "_compute_calc", "_add_data2_tab",
                     "_compute_pivots", "_add_pivot_tab", "_refresh_tab_strip"):
            setattr(app, name, Mock())
        app._make_tab_image = Mock(return_value=None)
        no_data = t("err.no_plottable_data")
        app._draw_chart = Mock(side_effect=ValueError(no_data))
        specs = [
            {"name": "O3", "tab_color": "", "type": "line",
             "columns": ["time", "O3_Avg", "O3_Std"]},
            {"name": "NOx Avg", "tab_color": "", "type": "line",
             "columns": ["time", "AVG_NO", "AVG_NO2"]},
        ]

        with patch("viewer.load_chart_config_file", return_value=specs), \
             patch("viewer.ttk.Frame", return_value=Mock()), \
             patch("viewer.messagebox.showwarning") as warning:
            app._populate_tabs()

        message = warning.call_args.args[1]
        self.assertEqual(message.count("WX_GRIM.chtdef"), 1)
        self.assertEqual(message.count(no_data), 1)
        self.assertEqual(message.count("O3\n  O3_Avg, O3_Std"), 1)
        self.assertEqual(message.count("NOx Avg\n  AVG_NO, AVG_NO2"), 1)
        self.assertNotIn("time", message)

    def test_range_chart_axis_includes_toa5_unit(self) -> None:
        self.app.header_row_count = 2
        data = pd.DataFrame({
            "time": ["TS", "TS", "2025-01-01", "2025-01-02"],
            "low": ["mm", "Min", -3, 2],
            "mean": ["mm", "Avg", 1, 4],
            "high": ["mm", "Max", 5, 6],
        })
        axes = Figure().add_subplot()
        self.app._draw_special_bars(axes, self.spec, self.headers, data)
        self.assertIn("[mm]", axes.get_ylabel())

    def test_zero_visible_after_autoscale_and_fixed_limits_preserved(self) -> None:
        axes = Figure().add_subplot()
        self.app._draw_special_bars(axes, self.spec, self.headers, self.data)
        canvas = SimpleNamespace(_campbell_chart_spec=self.spec)
        axes.set_ylim(1, 2)
        self.app._fit_y_to_view(canvas, [axes])
        self.assertLess(axes.get_ylim()[0], 0)
        self.assertGreater(axes.get_ylim()[1], 0)
        self.spec["minimum"] = 1
        axes.set_ylim(1, 8)
        self.app._fit_y_to_view(canvas, [axes])
        self.assertEqual(axes.get_ylim(), (1, 8))

    def test_grouped_bars_do_not_overlap(self) -> None:
        axes = Figure().add_subplot()
        self.spec["type"] = "bar_grouped"
        self.app._draw_special_bars(axes, self.spec, self.headers, self.data)
        first = [axes.patches[i] for i in (0, 2, 4)]
        self.assertTrue(all(left.get_x() + left.get_width() <= right.get_x() + 1e-10
                            for left, right in zip(first, first[1:])))
        self.assertEqual([patch.get_height() for patch in first], [-3, 1, 5])
        self.assertEqual([patch._campbell_target for patch in first], [(0, "low"), (0, "mean"), (0, "high")])

    def test_grouped_min_mean_max_bars_cluster_by_sensor(self) -> None:
        data = pd.DataFrame({
            "time": ["2025-01-01", "2025-01-02"],
            "a_min": [1, 2], "a_mean": [3, 4], "a_max": [5, 6],
            "b_min": [2, 3], "b_mean": [4, 5], "b_max": [6, 7],
        })
        headers = {name.upper(): name for name in data.columns}
        spec = {"type": "bar_grouped_range",
                "columns": ["time", "a_min", "a_mean", "a_max", "b_min", "b_mean", "b_max"],
                "minimum": None, "maximum": None}
        axes = Figure().add_subplot()
        self.app._draw_special_bars(axes, spec, headers, data)
        self.assertEqual(len(axes.patches), 8)
        first_row = [axes.patches[index] for index in (0, 2, 4, 6)]
        centers = [patch.get_x() + patch.get_width() / 2 for patch in first_row]
        self.assertEqual(centers[0], centers[1])
        self.assertEqual(centers[2], centers[3])
        self.assertGreater(centers[2], centers[1])
        self.assertEqual([patch._campbell_target for patch in first_row],
                         [(0, "a_min"), (0, "a_max"), (0, "b_min"), (0, "b_max")])
        self.assertEqual([patch.get_height() for patch in first_row], [2, 2, 2, 2])
        self.assertEqual([points._campbell_column for points in axes.collections], ["a_mean", "b_mean"])
        data.loc[1, "b_mean"] = 8
        with self.assertRaises(ValueError):
            self.app._draw_special_bars(Figure().add_subplot(), spec, headers, data)

    def test_range_validation(self) -> None:
        self.data.loc[0, "mean"] = 9
        with self.assertRaises(ValueError) as error:
            self.app._draw_special_bars(Figure().add_subplot(), self.spec, self.headers, self.data)
        self.assertIn("mean", str(error.exception))
        self.assertIn("9", str(error.exception))
        self.assertIn("2025-01-01", str(error.exception))
        self.data.loc[0, "mean"] = 1
        self.app.pivot_columns = {"high": "day"}
        self.app.pivot_frames = {"day": self.data.copy()}
        with self.assertRaises(ValueError):
            self.app._draw_special_bars(Figure().add_subplot(), self.spec, self.headers, self.data)

    def test_pivot_range_and_grouped_different_timebases(self) -> None:
        pivot = pd.DataFrame({"time": pd.to_datetime(["2025-01-01", "2025-01-02"]),
                              "pmin": [-4, 1], "pmean": [0, 3], "pmax": [6, 8]})
        self.app.pivot_frames = {"day": pivot}
        self.app.pivot_columns = {column: "day" for column in ("pmin", "pmean", "pmax")}
        self.headers.update({column.upper(): column for column in self.app.pivot_columns})
        self.spec["columns"] = ["time", "pmin", "pmean", "pmax"]
        axes = Figure().add_subplot()
        self.app._draw_special_bars(axes, self.spec, self.headers, self.data)
        self.assertEqual([(p.get_y(), p.get_height()) for p in axes.patches],
                         [(-4, 4), (1, 2), (0, 6), (3, 5)])
        self.spec["type"] = "bar_grouped"
        self.spec["columns"] = ["time", "low", "pmean"]
        axes = Figure().add_subplot()
        self.app._draw_special_bars(axes, self.spec, self.headers, self.data)
        self.assertEqual([p.get_height() for p in axes.patches], [-3, 2, 0, 3])

    def test_editor_roundtrip_and_validation(self) -> None:
        import tkinter as tk

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.chtdef"
            root = tk.Tk()
            try:
                editor = LogdefEditor(root, list(self.data.columns), "TEST", Path(directory))
                editor.type_var.set(editor.type_labels["bar_range"])
                editor._update_hint()
                for column in ("low", "mean", "high"):
                    editor.selected.insert("end", column)
                with patch("logdef_editor.filedialog.asksaveasfilename", return_value=str(path)), \
                     patch("logdef_editor.messagebox.showinfo"):
                    editor._save()
                self.assertEqual(path.read_text(encoding="utf-8").splitlines()[-1].split(";")[1:3],
                                 ["bar_range", "time,low,mean,high"])
                self.assertFalse(editor.winfo_exists())
                editor = LogdefEditor(root, list(self.data.columns), "TEST", Path(directory))
                loaded = editor._read_charts(path)
                self.assertIsNotNone(loaded)
                self.assertEqual(loaded[0]["columns"], ["low", "mean", "high"])
                self.assertEqual(chart_to_line(loaded[0], "time").split(";")[2], "time,low,mean,high")
                editor._set_charts(loaded)
                self.assertEqual(editor.type_var.get(), editor.type_labels["bar_range"])
                editor.selected.selection_set(2)
                editor._move_selected(-1)
                self.assertEqual(editor.selected.get(0, "end"), ("low", "high", "mean"))
                self.assertEqual(editor.selected.curselection(), (1,))
                editor._move_selected(1)
                self.assertEqual(editor.selected.get(0, "end"), ("low", "mean", "high"))
                self.assertEqual(editor.selected.curselection(), (2,))
                editor.selected.selection_clear(0, "end")
                editor.selected.selection_set(0, 1)
                editor._move_selected(1)
                self.assertEqual(editor.selected.get(0, "end"), ("high", "low", "mean"))
                self.assertEqual(editor.selected.curselection(), (1, 2))
                editor._move_selected(-1)
                self.assertEqual(editor.selected.get(0, "end"), ("low", "mean", "high"))
                editor.selected.delete(2)
                with patch("logdef_editor.messagebox.showwarning") as warning, \
                     patch("logdef_editor.filedialog.asksaveasfilename") as save_dialog:
                    editor._save()
                warning.assert_called_once()
                save_dialog.assert_not_called()
                editor.type_var.set(editor.type_labels["bar_grouped"])
                with patch("logdef_editor.filedialog.asksaveasfilename") as save_dialog, \
                     patch("logdef_editor.messagebox.showinfo"):
                    editor._save()
                save_dialog.assert_not_called()
                self.assertFalse(editor.winfo_exists())
                editor = LogdefEditor(root, list(self.data.columns), "TEST", Path(directory))
                grouped = editor._read_charts(path)
                self.assertIsNotNone(grouped)
                self.assertEqual(grouped[0]["type"], "bar_grouped")
                self.assertEqual(grouped[0]["columns"], ["low", "mean"])
            finally:
                root.update_idletasks()
                root.destroy()

    def test_grouped_min_mean_max_editor_requires_complete_sensor_groups(self) -> None:
        import tkinter as tk

        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk()
            try:
                headers = ["time", "a_min", "a_mean", "a_max", "b_min", "b_mean", "b_max"]
                editor = LogdefEditor(root, headers, "TEST", Path(directory))
                editor.type_var.set(editor.type_labels["bar_grouped_range"])
                editor._update_hint()
                for column in headers[1:-1]:
                    editor.selected.insert("end", column)
                with patch("logdef_editor.messagebox.showwarning") as warning, \
                     patch("logdef_editor.filedialog.asksaveasfilename") as save_dialog:
                    editor._save()
                warning.assert_called_once()
                save_dialog.assert_not_called()
                self.assertTrue(editor.winfo_exists())

                editor.selected.insert("end", "b_max")
                path = Path(directory) / "TEST.chtdef"
                with patch("logdef_editor.filedialog.asksaveasfilename", return_value=str(path)), \
                     patch("logdef_editor.messagebox.showinfo"):
                    editor._save()
                self.assertEqual(path.read_text(encoding="utf-8").splitlines()[-1].split(";")[1:3],
                                 ["bar_grouped_range",
                                  "time,a_min,a_mean,a_max,b_min,b_mean,b_max"])
                self.assertFalse(editor.winfo_exists())
            finally:
                root.update_idletasks()
                root.destroy()


if __name__ == "__main__":
    unittest.main()
