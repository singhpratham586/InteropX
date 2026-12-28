"""Static rule checks. Runtime validation still checks each actual row."""
from .engine_schema import path_parts
from .engine_transform import check_params, check_value

_STRING = {"string", "date", "datetime"}
_NUMERIC = {"integer", "number"}
_TEXT_OPS = {"normalize", "upper", "lower", "trim", "merge", "split"}
_OUTPUT = {
    "integer": "integer", "number": "number", "decimal": "string", "string": "string",
    "minorToMajor": "string", "majorToMinor": "integer", "boolean": "boolean",
    "date": "date", "datetime": "datetime", "array": "array",
}


def _compatible(actual, target):
    return actual == target or (
        (actual == "integer" and target == "number")
        or (actual in _STRING and target == "string")
    )


def check_rule(rule, inputs, outputs):
    if not isinstance(rule, dict):
        raise ValueError("Expected a mapping object")
    if rule.keys() - {"source", "target", "op", "params", "reason", "confidence"}:
        raise ValueError("Unknown mapping keys")
    source, target = rule.get("source"), rule.get("target")
    path_parts(source)
    path_parts(target)
    if source not in inputs or target not in outputs:
        raise ValueError("Unknown source or target")
    op, params = rule.get("op"), rule.get("params", {})
    check_params(op, params)
    start, end = inputs[source]["type"], outputs[target]["type"]
    if op in _TEXT_OPS | {"date", "datetime"} and start not in _STRING:
        raise ValueError("Expected a text or date source")
    if start in {"array", "object"} and op not in {"copy", "array", "default"}:
        raise ValueError("Cannot convert a container to a scalar")
    if op == "array" and start != "array":
        raise ValueError("Expected an array source")
    if op in {"integer", "number", "decimal", "majorToMinor", "minorToMajor"} and (
        start not in _NUMERIC | {"string"}
    ):
        raise ValueError("Expected a numeric source or literal number string")
    if op == "merge":
        for other in params["fields"]:
            if other not in inputs or inputs[other]["type"] not in _STRING:
                raise ValueError("Merge requires known text fields")
    if op == "condition":
        for branch in ["then", "else"]:
            check_value(params[branch], outputs[target])
        return
    if op == "enum":
        if any(str(v) not in params["map"] for v in inputs[source].get("enum", [])):
            raise ValueError("Enum conversion misses a source option")
        for value in params["map"].values():
            check_value(value, outputs[target])
        return
    if op == "default":
        check_value(params["value"], outputs[target])
    result = _OUTPUT.get(op, "string" if op in _TEXT_OPS else start)
    if not _compatible(result, end):
        raise ValueError(f"{op} produces {result}, expected {end}")


def validate(mappings, source_fields, target_fields):
    if not isinstance(mappings, list) or not 1 <= len(mappings) <= 500:
        return ["Define between 1 and 500 mappings"]
    inputs = {f["name"]: f for f in source_fields}
    outputs = {f["name"]: f for f in target_fields}
    errors, seen = [], set()
    for i, rule in enumerate(mappings, 1):
        try:
            check_rule(rule, inputs, outputs)
            name = rule["target"]
            if any(
                name == s or name.startswith(s + ".") or s.startswith(name + ".") for s in seen
            ):
                raise ValueError(f"Duplicate or overlapping target {name}")
            seen.add(name)
        except ValueError as err:
            errors.append(f"Rule {i}: {err}")
        except (TypeError, KeyError):
            errors.append(f"Rule {i}: Invalid field constraint")
    for name, field in outputs.items():
        if field.get("required") and name not in seen:
            errors.append(f"Required field {name} needs a mapping")
    return errors
