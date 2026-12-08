from __future__ import annotations

from pathlib import Path
import re
import shutil
import sys

from constant_definitions import load_constant_definitions
from formulas import backup_original, parse_funcdefs
from i18n import t
from station_constants import load_station_constants

_APP_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
CONFIGS_DIR = _APP_DIR / "Configs"
VIEWER_ONLY_CONFIG_DIRS = ("ChtDefs", "Helpdefs", "ImportProfiles", "Langdefs", "Menudefs")
_STATION_CONSTANT_NAMES = {"LAT", "LATITUDE", "LON", "LONGITUDE", "UTC", "ELEVATION"}
_SUBSCRIPT_DIGITS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def _new_formula_name(name: str) -> str:
    lowered = name.casefold()
    for extension in (".caldef", ".formuladef"):
        backup_extension = f"{extension}.bak"
        if lowered.endswith(backup_extension):
            return name[:-len(backup_extension)] + ".calcdef.bak"
        if lowered.endswith(extension):
            return name[:-len(extension)] + ".calcdef"
    return name


def _migrate_formula_dirs(configs_dir: Path) -> None:
    for old_name, new_name in (
        ("Formuladefs", "CalcDefs"),
        ("PivotFormuladefs", "PivotCalcDefs"),
    ):
        old_dir = configs_dir / old_name
        if not old_dir.is_dir():
            continue
        new_dir = configs_dir / new_name
        for source in old_dir.rglob("*"):
            destination = new_dir / source.relative_to(old_dir)
            if source.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination = destination.with_name(_new_formula_name(destination.name))
                if not destination.exists():
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, destination)


def _migrate_legacy_funcdef_constants(
    configs_dir: Path,
    existing_definition_files: set[Path],
) -> None:
    source = configs_dir / "Functiedefs" / "Functies.funcdef"
    if not source.is_file():
        return
    source_lines = source.read_text(encoding="utf-8").splitlines()
    function_lines: list[str] = []
    general_constants: list[str] = []
    station_constants: list[str] = []
    for raw in source_lines:
        stripped = raw.strip()
        lowered = stripped.casefold()
        if lowered.startswith("# eigen functies en constanten") or lowered.startswith("# custom functions and constants"):
            function_lines.append(
                "# Eigen functies (worden voor alle loggers geladen)"
                if lowered.startswith("# eigen")
                else "# Custom functions (loaded for all loggers)"
            )
            continue
        if lowered.startswith("# constante:") or lowered.startswith("# constant:"):
            continue
        if "locatie van de meettoren" in lowered or "location of the measuring tower" in lowered:
            continue
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            function_lines.append(raw)
            continue
        parsed = parse_funcdefs(raw, source.name)
        name, definition = next(iter(parsed.items()))
        if definition["params"] is None:
            normalized = definition["name"].translate(_SUBSCRIPT_DIGITS)
            line = raw.replace(definition["name"], normalized, 1)
            (station_constants if name in _STATION_CONSTANT_NAMES else general_constants).append(line)
        else:
            function_lines.append(raw)

    if not general_constants and not station_constants:
        return

    def merge(target: Path, additions: list[str], is_station: bool) -> None:
        if not additions:
            return
        existing = (
            load_station_constants(target)
            if is_station
            else load_constant_definitions(target)
        )
        existing_names = set(existing)
        lines = target.read_text(encoding="utf-8").splitlines() if target.is_file() else []
        if not lines:
            lines = [
                "# Station defaults: NAME = numeric value"
                if is_station
                else "# General constants: NAME @ Group = value or formula"
            ]
        updated = False
        for definition_line in additions:
            key = next(iter(parse_funcdefs(definition_line, source.name)))
            if key in existing_names:
                if target.resolve() not in existing_definition_files:
                    for index, current in enumerate(lines):
                        if not current.strip() or current.lstrip().startswith("#") or "=" not in current:
                            continue
                        current_defs = parse_funcdefs(current, target.name)
                        if key in current_defs:
                            lines[index] = definition_line
                            updated = True
                            break
                continue
            lines.append(definition_line)
            existing_names.add(key)
            updated = True
        if not updated:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        backup_original(target)
        target.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")

    merge(
        configs_dir / "ConstDefs" / "General.constdef",
        general_constants,
        is_station=False,
    )
    merge(
        configs_dir / "StationDefs" / "Defaults.stationdefault",
        station_constants,
        is_station=True,
    )
    backup_original(source)
    source.write_text("\n".join(function_lines).rstrip() + "\n", encoding="utf-8")


def _ensure_definition_dirs(configs_dir: Path) -> None:
    for name in ("ChtDefs", "CalcDefs", "Pivotdefs", "PivotCalcDefs", "StationDefs"):
        (configs_dir / name).mkdir(parents=True, exist_ok=True)


def prepare_external_configs(*, viewer_only: bool = False) -> None:
    existing_definition_files = {
        path.resolve()
        for path in (
            CONFIGS_DIR / "ConstDefs" / "General.constdef",
            CONFIGS_DIR / "StationDefs" / "Defaults.stationdefault",
        )
        if path.is_file()
    }
    if not getattr(sys, "frozen", False):
        if not viewer_only:
            _migrate_legacy_funcdef_constants(CONFIGS_DIR, existing_definition_files)
        return

    if not viewer_only:
        _migrate_formula_dirs(CONFIGS_DIR)
    bundled_configs = Path(__file__).with_name("Configs")
    if not bundled_configs.is_dir():
        if CONFIGS_DIR.is_dir():
            if viewer_only:
                for name in VIEWER_ONLY_CONFIG_DIRS:
                    (CONFIGS_DIR / name).mkdir(parents=True, exist_ok=True)
            else:
                _migrate_legacy_funcdef_constants(CONFIGS_DIR, existing_definition_files)
            return
        raise FileNotFoundError(t("err.bundled_configs_missing", path=bundled_configs))

    if bundled_configs.resolve() == CONFIGS_DIR.resolve():
        if viewer_only:
            for name in VIEWER_ONLY_CONFIG_DIRS:
                (CONFIGS_DIR / name).mkdir(parents=True, exist_ok=True)
        else:
            _migrate_legacy_funcdef_constants(CONFIGS_DIR, existing_definition_files)
        return

    CONFIGS_DIR.mkdir(parents=True, exist_ok=True)
    for source in bundled_configs.rglob("*"):
        relative = source.relative_to(bundled_configs)
        if viewer_only and relative.parts[0] not in VIEWER_ONLY_CONFIG_DIRS:
            continue
        destination = CONFIGS_DIR / relative
        if source.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
        elif not destination.exists():
            legacy_extensions = {
                ".calcdef": (".caldef", ".formuladef"),
            }.get(source.suffix.casefold(), ())
            if any(destination.with_suffix(extension).is_file() for extension in legacy_extensions):
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        elif source.parent.name in {"Langdefs", "Helpdefs"}:
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
    if viewer_only:
        for name in VIEWER_ONLY_CONFIG_DIRS:
            (CONFIGS_DIR / name).mkdir(parents=True, exist_ok=True)
    else:
        _migrate_legacy_funcdef_constants(CONFIGS_DIR, existing_definition_files)
        _ensure_definition_dirs(CONFIGS_DIR)
