"""Conservative structural differ for consecutive connector snapshots."""
from .engine_mapping import signature


def _rename(before, after):
    if before["type"] != after["type"]:
        return False
    if before.get("sample") is not None and before.get("sample") == after.get("sample"):
        return True
    terms = signature(before)[1]
    return bool(terms and terms == signature(after)[1])


def compare(before_fields, after_fields):
    """Classify field, endpoint and constraint changes without modifying mappings."""
    before = {f["name"]: f for f in before_fields}
    after = {f["name"]: f for f in after_fields}
    removed = [f for k, f in before.items() if k not in after]
    added = [f for k, f in after.items() if k not in before]
    changes = []

    def emit(name, kind, severity, detail, **other):
        changes.append(dict(field=name, kind=kind, severity=severity, detail=detail, **other))

    matches = {}
    for old in removed:
        options = [new for new in added if _rename(old, new)]
        name = old["name"]
        if len(options) == 1 and sum(_rename(f, options[0]) for f in removed) == 1:
            replacement = options[0]["name"]
            matches[name] = replacement
            emit(name, "renamed", "breaking", f"{name} may have moved to {replacement}",
                 to=replacement)
        else:
            emit(name, "removed", "breaking", f"{name} is no longer available")
    for new in added:
        name = new["name"]
        if name not in matches.values():
            required = new.get("required")
            emit(name, "added", "breaking" if required else "compatible",
                 f"Added {'required' if required else 'optional'} field {name}")
    for name, old in before.items():
        new = after.get(matches.get(name, name))
        if not new:
            continue
        if old["type"] != new["type"]:
            emit(name, "type", "breaking", f"Type changed from {old['type']} to {new['type']}")
        if bool(old.get("required")) != bool(new.get("required")):
            emit(name, "required", "breaking" if new.get("required") else "warning",
                 "Now required" if new.get("required") else "May now be omitted")
        if old.get("enum") != new.get("enum"):
            removed_values = [v for v in old.get("enum", []) if v not in new.get("enum", [])]
            added_values = [v for v in new.get("enum", []) if v not in old.get("enum", [])]
            if removed_values or added_values:
                emit(name, "enum", "breaking" if removed_values else "warning",
                     f"{len(removed_values)} options removed, {len(added_values)} added")
        for key in ("minimum", "maximum", "minLength", "maxLength", "pattern", "format",
                    "constraints", "nullable", "unique", "primary", "references", "items",
                    "properties", "endpoint", "response"):
            if old.get(key) != new.get(key):
                severity = "breaking"
                if key in ("minimum", "maximum", "minLength", "maxLength"):
                    relax = key not in new
                    if key in old and key in new and all(
                        isinstance(f[key], (int, float)) for f in (new, old)
                    ):
                        relax = (new[key] < old[key]) == key.startswith("min")
                    if relax:
                        severity = "compatible"
                emit(name, key, severity, f"{key} contract changed for {name}")
        if old.get("description") != new.get("description"):
            emit(name, "description", "info", "Field documentation changed")
    return changes
