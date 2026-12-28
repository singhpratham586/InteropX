"""Approve only immutable, validated snapshots."""
import json

from . import catalog, engine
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
        rules = engine.recommend(a["fields"], b["fields"])
        v = catalog.revise(db, w, a, b, rules)
        catalog.event(db, w, user, op, f"Proposed {len(rules)} mappings", v)
        return dict(message="Review the proposed field connections.")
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
    if not b["writable"]:
        raise Fault("Choose a simulated write-enabled destination.")
    connected(a, b)
    spec = {k: mapping[k] for k in ("sourceId", "targetId", "sourceVersion", "targetVersion", "mappings")}
    spec.update(mappingVersion=mapping["version"], trigger="manual", retries=2, backoffMs=40,
                validation="required, type, enum, format", idempotency="target + primary key",
                permissions=["read:sample", "write:simulation"])
    v = db.execute("SELECT coalesce(max(version),0)+1 FROM adapters WHERE workspace=?", (w,)).fetchone()[0]
    db.execute("INSERT INTO adapters VALUES (?,?,?,?,?,'draft',?)",
               (uid(), w, v, mapping["version"], dump(spec), now()))
    catalog.event(db, w, user, op, f"Generated from reviewed mapping v{mapping['version']}", v)
    return dict(message=f"Adapter v{v} is ready to test.")
