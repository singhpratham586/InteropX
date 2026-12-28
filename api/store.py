"""Versioned SQLite schema and request transactions."""
import contextlib
import json
import secrets
import sqlite3
from datetime import UTC, datetime
from pathlib import Path


def uid():
    return secrets.token_hex(16)


def now():
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def dump(value):
    return json.dumps(value, allow_nan=False, ensure_ascii=False, separators=(",", ":"))


@contextlib.contextmanager
def transaction(path, *, write=True):
    with contextlib.closing(sqlite3.connect(path, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db


def migrate(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        current = db.execute("PRAGMA user_version").fetchone()[0]
        for script in sorted(Path(__file__).with_name("migrations").glob("*.sql")):
            if int(script.stem) > current:
                db.executescript(script.read_text(encoding="utf-8"))


class Fault(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status
