"""Approve only immutable, validated snapshots."""
import json

from . import catalog, engine, imports
from .store import Fault, dump, now, uid


def list_adapters(db, w):
    rows = db.execute("""SELECT a.*, (SELECT result FROM tests t WHERE t.workspace=a.workspace
                        AND t.adapter=a.id ORDER BY t.id DESC LIMIT 1) result
                        FROM adapters a WHERE workspace=? ORDER BY version DESC""", (w,))
    return [dict(id=r["id"], version=r["version"], status=r["status"], created=r["created"],
                 spec=json.loads(r["spec"]), tests=json.loads(r["result"]) if r["result"] else None)
            for r in rows]


def validate(rules, a, b):
    errors = engine.validate(rules, a["fields"], b["fields"])
    if errors:
        raise Fault(" ".join(errors[:3]))
    for rule in rules:
        if (not isinstance(rule.get("confidence", 0), (int, float)) or
                not 0 <= rule.get("confidence", 0) <= 100 or not isinstance(rule.get("reason", ""), str)):
            raise Fault("Invalid rule metadata.")


def connected(a, b):
    if "offline" in (a["status"], b["status"]):
        raise Fault("Reconnect both systems first.", 409)


def current(spec, items):
    a = catalog.byid(items, spec["sourceId"])
    b = catalog.byid(items, spec["targetId"])
    if a["version"] != spec["sourceVersion"] or b["version"] != spec["targetVersion"]:
        raise Fault("The schema changed. Review a fresh mapping or apply a repair first.", 409)
    return a, b


def map_action(db, user, w, data):
    op = data["action"]
    items = catalog.connectors(db, w)
    mapping = catalog.history(db, w)[0]
    if op == "recommend":
        a, b = (catalog.byid(items, data[key]) for key in ("sourceId", "targetId"))
        connected(a, b)
        if a["id"] == b["id"]:
            raise Fault("Select two different systems.")
        if "semantic" in data:
            rules = engine.recommend(a["fields"], b["fields"], semantic=data["semantic"])
            count = len(a["fields"]) * len(b["fields"])
            detail = f"On-device AI reviewed {count} field pairs. Review {len(rules)} proposed mappings."
        else:
            rules = engine.recommend(a["fields"], b["fields"], configured=True)
            detail = "Review the proposed field connections."
        v = catalog.revise(db, w, a, b, rules)
        catalog.event(db, w, user, op, f"Proposed {len(rules)} mappings", v)
        return dict(message=detail)
    a, b = current(mapping, items)
    rules = data.get("mappings", mapping["mappings"]) if op != "generate" else mapping["mappings"]
    validate(rules, a, b)
    if op == "preview":
        if not isinstance(data.get("record"), dict):
            raise Fault("Preview requires one JSON record.")
        return dict(preview=engine.transform(data["record"], rules, b["fields"]))
    if op == "saveMapping":
        v = catalog.revise(db, w, a, b, rules, True)
        catalog.event(db, w, user, op, f"Reviewed {len(rules)} mappings and transformations", v)
        return dict(message=f"Saved mapping v{v}.")
    version = data.get("mappingVersion")
    if type(version) is not int or version != mapping["version"]:
        raise Fault("Mapping changed during review. Reload and review the latest rules.", 409)
    if data.get("reviewed") is not True:
        raise Fault("Confirm you reviewed the mapping.")
    if not b["writable"]:
        raise Fault("Choose a simulated write-enabled destination.")
    connected(a, b)
    if not mapping["reviewed"]:
        db.execute("UPDATE mappings SET reviewed=1 WHERE workspace=? AND version=?", (w, mapping["version"]))
        catalog.event(db, w, user, "review", "Accepted the saved mapping for adapter generation", mapping["version"])
    spec = {k: mapping[k] for k in ("sourceId", "targetId", "sourceVersion", "targetVersion", "mappings")}
    spec.update(mappingVersion=mapping["version"], trigger="manual", retries=2, backoffMs=40,
                validation="required, type, enum, format", idempotency="target + primary key",
                permissions=["read:sample", "write:simulation"])
    v = db.execute("SELECT coalesce(max(version),0)+1 FROM adapters WHERE workspace=?", (w,)).fetchone()[0]
    db.execute("INSERT INTO adapters VALUES (?,?,?,?,?,'draft',?)",
               (uid(), w, v, mapping["version"], dump(spec), now()))
    catalog.event(db, w, user, op, f"Generated from reviewed mapping v{mapping['version']}", v)
    return dict(message=f"Adapter v{v} is ready to test.")


