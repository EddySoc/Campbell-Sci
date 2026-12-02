"""Importprofielen voor verschillende dataformaten en extensies."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import pandas as pd

from i18n import t

DEFAULT_PROFILE_IDS = ("campbell_toa5", "generic_csv", "licor_81x")


def normalize_extension(extension: str) -> str:
    value = extension.strip().lower()
    return f".{value.lstrip('.')}" if value else ""


@dataclass
class ColumnMapping:
    """Kolomafbeelding: bronkolomnaam → doelnaam en verwerking."""
    source_column: str
    target_column: str
    data_type: str = "string"  # string, float, datetime, skip
    
    def to_dict(self) -> dict[str, str]:
        return {
            "source": self.source_column,
            "target": self.target_column,
            "type": self.data_type,
        }

    @classmethod
    def from_dict(cls, d: dict[str, str]) -> ColumnMapping:
        return cls(
            source_column=d.get("source", ""),
            target_column=d.get("target", ""),
            data_type=d.get("type", "string"),
        )


@dataclass
class ImportProfile:
    """Importprofiel voor een bestandsformaat."""
    name: str
    file_extensions: list[str] = field(default_factory=list)
    delimiter: str = ","
    skip_rows: int = 0
    header_row: int = 0
    timestamp_column: str = ""
    enabled_columns: list[str] = field(default_factory=list)
    column_mappings: list[ColumnMapping] = field(default_factory=list)
    metadata_prefix: str = ""  # bijv. "LI-8100:" voor header-regels
    sensor_id_field: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "file_extensions": self.file_extensions,
            "delimiter": self.delimiter,
            "skip_rows": self.skip_rows,
            "header_row": self.header_row,
            "timestamp_column": self.timestamp_column,
            "enabled_columns": self.enabled_columns,
            "column_mappings": [m.to_dict() for m in self.column_mappings],
            "metadata_prefix": self.metadata_prefix,
            "sensor_id_field": self.sensor_id_field,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> ImportProfile:
        return cls(
            name=d.get("name", "Unnamed"),
            file_extensions=d.get("file_extensions", []),
            delimiter=d.get("delimiter", ","),
            skip_rows=d.get("skip_rows", 0),
            header_row=d.get("header_row", 0),
            timestamp_column=d.get("timestamp_column", ""),
            enabled_columns=d.get("enabled_columns", []),
            column_mappings=[ColumnMapping.from_dict(m) for m in d.get("column_mappings", [])],
            metadata_prefix=d.get("metadata_prefix", ""),
            sensor_id_field=d.get(
                "sensor_id_field",
                "Port#" if any(normalize_extension(ext) == ".81x" for ext in d.get("file_extensions", [])) else "",
            ),
        )


class ImportProfileManager:
    """Beheer van importprofielen."""

    def __init__(self, profiles_dir: Path):
        self.profiles_dir = profiles_dir
        self.profiles_dir.mkdir(parents=True, exist_ok=True)
        self.profiles: dict[str, ImportProfile] = {}
        self.deleted_defaults_path = profiles_dir / "deleted_defaults.json"
        self.deleted_defaults: set[str] = set()
        if self.deleted_defaults_path.exists():
            deleted = json.loads(self.deleted_defaults_path.read_text(encoding="utf-8"))
            if not isinstance(deleted, list) or not all(isinstance(item, str) for item in deleted):
                raise ValueError(t("import_manager.invalid_deleted_defaults", default="Invalid deleted-default profiles list."))
            self.deleted_defaults = set(deleted)
        self._load_all_profiles()
        self._ensure_defaults()

    def _default_profiles(self) -> dict[str, ImportProfile]:
        return {
            "campbell_toa5": ImportProfile(
                name="Campbell TOA5", file_extensions=[".dat"], delimiter=",",
                timestamp_column="TIMESTAMP",
            ),
            "generic_csv": ImportProfile(name="CSV / TXT", file_extensions=[".csv", ".txt"]),
            "licor_81x": ImportProfile(
                name="LI-8100 (Licor)", file_extensions=[".81x"], delimiter="\t",
                timestamp_column="Date", metadata_prefix="LI-8100:", sensor_id_field="Port#",
            ),
        }

    def _claimed_extensions(self, exclude_id: str | None = None) -> set[str]:
        return {
            normalize_extension(extension)
            for profile_id, profile in self.profiles.items() if profile_id != exclude_id
            for extension in profile.file_extensions if normalize_extension(extension)
        }

    def _ensure_defaults(self) -> None:
        """Zorg voor standaardprofielen zonder bestaande profielen te overschrijven."""
        for profile_id, profile in self._default_profiles().items():
            if profile_id in self.profiles or profile_id in self.deleted_defaults:
                continue
            claimed = self._claimed_extensions()
            profile.file_extensions = [ext for ext in profile.file_extensions if ext not in claimed]
            if profile.file_extensions:
                self.profiles[profile_id] = profile

    def _save_deleted_defaults(self) -> None:
        self.deleted_defaults_path.write_text(
            json.dumps(sorted(self.deleted_defaults), indent=2), encoding="utf-8"
        )

    def restore_defaults(self) -> list[str]:
        """Herstel ontbrekende standaardprofielen zonder bestaande extensies over te nemen."""
        blocked: list[str] = []
        for profile_id, profile in self._default_profiles().items():
            if profile_id in self.profiles:
                continue
            if set(profile.file_extensions) & self._claimed_extensions():
                blocked.append(profile.name)
                continue
            self.save_profile(profile_id, profile)
        return blocked

    def _load_all_profiles(self) -> None:
        """Laad alle profielen uit de profielenmap."""
        for profile_file in self.profiles_dir.glob("*.importdef"):
            if profile_file.stem in self.deleted_defaults:
                continue
            try:
                data = json.loads(profile_file.read_text(encoding="utf-8"))
                profile = ImportProfile.from_dict(data)
                self.profiles[profile_file.stem] = profile
            except (OSError, json.JSONDecodeError, ValueError):
                pass

    def save_profile(self, profile_id: str, profile: ImportProfile) -> None:
        """Sla een profiel op."""
        conflicts = self._claimed_extensions(exclude_id=profile_id)
        for extension in profile.file_extensions:
            normalized = normalize_extension(extension)
            if normalized and normalized in conflicts:
                raise ValueError(t("import_manager.extension_conflict", default="Extension {extension} is already assigned to another profile.", extension=normalized))
        profile_file = self.profiles_dir / f"{profile_id}.importdef"
        profile_file.write_text(json.dumps(profile.to_dict(), indent=2), encoding="utf-8")
        if profile_id in self.deleted_defaults:
            self.deleted_defaults.remove(profile_id)
            self._save_deleted_defaults()
        self.profiles[profile_id] = profile

    def delete_profile(self, profile_id: str) -> None:
        """Verwijder een profiel."""
        profile_file = self.profiles_dir / f"{profile_id}.importdef"
        mark_deleted = profile_id in DEFAULT_PROFILE_IDS and profile_id not in self.deleted_defaults
        if mark_deleted:
            self.deleted_defaults.add(profile_id)
            try:
                self._save_deleted_defaults()
            except OSError:
                self.deleted_defaults.remove(profile_id)
                raise
        try:
            if profile_file.exists():
                profile_file.unlink()
        except OSError:
            if mark_deleted:
                self.deleted_defaults.remove(profile_id)
                self._save_deleted_defaults()
            raise
        self.profiles.pop(profile_id, None)

    def get_profile_for_file(self, file_path: Path) -> ImportProfile | None:
        """Detecteer het geschikte profiel op basis van bestandsextensie."""
        suffix = file_path.suffix.lower()
        matches = [profile for profile in self.profiles.values()
                   if suffix in (normalize_extension(extension) for extension in profile.file_extensions)]
        if len(matches) > 1:
            raise ValueError(t("import_manager.extension_conflict", default="Extension {extension} is already assigned to another profile.", extension=suffix))
        return matches[0] if matches else None

    def list_profiles(self) -> list[tuple[str, ImportProfile]]:
        """Lijst alle profielen (id, profiel)."""
        return sorted(self.profiles.items())

    def get_profile(self, profile_id: str) -> ImportProfile | None:
        """Haal een profiel op."""
        return self.profiles.get(profile_id)
