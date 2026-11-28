from __future__ import annotations

import ast
import operator
import re
import shutil
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pandas as pd

from i18n import t

FORMULA_HEADER = (
    "# name;formula\n"
    "# Excel-achtige formules. Kolommen: [Kolomnaam].\n"
)


class FormulaError(ValueError):
    pass


def formula_candidates(logger: str, location: str | None, config_dir: str | Path) -> list[Path]:
    base = Path(config_dir)
    names = []
    if location:
        names.append(f"{logger.upper()}_{location.upper()}")
    names.append(logger.upper())
    if logger.upper() == "BRAS":
        names.append("BM")
    return [
        base / f"{name}{extension}"
        for name in names
        for extension in (".calcdef", ".caldef", ".formuladef")
    ]


def formula_path(logger: str, location: str | None, config_dir: str | Path) -> Path:
    """Nieuw opslagpad: bestaand .calcdef-bestand, anders de meest specifieke naam."""
    candidates = formula_candidates(logger, location, config_dir)
    for path in candidates:
        if path.is_file():
            return path if path.suffix == ".calcdef" else path.with_suffix(".calcdef")
    return next(path for path in candidates if path.suffix == ".calcdef")


def formula_source_path(logger: str, location: str | None, config_dir: str | Path) -> Path:
    candidates = formula_candidates(logger, location, config_dir)
    return next((path for path in candidates if path.is_file()), formula_path(logger, location, config_dir))


def load_formulas(logger: str, location: str | None, config_dir: str | Path) -> list[dict[str, str]]:
    return load_formulas_file(formula_source_path(logger, location, config_dir))


def load_formulas_file(path: Path) -> list[dict[str, str]]:
    path = Path(path)
    if not path.is_file() and path.suffix.casefold() == ".calcdef":
        for extension in (".caldef", ".formuladef"):
            legacy_path = path.with_suffix(extension)
            if legacy_path.is_file():
                path = legacy_path
                break
    if not path.is_file():
        return []
    formulas = []
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, expression = line.partition(";")
        if not separator or not name.strip() or not expression.strip():
            raise ValueError(t("ferr.invalid_formula", name=path.name, line=number))
        formulas.append({"name": name.strip(), "expression": expression.strip()})
    return formulas


def backup_original(path: str | Path) -> None:
    """Bewaart de huidige versie als <bestand>.bak (vorige versie); een bestaande backup wordt overschreven."""
    source = Path(path)
    backup = source.with_name(source.name + ".bak")
    if source.is_file():
        shutil.copy2(source, backup)


def save_formulas(path: str | Path, formulas: list[dict[str, str]]) -> None:
    target = Path(path)
    backup_original(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"{f['name'].replace(';', ',').strip()};{' '.join(f['expression'].split())}"
        for f in formulas
    ]
    target.write_text(FORMULA_HEADER + "\n".join(lines) + "\n", encoding="utf-8")


_REFERENCE = re.compile(r"\[([^\]]+)\]")
_PLACEHOLDER = re.compile(r"__c(\d+)__")
_CONSTANTS = {"PI": np.pi, "TRUE": True, "FALSE": False}
_BINARY = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.Mod: operator.mod,
}
_COMPARE = {
    ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
    ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
}
class _Unit(float):
    """Tijdseenheid als argument van DERIVATIVE/INTEGRAL; de waarde is het aantal seconden."""

    @property
    def seconds(self) -> float:
        return float(self)


_UNITS = {
    "SECOND": 1, "MINUTE": 60, "HOUR": 3600, "DAY": 86400,
}

ALIASES = {
    "AFGELEIDE": "DERIVATIVE", "INTEGRAAL": "INTEGRAL",
    "EERSTE_AFGELEIDE": "FIRST_DERIVATIVE",
    "TWEEDE_AFGELEIDE": "SECOND_DERIVATIVE",
    "CUMULATIEVE_INTEGRAAL": "CUMULATIVE_INTEGRAL",
    "INTEGRAAL_VAN_AFWIJKING": "INTEGRAL_DEVIATION",
    "SOM": "SUM", "GEMIDDELDE": "AVERAGE", "ALS": "IF", "EN": "AND", "OF": "OR", "NIET": "NOT",
    "WORTEL": "SQRT", "AFRONDEN": "ROUND", "MACHT": "POWER", "REST": "MOD", "HELE": "INT",
    "VERSCHIL": "DIFF", "GLIJDEND": "ROLLAVG", "MULTIPLY": "PRODUCT",
    "AFTREKKEN": "SUBTRACT", "VERMENIGVULDIGEN": "PRODUCT", "DELEN": "DIVIDE",
    "STAP": "STEP", "ZONOP": "SUNUP", "ZONONDER": "SUNDOWN",
    "DAUWPUNT": "DEWPOINT", "SUNINTERVAL": "ZONINTERVAL", "DAYLENGTH": "DAGLENGTE",
}

