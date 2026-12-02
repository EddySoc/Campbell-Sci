from __future__ import annotations

import json
import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import settings
import viewer
from formulas import save_formulas
from pivots import save_pivots


class ConditionalColorTests(unittest.TestCase):
    def test_double_clicking_column_heading_opens_rule_editor(self) -> None:
        root = tk.Tk()
        try:
            table = ttk.Treeview(root, columns=("time", "X"), show="headings")
            table.pack()
            root.update()
            app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
            app.table = table
            app._edit_color_rules = Mock()
            event = type("Event", (), {
                "x": 5, "y": 5,
                "x_root": table.winfo_rootx() + 110,
                "y_root": table.winfo_rooty() + 5,
            })()
            with patch.object(table, "identify_region", return_value="heading") as region, \
                    patch.object(table, "identify_column", return_value="#2"):
                self.assertEqual(app._begin_cell_edit(event), "break")
                region.assert_called_with(110, 5)
            app._edit_color_rules.assert_called_once_with("data", table, "X")
        finally:
            root.destroy()

    def test_column_context_menu_opens_rule_editor_for_clicked_column(self) -> None:
        root = tk.Tk()
        try:
            table = ttk.Treeview(root, columns=("time", "X"), show="headings")
            table.pack()
            root.update()
            app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
            app._spreadsheet_menu_column = None
            app._edit_color_rules = Mock()
            with patch.object(viewer, "load_menu_config", return_value=[]):
                app._add_spreadsheet_menu(table)
            menu = app._spreadsheet_menu
            event = type("Event", (), {
                "x": 5, "y": 5,
                "x_root": table.winfo_rootx() + 110,
                "y_root": table.winfo_rooty() + 30,
            })()
            with patch.object(table, "identify_region", return_value="cell"), \
                    patch.object(table, "identify_column", return_value="#2"), \
                    patch.object(menu, "tk_popup") as popup:
                self.assertEqual(
                    app._show_spreadsheet_menu(event, menu, "data", table), "break",
                )
                popup.assert_called_once()
            menu.invoke(menu.index("end"))
            app._edit_color_rules.assert_called_once_with("data", table, "X")
        finally:
            root.destroy()

    def test_right_clicking_a_table_cell_opens_its_column_rule_editor(self) -> None:
        root = tk.Tk()
        try:
            table = ttk.Treeview(root, columns=("time", "X"), show="headings")
            table.pack()
            root.update()
            app = viewer.CampbellViewer.__new__(viewer.CampbellViewer)
            app._edit_color_rules = Mock()
            event = type("Event", (), {
                "x": 5, "y": 5,
                "x_root": table.winfo_rootx() + 110,
                "y_root": table.winfo_rooty() + 30,
            })()
            with patch.object(table, "identify_region", return_value="cell"), \
                    patch.object(table, "identify_column", return_value="#2"):
                self.assertEqual(app._show_color_rules_for_column(event, "calc", table), "break")
            app._edit_color_rules.assert_called_once_with("calc", table, "X")
        finally:
            root.destroy()

    def test_numeric_values_and_boundaries(self) -> None:
        rule = {"lower": 0.0, "upper": 10.0, "colors": ["red", "black", "blue"]}
        for value, expected in [(-1, "red"), (0, "black"), (10, "black"),
                                (10.01, "blue"), ("-2.5", "red"),
                                ("text", None), ("", None), (float("nan"), None),
                                (float("inf"), None), (True, None)]:
            with self.subTest(value=value):
                self.assertEqual(viewer._conditional_color(value, rule), expected)

    def test_single_boundary_uses_first_two_colors(self) -> None:
        rule = {"lower": 0.0, "upper": None, "colors": ["red", "black", "blue"]}
        for value, expected in [(-0.1, "red"), (0, "black"), (0.1, "black"), (100, "black")]:
            with self.subTest(value=value):
                self.assertEqual(viewer._conditional_color(value, rule), expected)

    def test_exact_value_can_stand_alone_or_override_limits(self) -> None:
        exact_only = {
            "lower": None, "upper": None, "exact": 5.0, "exact_color": "purple",
            "colors": ["red", "black", "blue"],
        }
        self.assertEqual(viewer._conditional_color(5, exact_only), "purple")
        self.assertIsNone(viewer._conditional_color(4, exact_only))

        bounded = {**exact_only, "lower": 0.0, "upper": 10.0}
        self.assertEqual(viewer._conditional_color(5, bounded), "purple")
        self.assertEqual(viewer._conditional_color(4, bounded), "black")

    def test_comparison_operators_and_priority(self) -> None:
        for expression, values in (
            ("< 2", (True, False, False)),
            ("<= 2", (True, True, False)),
            ("> 2", (False, False, True)),
            (">= 2", (False, True, True)),
            ("= 2", (False, True, False)),
            ("== 2", (False, True, False)),
            ("!= 2", (True, False, True)),
        ):
            rule = {"conditions": [
                {"expression": expression, "color": "red"},
                {"expression": "", "color": "black"},
                {"expression": "", "color": "blue"},
            ], "fallback_color": None}
            for value, matches in zip((1, 2, 3), values):
                with self.subTest(expression=expression, value=value):
                    self.assertEqual(viewer._conditional_color(value, rule), "red" if matches else None)
        rule["conditions"][0]["expression"] = "<= -2,5e1"
        rule["conditions"][1]["expression"] = "< 0"
        self.assertEqual(viewer._conditional_color(-25, rule), "red")
        self.assertEqual(viewer._conditional_color(-24, rule), "black")
        self.assertIsNone(viewer._conditional_color("text", rule))
        self.assertIsNone(viewer._conditional_color(float("nan"), rule))
        self.assertIsNone(viewer._conditional_color(True, rule))

    def test_legacy_rules_convert_without_changing_colors(self) -> None:
        for lower, upper, exact in ((0, 10, 5), (0, 10, -1), (0, None, 0),
                                    (None, 10, 11), (None, None, 5)):
            legacy = {"lower": lower, "upper": upper, "exact": exact, "exact_color": "purple",
                      "colors": ["red", "black", "blue"]}
            converted = viewer._color_rule_for_editor(legacy)
            for value in (-1, 0, 5, 10, 11):
                with self.subTest(lower=lower, upper=upper, exact=exact, value=value):
                    self.assertEqual(viewer._conditional_color(value, converted),
                                     viewer._conditional_color(value, legacy))

    def test_range_conditions_and_boundaries(self) -> None:
        for expression, expected in (
            ("12 < x < 13", (False, True, False)),
            ("12 <= x < 13", (True, True, False)),
            ("12 < x <= 13", (False, True, True)),
            ("12 <= x <= 13", (True, True, True)),
        ):
            rule = {"conditions": [
                {"expression": expression, "color": "red"},
                {"expression": ">= 12", "color": "blue"},
                {"expression": "", "color": "black"},
            ], "fallback_color": None}
            for value, matches in zip((12, 12.99, 13), expected):
                with self.subTest(expression=expression, value=value):
                    self.assertEqual(viewer._conditional_color(value, rule), "red" if matches else "blue")
            self.assertIsNone(viewer._conditional_color(11.99, rule))
        rule["conditions"][0]["expression"] = "-1,5e1 <= x <= -1,25e1"
        self.assertEqual(viewer._conditional_color(-15, rule), "red")
        self.assertEqual(viewer._conditional_color(-12.5, rule), "red")
        self.assertIsNone(viewer._conditional_color(-12.4, rule))

    def test_invalid_conditions_rejected(self) -> None:
        for expression in ("5", ">= nan", "< inf", "< 1e999", "<= 1 + 2", "<= 1,2,3",
                           "< 12 <", "12 < x", "12 < x < inf", "13 < x < 12",
                           "12 < x <= 12", "12 < x < 1e999"):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                viewer._parse_color_condition(expression)

    def test_scrolling_moves_and_removes_visible_overlays(self) -> None:
        root = tk.Tk()
        root.geometry("300x180")
        try:
            table = ttk.Treeview(root, columns=("A", "B", "C", "D"), show="headings", height=4)
            table.pack(fill="both", expand=True)
            for column in table["columns"]:
                table.column(column, width=120, stretch=False)
            for index in range(50):
                table.insert("", "end", values=(str(index), "", "", str(index + 100)))
            clicked = []
            overlay = viewer.ConditionalCellColors(
                table, lambda item, column: "red" if column in ("#1", "#4") else None,
                lambda: [0, 3], {"<Button-1>": lambda event: clicked.append(event.x_root)}, lambda: None,
            )
            root.update()
            overlay.schedule()
            root.update()
            first = next(label for label in overlay.labels if label.winfo_ismapped())
            self.assertEqual(first.cget("text"), "0")
            first.event_generate("<Button-1>", x=5, y=5)
            self.assertEqual(len(clicked), 1)
            table.yview_moveto(1)
            table.xview_moveto(1)
            root.update()
            visible = [label.cget("text") for label in overlay.labels if label.winfo_ismapped()]
            self.assertTrue(visible)
            self.assertTrue(all(int(value) >= 100 for value in visible))
            table.destroy()
            root.update()
        finally:
            root.destroy()

    def test_save_failure_preserves_previous_rules(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rules.json"
            with patch.object(settings, "_COLOR_RULES_FILE", path):
                settings.save_color_rules({"old": 1})
                with patch("settings.os.replace", side_effect=OSError("cannot replace")):
                    with self.assertRaises(OSError):
                        settings.save_color_rules({"new": 2})
                self.assertEqual(settings.load_color_rules(), {"old": 1})
                self.assertEqual(list(path.parent.iterdir()), [path])

    def test_sheets_edit_scroll_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            path = base / "color_rules.json"
            charts = base / "charts"
            charts.mkdir()
            (charts / "UNIT.chtdef").write_text(
                "Reference;line;time,X;;;0.0;\n", encoding="utf-8",
            )
            save_formulas(base / "calc" / "UNIT.calcdef", [{"name": "F", "expression": "[X] * 2"}])
            save_pivots(base / "UNIT.pivotdef", [
                {"name": "P", "column": "X", "period": "day", "aggregation": "mean"}
            ])
            data = pd.DataFrame({"time": ["2025-01-01", "2025-01-02", "2025-01-03"],
                                 "X": [-1.0, 0.0, 12.0]})
            data.attrs["header_row_count"] = 0
            with patch.object(settings, "_COLOR_RULES_FILE", path), \
                    patch.object(viewer, "CHARTDEF_DIR", charts), \
                    patch.object(viewer, "get_definition_set", return_value=None), \
                    patch.object(viewer, "PIVOT_DIR", base), \
                    patch.object(viewer, "PIVOT_FORMULA_DIR", base / "pivot_formulas"), \
                    patch.object(viewer, "FORMULA_DIR", base / "calc"), \
                    patch.object(viewer, "FUNCTION_DIR", base / "functions"), \
                    patch.object(viewer, "load_chart_config_file", return_value=[]), \
                    patch.object(viewer, "_fallback_charts", return_value=[]), \
                    patch.object(viewer.CampbellViewer, "_configure_window", lambda self: self.root.geometry("700x400")), \
                    patch.object(viewer.CampbellViewer, "_apply_window_icon", lambda self: None), \
                    patch.object(viewer.CampbellViewer, "_activate_window", lambda self: None):
                root = tk.Tk()
                try:
                    app = viewer.CampbellViewer(root, data, Path("UNIT.dat"), "UNIT")
                    event = type("Event", (), {"x": 0, "y": 0})()
                    with patch.object(app.table, "identify_region", return_value="heading"), \
                            patch.object(app.table, "identify_column", return_value="#2"), \
                            patch.object(app, "_edit_color_rules") as edit:
                        self.assertEqual(app._show_color_rules_for_header(event, "data", app.table), "break")
                        edit.assert_called_once_with("data", app.table, "X")
                    rule = {"lower": 0.0, "upper": 10.0, "colors": ["#c00000", "#000000", "#0066cc"]}
                    new_rule = {"conditions": [
                        {"expression": "< 0", "color": "#c00000"},
                        {"expression": "> 10", "color": "#0066cc"},
                        {"expression": ">= 0", "color": "#000000"},
                    ], "fallback_color": None}
                    app.color_rules[app._color_rule_key("data", "X")] = rule
                    for sheet, column in (("calc", "F"), ("pivot", "P")):
                        app.color_rules[app._color_rule_key(sheet, column)] = new_rule
                    settings.save_color_rules(app.color_rules)
                    self.assertEqual(settings.load_color_rules(), app.color_rules)
                    for index, sheet, table, overlay in (
                        (0, "data", app.table, app.data_colors),
                        (1, "calc", app.data2_table, app.data2_colors),
                        (2, "pivot", app.pivot_table, app.pivot_colors),
                    ):
                        app.notebook.select(app.notebook.tabs()[index])
                        root.update()
                        overlay.schedule()
                        root.update()
                        items = table.get_children()
                        self.assertEqual(app._cell_color(sheet, table, items[0], "#2"), "#c00000")
                        self.assertEqual(app._cell_color(sheet, table, items[1], "#2"), "#000000")
                        self.assertEqual(app._cell_color(sheet, table, items[2], "#2"), "#0066cc")
                        self.assertTrue(any(label.winfo_ismapped() and label.cget("foreground") == "#c00000"
                                            for label in overlay.labels))
                    app.notebook.select(app.notebook.tabs()[0])
                    root.update()
                    item = app.table.get_children()[0]
                    app._set_cursor(item, "#2")
                    app._store_cell_value(item, "#2", "15")
                    root.update()
                    self.assertEqual(app._cell_color("data", app.table, item, "#2"), "#0066cc")
                    self.assertEqual(app._cell_labels[0].cget("foreground"), "#0066cc")
                    with patch.object(viewer, "PAGE_SIZE", 2):
                        app._show_page()
                        app._change_page(1)
                        root.update()
                        last_item = app.table.get_children()[0]
                        self.assertEqual(app._cell_color("data", app.table, last_item, "#2"), "#0066cc")
                        app._change_page(-1)
                        root.update()
                    item = app.table.get_children()[0]
                    app._set_cursor(None)
                    app._edit_color_rules("data", app.table, "X")
                    window = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))
                    frame = next(child for child in window.winfo_children() if isinstance(child, ttk.Frame))
                    choice = next(child for child in frame.winfo_children() if isinstance(child, ttk.Combobox))
                    self.assertEqual(choice.get(), "X")
                    entries = [child for child in frame.winfo_children() if isinstance(child, ttk.Entry)
                               and not isinstance(child, ttk.Combobox)]
                    entries[0].delete(0, "end")
                    entries[0].insert(0, "20")
                    with patch("viewer.messagebox.showerror") as error:
                        next(child for child in frame.winfo_children()
                             if isinstance(child, ttk.Button) and child.cget("text") == viewer.t("button.apply")).invoke()
                        error.assert_called_once()
                    self.assertEqual(settings.load_color_rules(), app.color_rules)
                    entries[0].delete(0, "end")
                    entries[0].insert(0, "-2,5 <= x < -2")
                    next(child for child in frame.winfo_children()
                         if isinstance(child, ttk.Button) and child.cget("text") == viewer.t("button.apply")).invoke()
                    root.update()
                    saved = settings.load_color_rules()[app._color_rule_key("data", "X")]
                    self.assertEqual(saved["conditions"][0]["expression"], "-2,5 <= x < -2")
                    self.assertEqual(viewer._conditional_color(-2.5, saved), "#7030A0")
                    self.assertEqual(saved["fallback_color"], "#000000")
                    self.assertEqual(viewer._conditional_color(-1, saved), "#c00000")
                    self.assertEqual(viewer._conditional_color(0, saved), "#000000")
                    self.assertEqual(viewer._conditional_color(11, saved), "#0066cc")
                    reload_root = tk.Toplevel(root)
                    try:
                        reloaded = viewer.CampbellViewer(reload_root, data, Path("UNIT.dat"), "UNIT")
                        self.assertIsNone(reloaded.color_rules_error)
                        reloaded_rule = reloaded.color_rules[app._color_rule_key("data", "X")]
                        self.assertEqual(reloaded_rule, saved)
                        self.assertEqual(viewer._conditional_color(-2.5, reloaded_rule), "#7030A0")
                    finally:
                        reload_root.destroy()
                    app._edit_color_rules("data", app.table, "X")
                    window = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))
                    frame = next(child for child in window.winfo_children() if isinstance(child, ttk.Frame))
                    entries = [child for child in frame.winfo_children() if isinstance(child, ttk.Entry)
                               and not isinstance(child, ttk.Combobox)]
                    self.assertEqual(entries[0].get(), "-2,5 <= x < -2")
                    for entry in entries:
                        entry.delete(0, "end")
                    with patch("viewer.messagebox.showerror") as error:
                        next(child for child in frame.winfo_children()
                             if isinstance(child, ttk.Button) and child.cget("text") == viewer.t("button.apply")).invoke()
                        error.assert_called_once()
                    entries[0].insert(0, "<= 0")
                    next(child for child in frame.winfo_children()
                         if isinstance(child, ttk.Button) and child.cget("text") == viewer.t("button.apply")).invoke()
                    root.update()
                    saved = settings.load_color_rules()[app._color_rule_key("data", "X")]
                    self.assertEqual(saved["conditions"][0]["expression"], "<= 0")
                    self.assertEqual(app._cell_color("data", app.table, item, "#2"), "#000000")
                    second_root = tk.Toplevel(root)
                    try:
                        second_app = viewer.CampbellViewer(second_root, data, Path("UNIT.dat"), "UNIT")
                        self.assertIsNone(second_app.color_rules_error)
                        self.assertEqual(second_app.color_rules[app._color_rule_key("data", "X")], saved)
                        for sheet, column in (("calc", "F"), ("pivot", "P")):
                            self.assertEqual(second_app.color_rules[app._color_rule_key(sheet, column)], new_rule)
                    finally:
                        second_root.destroy()
                    app._edit_color_rules("data", app.table, "X")
                    window = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))
                    frame = next(child for child in window.winfo_children() if isinstance(child, ttk.Frame))
                    entries = [child for child in frame.winfo_children() if isinstance(child, ttk.Entry)
                               and not isinstance(child, ttk.Combobox)]
                    self.assertEqual(entries[1].get(), "")
                    entries[0].delete(0, "end")
                    entries[1].insert(0, "> 3")
                    next(child for child in frame.winfo_children()
                         if isinstance(child, ttk.Button) and child.cget("text") == viewer.t("button.apply")).invoke()
                    self.assertEqual(
                        settings.load_color_rules()[app._color_rule_key("data", "X")]["conditions"][1]["expression"],
                        "> 3",
                    )
                    app._edit_color_rules("data", app.table, "X")
                    window = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))
                    frame = next(child for child in window.winfo_children() if isinstance(child, ttk.Frame))
                    next(child for child in frame.winfo_children()
                         if isinstance(child, ttk.Button) and child.cget("text") == viewer.t("button.remove")).invoke()
                    root.update()
                    self.assertNotIn(app._color_rule_key("data", "X"), json.loads(path.read_text(encoding="utf-8")))
                    self.assertIsNone(app._cell_color("data", app.table, item, "#2"))
                    app.color_rules[app._color_rule_key("data", "time")] = rule
                    app.color_rules[app._color_rule_key("data", "X")] = rule
                    settings.save_color_rules(app.color_rules)
                    app._edit_color_rules("data", app.table, "X")
                    window = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))
                    frame = next(child for child in window.winfo_children() if isinstance(child, ttk.Frame))
                    reset = next(
                        child for child in frame.winfo_children()
                        if isinstance(child, ttk.Button) and child.cget("text") == viewer.t("color_rules.reset_all")
                    )
                    with patch("viewer.messagebox.askyesno", return_value=True) as confirm:
                        reset.invoke()
                        confirm.assert_called_once()
                    root.update()
                    saved_rules = settings.load_color_rules()
                    self.assertNotIn(app._color_rule_key("data", "time"), saved_rules)
                    self.assertNotIn(app._color_rule_key("data", "X"), saved_rules)
                    self.assertIn(app._color_rule_key("calc", "F"), saved_rules)
                    self.assertIn(app._color_rule_key("pivot", "P"), saved_rules)
                    app._edit_color_rules("data", app.table, "X")
                    window = next(child for child in root.winfo_children() if isinstance(child, tk.Toplevel))
                    frame = next(child for child in window.winfo_children() if isinstance(child, ttk.Frame))
                    entries = [child for child in frame.winfo_children() if isinstance(child, ttk.Entry)
                               and not isinstance(child, ttk.Combobox)]
                    entries[2].insert(0, "= 5")
                    next(child for child in frame.winfo_children()
                         if isinstance(child, ttk.Button) and child.cget("text") == viewer.t("button.apply")).invoke()
                    root.update()
                    exact_rule = settings.load_color_rules()[app._color_rule_key("data", "X")]
                    self.assertEqual(exact_rule["conditions"][2]["expression"], "= 5")
                    self.assertEqual(viewer._conditional_color(5, exact_rule), "#0066CC")
                    self.assertIsNone(viewer._conditional_color(4, exact_rule))
                    reload_root = tk.Toplevel(root)
                    try:
                        reloaded = viewer.CampbellViewer(reload_root, data, Path("UNIT.dat"), "UNIT")
                        self.assertIsNone(reloaded.color_rules_error)
                        self.assertEqual(
                            reloaded.color_rules[app._color_rule_key("data", "X")], exact_rule,
                        )
                    finally:
                        reload_root.destroy()
                finally:
                    root.destroy()
