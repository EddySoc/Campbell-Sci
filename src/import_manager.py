"""Importeren van data volgens profielen."""
from __future__ import annotations

import csv
from pathlib import Path
import pandas as pd

from i18n import t
from import_profiles import ImportProfile, ImportProfileManager, normalize_extension


def is_licor_profile(profile: ImportProfile) -> bool:
    return any(normalize_extension(extension) == ".81x" for extension in profile.file_extensions)


def select_timestamp(data: pd.DataFrame, column: str) -> pd.DataFrame:
    if not column:
        return data
    if column not in data.columns:
        raise ValueError(t("import_manager.timestamp_missing_file", default="The file has no timestamp column {column}.", column=column))
    return data[[column, *[name for name in data.columns if name != column]]]


def parse_licor_blocks(lines: list[str]) -> list[tuple[dict[str, str], list[str], list[list[str]]]]:
    """Parse each LI-8100 observation, including metadata on both sides of its table."""
    blocks: list[tuple[dict[str, str], list[str], list[list[str]]]] = []
    metadata: dict[str, str] | None = None
    columns: list[str] = []
    rows: list[list[str]] = []
    in_table = False

    def finish() -> None:
        if metadata is not None:
            if not columns or not rows:
                raise ValueError(t("import_manager.block_empty", default="LI-8100 observation has no table or data rows."))
            blocks.append((metadata, columns, rows))

    for line_number, line in enumerate(lines, 1):
        if line.startswith("LI-8100:"):
            finish()
            metadata, columns, rows, in_table = {}, [], [], False
            continue
        if metadata is None or not line.strip():
            continue
        if line.startswith("Type\t"):
            if columns:
                raise ValueError(t("import_manager.multiple_tables", default="Multiple tables in an LI-8100 observation at line {line}.", line=line_number))
            columns = next(csv.reader([line], delimiter="\t"))
            if not all(columns) or len(set(columns)) != len(columns):
                raise ValueError(t("import_manager.invalid_header", default="Invalid LI-8100 table header at line {line}.", line=line_number))
            in_table = True
            continue
        name, separator, value = line.partition("\t")
        if separator and name.endswith(":"):
            in_table = False
            name = name[:-1].strip()
            value = value.strip()
            if name in metadata and metadata[name] != value:
                raise ValueError(t("import_manager.duplicate_metadata", default="Duplicate metadata field {field} at line {line}.", field=name, line=line_number))
            metadata[name] = value
        elif in_table:
            fields = next(csv.reader([line], delimiter="\t"))
            if len(fields) > len(columns):
                raise ValueError(t("import_manager.too_many_fields", default="Too many table fields at line {line}.", line=line_number))
            # LI-8100 error events carry their message immediately after Date.
            if fields[0] == "-1" and len(fields) == 4 and columns[:3] == ["Type", "Etime", "Date"] and "Annotation" in columns:
                row = fields[:3] + [""] * (len(columns) - 3)
                row[columns.index("Annotation")] = fields[3]
                rows.append(row)
            else:
                rows.append(fields + [""] * (len(columns) - len(fields)))
        else:
            raise ValueError(t("import_manager.invalid_line", default="Unrecognized LI-8100 line {line}.", line=line_number))
    finish()
    if not blocks:
        raise ValueError(t("import_manager.no_observations", default="No LI-8100 observations found."))
    return blocks


class DataImporter:
    """Importeer gegevens aan de hand van importprofielen."""

    def __init__(self, profiles_manager: ImportProfileManager):
        self.manager = profiles_manager

    def import_file(self, file_path: Path, profile: ImportProfile | None = None) -> pd.DataFrame:
        """
        Importeer een bestand met een profiel.
        
        Als geen profiel is gegeven, wordt deze op extensie gedetecteerd.
        """
        if profile is None:
            profile = self.manager.get_profile_for_file(file_path)
            if profile is None:
                raise ValueError(t("err.no_profile", name=file_path.name))
        
        try:
            lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            raise ValueError(t("err.file_read", name=file_path.name, error=exc))
        
        # Verwerk profieel-specifieke logica
        if is_licor_profile(profile):
            return self._import_licor_81x(lines, profile)
        
        # Generieke CSV/TSV import
        return self._import_generic(file_path, lines, profile)

    def _import_licor_81x(self, lines: list[str], profile: ImportProfile) -> pd.DataFrame:
        """Importeer alle LI-8100-observaties als één dataframe."""
        if profile.sensor_id_field.strip():
            frames = self._licor_sensor_frames(lines, profile)
            return pd.concat(frames.values()).sort_index().reset_index(drop=True)
        frames = []
        for index, (_, columns, rows) in enumerate(parse_licor_blocks(lines), 1):
            if profile.timestamp_column not in columns:
                raise ValueError(t("import_manager.timestamp_missing", default="Observation {number} has no timestamp column {column}.", number=index, column=profile.timestamp_column))
            frames.append(pd.DataFrame(rows, columns=columns))
        frame = select_timestamp(pd.concat(frames, ignore_index=True), profile.timestamp_column)
        frame.attrs["header_row_count"] = 0
        frame.attrs["generic_csv"] = ","
        return frame

    def import_sensor_file(self, file_path: Path, profile: ImportProfile) -> dict[str, pd.DataFrame]:
        try:
            lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            raise ValueError(t("err.file_read", name=file_path.name, error=exc)) from exc
        return self._licor_sensor_frames(lines, profile)

    def _licor_sensor_frames(self, lines: list[str], profile: ImportProfile) -> dict[str, pd.DataFrame]:
        blocks = parse_licor_blocks(lines)
        field = profile.sensor_id_field.strip().rstrip(":")
        if not field:
            if "Port#" not in blocks[0][0]:
                return {}
            field = "Port#"
        groups: dict[str, list[pd.DataFrame]] = {}
        row_offset = 0
        for index, (metadata, columns, rows) in enumerate(blocks, 1):
            sensor = metadata.get(field, "").strip()
            if not sensor:
                raise ValueError(t("import_manager.sensor_field_missing", default="Observation {number} has no value for metadata field {field}.", number=index, field=field))
            if profile.timestamp_column not in columns:
                raise ValueError(t("import_manager.timestamp_missing", default="Observation {number} has no timestamp column {column}.", number=index, column=profile.timestamp_column))
            frame = pd.DataFrame(rows, columns=columns)
            frame.index = pd.RangeIndex(row_offset, row_offset + len(frame))
            row_offset += len(frame)
            groups.setdefault(sensor, []).append(frame)
        result: dict[str, pd.DataFrame] = {}
        for sensor, frames in groups.items():
            frame = pd.concat(frames)
            timestamp = profile.timestamp_column
            frame = frame[[timestamp, *[column for column in frame.columns if column != timestamp]]]
            frame.attrs["header_row_count"] = 0
            frame.attrs["generic_csv"] = ","
            result[sensor] = frame
        return result

    def _import_generic(self, file_path: Path, lines: list[str], profile: ImportProfile) -> pd.DataFrame:
        """Generieke CSV/TSV import."""
        try:
            data = pd.read_csv(
                file_path,
                sep=profile.delimiter,
                skiprows=profile.skip_rows,
                header=profile.header_row,
                engine="python",
                on_bad_lines="skip",
                na_values=["NAN", "NaN", "-", ""],
            )
        except Exception as exc:
            raise ValueError(t("err.parse_error", name=file_path.name, error=exc))
        
        if data.empty:
            raise ValueError(t("err.no_data", name=file_path.name))
        
        data.attrs["header_row_count"] = 0
        data.attrs["generic_csv"] = profile.delimiter
        return data
