import sqlite3
import unittest
from unittest.mock import patch

from api import engine
from api.access import enter
from api.catalog import connectors, history, revise, workspace
from api.store import transaction
from test_server_store import StoreTest as _Store


class CatalogTests(unittest.TestCase):
    setUp = _Store.setUp

    def test_distinct_profiles_and_foreign_key_enforcement(self):
        with transaction(self.path) as db, patch.object(engine, "recommend", return_value=[], create=True):
            user, _ = enter(db)
            w = workspace(db, user, "Red", "retail")
            f = workspace(db, user, "Black", "finance")
            a, b = connectors(db, w)[:2]
            c = connectors(db, f)[0]
            self.assertTrue(b["writable"])
            self.assertEqual(c["fields"][0]["name"], "transaction_id")
            self.assertEqual(a["fields"][0]["name"], "customer_id")
            self.assertEqual(history(db, w)[0]["sourceId"], a["id"])
            with self.assertRaises(sqlite3.IntegrityError):
                revise(db, w, c, b, [])
