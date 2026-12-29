"""Persistent hosted accounts. Guest snapshots never become account state."""
from collections import defaultdict, deque
import hashlib
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from flask import Response, request
from itsdangerous import BadSignature, TimestampSigner

from . import access, cloudstore, neon, production, service
from .imports import decode
from .store import Fault, dump, migrate, now, transaction, uid

COOKIE = "__Host-ix-account"
TTL = 86400
AUTH_PATHS = {"/api/login", "/api/register", "/api/delete-account"}
EXPIRED = "Session expired. Sign in again to open your saved workspace."
BAD_LOGIN = "Incorrect username or password."
HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=1)
HASH_SLOTS = threading.BoundedSemaphore(3)
WINDOWS = defaultdict(deque)
LOCK = threading.Lock()


def limit():
    # Per-instance backstop. Never trust caller-supplied X-Forwarded-For for identity.
    peer = request.headers.get("x-vercel-forwarded-for", request.remote_addr or "unknown")
    key = (peer[:128], request.path == "/api/register")
    t = time.monotonic()
    with LOCK:
        if len(WINDOWS) > 4000:
            for old in list(WINDOWS):
                if not WINDOWS[old] or t - WINDOWS[old][-1] > 600:
                    del WINDOWS[old]
            if len(WINDOWS) > 4000:
                raise Fault("Too many requests. Try again later.", 429)
        window = WINDOWS[key]
        period, maximum = (600, 6) if key[1] else (60, 15)
        while window and t - window[0] > period:
            window.popleft()
        if len(window) >= maximum:
            raise Fault("Too many attempts. Try again later.", 429)
        window.append(t)


def password_check(password, encoded=None):
    if not HASH_SLOTS.acquire(blocking=False):
        raise Fault("Sign-in is busy. Try again shortly.", 429)
    try:
        if encoded is None:
            return HASHER.hash(password)
        HASHER.verify(encoded, password)
    except VerificationError:
        raise Fault(BAD_LOGIN, 401) from None
    finally:
        HASH_SLOTS.release()


def signer():
    return TimestampSigner(os.environ["INTEROPX_SNAPSHOT_KEY"], salt="interopx.account.v1",
                           digest_method=hashlib.sha256)


def session():
    try:
        value = signer().unsign(request.cookies.get(COOKIE, ""), max_age=TTL).decode("ascii")
        if re.fullmatch(r"[a-f0-9]{64}:[A-Za-z0-9_-]{43}", value):
            return value.split(":")
    except (BadSignature, UnicodeError):
        pass
    return None, None


def reply(result):
    body = dump(result).encode()
    if len(body) > 3_800_000:
        raise Fault("This request would exceed the workspace size limit.", 413)
    return Response(body, mimetype="application/json")


def signed_out():
    response = reply({})
    response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="Strict")
    return response


def initialize(db, username, password):
    db.execute("""CREATE TABLE account(
        owner TEXT PRIMARY KEY REFERENCES users(id), password_hash TEXT NOT NULL,
        revision TEXT NOT NULL)""")
    user = uid()
    db.execute("INSERT INTO users VALUES (?,?,?)", (user, username, now()))
    db.execute("INSERT INTO account VALUES (?,?,?)", (user, password_check(password), uid()))
    return user


def new_session(db, user):
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=?", (time.time(),))
    db.execute("""DELETE FROM sessions WHERE digest IN (
        SELECT digest FROM sessions ORDER BY expires DESC LIMIT -1 OFFSET 9)""")
    db.execute("INSERT INTO sessions VALUES (?,?,?)", (access.digest(token), user, time.time()+TTL))
    return token


def account_reply(db, result):
    workspace = result["workspace"]["id"]
    result["user"].update(account=True, hosted=True, demo=False)
    result["accountRevision"] = db.execute("SELECT revision FROM account").fetchone()[0]
    result.update(production.history(db, workspace))
    result["neon"] = neon.history(db, workspace)
    return reply(result)


def account_action(db, user, token, envelope):
    data = envelope.get("data", {})
    if not isinstance(data, dict):
        raise Fault("Invalid action.")
    w = request.args.get("workspace")
    write = False
    job = None
    if request.path == "/api/action":
        revision = db.execute("SELECT revision FROM account").fetchone()[0]
        if envelope.get("accountRevision") != revision or "snapshot" in envelope:
            raise Fault(cloudstore.CONFLICT, 409)
        if not w:
            raise Fault("Specify the workspace.", 400)
        write = data.get("action") != "preview"
        if data.get("action") == "publishNeon":
            member = access.authorize(db, user, w, "run")
            job = neon.prepare(db, user, w, data)
            write = job is not None
            msg = "Preparing Neon write." if job else "Neon already received this batch. No new rows were sent."
            result = service.state(db, user, member, {"message": msg})
        elif data.get("action") == "publish":
            member = access.authorize(db, user, w, "run")
            extras = production.publish(db, user, w, data)
            result = service.state(db, user, member, extras)
        else:
            result, cookie = service.request(db, "/api/action", token, w, data)
            if cookie is not None:
                raise Fault(EXPIRED, 401)
        if write:
            db.execute("UPDATE account SET revision=?", (uid(),))
    else:
        if request.path in AUTH_PATHS:
            w = None
        result, cookie = service.request(db, "/api/state", token, w, {})
        if cookie is not None:
            raise Fault(EXPIRED, 401)
    return account_reply(db, result), write, job


