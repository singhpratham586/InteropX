"""Connector lifecycle. User-configured systems are read-only."""
import re

from . import catalog, changes, engine, imports, openapi, external
from .store import Fault, now


PUBLIC_KINDS = {"public_rest", "postgrest"}
_PRIVATE_SUFFIXES = {
    "arpa", "corp", "example", "home", "internal", "intranet", "invalid", "lan",
    "local", "localdomain", "localhost", "onion", "private", "test",
}


def public_endpoint(value):
    """Validate a public browser fetch reference without a DNS lookup or request."""
    message = "Use a public HTTPS domain and simple path without credentials, port, query or fragment."
    if not isinstance(value, str) or len(value) > 500:
        raise Fault(message)
    match = re.fullmatch(r"https://([a-zA-Z0-9.-]+)(/[a-zA-Z0-9._~/-]*)?", value)
    if not match:
        raise Fault(message)
    host = match[1].lower()
    labels = host.split(".")
    path = match[2] or ""
    if (len(host) > 253 or len(labels) < 2 or labels[-1] in _PRIVATE_SUFFIXES
            or not re.fullmatch(r"[a-z]{2,63}", labels[-1])
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part) for part in labels)
            or any(part in (".", "..") for part in path.split("/"))):
        raise Fault(message)
    return "https://" + host + path


def check_public_sample(value):
    """Keep database connection strings and authentication metadata out of browser snapshots."""
    if isinstance(value, list):
        for item in value:
            check_public_sample(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            clean = re.sub(r"[^a-z0-9]", "", key.lower())
            if (clean in {"dsn", "connectionstring", "bearer", "key"}
                    or clean.endswith(("token", "apikey", "accesskey", "privatekey", "servicekey"))):
                raise Fault("Public samples cannot include credentials or database connection details.")
            check_public_sample(item)
    elif isinstance(value, str) and re.search(r"(?i)\b(?:postgres(?:ql)?://|bearer\s+|host=\S+\s+dbname=)", value):
        raise Fault("Public samples cannot include credentials or database connection details.")


def read(kind, text):
    if not isinstance(text, str):
        raise Fault("Supply text or base64 for the selected connector.")
    if kind == "rest":
        return external.rest(text)
    if kind == "postgres":
        return external.postgres(text)
    if kind in PUBLIC_KINDS:
        rows = imports.parse("json", text)
        check_public_sample(rows)
        return rows, engine.infer(rows)
    if kind == "openapi":
        try:
            return openapi.load(text)
        except (LookupError, TypeError, AttributeError):
            raise Fault("Invalid OpenAPI JSON schema.") from None
    if kind in {"crm", "erp"}:
        rows = next(row[3] for row in catalog.fixtures("retail") if row[1] == kind)
    else:
        rows = imports.parse(kind, text)
    return rows, engine.infer(rows)


def register(db, user, w, name, data):
    kind = data["kind"]
    text = data.get("data", "")
    if user != "admin" and kind in {"rest", "postgres"}:
        raise Fault("External reads require local administrator sign-in and server configuration.", 403)
    rows, fields = read(kind, text)
    is_demo = kind in {"crm", "erp"}
    reference = text if kind in {"rest", "postgres"} else None
    if kind in PUBLIC_KINDS:
        reference = public_endpoint(data.get("endpoint"))
    cid = catalog.add(db, w, name, kind, rows, is_demo, False, reference, fields)
    catalog.event(db, w, user, "connector", f"Registered read-only {kind} source {cid}", 1)
    catalog.event(db, w, user, "discover", f"Discovered {len(fields)} fields", 1)
    return dict(message="Connected and discovered the source schema.")


def manage(db, user, w, data):
    cid = data["id"]
    item = catalog.byid(catalog.connectors(db, w), cid)
    op = data["action"]
    if op == "toggleConnector":
        status = "offline" if item["status"] == "connected" else "connected"
        db.execute("UPDATE connectors SET status=? WHERE workspace=? AND id=?", (status, w, cid))
        catalog.event(db, w, user, op, f"Set {cid} {status}")
        return dict(message=f"Connector {status}.")
    if item["status"] == "offline":
        raise Fault("Connector offline. Reconnect it first.")
    rows, fields = item["records"], item["fields"]
    if op == "webhook":
        key = data["eventId"]
        if item["kind"] != "webhook" or not isinstance(key, str) or not 1 <= len(key.strip()) <= 100:
            raise Fault("Supply a webhook connector and an event ID.")
        if not isinstance(data["record"], dict):
            raise Fault("Expected a single webhook object.")
        if not db.execute("INSERT OR IGNORE INTO webhooks VALUES (?,?,?,?)", (w, cid, key, now())).rowcount:
            catalog.event(db, w, user, op, f"Suppressed duplicate event at {cid}")
            return dict(message="Duplicate webhook delivery ignored.")
        rows = imports.records((rows + [data["record"]])[-imports.MAX_ROWS:])
        fields = engine.infer(rows)
    elif item["kind"] in PUBLIC_KINDS:
        # Data is always supplied by the browser. Never fall back to old samples or fetch the URL.
        rows, fields = read(item["kind"], data.get("data"))
    elif not item["simulated"] and item["kind"] in {"rest", "postgres"}:
        if user != "admin":
            raise Fault("External reads require administrator sign-in.", 403)
        ref = db.execute("SELECT source_ref FROM connectors WHERE workspace=? AND id=?", (w, cid)).fetchone()[0]
        rows, fields = read(item["kind"], ref)
    else:
        engine.infer(rows)
    if op == "testConnector":
        catalog.event(db, w, user, op, f"Confirmed read access to {cid}")
        return dict(message="Read check passed.")
    delta = changes.observe(db, w, user, item, fields, rows)
    catalog.event(db, w, user, op, f"Read {len(rows)} records from {cid}", item["version"]+bool(delta))
    return dict(message=f"Read {len(rows)} records. Found {len(delta)} schema changes.")
