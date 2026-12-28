"""Connector lifecycle. User-configured systems are read-only."""
from . import catalog, changes, engine, imports, openapi, external
from .store import Fault, now


def read(kind, text):
    if not isinstance(text, str):
        raise Fault("Supply text or base64 for the selected connector.")
    if kind == "rest":
        return external.rest(text)
    if kind == "postgres":
        return external.postgres(text)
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
