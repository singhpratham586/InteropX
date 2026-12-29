"""Explicit publication into an authenticated account's private SQLite destination.

The account handler owns authentication, workspace selection and the enclosing write
transaction. The simulation runtime and client-provided snapshots never call this module.
"""
import json

from . import access, catalog, engine, versions
from .store import Fault, now, uid


def install(db):
    # Individual statements preserve the caller's transaction during upgrades.
    db.execute("""CREATE TABLE IF NOT EXISTS production_jobs(
        workspace TEXT NOT NULL, id TEXT NOT NULL, adapter TEXT NOT NULL, actor TEXT NOT NULL,
        test INTEGER NOT NULL REFERENCES tests(id), created TEXT NOT NULL,
        inserted INTEGER NOT NULL, duplicates INTEGER NOT NULL,
        PRIMARY KEY(workspace,id), FOREIGN KEY(actor) REFERENCES users(id),
        FOREIGN KEY(workspace,adapter) REFERENCES adapters(workspace,id))""")
    db.execute("""CREATE TABLE IF NOT EXISTS production_records(
        workspace TEXT NOT NULL, target TEXT NOT NULL, identity TEXT NOT NULL,
        adapter TEXT NOT NULL, job TEXT NOT NULL, created TEXT NOT NULL, record TEXT NOT NULL,
        PRIMARY KEY(workspace,target,identity),
        FOREIGN KEY(workspace,job) REFERENCES production_jobs(workspace,id),
        FOREIGN KEY(workspace,target) REFERENCES connectors(workspace,id),
        FOREIGN KEY(workspace,adapter) REFERENCES adapters(workspace,id))""")
    db.execute("""CREATE INDEX IF NOT EXISTS latest_publications
                  ON production_records(workspace,created DESC)""")


def history(db, w):
    total = db.execute("SELECT count(*) FROM production_records WHERE workspace=?", (w,)).fetchone()[0]
    rows = db.execute("""SELECT identity,target,adapter,created,record FROM production_records
                       WHERE workspace=? ORDER BY created DESC,rowid DESC LIMIT 50""", (w,))
    records = [dict(id=identity, targetId=target, adapterId=adapter, created=created, record=json.loads(value))
               for identity, target, adapter, created, value in rows]
    return dict(production=dict(total=total, records=records))


def canonical(value):
    # Exact typed JSON equality, insensitive to object key order. 1, 1.0 and true stay distinct.
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def evidence(db, w, aid):
    test = db.execute("""SELECT id,passed,result FROM tests
                         WHERE workspace=? AND adapter=? AND suite='normal' ORDER BY id DESC LIMIT 1""",
                      (w, aid)).fetchone()
    decision = db.execute("""SELECT test,decision FROM approvals
                             WHERE workspace=? AND adapter=? ORDER BY id DESC LIMIT 1""", (w, aid)).fetchone()
    if not test or not test["passed"] or not decision or tuple(decision) != (test["id"], "approve"):
        raise Fault("A passed standard suite and matching approval are required.", 409)
    result = json.loads(test["result"])
    cases = result.get("cases")
    if not result.get("passed") or not cases or not all(case.get("passed") for case in cases):
        raise Fault("The approved test evidence is incomplete.", 409)
    return test["id"], cases


def prepare(db, w, data):
    aid = data["id"]
    adapter = db.execute("""SELECT version,mapping,spec FROM adapters
                            WHERE workspace=? AND id=? AND status='active'""", (w, aid)).fetchone()
    if not adapter:
        raise Fault("Activate the approved adapter before publishing.", 409)
    spec = json.loads(adapter["spec"])
    mapping = catalog.history(db, w)[0]
    if (not mapping["reviewed"] or mapping["version"] != adapter["mapping"]
            or spec["mappingVersion"] != mapping["version"]
            or any(spec[k] != mapping[k] for k in ("sourceId", "targetId", "sourceVersion", "targetVersion"))
            or canonical(spec["mappings"]) != canonical(mapping["mappings"])):
        raise Fault("Review and release the latest mapping before publishing.", 409)
    if any(type(data[k]) is not int or spec[k] != data[k] for k in ("sourceVersion", "targetVersion")):
        raise Fault("The confirmed schema versions do not match this adapter.", 409)
    source, target = versions.current(spec, catalog.connectors(db, w))
    if source["status"] != "connected" or target["status"] != "connected":
        raise Fault("Both systems must be connected.", 409)
    primary = [f["name"] for f in target["fields"] if f.get("primary")]
    if not target["simulated"] or not target["writable"] or len(primary) != 1:
        raise Fault("Choose a supported output template with one primary key.", 409)
    test_id, cases = evidence(db, w, aid)
    # Compare directly to the server's complete approved inputs, including unmapped attributes.
    if canonical(source["records"]) != canonical([case["input"] for case in cases]):
        raise Fault("Source records changed. Generate, test and approve a fresh version.", 409)
    versions.validate(spec["mappings"], source, target)
    pending = {}
    for record, case in zip(source["records"], cases):
        try:
            out = engine.transform(record, spec["mappings"], target["fields"], source["fields"])
            payload = canonical(out)
        except (ValueError, TypeError, LookupError, ArithmeticError):
            raise Fault("A record failed validation. No records published.", 409) from None
        key = out.get(primary[0])
        if type(key) not in (str, int) or not str(key).strip() or str(key) in pending:
            raise Fault("Each record requires a unique, nonempty identifier.", 409)
        if payload != canonical(case["actual"]):
            raise Fault("Output differs from the approved test. Validate a fresh version.", 409)
        pending[str(key)] = payload
    return adapter["version"], target["id"], test_id, pending


def publish(db, user, w, data):
    access.authorize(db, user, w, "run")
    if (not w or not isinstance(data, dict)
            or set(data) != {"action", "id", "confirm", "sourceVersion", "targetVersion"}
            or data["action"] != "publish" or data["confirm"] is not True or not isinstance(data["id"], str)):
        raise Fault("Explicitly confirm publication of a specific adapter and schema versions.")
    version, target, test_id, pending = prepare(db, w, data)
    aid, job, timestamp = data["id"], uid(), now()
    rows = []
    for key, value in pending.items():
        prior = db.execute("""SELECT record FROM production_records
                              WHERE workspace=? AND target=? AND identity=?""", (w, target, key)).fetchone()
        if prior and prior[0] != value:
            raise Fault("A published identifier already has different values. No records published.", 409)
        if not prior:
            rows.append((w, target, key, aid, job, timestamp, value))
    duplicates = len(pending) - len(rows)
    message = f"Published {len(rows)} records. Skipped {duplicates} identical records."
    # Guard the entire batch and its audit record even if the outer caller catches an exception.
    db.execute("SAVEPOINT publication")
    try:
        db.execute("""INSERT INTO production_jobs(workspace,id,adapter,actor,test,created,inserted,duplicates)
                      VALUES (?,?,?,?,?,?,?,?)""", (w, job, aid, user, test_id, timestamp, len(rows), duplicates))
        db.executemany("""INSERT INTO production_records(workspace,target,identity,adapter,job,created,record)
                          VALUES (?,?,?,?,?,?,?)""", rows)
        catalog.event(db, w, user, "publish", message, version, job)
    except Exception:
        db.execute("ROLLBACK TO publication")
        raise
    finally:
        db.execute("RELEASE publication")
    return dict(message=message)