# naam -> beschrijving (voor de editor)
FUNCTION_HELP = {
    "SUM": "SUM(a; b; ...) - som per rij (SOM)",
    "SUBTRACT": "SUBTRACT(a; b; ...) - trek waarden per rij van elkaar af (AFTREKKEN)",
    "PRODUCT": "PRODUCT(a; b; ...) - vermenigvuldig waarden per rij (MULTIPLY)",
    "DIVIDE": "DIVIDE(a; b; ...) - deel waarden per rij achtereenvolgens (DELEN)",
    "MIN": "MIN(a; b; ...) - minimum per rij",
    "MAX": "MAX(a; b; ...) - maximum per rij",
    "AVERAGE": "AVERAGE(a; b; ...) - gemiddelde per rij (GEMIDDELDE)",
    "IF": "IF(voorwaarde; dan; anders) (ALS)",
    "AND": "AND(a; b; ...) (EN)",
    "OR": "OR(a; b; ...) (OF)",
    "NOT": "NOT(a) (NIET)",
    "ABS": "ABS(x)",
    "SQRT": "SQRT(x) (WORTEL)",
    "ROUND": "ROUND(x; decimalen) (AFRONDEN)",
    "INT": "INT(x) - naar beneden afronden (HELE)",
    "POWER": "POWER(x; y) of x^y (MACHT)",
    "MOD": "MOD(x; y) (REST)",
    "LN": "LN(x)",
    "LOG10": "LOG10(x)",
    "EXP": "EXP(x)",
    "SIN": "SIN(x) - radialen",
    "COS": "COS(x) - radialen",
    "TAN": "TAN(x) - radialen",
    "RADIANS": "RADIANS(graden)",
    "DEGREES": "DEGREES(radialen)",
    "DIFF": "DIFF(x) - verschil met vorige rij (VERSCHIL)",
    "ROLLAVG": "ROLLAVG(x; n) - voortschrijdend gemiddelde over n rijen (GLIJDEND)",
    "STEP": "STEP() - tijdstap van de data in uren (STAP)",
    "DERIVATIVE": "DERIVATIVE(x; eenheid) - afgeleide per tijdseenheid: SECOND, MINUTE, HOUR of DAY (AFGELEIDE)",
    "INTEGRAL": "INTEGRAL(x; eenheid) - lopende integraal over de tijd: SECOND, MINUTE, HOUR of DAY (INTEGRAAL)",
    "FIRST_DERIVATIVE": "FIRST_DERIVATIVE(x; eenheid) - eerste afgeleide per tijdseenheid",
    "SECOND_DERIVATIVE": "SECOND_DERIVATIVE(x; eenheid) - tweede afgeleide per tijdseenheid",
    "CUMULATIVE_INTEGRAL": "CUMULATIVE_INTEGRAL(x; eenheid) - cumulatieve trapeziumintegraal over de tijd",
    "INTEGRAL_DEVIATION": "INTEGRAL_DEVIATION(x; eenheid) - cumulatieve integraal van x minus het gemiddelde van x",
    "UUR": "UUR() - tijdstip van de rij als decimaal uur (0-24)",
    "SUNUP": "SUNUP(breedte; lengte; utc-verschil) - zonsopkomst in decimaal uur (ZONOP)",
    "SUNDOWN": "SUNDOWN(breedte; lengte; utc-verschil) - zonsondergang in decimaal uur (ZONONDER)",
    "ETO_FAO56": "ETO_FAO56(T; RV; wind; nettostraling; bodemwarmte; windhoogte; hoogte) - ETo in mm/s",
}

def function_help() -> dict[str, str]:
    return {name: t(f"func.{name}", default=text) for name, text in FUNCTION_HELP.items()}


_MACRO_HEAD = re.compile(r"^([A-Za-z_]\w*)\s*(?:\(([^)]*)\))?\s*(?:@\s*([^@=]+))?$")
MAX_CALL_DEPTH = 20

FUNCDEF_HEADER = (
    "# Eigen functies (worden voor alle loggers geladen)\n"
    "# Functie:    NAAM(param1; param2) @ Groep = formule   (parameters als [param1] of param1)\n"
)


