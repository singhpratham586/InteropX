"""Exercise the account API in process. Only the encrypted blob transport is replaced."""
from collections import defaultdict, deque
import importlib.util
import os
import secrets
import unittest
from unittest.mock import patch

from api.store import Fault

AVAILABLE = all(importlib.util.find_spec(name) for name in ("flask", "cryptography", "argon2"))
ORIGIN = "https://localhost"
PASSWORD = "some-example-passphrase"


class MemoryStore:
    blobs = {}

    def __init__(self, identifier):
        self.identifier = identifier

    def read(self):
        return self.blobs.get(self.identifier, (None, None))

    def write(self, encrypted, etag):
        if self.read()[1] != etag:
            raise Fault("conflict", 409)
        self.blobs[self.identifier] = (encrypted, secrets.token_hex(16))

    def delete(self, etag):
        if not etag or self.read()[1] != etag:
            raise Fault("conflict", 409)
        del self.blobs[self.identifier]


@unittest.skipUnless(AVAILABLE, "Hosted accounts require Flask, cryptography and argon2")
class AccountTests(unittest.TestCase):
    def setUp(self):
        from cryptography.fernet import Fernet

        self.enterContext(patch.dict(os.environ, INTEROPX_ACCOUNT_KEY=Fernet.generate_key().decode(),
                                     BLOB_READ_WRITE_TOKEN="vercel_blob_rw_TESTSTORE_fake",
                                     INTEROPX_SNAPSHOT_KEY=secrets.token_urlsafe(32),
                                     INTEROPX_PASSWORD="", INTEROPX_MAPPING_PROVIDER="local"))
        self.enterContext(patch.object(MemoryStore, "blobs", {}))
        self.enterContext(patch("api.cloudstore.PrivateStore", MemoryStore))
        self.enterContext(patch("http.client.HTTPSConnection", side_effect=AssertionError("Unexpected HTTP call")))
        from api import accounts
        self.enterContext(patch.object(accounts, "WINDOWS", defaultdict(deque)))
        from app import app
        self.app = app
        self.client = app.test_client()
        self.login = {"username": "tester", "password": PASSWORD}

    def post(self, route, payload=None, *, client=None, workspace=None, statuses=(200,)):
        response = (client or self.client).post(
            "/api/" + route, base_url=ORIGIN, headers={"Origin": ORIGIN}, json=payload or {},
            query_string={"workspace": workspace} if workspace else {})
        self.assertIn(response.status_code, statuses, route)
        self.assertNotIn(PASSWORD.encode(), response.data)
        self.assertNotIn(os.environ["BLOB_READ_WRITE_TOKEN"].encode(), response.data)
        self.assertNotIn(os.environ["INTEROPX_ACCOUNT_KEY"].encode(), response.data)
        return response.get_json()

    def account(self, result):
        self.assertIs(result["user"]["account"], True)
        self.assertNotIn("snapshot", result)
        self.assertIsInstance(result["accountRevision"], str)
        self.assertTrue(result["accountRevision"])
        return result

    def act(self, state, op, **params):
        result = self.post("action", {"accountRevision": state["accountRevision"],
                                      "data": dict(action=op, **params)}, workspace=state["workspace"]["id"])
        return self.account(result)

    def test_publish_survives_logout_and_login_with_encrypted_storage(self):
        initial = self.account(self.post("register", self.login))
        state = self.act(initial, "generate", mappingVersion=initial["mappingVersion"], reviewed=True)
        adapter = state["adapters"][0]
        aid, spec = adapter["id"], adapter["spec"]
        for action in ("test", "request", "approve", "stage", "activate"):
            state = self.act(state, action, id=aid)
        state = self.act(state, "publish", id=aid, confirm=True, sourceVersion=spec["sourceVersion"],
                         targetVersion=spec["targetVersion"])
        self.assertEqual(state["production"]["total"], 6)
        self.assertEqual(state["production"]["records"][-1]["record"]["clientId"], "1024")
        self.assertEqual(len(MemoryStore.blobs), 1)
        encrypted, etag = next(iter(MemoryStore.blobs.values()))
        self.assertIsInstance(encrypted, bytes)
        self.assertTrue(encrypted and etag)
        for text in (b"SQLite format 3", b"Ava Chen", b"production_records", PASSWORD.encode()):
            self.assertNotIn(text, encrypted)
        self.post("logout")
        self.post("state", {"accountRevision": state["accountRevision"]}, statuses=(401,))
        self.post("login", dict(self.login, password="incorrect-passphrase"), statuses=(401, 403))
        restored = self.account(self.post("login", self.login))
        self.assertEqual(restored["workspace"]["id"], initial["workspace"]["id"])
        self.assertEqual(restored["production"], state["production"])
        self.assertEqual(self.account(self.post("state"))["production"], state["production"])
        again = self.act(restored, "publish", id=aid, confirm=True, sourceVersion=spec["sourceVersion"],
                         targetVersion=spec["targetVersion"])
        self.assertEqual(again["production"], state["production"])

    def test_duplicate_registration_and_deletion_require_owner_authentication(self):
        self.account(self.post("register", self.login))
        other = self.app.test_client()
        self.post("register", self.login, client=other, statuses=(409,))
        self.assertEqual(len(MemoryStore.blobs), 1)
        payload = {"password": PASSWORD, "confirm": True}
        self.post("delete-account", payload, client=other, statuses=(401, 403))
        self.post("delete-account", dict(payload, password="incorrect-passphrase"), statuses=(401, 403))
        self.post("delete-account", dict(payload, confirm=False), statuses=(400, 403))
        self.assertEqual(len(MemoryStore.blobs), 1)
        self.post("delete-account", payload)
        self.assertFalse(MemoryStore.blobs)
        self.post("login", self.login, statuses=(401, 403, 404))

    def test_stale_revision_and_workspace_isolation(self):
        old = self.account(self.post("register", self.login))
        first = self.act(old, "generate", mappingVersion=old["mappingVersion"], reviewed=True)
        self.assertNotEqual(old["accountRevision"], first["accountRevision"])
        action = {"action": "generate", "mappingVersion": old["mappingVersion"], "reviewed": True}
        workspace = old["workspace"]["id"]
        self.post("action", {"accountRevision": old["accountRevision"], "data": action},
                  workspace=workspace, statuses=(409,))
        second_client = self.app.test_client()
        second = self.account(self.post("register", dict(self.login, username="seconduser"), client=second_client))
        self.assertNotIn(workspace, [w["id"] for w in second["workspaces"]])
        self.post("action", {"accountRevision": second["accountRevision"], "data": action},
                  client=second_client, workspace=workspace, statuses=(403, 404))
        self.assertEqual(self.account(self.post("state", client=second_client))["adapters"], [])
        self.assertEqual(self.account(self.post("state"))["adapters"], first["adapters"])

    def test_guest_cannot_publish_or_replace_account_with_snapshot(self):
        guest = self.app.test_client()
        demo = self.post("state", {"snapshot": "", "data": {}}, client=guest)
        self.assertFalse(demo["user"].get("account"))
        self.assertNotIn("accountRevision", demo)
        self.assertNotIn("production", demo)
        publish = dict(action="publish", id="guest", confirm=True, sourceVersion=1, targetVersion=1)
        self.post("action", {"snapshot": demo["snapshot"], "data": publish}, client=guest,
                  workspace=demo["workspace"]["id"], statuses=(401, 403))
        self.assertFalse(MemoryStore.blobs)
        owner = self.account(self.post("register", self.login))
        # A signed guest snapshot can neither replace nor select an account database.
        result = self.post("state", {"snapshot": demo["snapshot"], "data": {}},
                           statuses=(200, 400, 403, 409))
        if "workspace" in result:
            self.assertEqual(self.account(result)["workspace"]["id"], owner["workspace"]["id"])
        action = {"action": "generate", "mappingVersion": owner["mappingVersion"], "reviewed": True}
        self.post("action", {"accountRevision": owner["accountRevision"], "snapshot": demo["snapshot"],
                             "data": action}, workspace=owner["workspace"]["id"], statuses=(409,))
        after = self.account(self.post("state"))
        self.assertEqual(after["workspace"]["id"], owner["workspace"]["id"])
        self.assertEqual(after["accountRevision"], owner["accountRevision"])
        self.assertEqual(after["adapters"], [])
