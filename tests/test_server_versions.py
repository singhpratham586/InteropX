import sqlite3
import unittest
from unittest.mock import patch

from api import engine
from api.access import enter
from api.catalog import workspace
from api.store import Fault, transaction
from api.versions import list_adapters, map_action
from test_server_store import setup_store


def sample_rules(a, b):
    ops = ["string", "copy", "copy", "date", "minorToMajor", "normalize", "upper"]
    return [dict(source=x["name"], target=y["name"], op=o, params={}) for x, y, o in zip(a, b, ops)]


class VersionsTest(unittest.TestCase):
    setUp = setup_store

    def test_adapter_immutable(self):
        with transaction(self.path) as db, patch.object(engine, "recommend", sample_rules, create=True):
            user, _ = enter(db)
            w = workspace(db, user, "Retail", "retail")
            with self.assertRaises(Fault):
                map_action(db, user, w, {"action":"saveMapping", "mappings":[]})
            map_action(db, user, w, {"action":"generate", "mappings":[], "reviewed":True, "mappingVersion":1})
            draft = list_adapters(db, w)[0]
            self.assertEqual(draft["status"], "draft")
            self.assertEqual(len(draft["spec"]["mappings"]), 7)
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE adapters SET spec='{}'")
