"""Opaque local sessions and authorization by action and tenant."""
import hashlib
import os
import secrets
import time

from .store import Fault, now, uid

ENGINEERING = {"recommend", "saveMapping", "generate", "test", "simulateDrift",
               "proposeRepair", "applyRepair", "request", "benchmark", "preview",
               "connector", "testConnector", "discover", "toggleConnector", "webhook"}
OPERATIONS = {"stage", "activate", "run", "testConnector", "suspend", "rollback"}
PERMISSIONS = {
    "Administrator": ENGINEERING | OPERATIONS | {"approve", "reject", "workspace"},
    "Approver": {"approve", "reject"},
    "Integration Engineer": ENGINEERING,
    "Operator": OPERATIONS,
    "Auditor": set(),
    "Viewer": set()
}


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def enter(db, login=None):
    password = os.environ.get("INTEROPX_PASSWORD")
    if password:
        valid = (login and login.get('username') == 'admin' and
                 isinstance(login.get('password'), str) and
                 secrets.compare_digest(login['password'].encode(), password.encode()))
        if not valid:
            raise Fault("Sign in with your local administrator account.", 401)
        user = "admin"
        db.execute("INSERT OR IGNORE INTO users VALUES (?, 'Administrator',?)", (user, now()))
    else:
        user = uid()
        db.execute("INSERT INTO users VALUES (?, 'Demo engineer',?)", (user, now()))
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires <= ?", [time.time()])
    db.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token), user, time.time() + 86400))
    return user, token


def identify(db, token):
    row = db.execute("SELECT user_id FROM sessions WHERE digest=? AND expires>?",
                     (digest(token), time.time())).fetchone()
    if row and bool(os.environ.get("INTEROPX_PASSWORD")) == (row[0] == "admin"):
        return row[0]
    return None


def leave(db, token):
    db.execute("DELETE FROM sessions WHERE digest=?", [digest(token)])


def roles(db, user):
    return [dict(row) for row in db.execute("""
        SELECT w.id,w.name,w.profile industry,m.role FROM workspaces w
        JOIN memberships m ON m.workspace=w.id WHERE m.user_id=? ORDER BY w.rowid
    """, [user])]


def authorize(db, user, workspace=None, action=None):
    available = roles(db, user)
    if not available:
        raise Fault("No assigned workspaces.", 403)
    workspace = workspace or available[0]["id"]
    member = next((item for item in available if item["id"] == workspace), None)
    if not member or (action is not None and action not in PERMISSIONS[member["role"]]):
        raise Fault("Your role cannot perform this operation in this workspace.", 403)
    return member
