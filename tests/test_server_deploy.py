import unittest
from unittest.mock import patch

from api import engine
from api.access import enter
from api.catalog import workspace
from api.service import action
from api.store import Fault, transaction
from api.versions import list_adapters
from test_server_store import setup_store


class ReleaseTests(unittest.TestCase):
    setUp = setup_store

    def test_deployment_guards(self):
        with transaction(self.path) as db, patch.object(engine, "sandbox", return_value={"passed":True}, create=True):
            user, _ = enter(db)
            w = workspace(db, user, "Retail", "retail")

            def do(op, **extra):
                action(db, user, w, dict(action=op, id=aid, **extra))

            aid = None
            for payload in ({}, {"mappingVersion": 1}, {"reviewed": True},
                            {"mappingVersion": True, "reviewed": True},
                            {"mappingVersion": 1, "reviewed": False}):
                with self.assertRaises(Fault):
                    do("generate", **payload)
            self.assertEqual(list_adapters(db, w), [])
            with self.assertRaises(Fault):
                do("generate", reviewed=True, mappingVersion=42)
            do("generate", mappingVersion=1, reviewed=True)
            aid = list_adapters(db, w)[0]["id"]
            with self.assertRaises(Fault):
                do("test", records=[{"password":"sensitive"}])
            do("test", records=[{}])
            for op in ["activate", "request", "stage", "approve", "rollback"]:
                with self.assertRaises(Fault):
                    do(op)
            do("test")
            do("request")
            do("reject")
            with self.assertRaises(Fault):
                do("approve")
            for _ in range(2):
                do("generate", mappingVersion=1, reviewed=True)
                aid = list_adapters(db, w)[0]["id"]
                for op in ["test", "request", "approve", "test", "stage", "activate", "test", "suspend", "activate"]:
                    do(op)
            aid = list_adapters(db, w)[1]["id"]
            do("rollback")
            do("suspend")
            do("saveMapping")
            with self.assertRaises(Fault):
                do("activate")
            self.assertEqual([a["status"] for a in list_adapters(db, w)], ["superseded","suspended","rejected"])
            do("generate", mappingVersion=2, reviewed=True)
            aid = list_adapters(db, w)[0]["id"]
            for op in ["test", "request", "approve", "stage", "saveMapping"]:
                do(op)
            with self.assertRaises(Fault):
                do("activate")
