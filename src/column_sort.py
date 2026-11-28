from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from i18n import t


class ColumnListSort:
    def __init__(self, parent: tk.Misc, box: tk.Listbox, values: list[str],
                 on_change: Callable[[], None] | None = None):
        self.box = box
        self.values = list(values)
        self.enabled = tk.BooleanVar(master=box, value=False)
        self.button = ttk.Checkbutton(parent, text=t("columns.sort_alphabetically"), variable=self.enabled,
                                      command=self.refresh)
        self.on_change = on_change
        self.refresh()

    def set_values(self, values: list[str]) -> None:
        self.values = list(values)
        self.refresh()

    def refresh(self) -> None:
        selected = {self.box.get(index) for index in self.box.curselection()}
        values = sorted(self.values, key=str.casefold) if self.enabled.get() else self.values
        self.box.delete(0, "end")
        for index, value in enumerate(values):
            self.box.insert("end", value)
            if value in selected:
                self.box.selection_set(index)
        if self.on_change:
            self.on_change()


class ColumnComboSort:
    def __init__(self, parent: tk.Misc, box: ttk.Combobox, values: list[str]):
        self.box = box
        self.values = list(values)
        self.enabled = tk.BooleanVar(master=box, value=False)
        self.button = ttk.Checkbutton(parent, text=t("columns.sort_alphabetically"), variable=self.enabled,
                                      command=self.refresh)
        self.refresh()

    def set_values(self, values: list[str]) -> None:
        self.values = list(values)
        self.refresh()

    def refresh(self) -> None:
        values = sorted(self.values, key=str.casefold) if self.enabled.get() else self.values
        self.box.configure(values=values)
