"""Editor voor importprofielen (UI-component)."""
from __future__ import annotations

import csv
from dataclasses import replace
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from typing import Callable

from import_profiles import DEFAULT_PROFILE_IDS, ColumnMapping, ImportProfile, ImportProfileManager
from import_manager import is_licor_profile, parse_licor_blocks
from file_dialogs import choose_data_file
from i18n import t
from window_utils import focus_registered_window, register_window


class ImportManagerEditor(tk.Toplevel):
    """Editor-venster voor importprofielen."""

    def __init__(
        self,
        parent: tk.Tk,
        profiles_dir: Path,
        on_changed: Callable[[str, ImportProfile], None] | None = None,
        available_columns: list[str] | None = None,
        source_file: Path | None = None,
    ):
        super().__init__(parent)
        self.title(t("import_manager.title", default="Import Manager"))
        self.geometry("1000x700")
        self.manager = ImportProfileManager(profiles_dir)
        self.on_changed = on_changed or (lambda *_: None)
        self.current_profile_id: str | None = None
        self.current_profile: ImportProfile | None = None
        self._updating_profile_ui = False
        self.loaded_file_columns = available_columns or []
        self.source_file = source_file
        self.profile_files: dict[str, Path] = {}
        self.metadata_fields: list[str] = []
        
        self._build_ui()
        self._refresh_profile_list()
        if source_file:
            profile = self.manager.get_profile_for_file(source_file)
            for index, (profile_id, candidate) in enumerate(self.manager.list_profiles()):
                if candidate is profile:
                    self.profile_files[profile_id] = source_file
                    self.profile_listbox.selection_set(index)
                    self._on_profile_selected()
                    break

    def _build_ui(self) -> None:
        """Bouw de UI op."""
        # Linkerkant: Profielenlijst
        left_frame = ttk.Frame(self, width=300)
        left_frame.pack(side="left", fill="y", padx=5, pady=5)
        left_frame.pack_propagate(False)

        ttk.Label(left_frame, text=t("import_manager.profiles", default="Profiles:"), font=("Helvetica", 10, "bold")).pack(anchor="w")

        self.profile_listbox = tk.Listbox(left_frame, height=20, width=35)
        self.profile_listbox.pack(fill="both", expand=True, pady=5)
        self.profile_listbox.bind("<<ListboxSelect>>", self._on_profile_selected)

        button_frame = ttk.Frame(left_frame)
        button_frame.pack(fill="x", pady=5)
        ttk.Button(button_frame, text=t("action.new", default="New"), command=self._new_profile).pack(side="left", padx=2)
        ttk.Button(button_frame, text=t("action.duplicate", default="Duplicate"), command=self._duplicate_profile).pack(side="left", padx=2)
        self.delete_button = ttk.Button(button_frame, text=t("action.delete", default="Delete"), command=self._delete_profile, state="disabled")
        self.delete_button.pack(side="left", padx=2)
        ttk.Button(left_frame, text=t("import_manager.restore_defaults", default="Restore defaults"),
                   command=self._restore_defaults).pack(fill="x", pady=5)

        # Close knop onderaan linkerkant
        close_frame = ttk.Frame(left_frame)
        close_frame.pack(fill="x", pady=5)
        ttk.Button(close_frame, text=t("action.close", default="Close"), command=self.destroy).pack(side="left", padx=2, fill="x", expand=True)

        # Rechterkant: Profieldetails
        right_frame = ttk.Frame(self)
        right_frame.pack(side="right", fill="both", expand=True, padx=5, pady=5)

        self.notebook = ttk.Notebook(right_frame)
        self.notebook.pack(fill="both", expand=True)

        # Tab 1: Basisinstellingen
        self.settings_frame = ttk.Frame(self.notebook)
        self.notebook.add(self.settings_frame, text=t("import_manager.settings", default="Settings"))
        self._build_settings_tab()

    def _build_settings_tab(self) -> None:
        """Basisinstellingen tab."""
        canvas = tk.Canvas(self.settings_frame)
        scrollbar = ttk.Scrollbar(self.settings_frame, orient="vertical", command=canvas.yview)
        scrollable_frame = ttk.Frame(canvas)
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all")),
        )
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Naam
        ttk.Label(scrollable_frame, text=t("import_manager.name", default="Profile Name:")).grid(row=0, column=0, sticky="e", padx=5, pady=5)
        self.name_var = tk.StringVar()
        ttk.Entry(scrollable_frame, textvariable=self.name_var, width=40).grid(row=0, column=1, sticky="ew", padx=5, pady=5)
        self.name_var.trace("w", lambda *_: self._on_settings_changed())

        # Bestandsextensies
        ttk.Label(scrollable_frame, text=t("import_manager.extensions", default="File Extensions:")).grid(row=1, column=0, sticky="e", padx=5, pady=5)
        self.extensions_var = tk.StringVar()
        ttk.Entry(scrollable_frame, textvariable=self.extensions_var, width=40).grid(row=1, column=1, sticky="ew", padx=5, pady=5)
        self.extensions_var.trace("w", lambda *_: self._on_settings_changed())
        ttk.Label(scrollable_frame, text=t("import_manager.extensions_hint", default="e.g., .81x,.txt (comma-separated)"), font=("Helvetica", 8, "italic")).grid(row=2, column=1, sticky="w", padx=5)

        # Scheidingsteken
        ttk.Label(scrollable_frame, text=t("import_manager.delimiter", default="Delimiter:")).grid(row=3, column=0, sticky="e", padx=5, pady=5)
        self.delimiter_var = tk.StringVar(value=",")
        delimiter_combo = ttk.Combobox(scrollable_frame, textvariable=self.delimiter_var, values=[",", "\t", ";", "|", " "], width=5, state="readonly")
        delimiter_combo.grid(row=3, column=1, sticky="w", padx=5, pady=5)
        delimiter_combo.bind("<<ComboboxSelected>>", lambda *_: self._on_settings_changed())

        # Rijen overslaan
        ttk.Label(scrollable_frame, text=t("import_manager.skip_rows", default="Skip Rows:")).grid(row=4, column=0, sticky="e", padx=5, pady=5)
        self.skip_rows_var = tk.StringVar(value="0")
        ttk.Spinbox(scrollable_frame, from_=0, to=100, textvariable=self.skip_rows_var, width=10).grid(row=4, column=1, sticky="w", padx=5, pady=5)
        self.skip_rows_var.trace("w", lambda *_: self._on_settings_changed())

        # Header-rij
        ttk.Label(scrollable_frame, text=t("import_manager.header_row", default="Header Row:")).grid(row=5, column=0, sticky="e", padx=5, pady=5)
        self.header_row_var = tk.StringVar(value="0")
        ttk.Spinbox(scrollable_frame, from_=0, to=100, textvariable=self.header_row_var, width=10).grid(row=5, column=1, sticky="w", padx=5, pady=5)
        self.header_row_var.trace("w", lambda *_: self._on_settings_changed())

        # Timestamp-kolom (voor datum/tijd gegevens)
        ttk.Label(scrollable_frame, text=t("import_manager.timestamp_column", default="Timestamp Column:")).grid(row=6, column=0, sticky="e", padx=5, pady=5)
        self.timestamp_column_var = tk.StringVar()
        self.timestamp_column_combo = ttk.Combobox(scrollable_frame, textvariable=self.timestamp_column_var, width=37, state="readonly")
        self.timestamp_column_combo.grid(row=6, column=1, sticky="ew", padx=5, pady=5)
        self.timestamp_column_combo.bind("<<ComboboxSelected>>", lambda *_: self._on_settings_changed())

        # Metagegevensprefox (bijv. voor LI-8100 header-regels)
        ttk.Label(scrollable_frame, text=t("import_manager.metadata_prefix", default="Metadata Prefix:")).grid(row=7, column=0, sticky="e", padx=5, pady=5)
        self.metadata_prefix_var = tk.StringVar()
        ttk.Entry(scrollable_frame, textvariable=self.metadata_prefix_var, width=40).grid(row=7, column=1, sticky="ew", padx=5, pady=5)
        self.metadata_prefix_var.trace("w", lambda *_: self._on_settings_changed())

        self.sensor_field_label = ttk.Label(scrollable_frame, text=t("import_manager.sensor_field", default="Sensor ID field:"))
        self.sensor_field_label.grid(row=8, column=0, sticky="e", padx=5, pady=5)
        self.sensor_field_var = tk.StringVar()
        self.sensor_field_combo = ttk.Combobox(scrollable_frame, textvariable=self.sensor_field_var, width=37, state="readonly")
        self.sensor_field_combo.grid(row=8, column=1, sticky="w", padx=5, pady=5)
        self.sensor_field_combo.bind("<<ComboboxSelected>>", lambda *_: self._on_settings_changed())
        self.sensor_file_button = ttk.Button(scrollable_frame, text=t("import_manager.load_file", default="Load File..."), command=self._load_metadata_fields)
        self.sensor_file_button.grid(row=9, column=1, sticky="w", padx=5, pady=5)
        self.file_info_var = tk.StringVar()
        ttk.Label(scrollable_frame, textvariable=self.file_info_var, wraplength=430).grid(row=10, column=1, sticky="w", padx=5, pady=5)

        scrollable_frame.columnconfigure(1, weight=1)

    def _refresh_profile_list(self) -> None:
        """Verversen profielenlijst."""
        self.profile_listbox.delete(0, tk.END)
        for profile_id, profile in self.manager.list_profiles():
            self.profile_listbox.insert(tk.END, f"{profile.name} ({profile_id})")

    def _on_profile_selected(self, event: tk.Event | None = None) -> None:
        """Profiel geselecteerd."""
        selection = self.profile_listbox.curselection()
        if not selection:
            self.current_profile_id = None
            self.current_profile = None
            self._update_profile_ui()
            return
        
        idx = selection[0]
        profile_id, _ = self.manager.list_profiles()[idx]
        self.current_profile_id = profile_id
        self.current_profile = self.manager.get_profile(profile_id)
        self.loaded_file_columns = []
        self.metadata_fields = []
        sample = self.profile_files.pop(profile_id, None)
        if self.current_profile and sample:
            self._read_metadata_fields(sample)
        self._update_profile_ui()

    def _update_profile_ui(self) -> None:
        """Werk het profiel-UI bij."""
        self._updating_profile_ui = True
        try:
            sequential = self.current_profile is not None and is_licor_profile(self.current_profile)
            for widget in (self.sensor_field_label, self.sensor_field_combo):
                widget.grid() if sequential else widget.grid_remove()
            sample = self.profile_files.get(self.current_profile_id or "")
            self.file_info_var.set(
                t("import_manager.sample_loaded", default="Example file: {name}", name=sample.name)
                if sample else t("import_manager.sample_needed", default="Load an example file to choose its columns and metadata fields.")
            )
            self.delete_button.configure(state="normal" if self.current_profile else "disabled")
            if self.current_profile is None:
                self.name_var.set("")
                self.extensions_var.set("")
                self.delimiter_var.set(",")
                self.skip_rows_var.set("0")
                self.header_row_var.set("0")
                self.timestamp_column_var.set("")
                self.metadata_prefix_var.set("")
                self.sensor_field_var.set("")
                return
            self.name_var.set(self.current_profile.name)
            self.extensions_var.set(",".join(self.current_profile.file_extensions))
            self.delimiter_var.set(self.current_profile.delimiter)
            self.skip_rows_var.set(str(self.current_profile.skip_rows))
            self.header_row_var.set(str(self.current_profile.header_row))
            self.timestamp_column_var.set(self.current_profile.timestamp_column)
            self.timestamp_column_combo.configure(values=self.loaded_file_columns)
            self.metadata_prefix_var.set(self.current_profile.metadata_prefix)
            self.sensor_field_combo.configure(values=[t("import_manager.no_sensor", default="(None)"), *self.metadata_fields])
            self.sensor_field_var.set(self.current_profile.sensor_id_field or t("import_manager.no_sensor", default="(None)"))
        finally:
            self._updating_profile_ui = False

    def _on_settings_changed(self) -> None:
        """Instellingen gewijzigd."""
        if self.current_profile is None or self._updating_profile_ui:
            return
        profile = replace(
            self.current_profile,
            name=self.name_var.get(),
            file_extensions=[e.strip() for e in self.extensions_var.get().split(",") if e.strip()],
            delimiter=self.delimiter_var.get(),
        )
        try:
            profile.skip_rows = int(self.skip_rows_var.get())
        except ValueError:
            pass
        try:
            profile.header_row = int(self.header_row_var.get())
        except ValueError:
            pass
        profile.timestamp_column = self.timestamp_column_var.get()
        profile.metadata_prefix = self.metadata_prefix_var.get()
        if is_licor_profile(profile):
            sensor_field = self.sensor_field_var.get()
            profile.sensor_id_field = "" if sensor_field == t("import_manager.no_sensor", default="(None)") else sensor_field
        if self.current_profile_id:
            try:
                self.manager.save_profile(self.current_profile_id, profile)
            except (OSError, ValueError) as exc:
                self._update_profile_ui()
                messagebox.showerror(t("action.warning", default="Warning"), str(exc), parent=self)
                return
            self.current_profile = profile
            for widget in (self.sensor_field_label, self.sensor_field_combo):
                widget.grid() if is_licor_profile(profile) else widget.grid_remove()
            self.on_changed(self.current_profile_id, profile)

    def _new_profile(self) -> None:
        """Nieuw profiel."""
        name = simpledialog.askstring(
            t("import_manager.new_profile", default="New Profile"),
            t("import_manager.enter_name", default="Enter profile name:"),
        )
        if not name:
            return
        profile = ImportProfile(name=name)
        profile_id = name.lower().replace(" ", "_")
        if self.manager.get_profile(profile_id) is not None or profile_id in DEFAULT_PROFILE_IDS:
            messagebox.showerror(t("action.warning", default="Warning"),
                                 t("import_manager.profile_exists", default="A profile with this name already exists."), parent=self)
            return
        try:
            self.manager.save_profile(profile_id, profile)
        except (OSError, ValueError) as exc:
            messagebox.showerror(t("action.warning", default="Warning"), str(exc), parent=self)
            return
        self._refresh_profile_list()
        self.on_changed(profile_id, profile)

    def _duplicate_profile(self) -> None:
        """Profiel dupliceren."""
        if self.current_profile is None:
            messagebox.showwarning(t("action.warning", default="Warning"), t("import_manager.select_profile", default="Select a profile first."))
            return
        name = simpledialog.askstring(
            t("import_manager.duplicate", default="Duplicate Profile"),
            t("import_manager.new_name", default="Enter new profile name:"),
            initialvalue=f"{self.current_profile.name} Copy",
        )
        if not name:
            return
        new_profile = ImportProfile(
            name=name,
            file_extensions=[],
            delimiter=self.current_profile.delimiter,
            skip_rows=self.current_profile.skip_rows,
            header_row=self.current_profile.header_row,
            timestamp_column=self.current_profile.timestamp_column,
            enabled_columns=self.current_profile.enabled_columns.copy(),
            column_mappings=[ColumnMapping(m.source_column, m.target_column, m.data_type) for m in self.current_profile.column_mappings],
            metadata_prefix=self.current_profile.metadata_prefix,
            sensor_id_field=self.current_profile.sensor_id_field,
        )
        profile_id = name.lower().replace(" ", "_")
        if self.manager.get_profile(profile_id) is not None or profile_id in DEFAULT_PROFILE_IDS:
            messagebox.showerror(t("action.warning", default="Warning"),
                                 t("import_manager.profile_exists", default="A profile with this name already exists."), parent=self)
            return
        try:
            self.manager.save_profile(profile_id, new_profile)
        except (OSError, ValueError) as exc:
            messagebox.showerror(t("action.warning", default="Warning"), str(exc), parent=self)
            return
        self._refresh_profile_list()
        self.on_changed(profile_id, new_profile)
        messagebox.showinfo(t("import_manager.duplicate", default="Duplicate Profile"),
                            t("import_manager.duplicate_extensions", default="Assign an unused extension to the new profile."), parent=self)

    def _read_metadata_fields(self, path: Path) -> None:
        try:
            lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            if self.current_profile and is_licor_profile(self.current_profile):
                blocks = parse_licor_blocks(lines)
                metadata_fields = sorted({key for metadata, _, _ in blocks for key in metadata})
                columns = list(dict.fromkeys(column for _, columns, _ in blocks for column in columns))
            else:
                from viewer import read_dat_file
                metadata_fields = []
                if self.current_profile_id not in ("campbell_toa5", "generic_csv"):
                    from import_manager import DataImporter
                    assert self.current_profile is not None
                    data = DataImporter(self.manager).import_file(path, self.current_profile)
                else:
                    data = read_dat_file(path)
                columns = list(data.columns)
        except (OSError, ValueError, csv.Error) as exc:
            messagebox.showerror(t("action.warning", default="Warning"), str(exc), parent=self)
            return
        self.source_file = path
        if self.current_profile_id:
            self.profile_files[self.current_profile_id] = path
        self.metadata_fields = metadata_fields
        self.loaded_file_columns = columns
        self.sensor_field_combo.configure(values=[t("import_manager.no_sensor", default="(None)"), *self.metadata_fields])
        self.timestamp_column_combo.configure(values=self.loaded_file_columns)
        self.file_info_var.set(t("import_manager.sample_loaded", default="Example file: {name}", name=path.name))

    def _load_metadata_fields(self) -> None:
        if self.current_profile is None:
            messagebox.showwarning(t("action.warning", default="Warning"), t("import_manager.select_profile", default="Select a profile first."), parent=self)
            return
        selected = choose_data_file(
            self, t("import_manager.choose_metadata_file", default="Choose a file to load columns and metadata"),
        )
        if selected:
            self._read_metadata_fields(Path(selected))

    def _delete_profile(self) -> None:
        """Profiel verwijderen."""
        if self.current_profile is None:
            return
        if not messagebox.askyesno(
            t("action.confirm", default="Confirm"),
            t("import_manager.confirm_delete", default="Delete this profile?"),
        ):
            return
        if self.current_profile_id:
            try:
                self.manager.delete_profile(self.current_profile_id)
            except OSError as exc:
                messagebox.showerror(t("action.warning", default="Warning"), str(exc), parent=self)
                return
        self.current_profile_id = None
        self.current_profile = None
        self._refresh_profile_list()
        self._update_profile_ui()

    def _restore_defaults(self) -> None:
        try:
            blocked = self.manager.restore_defaults()
        except (OSError, ValueError) as exc:
            messagebox.showerror(t("action.warning", default="Warning"), str(exc), parent=self)
            return
        self._refresh_profile_list()
        self.current_profile_id = None
        self.current_profile = None
        self._update_profile_ui()
        if blocked:
            messagebox.showwarning(
                t("import_manager.restore_defaults", default="Restore defaults"),
                t("import_manager.restore_blocked", default="Not restored because an extension is already in use: {profiles}.",
                  profiles=", ".join(blocked)), parent=self,
            )
        else:
            messagebox.showinfo(t("import_manager.restore_defaults", default="Restore defaults"),
                                t("import_manager.restore_done", default="Default profiles restored."), parent=self)

