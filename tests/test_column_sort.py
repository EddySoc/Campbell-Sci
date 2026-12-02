from __future__ import annotations

import sys
import tempfile
import tkinter as tk
from tkinter import ttk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from column_sort import ColumnComboSort, ColumnListSort
from formula_editor import FormulaEditor
from chart_editor import ChartEditor
from pivot_editor import PivotEditor
from viewer import CampbellViewer


class ColumnSortTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = tk.Tk()
        self.root.withdraw()

    def tearDown(self) -> None:
        self.root.update_idletasks()
        self.root.destroy()

    def test_list_and_combo_preserve_selection_and_original_order(self) -> None:
        names = ["z", "Alpha", "beta"]
        box = tk.Listbox(self.root, selectmode="extended", exportselection=False)
        sort = ColumnListSort(self.root, box, names)
        box.selection_set(0)
        box.selection_set(2)
        sort.button.invoke()
        self.assertEqual(box.get(0, "end"), ("Alpha", "beta", "z"))
        self.assertEqual([box.get(i) for i in box.curselection()], ["beta", "z"])
        sort.button.invoke()
        self.assertEqual(box.get(0, "end"), tuple(names))
        self.assertEqual([box.get(i) for i in box.curselection()], ["z", "beta"])

        combo = ttk.Combobox(self.root, values=names, state="readonly")
        combo.set("z")
        combo_sort = ColumnComboSort(self.root, combo, names)
        combo_sort.button.invoke()
        self.assertEqual(combo.cget("values"), ("Alpha", "beta", "z"))
        self.assertEqual(combo.get(), "z")
        combo_sort.button.invoke()
        self.assertEqual(combo.cget("values"), tuple(names))

    def test_editors_sort_choices_without_changing_assignments(self) -> None:
        data = pd.DataFrame({"time": ["2025-01-01"], "z": [1], "Alpha": [2], "beta": [3]})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            chart_editor = ChartEditor(self.root, list(data.columns), "TEST", path)
            chart_editor.column_sort.button.invoke()
            self.assertEqual(chart_editor.available.get(0, "end"), ("Alpha", "beta", "time", "z"))
            chart_editor.available.selection_set(0)
            chart_editor._assign(False)
            self.assertEqual(chart_editor.selected.get(0, "end"), ("Alpha",))
            chart_editor.selected.delete(0, "end")
            chart_editor.available.selection_set(3)
            chart_editor._assign(False)
            self.assertEqual(chart_editor.selected.get(0, "end"), ("z", "Alpha"))
            chart_editor.column_sort.button.invoke()
            self.assertEqual([chart_editor.available.get(i) for i in chart_editor.available.curselection()], ["z", "Alpha"])
            self.assertEqual(chart_editor.selected.get(0, "end"), ("z", "Alpha"))

            formula = FormulaEditor(self.root, data, 0, "TEST", path)
            formula.column_sort.button.invoke()
            formula.formulas.append({"name": "aardvark", "expression": "[z]"})
            formula._refresh_columns()
            self.assertEqual(formula.columns_box.get(0), "aardvark")
            formula.column_sort.button.invoke()
            self.assertEqual(formula.columns_box.get(0, "end"),
                             ("time", "z", "Alpha", "beta", "Berekening 1", "aardvark"))

            pivot = PivotEditor(self.root, data, 0, path / "test.pivotdef", lambda: None)
            pivot.column.set("z")
            pivot.column_sort.button.invoke()
            self.assertEqual(pivot.column_sort.box.cget("values"), ("Alpha", "beta", "z"))
            self.assertEqual(pivot.column.get(), "z")
            pivot._commit()
            self.assertEqual(pivot.definitions[0]["column"], "z")
            self.root.update_idletasks()

    def _viewer(self) -> CampbellViewer:
        app = CampbellViewer.__new__(CampbellViewer)
        app.root = self.root
        app.data = pd.DataFrame({"time": ["2025-01-01"], "z": [1], "Alpha": [2], "beta": [3]})
        app.header_row_count = 0
        app.source = Path("TEST.dat")
        app.logger = "TEST"
        app.location = None
        app._tool_windows = {}
        app.removed_columns = set()
        app.status = tk.StringVar(master=self.root)
        app.notebook = SimpleNamespace(select=lambda: "")
        app._populate_tabs = lambda: None
        return app

    def test_manage_columns_keeps_real_order_when_sorted(self) -> None:
        app = self._viewer()
        app._manage_columns()
        window = next(child for child in self.root.winfo_children() if isinstance(child, tk.Toplevel))
        list_frame = next(child for child in window.winfo_children()
                          if any(isinstance(c, tk.Listbox) for c in child.winfo_children()))
        box = next(c for c in list_frame.winfo_children() if isinstance(c, tk.Listbox))
        checkbox = next(c for c in list_frame.winfo_children() if isinstance(c, ttk.Checkbutton))
        side = next(child for child in window.winfo_children()
                    if any(isinstance(c, ttk.Button) and c.cget("text") == "Omlaag" for c in child.winfo_children()))
        down = next(c for c in side.winfo_children() if isinstance(c, ttk.Button) and c.cget("text") == "Omlaag")
        box.selection_set(0)
        down.invoke()
        checkbox.invoke()
        self.assertEqual(box.get(0, "end"), ("Alpha", "beta", "z"))
        self.assertEqual(str(down.cget("state")), "disabled")
        self.assertEqual(box.get(box.curselection()[0]), "z")
        box.selection_clear(0, "end")
        box.selection_set(1)
        next(c for c in side.winfo_children()
             if isinstance(c, ttk.Button) and c.cget("text") == "Verwijderen").invoke()
        buttons = next(child for child in window.winfo_children()
                       if any(isinstance(c, ttk.Button) and c.cget("text") == "Toepassen"
                              for c in child.winfo_children()))
        next(c for c in buttons.winfo_children()
             if isinstance(c, ttk.Button) and c.cget("text") == "Toepassen").invoke()
        self.assertEqual(list(app.data.columns), ["time", "Alpha", "z"])

    def test_add_columns_uses_names_not_sorted_indices(self) -> None:
        app = self._viewer()
        extra = pd.DataFrame({"time": ["2025-01-01"], "z_new": [1], "a_new": [2]})
        with patch("viewer.filedialog.askopenfilename", return_value="OTHER.dat"), \
                patch("viewer.read_dat_file", return_value=extra):
            app._add_columns_from_file()
        window = next(child for child in self.root.winfo_children() if isinstance(child, tk.Toplevel))
        box = next(c for c in window.winfo_children() if isinstance(c, tk.Listbox))
        next(c for c in window.winfo_children() if isinstance(c, ttk.Checkbutton)).invoke()
        box.selection_set(0)
        buttons = next(c for c in window.winfo_children() if isinstance(c, ttk.Frame))
        next(c for c in buttons.winfo_children()
             if isinstance(c, ttk.Button) and c.cget("text") == "Toevoegen").invoke()
        self.assertIn("a_new", app.data.columns)
        self.assertNotIn("z_new", app.data.columns)

    def test_color_rule_column_choice_keeps_selected_column(self) -> None:
        app = self._viewer()
        app.color_rules_error = None
        app.color_rules = {}
        app._edit_entry = None
        app._cursor = None
        table = ttk.Treeview(self.root, columns=list(app.data.columns))
        app._edit_color_rules("data", table)
        window = next(child for child in self.root.winfo_children() if isinstance(child, tk.Toplevel))
        frame = next(child for child in window.winfo_children() if isinstance(child, ttk.Frame))
        choice = next(child for child in frame.winfo_children() if isinstance(child, ttk.Combobox))
        next(child for child in frame.winfo_children() if isinstance(child, ttk.Checkbutton)).invoke()
        self.assertEqual(choice.cget("values"), ("Alpha", "beta", "time", "z"))
        self.assertEqual(choice.get(), "time")

    def test_modelling_choices_preserve_variable_names(self) -> None:
        from addons.scientific_modelling.modelling_gui import ModellingWindow

        frame = pd.DataFrame({"z": [1.0, 2.0], "Alpha": [3.0, 4.0], "beta": [5.0, 6.0]},
                             index=pd.date_range("2025-01-01", periods=2))
        window = ModellingWindow(self.root, frame, "test")
        box = window.an_list
        box.selection_set(0)
        box.selection_set(2)
        holder = box.master
        next(child for child in holder.master.winfo_children()
             if isinstance(child, ttk.Checkbutton)).invoke()
        self.assertEqual(box.get(0, "end"), ("Alpha", "beta", "z"))
        self.assertEqual(window._selected(box), ["z", "beta"])

        combo = window.mb_target
        combo.set("z")
        next(child for child in combo.master.winfo_children() if isinstance(child, ttk.Checkbutton)).invoke()
        self.assertEqual(combo.cget("values"), ("Alpha", "beta", "z"))
        self.assertEqual(combo.get(), "z")
        window.sim_variable_sort.set_values(["z", "Alpha"])
        window.sim_variable.set("z")
        window.sim_variable_sort.button.invoke()
        self.assertEqual(window.sim_variable.get(), "z")
        self.assertEqual(window.sim_variable.cget("values"), ("Alpha", "z"))


if __name__ == "__main__":
    unittest.main()
