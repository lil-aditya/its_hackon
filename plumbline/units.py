"""Small unit parser for deterministic spec checks (kA vs A, in vs mm, C vs F, months vs years...)."""

from __future__ import annotations

import re

# unit -> (dimension, factor to base unit)
_UNITS: dict[str, tuple[str, float]] = {
    "a": ("current", 1), "amp": ("current", 1), "amps": ("current", 1), "ampere": ("current", 1), "amperes": ("current", 1),
    "ka": ("current", 1e3), "kaic": ("current", 1e3), "ka rms": ("current", 1e3), "ka sym": ("current", 1e3),
    "v": ("voltage", 1), "volt": ("voltage", 1), "volts": ("voltage", 1), "vac": ("voltage", 1), "kv": ("voltage", 1e3),
    "w": ("power", 1), "kw": ("power", 1e3), "mw": ("power", 1e6),
    "va": ("apparent", 1), "kva": ("apparent", 1e3), "mva": ("apparent", 1e6),
    "hz": ("frequency", 1),
    "mm": ("length", 1), "cm": ("length", 10), "m": ("length", 1000), "in": ("length", 25.4), "inch": ("length", 25.4),
    "inches": ("length", 25.4), '"': ("length", 25.4), "ft": ("length", 304.8), "feet": ("length", 304.8),
    "%": ("percent", 1), "percent": ("percent", 1),
    "day": ("time", 1), "days": ("time", 1), "week": ("time", 7), "weeks": ("time", 7),
    "month": ("time", 30.4375), "months": ("time", 30.4375), "year": ("time", 365.25), "years": ("time", 365.25),
    "kg": ("mass", 1), "lb": ("mass", 0.45359237), "lbs": ("mass", 0.45359237),
    "db": ("sound", 1), "dba": ("sound", 1),
    "c": ("temp_c", 1), "degc": ("temp_c", 1), "deg c": ("temp_c", 1), "degrees c": ("temp_c", 1), "°c": ("temp_c", 1),
    "f": ("temp_f", 1), "degf": ("temp_f", 1), "deg f": ("temp_f", 1), "degrees f": ("temp_f", 1), "°f": ("temp_f", 1),
    "g": ("accel", 1),
}

_NUM = re.compile(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?")


def parse_quantity(value: str | None, unit: str | None = None) -> tuple[float, str] | None:
    """Parse '100 kA', '4,000', '72 in' into (value in base unit, dimension). Returns None if the
    value has no number or the unit is unknown."""
    if value is None:
        return None
    m = _NUM.search(value)
    if not m:
        return None
    num = float(m.group(0).replace(",", ""))
    u = (unit or value[m.end():]).strip().lower()
    u = re.sub(r"\s+", " ", u)
    u = re.split(r"[,;()/]| at | @ | per | rms| sym", u)[0].strip() if u else ""
    if not u:
        return None
    for cand in (u, u.split(" ")[0]):
        if cand in _UNITS:
            dim, factor = _UNITS[cand]
            if dim == "temp_f":
                return ((num - 32) * 5 / 9, "temp_c")
            return (num * factor, dim)
    return None


def compare(required: tuple[float, str], submitted: tuple[float, str], comparator: str,
            required_max: tuple[float, str] | None = None) -> bool | None:
    """True/False if the submitted value meets the requirement; None if not comparable."""
    if required[1] != submitted[1]:
        return None
    r, s = required[0], submitted[0]
    tol = max(abs(r) * 1e-6, 1e-9)
    if comparator == "min":
        return s >= r - tol
    if comparator == "max":
        return s <= r + tol
    if comparator == "equal":
        return abs(s - r) <= max(tol, abs(r) * 0.001)
    if comparator == "range" and required_max and required_max[1] == submitted[1]:
        return r - tol <= s <= required_max[0] + tol
    return None
