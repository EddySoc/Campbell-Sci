from __future__ import annotations

from pathlib import Path
import re

from formulas import backup_original, parse_funcdefs
from i18n import t


def parse_constant_definitions(text: str, source: str) -> dict[str, dict]:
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
            raise ValueError(t("constdef.duplicate", name=name, source=f"{source}:{number}"))
        names.add(name)

    definitions = parse_funcdefs(text, source)
    for macro in definitions.values():
        if macro["params"] is not None:
            raise ValueError(t("constdef.constants_only", name=macro["name"], source=source))
    return definitions


def load_constant_definitions(path: str | Path) -> dict[str, dict]:
    source = Path(path)
    if not source.is_file():
        return {}
    return parse_constant_definitions(source.read_text(encoding="utf-8"), source.name)


def save_constant_definitions(path: str | Path, text: str) -> None:
    target = Path(path)
    parse_constant_definitions(text, target.name)
    content = text.rstrip() + "\n" if text.strip() else "# General constants: NAME = value or formula\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    backup_original(target)
    target.write_text(content, encoding="utf-8")
