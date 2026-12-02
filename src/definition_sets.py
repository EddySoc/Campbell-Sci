from __future__ import annotations

import os
from pathlib import Path
import shutil
import tempfile
import uuid

from formulas import formula_source_path
from pivots import PERIODS, pivot_path

_CHART_EXTENSIONS = (".chtdef",)
_FORMULA_EXTENSIONS = (".calcdef", ".caldef", ".formuladef")


def _validate_set_name(name: str) -> str:
    name = name.strip()
    if (
        not name or name in {".", ".."} or name.endswith((".", " "))
        or any(character in name for character in '<>:"/\\|?*')
    ):
        raise ValueError(f"Invalid definition set name: {name!r}")
    if name.split(".", 1)[0].upper() in {
        "CON", "PRN", "AUX", "NUL", *(f"COM{number}" for number in range(1, 10)),
        *(f"LPT{number}" for number in range(1, 10)),
    }:
        raise ValueError(f"Invalid definition set name: {name!r}")
    return name


def list_definition_sets(directory: Path) -> list[Path]:
    sets: dict[str, Path] = {}
    if not directory.is_dir():
        return []
    paths = list(directory.iterdir())
    for extension in _CHART_EXTENSIONS:
        for path in paths:
            if path.is_file() and path.suffix.casefold() == extension:
                sets.setdefault(path.stem.casefold(), path)
    return sorted(sets.values(), key=lambda path: path.stem.casefold())


def _matching_files(
    directory: Path, name: str, extensions: tuple[str, ...], recursive: bool = False,
) -> list[Path]:
    if not directory.is_dir():
        return []
    paths = directory.rglob("*") if recursive else directory.iterdir()
    expected = {
        f"{name}{extension}{backup}".casefold()
        for extension in extensions
        for backup in ("", ".bak")
    }
    return [path for path in paths if path.is_file() and path.name.casefold() in expected]


def _function_directory(directory: Path, name: str) -> Path | None:
    if not directory.is_dir():
        return None
    return next(
        (path for path in directory.iterdir()
         if path.is_dir() and path.name.casefold() == name.casefold()),
        None,
    )


def _set_assets(
    name: str, chart_dir: Path, formula_dir: Path, pivot_dir: Path,
    pivot_formula_dir: Path, function_dir: Path,
) -> tuple[list[Path], list[Path]]:
    files = (
        _matching_files(chart_dir, name, _CHART_EXTENSIONS)
        + _matching_files(formula_dir, name, _FORMULA_EXTENSIONS)
        + _matching_files(pivot_dir, name, (".pivotdef",))
        + _matching_files(pivot_formula_dir, name, _FORMULA_EXTENSIONS, recursive=True)
    )
    functions = _function_directory(function_dir, name)
    return files, [functions] if functions is not None else []


def _require_unused_name(
    name: str, chart_dir: Path, formula_dir: Path, pivot_dir: Path,
    pivot_formula_dir: Path, function_dir: Path,
) -> str:
    name = _validate_set_name(name)
    files, directories = _set_assets(
        name, chart_dir, formula_dir, pivot_dir, pivot_formula_dir, function_dir,
    )
    if files or directories:
        raise FileExistsError(f"A definition set named '{name}' already exists")
    return name


def _renamed_file(path: Path, source_name: str, target_name: str) -> Path:
    return path.with_name(target_name + path.name[len(source_name):])


def create_definition_set(
    name: str, chart_dir: Path, formula_dir: Path, pivot_dir: Path,
    pivot_formula_dir: Path, function_dir: Path,
) -> Path:
    name = _require_unused_name(
        name, chart_dir, formula_dir, pivot_dir, pivot_formula_dir, function_dir,
    )
    target = chart_dir / f"{name}.chtdef"
    write_snapshot({
        target: b"",
        function_dir / name.upper() / ".definition-set": b"1\n",
    })
    return target


