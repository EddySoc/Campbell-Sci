from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from constant_definitions import load_constant_definitions, parse_constant_definitions, save_constant_definitions
from formulas import load_funcdefs
from i18n import t
from station_constants import load_station_constants


class GeneralConstantsEditor(tk.Toplevel):
    def __init__(
        self,
        parent: tk.Misc,
        constants_file: str | Path,
        function_directory: str | Path,
        station_defaults_file: str | Path,
        station_constants_directory: str | Path,
        on_saved: Callable[[], None] | None = None,
    ):
        super().__init__(parent)
        self.constants_file = Path(constants_file)
        self.function_directory = Path(function_directory)
        self.station_defaults_file = Path(station_defaults_file)
        self.station_constants_directory = Path(station_constants_directory)
        self.on_saved = on_saved
        self.title(t("constdef.title"))
        self.geometry("760x480")
        self.transient(parent)

        ttk.Label(self, text=t("constdef.instructions"), wraplength=730).pack(
            anchor="w", padx=12, pady=(12, 8)
        )
        self.text = tk.Text(self, wrap="none", font=("Consolas", 10), undo=True)
        self.text.pack(fill="both", expand=True, padx=12)
        if self.constants_file.is_file():
            content = self.constants_file.read_text(encoding="utf-8")
        else:
            content = "# General constants: NAME @ Group = value or formula\n"
        self.text.insert("1.0", content)

        controls = ttk.Frame(self, padding=(12, 8))
        controls.pack(fill="x")
        ttk.Button(controls, text=t("button.close"), command=self.destroy).pack(side="right")
        ttk.Button(controls, text=t("button.save"), command=self._save).pack(side="right", padx=6)
        self.grab_set()

    def _save(self) -> None:
        content = self.text.get("1.0", "end-1c")
        try:
            definitions = parse_constant_definitions(content, self.constants_file.name)
            functions = load_funcdefs(self.function_directory)
            station_defaults = load_station_constants(self.station_defaults_file)
            for defaults_file in self.station_constants_directory.glob("*.stationdefault"):
                if defaults_file.resolve() == self.station_defaults_file.resolve():
                    continue
                station_defaults.update(load_station_constants(defaults_file))
            conflicts = set(definitions) & (set(functions) | set(station_defaults))
            if conflicts:
                raise ValueError(t("constdef.name_conflict", name=sorted(conflicts)[0]))
            for station_file in self.station_constants_directory.glob("*.stationdef"):
                station_values = load_station_constants(station_file)
                conflicts = set(definitions) & set(station_values)
                if conflicts:
                    raise ValueError(t(
                        "constdef.station_conflict",
                        name=sorted(conflicts)[0],
                        station=station_file.stem,
                    ))
            save_constant_definitions(self.constants_file, content)
            load_constant_definitions(self.constants_file)
        except (OSError, ValueError) as exc:
            messagebox.showerror(t("constdef.title"), str(exc), parent=self)
            return
        if self.on_saved:
            self.on_saved()
        self.destroy()
