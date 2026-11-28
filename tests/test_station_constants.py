from __future__ import annotations

import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch
from unittest.mock import Mock

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from formulas import evaluate_formula
from constant_definitions import load_constant_definitions
from constant_definitions_editor import GeneralConstantsEditor
from station_constants import (
    load_station_constants,
    load_station_macros,
    save_station_constants,
    station_constants_path,
    station_defaults_path,
)
from station_constants_editor import StationConstantsEditor
import viewer


class StationConstantsTests(unittest.TestCase):
    def _start_cell_edit(self, editor: StationConstantsEditor, name: str, column: str) -> None:
        editor.update_idletasks()
        bounds = editor.table.bbox(name, column)
        self.assertTrue(bounds)
        editor._edit_cell(Mock(
            widget=editor.table,
            x=bounds[0] + bounds[2] // 2,
            y=bounds[1] + bounds[3] // 2,
        ))
        self.assertIsNotNone(editor._cell_editor)

    def _edit_cell(
        self, editor: StationConstantsEditor, name: str, column: str, value: str,
    ) -> None:
        self._start_cell_edit(editor, name, column)
        assert editor._cell_editor is not None
        editor._cell_editor.delete(0, "end")
        editor._cell_editor.insert(0, value)
        self.assertTrue(editor._commit_cell_editor())

    def test_station_and_logger_profiles_are_loaded_with_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "functions"
            functions.mkdir()
            logger_file = station_defaults_path("WX", root)
            station_file = station_constants_path("WX", "WIJ", root)
            self.assertEqual(logger_file, root / "WX.stationdef")
            save_station_constants(logger_file, {"LAT": 50, "LON": 4, "UTC": 1})
            save_station_constants(station_file, {"LAT": 52, "LON": 5})
            macros, fallback = load_station_macros(functions, station_file, logger_defaults_file=logger_file)
            self.assertEqual((macros["LAT"]["body"], macros["LON"]["body"]), ("52.0", "5.0"))
            self.assertEqual(macros["UTC"]["body"], "1.0")
            self.assertEqual(fallback, ["UTC"])

            station_file.unlink()
            macros, fallback = load_station_macros(functions, station_file, logger_defaults_file=logger_file)
            self.assertEqual((macros["LAT"]["body"], macros["LON"]["body"]), ("50.0", "4.0"))
            self.assertEqual(set(fallback), {"LAT", "LON", "UTC"})
            no_location, _ = load_station_macros(functions, logger_file, logger_defaults_file=logger_file)
            self.assertEqual(no_location["LAT"]["body"], "50.0")

    def test_legacy_logger_defaults_are_used_only_when_new_file_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "functions"
            functions.mkdir()
            logger_file = station_defaults_path("WX", root)
            save_station_constants(logger_file.with_suffix(".stationdefault"), {"LAT": 40, "OLD": 1})
            station_file = station_constants_path("WX", "WIJ", root)
            macros, _ = load_station_macros(functions, station_file, logger_defaults_file=logger_file)
            self.assertEqual(macros["LAT"]["body"], "40.0")
            save_station_constants(logger_file, {"LAT": 50})
            macros, _ = load_station_macros(functions, station_file, logger_defaults_file=logger_file)
            self.assertEqual(macros["LAT"]["body"], "50.0")
            self.assertNotIn("OLD", macros)

    def test_missing_station_file_shows_the_logger_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
            app.root = Mock()
            app.logger, app.location = "WX", "WIJ"
            app.station_constants_file = station_constants_path("WX", "WIJ", root)
            app.station_logger_defaults_file = station_defaults_path("WX", root)
            app.station_fallbacks = ["LAT"]
            app._notified_station_fallbacks = set()
            app._station_profile_notified = False
            save_station_constants(app.station_logger_defaults_file, {"LAT": 50})
            with patch("viewer.messagebox.showwarning") as warning:
                app._notify_station_fallbacks()
                app._notify_station_fallbacks()
            warning.assert_called_once()
            self.assertIn("WX_WIJ.stationdef", warning.call_args.args[1])
            self.assertIn("WX.stationdef", warning.call_args.args[1])
            app.station_logger_defaults_file.unlink()
            app._station_profile_notified = False
            with patch("viewer.messagebox.showwarning") as warning:
                app._notify_station_fallbacks()
            self.assertIn("gedeelde", warning.call_args.args[1])
            app.location = None
            app.station_constants_file = station_constants_path("WX", None, root)
            app.station_fallbacks = []
            with patch("viewer.messagebox.showwarning") as warning:
                app._notify_station_fallbacks()
            warning.assert_not_called()

    def test_opening_another_station_reloads_profile_and_schedules_warning(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "functions"
            functions.mkdir()
            logger_file = station_defaults_path("WX", root)
            save_station_constants(logger_file, {"LAT": 50})
            save_station_constants(station_constants_path("WX", "WIJ", root), {"LAT": 52})
            app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
            app.root, app.file_label, app.status, app.notebook = Mock(), Mock(), Mock(), Mock()
            app._notified_station_fallbacks = set()
            app._restore_definition_choice = Mock()
            app._populate_tabs = Mock()
            data = pd.DataFrame({"TIMESTAMP": ["2026-01-01"], "x": [1]})
            with patch.object(viewer, "STATION_CONSTANTS_DIR", root), \
                 patch.object(viewer, "FUNCTION_DIR", functions), \
                 patch.object(viewer, "GENERAL_CONSTANTS_FILE", root / "General.constdef"), \
                 patch.object(viewer, "STATION_DEFAULTS_FILE", root / "Defaults.stationdefault"), \
                 patch("viewer.filedialog.askopenfilename", side_effect=["WX_WIJ.dat", "WX_ZON.dat"]), \
                 patch("viewer.read_dat_file", return_value=data), \
                 patch("viewer.set_last_dir"):
                app._choose_another_file()
                self.assertEqual(app._load_station_macros()["LAT"]["body"], "52.0")
                app._choose_another_file()
                self.assertEqual(app._load_station_macros()["LAT"]["body"], "50.0")
                self.assertEqual(app.station_constants_file, root / "WX_ZON.stationdef")
                self.assertEqual(app.root.after.call_count, 2)
                self.assertEqual(app.root.after.call_args.args[1], app._notify_station_fallbacks)
                with patch("viewer.messagebox.showwarning") as warning:
                    app._notify_station_fallbacks()
                self.assertIn("WX_ZON.stationdef", warning.call_args.args[1])

    def test_double_click_edits_station_and_logger_default_and_saves_both(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "functions"
            functions.mkdir()
            logger_file = station_defaults_path("WX", root)
            legacy = logger_file.with_suffix(".stationdefault")
            save_station_constants(legacy, {"LAT": 50, "LON": 4})
            save_station_constants(root / "Defaults.stationdefault", {"UTC": 1})
            station_file = station_constants_path("WX", "WIJ", root)
            save_station_constants(station_file, {"LAT": 52})
            app = tk.Tk()
            editor = StationConstantsEditor(
                app, station_file, functions,
                root / "General.constdef", root / "Defaults.stationdefault",
                station_logger_defaults_file=logger_file,
            )
            try:
                app.update()
                self.assertEqual(
                    tuple(editor.table["columns"]),
                    ("name", "logger_default", "station_default"),
                )
                self.assertEqual(editor.table.set("LAT", "station_default"), "52")
                self.assertEqual(editor.table.set("LAT", "logger_default"), "50")
                self.assertFalse(editor.table.exists("UTC"))
                with patch("station_constants_editor.messagebox.showerror") as show_error:
                    self._start_cell_edit(editor, "LON", "logger_default")
                    assert editor._cell_editor is not None
                    editor._cell_editor.insert(0, "nan")
                    self.assertFalse(editor._commit_cell_editor())
                    show_error.assert_called_once()
                    self.assertEqual(editor.table.set("LON", "logger_default"), "4")
                    editor._cell_editor.delete(0, "end")
                    editor._cell_editor.insert(0, "6")
                    self.assertTrue(editor._commit_cell_editor())
                self._edit_cell(editor, "LAT", "station_default", "53")
                editor._save()
                self.assertEqual(load_station_constants(logger_file), {"LAT": 50, "LON": 6})
                self.assertEqual(load_station_constants(station_file), {"LAT": 53})
                self.assertEqual(load_station_constants(legacy), {"LAT": 50, "LON": 4})
            finally:
                editor.destroy()
                app.destroy()

    def test_set_value_requires_selection_and_edits_selected_constant(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            station_file = root / "BM_FieldA.stationdef"
            save_station_constants(station_file, {"LAT": 50})
            app = tk.Tk()
            editor = StationConstantsEditor(
                app, station_file, functions, root / "General.constdef",
                root / "Defaults.stationdefault",
            )
            try:
                with patch("station_constants_editor.messagebox.showinfo") as info, \
                     patch("station_constants_editor.simpledialog.askstring", return_value="52") as prompt:
                    editor.set_value_button.invoke()
                    info.assert_called_once()
                    prompt.assert_not_called()
                    editor.table.selection_set("LAT")
                    editor.set_value_button.invoke()
                    self.assertEqual(editor.table.set("LAT", "station_default"), "52")
                    self.assertEqual(editor.table.selection(), ("LAT",))
                    prompt.assert_called_once()
            finally:
                editor.destroy()
                app.destroy()

    def test_general_constants_cannot_conflict_with_logger_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            station_dir = root / "StationDefs"
            global_defaults = station_dir / "Defaults.stationdefault"
            save_station_constants(station_defaults_path("BM", station_dir), {"CO2": 1})
            general_file = root / "ConstDefs" / "General.constdef"
            app = tk.Tk()
            editor = GeneralConstantsEditor(
                app, general_file, functions, global_defaults, station_dir,
            )
            try:
                editor.text.delete("1.0", "end")
                editor.text.insert("1.0", "CO2 = 2\n")
                with patch("constant_definitions_editor.messagebox.showerror") as show_error:
                    editor._save()
                show_error.assert_called_once()
                self.assertFalse(general_file.exists())
            finally:
                editor.destroy()
                app.destroy()

    def test_logger_file_without_location_is_not_saved_twice(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            logger_file = station_defaults_path("WX", root)
            self.assertEqual(logger_file, station_constants_path("WX", None, root))
            save_station_constants(logger_file, {"LAT": 50})
            app = tk.Tk()
            editor = StationConstantsEditor(
                app, logger_file, functions, root / "General.constdef",
                root / "Defaults.stationdefault", station_logger_defaults_file=logger_file,
            )
            try:
                app.update()
                self.assertEqual(editor.table.set("LAT", "station_default"), "50")
                self.assertEqual(editor.table.set("LAT", "logger_default"), "50")
                self._edit_cell(editor, "LAT", "logger_default", "52")
                self.assertEqual(editor.table.set("LAT", "station_default"), "52")
                editor._save()
                self.assertEqual(load_station_constants(logger_file), {"LAT": 52})
            finally:
                editor.destroy()
                app.destroy()

    def test_use_logger_defaults_button_copies_logger_defaults_to_station_profile(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            station_dir = root / "StationDefs"
            defaults_file = station_dir / "Defaults.stationdefault"
            station_file = station_dir / "BM_FieldA.stationdef"
            logger_defaults_file = station_defaults_path("BM", station_dir)
            save_station_constants(defaults_file, {"LAT": 50.0, "UTC": 1, "ZERO": 0})
            save_station_constants(logger_defaults_file, {"LAT": 52.3})
            save_station_constants(station_file, {"LAT": 49, "LOCAL": 7})
            app = tk.Tk()
            editor = StationConstantsEditor(
                app, station_file, functions, root / "ConstDefs" / "General.constdef",
                defaults_file, station_logger_defaults_file=logger_defaults_file,
            )
            try:
                app.update()
                self.assertEqual(editor.table.set("LAT", "station_default"), "49")
                self.assertEqual(editor.table.set("LAT", "logger_default"), "52.3")
                self.assertFalse(editor.table.exists("UTC"))
                self.assertFalse(editor.table.exists("ZERO"))
                editor.use_default_button.invoke()
                self.assertEqual(editor.table.set("LAT", "station_default"), "52.3")
                self.assertEqual(editor.table.set("LOCAL", "station_default"), "7")
                editor._save()
                self.assertTrue(station_file.is_file())
                self.assertEqual(load_station_constants(station_file), {"LAT": 52.3, "LOCAL": 7})
                macros, fallbacks = load_station_macros(
                    functions,
                    station_file,
                    station_defaults_file=defaults_file,
                    logger_defaults_file=logger_defaults_file,
                )
                self.assertEqual(set(fallbacks), {"UTC", "ZERO"})
                self.assertEqual(macros["LAT"]["body"], "52.3")
            finally:
                app.destroy()

    def test_use_logger_defaults_after_edit_and_without_logger_defaults(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            defaults_file = root / "Defaults.stationdefault"
            station_file = root / "BM_FieldA.stationdef"
            logger_file = station_defaults_path("BM", root)
            app = tk.Tk()
            editor = StationConstantsEditor(
                app, station_file, functions, root / "General.constdef", defaults_file,
                station_logger_defaults_file=logger_file,
            )
            try:
                with patch("station_constants_editor.messagebox.showinfo") as info:
                    editor.use_default_button.invoke()
                info.assert_called_once()
                self.assertFalse(station_file.exists())
                save_station_constants(defaults_file, {"LAT": 51.25, "UTC": 1})
                save_station_constants(logger_file, {"LAT": 52})
                editor._reload_defaults()
                editor.table.selection_set("LAT")
                editor.use_default_button.invoke()
                self.assertEqual(editor.table.selection(), ("LAT",))
                self.assertEqual(editor.table.set("LAT", "station_default"), "52")
                self.assertFalse(editor.table.exists("UTC"))
                editor._save()
                self.assertEqual(load_station_constants(station_file), {"LAT": 52})
            finally:
                app.destroy()

    def test_clearing_station_value_restores_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            station_dir = root / "StationDefs"
            defaults_file = station_dir / "Defaults.stationdefault"
            station_file = station_dir / "BM_FieldA.stationdef"
            save_station_constants(defaults_file, {"LAT": 52.3})
            save_station_constants(station_file, {"LAT": 49.0})
            app = tk.Tk()
            editor = StationConstantsEditor(
                app, station_file, functions, root / "ConstDefs" / "General.constdef",
                defaults_file,
            )
            try:
                app.update()
                editor.table.selection_set("LAT")
                editor.clear_override_button.invoke()
                self.assertFalse(editor.table.exists("LAT"))
                editor._save()
                macros, fallbacks = load_station_macros(
                    functions, station_file, station_defaults_file=defaults_file,
                )
                self.assertEqual(fallbacks, ["LAT"])
                self.assertEqual(macros["LAT"]["body"], "52.3")
            finally:
                app.destroy()

    def test_clearing_logger_default_leaves_global_fallback_active(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            station_dir = root / "StationDefs"
            defaults_file = station_dir / "Defaults.stationdefault"
            logger_defaults_file = station_defaults_path("BM", station_dir)
            station_file = station_constants_path("BM", "FieldA", station_dir)
            save_station_constants(defaults_file, {"ELEVATION": 10})
            save_station_constants(logger_defaults_file, {"ELEVATION": 12})
            app = tk.Tk()
            editor = StationConstantsEditor(
                app, station_file, functions, root / "ConstDefs" / "General.constdef",
                defaults_file, station_logger_defaults_file=logger_defaults_file,
            )
            try:
                app.update()
                self.assertEqual(editor.table.set("ELEVATION", "logger_default"), "12")
                self._edit_cell(editor, "ELEVATION", "logger_default", "")
                self.assertFalse(editor.table.exists("ELEVATION"))
                editor._save()
                self.assertEqual(load_station_constants(logger_defaults_file), {})
                self.assertEqual(load_station_constants(defaults_file), {"ELEVATION": 10})
                macros, fallbacks = load_station_macros(
                    functions, station_file, station_defaults_file=defaults_file,
                )
                self.assertEqual(fallbacks, ["ELEVATION"])
                self.assertEqual(macros["ELEVATION"]["body"], "10.0")
            finally:
                editor.destroy()
                app.destroy()

    def test_adding_station_constant_focuses_name_then_value_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            app = tk.Tk()
            editor = StationConstantsEditor(
                app, root / "StationDefs" / "BM_FieldA.stationdef", functions,
                root / "ConstDefs" / "General.constdef",
                root / "StationDefs" / "Defaults.stationdefault",
            )
            focus_results: list[bool] = []

            def submit_dialog() -> None:
                dialog = next(
                    (child for child in editor.winfo_children()
                     if isinstance(child, tk.Toplevel) and child.winfo_viewable()),
                    None,
                )
                if dialog is None:
                    app.after(10, submit_dialog)
                    return

                def find_entry(parent: tk.Misc) -> tk.Entry | None:
                    for child in parent.winfo_children():
                        if isinstance(child, tk.Entry):
                            return child
                        entry = find_entry(child)
                        if entry is not None:
                            return entry
                    return None

                entry = find_entry(dialog)
                if entry is None:
                    app.after(10, submit_dialog)
                    return
                focus_results.append(dialog.focus_get() is entry)
                entry.insert(0, "NewValue" if len(focus_results) == 1 else "12.5")
                dialog.ok()
                if len(focus_results) == 1:
                    app.after(50, submit_dialog)

            try:
                app.update()
                app.after(50, submit_dialog)
                editor._add()
                app.update()
                self.assertEqual(focus_results, [True, True])
                self.assertEqual(editor.values, {"NEWVALUE": 12.5})
            finally:
                editor.destroy()
                app.destroy()

    def test_constants_override_shared_values_and_fall_back_per_station(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            (functions / "Functies.funcdef").write_text(
                "Adjusted(x) = [x] + 1\n", encoding="utf-8",
            )
            general_file = root / "ConstDefs" / "General.constdef"
            general_file.parent.mkdir()
            general_file.write_text("CO2 @ Air quality = 44.01\n", encoding="utf-8")
            defaults_file = root / "StationDefs" / "Defaults.stationdefault"
            save_station_constants(defaults_file, {"Elevation": 10, "LAT": 52.3})
            logger_defaults_file = station_defaults_path("BM", root / "StationDefs")
            save_station_constants(logger_defaults_file, {"LAT": 53.1})
            station_file = station_constants_path("BM", "FieldA", root / "StationDefs")
            save_station_constants(station_file, {"elevation": 45.5, "Latitude": 51.2})

            macros, fallbacks = load_station_macros(
                functions, station_file, general_file, defaults_file, logger_defaults_file,
            )
            data = pd.DataFrame({"time": ["2026-01-01"]})

            self.assertEqual(fallbacks, ["LAT"])
            self.assertEqual(macros["LAT"]["body"], "53.1")
            self.assertAlmostEqual(
                evaluate_formula("Elevation + Latitude + CO2", data, 0, macros).iloc[0],
                140.71,
            )
            self.assertEqual(load_station_constants(station_file), {
                "ELEVATION": 45.5,
                "LATITUDE": 51.2,
            })
            self.assertEqual(load_constant_definitions(general_file)["CO2"]["body"], "44.01")

    def test_station_values_cannot_override_general_constants(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            functions = root / "Functiedefs"
            functions.mkdir()
            (functions / "Functies.funcdef").write_text("Adjusted(x) = [x]\n", encoding="utf-8")
            general_file = root / "General.constdef"
            general_file.write_text("CO2 = 44.01\n", encoding="utf-8")
            station_file = station_constants_path("BM", "FieldA", root / "StationDefs")
            save_station_constants(station_file, {"CO2": 1})
            with self.assertRaises(ValueError):
                load_station_macros(functions, station_file, general_file)

    def test_station_profiles_use_logger_and_location(self) -> None:
        directory = Path("StationDefs")
        self.assertNotEqual(
            station_constants_path("BM", "FieldA", directory),
            station_constants_path("BM", "FieldB", directory),
        )
        self.assertEqual(station_defaults_path("WX_ZON", directory), directory / "WX_ZON.stationdef")

    def test_station_file_rejects_functions_and_duplicate_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "BM_FieldA.stationdef"
            path.write_text("ADJUST(x) = x + 1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "alleen constanten"):
                load_station_constants(path)
            path.write_text("Elevation = 10\nELEVATION = 20\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "dubbel"):
                load_station_constants(path)


if __name__ == "__main__":
    unittest.main()
