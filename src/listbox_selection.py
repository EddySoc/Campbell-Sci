from __future__ import annotations

import tkinter as tk
from tkinter import ttk


def replace_item(listbox: tk.Listbox, index: int, text: str) -> None:
    if listbox.get(index) == text:
        return
    selection = listbox.curselection()
    anchor = listbox.index("anchor")
    active = listbox.index("active")
    listbox.delete(index)
    listbox.insert(index, text)
    listbox.selection_clear(0, "end")
    for selected in selection:
        listbox.selection_set(selected)
    listbox.selection_anchor(anchor)
    listbox.activate(active)


def select_item(listbox: tk.Listbox, index: int) -> None:
    listbox.selection_clear(0, "end")
    listbox.selection_set(index)
    listbox.selection_anchor(index)
    listbox.activate(index)
    listbox.see(index)


def update_buttons(listbox: tk.Listbox, remove: ttk.Button, move: list[ttk.Button]) -> None:
    selection = listbox.curselection()
    remove.state(["!disabled"] if selection else ["disabled"])
    for button in move:
        button.state(["!disabled"] if len(selection) == 1 else ["disabled"])