def run_suite(db, user, w, adapter, items, data):
    limit = imports.MAX_ROWS
    aid, spec = adapter["id"], adapter["spec"]
    a, b = current(spec, items)
    records = data.get("records", a["records"])
    scenario = data.get("scenario", "normal")
    if scenario not in {"normal", "timeout", "partial", "malformed", "duplicate", "missing", "invalid"}:
        raise Fault("Unknown sandbox scenario.")
    if not isinstance(records, list) or not 1 <= len(records) <= limit:
        raise Fault(f"Use a batch containing 1–{limit} records.")
    if "records" in data:
        imports.check(records)
    suite = "custom" if "records" in data else scenario
    if suite == "normal" and adapter["status"] not in {"draft", "validated"}:
        suite = "replay"
    result = engine.sandbox(records, spec["mappings"], a["fields"], b["fields"], scenario)
    db.execute("""INSERT INTO tests(workspace,adapter,suite,passed,result,created)
               VALUES (?,?,?,?,?,?)""", (w, aid, suite, result["passed"], dump(result), now()))
    if suite == "normal" and adapter["status"] in {"draft", "validated"}:
        status = "validated" if result["passed"] else "draft"
        db.execute("UPDATE adapters SET status=? WHERE workspace=? AND id=?", (status, w, aid))
    verdict = "passed" if result["passed"] else "failed"
    catalog.event(db, w, user, "test", f"{suite.title()} sandbox suite {verdict}", adapter["version"])
    needs_suite = suite != "normal" and adapter["status"] == "draft"
    return dict(message=f"Sandbox {verdict}." + (" Run the standard suite for validation." if needs_suite else ""))


TRANSITIONS = {
    "request": ({"validated"}, "pending"),
    "approve": ({"pending"}, "approved"),
    "reject": ({"pending"}, "rejected"),
    "stage": ({"approved"}, "staged"),
    "activate": ({"staged", "suspended"}, "active"),
    "rollback": ({"superseded"}, "active"),
    "suspend": ({"active"}, "suspended"),
}


def release(db, user, w, data):
    op, aid = data["action"], data["id"]
    adapter = catalog.byid(list_adapters(db, w), aid)
    spec = adapter["spec"]
    items = catalog.connectors(db, w)
    if op == "test":
        return run_suite(db, user, w, adapter, items, data)
    allowed, status = TRANSITIONS[op]
    if adapter["status"] not in allowed:
        raise Fault("Transition unavailable. Check validation and approval status.", 409)
    if op not in {"suspend", "reject", "rollback"}:
        connected(*current(spec, items))
        if spec["mappingVersion"] != catalog.history(db, w)[0]["version"]:
            raise Fault("Your mapping has changed. Generate and validate a new adapter.", 409)
    evidence = db.execute("""SELECT id,passed FROM tests WHERE workspace=? AND adapter=?
                          AND suite='normal' ORDER BY id DESC LIMIT 1""", (w, aid)).fetchone()
    if op not in {"suspend", "reject"} and (not evidence or not evidence["passed"]):
        raise Fault("The full sandbox suite must pass first.", 409)
    if op in {"approve", "request", "reject"}:
        db.execute("""INSERT INTO approvals(workspace,adapter,test,actor,decision,created)
                      VALUES (?,?,?,?,?,?)""", (w, aid, evidence["id"], user, op, now()))
    if op in {"activate", "rollback", "stage"}:
        approved = db.execute("""SELECT 1 FROM approvals WHERE workspace=? AND adapter=?
                              AND test=? AND decision='approve'""", (w, aid, evidence["id"])).fetchone()
        if not approved:
            raise Fault("This test result has no matching approval.", 409)
    if status == "active":
        db.execute("""UPDATE adapters SET status='superseded' WHERE workspace=?
                      AND status IN ('active','suspended') AND id<>?""", (w, aid))
    db.execute("UPDATE adapters SET status=? WHERE workspace=? AND id=?", (status, w, aid))
    db.execute("""INSERT INTO releases(workspace,adapter,action,actor,created)
                  VALUES (?,?,?,?,?)""", (w, aid, op, user, now()))
    detail = f"Adapter {status}" if op != "rollback" else "Configuration restored. Prior data writes remain."
    catalog.event(db, w, user, op, detail, adapter["version"])
    return dict(message=detail)
