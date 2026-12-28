import os
import secrets
import unittest
from unittest.mock import patch

from api import access, members, service
from api.store import Fault, transaction
from test_server_store import setup_store


class MemberTests(unittest.TestCase):
    setUp = setup_store

    def test_separate_actors_and_revocation(self):
        names = {"admin": "Administrator", "dev": "Integration Engineer", "ops": "Operator", "sam": "Approver"}
        creds = {name: dict(username=name, password=secrets.token_urlsafe(24)) for name in names}
        env = {"INTEROPX_PASSWORD" + ("" if name == "admin" else "_" + name.upper()): row["password"]
               for name, row in creds.items()}
        with patch.dict(os.environ, env), transaction(self.path) as db:
            def login(name):
                return service.request(db, "/api/login", "", None, creds[name])

            admin, _ = login("admin")
            w, other = [ws["id"] for ws in admin["workspaces"]]
            tokens = {}
            for name, role in list(names.items())[1:]:
                with self.assertRaises(Fault):
                    login(name)
                members.change(db, name, w, role)
                data, tokens[name] = login(name)
                self.assertFalse(data["user"]["demo"])
                self.assertEqual(data["user"]["role"], role)
                self.assertEqual(len(data["workspaces"]), 1)
                with self.assertRaises(Fault):
                    service.request(db, "/api/state", tokens[name], other, {})

            def act(name, action, **data):
                return service.request(db, "/api/action", tokens[name], w, dict(action=action, **data))[0]

            aid = act("dev", "generate", mappingVersion=1, reviewed=True)["adapters"][0]["id"]
            act("dev", "test", id=aid)
            act("dev", "request", id=aid)
            with self.assertRaises(Fault):
                act("dev", "approve", id=aid)
            act("sam", "approve", id=aid)
            act("ops", "stage", id=aid)
            act("ops", "activate", id=aid)
            self.assertEqual(act("ops", "run", id=aid)["executions"][0]["success"], 6)
            members.change(db, "dev", w, "Viewer")
            self.assertIsNone(access.identify(db, tokens["dev"]))
            members.change(db, "sam", w)
            with self.assertRaises(Fault):
                login("sam")
            with self.assertRaises(Fault):
                members.change(db, "sam", w, "Administrator")
            with patch.dict(os.environ, INTEROPX_PASSWORD=""):
                self.assertIsNone(access.identify(db, tokens["ops"]))
                with self.assertRaises(Fault):
                    members.change(db, "ops", w)
