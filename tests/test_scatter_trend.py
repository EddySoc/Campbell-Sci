from __future__ import annotations

import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
from matplotlib.figure import Figure

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from chart_editor import ChartEditor
import viewer
from viewer import CampbellViewer, load_chart_config


class ScatterTrendTests(unittest.TestCase):
    def setUp(self) -> None:
        self.app = CampbellViewer.__new__(CampbellViewer)
        self.app.pivot_columns = {}
        self.app.pivot_frames = {}
        self.headers = {"Y": "y", "X": "x"}
        self.spec = {"columns": ["y", "x"], "trend": "linear"}

    def draw(self, x: list[float], y: list[float]):
        data = pd.DataFrame({"x": x, "y": y})
        axes = Figure().add_subplot()
        self.app._draw_scatter(axes, self.spec, self.headers, data)
        return axes

    def test_linear_regression_and_missing_values(self) -> None:
        axes = self.draw([1, 2, 3, np.nan, np.inf], [5, 7, 9, 100, 4])
        self.assertEqual(axes.get_xlabel(), "x")
        self.assertEqual(axes.get_ylabel(), "y")
        self.assertEqual(axes.get_lines()[0].get_ydata().tolist(), [5, 9])
        self.assertIn("y = 2x +3", axes.texts[0].get_text())
        self.assertIn("R² = 1", axes.texts[0].get_text())
        self.assertEqual(len(axes.collections[0].get_offsets()), 3)

    def test_constant_x_and_constant_y(self) -> None:
        axes = self.draw([2, 2], [1, 3])
        self.assertEqual(len(axes.collections[0].get_offsets()), 2)
        self.assertEqual(len(axes.get_lines()), 0)
        self.assertIn("trendlijn", axes.texts[0].get_text().lower())
        axes = self.draw([1, 2], [3, 3])
        self.assertIn("niet gedefinieerd", axes.texts[0].get_text())

    def test_trend_disabled_by_default(self) -> None:
        self.spec.pop("trend")
        axes = self.draw([1, 2], [3, 5])
        self.assertEqual(len(axes.get_lines()), 0)
        self.assertEqual(len(axes.texts), 0)

    def test_xy_line_connects_points_in_measurement_order(self) -> None:
        data = pd.DataFrame({"x": [3, 1, 2], "y": [30, 10, 20]})
        axes = Figure().add_subplot()
        self.app._draw_xy_line(axes, {"columns": ["y", "x"]}, self.headers, data)
        line = axes.get_lines()[0]
        self.assertEqual(line.get_xdata().tolist(), [3, 1, 2])
        self.assertEqual(line.get_ydata().tolist(), [30, 10, 20])
        self.assertEqual(line._campbell_row_indices, [0, 1, 2])
        self.assertEqual(line._campbell_column, "y")
        self.assertEqual((axes.get_ylabel(), axes.get_xlabel()), ("y", "x"))

    def test_scatter_uses_first_available_column_not_first_nonempty_value(self) -> None:
        data = pd.DataFrame({"x_old": [1, 2], "x_new": [10, 20],
                             "y_old": [np.nan, 4], "y_new": [3, 5]})
        headers = viewer._header_lookup(data)
        spec = {"columns": ["missing|y_old|y_new", "x_old|x_new"]}
        axes = Figure().add_subplot()
        self.app._draw_scatter(axes, spec, headers, data)
        self.assertEqual(axes.collections[0].get_offsets().tolist(), [[2, 4]])
        self.assertEqual((axes.get_ylabel(), axes.get_xlabel()), ("y_old", "x_old"))

        data = data.drop(columns=["x_old", "y_old"])
        axes = Figure().add_subplot()
        self.app._draw_scatter(axes, spec, viewer._header_lookup(data), data)
        self.assertEqual(axes.collections[0].get_offsets().tolist(), [[10, 3], [20, 5]])
        self.assertEqual((axes.get_ylabel(), axes.get_xlabel()), ("y_new", "x_new"))
        with self.assertRaisesRegex(ValueError, "missing.*y_old.*y_new"):
            self.app._draw_scatter(Figure().add_subplot(), spec, {"X_NEW": "x_new"}, data)

    def test_removed_scatter_columns_can_fall_back_on_either_axis(self) -> None:
        self.app.removed_columns = {"old_y", "old_x"}
        spec = {"type": "scatter", "columns": ["old_y|new_y", "old_x|new_x"]}
        self.assertEqual(self.app._without_removed_columns([spec])[0]["columns"], ["new_y", "new_x"])
        self.app.removed_columns.add("new_y")
        self.assertEqual(self.app._without_removed_columns([spec]), [])

    def test_alternative_can_resolve_to_pivot_column(self) -> None:
        data = pd.DataFrame({"time": ["2025-01-01", "2025-01-02"], "x": [1, 2]})
        self.app.pivot_columns = {"daily": "day"}
        self.app.pivot_frames = {"day": pd.DataFrame({"time": ["2025-01-01", "2025-01-02"], "daily": [3, 4]})}
        axes = Figure().add_subplot()
        self.app._draw_scatter(axes, {"columns": ["old|daily", "x"]},
                               {"DAILY": "daily", "X": "x"}, data)
        self.assertEqual(axes.collections[0].get_offsets().tolist(), [[1, 3], [2, 4]])

    def test_editor_adds_and_edits_scatter_names_and_saves_them(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.chtdef"
            path.write_text("Chart;scatter;y,x;;;0.0;\n", encoding="utf-8")
            root = tk.Tk()
            try:
                editor = ChartEditor(root, ["time", "y", "x", "y_new"], "TEST", Path(directory))
                editor.selected.selection_set(0)
                index = list(editor.available.get(0, "end")).index("y_new")
                editor.available.selection_set(index)
                editor._add_scatter_alternatives()
                self.assertEqual(editor.selected.get(0), "y|y_new")
                with patch("chart_editor.simpledialog.askstring", return_value="y, y_old, y_new"):
                    editor._edit_scatter_alternatives()
                self.assertEqual(editor.selected.get(0), "y|y_old|y_new")
                with patch("chart_editor.simpledialog.askstring", return_value="y,,new"), \
                     patch("chart_editor.messagebox.showwarning") as warning:
                    editor._edit_scatter_alternatives()
                warning.assert_called_once()
                self.assertEqual(editor.selected.get(0), "y|y_old|y_new")
                editor._save()
                self.assertEqual(load_chart_config("TEST", Path(directory))[0]["columns"],
                                 ["y|y_old|y_new", "x"])
                editor = ChartEditor(root, ["time", "y", "x"], "TEST", Path(directory))
                self.assertEqual(list(editor.selected.get(0, "end")), ["y|y_old|y_new", "x"])
            finally:
                root.update_idletasks()
                root.destroy()

    def test_scatter_alternatives_with_comma_in_column_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.chtdef"
            path.write_text("Chart;scatter;y,x;;;0.0;\n", encoding="utf-8")
            root = tk.Tk()
            try:
                editor = ChartEditor(root, ["time", "y", "x", "SDI_Data(1,1)", "outside,comma"],
                                      "TEST", Path(directory))
                editor.selected.selection_set(0)
                editor.available.selection_set(3)
                with patch("chart_editor.messagebox.showwarning"):
                    editor._add_scatter_alternatives()
                self.assertEqual(editor.selected.get(0), "y|SDI_Data(1,1)")
                with patch("chart_editor.simpledialog.askstring", return_value="y, SDI_Data(1,1)"):
                    editor._edit_scatter_alternatives()
                with patch("chart_editor.simpledialog.askstring", return_value='y, "outside,comma"'):
                    editor._edit_scatter_alternatives()
                editor._save()
                self.assertEqual(load_chart_config("TEST", Path(directory))[0]["columns"],
                                 ["y|outside,comma", "x"])
            finally:
                root.destroy()

    def test_autoscale_includes_scatter_points_not_only_trend(self) -> None:
        axes = self.draw([1, 2, 3], [0, 10, 0])
        axes.set_xlim(0.5, 3.5)
        self.app._fit_y_to_view(SimpleNamespace(_campbell_chart_spec=self.spec), [axes])
        bottom, top = axes.get_ylim()
        self.assertLess(bottom, 0)
        self.assertGreater(top, 10)

    def test_editor_save_reload(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.chtdef"
            path.write_text("Old;scatter;y,x;;;0.0;\n", encoding="utf-8")
            root = tk.Tk()
            try:
                editor = ChartEditor(root, ["time", "y", "x"], "TEST", Path(directory))
                self.assertIn("disabled", editor.secondary_button.state())
                self.assertIn("Y", editor.hint.get())
                self.assertFalse(editor.trend_var.get())
                editor.trend_var.set(True)
                editor._save()
                loaded = load_chart_config("TEST", Path(directory))
                self.assertEqual(loaded[0]["columns"], ["y", "x"])
                self.assertEqual(loaded[0]["trend"], "linear")
                editor = ChartEditor(root, ["time", "y", "x"], "TEST", Path(directory))
                self.assertTrue(editor.trend_var.get())
                self.assertEqual(list(editor.selected.get(0, "end")), ["y", "x"])
                editor.type_var.set(editor.type_labels["line"])
                editor._update_hint()
                self.assertNotIn("disabled", editor.secondary_button.state())
                self.assertIn("disabled", editor.trend_button.state())
            finally:
                root.update_idletasks()
                root.destroy()

    def test_column_color_double_click_and_automatic_color_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.chtdef"
            root = tk.Tk()
            try:
                editor = ChartEditor(root, ["time", "y"], "TEST", Path(directory))
                editor.selected.insert("end", "y@secondary")
                root.update()
                _, y, _, height = editor.selected.bbox(0)
                self.assertTrue(editor.selected.bind("<Double-Button-1>"))
                with patch("chart_editor.colorchooser.askcolor", return_value=(None, "#123456")) as askcolor:
                    editor._choose_selected_column_color(SimpleNamespace(y=y + height // 2))
                    root.update()
                askcolor.assert_called_once()
                self.assertEqual(editor.selected.get(0), "y@secondary@color=#123456")
                with patch("chart_editor.filedialog.asksaveasfilename", return_value=str(path)):
                    editor._save()
                loaded = load_chart_config("TEST", Path(directory))
                self.assertEqual(loaded[0]["columns"], ["time", "y@secondary@color=#123456"])

                editor = ChartEditor(root, ["time", "y"], "TEST", Path(directory))
                self.assertEqual(editor.selected.get(0), "y@secondary@color=#123456")
                editor.selected.selection_set(0)
                editor._use_automatic_column_color()
                self.assertEqual(editor.selected.get(0), "y@secondary")
            finally:
                root.update_idletasks()
                root.destroy()

    def test_saving_refreshes_actual_scatter_graph(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            path = config / "TEST.chtdef"
            path.write_text("Old;scatter;y,x;;;0.0;\n", encoding="utf-8")
            data = pd.DataFrame({"time": ["2025-01-01", "2025-01-02", "2025-01-03"],
                                 "x": [1, 2, 3], "y": [5, 7, 9]})
            data.attrs["header_row_count"] = 0
            with patch.object(viewer, "CHARTDEF_DIR", config), \
                 patch.object(viewer, "FORMULA_DIR", config / "formulas"), \
                 patch.object(viewer, "PIVOT_DIR", config / "pivots"), \
                 patch.object(viewer, "PIVOT_FORMULA_DIR", config / "pivot_formulas"), \
                 patch.object(viewer, "FUNCTION_DIR", config / "functions"), \
                 patch.object(CampbellViewer, "_configure_window", lambda self: self.root.geometry("600x400")), \
                 patch.object(CampbellViewer, "_apply_window_icon", lambda self: None), \
                 patch.object(CampbellViewer, "_activate_window", lambda self: None):
                root = tk.Tk()
                try:
                    app = CampbellViewer(root, data, Path("TEST.dat"), "TEST")
                    root.update()
                    self.assertEqual(len(app.chart_axes[0][1][0].get_lines()), 0)
                    editor = ChartEditor(root, list(data.columns), "TEST", config, on_saved=app._reload_chart)
                    editor.trend_var.set(True)
                    editor._save()
                    root.update()
                    axes = app.chart_axes[0][1][0]
                    self.assertEqual(len(axes.get_lines()), 1)
                    self.assertIn("y = 2x +3", axes.texts[0].get_text())
                finally:
                    root.update_idletasks()
                    root.destroy()

    def test_invalid_trend_configuration_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.chtdef"
            path.write_text("Old;line;time,y;;;0.0;;linear\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_chart_config("TEST", Path(directory))

    def test_scatter_requires_exactly_two_columns(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk()
            try:
                editor = ChartEditor(root, ["time", "y", "x", "z"], "TEST", Path(directory))
                editor.type_var.set(editor.type_labels["scatter"])
                editor._update_hint()
                for column in ("y", "x", "z"):
                    editor.selected.insert("end", column)
                with patch("chart_editor.messagebox.showwarning") as warning, \
                     patch("chart_editor.filedialog.asksaveasfilename") as dialog:
                    editor._save()
                warning.assert_called_once()
                dialog.assert_not_called()
            finally:
                root.update_idletasks()
                root.destroy()

    def test_xy_line_chart_can_be_saved_and_loaded(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "TEST.chtdef"
            root = tk.Tk()
            try:
                editor = ChartEditor(root, ["time", "y", "x"], "TEST", Path(directory))
                editor.type_var.set(editor.type_labels["xy_line"])
                editor._update_hint()
                editor.selected.insert("end", "y")
                editor.selected.insert("end", "x")
                with patch("chart_editor.filedialog.asksaveasfilename", return_value=str(path)):
                    editor._save()
                self.assertEqual(load_chart_config("TEST", Path(directory))[0]["type"], "xy_line")
                self.assertEqual(load_chart_config("TEST", Path(directory))[0]["columns"], ["y", "x"])
            finally:
                root.update_idletasks()
                root.destroy()


if __name__ == "__main__":
    unittest.main()
