"""InteropX local single-origin server, Python 3.11+."""
import argparse
import collections
import mimetypes
import os
import re
import sqlite3
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from api import service
from api.imports import MAX_BYTES, decode
from api.store import Fault, dump, migrate, transaction, uid

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
WINDOW = collections.defaultdict(collections.deque)
LOCK = threading.Lock()


def limit(address, login):
    with LOCK:
        times = WINDOW[address, login]
        t = time.monotonic()
        while times and t - times[0] > 60:
            times.popleft()
        if len(times) >= (15 if login else 300):
            raise Fault("Rate limit reached. Try again in one minute.", 429)
        times.append(t)


class Handler(BaseHTTPRequestHandler):
    server_version = "InteropX"
    sys_version = ""
    timeout = 12

    def log_message(self, *args):
        pass  # No paths, headers, payloads or query strings.

    def send(self, status, body, mime="application/json", cookie=None):
        if mime == "application/json":
            body = dump(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store" if mime == "application/json" else "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Request-ID", self.correlation)
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data: blob:; object-src 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'self'")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie is not None:
            self.send_header("Set-Cookie", f"ix={cookie}; HttpOnly; SameSite=Strict; Path=/api; "
                             f"Max-Age={86400 if cookie else 0}")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def route(self):
        host = self.headers.get("Host", "")
        if not re.fullmatch(r"(127\.0\.0\.1|localhost|\[::1\])(:[0-9]{1,5})?", host):
            raise Fault("Loopback hosts only.", 403)
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        if (parsed.netloc or parsed.scheme or not re.fullmatch(r"/[A-Za-z0-9_./-]*", path)
                or any(part.startswith(".") for part in path.split("/"))):
            raise Fault("Page missing.", 404)
        post = self.command == "POST"
        if not post and not path.startswith("/api/"):
            page = "app.html" if path == "/app" or path.startswith("/app/") else path.lstrip("/") or "index.html"
            file = (WEB / page).resolve()
            if not file.is_relative_to(WEB) or not file.is_file():
                raise Fault("Page missing.", 404)
            mime = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}.get(
                file.suffix, mimetypes.guess_type(file.name)[0] or "application/octet-stream")
            self.send(200, file.read_bytes(), mime + ("; charset=utf-8" if mime.startswith("text/") else ""))
            return
        if self.headers.get("Origin", "http://" + host) != "http://" + host:
            raise Fault("Cross-origin request denied.", 403)
        if self.headers.get("Sec-Fetch-Site", "none") not in ("none", "same-origin"):
            raise Fault("Cross-site request denied.", 403)
        if not post and path == "/api/health":
            return self.send(200, {"status": "ok"})
        if path not in (("/api/action", "/api/login", "/api/logout") if post else ("/api/state",)):
            raise Fault("Unknown API route.", 404)
        limit(self.client_address[0], path == "/api/login")
        data = {}
        if post:
            if self.headers.get_content_type() != "application/json":
                raise Fault("Use application/json.", 415)
            if "Transfer-Encoding" in self.headers or len(self.headers.get_all("Content-Length", [])) != 1:
                raise Fault("Use one Content-Length header.")
            size = int(self.headers["Content-Length"])
            if not 0 <= size <= MAX_BYTES * 2:
                raise Fault("Request exceeds configured limit.", 413)
            data = decode(self.rfile.read(size))
            if not isinstance(data, dict):
                raise Fault("Expected a JSON object.")
        cookies = SimpleCookie(self.headers.get("Cookie", ""))
        token = cookies["ix"].value if "ix" in cookies else ""
        w = parse_qs(parsed.query).get("workspace", [None])[0]
        # Existing sessions poll via a read transaction while an operator is writing.
        if token and path == "/api/state":
            with transaction(self.server.path, write=False) as db:
                user = service.access.identify(db, token)
                if user:
                    member = service.access.authorize(db, user, w)
                    result = service.state(db, user, member, {})
            if user:
                return self.send(200, result)
        with transaction(self.server.path) as db:
            result, cookie = service.request(db, path, token, w, data)
        self.send(200, result, cookie=cookie)

    def do_GET(self):
        self.correlation = uid()
        try:
            self.route()
        except Fault as exc:
            self.send(exc.status, {"error": str(exc)})
        except (ValueError, LookupError, TypeError, RecursionError, OverflowError):
            self.send(400, {"error": "Invalid input or mapping. Check the record and transformation types."})
        except sqlite3.IntegrityError:
            self.send(409, {"error": "Conflict with existing data. Check the name and version."})
        except (ConnectionError, TimeoutError):
            self.close_connection = True
        except Exception as exc:
            print(self.correlation, type(exc).__name__, flush=True)
            self.send(500, {"error": "Unexpected server error. Reference " + self.correlation})

    do_HEAD = do_POST = do_GET


def server(path, port=8765, host="127.0.0.1"):
    migrate(path)
    service.runtime.resume(path)
    app = ThreadingHTTPServer((host, port), Handler)
    app.path = path
    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8765")))
    parser.add_argument("--open", action="store_true", help="Open the local site in your default browser")
    parser.add_argument("--db", default=os.getenv("INTEROPX_DB", ROOT / "var/interopx.sqlite3"))
    args = parser.parse_args()
    with server(args.db, args.port, args.host) as app:
        url = f"http://127.0.0.1:{app.server_port}/"
        print(f"InteropX ready at {url}", flush=True)
        print("Keep this window open while using the workspace. Press Ctrl+C to stop.", flush=True)
        if args.open:
            import webbrowser
            threading.Timer(0.25, webbrowser.open, args=(url,)).start()
        try:
            app.serve_forever()
        except KeyboardInterrupt:
            pass
