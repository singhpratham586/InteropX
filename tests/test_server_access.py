import os
import unittest
from unittest.mock import patch

from api.access import authorize, enter, identify, leave
from api.store import Fault, now, transaction
from test_server_store import StoreTest as _Store


class AccessTests(unittest.TestCase):
    setUp = _Store.setUp

    @patch.dict(os.environ, INTEROPX_PASSWORD="")
    def test_private_sessions_and_workspace_permissions(self):
        with transaction(self.path) as db:
            a, token = enter(db)
            b, _ = enter(db)
            self.assertNotEqual(a, b)
            self.assertEqual(identify(db, token), a)
            db.execute("INSERT INTO workspaces VALUES ('w','Store','retail',?)", [now()])
            for role, action in [("Viewer", "run"), ("Auditor", "benchmark"),
                                 ("Approver", "run"), ("Integration Engineer", "approve"),
                                 ("Operator", "saveMapping")]:
                db.execute("INSERT OR REPLACE INTO memberships VALUES ('w',?,?)", (a, role))
                with self.assertRaises(Fault):
                    authorize(db, a, "w", action)
            authorize(db, a, "w", "activate")
            with self.assertRaises(Fault):
                authorize(db, b, "w")
            leave(db, token)
            self.assertIsNone(identify(db, token))

    def test_password_mode(self):
        import secrets
        with patch.dict(os.environ, INTEROPX_PASSWORD=secrets.token_urlsafe(24)), transaction(self.path) as db:
            with self.assertRaises(Fault):
                enter(db, {"username": "admin", "password": "wrong"})
            user, token = enter(db, {"username": "admin", "password": os.environ["INTEROPX_PASSWORD"]})
            self.assertEqual(identify(db, token), user)
            db.execute("UPDATE sessions SET expires=0")
            self.assertIsNone(identify(db, token))
