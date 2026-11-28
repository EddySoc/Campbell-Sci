from __future__ import annotations

import tkinter as tk


def focus_registered_window(windows: dict[str, tk.Toplevel], key: str) -> bool:
    window = windows.get(key)
    if window is None:
        return False
    if not window.winfo_exists():
        windows.pop(key, None)
        return False
    if window.state() in {"iconic", "withdrawn"}:
        window.deiconify()
    window.lift()
    window.focus_force()
    return True


def register_window(windows: dict[str, tk.Toplevel], key: str, window: tk.Toplevel) -> None:
    windows[key] = window

    def forget(event: tk.Event) -> None:
        if event.widget is window and windows.get(key) is window:
            windows.pop(key, None)

    window.bind("<Destroy>", forget, add="+")
