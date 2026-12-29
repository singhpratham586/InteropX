"""Workspace-local connector and mapping revisions."""
import json

from . import engine
from .store import Fault, dump, now, uid


def event(db, w, user, action, detail, version=None, correlation=None):
    db.execute("""INSERT INTO audit(workspace,timestamp,actor,action,detail,version,correlation)
                  VALUES (?,?,?,?,?,?,?)""", (w, now(), user, action, detail, version, correlation or uid()))


def fixtures(profile):
    if profile == "finance":
        return [
            ("Payment ledger", "csv", False, [
                dict(transaction_id=f" tx-0{i} ", account_id=102+i, amount_in_cents=125090+i-20,
                     payment_date=f"2025-12-{i}T12:30:00+05:30", payment_status="posted")
                for i in range(20, 26)]),
            ("Reconciliation DB", "postgres", True, [
                dict(transactionId="TX-020", accountNumber="122", amount="1250.90",
                     settledAt="2025-12-20T07:00:00Z", status="posted")]),
            ("Account registry", "postgres", False, [dict(account_id=122, currency="USD")]),
            ("Billing API", "rest", False, [dict(invoice_id=123, amount_in_cents=125090)]),
            ("Transaction service", "rest", True, [dict(transactionId="TX-020", status="posted")]),
        ]
    return [
        ("Legacy CRM", "crm", False, [
            dict(customer_id=1024+i, customer_name=name, phone_number=f"+1 202 555 011{i}",
                 created_at_utc=f"2025-10-0{i+1}T04:00:00Z", price_in_paise=124950 + i*250,
                 street_address=f" {42+i}   Main Street ", order_status=("pending","completed")[i%2])
            for i, name in enumerate(("Ava Chen", "Dev Kumar", "Zoe Ellis", "Maya Hill", "Eli Ross", "Amir Patel"))]),
        ("Customer DB", "postgres", True, [
            dict(clientId="1024", fullName="Ava Chen", contactNumber="+1 202 555 0110",
                 registrationDate="2025-10-01", price_in_rupees="1249.50", address="42 Main Street",
                 orderStatus="PENDING")]),
        ("Order database", "postgres", False, [dict(order_id=312, price_in_paise=124950, order_status="pending")]),
        ("Inventory API", "erp", False, [dict(sku="SK23", quantity=51)]),
        ("Order fulfilment", "rest", True, [dict(orderId="312", orderStatus="PENDING")]),
    ]


def add(db, w, name, kind, records, simulated=False, writable=False, reference=None, fields=None):
    cid = uid()
    fields = fields or engine.infer(records)
    if simulated:
        fields[0]["primary"] = True
        for field in fields:
            if field["name"] in {"order_status", "orderStatus"}:
                field["enum"] = ["pending", "completed"] if not writable else ["PENDING", "COMPLETED"]
    db.execute("INSERT INTO connectors VALUES(?,?,?,?,'connected',?,?,?,?)",
               (cid, w, name, kind, simulated, writable, reference, dump(records)))
    db.execute("INSERT INTO snapshots VALUES (?,?,1,?,?)", (w, cid, dump(fields), now()))
    return cid


def connectors(db, w):
    items = []
    for row in db.execute("""SELECT id,name,kind,status,simulated,writable,records,
                             CASE WHEN kind IN ('public_rest','postgrest') THEN source_ref END AS endpoint
                             FROM connectors
                             WHERE workspace=? ORDER BY rowid""", (w,)):
        item = dict(row)
        if item["endpoint"] is None:
            del item["endpoint"]
        item.update(records=json.loads(row["records"]), simulated=bool(row["simulated"]),
                    writable=bool(row["writable"]))
        item["history"] = [dict(version=r[0], fields=json.loads(r[1]), created=r[2])
                           for r in db.execute("""SELECT version,fields,created FROM snapshots
                                WHERE workspace=? AND connector=? ORDER BY version DESC LIMIT 20""", (w, row["id"]))]
        item.update(item["history"][0])
        if item["writable"]:
            item["delivered"] = [json.loads(r[0]) for r in db.execute(
                "SELECT record FROM delivered WHERE workspace=? AND target=? ORDER BY rowid DESC LIMIT 100",
                (w, row["id"]))]
        items.append(item)
    return items


def byid(items, cid):
    for item in items:
        if item["id"] == cid:
            return item
    raise Fault("Unknown resource in this workspace.", 404)


def revise(db, w, source, target, rules, reviewed=False):
    version = db.execute("SELECT coalesce(max(version),0)+1 FROM mappings WHERE workspace=?", (w,)).fetchone()[0]
    db.execute("INSERT INTO mappings VALUES (?,?,?,?,?,?,?,?,?)",
               (w, version, source["id"], target["id"], source["version"], target["version"],
                dump(rules), reviewed, now()))
    return version


def history(db, w):
    return [dict(version=r["version"], sourceId=r["source"], targetId=r["target"],
                 sourceVersion=r["source_version"], targetVersion=r["target_version"],
                 mappings=json.loads(r["rules"]), reviewed=bool(r["reviewed"]), created=r["created"])
            for r in db.execute("SELECT * FROM mappings WHERE workspace=? ORDER BY version DESC LIMIT 20", (w,))]


def workspace(db, user, name, profile):
    if profile not in ("finance", "retail"):
        raise Fault("Choose retail or finance.")
    w = uid()
    db.execute("INSERT INTO workspaces VALUES (?,?,?,?)", (w, name, profile, now()))
    db.execute("INSERT INTO memberships VALUES (?,?,'Administrator')", (w, user))
    event(db, w, user, "workspace", "Created simulated enterprise workspace")
    for label, kind, writable, sample in fixtures(profile):
        add(db, w, label, kind, sample, True, writable)
        event(db, w, user, "discover", "Registered and discovered " + label, 1)
    a, b = connectors(db, w)[:2]
    revise(db, w, a, b, engine.recommend(a["fields"], b["fields"]))
    event(db, w, user, "recommend", "Generated initial mapping proposal", 1)
    return w
