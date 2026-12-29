"""Server-controlled delivery of approved batches to the InteropX Neon database."""
import hashlib
import json
import os
import re
from urllib.parse import urlsplit

from . import access, catalog, production
from .store import Fault, now

TABLE = "interopx.records"
RETRY = ("Neon delivery could not be confirmed. Reload and resend the same approved adapter "
         "to reconcile it without duplicating records.")


def destination():
    # Never take an address, SQL, tenant ID, table, or payload from a publication request.
    try:
        url = urlsplit(os.environ.get("INTEROPX_NEON_DSN", ""))
        if (url.scheme != "postgresql" or url.username != "interopx_writer" or not url.password
                or url.path != "/interopx" or url.port not in (None, 5432)
                or not re.fullmatch(r"ep-[a-z0-9-]+-pooler(?:[.][a-z0-9-]+)+[.]neon[.]tech", url.hostname or "")):
            return ""
        return hashlib.sha256((url.hostname + url.path + "/" + TABLE).encode()).hexdigest()[:24]
    except ValueError:
        return ""


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS neon_batches(
        batch_id TEXT PRIMARY KEY, workspace TEXT NOT NULL REFERENCES workspaces(id),
        destination TEXT NOT NULL, adapter TEXT NOT NULL, requested TEXT NOT NULL,
        completed TEXT, inserted INTEGER, duplicates INTEGER,
        FOREIGN KEY(workspace,adapter) REFERENCES adapters(workspace,id))""")
    db.execute("""CREATE INDEX IF NOT EXISTS neon_history
                  ON neon_batches(workspace,destination,completed DESC)""")


def history(db, workspace):
    dest = destination()
    items = db.execute("""SELECT batch_id,adapter,completed,inserted,duplicates
                          FROM neon_batches WHERE workspace=? AND destination=? AND completed IS NOT NULL
                          ORDER BY completed DESC,rowid DESC LIMIT 25""", (workspace, dest))
    return dict(enabled=bool(dest), destinationId=dest, project="InteropX", table=TABLE,
                receipts=[dict(batchId=r[0], adapterId=r[1], created=r[2], inserted=r[3], duplicates=r[4])
                          for r in items])


def prepare(db, user, workspace, data):
    access.authorize(db, user, workspace, "run")
    dest = destination()
    if not dest or data.get("destinationId") != dest:
        raise Fault("Neon is unavailable or the destination changed. Reload before sending.", 409)
    if (set(data) != {"action","id","confirm","sourceVersion","targetVersion","destinationId"}
            or data["action"] != "publishNeon" or data["confirm"] is not True
            or not isinstance(data["id"], str)):
        raise Fault("Confirm this external write for a specific adapter.")
    version, target, test, records = production.prepare(db, workspace, data)
    rows = {key: json.loads(value) for key, value in records.items()}
    payload = production.canonical(rows)
    if (not 1 <= len(rows) <= 200 or len(payload.encode()) > 450000
            or any(len(key.encode()) > 512 for key in rows)):
        raise Fault("The Neon batch exceeds the record, key or size limit.", 413)
    aid = data["id"]
    manifest = [user, workspace, target, aid, test, dest, rows]
    batch = hashlib.sha256(production.canonical(manifest).encode()).hexdigest()
    prior = db.execute("SELECT completed FROM neon_batches WHERE batch_id=?", (batch,)).fetchone()
    if prior and prior[0]:
        return None
    if not prior:
        db.execute("""INSERT INTO neon_batches(batch_id,workspace,destination,adapter,requested)
                      VALUES(?,?,?,?,?)""", (batch, workspace, dest, aid, now()))
        catalog.event(db, workspace, user, "neonRequest", f"Confirmed Neon batch {batch[:12]}", version, batch)
    return dict(user=user, workspace=workspace, target=target, adapter=aid, version=version,
                batch=batch, payload=payload, count=len(rows), dest=dest)


def send(job):
    import certifi
    import psycopg

    if not destination() or job["dest"] != destination():
        raise Fault("The Neon destination changed. Reload the workspace.", 409)
    try:
        with psycopg.connect(os.environ["INTEROPX_NEON_DSN"], connect_timeout=8,
                             sslmode="verify-full", sslrootcert=certifi.where(), channel_binding="require",
                             prepare_threshold=None) as conn:
            row = conn.execute(
                "SELECT inserted,duplicates FROM interopx.publish(%s,%s,%s,%s,%s,%s::jsonb)",
                (job["user"],job["workspace"],job["target"],job["adapter"],job["batch"],job["payload"])
            ).fetchone()
            if not row or min(row) < 0 or sum(row) != job["count"]:
                raise Fault(RETRY, 409)
        return dict(inserted=row[0], duplicates=row[1])
    except psycopg.Error as exc:
        # Never log a driver message. Use fixed categories for connection diagnostics.
        categories = ("name resolution", "translate host", "hostname", "timeout", "connection refused",
                      "channel binding", "authentication failed", "password", "role", "endpoint",
                      "certificate", "ssl", "dns", "network", "resolve", "server closed",
                      "does not exist", "unrecognized", "permission denied", "cannot assign")
        reason = next((term for term in categories if term in str(exc).lower()), "other")
        print("Neon delivery", type(exc).__name__, exc.sqlstate, reason, flush=True)
        if exc.sqlstate == "IX001":
            raise Fault("An ID already has different values in Neon. The entire batch was rejected.", 409) from None
        if exc.sqlstate in {"IX002","IX003"}:
            raise Fault("Neon rejected the batch due to a size or account limit. No rows were added.", 409) from None
        raise Fault(RETRY, 409) from None


def complete(db, job, counts):
    updated = db.execute("""UPDATE neon_batches SET completed=?,inserted=?,duplicates=?
                          WHERE workspace=? AND batch_id=? AND destination=? AND completed IS NULL""",
                         (now(), counts["inserted"], counts["duplicates"], job["workspace"],
                          job["batch"], job["dest"])).rowcount
    message = f'Neon confirmed {counts["inserted"]} inserted and {counts["duplicates"]} identical rows skipped.'
    if updated:
        catalog.event(db, job["workspace"], job["user"], "publishNeon", message, job["version"], job["batch"])
    return message
