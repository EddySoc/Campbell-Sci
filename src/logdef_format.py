from __future__ import annotations

from i18n import t


def parse_chart_fields(line: str, name: str, number: int) -> list[str]:
    fields = [field.strip() for field in line.split(";")]
    if len(fields) not in (7, 8, 9):
        raise ValueError(t("err.invalid_logdef_line", name=name, line=number))
    chart_type = fields[1].lower()
    if len(fields) == 8 and fields[7] == "linear" and chart_type != "scatter":
        raise ValueError(t("err.invalid_logdef_line", name=name, line=number))
    if len(fields) == 9 and (fields[7] != "linear" or chart_type != "scatter"):
        raise ValueError(t("err.invalid_logdef_line", name=name, line=number))
    return fields


def parse_chart_options(fields: list[str]) -> tuple[str, str]:
    if len(fields) == 8:
        return ("linear", "") if fields[7] == "linear" else ("", fields[7])
    if len(fields) == 9:
        return fields[7], fields[8]
    return "", ""


def parse_configured_column(configured: str) -> tuple[str, bool, str | None]:
    value = configured.strip()
    color: str | None = None
    color_marker = value.lower().rfind("@color=")
    if color_marker >= 0:
        color = value[color_marker + len("@color="):].strip()
        value = value[:color_marker]
    secondary = value.lower().endswith("@secondary")
    if secondary:
        value = value[:-len("@secondary")]
    return value.strip(), secondary, color


def set_configured_column_color(configured: str, color: str | None) -> str:
    name, secondary, _ = parse_configured_column(configured)
    value = f"{name}@secondary" if secondary else name
    return f"{value}@color={color}" if color else value


def migrate_legacy_line_color(
    chart_type: str, columns: list[str], color: str,
) -> list[str]:
    if chart_type.lower() != "line" or not color or len(columns) < 2:
        return columns
    result = [columns[0]]
    for column in columns[1:]:
        _, _, configured_color = parse_configured_column(column)
        result.append(column if configured_color else set_configured_column_color(column, color))
    return result
