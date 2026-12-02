from __future__ import annotations

import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import viewer
import i18n
from chart_editor import ChartEditor


class ChartSaveTests(unittest.TestCase):
    def test_comma_in_column_names_legacy_load_and_editor_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            path = config / "TEST.chtdef"
            columns = ["SDI_Data(1,1)", "SDI_Data(1,2)"]
            path.write_text(
                "Data 1;line;TMSTAMP,SDI_Data(1,1),SDI_Data(1,2)@secondary@color=#ff0000;;;0.0;\n",
                encoding="utf-8",
            )
            data = pd.DataFrame({"TMSTAMP": ["2025-01-01", "2025-01-02"],
                                 columns[0]: [12, 13], columns[1]: [18, 19]})
            data.attrs["header_row_count"] = 0
            with patch.object(viewer, "CHARTDEF_DIR", config), \
                 patch.object(viewer, "FORMULA_DIR", config / "formulas"), \
                 patch.object(viewer, "PIVOT_DIR", config / "pivots"), \
                 patch.object(viewer, "PIVOT_FORMULA_DIR", config / "pivot_formulas"), \
                 patch.object(viewer, "FUNCTION_DIR", config / "functions"), \
                 patch.object(viewer, "get_definition_set", return_value=None), \
                 patch.object(viewer, "set_definition_set"), \
                 patch("viewer.messagebox.showwarning"), \
                 patch.object(viewer.CampbellViewer, "_configure_window", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_apply_window_icon", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_activate_window", lambda self: None):
                root = tk.Tk()
                try:
                    app = viewer.CampbellViewer(root, data, Path("TEST.dat"), "TEST")
                    self.assertEqual(app.chart_axes[0][1][0].get_lines()[0].get_ydata().tolist(), [12, 13])
                    self.assertEqual(app.chart_axes[0][1][1].get_lines()[0].get_ydata().tolist(), [18, 19])
                    editor = ChartEditor(root, list(data.columns), "TEST", config)
                    self.assertEqual(list(editor.selected.get(0, "end")),
                                     [columns[0], columns[1] + "@secondary@color=#ff0000"])
                    editor._save()
                    loaded = viewer.load_chart_config_file(path)[0]["columns"]
                    self.assertEqual(loaded, ["TMSTAMP", columns[0], columns[1] + "@secondary@color=#ff0000"])
                    editor = ChartEditor(root, list(data.columns), "TEST", config)
                    self.assertEqual(list(editor.selected.get(0, "end")),
                                     [columns[0], columns[1] + "@secondary@color=#ff0000"])
                finally:
                    root.destroy()

    def test_arbitrary_comma_and_quotes_in_columns_roundtrip(self) -> None:
        from chart_editor import chart_to_line, new_chart

        chart = new_chart(1)
        chart["columns"] = ["outside,comma", 'quoted "name", value', "unclosed(", "next", "right)"]
        line = chart_to_line(chart, "time")
        loaded = viewer.parse_chart_config(line, Path("TEST.chtdef"))[0]
        self.assertEqual(loaded["columns"], ["time", *chart["columns"]])
        with self.assertRaises(ValueError):
            viewer.parse_chart_config('Chart;line;time,"unfinished;;;0.0;', Path("TEST.chtdef"))

    def test_existing_pivot_window_is_focused_instead_of_reopened(self) -> None:
        app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
        window = Mock()
        window.winfo_exists.return_value = True
        window.state.return_value = "iconic"
        app._tool_windows = {"pivots": window}

        with patch.object(app, "_require_definition_set", side_effect=AssertionError):
            app._open_pivot_editor()

        window.deiconify.assert_called_once_with()
        window.lift.assert_called_once_with()
        window.focus_force.assert_called_once_with()

    def test_destroyed_window_does_not_block_reopening(self) -> None:
        window = Mock()
        window.winfo_exists.return_value = False
        windows = {"pivots": window}

        self.assertFalse(viewer.focus_registered_window(windows, "pivots"))
        self.assertNotIn("pivots", windows)

    def test_destroy_event_removes_window_from_registry(self) -> None:
        window = Mock()
        windows: dict[str, tk.Toplevel] = {}

        viewer.register_window(windows, "pivots", window)
        destroy_handler = window.bind.call_args.args[1]
        destroy_handler(SimpleNamespace(widget=window))

        self.assertNotIn("pivots", windows)

    def test_new_and_save_as_invoke_callback_once(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            path = config / "TEST.chtdef"
            copy = config / "OTHER.chtdef"
            root = tk.Tk()
            saved: list[Path] = []
            try:
                editor = ChartEditor(root, ["time", "value"], "TEST", config, on_saved=saved.append)
                editor.selected.insert("end", "value")
                with patch("chart_editor.filedialog.asksaveasfilename", return_value=str(path)):
                    editor._save()
                self.assertEqual(saved, [path])
                self.assertFalse(editor.winfo_exists())
                editor = ChartEditor(root, ["time", "value"], "TEST", config, on_saved=saved.append)
                with patch("chart_editor.filedialog.asksaveasfilename", return_value=str(copy)) as dialog:
                    editor._save(save_as=True)
                dialog.assert_called_once()
                self.assertEqual(saved, [path, copy])
                self.assertTrue(copy.is_file())
                self.assertFalse(editor.winfo_exists())
            finally:
                root.update_idletasks()
                root.destroy()

    def test_existing_save_refreshes_viewer_and_preserves_data(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            path = config / "TEST.chtdef"
            original = "Old;line;time,value;;;0.0;\n"
            path.write_text(original, encoding="utf-8")
            data = pd.DataFrame({"time": ["2025-01-01", "2025-01-02"], "value": [1, 3]})
            data.attrs["header_row_count"] = 0
            with patch.object(viewer, "CHARTDEF_DIR", config), \
                 patch.object(viewer, "FORMULA_DIR", config / "formulas"), \
                 patch.object(viewer, "PIVOT_DIR", config / "pivots"), \
                 patch.object(viewer, "PIVOT_FORMULA_DIR", config / "pivot_formulas"), \
                 patch.object(viewer, "FUNCTION_DIR", config / "functions"), \
                 patch.object(viewer.CampbellViewer, "_configure_window", lambda self: self.root.geometry("600x400")), \
                 patch.object(viewer.CampbellViewer, "_apply_window_icon", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_activate_window", lambda self: None):
                root = tk.Tk()
                try:
                    app = viewer.CampbellViewer(root, data, Path("TEST.dat"), "TEST")
                    root.update()
                    app.data.loc[0, "value"] = 8
                    app._data_changed = True
                    editor = ChartEditor(root, list(data.columns), "TEST", config, on_saved=app._reload_chart)
                    editor.name_var.set("Updated")
                    with patch("chart_editor.filedialog.asksaveasfilename") as dialog, \
                         patch("chart_editor.messagebox.showinfo") as info:
                        editor._save()
                    root.update()
                    dialog.assert_not_called()
                    info.assert_not_called()
                    self.assertFalse(editor.winfo_exists())
                    self.assertIn("Updated;", path.read_text(encoding="utf-8"))
                    self.assertEqual(app.notebook.tab(app.notebook.tabs()[3], "text"), "Updated")
                    self.assertEqual(app.chart_axes[0][1][0].get_lines()[0].get_ydata().tolist(), [8, 3])
                    self.assertFalse(app._data_changed)
                finally:
                    root.destroy()

    def test_cancel_and_write_error_keep_editor_open(self) -> None:
        data = ["time", "value"]
        with tempfile.TemporaryDirectory() as directory:
            root = tk.Tk()
            try:
                editor = ChartEditor(root, data, "TEST", Path(directory))
                old_path = Path(directory) / "TEST.logdef"
                old_content = "Chart;line;time,value;;;0.0;\n"
                old_path.write_text(old_content, encoding="utf-8")
                with patch("chart_editor.filedialog.askopenfilename", return_value=str(old_path)), \
                     patch("chart_editor.messagebox.showerror") as error:
                    editor._open()
                error.assert_called_once()
                editor.selected.insert("end", "value")
                with patch("chart_editor.filedialog.asksaveasfilename", return_value=str(old_path)), \
                     patch("chart_editor.messagebox.showerror") as error:
                    editor._save()
                error.assert_called_once()
                self.assertEqual(old_path.read_text(encoding="utf-8"), old_content)
                self.assertTrue(editor.winfo_exists())
                with patch("chart_editor.filedialog.asksaveasfilename", return_value=""), \
                     patch("chart_editor.messagebox.showerror") as error:
                    editor._save()
                error.assert_not_called()
                self.assertTrue(editor.winfo_exists())
                editor.loaded_path = Path(directory) / "TEST.chtdef"
                with patch.object(Path, "write_text", side_effect=OSError("disk error")), \
                     patch("chart_editor.messagebox.showerror") as error:
                    editor._save()
                error.assert_called_once()
                self.assertTrue(editor.winfo_exists())
            finally:
                root.update_idletasks()
                root.destroy()

    def test_inactive_save_as_warns_instead_of_claiming_refresh(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            (config / "TEST.chtdef").write_text("Chart;line;time,value;;;0.0;\n", encoding="utf-8")
            root = tk.Tk()
            try:
                app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
                app.root, app.logger, app.location = root, "TEST", None
                with patch.object(viewer, "CHARTDEF_DIR", config), \
                     patch.object(app, "_reload_formulas") as refresh, \
                     patch("viewer.messagebox.showwarning") as warning:
                    app._reload_chart(config / "OTHER.chtdef")
                warning.assert_called_once()
                refresh.assert_not_called()
            finally:
                root.destroy()

    def test_only_chart_definition_extension_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            old_path = config / "TEST.logdef"
            old_path.write_text("Chart;line;time,value;;;0.0;\n", encoding="utf-8")
            self.assertIsNone(viewer.chart_config_path("TEST", config))
            with self.assertRaises(ValueError):
                viewer.load_chart_config_file(old_path)

    def test_existing_translation_keys_are_mapped_to_chart_editor(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "custom.langdef"
            path.write_text(
                "logdef.name=Custom name\n"
                "logdef.type=Old type\n"
                "chart_editor.type=New type\n"
                "toolbar.logdef_editor=Custom editor\n"
                "err.invalid_logdef_line=Custom error\n",
                encoding="utf-8",
            )
            with patch.object(i18n, "LANGDEF_DIR", Path(directory)), patch.object(i18n, "_tables", {}):
                table = i18n._load_table("custom")
            self.assertEqual(table["chart_editor.name"], "Custom name")
            self.assertEqual(table["chart_editor.type"], "New type")
            self.assertEqual(table["toolbar.chart_editor"], "Custom editor")
            self.assertEqual(table["err.invalid_chart_line"], "Custom error")


if __name__ == "__main__":
    unittest.main()