def funcdef_header() -> str:
    return t("funcdef.header", default=FUNCDEF_HEADER)


def parse_funcdefs(text: str, source: str = "funcdef") -> dict[str, dict[str, Any]]:
    macros: dict[str, dict[str, Any]] = {}
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        head, separator, body = line.partition("=")
        match = _MACRO_HEAD.match(head.strip())
        if not separator or not match or not body.strip():
            raise ValueError(t("ferr.invalid_definition", source=source, line=number))
        name = match.group(1).upper()
        if name in FUNCTION_HELP or name in ALIASES or name in _CONSTANTS:
            raise ValueError(t("ferr.builtin_name", name=match.group(1), source=source, line=number))
        params = None if match.group(2) is None else [
            p.strip().upper() for p in re.split(r"[;,]", match.group(2)) if p.strip()
        ]
        group = match.group(3).strip() if match.group(3) is not None else None
        if match.group(3) is not None and not group:
            raise ValueError(t("ferr.invalid_definition", source=source, line=number))
        macros[name] = {"name": match.group(1), "params": params, "body": body.strip(), "group": group}
    return macros


def add_funcdef_groups(text: str, groups: dict[str, str], default_group: str) -> str:
    lines = []
    for raw in text.splitlines():
        if raw.strip() and not raw.lstrip().startswith("#"):
            head, separator, body = raw.partition("=")
            match = _MACRO_HEAD.fullmatch(head.strip())
            if separator and match and match.group(3) is None:
                group = groups.get(match.group(1).upper(), default_group)
                raw = f"{head.rstrip()} @ {group} ={body}"
        lines.append(raw)
    return "\n".join(lines) + "\n"


def load_funcdefs(directory: str | Path) -> dict[str, dict[str, Any]]:
    macros: dict[str, dict[str, Any]] = {}
    base = Path(directory)
    if base.is_dir():
        for path in sorted(base.glob("*.funcdef")):
            parsed = parse_funcdefs(path.read_text(encoding="utf-8"), path.name)
            for macro in parsed.values():
                if macro["params"] is None:
                    raise ValueError(t("funcdef.functions_only", name=macro["name"], source=path.name))
            macros.update(parsed)
    return macros


def macro_help(macros: dict[str, dict[str, Any]]) -> dict[str, str]:
    result = {}
    for macro in macros.values():
        if macro["params"] is None:
            result[macro["name"]] = t("ferr.own_constant", name=macro["name"])
        else:
            result[macro["name"]] = t("ferr.own_function", name=macro["name"], params="; ".join(macro["params"]))
    return result


def _preprocess(expression: str) -> tuple[str, list[str]]:
    references: list[str] = []

    def replace(match: re.Match[str]) -> str:
        references.append(match.group(1).strip())
        return f"__c{len(references) - 1}__"

    text = expression.strip().lstrip("=").strip()
    text = _REFERENCE.sub(replace, text)
    text = text.replace(";", ",").replace("^", "**").replace("<>", "!=")
    text = re.sub(r"(?<![<>=!])=(?!=)", "==", text)
    return text, references


