import sqlite3
import os
from unittest.mock import patch
import tempfile
import unittest
from pathlib import Path

from api.store import migrate, now, transaction


def setup_store(test):
    environment = patch.dict(os.environ, INTEROPX_PASSWORD="", INTEROPX_MAPPING_PROVIDER="local")
    environment.start()
    test.addCleanup(environment.stop)
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    test.path = Path(tmp.name) / "db.sqlite"
    migrate(test.path)


class StoreTest(unittest.TestCase):
    setUp = setup_store

    def test_migration_and_transaction_rollback(self):
        migrate(self.path)
        with self.assertRaises(sqlite3.IntegrityError):
            with transaction(self.path) as db:
                db.execute("INSERT INTO users VALUES ('x','User',?)", [now()])
                db.execute("INSERT INTO memberships VALUES ('missing','x','Viewer')")
        with transaction(self.path, write=False) as db:
            self.assertFalse(db.execute("SELECT 1 FROM users").fetchone())
            self.assertFalse(db.execute("PRAGMA foreign_key_check").fetchall())
