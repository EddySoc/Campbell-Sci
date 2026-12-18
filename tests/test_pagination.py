from __future__ import annotations

import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest.mock import Mock, patch

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import settings
import viewer


class PaginationSettingsTests(unittest.TestCase):
    def test_persistence_validation_and_failed_save(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "pagination.def"
            with patch.object(settings, "_PAGINATION_FILE", path):
                self.assertEqual(settings.get_page_size(), 1000)
                settings.set_page_size(5000)
                self.assertEqual(settings.get_page_size(), 5000)
                with patch("settings.os.replace", side_effect=OSError("cannot replace")):
                    with self.assertRaises(OSError):
                        settings.set_page_size(10000)
                self.assertEqual(settings.get_page_size(), 5000)
                self.assertEqual(list(path.parent.iterdir()), [path])
                for value in (True, 0, 1001, "5000"):
                    path.write_text(json.dumps({"page_size": value}), encoding="utf-8")
                    with self.subTest(value=value), self.assertRaises(ValueError):
                        settings.get_page_size()


class PaginationViewerTests(unittest.TestCase):
    def test_controls_scrolling_and_page_size_across_sheets(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            data = pd.DataFrame({"time": range(11000), "X": range(11000)})
            data.attrs["header_row_count"] = 0

            def compute_calc(app: viewer.CampbellViewer) -> None:
                app.chart_data = app.data.copy()
                app.calc_columns = ["X"]
                app.formula_errors = []

            def compute_pivots(app: viewer.CampbellViewer) -> None:
                app.pivot_frames = {"day": app.data.rename(columns={"X": "P"})}
                app.pivot_columns = {"P": "day"}
                app.pivot_source_columns = {"P": "X"}

            def configure_window(app: viewer.CampbellViewer) -> None:
                app.root.geometry("900x500")
                ttk.Style(app.root).theme_use("clam")

            with patch.object(settings, "_PAGINATION_FILE", base / "pagination.def"), \
                    patch.object(settings, "_COLOR_RULES_FILE", base / "colors.json"), \
                    patch.object(viewer, "get_definition_set", return_value=None), \
                    patch.object(viewer, "CHARTDEF_DIR", base), \
                    patch.object(viewer, "_raw_charts", return_value=[]), \
                    patch.object(viewer.CampbellViewer, "_compute_calc", compute_calc), \
                    patch.object(viewer.CampbellViewer, "_compute_pivots", compute_pivots), \
                    patch.object(viewer.CampbellViewer, "_configure_window", configure_window), \
                    patch.object(viewer.CampbellViewer, "_apply_window_icon", lambda app: None), \
                    patch.object(viewer.CampbellViewer, "_activate_window", lambda app: None), \
                    patch.object(viewer.CampbellViewer, "_notify_station_fallbacks", lambda app: None):
                root = tk.Tk()
                try:
                    app = viewer.CampbellViewer(root, data, Path("UNIT.dat"), "UNIT")
                    sheets = (
                        ("data", app.table, app._change_page),
                        ("calc", app.data2_table, app._change_data2_page),
                        ("pivot", app.pivot_table, app._change_pivot_page),
                    )
                    for index, (sheet, table, change_page) in enumerate(sheets):
                        app.notebook.select(app.notebook.tabs()[index])
                        root.update()
                        self.assertEqual(len(table.get_children()), 1000)
                        previous, next_button = app._page_buttons[sheet]
                        self.assertTrue(previous.instate(["disabled"]))
                        self.assertFalse(next_button.instate(["disabled"]))
                        controls = previous.master
                        widgets = controls.pack_slaves()
                        bar = controls.master.master
                        self.assertIsInstance(bar, viewer.SheetControls)
                        self.assertFalse(table.master.grid_slaves(row=4))
                        self.assertTrue(any(isinstance(widget, viewer.ColumnSearch) for widget in widgets))
                        choice = next(widget for widget in widgets if isinstance(widget, ttk.Combobox))
                        top_row = next(widget for widget in widgets
                                       if isinstance(widget, ttk.Label)
                                       and widget.cget("textvariable") == str(app._top_rows[sheet]))
                        self.assertLess(widgets.index(choice), widgets.index(previous))
                        self.assertLess(widgets.index(top_row), widgets.index(previous))
                        self.assertTrue(bar.scrollbar.winfo_ismapped())
                        bar.canvas.xview_moveto(1)
                        root.update()
                        self.assertAlmostEqual(bar.canvas.xview()[1], 1)
                        bar.canvas.xview_moveto(0)
                        next_button.invoke()
                        root.update()
                        self.assertFalse(previous.instate(["disabled"]))
                        self.assertFalse(next_button.instate(["disabled"]))
                        change_page(99)
                        self.assertFalse(previous.instate(["disabled"]))
                        self.assertTrue(next_button.instate(["disabled"]))
                        change_page(-99)
                        next_button.invoke()
                        table.yview_scroll(10, "units")
                        root.update()
                        self.assertEqual(app._top_rows[sheet].get(), "1,011", sheet)

                    style = ttk.Style(root)
                    green = root.winfo_rgb(style.lookup("Page.TButton", "background"))
                    red = root.winfo_rgb(style.lookup("Page.TButton", "background", ("disabled",)))
                    self.assertGreater(green[1], green[0])
                    self.assertGreater(red[0], red[1])
                    root.geometry("1600x500")
                    root.update()
                    for index, (sheet, _table, _change_page) in enumerate(sheets):
                        app.notebook.select(app.notebook.tabs()[index])
                        root.update()
                        bar = app._page_buttons[sheet][0].master.master.master
                        self.assertFalse(bar.scrollbar.winfo_ismapped())
                        self.assertEqual(bar.canvas.xview(), (0.0, 1.0))
                    controls = app._page_buttons["pivot"][0].master
                    choice = next(widget for widget in controls.winfo_children() if isinstance(widget, ttk.Combobox))
                    choice.set("5000")
                    choice.event_generate("<<ComboboxSelected>>")
                    root.update()
                    self.assertEqual(settings.get_page_size(), 5000)
                    for index, (sheet, table, _change_page) in enumerate(sheets):
                        app.notebook.select(app.notebook.tabs()[index])
                        root.update()
                        self.assertEqual(len(table.get_children()), 5000)
                        self.assertEqual(app._top_rows[sheet].get(), "1,011", sheet)
                        previous, next_button = app._page_buttons[sheet]
                        self.assertTrue(previous.instate(["disabled"]))
                        self.assertFalse(next_button.instate(["disabled"]))

                    app.notebook.select(app.notebook.tabs()[0])
                    root.update()
                    app.page_size_choice.set("10000")
                    app._change_page_size()
                    root.update()
                    for sheet, table, _change_page in sheets:
                        self.assertEqual(len(table.get_children()), 10000)
                    self.assertEqual(settings.get_page_size(), 10000)
                    self.assertIn("pivot", app._pending_page_positions)
                    app._go_to_data(Mock(), (7300, "P"))
                    root.update()
                    self.assertNotIn("pivot", app._pending_page_positions)
                    item = app.pivot_selection.cursor[0]
                    self.assertEqual(app.pivot_table.index(item), 7300)

                    with patch.object(viewer, "set_page_size", side_effect=OSError("denied")), \
                            patch.object(viewer.messagebox, "showerror") as error:
                        app.page_size_choice.set("1000")
                        app._change_page_size()
                        error.assert_called_once()
                    self.assertEqual(app.page_size, 10000)
                    self.assertEqual(app.page_size_choice.get(), "10000")
                    self.assertEqual(settings.get_page_size(), 10000)

                    top = app._top_rows["pivot"].get()
                    app.page_size_choice.set("1000")
                    app._change_page_size()
                    root.update()
                    self.assertEqual(app._top_rows["pivot"].get(), top)
                    self.assertEqual(len(app.pivot_table.get_children()), 1000)
                    self.assertEqual(settings.get_page_size(), 1000)
                    app.page_size_choice.set("5000")
                    app._change_page_size()
                    root.update()
                    app.pivot_choice.set("")
                    app._change_pivot_period()
                    for button in app._page_buttons["pivot"]:
                        self.assertTrue(button.instate(["disabled"]))
                finally:
                    root.destroy()

                root = tk.Tk()
                try:
                    reopened = viewer.CampbellViewer(root, data, Path("UNIT.dat"), "UNIT", viewer_only=True)
                    self.assertEqual(reopened.page_size, 5000)
                    self.assertEqual(reopened.page_size_choice.get(), "5000")
                    self.assertEqual(len(reopened.table.get_children()), 5000)
                finally:
                    root.destroy()