class _Evaluator:
    def __init__(
        self,
        data: pd.DataFrame,
        header_rows: int,
        references: list[str],
        macros: dict[str, dict[str, Any]] | None = None,
    ):
        self.measure = data.iloc[header_rows:]
        self.index = self.measure.index
        self.references = references
        self.macros = macros or {}
        self.params: dict[str, Any] = {}
        self.depth = 0
        self.lookup = {str(column).strip().upper(): column for column in data.columns}
        if "TMSTAMP" in self.lookup:
            self.lookup.setdefault("TIMESTAMP", self.lookup["TMSTAMP"])
        self._times: pd.Series | None = None
        self.functions: dict[str, Callable[..., Any]] = self._build_functions()

    def column(self, name: str) -> Any:
        key = name.strip().upper()
        if key in self.params:
            return self.params[key]
        column = self.lookup.get(key)
        if column is None:
            raise FormulaError(t("ferr.column_missing", name=name))
        return pd.to_numeric(self.measure[column], errors="coerce").astype(float)

    def times(self) -> pd.Series:
        if self._times is None:
            self._times = pd.to_datetime(self.measure.iloc[:, 0], format="mixed", errors="coerce")
        return self._times

    def _step(self) -> np.float64:
        seconds = self.times().diff().dt.total_seconds().median()
        if pd.isna(seconds) or seconds <= 0:
            raise FormulaError(t("ferr.no_timestep"))
        return np.float64(seconds / 3600)

    def _unit_seconds(self, unit: Any) -> float:
        if unit is None:
            raise FormulaError(t("ferr.unit_required", func="DERIVATIVE/INTEGRAL"))
        return float(unit.seconds) if isinstance(unit, _Unit) else float(unit)

    def _elapsed(self, unit: Any) -> pd.Series:
        return self.times().diff().dt.total_seconds() / self._unit_seconds(unit)

    def _derivative(self, value: Any, unit: Any = None) -> pd.Series:
        return self.series(value).astype(float).diff() / self._elapsed(unit)

    def _integral(self, value: Any, unit: Any = None) -> pd.Series:
        series = self.series(value).astype(float)
        area = (series + series.shift()) / 2 * self._elapsed(unit)
        return area.fillna(0).cumsum()

    def _second_derivative(self, value: Any, unit: Any = None) -> pd.Series:
        return self._derivative(self._derivative(value, unit), unit)

    def _integral_deviation(self, value: Any, unit: Any = None) -> pd.Series:
        series = self.series(value).astype(float)
        return self._integral(series - series.mean(), unit)

    def _hour(self) -> pd.Series:
        times = self.times()
        return times.dt.hour + times.dt.minute / 60 + times.dt.second / 3600

    def _sun(self, rising: bool, latitude: Any, longitude: Any, offset: Any = 0) -> pd.Series:
        """Zonsopkomst/-ondergang (NOAA-benadering), in decimaal uur lokale logger-tijd."""
        doy = self.times().dt.dayofyear.to_numpy(dtype=float)
        g = 2 * np.pi / 365 * (doy - 1)
        equation = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g)
                             - 0.014615 * np.cos(2 * g) - 0.040849 * np.sin(2 * g))
        declination = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
                       + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
        lat = np.radians(float(latitude))
        cos_ha = np.cos(np.radians(90.833)) / (np.cos(lat) * np.cos(declination)) - np.tan(lat) * np.tan(declination)
        ha = np.degrees(np.arccos(np.where(np.abs(cos_ha) <= 1, cos_ha, np.nan)))
        minutes = 720 - 4 * (float(longitude) + (ha if rising else -ha)) - equation
        return pd.Series(minutes / 60 + float(offset), index=self.index)

    def series(self, value: Any) -> pd.Series:
        return value if isinstance(value, pd.Series) else pd.Series(value, index=self.index)

    def boolean(self, value: Any) -> Any:
        if isinstance(value, pd.Series):
            return (value.fillna(0) != 0).to_numpy()
        return bool(value)

    def _across(self, how: str) -> Callable[..., pd.Series]:
        def calculate(*values: Any) -> pd.Series:
            if not values:
                raise FormulaError(t("ferr.min_one_arg"))
            if how in {"subtract", "divide"} and len(values) < 2:
                raise FormulaError(t("ferr.min_two_args"))
            if how in {"subtract", "multiply", "divide"}:
                result = self.series(values[0]).astype(float)
                for value in values[1:]:
                    operand = self.series(value).astype(float)
                    if how == "subtract":
                        result = result - operand
                    elif how == "multiply":
                        result = result * operand
                    else:
                        result = result / operand
                return result
            frame = pd.concat([self.series(v).astype(float) for v in values], axis=1)
            if how == "sum":
                return frame.sum(axis=1, min_count=1)
            return getattr(frame, how)(axis=1)
        return calculate

    def _if(self, condition: Any, then: Any, otherwise: Any) -> pd.Series:
        values = np.where(self.boolean(condition), np.asarray(then), np.asarray(otherwise))
        return pd.Series(values, index=self.index)

    def _logic(self, combine: Callable[[Any, Any], Any]) -> Callable[..., Any]:
        def calculate(*values: Any) -> Any:
            if not values:
                raise FormulaError(t("ferr.min_one_arg"))
            result = self.boolean(values[0])
            for value in values[1:]:
                result = combine(result, self.boolean(value))
            return pd.Series(result, index=self.index) if not np.isscalar(result) else result
        return calculate

    def _round(self, value: Any, digits: Any = 0) -> Any:
        return np.round(value, int(digits))

    def _rolling(self, value: Any, window: Any) -> pd.Series:
        return self.series(value).astype(float).rolling(max(1, int(window)), min_periods=1).mean()

    def _eto_fao56(
        self, temperature: Any, humidity: Any, wind: Any, net_radiation: Any,
        soil_heat: Any, wind_height: Any, altitude: Any,
    ) -> pd.Series:
        values = [self.series(value).astype(float) for value in (
            temperature, humidity, wind, net_radiation, soil_heat, wind_height, altitude
        )]
        temp, rh, speed, radiation, heat, height, elevation = values
        for value in values:
            if ((~np.isfinite(value)) & value.notna()).any():
                raise FormulaError(t("ferr.eto_nonfinite"))
        if (temp.dropna() <= -237.3).any():
            raise FormulaError(t("ferr.eto_temperature"))
        if ((rh.dropna() < 0) | (rh.dropna() > 100)).any():
            raise FormulaError(t("ferr.eto_humidity"))
        if (speed.dropna() < 0).any():
            raise FormulaError(t("ferr.eto_wind"))
        if (height.dropna() <= (5.42 + np.e) / 67.8).any():
            raise FormulaError(t("ferr.eto_height"))
        if (elevation.dropna() >= 293 / 0.0065).any():
            raise FormulaError(t("ferr.eto_altitude"))
        saturation = 0.6108 * np.exp(17.27 * temp / (temp + 237.3))
        slope = 4098 * saturation / (temp + 237.3) ** 2
        pressure = 101.3 * ((293 - 0.0065 * elevation) / 293) ** 5.26
        gamma = 0.000665 * pressure
        wind2 = speed * 4.87 / np.log(67.8 * height - 5.42)
        deficit = saturation * (1 - rh / 100)
        hourly = (0.408 * slope * (radiation - heat) * 0.0036
                  + gamma * 37 / (temp + 273) * wind2 * deficit) / (slope + gamma * (1 + 0.34 * wind2))
        result = hourly / 3600
        complete = pd.concat(values, axis=1).notna().all(axis=1)
        if ((~np.isfinite(result)) & complete).any():
            raise FormulaError(t("ferr.eto_calculation"))
        return result

    def _build_functions(self) -> dict[str, Callable[..., Any]]:
        functions: dict[str, Callable[..., Any]] = {
            "SUM": self._across("sum"), "MIN": self._across("min"),
            "MAX": self._across("max"), "AVERAGE": self._across("mean"),
            "SUBTRACT": self._across("subtract"), "PRODUCT": self._across("multiply"),
            "DIVIDE": self._across("divide"),
            "IF": self._if,
            "AND": self._logic(np.logical_and), "OR": self._logic(np.logical_or),
            "NOT": lambda value: ~np.asarray(self.boolean(value)) if isinstance(value, pd.Series) else not value,
            "ABS": np.abs, "SQRT": np.sqrt, "LN": np.log, "LOG10": np.log10, "EXP": np.exp,
            "SIN": np.sin, "COS": np.cos, "TAN": np.tan, "RADIANS": np.radians, "DEGREES": np.degrees,
            "INT": np.floor, "ROUND": self._round, "POWER": operator.pow, "MOD": operator.mod,
            "DIFF": lambda value: self.series(value).astype(float).diff(),
            "ROLLAVG": self._rolling,
            "STEP": self._step, "UUR": self._hour,
            "DERIVATIVE": self._derivative, "INTEGRAL": self._integral,
            "FIRST_DERIVATIVE": self._derivative, "SECOND_DERIVATIVE": self._second_derivative,
            "CUMULATIVE_INTEGRAL": self._integral, "INTEGRAL_DEVIATION": self._integral_deviation,
            "SUNUP": lambda *args: self._sun(True, *args),
            "SUNDOWN": lambda *args: self._sun(False, *args),
            "ETO_FAO56": self._eto_fao56,
        }
        return functions

    def _call_macro(self, macro: dict[str, Any], arguments: list[Any]) -> Any:
        params = macro["params"] or []
        if len(arguments) != len(params):
            raise FormulaError(t("ferr.expects_args", name=macro["name"], count=len(params)))
        if self.depth >= MAX_CALL_DEPTH:
            raise FormulaError(t("ferr.too_deep", name=macro["name"]))
        text, references = _preprocess(macro["body"])
        try:
            tree = ast.parse(text, mode="eval")
        except SyntaxError as exc:
            raise FormulaError(t("ferr.syntax_definition", name=macro["name"])) from exc
        saved = (self.params, self.references)
        self.params, self.references = dict(zip(params, arguments)), references
        self.depth += 1
        try:
            return self.visit(tree)
        finally:
            self.params, self.references = saved
            self.depth -= 1

    def visit(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Expression):
            return self.visit(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return node.value
            if isinstance(node.value, (int, float)):
                return np.float64(node.value)
            raise FormulaError(t("ferr.only_numbers"))
        if isinstance(node, ast.Name):
            match = _PLACEHOLDER.fullmatch(node.id)
            if match:
                return self.column(self.references[int(match.group(1))])
            if node.id.upper() in self.params:
                return self.params[node.id.upper()]
            macro = self.macros.get(node.id.upper())
            if macro is not None and macro["params"] is None:
                return self._call_macro(macro, [])
            if node.id.upper() in _CONSTANTS:
                return _CONSTANTS[node.id.upper()]
            if node.id.upper() in _UNITS:
                return _Unit(_UNITS[node.id.upper()])
            return self.column(node.id)
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
            return _BINARY[type(node.op)](self.visit(node.left), self.visit(node.right))
        if isinstance(node, ast.UnaryOp):
            value = self.visit(node.operand)
            if isinstance(node.op, ast.USub):
                return -value
            if isinstance(node.op, ast.UAdd):
                return value
            if isinstance(node.op, ast.Not):
                return self.functions["NOT"](value)
        if isinstance(node, ast.Compare):
            left = self.visit(node.left)
            result: Any = True
            for op, comparator in zip(node.ops, node.comparators):
                if type(op) not in _COMPARE:
                    raise FormulaError(t("ferr.unsupported_comparison"))
                right = self.visit(comparator)
                result = result & _COMPARE[type(op)](left, right)
                left = right
            return result
        if isinstance(node, ast.BoolOp):
            name = "AND" if isinstance(node.op, ast.And) else "OR"
            return self.functions[name](*[self.visit(value) for value in node.values])
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.keywords:
                raise FormulaError(t("ferr.invalid_call"))
            original_name = node.func.id
            name = ALIASES.get(original_name.upper(), original_name.upper())
            arguments = [self.visit(argument) for argument in node.args]
            macro = self.macros.get(name)
            if macro is not None:
                if macro["params"] is None:
                    raise FormulaError(t("ferr.constant_not_function", name=macro["name"]))
                return self._call_macro(macro, arguments)
            function = self.functions.get(name)
            if function is None:
                raise FormulaError(t("ferr.unknown_function", name=original_name))
            try:
                return function(*arguments)
            except TypeError as exc:
                raise FormulaError(t("ferr.bad_arguments", name=name)) from exc
        raise FormulaError(t("ferr.unsupported_syntax"))


def evaluate_formula(
    expression: str,
    data: pd.DataFrame,
    header_rows: int,
    macros: dict[str, dict[str, Any]] | None = None,
) -> pd.Series:
    """Berekent de formule voor de meetrijen (na de koprijen) van data."""
    text, references = _preprocess(expression)
    if not text:
        raise FormulaError(t("ferr.empty_formula"))
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as exc:
        raise FormulaError(t("ferr.syntax_formula")) from exc
    evaluator = _Evaluator(data, header_rows, references, macros)
    try:
        with np.errstate(all="ignore"):
            value = evaluator.visit(tree)
            result = evaluator.series(value).astype(float)
    except FormulaError:
        raise
    except Exception as exc:
        raise FormulaError(str(exc)) from exc
    return result.replace([np.inf, -np.inf], np.nan)


def apply_formulas(
    data: pd.DataFrame,
    formulas: list[dict[str, str]],
    header_rows: int,
    macros: dict[str, dict[str, Any]] | None = None,
) -> tuple[pd.DataFrame, list[str], list[str]]:
    """Geeft (data met extra kolommen, namen van nieuwe kolommen, foutmeldingen)."""
    result = data.copy()
    result.attrs = dict(data.attrs)
    names: list[str] = []
    errors: list[str] = []
    for formula in formulas:
        name = formula["name"].strip()
        try:
            if not name:
                raise FormulaError(t("ferr.name_missing"))
            if name.upper() in {str(column).strip().upper() for column in result.columns}:
                raise FormulaError(t("ferr.name_exists"))
            values = evaluate_formula(formula["expression"], result, header_rows, macros)
        except FormulaError as exc:
            errors.append(f"{name or '?'}: {exc}")
            continue
        if header_rows:
            column = pd.Series(index=result.index, dtype=object)
            column.iloc[: header_rows] = [""] * (header_rows - 1) + ["Calc"]
            column.iloc[header_rows:] = values.to_numpy()
        else:
            column = values
        result[name] = column
        names.append(name)
    return result, names, errors
