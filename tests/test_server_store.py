import sqlite3
import tempfile
import unittest
from pathlib import Path

from api.store import migrate, now, transaction


class StoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "db.sqlite"
        migrate(self.path)

    def test_migration_and_transaction_rollback(self):
        migrate(self.path)
        with self.assertRaises(sqlite3.IntegrityError):
            with transaction(self.path) as db:
                db.execute("INSERT INTO users VALUES ('x','User',?)", [now()])
                db.execute("INSERT INTO memberships VALUES ('missing','x','Viewer')")
        with transaction(self.path, write=False) as db:
            self.assertFalse(db.execute("SELECT 1 FROM users").fetchone())
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
