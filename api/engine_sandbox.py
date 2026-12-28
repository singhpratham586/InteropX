"""Deterministic batch replay. Takes no dependencies on the target writer."""
from copy import deepcopy
import json
from time import perf_counter_ns

from .engine_transform import check_value, read, transform
from .engine_validation import validate

SCENARIOS = ("normal", "timeout", "partial", "malformed", "duplicate", "missing", "invalid")


def _simulate(records, fields, scenario):
    rows = deepcopy(records)
    if scenario == "duplicate":
        rows.append(deepcopy(rows[0]))
    elif scenario == "partial" and len(rows) < 2:
        rows.append(deepcopy(rows[0]))
    elif scenario == "malformed":
        rows[0] = "malformed payload"
    elif scenario in ("missing", "invalid") and isinstance(rows[0], dict):
        chosen = next((f for f in fields if f.get("required")), fields[0])
        *parents, key = chosen["name"].split(".")
        parent = rows[0]
        for k in parents:
            parent = parent.get(k)
            if not isinstance(parent, dict):
                return rows
        if scenario == "missing":
            parent.pop(key, None)
        else:
            parent[key] = [] if chosen["type"] == "object" else {"invalid": True}
    return rows


def _expected(row, source, target):
    # Seeded simulations carry an independently specified input/output pair.
    if isinstance(row, dict) and any(f.get("primary") for f in source) and any(
        f.get("primary") for f in target
    ) and all(read(row, f["name"]) == f.get("sample") for f in source):
        return {f["name"]: f["sample"] for f in target if f.get("sample") is not None}
    return None


def _assert_output(result, fields, expected, seen):
    for f in fields:
        name = f["name"]
        value = read(result, name)
        if f.get("required") and value is None:
            raise ValueError(f"{name}: Missing required output")
        if expected and name in expected and expected[name] != value:
            raise ValueError(f"{name}: Output differs from the reference record")
    keys = [read(result, f["name"]) for f in fields if f.get("primary")]
    identity = json.dumps(keys or result, sort_keys=True, allow_nan=False)
    if identity in seen:
        raise ValueError("Duplicate output blocked")
    seen.add(identity)


def sandbox(records, mappings, source_fields, target_fields, scenario="normal"):
    if scenario not in SCENARIOS:
        raise ValueError("Unsupported sandbox scenario")
    if not isinstance(records, list) or not 1 <= len(records) <= 10000 or not source_fields:
        raise ValueError("Provide a schema and 1 to 10000 test records")
    issues = validate(mappings, source_fields, target_fields)
    names = {r["target"] for r in mappings if isinstance(r, dict)
             and isinstance(r.get("target"), str)} if isinstance(mappings, list) else set()
    covered = sum(f["name"] in names for f in target_fields)
    coverage = round(100 * covered / max(1, len(target_fields)), 1)
    required = [f["name"] for f in target_fields if f.get("required")]
    rows = _simulate(records, source_fields, scenario)
    cases, seen = [], set()
    for index, row in enumerate(rows):
        started = perf_counter_ns()
        expected, actual, error = None, None, ""
        try:
            if issues:
                raise ValueError(issues[0])
            if scenario == "timeout":
                raise ValueError("Simulated source timeout")
            if scenario == "partial" and index == len(rows) - 1:
                raise ValueError("Simulated connection loss")
            if not isinstance(row, dict):
                raise ValueError("Malformed input object")
            for f in source_fields:
                try:
                    check_value(read(row, f["name"]), f)
                except ValueError as err:
                    raise ValueError(f"Input {f['name']}: {err}") from None
            expected = _expected(row, source_fields, target_fields)
            actual = transform(row, mappings, target_fields)
            _assert_output(actual, target_fields, expected, seen)
        except ValueError as exc:
            error = str(exc)
        except (TypeError, KeyError):
            error = "Malformed contract"
        elapsed = round((perf_counter_ns() - started) / 1_000_000, 3)
        cases.append(dict(name=f"Record {index + 1}", input=row,
                          expected=expected or {"required": required, "unique": True},
                          actual=actual, passed=not error, error=error, ms=elapsed))
    return dict(passed=all(c["passed"] for c in cases), coverage=coverage, cases=cases)