def duplicate_definition_set(
    source: Path, name: str, formula_dir: Path, pivot_dir: Path,
    pivot_formula_dir: Path, function_dir: Path,
) -> Path:
    source = Path(source)
    if source.suffix.casefold() not in _CHART_EXTENSIONS or not source.is_file():
        raise FileNotFoundError(f"Definition set not found: {source}")
    name = _require_unused_name(
        name, source.parent, formula_dir, pivot_dir, pivot_formula_dir, function_dir,
    )
    target = source.parent / f"{name}.chtdef"
    files: dict[Path, bytes | None] = {target: source.read_bytes()}
    source_name = source.stem
    formula_stem = source_name.upper()
    target_stem = name.upper()
    for directory, recursive in ((formula_dir, False), (pivot_formula_dir, True)):
        for path in _matching_files(directory, formula_stem, _FORMULA_EXTENSIONS, recursive):
            if path.name.casefold().endswith(".bak"):
                continue
            relative_parent = path.parent.relative_to(directory)
            destination = directory / relative_parent / _renamed_file(path, formula_stem, target_stem).name
            files[destination] = path.read_bytes()
    for path in _matching_files(pivot_dir, formula_stem, (".pivotdef",)):
        if not path.name.casefold().endswith(".bak"):
            files[pivot_dir / _renamed_file(path, formula_stem, target_stem).name] = path.read_bytes()

    source_functions = _function_directory(function_dir, formula_stem)
    if source_functions is not None:
        destination_functions = function_dir / target_stem
        for path in source_functions.rglob("*"):
            if path.is_file():
                files[destination_functions / path.relative_to(source_functions)] = path.read_bytes()
    write_snapshot(files)
    return target


def rename_definition_set(
    source: Path, name: str, formula_dir: Path, pivot_dir: Path,
    pivot_formula_dir: Path, function_dir: Path,
) -> Path:
    source = Path(source)
    if source.suffix.casefold() not in _CHART_EXTENSIONS or not source.is_file():
        raise FileNotFoundError(f"Definition set not found: {source}")
    name = _validate_set_name(name)
    if name.casefold() == source.stem.casefold():
        raise ValueError("Choose a different definition set name")

    files, directories = _set_assets(
        source.stem, source.parent, formula_dir, pivot_dir, pivot_formula_dir, function_dir,
    )
    if source not in files:
        files.append(source)
    target = source.with_name(f"{name}{source.suffix}")
    target_files, target_directories = _set_assets(
        name, source.parent, formula_dir, pivot_dir, pivot_formula_dir, function_dir,
    )
    for path in target_files:
        if not any(path.exists() and candidate.exists() and os.path.samefile(path, candidate)
                   for candidate in files):
            raise FileExistsError(f"Definition asset already exists: {path}")
    for path in target_directories:
        if not any(path == candidate for candidate in directories):
            raise FileExistsError(f"Definition asset already exists: {path}")

    moves: list[tuple[Path, Path]] = []
    for path in files:
        if path.parent == source.parent:
            destination = _renamed_file(path, source.stem, name)
        else:
            base_name = path.name[:-4] if path.name.casefold().endswith(".bak") else path.name
            destination_name = name.upper() + base_name[len(source.stem):]
            if base_name != path.name:
                destination_name += ".bak"
            destination = path.with_name(destination_name)
        moves.append((path, destination))
    for path in directories:
        moves.append((path, path.with_name(name.upper())))

    staged: list[tuple[Path, Path, Path]] = []
    completed: list[tuple[Path, Path]] = []
    try:
        for original, destination in moves:
            temporary = original.with_name(f".{original.name}.{uuid.uuid4().hex}.rename")
            os.replace(original, temporary)
            staged.append((original, temporary, destination))
        for original, temporary, destination in staged:
            os.replace(temporary, destination)
            completed.append((original, destination))
    except OSError as exc:
        failures = []
        for original, destination in reversed(completed):
            try:
                os.replace(destination, original)
            except OSError as rollback_error:
                failures.append(f"{original}: {rollback_error}")
        completed_originals = {original for original, _ in completed}
        for original, temporary, _ in reversed(staged):
            if original in completed_originals or not temporary.exists():
                continue
            try:
                os.replace(temporary, original)
            except OSError as rollback_error:
                failures.append(f"{original}: {rollback_error}")
        if failures:
            raise OSError(f"{exc}; rollback failed: {'; '.join(failures)}") from exc
        raise
    return target


