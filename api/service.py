"""Tenant-scoped JSON actions, all writes inside the request transaction."""
import json

from . import access, catalog, changes, connectors, engine, versions, runtime
from .store import Fault, dump


def label(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 64 or not value.isprintable():
        raise Fault("Use a name of 1–64 printable characters.")
    return value.strip()


def state(db, user, member, extras):
    w = member["id"]
    history = catalog.history(db, w)
    current = history[0]
    drift, proposal, _ = changes.pending(db, w, current)
    audit = [dict(row) for row in db.execute("""
        SELECT timestamp time,actor,action,detail,workspace,version,correlation,id
        FROM audit WHERE workspace=? ORDER BY id DESC LIMIT 250""", [w])]
    return dict(
        user=dict(name=db.execute("SELECT name FROM users WHERE id=?", (user,)).fetchone()[0],
                  role=member["role"], demo=user != "admin" and not user.startswith("member:")),
        workspace=member, workspaces=access.roles(db, user),
        connectors=catalog.connectors(db, w), mappings=current["mappings"], sourceId=current["sourceId"],
        targetId=current["targetId"], mappingVersion=current["version"], mappingHistory=history,
        adapters=versions.list_adapters(db, w), executions=runtime.executions(db, w), audit=audit,
        drift=drift, repair=proposal,
        benchmark=latest_benchmark(db, w), **extras)


def latest_benchmark(db, w):
    row = db.execute('SELECT data FROM benchmarks WHERE workspace=? ORDER BY id DESC LIMIT 1', (w,)).fetchone()
    return json.loads(row[0]) if row else None


def action(db, user, w, data):
    op = data["action"]
    if op == "connector":
        return connectors.register(db, user, w, label(data["name"]), data)
    if op in {"testConnector", "toggleConnector", "discover", "webhook"}:
        return connectors.manage(db, user, w, data)
    if op in {"recommend", "preview", "saveMapping", "generate"}:
        return versions.map_action(db, user, w, data)
    if op in versions.TRANSITIONS or op == "test":
        return versions.release(db, user, w, data)
    if op in {"simulateDrift", "proposeRepair", "applyRepair"}:
        return changes.repair(db, user, w, data)
    if op == "benchmark":
        result = engine.benchmark()
        db.execute("INSERT INTO benchmarks(workspace,data,created) VALUES (?,?,?)", (w, dump(result), catalog.now()))
        catalog.event(db, w, user, op, "Ran local benchmark suite")
        return dict(message="Benchmark results saved.")
    raise Fault("Unknown operation.")


def request(db, path, token, workspace, data):
    if path == "/api/logout":
        access.leave(db, token)
        return {}, ""
    user = access.identify(db, token)
    cookie = None
    if path == "/api/login":
        if user:
            access.leave(db, token)
        user, cookie = access.enter(db, data)
    elif not user:
        if path != "/api/state":
            raise Fault("Please reopen the workspace.", 401)
        user, cookie = access.enter(db)
    if not access.roles(db, user):
        if user.startswith("member:"):
            raise Fault("No assigned workspaces.", 403)
        catalog.workspace(db, user, "Retail Enterprise", "retail")
        catalog.workspace(db, user, "Financial Services", "finance")
    op = None
    if path == "/api/action":
        op = data.get("action")
        if not isinstance(op, str):
            raise Fault("Missing action name.")
    member = access.authorize(db, user, workspace, op)
    extra = {}
    if op == "workspace":
        new = catalog.workspace(db, user, label(data.get("name")), data.get("industry"))
        member = access.authorize(db, user, new)
    elif op == "run":
        w = member["id"]
        job = runtime.queue(db, user, w, data["id"])
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        runtime.execute(db, job)
        extra["message"] = db.execute("SELECT detail FROM executions WHERE workspace=? AND id=?", (w, job)).fetchone()[0]
    elif op:
        extra = action(db, user, member["id"], data)
    return state(db, user, member, extra), cookie
