from __future__ import annotations

import math
import os
from pathlib import Path
import re
import tempfile
from typing import Any
from urllib.parse import quote

from constant_definitions import load_constant_definitions
from formulas import backup_original, load_funcdefs, parse_funcdefs
from i18n import t


def station_key(logger: str, location: str | None) -> str:
    parts = [logger.strip().upper()]
    if location:
        parts.append(location.strip().upper())
    return "_".join(part for part in parts if part)


def station_constants_path(
    logger: str,
    location: str | None,
    directory: str | Path,
) -> Path:
    key = station_key(logger, location)
    if not key:
        raise ValueError("A logger name is required for station constants")
    return Path(directory) / f"{quote(key, safe='_-')}.stationdef"


def station_defaults_path(logger: str, directory: str | Path) -> Path:
    key = station_key(logger, None)
    if not key:
        raise ValueError("A logger name is required for station defaults")
    return Path(directory) / f"{quote(key, safe='_-')}.stationdef"


def logger_defaults_source(path: str | Path) -> Path:
    source = Path(path)
    if source.suffix.casefold() == ".stationdef" and not source.is_file():
        legacy = source.with_suffix(".stationdefault")
        if legacy.is_file():
            return legacy
    return source


def _numeric_value(value: str, source: str, name: str) -> float:
    try:
        number = float(value.strip().replace(",", "."))
    except ValueError as exc:
        raise ValueError(t("station.invalid_value", name=name, source=source)) from exc
    if not math.isfinite(number):
        raise ValueError(t("station.invalid_value", name=name, source=source))
    return number


def load_station_constants(path: str | Path) -> dict[str, float]:
    source = Path(path)
    if not source.is_file():
        return {}
    text = source.read_text(encoding="utf-8")
    names: set[str] = set()
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        head, separator, _body = stripped.partition("=")
        name_match = re.match(r"^([A-Za-z_]\w*)", head.strip())
        if not separator or name_match is None:
            continue
        name = name_match.group(1).upper()
        if name in names:
            raise ValueError(t("station.duplicate", name=name, source=f"{source.name}:{number}"))
        names.add(name)

    macros = parse_funcdefs(text, source.name)
    values: dict[str, float] = {}
    for key, macro in macros.items():
        if macro["params"] is not None:
            raise ValueError(t("station.constants_only", name=macro["name"], source=source.name))
        values[key] = _numeric_value(macro["body"], source.name, macro["name"])
    return values


def _station_constants_text(path: Path, values: dict[str, float]) -> str:
    target = Path(path)
    lines = ["# Station constants: NAME = numeric value"]
    normalized: dict[str, float] = {}
    for name, value in values.items():
        number = _numeric_value(str(value), target.name, name)
        definition = parse_funcdefs(f"{name} = {number!r}", target.name)
        key, macro = next(iter(definition.items()))
        if macro["params"] is not None:
            raise ValueError(t("station.constants_only", name=macro["name"], source=target.name))
        if key in normalized:
            raise ValueError(t("station.duplicate", name=macro["name"], source=target.name))
        normalized[key] = number
    lines.extend(f"{name} = {normalized[name]:.15g}" for name in sorted(normalized))
    return "\n".join(lines) + "\n"


def save_station_constants(path: str | Path, values: dict[str, float]) -> None:
    target = Path(path)
    content = _station_constants_text(target, values)

    target.parent.mkdir(parents=True, exist_ok=True)
    backup_original(target)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, delete=False,
        ) as handle:
            temporary = handle.name
            handle.write(content)
        os.replace(temporary, target)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def save_station_constants_batch(profiles: dict[str | Path, dict[str, float]]) -> None:
    from definition_sets import write_snapshot

    files = {
        Path(path).resolve(): _station_constants_text(Path(path), values).encode("utf-8")
        for path, values in profiles.items()
    }
    write_snapshot(files)


def load_station_defaults(
    global_file: str | Path | None,
    logger_file: str | Path | None = None,
) -> dict[str, float]:
    defaults = load_station_constants(global_file) if global_file else {}
    if logger_file:
        defaults.update(load_station_constants(logger_defaults_source(logger_file)))
    return defaults


def load_station_macros(
    function_directory: str | Path,
    station_file: str | Path,
    general_constants_file: str | Path | None = None,
    station_defaults_file: str | Path | None = None,
    logger_defaults_file: str | Path | None = None,
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    shared, defaults = load_shared_macros(
        function_directory,
        general_constants_file,
        station_defaults_file,
        logger_defaults_file,
    )
    local_values = load_station_constants(station_file)
    local: dict[str, dict[str, Any]] = {}
    for name, value in local_values.items():
        shared_definition = shared.get(name)
        if shared_definition is not None:
            if shared_definition["params"] is not None or name not in defaults:
                raise ValueError(t("constdef.name_conflict", name=shared_definition["name"]))
        local[name] = {
            "name": shared_definition["name"] if shared_definition else name,
            "params": None,
            "body": repr(value),
            "group": "Station",
        }
    fallbacks = [name for name in defaults if name not in local_values]
    return {**shared, **local}, fallbacks


def load_shared_macros(
    function_directory: str | Path,
    general_constants_file: str | Path | None = None,
    station_defaults_file: str | Path | None = None,
    logger_defaults_file: str | Path | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, float]]:
    shared = load_funcdefs(function_directory)
    general = load_constant_definitions(general_constants_file) if general_constants_file else {}
    defaults = load_station_defaults(station_defaults_file, logger_defaults_file)

    for name in general:
        if name in shared:
            raise ValueError(t("constdef.name_conflict", name=shared[name]["name"]))
    shared.update(general)

    for name, value in defaults.items():
        if name in shared:
            raise ValueError(t("constdef.name_conflict", name=shared[name]["name"]))
        shared[name] = {
            "name": name,
            "params": None,
            "body": repr(value),
            "group": "Station defaults",
        }

    return shared, defaults
