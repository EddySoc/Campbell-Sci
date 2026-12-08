from __future__ import annotations

import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import i18n
import app_config
import main
import settings
import viewer


class ViewerOnlyTests(unittest.TestCase):
    def test_viewer_only_uses_its_own_localized_help(self) -> None:
        with patch.object(viewer, "current_language", return_value="en"):
            help_path = viewer.helpdef_path(viewer_only=True)
        self.assertEqual(help_path.name, "ViewerOnly.en.helpdef")
        self.assertIn("Viewer Only", help_path.read_text(encoding="utf-8"))
        self.assertNotIn("Pivot Editor", help_path.read_text(encoding="utf-8"))

    def test_existing_full_app_help_is_not_used_by_viewer_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            help_dir = Path(directory)
            (help_dir / "Campbell_Sci.nl.helpdef").write_text("Full suite", encoding="utf-8")
            (help_dir / "ViewerOnly.helpdef").write_text("Viewer only", encoding="utf-8")
            with patch.object(viewer.sys, "frozen", True, create=True), \
                 patch.object(viewer, "HELPDEF_DIR", help_dir), \
                 patch.object(viewer, "current_language", return_value="nl"):
                self.assertEqual(viewer.helpdef_path(viewer_only=True).read_text(encoding="utf-8"), "Viewer only")
                self.assertEqual(viewer.helpdef_path().read_text(encoding="utf-8"), "Full suite")

    def test_startup_uses_import_profile_recovery(self) -> None:
        with patch.object(main, "set_windows_app_user_model_id"), \
             patch.object(main, "prepare_external_configs") as prepare, \
             patch.object(main, "init_language"), \
             patch.object(main, "choose_dat_file", return_value="TEST.dat"), \
             patch.object(main, "set_last_dir"), \
             patch.object(main, "read_with_profile_setup", return_value=None) as setup, \
             patch.object(main.tk, "Tk"):
            main.main(viewer_only=True)
        prepare.assert_called_once_with(viewer_only=True)
        setup.assert_called_once_with(Path("TEST.dat"))

    def test_import_error_can_be_corrected_before_opening_viewer(self) -> None:
        result = (pd.DataFrame({"time": ["2025-01-01"], "value": [1]}), {})
        with patch.object(main.tk, "Tk") as root, \
             patch.object(main.messagebox, "askyesno", return_value=True), \
             patch("import_manager_editor.ImportManagerEditor") as editor, \
             patch.object(viewer, "read_profiled_file", side_effect=[ValueError("invalid profile"), result]):
            self.assertIs(main.read_with_profile_setup(Path("TEST.dat")), result)
        editor.assert_called_once()
        root.return_value.wait_window.assert_called_once_with(editor.return_value)

    def test_only_requested_config_directories_are_created(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundled = root / "bundle" / "Configs"
            for name in (*app_config.VIEWER_ONLY_CONFIG_DIRS, "CalcDefs", "Functiedefs"):
                (bundled / name).mkdir(parents=True)
                (bundled / name / "example.txt").write_text("bundled", encoding="utf-8")
            configs = root / "app" / "Configs"
            (configs / "ChtDefs").mkdir(parents=True)
            (configs / "ChtDefs" / "example.txt").write_text("custom", encoding="utf-8")
            with patch.object(app_config.sys, "frozen", True, create=True), \
                 patch.object(app_config, "__file__", str(bundled.parent / "app_config.py")), \
                 patch.object(app_config, "CONFIGS_DIR", configs):
                app_config.prepare_external_configs(viewer_only=True)
            self.assertEqual({path.name for path in configs.iterdir()}, set(app_config.VIEWER_ONLY_CONFIG_DIRS))
            self.assertEqual((configs / "ChtDefs" / "example.txt").read_text(encoding="utf-8"), "custom")

    def test_existing_obsolete_config_directories_are_not_migrated_or_removed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundled = root / "bundle" / "Configs"
            bundled.mkdir(parents=True)
            configs = root / "app" / "Configs"
            old = configs / "Formuladefs" / "TEST.formuladef"
            old.parent.mkdir(parents=True)
            old.write_text("custom", encoding="utf-8")
            with patch.object(app_config.sys, "frozen", True, create=True), \
                 patch.object(app_config, "__file__", str(bundled.parent / "app_config.py")), \
                 patch.object(app_config, "CONFIGS_DIR", configs):
                app_config.prepare_external_configs(viewer_only=True)
            self.assertEqual(old.read_text(encoding="utf-8"), "custom")
            self.assertFalse((configs / "CalcDefs").exists())

    def test_viewer_only_keeps_chart_editor_and_hides_other_editors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            charts = config / "charts"
            charts.mkdir()
            chart_path = charts / "TEST.chtdef"
            chart_path.write_text("Old;line;time,value;;;0.0;\n", encoding="utf-8")
            data = pd.DataFrame({"time": ["2025-01-01", "2025-01-02"], "value": [1, 3]})
            data.attrs["header_row_count"] = 0
            with patch.object(settings, "_SETTINGS_FILE", config / "settings.json"), \
                 patch.object(settings, "_COLOR_RULES_FILE", config / "colors.json"), \
                 patch.object(viewer, "CHARTDEF_DIR", charts), \
                 patch.object(viewer, "FORMULA_DIR", config / "formulas"), \
                 patch.object(viewer, "PIVOT_DIR", config / "pivots"), \
                 patch.object(viewer, "PIVOT_FORMULA_DIR", config / "pivot_formulas"), \
                 patch.object(viewer, "FUNCTION_DIR", config / "functions"), \
                 patch.object(viewer, "CONFIGS_DIR", config), \
                 patch.object(viewer.CampbellViewer, "_configure_window", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_apply_window_icon", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_activate_window", lambda self: None):
                for only in (False, True):
                    with self.subTest(viewer_only=only):
                        root = tk.Tk()
                        try:
                            app = viewer.CampbellViewer(root, data.copy(), Path("TEST.dat"), "TEST",
                                                        viewer_only=only)
                            toolbar = app._shell_widgets[0]
                            buttons = {widget.cget("text") for widget in toolbar.winfo_children()
                                       if isinstance(widget, ttk.Button)}
                            self.assertIn(i18n.t("toolbar.chart_editor"), buttons)
                            self.assertIn(i18n.t("toolbar.open_data"), buttons)
                            self.assertIn(i18n.t("toolbar.import_profiles"), buttons)
                            for key in ("definition_set.manage", "toolbar.manage_columns",
                                        "toolbar.formula_editor", "toolbar.pivots", "toolbar.modelling"):
                                self.assertEqual(i18n.t(key) in buttons, not only)
                            tab_names = [app.notebook.tab(tab, "text") for tab in app.notebook.tabs()]
                            self.assertEqual(i18n.t("tab.pivot") in tab_names, not only)
                            self.assertEqual(i18n.t("tab.calc") in tab_names, not only)
                            if only:
                                self.assertEqual(tab_names, [i18n.t("tab.data"), "Old"])
                                self.assertEqual(app.notebook.select(), app.notebook.tabs()[1])
                                app._go_to_data(app.chart_axes[0][0], (0, "value"))
                                self.assertEqual(app.notebook.select(), app.notebook.tabs()[0])
                                app._open_import_manager()
                                self.assertTrue(app._tool_windows["import_manager"].winfo_exists())
                                app._tool_windows["import_manager"].destroy()
                                app._open_help()
                                help_window = app._tool_windows["help"]
                                pending = [help_window]
                                text_widgets = []
                                while pending:
                                    widget = pending.pop()
                                    pending.extend(widget.winfo_children())
                                    if isinstance(widget, tk.Text):
                                        text_widgets.append(widget)
                                self.assertEqual(len(text_widgets), 1)
                                self.assertIn("Viewer Only", text_widgets[0].get("1.0", "end"))
                                self.assertNotIn("Pivot Editor", text_widgets[0].get("1.0", "end"))
                                help_window.destroy()
                                app._open_chart_editor()
                                editor = app._tool_windows["chart_definitions"]
                                editor.name_var.set("Updated")
                                editor._save()
                                self.assertIn("Updated;", chart_path.read_text(encoding="utf-8"))
                                self.assertEqual(app.notebook.tab(app.notebook.tabs()[1], "text"), "Updated")
                                self.assertFalse((config / "functions").exists())
                                new_path = charts / "COPY.chtdef"
                                app._open_chart_editor()
                                editor = app._tool_windows["chart_definitions"]
                                with patch("chart_editor.filedialog.asksaveasfilename", return_value=str(new_path)):
                                    editor._save(save_as=True)
                                self.assertTrue(new_path.is_file())
                                self.assertFalse((config / "functions").exists())
                                self.assertFalse((config / "formulas").exists())
                        finally:
                            root.destroy()

    def test_sequential_sensors_keep_chart_fallback_and_selection(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory)
            charts = config / "ChtDefs"
            charts.mkdir()
            (charts / "TEST.chtdef").write_text("Missing;line;Date,other;;;0.0;\n", encoding="utf-8")
            source = config / "TEST.81x"
            source.write_text(
                "LI-8100:\t0\nPort#:\t1\nType\tDate\tCO2\n1\t2025-01-01\t10\nResult:\tok\n\n"
                "LI-8100:\t0\nPort#:\t2\nType\tDate\tCO2\n1\t2025-01-02\t20\nResult:\tok\n",
                encoding="utf-8",
            )
            with patch.object(settings, "_SETTINGS_FILE", config / "settings.json"), \
                 patch.object(settings, "_COLOR_RULES_FILE", config / "colors.json"), \
                 patch.object(viewer, "CONFIGS_DIR", config), \
                 patch.object(viewer, "CHARTDEF_DIR", charts), \
                 patch.object(viewer.CampbellViewer, "_configure_window", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_apply_window_icon", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_activate_window", lambda self: None), \
                 patch.object(viewer.messagebox, "showwarning"):
                data, sensors = viewer.read_profiled_file(source)
                root = tk.Tk()
                try:
                    app = viewer.CampbellViewer(root, data, source, "TEST", sensor_frames=sensors,
                                                viewer_only=True)
                    self.assertEqual(len(app.notebook.tabs()), 2)
                    self.assertEqual(app.notebook.select(), app.notebook.tabs()[1])
                    self.assertEqual(len(app.chart_axes), 1)
                    app.sensor_choice.current(2)
                    app._change_sensor()
                    self.assertEqual(app.sensor_id, "2")
                    self.assertEqual(app.data["CO2"].tolist(), ["20"])
                    self.assertEqual(len(app.chart_axes), 1)
                finally:
                    root.destroy()


if __name__ == "__main__":
    unittest.main()
