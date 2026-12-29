"""Vercel entry point for guest demos and private saved accounts. Local installs use run.py."""
import base64
import hashlib
import http.client
import os
import re
import sqlite3
import tempfile
import threading
import time
import zlib
from pathlib import Path

from flask import Flask, Response, request, send_from_directory
from itsdangerous import BadSignature, TimestampSigner

from api import access, service
from api.imports import decode
from api.store import Fault, dump, migrate, transaction, uid

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024
WEB = Path(__file__).resolve().parent / "web"
COOKIE = "__Host-ix"
LIFETIME = 86400
MAX_SNAPSHOT = 900 * 1024
MAX_DATABASE = 6 * 1024 * 1024
FULL = "This demo is full. Sign out to start a new demo, or use a smaller sample."


@app.after_request
def protect(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
        "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.path in ("/app", "/app.html") or request.path.startswith("/app/"):
        response.headers["Content-Security-Policy"] += "; connect-src 'self' https:"
    if request.endpoint == "network_sample" and response.status_code == 200:
        response.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
        response.headers["Vercel-CDN-Cache-Control"] = "public, max-age=60"
    elif request.path.startswith("/api/") or response.status_code >= 400:
        response.headers["Cache-Control"] = "private, no-store"
    elif request.path.startswith("/models/potion-v1."):
        response.headers["Cache-Control"] = "public, max-age=2592000, immutable"
    else:
        response.headers["Cache-Control"] = "public, max-age=0, must-revalidate"
        response.headers["Vercel-CDN-Cache-Control"] = "public, max-age=86400"
    return response


@app.get("/")
@app.get("/<path:page>")
def site(page="index.html"):
    if page in ("app", "app.html") or page.startswith("app/"):
        html = (WEB / "app.html").read_text(encoding="utf-8")
        return html.replace("</head>", '<meta name="ix-hosted" content="true"></head>', 1)
    return send_from_directory(WEB, page)


@app.get("/api/health")
def health():
    return {"status": "ok"}


_sample_lock = threading.Lock()
_sample_expiry, _sample_rows = 0, None


@app.get("/api/examples/network")
def network_sample():
    """Fixed public PostgREST example. No caller controls the URL, headers or query."""
    global _sample_expiry, _sample_rows
    with _sample_lock:
        if time.monotonic() >= _sample_expiry:
            client = http.client.HTTPSConnection("api.koios.rest", timeout=6)
            try:
                client.request("GET", "/api/v1/tip", headers={"Accept": "application/json"})
                response = client.getresponse()
                if response.status != 200:
                    raise ValueError
                sample = decode(response.read(4097))
                if not isinstance(sample, list) or len(sample)!=1 or not isinstance(sample[0], dict):
                    raise ValueError
                row = {key: sample[0].get(key) for key in (
                    "epoch_no", "epoch_slot", "abs_slot", "block_height", "block_time")}
                if not all(type(value) is int and 0 <= value < 2**53 for value in row.values()):
                    raise ValueError
                _sample_rows = [row]
                _sample_expiry = time.monotonic() + 60
            except (OSError, ValueError, Fault, http.client.HTTPException):
                _sample_rows = None
                _sample_expiry = time.monotonic() + 15
            finally:
                client.close()
        if _sample_rows is None:
            return {"error": "The public Koios sample is temporarily unavailable."}, 503
        return app.json.response(_sample_rows)


class Expired(Exception):
    """This browser no longer has a matching session and snapshot."""


def signer(token):
    return TimestampSigner(os.environ["INTEROPX_SNAPSHOT_KEY"],
                           salt="interopx.demo.v1." + token, digest_method=hashlib.sha256)


def restore(path, snapshot, token):
    # Authenticate the complete server-created payload before decoding any SQLite bytes.
    if not re.fullmatch(r"[\w-]{43}", token, re.ASCII):
        raise Expired
    try:
        raw = signer(token).unsign(snapshot, max_age=LIFETIME)
    except BadSignature:
        raise Expired from None
    path.write_bytes(zlib.decompress(base64.urlsafe_b64decode(raw)))


def save(path, token):
    # The transaction and connection have closed, so SQLite has checkpointed its WAL.
    if path.stat().st_size > MAX_DATABASE:
        raise Fault(FULL, 413)
    data = base64.urlsafe_b64encode(zlib.compress(path.read_bytes(), level=3))
    signed = signer(token).sign(data)
    if len(signed) > MAX_SNAPSHOT:
        raise Fault(FULL, 413)
    return signed.decode("ascii")


def handle():
    if (request.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin")
            or request.origin and request.origin != "https://" + request.host):
        raise Fault("Cross-site request denied.", 403)
    if request.mimetype != "application/json":
        raise Fault("Use application/json.", 415)
    if (not os.environ.get("INTEROPX_SNAPSHOT_KEY") or os.environ.get("INTEROPX_PASSWORD")
            or os.environ.get("INTEROPX_MAPPING_PROVIDER", "local") != "local"):
        raise Fault("Service configuration unavailable.", 503)
    if ("__Host-ix-account" in request.cookies or
            request.path in {"/api/register", "/api/login", "/api/delete-account"}):
        from api import accounts
        return accounts.handle()
    if request.path == "/api/logout":
        response = app.json.response({})
        response.delete_cookie(COOKIE, path="/", secure=True, httponly=True, samesite="Strict")
        return response

    envelope = decode(request.get_data())
    if not isinstance(envelope, dict):
        raise Fault("Expected a JSON object.")
    if "accountRevision" in envelope:
        raise Fault("Sign in again to open your saved workspace.", 401)
    snapshot, data = envelope.get("snapshot", ""), envelope.get("data", {})
    if not isinstance(data, dict) or not isinstance(snapshot, str) or len(snapshot) > MAX_SNAPSHOT:
        raise Fault("Invalid demo request.")
    if data.get("action") == "connector" and data.get("kind") in ("rest", "postgres"):
        raise Fault("External connections are disabled in the hosted demo.", 403)

    token = request.cookies.get(COOKIE, "")
    workspace = request.args.get("workspace")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "demo.sqlite"
        if snapshot:
            restore(path, snapshot, token)
        elif request.path == "/api/state":
            workspace, token = None, ""
            migrate(path)
        else:
            raise Expired
        with transaction(path) as db:
            if snapshot and not access.identify(db, token):
                raise Expired
            result, cookie = service.request(db, request.path, token, workspace, data)
        result["user"]["hosted"] = True
        result["snapshot"] = save(path, cookie or token)

    body = dump(result).encode()
    if len(body) > 3_800_000:
        raise Fault(FULL, 413)
    response = Response(body, mimetype="application/json")
    if cookie:
        response.set_cookie(COOKIE, cookie, max_age=LIFETIME, path="/",
                            secure=True, httponly=True, samesite="Strict")
    return response


@app.post("/api/state")
@app.post("/api/action")
@app.post("/api/logout")
@app.post("/api/register")
@app.post("/api/login")
@app.post("/api/delete-account")
def demo():
    try:
        return handle()
    except Expired:
        return {"error": "This demo has expired. Open a new workspace.", "reset": True}, 409
    except Fault as exc:
        if exc.status == 401 and request.path in ("/api/state", "/api/action"):
            reply = app.json.response({"error": str(exc), "expired": True})
            reply.delete_cookie("__Host-ix-account", path="/", secure=True, httponly=True, samesite="Strict")
            return reply, 401
        return {"error": str(exc)}, exc.status
    except (ValueError, LookupError, TypeError, RecursionError, OverflowError, AttributeError):
        return {"error": "Invalid input. Check your record and field types."}, 400
    except sqlite3.IntegrityError:
        return {"error": "Conflict with existing data. Check the name and version."}, 409
    except sqlite3.Error as exc:
        reference = uid()
        print(reference, type(exc).__name__, flush=True)
        return {"error": "Workspace storage unavailable. Reference " + reference}, 500


@app.errorhandler(413)
def too_large(error):
    return {"error": "Use a smaller demo sample."}, 413
