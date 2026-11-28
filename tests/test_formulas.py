from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from formula_editor import FormulaEditor
from formulas import FormulaError, apply_formulas, evaluate_formula, formula_path, function_help, load_formulas, load_funcdefs
from function_catalog import CATALOG_NAME, include_unlisted, load_catalog, save_catalog, sync_catalog
from pivots import calculate_pivots, load_pivots
from station_constants import load_station_macros, station_constants_path

CONFIG = Path(__file__).resolve().parents[1] / "src" / "Configs"
GENERAL_CONSTANTS = CONFIG / "ConstDefs" / "General.constdef"
STATION_DEFAULTS = CONFIG / "StationDefs" / "Defaults.stationdefault"


def load_config_macros(logger: str = "BM", location: str | None = None) -> dict:
    station_file = station_constants_path(logger, location, CONFIG / "StationDefs")
    macros, _fallbacks = load_station_macros(
        CONFIG / "Functiedefs",
        station_file,
        GENERAL_CONSTANTS,
        STATION_DEFAULTS,
    )
    return macros


class FormulaMigrationTests(unittest.TestCase):
    def test_legacy_formula_loads_but_new_writes_use_caldef(self) -> None:
        for extension in (".caldef", ".formuladef"):
            with self.subTest(extension=extension), tempfile.TemporaryDirectory() as directory:
                base = Path(directory)
                (base / f"BM{extension}").write_text("Legacy;[X] * 2\n", encoding="utf-8")
                self.assertEqual(formula_path("BM", None, base), base / "BM.calcdef")
                self.assertEqual(load_formulas("BM", None, base), [
                    {"name": "Legacy", "expression": "[X] * 2"},
                ])

    def test_eto_fao56_hourly_reference_and_half_hour_rate(self) -> None:
        # FAO-56 chapter 4, example 19: daytime ETo is approximately 0.63 mm/hour.
        data = pd.DataFrame({
            "time": ["2025-01-01 14:00", "2025-01-01 14:30", "2025-01-01 15:00"],
            "temperature": [38, 38, None], "humidity": [52, 52, 52],
            "wind": [3.3, 3.3, 3.3], "net": [1.749 / 0.0036] * 3, "soil": [0.175 / 0.0036] * 3,
        })
        formula = "ETO_FAO56([temperature]; [humidity]; [wind]; [net]; [soil]; 2; 8)"
        values = evaluate_formula(formula, data, 0)
        self.assertAlmostEqual(values.iloc[0] * 3600, 0.63, delta=0.01)
        self.assertAlmostEqual(values.iloc[1], values.iloc[0], places=12)
        self.assertTrue(pd.isna(values.iloc[2]))
        data["measured"] = [0.0002, 0.0001, 0.0001]
        calculated, names, errors = apply_formulas(data, [
            {"name": "ETo_calc", "expression": formula},
            {"name": "ETo_difference", "expression": "[measured] - [ETo_calc]"},
        ], 0)
        self.assertEqual(errors, [])
        self.assertEqual(names, ["ETo_calc", "ETo_difference"])
        self.assertAlmostEqual(calculated["ETo_difference"].iloc[0], 0.0002 - values.iloc[0])

    def test_eto_fao56_wind_height_negative_output_and_invalid_inputs(self) -> None:
        data = pd.DataFrame({"time": ["2025-01-01 00:00", "2025-01-01 00:30"]})
        wind10 = 2 * math.log(67.8 * 10 - 5.42) / math.log(67.8 * 2 - 5.42)
        at_two = evaluate_formula("ETO_FAO56(20; 50; 2; 100; 20; 2; 10)", data, 0)
        at_ten = evaluate_formula(f"ETO_FAO56(20; 50; {wind10}; 100; 20; 10; 10)", data, 0)
        self.assertAlmostEqual(at_two.iloc[0], at_ten.iloc[0], delta=1e-12)
        night = evaluate_formula("ETO_FAO56(20; 100; 0; -100; 0; 2; 10)", data, 0)
        self.assertLess(night.iloc[0], 0)
        for expression, message in [
            ("ETO_FAO56(20; 101; 2; 100; 20; 2; 10)", "vochtigheid"),
            ("ETO_FAO56(20; 50; -1; 100; 20; 2; 10)", "windsnelheid"),
            ("ETO_FAO56(20; 50; 2; 100; 20; 0; 10)", "windmeethoogte"),
            ("ETO_FAO56(-240; 50; 2; 100; 20; 2; 10)", "temperatuur"),
            ("ETO_FAO56(20; 50; 2; 100; 20; 2; 50000)", "hoogte"),
        ]:
            with self.subTest(expression=expression), self.assertRaisesRegex(FormulaError, message):
                evaluate_formula(expression, data, 0)
        data["bad_wind"] = [2, float("inf")]
        with self.assertRaisesRegex(FormulaError, "niet-eindige"):
            evaluate_formula("ETO_FAO56(20; 50; [bad_wind]; 100; 20; 2; 10)", data, 0)
        with self.assertRaises(FormulaError):
            evaluate_formula("ETO_FAO56(20)", data, 0)

    def test_dew_point_uses_temperature_and_relative_humidity(self) -> None:
        macros = load_config_macros()
        data = pd.DataFrame({
            "time": ["unit", "processing", "2025-01-01", "2025-01-02", "2025-01-03", "2025-01-04"],
            "temperature": ["C", "Avg", 20, 20, 20, None],
            "humidity": ["%", "Avg", 50, 100, 0, 50],
        })
        values = evaluate_formula("DauwPunt([temperature]; [humidity])", data, 2, macros)
        self.assertAlmostEqual(values.iloc[0], 9.25, places=2)
        self.assertAlmostEqual(values.iloc[1], 20, places=6)
        self.assertTrue(pd.isna(values.iloc[2]))
        self.assertTrue(pd.isna(values.iloc[3]))

    def test_sunshine_is_summed_per_day_in_pivot(self) -> None:
        data = pd.DataFrame({
            "TIMESTAMP": ["units", "processing", "2025-06-01 10:00", "2025-06-01 10:30",
                          "2025-06-02 10:00", "2025-06-02 10:30"],
            "Solar_Rad_Avg": ["W/m2", "Avg", 200, 50, 150, 300],
            **{name: ["units", "Avg", 1, 2, 3, 4] for name in (
                "Temp_02_m_Avg", "Temp_24_m_Avg", "IR_R_R_Avg", "IR_R_I_Avg",
                "Temp_40_m_Avg", "R_H_02_m_Avg", "R_H_24_m_Avg", "R_H_40_m_Avg",
                "T_Fall_1_Tot", "T_Fall_2_Tot", "Wind_40_m", "lfWet(1)", "lfWet(2)", "lfWet(3)"
            )},
        })
        macros = load_config_macros()
        formulas = load_formulas("BM_SOLAR", None, CONFIG / "CalcDefs")
        calculated, _, errors = apply_formulas(data, formulas, 2, macros)
        self.assertEqual(errors, [])
        self.assertEqual(calculated["Zoninterval"].iloc[2:].tolist(), [0.5, 0.0, 0.5, 0.5])
        definitions = load_pivots(CONFIG / "Pivotdefs" / "BM_SOLAR.pivotdef")
        day = calculate_pivots(calculated, 2, definitions)["day"]
        self.assertEqual(day["Uren_Zon"].tolist(), [0.5, 1.0])
        pivot_formulas = load_formulas("BM_SOLAR", None, CONFIG / "PivotCalcDefs" / "day")
        result, _, errors = apply_formulas(day, pivot_formulas, 0, macros)
        self.assertEqual(errors, [])
        self.assertTrue(result["Zonpercentage"].between(0, 100).all())

    def test_missing_sunshine_input_does_not_remove_other_pivots(self) -> None:
        import tkinter as tk
        import viewer
        from pivots import save_pivots

        data = pd.DataFrame({
            "TIMESTAMP": ["2025-06-01 10:00", "2025-06-01 10:30"],
            "Temp_02_m_Avg": [10, 12], "lfWet(1)": [1, 2],
            "lfWet(2)": [1, 2], "lfWet(3)": [1, 2],
        })
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            definition = base / "ChtDefs" / "BM_TEST.chtdef"
            save_pivots(base / "Pivotdefs" / "BM_TEST.pivotdef", [
                {"name": "Uren_Zon", "column": "Zoninterval", "period": "day", "aggregation": "sum"},
                {"name": "Temp Day Min", "column": "Temp_02_m_Avg", "period": "day", "aggregation": "min"},
            ])
            root = tk.Tk()
            root.withdraw()
            try:
                app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
                app.root, app.data, app.header_row_count = root, data, 0
                app.logger, app.location = "BM", None
                app.definition_path = definition
                app.no_definition_set = False
                app.chart_data = data
                app._load_station_macros = lambda _errors=None: {}
                with patch.object(viewer, "PIVOT_DIR", base / "Pivotdefs"), \
                        patch.object(viewer, "PIVOT_FORMULA_DIR", base / "PivotCalcDefs"):
                    app._compute_pivots()
                self.assertEqual(app.pivot_frames["day"]["Temp Day Min"].tolist(), [10])
                self.assertNotIn("Uren_Zon", app.pivot_frames["day"])
                with patch("viewer.messagebox.showwarning") as warning:
                    root.update()
                    root.after(300, root.quit)
                    root.mainloop()
                    warning.assert_called_once()
                    self.assertIn("Zoninterval", warning.call_args.args[1])
            finally:
                root.destroy()

    def test_leaf_temperature_and_removed_daily_functions(self) -> None:
        macros = load_funcdefs(CONFIG / "Functiedefs")
        data = pd.DataFrame({"time": ["2025-01-01", "2025-01-02"],
                             "radiation": [400.0, -1.0]})
        values = evaluate_formula("LEAFT([radiation])", data, 0, macros)
        self.assertAlmostEqual(values.iloc[0], (400 / 0.0000000567) ** 0.25 - 273.15)
        self.assertTrue(pd.isna(values.iloc[1]))
        for name in ("DAGMIN", "DAGMAX", "DAGSOM", "DAGGEM", "DAYMIN", "DAYMAX",
                     "DAYSUM", "DAYAVG", "DAYAVERAGE"):
            with self.subTest(name=name), self.assertRaises(FormulaError):
                evaluate_formula(f"{name}([radiation])", data, 0, macros)


class FormulaEditorSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        import tkinter as tk

        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "UNIT.calcdef"
        self.path.write_text("A;1\nB;2\nC;3\nD;4\nE;5\n", encoding="utf-8")
        self.root = tk.Tk()
        self.root.withdraw()
        self.editor = FormulaEditor(
            self.root, pd.DataFrame({"time": ["2025-01-01"]}), 0,
            "UNIT", Path(self.directory.name), file_path=self.path,
        )
        self.root.update()

    def tearDown(self) -> None:
        self.root.destroy()
        self.directory.cleanup()

    def click(self, index: int, state: int = 0) -> None:
        box = self.editor.formula_list
        x, y, width, height = box.bbox(index)
        box.event_generate("<ButtonPress-1>", x=x + width // 2, y=y + height // 2, state=state)
        box.event_generate("<ButtonRelease-1>", x=x + width // 2, y=y + height // 2, state=state)
        self.root.update()

    def test_removing_first_and_last_selects_nearest_remaining_formula(self) -> None:
        self.editor._remove()
        self.assertEqual(self.editor.name_var.get(), "B")
        self.assertEqual(self.editor.formula_list.curselection(), (0,))
        self.click(3)
        self.editor._remove()
        self.assertEqual(self.editor.name_var.get(), "D")
        self.assertEqual(self.editor.formula_list.curselection(), (2,))

    def test_shift_selection_deletes_range_and_saves_result(self) -> None:
        self.click(0)
        self.click(2, state=1)
        self.assertEqual(self.editor.formula_list.curselection(), (0, 1, 2))
        self.assertTrue(all(button.instate(["disabled"]) for button in self.editor.move_buttons))
        self.editor._remove()
        self.assertEqual([f["name"] for f in self.editor.formulas], ["D", "E"])
        self.assertEqual(self.editor.name_var.get(), "D")
        self.assertTrue(all(button.instate(["!disabled"]) for button in self.editor.move_buttons))
        self.editor._save()
        self.assertEqual(self.path.read_text(encoding="utf-8").splitlines()[-2:], ["D;4", "E;5"])

    def test_legacy_formula_loads_and_saves_with_new_extension(self) -> None:
        legacy_path = Path(self.directory.name) / "OTHER.caldef"
        legacy_path.write_text("Legacy;[X] * 2\n", encoding="utf-8")
        editor = FormulaEditor(
            self.root, pd.DataFrame({"X": [1]}), 0,
            "OTHER", Path(self.directory.name),
        )
        self.assertEqual(editor.formulas[0]["name"], "Legacy")
        editor._save()
        self.assertTrue((Path(self.directory.name) / "OTHER.calcdef").is_file())
        self.assertEqual(legacy_path.read_text(encoding="utf-8"), "Legacy;[X] * 2\n")

    def test_control_selection_preserves_unremoved_edits(self) -> None:
        self.click(0)
        self.editor.name_var.set("A changed")
        self.click(1, state=1)
        self.click(0, state=4)
        self.click(3, state=4)
        self.assertEqual(self.editor.formula_list.curselection(), (1, 3))
        self.editor._remove()
        self.assertEqual([f["name"] for f in self.editor.formulas], ["A changed", "C", "E"])
        self.assertEqual(self.editor.name_var.get(), "C")

    def test_deleting_multiple_others_preserves_current_unsaved_edits(self) -> None:
        self.click(0)
        self.editor.name_var.set("A changed")
        self.click(2, state=1)
        self.click(0, state=4)
        self.assertEqual(self.editor.formula_list.curselection(), (1, 2))
        self.editor._remove()
        self.assertEqual([f["name"] for f in self.editor.formulas], ["A changed", "D", "E"])
        self.assertEqual(self.editor.name_var.get(), "D")
        self.assertEqual(self.editor.formula_list.get(0), "A changed")

    def test_removing_all_keeps_blank_editor_and_saves_empty_list(self) -> None:
        self.click(0)
        self.click(4, state=1)
        self.editor._remove()
        self.assertEqual(len(self.editor.formulas), 1)
        self.assertEqual(self.editor.expression.get("1.0", "end").strip(), "")
        self.editor._save()
        self.assertFalse(any(not line.startswith("#") and line.strip()
                             for line in self.path.read_text(encoding="utf-8").splitlines()))

    def test_move_one_formula_keeps_edits(self) -> None:
        self.editor.name_var.set("A changed")
        self.editor._move(1)
        self.assertEqual([f["name"] for f in self.editor.formulas[:2]], ["B", "A changed"])
        self.assertEqual(self.editor.formula_list.curselection(), (1,))
        self.assertEqual(self.editor.name_var.get(), "A changed")


class FunctionCatalogTests(unittest.TestCase):
    def test_catalog_accepts_named_colors_and_rejects_unknown_names(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / CATALOG_NAME
            path.write_text(json.dumps({"groups": [
                {"name": "Yellow group", "color": "yellow", "functions": []},
                {"name": "Blue group", "color": "lightblue", "functions": []},
            ]}), encoding="utf-8")
            self.assertEqual([group.color for group in load_catalog(path)], ["yellow", "lightblue"])

            content = json.loads(path.read_text(encoding="utf-8"))
            content["groups"][0]["color"] = "not-a-color"
            path.write_text(json.dumps(content), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_catalog(path)

    def test_catalog_roundtrip_and_validation(self) -> None:
        groups = load_catalog(CONFIG / "Functiedefs" / CATALOG_NAME)
        macros = load_config_macros()
        sync_catalog(groups, list(function_help()), macros)
        meteo = next(group for group in groups if group.name == "Meteo")
        self.assertIn("LEAFT", [entry.name for entry in meteo.functions])
        self.assertEqual(
            {name.upper() for name in function_help()} | set(macros),
            {entry.name.upper() for group in groups for entry in group.functions},
        )
        include_unlisted(groups, ["NEWFUNCTION"])
        self.assertEqual(groups[-1].functions[-1].name, "NEWFUNCTION")
        groups[0].functions[0].visible = False
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / CATALOG_NAME
            save_catalog(path, groups)
            self.assertEqual(load_catalog(path), groups)
            content = json.loads(path.read_text(encoding="utf-8"))
            content["groups"][0]["functions"].append({"name": "sum", "visible": True})
            path.write_text(json.dumps(content), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_catalog(path)

    def test_editor_selection_is_saved_and_group_headers_are_not_inserted(self) -> None:
        import tkinter as tk

        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            (base / CATALOG_NAME).write_text(
                (CONFIG / "Functiedefs" / CATALOG_NAME).read_text(encoding="utf-8"), encoding="utf-8"
            )
            (base / "Functies.funcdef").write_text("LEAFT(x) = [x] * 2\n", encoding="utf-8")
            root = tk.Tk()
            root.withdraw()
            try:
                editor = FormulaEditor(root, pd.DataFrame({"time": [], "value": []}), 0,
                                       "UNIT", base, function_dir=base)
                self.assertIn("ETO_FAO56", editor.function_names)
                index = editor.function_names.index("ETO_FAO56")
                editor.functions_box.selection_set(index)
                with patch.object(editor, "_insert_text") as insert:
                    editor._insert_function(None)
                    insert.assert_called_once_with("ETO_FAO56()", cursor_before_end=1)
                editor.functions_box.selection_clear(index)
                self.assertIsNone(editor.function_names[0])
                editor.functions_box.selection_set(0)
                with patch.object(editor, "_insert_text") as insert:
                    editor._insert_function(None)
                    insert.assert_not_called()
                editor._select_functions()
                window = next(child for child in editor.winfo_children() if isinstance(child, tk.Toplevel))
                frame = next(child for child in window.winfo_children() if isinstance(child, tk.Frame) or child.winfo_class() == "TFrame")
                box = next(child for child in frame.winfo_children() if isinstance(child, tk.Listbox))
                index = next(i for i, text in enumerate(box.get(0, "end")) if text.startswith("Meteo: LEAFT"))
                box.selection_clear(index)
                save_button = next(child for child in window.winfo_children() if child.winfo_class() == "TButton")
                save_button.invoke()
                self.assertNotIn("LEAFT", editor.function_names)
                self.assertFalse(next(entry.visible for group in load_catalog(base / CATALOG_NAME)
                                      for entry in group.functions if entry.name == "LEAFT"))
            finally:
                root.destroy()
