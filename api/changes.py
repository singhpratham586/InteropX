"""Structural discovery and explicit regression-backed repair."""
import json

from . import catalog, engine, versions
from .store import Fault, dump, now


def observe(db, w, user, item, fields, records):
    cid = item["id"]
    db.execute("UPDATE connectors SET records=? WHERE workspace=? AND id=?", (dump(records), w, cid))
    changes = engine.compare(item["fields"], fields)
    if not changes:
        return []
    version = item["version"] + 1
    db.execute("INSERT INTO snapshots VALUES (?,?,?,?,?)", (w, cid, version, dump(fields), now()))
    for change in changes:
        change["connector"] = cid
        change["version"] = version
        affected = []
        for adapter in versions.list_adapters(db, w):
            spec = adapter["spec"]
            for side in ("source", "target"):
                if spec[side + "Id"] != cid:
                    continue
                for rule in spec["mappings"]:
                    if rule[side] == change["field"]:
                        affected.append(dict(version=adapter["version"], status=adapter["status"],
                                             target=rule["target"], op=rule["op"]))
        change["affected"] = affected
    db.execute("INSERT INTO drift(workspace,connector,version,changes,created) VALUES(?,?,?,?,?)",
               (w, cid, version, dump(changes), now()))
    catalog.event(db, w, user, "drift", f"Detected {len(changes)} contract changes at {cid}", version)
    return changes


def pending(db, w, mapping):
    row = db.execute("""SELECT * FROM drift WHERE workspace=? AND connector=?
                      AND version>? AND applied IS NULL ORDER BY id DESC LIMIT 1""",
                     (w, mapping["sourceId"], mapping["sourceVersion"])).fetchone()
    if not row:
        return [], None, None
    proposal = json.loads(row["proposal"]) if row["proposal"] else None
    if proposal and proposal["mappingVersion"] != mapping["version"]:
        proposal = None
    return json.loads(row["changes"]), proposal, row["id"]


def repair(db, user, w, data):
    latest = catalog.history(db, w)[0]
    items = catalog.connectors(db, w)
    a, b = (catalog.byid(items, latest[k]) for k in ("sourceId", "targetId"))
    op = data["action"]
    changes, proposal, did = pending(db, w, latest)
    if op == "simulateDrift":
        if changes or not a["simulated"] or a["writable"]:
            raise Fault("Choose an unchanged simulated source.")
        old = a["fields"][0]["name"]
        rename = {"customer_id":"client_identifier", "client_identifier":"customer_id",
                  "transaction_id":"payment_reference", "payment_reference":"transaction_id"}
        new = rename.get(old, old + "_v2")
        records = [{(new if k == old else k): v for k, v in row.items()} for row in a["records"]]
        fields = [dict(f, name=new if f["name"] == old else f["name"]) for f in a["fields"]]
        observe(db, w, user, a, fields, records)
        return dict(message=f"Detected a breaking rename from {old} to {new}.")
    if not changes:
        raise Fault("No unresolved source change.")
    if op == "proposeRepair":
        renamed = {c["field"]:c["to"] for c in changes if c["kind"] == "renamed"}
        rules = latest["mappings"]
        if renamed:
            for rule in rules:
                if rule["source"] in renamed:
                    rule.update(source=renamed[rule["source"]], reason="Proposed contract rename", confidence=90)
        else:
            rules = engine.recommend(a["fields"], b["fields"])
        versions.validate(rules, a, b)
        results = engine.sandbox(a["records"], rules, a["fields"], b["fields"])
        detail = " ".join(c["detail"] + "." for c in changes)
        detail += " Regression suite " + ("passed." if results["passed"] else "failed.")
        proposal = dict(mappings=rules, detail=detail, mappingVersion=latest["version"], tests=results)
        db.execute("UPDATE drift SET proposal=? WHERE workspace=? AND id=?", (dump(proposal), w, did))
        catalog.event(db, w, user, op, "Proposed a repair and replayed regression fixtures", latest["version"])
        return dict(message="Review the regression results and proposed rules.")
    if not proposal or not proposal["tests"]["passed"]:
        raise Fault("A passing regression proposal is required.")
    version = catalog.revise(db, w, a, b, proposal["mappings"], True)
    db.execute("UPDATE drift SET applied=? WHERE workspace=? AND id=?", (version, w, did))
    catalog.event(db, w, user, op, "Accepted repair as a new mapping. No deployment change.", version)
    return dict(message=f"Repair saved as mapping v{version}. Generate a new adapter to release it.")
