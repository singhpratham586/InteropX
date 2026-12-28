"""Opaque local sessions and authorization by action and tenant."""
import hashlib
import os
import re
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


def named_user(name):
    if not isinstance(name, str) or name == "admin" or not re.fullmatch("[a-z][a-z0-9_]{0,30}", name):
        raise Fault("Choose a lowercase member name of up to 31 letters, numbers and underscores.")
    return "member:" + name


def enter(db, login=None):
    password = os.environ.get("INTEROPX_PASSWORD")
    if password:
        failure = Fault("Sign in with valid local account credentials.", 401)
        if not login or not isinstance(login.get("password"), str):
            raise failure
        name = login.get("username")
        user = "admin"
        if name != "admin":
            try:
                user = named_user(name)
            except Fault:
                raise failure from None
            password = os.environ.get("INTEROPX_PASSWORD_" + name.upper())
        if not password or not secrets.compare_digest(login["password"].encode(), password.encode()):
            raise failure
        if user == "admin":
            db.execute("INSERT OR IGNORE INTO users VALUES (?, 'Administrator',?)", (user, now()))
        elif not roles(db, user):
            raise failure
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
    if row:
        user = row[0]
        named = user.startswith("member:")
        if bool(os.environ.get("INTEROPX_PASSWORD")) != (user == "admin" or named):
            return None
        if named and not os.environ.get("INTEROPX_PASSWORD_" + user[7:].upper()):
            return None
        return user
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
