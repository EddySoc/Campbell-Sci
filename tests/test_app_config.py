from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import app_config
import file_dialogs
from constant_definitions import load_constant_definitions
from formulas import load_funcdefs
from station_constants import load_station_constants


class PrepareExternalConfigsTests(unittest.TestCase):
    def test_onedir_uses_configs_next_to_executable(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            configs = root / "Configs"
            configs.mkdir()
            (configs / "existing.langdef").write_text("unchanged", encoding="utf-8")
            with patch.object(app_config.sys, "frozen", True, create=True), \
                 patch.object(app_config, "__file__", str(root / "_internal" / "app_config.py")), \
                 patch.object(app_config, "CONFIGS_DIR", configs):
                app_config.prepare_external_configs()
            self.assertEqual((configs / "existing.langdef").read_text(encoding="utf-8"), "unchanged")

    def test_onefile_copies_missing_files_without_overwriting(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundled = root / "bundle" / "Configs"
            bundled.mkdir(parents=True)
            (bundled / "existing.txt").write_text("default", encoding="utf-8")
            (bundled / "new.txt").write_text("new default", encoding="utf-8")
            (bundled / "Menudefs").mkdir()
            (bundled / "Menudefs" / "extensions.menudef").write_text("Default;*.dat\n", encoding="utf-8")
            configs = root / "app" / "Configs"
            configs.mkdir(parents=True)
            (configs / "existing.txt").write_text("user", encoding="utf-8")
            (configs / "Menudefs").mkdir()
            (configs / "Menudefs" / "extensions.menudef").write_text("Custom;*.custom\n", encoding="utf-8")
            with patch.object(app_config.sys, "frozen", True, create=True), \
                 patch.object(app_config, "__file__", str(bundled.parent / "app_config.py")), \
                 patch.object(app_config, "CONFIGS_DIR", configs):
                app_config.prepare_external_configs()
            self.assertEqual((configs / "existing.txt").read_text(encoding="utf-8"), "user")
            self.assertEqual((configs / "new.txt").read_text(encoding="utf-8"), "new default")
            self.assertEqual((configs / "Menudefs" / "extensions.menudef").read_text(encoding="utf-8"),
                             "Custom;*.custom\n")
            for name in ("ChtDefs", "CalcDefs", "Pivotdefs", "PivotCalcDefs", "StationDefs"):
                self.assertTrue((configs / name).is_dir())
                self.assertEqual(list((configs / name).iterdir()), [])

    def test_new_defaults_do_not_mask_legacy_definition_files(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            bundled = root / "bundle" / "Configs"
            charts = bundled / "ChtDefs"
            formulas = bundled / "CalcDefs"
            pivot_formulas = bundled / "PivotCalcDefs" / "day"
            charts.mkdir(parents=True)
            formulas.mkdir(parents=True)
            pivot_formulas.mkdir(parents=True)
            (charts / "BM.chtdef").write_text("new chart default", encoding="utf-8")
            (formulas / "BM.calcdef").write_text("new formula default", encoding="utf-8")
            (pivot_formulas / "BM.calcdef").write_text("new pivot formula default", encoding="utf-8")
            configs = root / "app" / "Configs"
            chart_configs = configs / "ChtDefs"
            old_formulas = configs / "Formuladefs"
            old_pivot_formulas = configs / "PivotFormuladefs" / "day"
            chart_configs.mkdir(parents=True)
            old_formulas.mkdir(parents=True)
            old_pivot_formulas.mkdir(parents=True)
            (chart_configs / "BM.chtdef").write_text("custom chart", encoding="utf-8")
            (old_formulas / "BM.formuladef").write_text("custom old formula", encoding="utf-8")
            (old_pivot_formulas / "BM.caldef").write_text("custom old pivot formula", encoding="utf-8")
            with patch.object(app_config.sys, "frozen", True, create=True), \
                 patch.object(app_config, "__file__", str(bundled.parent / "app_config.py")), \
                 patch.object(app_config, "CONFIGS_DIR", configs):
                app_config.prepare_external_configs()
            self.assertEqual(
                (chart_configs / "BM.chtdef").read_text(encoding="utf-8"),
                "custom chart",
            )
            self.assertEqual((old_formulas / "BM.formuladef").read_text(encoding="utf-8"), "custom old formula")
            self.assertEqual((configs / "CalcDefs" / "BM.calcdef").read_text(encoding="utf-8"),
                             "custom old formula")
            self.assertEqual((configs / "PivotCalcDefs" / "day" / "BM.calcdef").read_text(encoding="utf-8"),
                             "custom old pivot formula")

    def test_data_file_filters_are_editable_and_reloaded_by_each_dialog(self) -> None:
        import main
        import viewer
        from import_manager_editor import ImportManagerEditor

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Menudefs" / "extensions.menudef"
            with patch.object(file_dialogs, "EXTENSIONS_FILE", path), \
                 patch.object(file_dialogs.filedialog, "askopenfilename", return_value="") as dialog, \
                 patch.object(main, "get_last_dir", return_value=None), \
                 patch.object(viewer, "get_last_dir", return_value=None):
                main.choose_dat_file()
                self.assertEqual(dialog.call_args.kwargs["filetypes"][0][1], "*.dat *.csv *.txt *.81x")
                self.assertTrue(path.is_file())
                path.write_text("# custom filters\nCustom;*.new *.csv\nAll;*.*\n", encoding="utf-8")
                app = SimpleNamespace(root=None)
                viewer.CampbellViewer._choose_another_file(app)
                self.assertEqual(dialog.call_args.kwargs["filetypes"], [("Custom", "*.new *.csv"), ("All", "*.*")])
                path.write_text("Another;*.other\n", encoding="utf-8")
                editor = SimpleNamespace(current_profile=object())
                ImportManagerEditor._load_metadata_fields(editor)
                self.assertEqual(dialog.call_args.kwargs["filetypes"], [("Another", "*.other")])

    def test_invalid_or_empty_file_filters_report_errors(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "extensions.menudef"
            with patch.object(file_dialogs, "EXTENSIONS_FILE", path), \
                 patch.object(file_dialogs.filedialog, "askopenfilename") as dialog, \
                 patch.object(file_dialogs.messagebox, "showerror") as error:
                for content in ("# empty\n", "Invalid;\n", "No separator\n", "One;*.dat;extra\n"):
                    with self.subTest(content=content):
                        path.write_text(content, encoding="utf-8")
                        self.assertEqual(file_dialogs.choose_data_file(None, "Open"), "")
                self.assertEqual(error.call_count, 4)
                dialog.assert_not_called()

    def test_bundled_file_filter_defaults_match_generated_defaults(self) -> None:
        path = Path(__file__).resolve().parents[1] / "src" / "Configs" / "Menudefs" / "extensions.menudef"
        self.assertEqual(path.read_text(encoding="utf-8"), file_dialogs.DEFAULT_EXTENSIONS)

    def test_missing_bundled_and_external_configs_is_an_error(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(app_config.sys, "frozen", True, create=True), \
                 patch.object(app_config, "__file__", str(root / "_internal" / "app_config.py")), \
                 patch.object(app_config, "CONFIGS_DIR", root / "Configs"):
                with self.assertRaises(FileNotFoundError):
                    app_config.prepare_external_configs()

    def test_legacy_constants_are_split_from_function_definitions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            configs = Path(directory) / "Configs"
            functions = configs / "Functiedefs"
            functions.mkdir(parents=True)
            source = functions / "Functies.funcdef"
            source.write_text(
                "# Old mixed definitions\n"
                "LAT @ Meteo = 52.3\n"
                "CO2 @ Air quality = 44.01\n"
                "O₃ @ Air quality = 48.00\n"
                "Adjust(x) @ Maths = [x] + 1\n",
                encoding="utf-8",
            )
            app_config._migrate_legacy_funcdef_constants(configs, set())

            self.assertEqual(set(load_funcdefs(functions)), {"ADJUST"})
            self.assertEqual(
                load_station_constants(configs / "StationDefs" / "Defaults.stationdefault"),
                {"LAT": 52.3},
            )
            self.assertEqual(
                load_constant_definitions(configs / "ConstDefs" / "General.constdef")["CO2"]["body"],
                "44.01",
            )
            self.assertIn(
                "O3 @ Air quality = 48.00",
                (configs / "ConstDefs" / "General.constdef").read_text(encoding="utf-8"),
            )
            self.assertTrue(source.with_name("Functies.funcdef.bak").is_file())

    def test_legacy_values_override_new_bundled_station_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            configs = Path(directory) / "Configs"
            functions = configs / "Functiedefs"
            functions.mkdir(parents=True)
            (functions / "Functies.funcdef").write_text("LAT = 52.3\n", encoding="utf-8")
            defaults = configs / "StationDefs" / "Defaults.stationdefault"
            defaults.parent.mkdir()
            defaults.write_text("LAT = 10\n", encoding="utf-8")

            app_config._migrate_legacy_funcdef_constants(configs, set())

            self.assertEqual(load_station_constants(defaults), {"LAT": 52.3})


if __name__ == "__main__":
    unittest.main()
