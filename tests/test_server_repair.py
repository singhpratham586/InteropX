import unittest

from api import service
from api.runtime import executions
from api.store import Fault, transaction
from test_server_runtime import deploy
from test_server_store import StoreTest as _Store


class RepairTest(unittest.TestCase):
    setUp = _Store.setUp

    def test_breaking_rename_and_verified_repair(self):
        with transaction(self.path) as db:
            state, token = service.request(db, "/api/state", "", None, {})
            user, w = service.access.identify(db, token), state["workspace"]["id"]
            old = deploy(db, user, w)

            def do(op, aid=old):
                return service.request(db, "/api/action", token, w, dict(action=op,id=aid))[0]

            do("run")
            change = do("simulateDrift")["drift"][0]
            self.assertEqual(change["to"], "client_identifier")
            self.assertEqual(change["affected"][0]["target"], "clientId")
            self.assertEqual(do("run")["executions"][0]["status"], "failed")
            with self.assertRaises(Fault):
                do("generate")
            self.assertTrue(do("proposeRepair")["repair"]["tests"]["passed"])
            revised = do("applyRepair")
            self.assertEqual(revised["adapters"][0]["status"], "active")
            self.assertEqual(revised["mappings"][0]["source"], "client_identifier")
            new = deploy(db, user, w)
            self.assertNotEqual(old, new)
            self.assertEqual(do("run", new)["executions"][0]["duplicates"], 6)
            self.assertEqual(len(executions(db, w)), 3)
