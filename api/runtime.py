"""Durable local job queue. Each bounded batch and its effects commit atomically."""
import json
import time
from datetime import datetime

from . import access, catalog, engine, versions
from .store import Fault, dump, now, transaction, uid


def executions(db, w):
    return [dict(row) for row in db.execute(
        "SELECT * FROM executions WHERE workspace=? ORDER BY rowid DESC LIMIT 250", (w,))]


def queue(db, user, w, aid):
    row = db.execute("SELECT status FROM adapters WHERE workspace=? AND id=?", (w, aid)).fetchone()
    if not row or row[0] != "active":
        raise Fault("Activate this adapter before running.", 409)
    job = uid()
    db.execute("INSERT INTO jobs VALUES(?,?,?,?,?,'queued')", (job, w, aid, user, now()))
    catalog.event(db, w, user, "queue", "Queued a manual transfer", correlation=job)
    return job


def execute(db, job):
    row = db.execute("""SELECT j.*,a.status adapter_status,a.spec,a.version FROM jobs j
                        JOIN adapters a ON j.workspace=a.workspace AND j.adapter=a.id
                        WHERE j.id=? AND j.status='queued'""", (job,)).fetchone()
    if not row:
        return
    start = time.perf_counter()
    queue_ms = (datetime.fromisoformat(now()) - datetime.fromisoformat(row["created"])).total_seconds()*1000
    w, user, version = row["workspace"], row["actor"], row["version"]
    spec = json.loads(row["spec"])
    ok = dup = bad = retries = 0
    attempted = 1
    error = ""
    try:
        access.authorize(db, user, w, "run")
        if row["adapter_status"] != "active":
            raise Fault("This version is no longer active.")
        a, b = versions.current(spec, catalog.connectors(db, w))
        attempted = len(a["records"])
        if not b["simulated"] or not b["writable"]:
            raise Fault("Permission denied for destination.")
        while "offline" in (a["status"], b["status"]) and retries < spec["retries"]:
            time.sleep(spec["backoffMs"] * (2**retries) / 1000)
            retries += 1
            a, b = versions.current(spec, catalog.connectors(db, w))
        versions.connected(a, b)
        primary = next(f["name"] for f in b["fields"] if f.get("primary"))
        for n, record in enumerate(a["records"]):
            try:
                out = engine.transform(record, spec["mappings"], b["fields"], a["fields"])
                key = out.get(primary)
                if key is None or str(key).strip() == "":
                    raise ValueError
                inserted = db.execute("""INSERT INTO delivered VALUES (?,?,?,?,?,?)
                               ON CONFLICT(workspace,target,identity) DO NOTHING""",
                               (w, b["id"], str(key), dump(out), job, now())).rowcount
                ok += inserted
                dup += 1 - inserted
            except (ValueError, TypeError, LookupError, ArithmeticError):
                error = "Record transformation or validation failed."
                bad += 1
                db.execute("INSERT INTO dead_letters VALUES (?,?,?,?)", (w, job, n, error))
    except Fault as exc:
        error = str(exc)
        bad = attempted
        db.execute("INSERT INTO dead_letters VALUES (?,?,?,?)", (w, job, -1, error))
    status = ("partial" if ok else "failed") if bad else ("success" if ok else "duplicate")
    detail = f"{ok} written, {dup} duplicates, {bad} failed. {error}".strip()
    ms = max(.01, round((time.perf_counter() - start) * 1000, 2))
    db.execute("INSERT INTO executions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (job, w, version, now(), status, ok, bad, dup, ms, detail, retries, round(queue_ms, 2)))
    db.execute("UPDATE jobs SET status=? WHERE workspace=? AND id=?", (status, w, job))
    catalog.event(db, w, user, "run", detail, version, job)


def resume(path):
    with transaction(path, write=False) as db:
        ids = [r[0] for r in db.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY rowid")]
    for job in ids:
        with transaction(path) as db:
            execute(db, job)
