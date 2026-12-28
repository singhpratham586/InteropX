"""Allowlisted value transformations. No dynamic expression evaluation."""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import re

from .engine_schema import kind, path_parts, _format

# Allowed and required parameter keys. The compiler and interpreter share this registry.
OPS = {name: (set(), set()) for name in (
    "copy", "string", "integer", "number", "decimal", "boolean", "trim",
    "upper", "lower", "normalize", "minorToMajor", "majorToMinor",
)}
OPS.update({
    "date": ({"format", "timezone"}, set()),
    "datetime": ({"format", "timezone"}, set()),
    "enum": ({"map"}, {"map"}),
    "default": ({"value"}, {"value"}),
    "condition": ({"equals", "then", "else"}, {"equals", "then", "else"}),
    "split": ({"separator", "index"}, {"separator", "index"}),
    "merge": ({"fields", "separator"}, {"fields"}),
    "array": ({"op"}, {"op"}),
})


def read(row, name):
    for key in path_parts(name):
        if row is None:
            return None
        if not isinstance(row, dict):
            raise ValueError("Expected an object")
        row = row.get(key)
    return row


def _write(out, path, value):
    *parents, key = path_parts(path)
    for p in parents:
        out = out.setdefault(p, {})
        if not isinstance(out, dict):
            raise ValueError("Conflicting target paths")
    if key in out:
        raise ValueError("Duplicate target path")
    out[key] = value


def check_params(op, params):
    if not isinstance(op, str) or op not in OPS:
        raise ValueError("Unsupported operation")
    allowed, required = OPS[op]
    if not isinstance(params, dict) or not required <= params.keys() <= allowed:
        raise ValueError("Invalid operation parameters")
    if op == "enum" and (not isinstance(params["map"], dict) or not params["map"]):
        raise ValueError("Provide an enum dictionary")
    if "separator" in params and (
        not isinstance(params["separator"], str) or len(params["separator"]) > 100
    ):
        raise ValueError("Invalid separator")
    if op == "split" and (
        not params["separator"] or type(params["index"]) is not int or params["index"] < 0
    ):
        raise ValueError("Split requires a separator and a nonnegative index")
    if op == "merge":
        fields = params["fields"]
        if not isinstance(fields, list) or not 1 <= len(fields) <= 20:
            raise ValueError("Merge requires 1 to 20 additional fields")
        for field in fields:
            path_parts(field)
    if op == "array":
        child = params["op"]
        if not isinstance(child, str) or child not in OPS or OPS[child][1]:
            raise ValueError("Array requires one scalar operation")
    if "format" in params and (
        not isinstance(params["format"], str) or not 1 <= len(params["format"]) <= 80
        or re.search(r"%(?![YymdHMSfz%])", params["format"])
    ):
        raise ValueError("Invalid date format")
    if "timezone" in params:
        _zone(params["timezone"])


def _zone(label):
    if label == "UTC":
        return timezone.utc
    if not isinstance(label, str) or not re.fullmatch(r"[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*", label):
        raise ValueError("Invalid time zone")
    try:
        return ZoneInfo(label)
    except (ZoneInfoNotFoundError, OSError):
        raise ValueError("Unknown time zone") from None


def _parse_date(value, params):
    if not isinstance(value, str) or not 1 <= len(value) <= 100:
        raise ValueError("Expected a date string")
    try:
        dt = (datetime.strptime(value, params["format"]) if "format" in params
              else datetime.fromisoformat(value))
    except (ValueError, re.error, IndexError, OverflowError):
        raise ValueError("Invalid date or input format") from None
    if dt.tzinfo is None:
        zone = _zone(params.get("timezone", "UTC"))
        dt = dt.replace(tzinfo=zone)
        if dt.utcoffset() != dt.replace(fold=1).utcoffset():
            raise ValueError("Ambiguous local time, include an explicit offset")
    return dt.astimezone(timezone.utc)


def _numeric(value):
    # Avoid Decimal context rounding and unbounded scientific notation expansion.
    s = str(value).strip()
    if not re.fullmatch(r"[+-]?[0-9]{1,38}(\.[0-9]{1,20})?", s):
        raise ValueError("Expected up to 38 integral and 20 fractional digits")
    return Decimal(s)


def _whole(amount):
    if amount != amount.to_integral_value():
        raise ValueError("Fractional digits would be lost")
    return int(amount)


def _convert_number(value, op):
    d = _numeric(value)
    if op == "integer":
        return _whole(d)
    if op == "number":
        if d == d.to_integral_value():
            return int(d)
        if Decimal(str(float(d))) != d:
            raise ValueError("Use decimal strings to preserve precision")
        return float(d)
    if op == "decimal":
        return format(d, "f")
    if op == "minorToMajor":
        cents = _whole(d)
        return ("-" if cents < 0 else "") + f"{abs(cents) // 100}.{abs(cents) % 100:02}"
    sign, digits, exponent = d.as_tuple()
    return _whole(Decimal((sign, digits, exponent + 2)))


