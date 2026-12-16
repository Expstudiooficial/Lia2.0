"""Deterministic skills: arithmetic, equations, unit conversion, date/time.

MCC cell: CELL-013 (Skills)
Every skill is an explicit algorithm with a verifiable result. Arithmetic
uses a restricted AST evaluator (never eval()), so user input cannot execute
arbitrary code.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Optional

# ---------------------------------------------------------------- arithmetic
_BIN_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS = {"sqrt": math.sqrt, "abs": abs, "round": round,
              "min": min, "max": max, "sin": math.sin, "cos": math.cos,
              "tan": math.tan, "log": math.log, "ln": math.log}
_CONSTANTS = {"pi": math.pi, "e": math.e}


class SkillError(ValueError):
    """Raised when a skill cannot produce a trustworthy result."""


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in _CONSTANTS:
        return _CONSTANTS[node.id]
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 1000:
            raise SkillError("exponent too large")
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise SkillError("division by zero")
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in _FUNCTIONS and not node.keywords:
        return float(_FUNCTIONS[node.func.id](
            *[_eval_node(arg) for arg in node.args]))
    raise SkillError(f"unsupported expression element: {type(node).__name__}")


def evaluate_expression(expression: str) -> float:
    """Safely evaluate an arithmetic expression (no names except pi/e)."""
    cleaned = expression.strip().replace(",", ".").replace("^", "**")
    cleaned = re.sub(r"(\d)\s*x\s*(\d)", r"\1*\2", cleaned)
    if not cleaned or len(cleaned) > 200:
        raise SkillError("expression is empty or too long")
    try:
        tree = ast.parse(cleaned, mode="eval")
    except SyntaxError as exc:
        raise SkillError(f"cannot parse expression: {exc.msg}") from exc
    result = _eval_node(tree)
    if isinstance(result, float) and (math.isnan(result) or math.isinf(result)):
        raise SkillError("result is not a finite number")
    return result


def format_number(value: float) -> str:
    if abs(value - round(value)) < 1e-9 and abs(value) < 1e15:
        return str(int(round(value)))
    return f"{value:.6g}"


# ------------------------------------------------------------------ equations
@dataclass
class EquationSolution:
    variable: str
    value: Optional[float]  # None means no solution / identity
    explanation: str


def solve_linear_equation(equation: str) -> EquationSolution:
    """Solve a one-variable linear equation like '2x + 3 = 7' or 'x/2 - 1 = 4'.

    Method: evaluate both sides as a*x + b by sampling at x=0 and x=1 with
    the safe evaluator, verify linearity at x=2, then solve analytically.
    Non-linear equations are rejected honestly instead of guessed.
    """
    match = re.fullmatch(r"\s*(.+?)\s*=\s*(.+?)\s*", equation)
    if not match:
        raise SkillError("not an equation (missing '=')")
    left, right = match.groups()
    variables = set(re.findall(r"[a-zA-Z]", left + right)) - {"e"}
    # 'e' may be Euler's constant; a lone variable named e is ambiguous.
    if len(variables) != 1:
        raise SkillError("equation must contain exactly one variable")
    var = variables.pop()

    def side_value(side: str, x: float) -> float:
        expr = re.sub(r"(\d)\s*([a-zA-Z])", r"\1*\2", side)
        expr = re.sub(rf"\b{var}\b", f"({x})", expr)
        return evaluate_expression(expr)

    def coefficients(side: str) -> tuple[float, float]:
        b = side_value(side, 0.0)
        a = side_value(side, 1.0) - b
        if abs(side_value(side, 2.0) - (2 * a + b)) > 1e-9:
            raise SkillError("equation is not linear; I only solve linear ones")
        return a, b

    a_left, b_left = coefficients(left)
    a_right, b_right = coefficients(right)
    a, b = a_left - a_right, b_right - b_left
    if abs(a) < 1e-12:
        if abs(b) < 1e-12:
            return EquationSolution(var, None,
                                    "identity: every value satisfies it")
        return EquationSolution(var, None, "no solution: sides never meet")
    value = b / a
    # Verify by substitution before reporting.
    if abs(side_value(left, value) - side_value(right, value)) > 1e-6:
        raise SkillError("solution failed substitution check")
    return EquationSolution(
        var, value,
        f"collect terms: {format_number(a)}{var} = {format_number(b)}, "
        f"divide by {format_number(a)}; verified by substitution")


# --------------------------------------------------------------- unit convert
# factor to SI base unit per dimension; temperature handled separately.
_UNITS: dict[str, tuple[str, float]] = {
    # length (m)
    "mm": ("length", 0.001), "millimeter": ("length", 0.001),
    "millimeters": ("length", 0.001), "milimeter": ("length", 0.001),
    "milimetrov": ("length", 0.001),
    "cm": ("length", 0.01), "centimeter": ("length", 0.01),
    "centimeters": ("length", 0.01), "centimeterov": ("length", 0.01),
    "m": ("length", 1.0), "meter": ("length", 1.0), "meters": ("length", 1.0),
    "metre": ("length", 1.0), "metres": ("length", 1.0),
    "metrov": ("length", 1.0), "meterov": ("length", 1.0),
    "km": ("length", 1000.0), "kilometer": ("length", 1000.0),
    "kilometers": ("length", 1000.0), "kilometrov": ("length", 1000.0),
    "mile": ("length", 1609.344), "miles": ("length", 1609.344),
    "mil": ("length", 1609.344),
    "inch": ("length", 0.0254), "inches": ("length", 0.0254),
    "palcov": ("length", 0.0254),
    "foot": ("length", 0.3048), "feet": ("length", 0.3048),
    "yard": ("length", 0.9144), "yards": ("length", 0.9144),
    # mass (kg)
    "g": ("mass", 0.001), "gram": ("mass", 0.001), "grams": ("mass", 0.001),
    "gramov": ("mass", 0.001),
    "kg": ("mass", 1.0), "kilogram": ("mass", 1.0),
    "kilograms": ("mass", 1.0), "kilogramov": ("mass", 1.0),
    "t": ("mass", 1000.0), "tonne": ("mass", 1000.0), "tonnes": ("mass", 1000.0),
    "ton": ("mass", 1000.0),
    "lb": ("mass", 0.45359237), "pound": ("mass", 0.45359237),
    "pounds": ("mass", 0.45359237),
    "oz": ("mass", 0.028349523125), "ounce": ("mass", 0.028349523125),
    "ounces": ("mass", 0.028349523125),
    # volume (l)
    "ml": ("volume", 0.001), "milliliter": ("volume", 0.001),
    "milliliters": ("volume", 0.001), "mililitrov": ("volume", 0.001),
    "l": ("volume", 1.0), "liter": ("volume", 1.0), "liters": ("volume", 1.0),
    "litre": ("volume", 1.0), "litres": ("volume", 1.0),
    "litrov": ("volume", 1.0),
    "gallon": ("volume", 3.785411784), "gallons": ("volume", 3.785411784),
    # time (s)
    "s": ("time", 1.0), "second": ("time", 1.0), "seconds": ("time", 1.0),
    "sekund": ("time", 1.0),
    "min": ("time", 60.0), "minute": ("time", 60.0), "minutes": ("time", 60.0),
    "minut": ("time", 60.0),
    "h": ("time", 3600.0), "hour": ("time", 3600.0), "hours": ("time", 3600.0),
    "hodin": ("time", 3600.0),
    "day": ("time", 86400.0), "days": ("time", 86400.0),
    "dni": ("time", 86400.0), "den": ("time", 86400.0),
    "week": ("time", 604800.0), "weeks": ("time", 604800.0),
    "tyzdnov": ("time", 604800.0), "tyzden": ("time", 604800.0),
    # speed (m/s)
    "km/h": ("speed", 1 / 3.6), "kmh": ("speed", 1 / 3.6),
    "m/s": ("speed", 1.0), "mph": ("speed", 0.44704),
    # data (byte)
    "byte": ("data", 1.0), "bytes": ("data", 1.0), "bajtov": ("data", 1.0),
    "kb": ("data", 1000.0), "mb": ("data", 1e6), "gb": ("data", 1e9),
    "tb": ("data", 1e12),
    "kib": ("data", 1024.0), "mib": ("data", 1024.0 ** 2),
    "gib": ("data", 1024.0 ** 3),
}
_TEMPERATURE_UNITS = {"c", "celsius", "f", "fahrenheit", "k", "kelvin",
                      "stupnov", "stupne", "grad"}
# German unit names (diacritics-less forms as typed after normalization)
_UNITS.update({
    "meilen": ("length", 1609.344), "meile": ("length", 1609.344),
    "kilometern": ("length", 1000.0), "metern": ("length", 1.0),
    "zentimeter": ("length", 0.01), "millimeter": ("length", 0.001),
    "gramm": ("mass", 0.001), "kilogramm": ("mass", 1.0),
    "tonnen": ("mass", 1000.0), "pfund": ("mass", 0.45359237),
    "liter": ("volume", 1.0), "milliliter": ("volume", 0.001),
    "stunden": ("time", 3600.0), "stunde": ("time", 3600.0),
    "minuten": ("time", 60.0), "minute": ("time", 60.0),
    "sekunden": ("time", 1.0), "sekunde": ("time", 1.0),
    "tage": ("time", 86400.0), "tag": ("time", 86400.0),
    # Dutch unit names (diacritics-less forms)
    "mijl": ("length", 1609.344), "mijlen": ("length", 1609.344),
    "uur": ("time", 3600.0), "uren": ("time", 3600.0),
    "minuten": ("time", 60.0), "seconden": ("time", 1.0),
    "dagen": ("time", 86400.0), "weken": ("time", 604800.0),
})


def convert_units(value: float, from_unit: str, to_unit: str) -> float:
    src, dst = from_unit.strip().lower(), to_unit.strip().lower()
    if src in _TEMPERATURE_UNITS or dst in _TEMPERATURE_UNITS:
        if src not in _TEMPERATURE_UNITS or dst not in _TEMPERATURE_UNITS:
            raise SkillError("cannot convert between temperature and other units")
        # Slovak "stupnov" is treated as Celsius (local convention).
        src = {"stupnov": "c", "stupne": "c"}.get(src, src)
        dst = {"stupnov": "c", "stupne": "c"}.get(dst, dst)
        celsius = {"c": value, "celsius": value,
                   "f": (value - 32) * 5 / 9, "fahrenheit": (value - 32) * 5 / 9,
                   "k": value - 273.15, "kelvin": value - 273.15}[src]
        return {"c": celsius, "celsius": celsius,
                "f": celsius * 9 / 5 + 32, "fahrenheit": celsius * 9 / 5 + 32,
                "k": celsius + 273.15, "kelvin": celsius + 273.15}[dst]
    if src not in _UNITS or dst not in _UNITS:
        raise SkillError(f"unknown unit: {src if src not in _UNITS else dst}")
    dim_src, factor_src = _UNITS[src]
    dim_dst, factor_dst = _UNITS[dst]
    if dim_src != dim_dst:
        raise SkillError(f"cannot convert {dim_src} to {dim_dst}")
    return value * factor_src / factor_dst


# ------------------------------------------------------------------ date/time
WEEKDAYS_EN = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
               "Saturday", "Sunday"]
WEEKDAYS_SK = ["pondelok", "utorok", "streda", "štvrtok", "piatok",
               "sobota", "nedeľa"]
MONTHS_SK = ["január", "február", "marec", "apríl", "máj", "jún", "júl",
             "august", "september", "október", "november", "december"]
WEEKDAYS_CS = ["pondělí", "úterý", "středa", "čtvrtek", "pátek",
               "sobota", "neděle"]
MONTHS_CS = ["ledna", "února", "března", "dubna", "května", "června",
             "července", "srpna", "září", "října", "listopadu", "prosince"]
WEEKDAYS_DE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag",
               "Samstag", "Sonntag"]
MONTHS_DE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli",
             "August", "September", "Oktober", "November", "Dezember"]
WEEKDAYS_ES = ["lunes", "martes", "miércoles", "jueves", "viernes",
               "sábado", "domingo"]
MONTHS_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
             "julio", "agosto", "septiembre", "octubre", "noviembre",
             "diciembre"]
WEEKDAYS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi",
               "samedi", "dimanche"]
MONTHS_FR = ["janvier", "février", "mars", "avril", "mai", "juin",
             "juillet", "août", "septembre", "octobre", "novembre",
             "décembre"]
WEEKDAYS_PL = ["poniedziałek", "wtorek", "środa", "czwartek",
               "piątek", "sobota", "niedziela"]
MONTHS_PL = ["stycznia", "lutego", "marca", "kwietnia", "maja",
             "czerwca", "lipca", "sierpnia", "września", "października",
             "listopada", "grudnia"]
WEEKDAYS_PT = ["segunda-feira", "terça-feira", "quarta-feira",
               "quinta-feira", "sexta-feira", "sábado", "domingo"]
MONTHS_PT = ["janeiro", "fevereiro", "março", "abril", "maio", "junho",
             "julho", "agosto", "setembro", "outubro", "novembro",
             "dezembro"]
WEEKDAYS_NL = ["maandag", "dinsdag", "woensdag", "donderdag",
               "vrijdag", "zaterdag", "zondag"]
MONTHS_NL = ["januari", "februari", "maart", "april", "mei", "juni",
             "juli", "augustus", "september", "oktober", "november",
             "december"]
WEEKDAYS_IT = ["lunedì", "martedì", "mercoledì", "giovedì", "venerdì",
               "sabato", "domenica"]
MONTHS_IT = ["gennaio", "febbraio", "marzo", "aprile", "maggio",
             "giugno", "luglio", "agosto", "settembre", "ottobre",
             "novembre", "dicembre"]


def describe_now(now: Optional[datetime] = None, slovak: bool = False,
                 czech: bool = False, german: bool = False,
                 spanish: bool = False,
                 french: bool = False,
                 italian: bool = False, polish: bool = False,
                 portuguese: bool = False,
                 dutch: bool = False) -> str:
    now = now or datetime.now()
    if dutch:
        return (f"Vandaag is het {WEEKDAYS_NL[now.weekday()]} "
                f"{now.day} {MONTHS_NL[now.month - 1]} {now.year} "
                f"en het is {now.hour}:{now.minute:02d}.")
    if portuguese:
        return (f"Hoje é {WEEKDAYS_PT[now.weekday()]}, {now.day} de "
                f"{MONTHS_PT[now.month - 1]} de {now.year}, e são "
                f"{now.hour}:{now.minute:02d}.")
    if polish:
        return (f"Dziś jest {WEEKDAYS_PL[now.weekday()]}, {now.day} "
                f"{MONTHS_PL[now.month - 1]} {now.year}, a godzina "
                f"to {now.hour}:{now.minute:02d}.")
    if italian:
        return (f"Oggi è {WEEKDAYS_IT[now.weekday()]} {now.day} "
                f"{MONTHS_IT[now.month - 1]} {now.year} e sono le "
                f"{now.hour}:{now.minute:02d}.")
    if french:
        return (f"Aujourd'hui, nous sommes le {WEEKDAYS_FR[now.weekday()]} "
                f"{now.day} {MONTHS_FR[now.month - 1]} {now.year}, et il "
                f"est {now.hour} h {now.minute:02d}.")
    if spanish:
        return (f"Hoy es {WEEKDAYS_ES[now.weekday()]}, {now.day} de "
                f"{MONTHS_ES[now.month - 1]} de {now.year}, y son las "
                f"{now.hour}:{now.minute:02d}.")
    if german:
        return (f"Heute ist {WEEKDAYS_DE[now.weekday()]}, der {now.day}. "
                f"{MONTHS_DE[now.month - 1]} {now.year}, und es ist "
                f"{now.hour}:{now.minute:02d} Uhr.")
    if czech:
        return (f"Dnes je {WEEKDAYS_CS[now.weekday()]} {now.day}. "
                f"{MONTHS_CS[now.month - 1]} {now.year} a je "
                f"{now.hour}:{now.minute:02d}.")
    if slovak:
        return (f"Dnes je {WEEKDAYS_SK[now.weekday()]} {now.day}. "
                f"{MONTHS_SK[now.month - 1]} {now.year} a je "
                f"{now.hour}:{now.minute:02d}.")
    return now.strftime("Today is %A, %B %d, %Y and the time is %H:%M.")


def days_between(start: date, end: date) -> int:
    return abs((end - start).days)


def add_days(start: date, days: int) -> date:
    return start + timedelta(days=days)


def parse_date(text: str) -> Optional[date]:
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            continue
    return None
