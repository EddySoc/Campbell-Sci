"""Persistente instellingen voor de Campbell Sci viewer."""
from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile

_SETTINGS_FILE = Path.home() / ".campbell_sci_viewer" / "settings.json"
_COLOR_RULES_FILE = Path.home() / ".campbell_sci_viewer" / "color_rules.json"
_PAGINATION_FILE = Path.home() / ".campbell_sci_viewer" / "pagination.def"
PAGE_SIZES = (1000, 5000, 10000)


def _load() -> dict:
    try:
        data = json.loads(_SETTINGS_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}


def _update(key: str, value: object) -> None:
    data = _load()
    data[key] = value
    try:
        _SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
        _SETTINGS_FILE.write_text(json.dumps(data), encoding="utf-8")
    except OSError:
        pass


def get_last_dir() -> str | None:
    last_dir = _load().get("last_dir")
    return last_dir if last_dir and Path(last_dir).is_dir() else None


def set_last_dir(directory: str | Path) -> None:
    _update("last_dir", str(directory))


def get_language() -> str:
    language = _load().get("language")
    return language if isinstance(language, str) and language else "nl"


def set_language(code: str) -> None:
    _update("language", code)


def get_auto_scale_y() -> bool:
    return bool(_load().get("auto_scale_y", False))


def set_auto_scale_y(enabled: bool) -> None:
    _update("auto_scale_y", bool(enabled))


def _definition_settings() -> dict:
    try:
        data = json.loads(_SETTINGS_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("Settings must be a JSON object")
    choices = data.get("definition_sets", {})
    if not isinstance(choices, dict) or any(
        not isinstance(key, str) or not isinstance(value, str) for key, value in choices.items()
    ):
        raise ValueError("Invalid definition set choices")
    return data


def get_definition_set(logger: str) -> str | None:
    return _definition_settings().get("definition_sets", {}).get(logger.upper())


def _save_json_file(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                         delete=False) as handle:
            temporary = handle.name
            json.dump(data, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, path)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)


def _save_definition_settings(data: dict) -> None:
    _save_json_file(_SETTINGS_FILE, data)


def get_page_size() -> int:
    try:
        data = json.loads(_PAGINATION_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return PAGE_SIZES[0]
    if not isinstance(data, dict) or type(data.get("page_size")) is not int or data["page_size"] not in PAGE_SIZES:
        raise ValueError(f"Invalid page size in {_PAGINATION_FILE}")
    return data["page_size"]


def set_page_size(size: int) -> None:
    if type(size) is not int or size not in PAGE_SIZES:
        raise ValueError(f"Invalid page size: {size}")
    _save_json_file(_PAGINATION_FILE, {"page_size": size})


def set_definition_set(logger: str, path: Path | None) -> None:
    data = _definition_settings()
    choices = data.setdefault("definition_sets", {})
    choices[logger.upper()] = str(path.resolve()) if path is not None else ""
    _save_definition_settings(data)


def update_definition_set_paths(previous: Path, current: Path | None) -> None:
    data = _definition_settings()
    choices = data.get("definition_sets", {})
    previous_name = os.path.normcase(str(previous.resolve()))
    updated = False
    for logger, value in choices.items():
        if value and os.path.normcase(str(Path(value).resolve())) == previous_name:
            choices[logger] = str(current.resolve()) if current is not None else ""
            updated = True
    if updated:
        _save_definition_settings(data)


def load_color_rules() -> dict:
    try:
        data = json.loads(_COLOR_RULES_FILE.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("Color rules must be a JSON object")
    return data


def save_color_rules(rules: dict) -> None:
    _COLOR_RULES_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary: str | None = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=_COLOR_RULES_FILE.parent,
                                         delete=False) as handle:
            temporary = handle.name
            json.dump(rules, handle, ensure_ascii=False, indent=2)
        os.replace(temporary, _COLOR_RULES_FILE)
    finally:
        if temporary is not None and os.path.exists(temporary):
            os.unlink(temporary)