def deliver(store, identifier, path, token, job):
    # Authorization and the immutable batch ID have already passed the account ETag check.
    counts = neon.send(job)
    try:
        # Re-read so a concurrent sign-out, deletion or edit cannot be overwritten.
        encrypted, etag = store.read()
        if not encrypted or not etag:
            raise Fault(EXPIRED, 401)
        cloudstore.restore(identifier, encrypted, path)
        with transaction(path) as db:
            if access.identify(db, token) != job["user"]:
                raise Fault(EXPIRED, 401)
            member = access.authorize(db, job["user"], job["workspace"], "run")
            message = neon.complete(db, job, counts)
            db.execute("UPDATE account SET revision=?", (uid(),))
            result = service.state(db, job["user"], member, {"message": message})
            response = account_reply(db, result)
        store.write(cloudstore.seal(identifier, path), etag)
        return response
    except Fault as exc:
        if exc.status in (401, 403):
            raise
        raise Fault("Neon committed the batch. Reload and resend to recover the receipt safely.", 409) from None


def handle():
    if not os.environ.get("INTEROPX_ACCOUNT_KEY"):
        raise Fault(cloudstore.UNAVAILABLE, 503)
    auth = request.path in AUTH_PATHS
    entering = request.path in {"/api/login", "/api/register"}
    register = request.path == "/api/register"
    leaving = request.path == "/api/logout"
    deleting = request.path == "/api/delete-account"
    if auth:
        limit()
        if len(request.get_data()) > 4096:
            raise Fault("Invalid account request.")
    envelope = decode(request.get_data())
    if not isinstance(envelope, dict):
        raise Fault("Expected a JSON object.")
    if auth:
        password = envelope.get("password")
        if not isinstance(password, str) or not 12 <= len(password) <= 128:
            raise Fault("Use a password of 12 to 128 characters.")
    if entering:
        username = envelope.get("username")
        if not isinstance(username, str) or not re.fullmatch(r"[a-z0-9_-]{3,32}", username):
            raise Fault("Use 3–32 lowercase letters, numbers, underscores or hyphens.")
        identifier = cloudstore.name_for(username)
    else:
        identifier, token = session()
        if not identifier:
            if leaving:
                return signed_out()
            raise Fault(EXPIRED, 401)

    store = cloudstore.PrivateStore(identifier)
    body, etag = store.read()
    if register and body is not None:
        raise Fault("That username is unavailable.", 409)
    if not register and body is None:
        if leaving:
            return signed_out()
        if entering:
            password_check(password)
            raise Fault(BAD_LOGIN, 401)
        raise Fault(EXPIRED, 401)

    with tempfile.TemporaryDirectory() as root:
        path = Path(root) / "workspace.db"
        if body is not None:
            cloudstore.restore(identifier, body, path)
        migrate(path)
        job = None
        with transaction(path) as db:
            production.install(db)
            neon.install(db)
            if register:
                user = initialize(db, username, password)
            else:
                user, encoded = db.execute("SELECT owner,password_hash FROM account").fetchone()
                if not entering and access.identify(db, token) != user:
                    if leaving:
                        return signed_out()
                    raise Fault(EXPIRED, 401)
                if auth:
                    password_check(password, encoded)
            if deleting:
                if envelope.get("confirm") is not True:
                    raise Fault("Confirm permanent deletion.")
                store.delete(etag)
                return signed_out()
            if entering:
                token = new_session(db, user)
            if leaving:
                access.leave(db, token)
                response, write = signed_out(), True
            else:
                response, write, job = account_action(db, user, token, envelope)
        if write or entering:
            # No success response until the closed SQLite file is durably committed.
            store.write(cloudstore.seal(identifier, path), etag)
        if job:
            response = deliver(store, identifier, path, token, job)
    if entering:
        cookie = signer().sign((identifier + ":" + token).encode()).decode()
        response.set_cookie(COOKIE, cookie, max_age=TTL, path="/",
                            secure=True, httponly=True, samesite="Strict")
    return response
