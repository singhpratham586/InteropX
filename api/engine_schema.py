"""Canonical, bounded schema inference over untrusted records."""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal
from math import isfinite
import re

_RESERVED = {"__proto__", "constructor", "prototype"}
_SENSITIVE = re.compile(
    r"pass(word|wd)?$|secret|token|api[-_ ]?key|private[-_ ]?key|cookie|authorization|credential",
    re.I,
)


def path_parts(name):
    if not isinstance(name, str) or len(name) > 300:
        raise ValueError("Expected a field path up to 300 characters")
    parts = name.split(".")
    if len(parts) > 10 or any(
        not p.strip() or p in _RESERVED or not p.isprintable() for p in parts
    ):
        raise ValueError("Invalid field path")
    return parts


def kind(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, (float, Decimal)) and isfinite(value):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    raise ValueError("Unsupported field value")


def _format(value):
    if not isinstance(value, str) or len(value) > 128:
        return None
    v = value.strip()
    try:
        if re.fullmatch(r"\d{4}-\d\d-\d\d", v):
            date.fromisoformat(v)
            return "date"
        if "T" in v or " " in v:
            dt = datetime.fromisoformat(v)
            return "date-time" if dt.tzinfo else "local-date-time"
        if re.fullmatch(r"\d\d/\d\d/\d{4}", v):
            return "slash-date"
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
            return "email"
        if re.fullmatch(r"[+-]?\d+\.\d+", v):
            return "decimal"
    except ValueError:
        pass
    return None


def _unify(types):
    nonnull = set(types) - {"null"}
    if not nonnull:
        return "string"
    if len(nonnull) == 1:
        return next(iter(nonnull))
    return "number" if nonnull <= {"integer", "number"} else "string"


def infer(records):
    """Infer leaf fields in source order. Missing and explicit null are optional."""
    if not isinstance(records, list) or not records or len(records) > 10000:
        raise ValueError("Provide between 1 and 10000 records")
    columns = defaultdict(list)

    def collect(row, prefix=""):
        for key, value in row.items():
            if not isinstance(key, str) or "." in key:
                raise ValueError("Dots in keys are reserved for nested paths")
            name = prefix + key
            path_parts(name)
            if isinstance(value, dict) and value:
                collect(value, name + ".")
            else:
                columns[name].append(value)
            if len(columns) > 500:
                raise ValueError("A schema can contain up to 500 fields")

    for row in records:
        if not isinstance(row, dict):
            raise ValueError("Each record must be a JSON object")
        collect(row)
    if not columns:
        raise ValueError("No fields to discover")
    result = []
    containers = set()
    for path in columns:
        parts = path.split(".")
        containers.update(".".join(parts[:i]) for i in range(1, len(parts)))
    for name, values in columns.items():
        present = [v for v in values if v is not None]
        if name in containers:
            # A null or empty parent only makes its descendants optional.
            if any(v != {} for v in present):
                raise ValueError("A path cannot be both a scalar and an object")
            continue
        dtype = _unify(kind(v) for v in present)
        sample = next(iter(present), None)
        if _SENSITIVE.search(name):
            sample = None
        elif isinstance(sample, list):
            sample = []
        elif isinstance(sample, str):
            sample = sample[:180]
        field = dict(name=name, type=dtype, required=len(present) == len(records), sample=sample)
        if dtype == "array":
            field["items"] = {"type": _unify(kind(v) for group in present for v in group)}
        if dtype == "string" and present:
            formats = {_format(v) for v in present}
            if len(formats) == 1 and None not in formats:
                field["format"] = fmt = formats.pop()
                if fmt == "date":
                    field["type"] = "date"
                elif fmt == "date-time":
                    field["type"] = "datetime"
        if dtype in {"integer", "string"} and len(present) > 1 and field["required"]:
            if re.search(r"(^id$|_id$|Id$|_identifier$)", name) and all(
                isinstance(v, (str, int)) for v in present
            ) and len(set(present)) == len(present):
                field["keyCandidate"] = True
        result.append(field)
    return result
