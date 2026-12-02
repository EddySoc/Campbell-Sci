from __future__ import annotations

import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import definition_sets
import settings
import viewer
from formulas import save_formulas
from chart_editor import ChartEditor
from pivots import save_pivots


class DefinitionSetTests(unittest.TestCase):
    def setUp(self) -> None:
        self.settings_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.settings_dir.cleanup)
        patcher = patch.object(settings, "_SETTINGS_FILE", Path(self.settings_dir.name) / "settings.json")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_remembered_sets_are_per_logger_and_follow_rename_and_delete(self) -> None:
        root = Path(self.settings_dir.name)
        first, second = root / "first.chtdef", root / "second.chtdef"
        renamed = root / "renamed.chtdef"
        self.assertIsNone(settings.get_definition_set("BM"))
        settings.set_definition_set("bm", first)
        settings.set_definition_set("WX", second)
        settings.set_definition_set("IM", first)
        self.assertEqual(settings.get_definition_set("BM"), str(first.resolve()))
        settings.update_definition_set_paths(first, renamed)
        self.assertEqual(settings.get_definition_set("BM"), str(renamed.resolve()))
        self.assertEqual(settings.get_definition_set("IM"), str(renamed.resolve()))
        self.assertEqual(settings.get_definition_set("WX"), str(second.resolve()))
        settings.update_definition_set_paths(renamed, None)
        self.assertEqual(settings.get_definition_set("BM"), "")
        self.assertEqual(settings.get_definition_set("IM"), "")
        self.assertEqual(settings.get_definition_set("WX"), str(second.resolve()))

    def test_choice_write_failure_preserves_previous_settings(self) -> None:
        settings.set_definition_set("BM", None)
        with patch("settings.os.replace", side_effect=OSError("disk error")):
            with self.assertRaisesRegex(OSError, "disk error"):
                settings.set_definition_set("BM", Path(self.settings_dir.name) / "new.chtdef")
        self.assertEqual(settings.get_definition_set("BM"), "")

    def test_stale_remembered_set_is_ignored_when_no_matching_config_exists(self) -> None:
        missing = Path(self.settings_dir.name) / "missing.chtdef"
        settings.set_definition_set("BM", missing)
        app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
        app.root, app.source, app.logger, app.location = Mock(), Path("BM.dat"), "BM", None
        charts = Path(self.settings_dir.name) / "charts"
        charts.mkdir()
        with patch.object(viewer, "CHARTDEF_DIR", charts), patch("viewer.messagebox.showwarning") as warning:
            app._restore_definition_choice()
        warning.assert_not_called()
        self.assertTrue(app.no_definition_set)
        self.assertIsNone(app.definition_path)
        self.assertEqual(settings.get_definition_set("BM"), str(missing.resolve()))

    def test_bm_file_uses_last_remembered_set_before_logger_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            charts = Path(directory)
            remembered = charts / "BM_HYDRO.chtdef"
            generic = charts / "BM.chtdef"
            remembered.write_text("Hydro;line;time,value;;;0.0;\n", encoding="utf-8")
            generic.write_text("BM;line;time,value;;;0.0;\n", encoding="utf-8")
            settings.set_definition_set("BM", remembered)
            app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
            app.root = Mock()
            app.source = Path("BM_2016_03_30_10_05_29.dat")
            app.logger, app.location = viewer.logger_and_location_from_filename(app.source)
            app._set_definition_title = Mock()

            with patch.object(viewer, "CHARTDEF_DIR", charts):
                app._restore_definition_choice()

            self.assertEqual(app.definition_path, remembered)
            self.assertFalse(app.no_definition_set)

    def test_definition_resolution_uses_station_then_logger_for_timestamped_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            charts = Path(directory)
            station = charts / "WX_GRIM.chtdef"
            generic = charts / "WX.chtdef"
            other_station = charts / "WX_BRA.chtdef"
            for path, name in ((station, "GRIM"), (generic, "WX"), (other_station, "BRA")):
                path.write_text(f"{name};line;time,value;;;0.0;\n", encoding="utf-8")
            settings.set_definition_set("WX", other_station)
            app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
            app.root = Mock()
            app.source = Path("WX_GRIM_2016_03_30_10_05_29.dat")
            app.logger, app.location = viewer.logger_and_location_from_filename(app.source)
            app.root.after.side_effect = lambda _delay, callback: callback()

            with patch.object(viewer, "CHARTDEF_DIR", charts), patch("viewer.messagebox.showwarning") as warning:
                app._restore_definition_choice()
                self.assertEqual(app.definition_path, station)
                self.assertFalse(app.no_definition_set)

                station.write_text("invalid chart definition\n", encoding="utf-8")
                app._restore_definition_choice()
                self.assertEqual(app.definition_path, generic)
                self.assertFalse(app.no_definition_set)
                warning.assert_called_once()

                station.unlink()
                app._restore_definition_choice()
                self.assertEqual(app.definition_path, generic)

                generic.unlink()
                app._restore_definition_choice()
                self.assertIsNone(app.definition_path)
                self.assertTrue(app.no_definition_set)
            self.assertEqual(settings.get_definition_set("WX"), str(other_station.resolve()))

    def test_no_set_shows_raw_charts_and_resolves_each_station_by_name(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            charts = base / "charts"
            charts.mkdir()
            chosen = charts / "BM_BRA.chtdef"
            chosen.write_text("Wind;line;TIMESTAMP,wind;;;0.0;\n", encoding="utf-8")
            (charts / "BM_WIJ.chtdef").write_text("Wind;line;TIMESTAMP,wind;;;0.0;\n", encoding="utf-8")
            (charts / "WX_ZON.chtdef").write_text("Wind;line;TIMESTAMP,wind;;;0.0;\n", encoding="utf-8")
            save_formulas(base / "formulas" / "BM.calcdef", [{"name": "Extra", "expression": "[wind] * 2"}])
            data = pd.DataFrame({"TIMESTAMP": ["2025-01-01", "2025-01-02"],
                                 "RECORD": [1, 2], "wind": [3, 4], "empty": [None, None],
                                 "HOOGTE": [5, 6]})
            data.attrs["header_row_count"] = 0
            with patch.object(viewer, "CHARTDEF_DIR", charts), \
                 patch.object(viewer, "FORMULA_DIR", base / "formulas"), \
                 patch.object(viewer, "PIVOT_DIR", base / "pivots"), \
                 patch.object(viewer, "PIVOT_FORMULA_DIR", base / "pivot_formulas"), \
                 patch.object(viewer, "FUNCTION_DIR", base / "functions"), \
                 patch.object(viewer.CampbellViewer, "_configure_window", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_apply_window_icon", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_activate_window", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_notify_station_fallbacks", lambda self: None):
                root = tk.Tk()
                try:
                    app = viewer.CampbellViewer(root, data, Path("BM_BRA.dat"), "BM")
                    self.assertEqual(settings.get_definition_set("BM"), str(chosen.resolve()))
                    self.assertTrue(app._apply_definition_set(chosen))
                    self.assertEqual(settings.get_definition_set("BM"), str(chosen.resolve()))
                    with patch("viewer.filedialog.askopenfilename", return_value=str(base / "BM_WIJ.dat")), \
                         patch("viewer.read_dat_file", return_value=data), \
                         patch("viewer.set_last_dir"):
                        app._choose_another_file()
                    self.assertEqual(app.definition_path, charts / "BM_WIJ.chtdef")
                    self.assertIn("BM_WIJ", root.title())

                    self.assertTrue(app._use_no_definition_set())
                    names = [app.notebook.tab(tab, "text") for tab in app.notebook.tabs()]
                    self.assertEqual(names[3:], ["wind", "empty", "HOOGTE"])
                    self.assertEqual(len(app.chart_axes[2][1][0].get_lines()), 1)
                    self.assertTrue(app.chart_axes[1][1][0].texts)
                    self.assertEqual(app.calc_columns, [])
                    self.assertEqual(app.pivot_frames, {})
                    self.assertNotIn("Extra", app.chart_data.columns)
                    self.assertEqual(settings.get_definition_set("BM"), "")
                    with patch("viewer.filedialog.askopenfilename", return_value=str(base / "WX_ZON.dat")), \
                         patch("viewer.read_dat_file", return_value=data), \
                         patch("viewer.set_last_dir"):
                        app._choose_another_file()
                    self.assertFalse(app.no_definition_set)
                    with patch("viewer.filedialog.askopenfilename", return_value=str(base / "BM_BRA.dat")), \
                         patch("viewer.read_dat_file", return_value=data), \
                         patch("viewer.set_last_dir"):
                        app._choose_another_file()
                    self.assertFalse(app.no_definition_set)
                    self.assertEqual(app.definition_path, chosen)
                    self.assertEqual(app.station_constants_file,
                                     viewer.station_constants_path("BM", "BRA", viewer.STATION_CONSTANTS_DIR))
                    second_root = tk.Toplevel(root)
                    try:
                        second_app = viewer.CampbellViewer(second_root, data, Path("BM_BRA.dat"), "BM")
                        self.assertEqual(second_app.definition_path, chosen)
                        self.assertEqual(second_app.calc_columns, [])
                    finally:
                        second_root.destroy()
                    with patch.object(ChartEditor, "iconbitmap"):
                        app._open_chart_editor()
                    editor = next(child for child in root.winfo_children() if isinstance(child, ChartEditor))
                    self.assertEqual(editor.loaded_path, chosen)
                    editor.destroy()
                    new_set = charts / "NEW.chtdef"
                    self.assertTrue(app._save_definition_set(new_set, "Raw;line;TIMESTAMP,wind;;;0.0;\n"))
                    self.assertFalse((base / "formulas" / "NEW.calcdef").exists())
                    self.assertTrue((base / "formulas" / "BM.calcdef").exists())
                finally:
                    root.destroy()

    def test_definition_set_manager_lists_only_names_and_copies_all_assets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            charts = root / "ChtDefs"
            formulas = root / "CalcDefs"
            pivots = root / "Pivotdefs"
            pivot_formulas = root / "PivotCalcDefs"
            functions = root / "Functiedefs"
            charts.mkdir()
            formulas.mkdir()
            pivots.mkdir()
            (pivot_formulas / "day").mkdir(parents=True)
            source = charts / "BMold.chtdef"
            source.write_text("chart", encoding="utf-8")
            (charts / "BMold.chtdef.bak").write_text("old chart", encoding="utf-8")
            (charts / "IM.chtdef").write_text("chart", encoding="utf-8")
            (formulas / "BMOLD.calcdef").write_text("formula", encoding="utf-8")
            (pivots / "BMOLD.pivotdef").write_text("pivot", encoding="utf-8")
            (pivot_formulas / "day" / "BMOLD.calcdef").write_text("pivot formula", encoding="utf-8")
            source_functions = functions / "BMOLD"
            source_functions.mkdir(parents=True)
            (source_functions / "Functies.funcdef").write_text("function", encoding="utf-8")

            self.assertEqual([path.stem for path in definition_sets.list_definition_sets(charts)],
                             ["BMold", "IM"])
            self.assertEqual(definition_sets.list_definition_sets(charts)[0], source)
            created = definition_sets.duplicate_definition_set(
                source, "WX_Zon", formulas, pivots, pivot_formulas, functions,
            )

            self.assertEqual(created, charts / "WX_Zon.chtdef")
            self.assertEqual(created.read_text(encoding="utf-8"), "chart")
            self.assertEqual((formulas / "WX_ZON.calcdef").read_text(encoding="utf-8"), "formula")
            self.assertEqual((pivots / "WX_ZON.pivotdef").read_text(encoding="utf-8"), "pivot")
            self.assertEqual(
                (pivot_formulas / "day" / "WX_ZON.calcdef").read_text(encoding="utf-8"),
                "pivot formula",
            )
            self.assertEqual(
                (functions / "WX_ZON" / "Functies.funcdef").read_text(encoding="utf-8"),
                "function",
            )
            with self.assertRaises(FileExistsError):
                definition_sets.duplicate_definition_set(
                    source, "wx_zon", formulas, pivots, pivot_formulas, functions,
                )

    def test_definition_set_manager_filters_by_open_logger(self) -> None:
        import tkinter as tk

        from definition_set_manager import DefinitionSetManager

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            charts = root / "ChtDefs"
            charts.mkdir()
            for name in ("BM_HYDRO", "BM_SOLAR", "WX_BRA", "BM", "IM_ONE"):
                (charts / f"{name}.chtdef").write_text("", encoding="utf-8")
            window = tk.Tk()
            try:
                manager = DefinitionSetManager(
                    window, charts, root / "CalcDefs", root / "Pivotdefs",
                    root / "PivotCalcDefs", root / "Functiedefs",
                    lambda _path: True, lambda _action, _previous, _current: None,
                    logger="bm",
                )
                self.assertEqual([path.stem for path in manager.paths], ["BM_HYDRO", "BM_SOLAR"])
            finally:
                window.destroy()

    def test_manager_adds_first_empty_definition_set_and_loads_it(self) -> None:
        from definition_set_manager import DefinitionSetManager

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            charts = base / "charts"
            data = pd.DataFrame({"TIMESTAMP": ["2025-01-01"], "value": [1.0]})
            data.attrs["header_row_count"] = 0
            with patch.object(viewer, "CHARTDEF_DIR", charts), \
                 patch.object(viewer, "FORMULA_DIR", base / "formulas"), \
                 patch.object(viewer, "PIVOT_DIR", base / "pivots"), \
                 patch.object(viewer, "PIVOT_FORMULA_DIR", base / "pivot_formulas"), \
                 patch.object(viewer, "FUNCTION_DIR", base / "functions"), \
                 patch.object(viewer.CampbellViewer, "_configure_window", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_apply_window_icon", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_activate_window", lambda self: None), \
                 patch.object(viewer.CampbellViewer, "_notify_station_fallbacks", lambda self: None):
                root = tk.Tk()
                try:
                    app = viewer.CampbellViewer(root, data, Path("BM.dat"), "BM")
                    self.assertTrue(app.no_definition_set)
                    manager = DefinitionSetManager(
                        root, charts, base / "formulas", base / "pivots",
                        base / "pivot_formulas", base / "functions",
                        app._apply_definition_set, app._definition_set_changed,
                        on_clear=app._use_no_definition_set, logger="BM",
                    )
                    self.assertEqual(str(manager.add_button.cget("state")), "normal")
                    self.assertEqual(str(manager.load_button.cget("state")), "disabled")
                    with patch.object(manager, "_ask_name", return_value="BM_NEW"):
                        manager.add_button.invoke()
                    created = charts / "BM_NEW.chtdef"
                    self.assertEqual(created.read_text(encoding="utf-8"), "")
                    self.assertTrue((base / "functions" / "BM_NEW" / ".definition-set").is_file())
                    self.assertEqual(manager._selected_path(), created)
                    manager.load_button.invoke()
                    self.assertEqual(app.definition_path, created)
                    self.assertFalse(app.no_definition_set)
                    self.assertEqual(app.calc_columns, [])
                    self.assertEqual(app.pivot_frames, {})
                    self.assertEqual(settings.get_definition_set("BM"), str(created.resolve()))
                    reload_root = tk.Toplevel(root)
                    try:
                        reloaded = viewer.CampbellViewer(reload_root, data, Path("BM.dat"), "BM")
                        self.assertEqual(reloaded.definition_path, created)
                        self.assertFalse(reloaded.no_definition_set)
                    finally:
                        reload_root.destroy()
                finally:
                    root.destroy()

    def test_adding_empty_set_rejects_mismatched_names_and_existing_assets(self) -> None:
        from definition_set_manager import DefinitionSetManager

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            formulas = base / "formulas"
            formulas.mkdir()
            existing = formulas / "BM_TAKEN.calcdef"
            existing.write_text("existing", encoding="utf-8")
            root = tk.Tk()
            try:
                manager = DefinitionSetManager(
                    root, base / "charts", formulas, base / "pivots",
                    base / "pivot_formulas", base / "functions",
                    Mock(return_value=True), Mock(), logger="BM",
                )
                with patch.object(manager, "_ask_name", return_value="WX_NEW"), \
                     patch("definition_set_manager.messagebox.showerror") as error:
                    manager.add_button.invoke()
                    error.assert_called_once()
                with patch.object(manager, "_ask_name", return_value="BM_TAKEN"), \
                     patch("definition_set_manager.messagebox.showerror") as error:
                    manager.add_button.invoke()
                    error.assert_called_once()
                self.assertEqual(existing.read_text(encoding="utf-8"), "existing")
                self.assertFalse((base / "charts" / "BM_TAKEN.chtdef").exists())
            finally:
                root.destroy()

    def test_copy_does_not_change_remembered_active_set(self) -> None:
        first = Path(self.settings_dir.name) / "BM_FIRST.chtdef"
        copied = Path(self.settings_dir.name) / "BM_COPY.chtdef"
        settings.set_definition_set("BM", first)
        app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
        app.definition_path = first
        app._definition_set_changed("add", first, copied)
        self.assertEqual(settings.get_definition_set("BM"), str(first.resolve()))
        self.assertEqual(app.definition_path, first)

    def test_manager_add_still_copies_selected_set(self) -> None:
        from definition_set_manager import DefinitionSetManager

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            charts = base / "charts"
            charts.mkdir()
            source = charts / "BM_FIRST.chtdef"
            source.write_text("original", encoding="utf-8")
            root = tk.Tk()
            try:
                changed = Mock()
                manager = DefinitionSetManager(
                    root, charts, base / "formulas", base / "pivots",
                    base / "pivot_formulas", base / "functions",
                    Mock(return_value=True), changed, initial_path=source, logger="BM",
                )
                with patch.object(manager, "_ask_name", return_value="BM_COPY"):
                    manager.add_button.invoke()
                created = charts / "BM_COPY.chtdef"
                self.assertEqual(created.read_text(encoding="utf-8"), "original")
                self.assertEqual(manager._selected_path(), created)
                changed.assert_called_once_with("add", source, created)
            finally:
                root.destroy()

    def test_definition_set_manager_loads_set_on_double_click(self) -> None:
        from definition_set_manager import DefinitionSetManager

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            charts = root / "ChtDefs"
            charts.mkdir()
            selected = charts / "BM_HYDRO.chtdef"
            other = charts / "BM_SOLAR.chtdef"
            selected.touch()
            other.touch()
            window = tk.Tk()
            loaded: list[Path] = []
            try:
                manager = DefinitionSetManager(
                    window, charts, root / "CalcDefs", root / "Pivotdefs",
                    root / "PivotCalcDefs", root / "Functiedefs",
                    lambda path: loaded.append(path) is None,
                    lambda _action, _previous, _current: None,
                    logger="BM",
                )
                manager.update_idletasks()
                bounds = manager.listbox.bbox(0)
                self.assertIsNotNone(bounds)
                manager._load_double_clicked(
                    Mock(widget=manager.listbox, y=bounds[1] + 1),
                )
                self.assertEqual(loaded, [selected])
                self.assertFalse(manager.winfo_exists())
            finally:
                window.destroy()

    def test_rename_and_delete_remove_every_associated_definition_and_backup(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            charts = root / "ChtDefs"
            formulas = root / "CalcDefs"
            pivots = root / "Pivotdefs"
            pivot_formulas = root / "PivotCalcDefs"
            functions = root / "Functiedefs"
            for path in (charts, formulas, pivots, pivot_formulas / "day", pivot_formulas / "month", functions):
                path.mkdir(parents=True)
            source = charts / "BMold.chtdef"
            source.write_text("chart", encoding="utf-8")
            (charts / "BMold.chtdef.bak").write_text("chart backup", encoding="utf-8")
            (formulas / "BMOLD.calcdef").write_text("formula", encoding="utf-8")
            (formulas / "BMOLD.calcdef.bak").write_text("formula backup", encoding="utf-8")
            (pivots / "BMOLD.pivotdef").write_text("pivot", encoding="utf-8")
            (pivots / "BMOLD.pivotdef.bak").write_text("pivot backup", encoding="utf-8")
            (pivot_formulas / "day" / "BMOLD.calcdef").write_text("day formula", encoding="utf-8")
            (pivot_formulas / "day" / "BMOLD.calcdef.bak").write_text(
                "day formula backup", encoding="utf-8",
            )
            (pivot_formulas / "month" / "BMOLD.calcdef").write_text("month formula", encoding="utf-8")
            function_set = functions / "BMOLD"
            function_set.mkdir()
            (function_set / "catalog.def").write_text("catalog", encoding="utf-8")
            (formulas / "WX_ZON.calcdef").write_text("unrelated", encoding="utf-8")

            renamed = definition_sets.rename_definition_set(
                source, "IM_One", formulas, pivots, pivot_formulas, functions,
            )

            self.assertEqual(renamed, charts / "IM_One.chtdef")
            self.assertFalse(source.exists())
            self.assertTrue((charts / "IM_One.chtdef.bak").is_file())
            self.assertTrue((formulas / "IM_ONE.calcdef.bak").is_file())
            self.assertTrue((pivots / "IM_ONE.pivotdef").is_file())
            self.assertTrue((pivots / "IM_ONE.pivotdef.bak").is_file())
            self.assertTrue((pivot_formulas / "day" / "IM_ONE.calcdef").is_file())
            self.assertTrue((pivot_formulas / "day" / "IM_ONE.calcdef.bak").is_file())
            self.assertTrue((pivot_formulas / "month" / "IM_ONE.calcdef").is_file())
            self.assertTrue((functions / "IM_ONE" / "catalog.def").is_file())

            definition_sets.delete_definition_set(
                renamed, formulas, pivots, pivot_formulas, functions,
            )

            self.assertFalse(renamed.exists())
            self.assertFalse((charts / "IM_One.chtdef.bak").exists())
            self.assertFalse((formulas / "IM_ONE.calcdef.bak").exists())
            self.assertFalse((pivots / "IM_ONE.pivotdef").exists())
            self.assertFalse((pivots / "IM_ONE.pivotdef.bak").exists())
            self.assertFalse((pivot_formulas / "day" / "IM_ONE.calcdef").exists())
            self.assertFalse((pivot_formulas / "day" / "IM_ONE.calcdef.bak").exists())
            self.assertFalse((pivot_formulas / "month" / "IM_ONE.calcdef").exists())
            self.assertFalse((functions / "IM_ONE").exists())
            self.assertEqual((formulas / "WX_ZON.calcdef").read_text(encoding="utf-8"), "unrelated")

    def test_snapshot_rolls_back_after_write_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            a, b = root / "a", root / "b"
            a.write_bytes(b"old a")
            b.write_bytes(b"old b")
            backup = root / "a.bak"
            backup.write_bytes(b"previous backup")
            replace = definition_sets._replace
            calls = 0

            def failing(path: Path, data: bytes | None) -> None:
                nonlocal calls
                calls += 1
                if calls == 4:
                    raise OSError("disk failure")
                replace(path, data)

            with patch.object(definition_sets, "_replace", side_effect=failing):
                with self.assertRaisesRegex(OSError, "disk failure"):
                    definition_sets.write_snapshot({a: b"new a", b: b"new b"})
            self.assertEqual(a.read_bytes(), b"old a")
            self.assertEqual(b.read_bytes(), b"old b")
            self.assertEqual(backup.read_bytes(), b"previous backup")
            self.assertEqual(set(root.iterdir()), {a, b, backup})

    def test_save_as_copies_applies_and_isolates_all_definitions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            logs, formulas = base / "logs", base / "formulas"
            pivots, pivot_formulas, functions = base / "pivots", base / "pivot_formulas", base / "functions"
            logs.mkdir()
            functions.mkdir()
            original = logs / "BM.chtdef"
            original.write_text("Old;line;time,Calc;;;0.0;\n", encoding="utf-8")
            (functions / "Functies.funcdef").write_text("Double(x) = [x] * 2\n", encoding="utf-8")
            (functions / "Functieoverzicht.def").write_text('{"groups": []}\n', encoding="utf-8")
            save_formulas(formulas / "BM.calcdef", [{"name": "Calc", "expression": "Double([X])"}])
            save_pivots(pivots / "BM.pivotdef", [
                {"name": "P", "column": "Calc", "period": "day", "aggregation": "mean"}
            ])
            save_formulas(pivot_formulas / "day" / "BM.calcdef", [{"name": "P2", "expression": "[P] * 2"}])
            data = pd.DataFrame({"time": ["2025-01-01", "2025-01-02"], "X": [1, 3]})
            data.attrs["header_row_count"] = 0
            with patch.object(viewer, "CHARTDEF_DIR", logs), patch.object(viewer, "FORMULA_DIR", formulas), \
                    patch.object(viewer, "PIVOT_DIR", pivots), patch.object(viewer, "PIVOT_FORMULA_DIR", pivot_formulas), \
                    patch.object(viewer, "FUNCTION_DIR", functions), \
                    patch.object(viewer.CampbellViewer, "_configure_window", lambda self: self.root.geometry("700x400")), \
                    patch.object(viewer.CampbellViewer, "_apply_window_icon", lambda self: None), \
                    patch.object(viewer.CampbellViewer, "_activate_window", lambda self: None):
                root = tk.Tk()
                try:
                    app = viewer.CampbellViewer(root, data, Path("BM.dat"), "BM")
                    root.update()
                    self.assertEqual(app.chart_data["Calc"].tolist(), [2, 6])
                    self.assertEqual(app.pivot_frames["day"]["P2"].tolist(), [4, 12])
                    save_formulas(formulas / "BM_BRA.calcdef",
                                  [{"name": "Calc", "expression": "Double([X]) + 1"}])
                    location_root = tk.Toplevel(root)
                    try:
                        location_app = viewer.CampbellViewer(location_root, data, Path("BM_BRA.dat"), "BM")
                        before_formula = (formulas / "BM.calcdef").read_bytes()
                        self.assertEqual(location_app.definition_path, original)
                        self.assertTrue(location_app._save_definition_set(
                            original, original.read_text(encoding="utf-8")))
                        self.assertEqual((formulas / "BM.calcdef").read_bytes(), before_formula)
                    finally:
                        location_root.destroy()
                    with patch.object(ChartEditor, "iconbitmap"):
                        app._open_chart_editor()
                    editor = next(child for child in root.winfo_children() if isinstance(child, ChartEditor))
                    copy = logs / "CUSTOM.chtdef"
                    with patch("chart_editor.filedialog.asksaveasfilename", return_value=str(copy)):
                        editor._save(save_as=True)
                    root.update()
                    self.assertEqual(app.definition_path, copy)
                    self.assertTrue(original.is_file())
                    self.assertTrue((formulas / "CUSTOM.calcdef").is_file())
                    self.assertTrue((pivots / "CUSTOM.pivotdef").is_file())
                    self.assertTrue((pivot_formulas / "day" / "CUSTOM.calcdef").is_file())
                    self.assertFalse((functions / "CUSTOM" / "Functies.funcdef").exists())
                    self.assertTrue((functions / "CUSTOM" / "Functieoverzicht.def").is_file())
                    (functions / "Functies.funcdef").write_text("Double(x) = [x] * 99\n", encoding="utf-8")
                    app._reload_formulas()
                    self.assertEqual(app.chart_data["Calc"].tolist(), [99, 297])
                    self.assertEqual(app.pivot_frames["day"]["P2"].tolist(), [198, 594])
                    second_root = tk.Toplevel(root)
                    try:
                        second_app = viewer.CampbellViewer(second_root, data, Path("BM.dat"), "BM")
                        self.assertEqual(second_app.definition_path, copy)
                        self.assertEqual(second_app.chart_data["Calc"].tolist(), [99, 297])
                    finally:
                        second_root.destroy()
                    before = copy.read_bytes()
                    with self.assertRaises(ValueError):
                        app._save_definition_set(copy, "broken\n")
                    self.assertEqual(copy.read_bytes(), before)
                    with patch("viewer.messagebox.askyesno", return_value=False) as confirm:
                        self.assertFalse(app._save_definition_set(original, "Replacement;line;time,X;;;0.0;\n"))
                    confirm.assert_called_once()
                    self.assertTrue(original.read_text(encoding="utf-8").startswith("Old;"))

                    bras = logs / "BRAS.chtdef"
                    bras.write_text("Data;line;time,X;;;0.0;\n", encoding="utf-8")
                    editor = ChartEditor(root, list(app.chart_data.columns), "BM", logs,
                                          initial_path=copy, on_opened=app._editor_opened_definition_set)
                    with patch("chart_editor.filedialog.askopenfilename", return_value=str(bras)):
                        editor._open()
                    self.assertEqual(editor.loaded_path, bras)
                    self.assertEqual(app.definition_path, bras)
                    self.assertEqual(editor.selected.get(0, "end"), ("X",))
                    editor.destroy()
                    self.assertNotIn("Calc", app.chart_data.columns)
                    self.assertEqual(app.pivot_frames, {})
                    self.assertEqual(viewer.load_funcdefs(functions)["DOUBLE"]["body"], "[x] * 99")
                    stale = formulas / "NEW.calcdef"
                    stale.write_text("Old;[X]\n", encoding="utf-8")
                    with patch("viewer.messagebox.askyesno", return_value=True) as confirm:
                        self.assertTrue(app._save_definition_set(logs / "NEW.chtdef", "Data;line;time,X;;;0.0;\n"))
                    confirm.assert_called_once()
                    self.assertFalse(stale.exists())
                    self.assertTrue(stale.with_name(stale.name + ".bak").is_file())
                    self.assertTrue((functions / "NEW" / ".definition-set").is_file())
                    invalid = logs / "BAD.chtdef"
                    invalid.write_text("broken\n", encoding="utf-8")
                    with patch("viewer.messagebox.showerror") as error:
                        self.assertFalse(app._apply_definition_set(invalid))
                        error.assert_called_once()
                    self.assertEqual(app.definition_path, bras)
                    with patch.object(app, "_reload_formulas", side_effect=[OSError("read error"), None]) as refresh, \
                            patch("viewer.messagebox.showerror") as error:
                        self.assertFalse(app._apply_definition_set(copy))
                        self.assertEqual(refresh.call_count, 2)
                        error.assert_called_once()
                    self.assertEqual(app.definition_path, bras)
                finally:
                    root.destroy()
