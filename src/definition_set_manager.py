from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from typing import Callable

from definition_sets import (
    create_definition_set,
    delete_definition_set,
    duplicate_definition_set,
    list_definition_sets,
    rename_definition_set,
)
from i18n import t


class DefinitionSetManager(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        chart_dir: Path,
        formula_dir: Path,
        pivot_dir: Path,
        pivot_formula_dir: Path,
        function_dir: Path,
        on_load: Callable[[Path], bool],
        on_changed: Callable[[str, Path, Path | None], None],
        initial_path: Path | None = None,
        on_clear: Callable[[], bool] | None = None,
        logger: str | None = None,
    ):
        super().__init__(parent)
        self.title(t("definition_set.manage"))
        self.geometry("460x390")
        self.chart_dir = Path(chart_dir)
        self.formula_dir = Path(formula_dir)
        self.pivot_dir = Path(pivot_dir)
        self.pivot_formula_dir = Path(pivot_formula_dir)
        self.function_dir = Path(function_dir)
        self.on_load = on_load
        self.on_changed = on_changed
        self.on_clear = on_clear
        self.logger_prefix = f"{logger.upper()}_" if logger else None
        self.paths: list[Path] = []

        body = ttk.Frame(self, padding=10)
        body.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(body, exportselection=False, height=14)
        self.listbox.pack(fill="both", expand=True)
        self.listbox.bind("<<ListboxSelect>>", self._selection_changed)
        self.listbox.bind("<Double-Button-1>", self._load_double_clicked)

        buttons = ttk.Frame(body)
        buttons.pack(fill="x", pady=(8, 0))
        self.load_button = ttk.Button(buttons, text=t("definition_set.load"), command=self._load)
        self.load_button.pack(side="left")
        self.add_button = ttk.Button(buttons, text=t("definition_set.add"), command=self._add)
        self.add_button.pack(side="left", padx=(6, 0))
        self.rename_button = ttk.Button(buttons, text=t("definition_set.rename"), command=self._rename)
        self.rename_button.pack(side="left", padx=(6, 0))
        self.delete_button = ttk.Button(buttons, text=t("definition_set.delete"), command=self._delete)
        self.delete_button.pack(side="left", padx=(6, 0))
        if on_clear is not None:
            ttk.Button(body, text=t("definition_set.none"), command=self._clear).pack(anchor="w", pady=(8, 0))
        self._refresh(initial_path.stem if initial_path is not None else None)

    def _selection_changed(self, event: tk.Event) -> None:
        if event.widget is self.listbox:
            self._update_buttons()

    def _load_double_clicked(self, event: tk.Event) -> None:
        if event.widget is not self.listbox or not self.paths:
            return
        index = self.listbox.nearest(event.y)
        bounds = self.listbox.bbox(index)
        if bounds is None or not bounds[1] <= event.y < bounds[1] + bounds[3]:
            return
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(index)
        self._load()

    def _selected_path(self) -> Path | None:
        selection = self.listbox.curselection()
        return self.paths[selection[0]] if selection else None

    def _refresh(self, selected_name: str | None = None) -> None:
        paths = list_definition_sets(self.chart_dir)
        self.paths = (
            [path for path in paths if path.stem.casefold().startswith(self.logger_prefix.casefold())]
            if self.logger_prefix is not None
            else paths
        )
        self.listbox.delete(0, "end")
        for path in self.paths:
            self.listbox.insert("end", path.stem)
        if selected_name is not None:
            for index, path in enumerate(self.paths):
                if path.stem.casefold() == selected_name.casefold():
                    self.listbox.selection_set(index)
                    self.listbox.activate(index)
                    self.listbox.see(index)
                    break
        self._update_buttons()

    def _update_buttons(self) -> None:
        state = "normal" if self._selected_path() is not None else "disabled"
        for button in (self.load_button, self.rename_button, self.delete_button):
            button.configure(state=state)

    def _ask_name(self, title: str, initialvalue: str) -> str | None:
        value = simpledialog.askstring(
            title, t("definition_set.enter_name"), parent=self, initialvalue=initialvalue,
        )
        return value.strip() if value is not None else None

    def _report_error(self, error: OSError | ValueError) -> None:
        messagebox.showerror(
            t("definition_set.manage"),
            t("definition_set.operation_failed", error=error),
            parent=self,
        )

    def _load(self) -> None:
        path = self._selected_path()
        if path is not None and self.on_load(path):
            self.destroy()

    def _clear(self) -> None:
        if self.on_clear is not None and self.on_clear():
            self.destroy()

    def _add(self) -> None:
        source = self._selected_path()
        initial_name = f"{source.stem}_copy" if source is not None else (self.logger_prefix or "")
        name = self._ask_name(t("definition_set.add"), initial_name)
        if name is None:
            return
        if not name:
            messagebox.showwarning(
                t("definition_set.add"), t("definition_set.name_required"), parent=self,
            )
            return
        try:
            if source is None:
                if self.logger_prefix and (
                    not name.casefold().startswith(self.logger_prefix.casefold()) or len(name) == len(self.logger_prefix)
                ):
                    raise ValueError(t("definition_set.name_prefix", prefix=self.logger_prefix))
                created = create_definition_set(
                    name, self.chart_dir, self.formula_dir, self.pivot_dir,
                    self.pivot_formula_dir, self.function_dir,
                )
            else:
                created = duplicate_definition_set(
                    source, name, self.formula_dir, self.pivot_dir,
                    self.pivot_formula_dir, self.function_dir,
                )
        except (OSError, ValueError) as exc:
            self._report_error(exc)
            return
        if source is not None:
            self.on_changed("add", source, created)
        self._refresh(created.stem)

    def _rename(self) -> None:
        source = self._selected_path()
        if source is None:
            return
        name = self._ask_name(t("definition_set.rename"), source.stem)
        if name is None:
            return
        if not name:
            messagebox.showwarning(
                t("definition_set.rename"), t("definition_set.name_required"), parent=self,
            )
            return
        try:
            renamed = rename_definition_set(
                source, name, self.formula_dir, self.pivot_dir,
                self.pivot_formula_dir, self.function_dir,
            )
        except (OSError, ValueError) as exc:
            self._report_error(exc)
            return
        self.on_changed("rename", source, renamed)
        self._refresh(renamed.stem)

    def _delete(self) -> None:
        source = self._selected_path()
        if source is None:
            return
        if not messagebox.askyesno(
            t("definition_set.delete"),
            t("definition_set.delete_confirm", name=source.stem),
            parent=self,
        ):
            return
        try:
            delete_definition_set(
                source, self.formula_dir, self.pivot_dir,
                self.pivot_formula_dir, self.function_dir,
            )
        except (OSError, ValueError) as exc:
            self._report_error(exc)
            return
        self.on_changed("delete", source, None)
        self._refresh()