def delete_definition_set(
    source: Path, formula_dir: Path, pivot_dir: Path,
    pivot_formula_dir: Path, function_dir: Path,
) -> None:
    source = Path(source)
    if source.suffix.casefold() not in _CHART_EXTENSIONS or not source.is_file():
        raise FileNotFoundError(f"Definition set not found: {source}")
    files, directories = _set_assets(
        source.stem, source.parent, formula_dir, pivot_dir, pivot_formula_dir, function_dir,
    )
    if source not in files:
        files.append(source)
    staged: list[tuple[Path, Path]] = []
    try:
        for path in [*files, *directories]:
            temporary = path.with_name(f".{path.name}.{uuid.uuid4().hex}.delete")
            os.replace(path, temporary)
            staged.append((path, temporary))
    except OSError as exc:
        failures = []
        for original, temporary in reversed(staged):
            try:
                os.replace(temporary, original)
            except OSError as rollback_error:
                failures.append(f"{original}: {rollback_error}")
        if failures:
            raise OSError(f"{exc}; rollback failed: {'; '.join(failures)}") from exc
        raise
    for original, temporary in staged:
        if temporary.is_dir():
            shutil.rmtree(temporary)
        else:
            temporary.unlink()


def snapshot_files(
    target: Path, chart_content: str, logger: str, location: str | None,
    formula_dir: Path, pivot_dir: Path, pivot_formula_dir: Path,
    function_source: Path, function_dir: Path, exact_source: bool = False, empty_source: bool = False,
) -> dict[Path, bytes | None]:
    name = target.stem.upper()
    if not name or name in {".", ".."}:
        raise ValueError("Invalid definition set name")
    files: dict[Path, bytes | None] = {target: chart_content.encode("utf-8")}

    def copy(source: Path, destination: Path) -> None:
        files[destination] = source.read_bytes() if not empty_source and source.exists() else None

    def formula_source(directory: Path) -> Path:
        if exact_source:
            path = directory / f"{logger.upper()}.calcdef"
            for extension in (".caldef", ".formuladef"):
                legacy_path = path.with_suffix(extension)
                if legacy_path.is_file() and not path.is_file():
                    return legacy_path
            return path
        return formula_source_path(logger, location, directory)

    copy(formula_source(formula_dir), formula_dir / f"{name}.calcdef")
    source_pivot = pivot_dir / f"{logger.upper()}.pivotdef" if exact_source else pivot_path(logger, location, pivot_dir)
    copy(source_pivot, pivot_dir / f"{name}.pivotdef")
    for period in PERIODS:
        directory = pivot_formula_dir / period
        copy(formula_source(directory), directory / f"{name}.calcdef")

    destination = function_dir / name
    files[destination / ".definition-set"] = b"1\n"
    catalog = function_source / "Functieoverzicht.def"
    files[destination / catalog.name] = catalog.read_bytes() if not empty_source and catalog.is_file() else None
    for path in destination.glob("*.funcdef"):
        files[path] = None
    return files


def changed_files(files: dict[Path, bytes | None]) -> dict[Path, bytes | None]:
    changed = {}
    for path, data in files.items():
        previous = path.read_bytes() if path.is_file() else None
        if previous != data:
            changed[path] = data
    return changed


def _replace(path: Path, data: bytes | None) -> None:
    if data is None:
        if path.exists():
            path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = handle.name
            handle.write(data)
        os.replace(temporary, path)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def write_snapshot(files: dict[Path, bytes | None]) -> None:
    changed = changed_files(files)
    for path in list(changed):
        if path.is_file():
            changed[path.with_name(path.name + ".bak")] = path.read_bytes()
    originals = {path: path.read_bytes() if path.is_file() else None for path in changed}
    written: list[Path] = []
    try:
        for path, data in changed.items():
            _replace(path, data)
            written.append(path)
    except OSError as exc:
        failures = []
        for path in reversed(written):
            try:
                _replace(path, originals[path])
            except OSError as rollback_error:
                failures.append(f"{path}: {rollback_error}")
        if failures:
            raise OSError(f"{exc}; rollback failed: {'; '.join(failures)}") from exc
        raise
