"""Read a bounded JSON OpenAPI schema without resolving external resources."""
from . import engine
from .imports import MAX_BYTES, decode, records
from .store import Fault


def load(text):
    if len(text.encode()) > MAX_BYTES:
        raise Fault("OpenAPI document too large.")
    doc = decode(text)
    if not isinstance(doc, dict):
        raise Fault("Expected a JSON object.")
    components = doc.get("components", {}).get("schemas", {})

    def ref(schema):
        if "$ref" in schema:
            parts = schema["$ref"].split("/")
            if parts[:3] != ["#", "components", "schemas"] or len(parts) != 4:
                raise Fault("Only local component references are allowed.")
            return components[parts[-1]]
        return schema

    endpoint = None
    shape = None
    for path, methods in doc.get("paths", {}).items():
        response = methods.get("get", {}).get("responses", {}).get("200", {})
        shape = response.get("content", {}).get("application/json", {}).get("schema")
        if shape:
            endpoint = path
            break
    shape = ref(shape or next(iter(components.values()), doc))
    if shape.get("type") == "array":
        shape = ref(shape["items"])
    if not shape.get("properties"):
        raise Fault("Provide an OpenAPI object schema or JSON GET 200 response.")
    metadata = {}
    visited = 0

    def sample(schema, key, required, depth):
        nonlocal visited
        schema = ref(schema)
        visited += 1
        if depth > 8 or visited > 100:
            raise Fault("Contract depth or property count exceeded.")
        if schema.get("properties"):
            return {k: sample(v, key+"."+k if key else k, required and k in schema.get("required", []), depth+1)
                    for k, v in schema["properties"].items()}
        t = schema.get("type", "string")
        if t not in {"string", "integer", "number", "boolean", "array", "object"}:
            raise Fault("Unsupported OpenAPI property type.")
        fmt = schema.get("format")
        if t == "string":
            t = {"date": "date", "date-time": "datetime"}.get(fmt, t)
        defaults = {"integer":1, "number":1.5, "boolean":True, "array":[], "object":{},
                    "string":"example", "date":"2025-01-01", "datetime":"2025-01-01T00:00:00Z"}
        value = schema.get("example", schema.get("default", (schema.get("enum") or [defaults[t]])[0]))
        field = {k:schema[k] for k in ("format", "description", "enum", "minimum", "maximum",
                                        "maxLength", "minLength", "nullable") if k in schema}
        field.update(type=t, required=required and not schema.get("nullable", False))
        if endpoint:
            field["endpoint"] = endpoint
        metadata[key] = field
        return value

    rows = records(sample(shape, "", True, 0))
    fields = engine.infer(rows)
    for field in fields:
        field.update(metadata[field["name"]])
    return rows, fields
