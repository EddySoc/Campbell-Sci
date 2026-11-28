from __future__ import annotations

import math
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from typing import Callable

from constant_definitions import load_constant_definitions
from formulas import load_funcdefs, parse_funcdefs
from i18n import t
from station_constants import (
    load_station_constants, logger_defaults_source,
    save_station_constants, save_station_constants_batch,
)


class StationConstantsEditor(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        station_file: str | Path,
        function_directory: str | Path,
        general_constants_file: str | Path,
        station_defaults_file: str | Path,
        on_saved: Callable[[], None] | None = None,
        *,
        editing_defaults: bool = False,
        station_logger_defaults_file: str | Path | None = None,
        editing_logger_defaults: bool = False,
    ):
        station_file = Path(station_file)
        function_directory = Path(function_directory)
        general_constants_file = Path(general_constants_file)
        station_defaults_file = Path(station_defaults_file)
        station_logger_defaults_file = (
            Path(station_logger_defaults_file) if station_logger_defaults_file else None
        )
        values = load_station_constants(
            logger_defaults_source(station_file) if editing_defaults and editing_logger_defaults else station_file,
        )
        shared_defaults = load_station_constants(station_defaults_file)
        logger_defaults = (
            load_station_constants(logger_defaults_source(station_logger_defaults_file))
            if station_logger_defaults_file is not None else {}
        )
        same_station_and_logger_file = (
            not editing_defaults
            and station_logger_defaults_file is not None
            and station_file.resolve() == station_logger_defaults_file.resolve()
        )
        if same_station_and_logger_file:
            values = logger_defaults
        shared = load_funcdefs(function_directory)
        general = load_constant_definitions(general_constants_file)
        defaults = {} if editing_defaults else dict(logger_defaults)
        effective_defaults = {**shared_defaults, **logger_defaults}
        names_to_validate = values if editing_defaults else effective_defaults
        for name in names_to_validate:
            if name in shared or name in general:
                definition = shared.get(name) or general[name]
                raise ValueError(t("constdef.name_conflict", name=definition["name"]))
        if not editing_defaults:
            for name in values:
                macro = shared.get(name)
                if macro is not None and macro["params"] is not None:
                    raise ValueError(t("station.function_conflict", name=macro["name"]))
                if name in general:
                    raise ValueError(t("constdef.name_conflict", name=general[name]["name"]))
        super().__init__(parent)
        self.station_file = station_file
        self.function_directory = function_directory
        self.general_constants_file = general_constants_file
        self.station_defaults_file = station_defaults_file
        self.station_logger_defaults_file = station_logger_defaults_file
        self.on_saved = on_saved
        self.editing_defaults = editing_defaults
        self.editing_logger_defaults = editing_logger_defaults
        self.values = values
        self.shared = shared
        self.general = general
        self.logger_defaults = logger_defaults
        self.defaults = defaults
        self.same_station_and_logger_file = same_station_and_logger_file
        self._cell_editor: ttk.Entry | None = None
        self._cell_edit_target: tuple[str, str] | None = None
        if editing_logger_defaults:
            defaults_title = t(
                "station.logger_defaults_title",
                logger=station_logger_defaults_file.stem if station_logger_defaults_file else station_file.stem,
            )
        else:
            defaults_title = t("station.defaults_title")
        self.dialog_title = defaults_title if editing_defaults else t("station.title")
        self.title(self.dialog_title)
        self.geometry("850x460")
        self.transient(parent)

        if editing_defaults and editing_logger_defaults:
            header = defaults_title
            instructions = t("station.logger_defaults_instructions")
        elif editing_defaults:
            header = defaults_title
            instructions = t("station.defaults_instructions")
        else:
            header = t("station.for_station", station=self.station_file.stem)
            instructions = t("station.instructions")
        ttk.Label(self, text=header).pack(anchor="w", padx=12, pady=(12, 4))
        ttk.Label(self, text=instructions, wraplength=620).pack(
            anchor="w", padx=12, pady=(0, 8)
        )
        columns = (
            ("name", "value")
            if editing_defaults
            else ("name", "logger_default", "station_default")
        )
        self.table = ttk.Treeview(self, columns=columns, show="headings", selectmode="browse")
        self.table.heading("name", text=t("station.constant"))
        self.table.column("name", width=170, anchor="w")
        if not editing_defaults:
            self.table.heading("logger_default", text=t("station.logger_default"))
            self.table.heading("station_default", text=t("station.station_default"))
            self.table.column("logger_default", width=155, anchor="e")
            self.table.column("station_default", width=155, anchor="e")
        else:
            self.table.heading("value", text=t("station.default_value"))
            self.table.column("value", width=170, anchor="e")
        self.table.pack(fill="both", expand=True, padx=12)
        self.table.bind("<Double-1>", self._edit_cell)

        controls = ttk.Frame(self, padding=(12, 8))
        controls.pack(fill="x")
        actions = ttk.Frame(controls)
        actions.pack(fill="x")
        primary_actions = ttk.Frame(actions)
        primary_actions.pack(fill="x")
        ttk.Button(primary_actions, text=t("button.add"), command=self._add).pack(side="left")
        self.set_value_button = ttk.Button(
            primary_actions, text=t("station.set_value"), command=lambda: self._edit(notify_missing=True),
        )
        self.set_value_button.pack(side="left", padx=6)
        if editing_defaults:
            ttk.Button(primary_actions, text=t("button.delete"), command=self._reset).pack(side="left")
        else:
            self.use_default_button = ttk.Button(
                primary_actions, text=t("station.use_logger_defaults"), command=self._use_default,
            )
            self.use_default_button.pack(side="left")
            secondary_actions = ttk.Frame(actions)
            secondary_actions.pack(fill="x", pady=(4, 0))
            self.clear_override_button = ttk.Button(
                secondary_actions, text=t("station.clear_override"), command=self._reset,
            )
            self.clear_override_button.pack(side="left")
        footer = ttk.Frame(controls)
        footer.pack(fill="x", pady=(6, 0))
        ttk.Button(footer, text=t("button.close"), command=self.destroy).pack(side="right")
        ttk.Button(footer, text=t("button.save"), command=self._save).pack(side="right", padx=6)
        self._refresh()
        self.grab_set()

    def _refresh(self) -> None:
        if self._cell_editor is not None:
            self._cancel_cell_editor()
        self.table.delete(*self.table.get_children())
        names = (
            set(self.values)
            if self.editing_defaults
            else set(self.logger_defaults) | set(self.values)
        )
        for name in sorted(names):
            value = format(self.values[name], ".15g") if name in self.values else ""
            if self.editing_defaults:
                row = (name, value)
            else:
                logger_default = (
                    format(self.logger_defaults[name], ".15g")
                    if name in self.logger_defaults else ""
                )
                row = (name, logger_default, value)
            self.table.insert("", "end", iid=name, values=row)

    def _edit_cell(self, event: tk.Event) -> str | None:
        if event.widget is not self.table or self.table.identify_region(event.x, event.y) != "cell":
            return None
        name = self.table.identify_row(event.y)
        column = self.table.identify_column(event.x)
        if not name:
            return None
        if self.editing_defaults:
            target = "station_defaults" if column == "#2" else None
        elif column == "#2" and self.station_logger_defaults_file is not None:
            target = "logger_defaults"
        elif column == "#3":
            target = "station"
        else:
            target = None
        if target is None:
            return None
        if self._cell_editor is not None and not self._commit_cell_editor():
            return "break"
        bounds = self.table.bbox(name, column)
        if not bounds:
            return "break"
        self.table.selection_set(name)
        value_map = self.values if target in {"station", "station_defaults"} else self.logger_defaults
        current = value_map.get(name)
        self._cell_edit_target = (name, target)
        self._cell_editor = ttk.Entry(self.table)
        self._cell_editor.place(x=bounds[0], y=bounds[1], width=bounds[2], height=bounds[3])
        if current is not None:
            self._cell_editor.insert(0, format(current, ".15g"))
        self._cell_editor.select_range(0, "end")
        self._cell_editor.focus_set()
        self._cell_editor.bind("<Return>", self._commit_cell_editor)
        self._cell_editor.bind("<FocusOut>", self._commit_cell_editor)
        self._cell_editor.bind("<Escape>", self._cancel_cell_editor)
        return "break"

    def _commit_cell_editor(self, _event: tk.Event | None = None) -> str | bool:
        if self._cell_editor is None or self._cell_edit_target is None:
            return True
        entry = self._cell_editor
        name, target = self._cell_edit_target
        raw = entry.get().strip()
        value: float | None = None
        if raw:
            try:
                parsed = float(raw.replace(",", "."))
            except ValueError:
                messagebox.showerror(self.dialog_title, t("station.invalid_input", name=name), parent=self)
                self.after_idle(lambda: entry.focus_set() if entry.winfo_exists() else None)
                return False
            if not math.isfinite(parsed):
                messagebox.showerror(self.dialog_title, t("station.invalid_input", name=name), parent=self)
                self.after_idle(lambda: entry.focus_set() if entry.winfo_exists() else None)
                return False
            value = parsed
        target_map = self.values if target in {"station", "station_defaults"} else self.logger_defaults
        if value is None:
            target_map.pop(name, None)
        else:
            target_map[name] = value
        if not self.editing_defaults:
            self.defaults = dict(self.logger_defaults)
        self._cell_editor = None
        self._cell_edit_target = None
        entry.destroy()
        self._refresh()
        if self.table.exists(name):
            self.table.selection_set(name)
        return True

    def _cancel_cell_editor(self, _event: tk.Event | None = None) -> str:
        if self._cell_editor is not None:
            self._cell_editor.destroy()
        self._cell_editor = None
        self._cell_edit_target = None
        return "break"

    def _selected_name(self) -> str | None:
        selection = self.table.selection()
        return selection[0] if selection else None

    def _read_value(self, name: str, initial: str = "") -> float | None:
        value = simpledialog.askstring(
            t("station.set_value"),
            t("station.enter_value", name=name),
            parent=self,
            initialvalue=initial,
        )
        if value is None:
            return None
        try:
            parsed = float(value.strip().replace(",", "."))
        except ValueError:
            messagebox.showerror(self.dialog_title, t("station.invalid_input", name=name), parent=self)
            return None
        if not math.isfinite(parsed):
            messagebox.showerror(self.dialog_title, t("station.invalid_input", name=name), parent=self)
            return None
        return parsed

    def _add(self) -> None:
        name = simpledialog.askstring(
            t("station.add_constant"), t("station.enter_name"), parent=self,
        )
        if name is None:
            return
        name = name.strip()
        try:
            parsed = parse_funcdefs(f"{name} = 1", self.station_file.name)
        except ValueError as exc:
            messagebox.showerror(self.dialog_title, str(exc), parent=self)
            return
        key, definition = next(iter(parsed.items()))
        if key in self.values:
            messagebox.showerror(
                self.dialog_title, t("station.duplicate_name", name=definition["name"]), parent=self,
            )
            return
        shared = self.shared.get(key)
        if shared is not None and (self.editing_defaults or shared["params"] is not None):
            if self.editing_defaults:
                messagebox.showerror(
                    self.dialog_title,
                    t("constdef.name_conflict", name=shared["name"]),
                    parent=self,
                )
                return
            messagebox.showerror(
                self.dialog_title, t("station.function_conflict", name=shared["name"]), parent=self,
            )
            return
        if key in self.general:
            messagebox.showerror(
                self.dialog_title,
                t("constdef.name_conflict", name=self.general[key]["name"]),
                parent=self,
            )
            return
        self.after_idle(self._enter_new_value, key, definition["name"])

    def _enter_new_value(self, key: str, name: str) -> None:
        value = self._read_value(name)
        if value is not None:
            self.values[key] = value
            self._refresh()
            self.table.selection_set(key)

    def _edit(self, *, notify_missing: bool = False) -> None:
        name = self._selected_name()
        if name is None:
            if notify_missing:
                messagebox.showinfo(self.dialog_title, t("station.select_constant"), parent=self)
            return
        initial = format(self.values[name], ".15g") if name in self.values else ""
        value = self._read_value(name, initial)
        if value is not None:
            self.values[name] = value
            self._refresh()
            self.table.selection_set(name)

    def _reset(self) -> None:
        name = self._selected_name()
        if name is None or name not in self.values:
            return
        if self.editing_defaults:
            if self.editing_logger_defaults:
                confirm = t("station.delete_logger_default_confirm", name=name)
            else:
                confirm = t("station.delete_default_confirm", name=name)
            if not messagebox.askyesno(self.dialog_title, confirm, parent=self):
                return
        del self.values[name]
        self._refresh()

    def _use_default(self) -> None:
        if not self.defaults:
            messagebox.showinfo(
                self.dialog_title,
                t("station.no_defaults"),
                parent=self,
            )
            return
        selected = self._selected_name()
        self.values.update(self.defaults)
        self._refresh()
        if selected is not None:
            self.table.selection_set(selected)

    def _reload_defaults(self) -> None:
        self.logger_defaults = (
            load_station_constants(logger_defaults_source(self.station_logger_defaults_file))
            if self.station_logger_defaults_file is not None else {}
        )
        if self.same_station_and_logger_file:
            self.values = self.logger_defaults
        self.defaults = dict(self.logger_defaults)
        self._refresh()
        if self.on_saved:
            self.on_saved()

    def _save(self) -> None:
        if not self._commit_cell_editor():
            return
        try:
            if self.editing_defaults:
                save_station_constants(self.station_file, self.values)
            else:
                profiles: dict[str | Path, dict[str, float]] = {}
                if self.station_logger_defaults_file is not None:
                    profiles[self.station_logger_defaults_file] = self.logger_defaults
                profiles[self.station_file] = self.values
                save_station_constants_batch(profiles)
        except (OSError, ValueError) as exc:
            messagebox.showerror(self.dialog_title, str(exc), parent=self)
            return
        if self.on_saved:
            self.on_saved()
        self.destroy()