def _apply(value, op, params, row):
    if op == "default":
        return params["value"] if value is None else value
    if op == "condition":
        expected = params["equals"]
        equal = kind(value) == kind(expected) and value == expected
        return params["then"] if equal else params["else"]
    if value is None or op == "copy":
        return value
    if op == "array":
        if not isinstance(value, list) or len(value) > 10000:
            raise ValueError("Expected an array of at most 10000 items")
        return [_apply(item, params["op"], {}, {}) for item in value]
    if isinstance(value, (dict, list)):
        raise ValueError("Expected a scalar value")
    if op in {"integer", "number", "decimal", "minorToMajor", "majorToMinor"}:
        return _convert_number(value, op)
    text = str(value).strip()
    if op == "string":
        return str(value)
    if op == "boolean":
        if text.lower() not in {"true", "false", "1", "0"}:
            raise ValueError("Expected true, false, 1 or 0")
        return text.lower() in {"true", "1"}
    if op in {"date", "datetime"}:
        dt = _parse_date(value, params)
        return dt.date().isoformat() if op == "date" else dt.isoformat().replace("+00:00", "Z")
    if op == "enum":
        if str(value) not in params["map"]:
            raise ValueError("Unrecognized enum value")
        return params["map"][str(value)]
    if op == "merge":
        values = [value] + [read(row, f) for f in params["fields"]]
        if not all(isinstance(v, str) for v in values):
            raise ValueError("Merge requires strings")
        return params.get("separator", " ").join(v.strip() for v in values)
    if not isinstance(value, str):
        raise ValueError("Expected text")
    if op == "split":
        pieces = value.split(params["separator"])
        if params["index"] >= len(pieces):
            raise ValueError("Missing split segment")
        return pieces[params["index"]]
    if op == "trim":
        return text
    if op == "upper":
        return text.upper()
    if op == "lower":
        return text.lower()
    if op == "normalize":
        return " ".join(text.split())
    raise ValueError("Unsupported operation")


def check_value(value, field):
    if value is None:
        if field.get("required"):
            raise ValueError("Required value missing")
        return
    k, expected = kind(value), field["type"]
    if expected in {"date", "datetime"}:
        if _format(value) != {"date": "date", "datetime": "date-time"}[expected]:
            raise ValueError(f"Expected {expected}")
    elif k != expected and not (k == "integer" and expected == "number"):
        raise ValueError(f"Expected {expected}")
    if "enum" in field and not any(
        kind(item) == k and item == value for item in field["enum"]
    ):
        raise ValueError("Value outside target enum")
    if isinstance(value, str):
        if field.get("required") and not value.strip():
            raise ValueError("Required text is blank")
        if not field.get("minLength", 0) <= len(value) <= field.get("maxLength", 1000000):
            raise ValueError("String length outside contract")
        fmt = field.get("format")
        if fmt in {"email", "date", "date-time"} and _format(value) != fmt:
            raise ValueError("Invalid string format")
        if field.get("format") == "decimal":
            _numeric(value)
    if k in {"number", "integer"}:
        if not field.get("minimum", value) <= value <= field.get("maximum", value):
            raise ValueError("Value outside contract range")
    if k == "array" and "items" in field and "type" in field["items"]:
        for item in value:
            check_value(item, field["items"])


def check_record(record, fields):
    """Enforce a snapshot both during replay and on live delivery."""
    if not isinstance(record, dict):
        raise ValueError("Expected a JSON object")
    for field in fields:
        name = field["name"]
        try:
            check_value(read(record, name), field)
        except ValueError as err:
            raise ValueError(f"{name}: {err}") from None
        except (TypeError, InvalidOperation):
            raise ValueError(f"{name}: Invalid constraint") from None


def transform(record, mappings, target_fields, source_fields=None):
    """Interpret an approved mapping against one row, without writes."""
    check_record(record, source_fields or [])
    if not isinstance(mappings, list) or not 1 <= len(mappings) <= 500:
        raise ValueError("Define between 1 and 500 mappings")
    outputs = {f["name"]: f for f in target_fields}
    result = {}
    for rule in mappings:
        target = rule.get("target") if isinstance(rule, dict) else None
        if not isinstance(target, str) or target not in outputs:
            raise ValueError("Unknown target field")
        op, params = rule.get("op"), rule.get("params", {})
        try:
            check_params(op, params)
            value = _apply(read(record, rule.get("source")), op, params, record)
            _write(result, target, deepcopy(value))
        except ValueError as err:
            raise ValueError(f"{target}: {err}") from None
        except (OverflowError, TypeError, InvalidOperation):
            raise ValueError(f"{target}: Invalid input") from None
    check_record(result, target_fields)
    return result
