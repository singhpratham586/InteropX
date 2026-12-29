"""Hosted publication checks using the real account workflow and mock storage and Neon."""
import json
import os
import unittest
from unittest.mock import patch

import test_accounts as support
from api.store import Fault

DSN = "postgresql://interopx_writer:test@ep-test-pooler.us-east-1.aws.neon.tech/interopx?sslmode=verify-full"


@unittest.skipUnless(support.AVAILABLE, "Hosted accounts require Flask, cryptography and argon2")
class NeonTests(unittest.TestCase):
    account = support.AccountTests.account
    act = support.AccountTests.act

    def setUp(self):
        self.enterContext(patch.dict(os.environ, INTEROPX_NEON_DSN=DSN))
        self.enterContext(patch("socket.create_connection", side_effect=AssertionError("Unexpected network")))
        support.AccountTests.setUp(self)  # Fresh fake store, account rate counters and HTTPS client.
        self.send = self.enterContext(patch("api.neon.send", return_value={"inserted": 6, "duplicates": 0}))

    def post(self, *args, **kwargs):
        result = support.AccountTests.post(self, *args, **kwargs)
        serialized = json.dumps(result)
        self.assertNotIn(DSN, serialized)
        self.assertNotIn("interopx_writer:test", serialized)
        return result

    def draft(self):
        initial = self.account(self.post("register", self.login))
        config = initial["neon"]
        self.assertTrue(config["enabled"])
        for key in ("destinationId", "project", "table"):
            self.assertTrue(config[key])
        state = self.act(initial, "generate", mappingVersion=initial["mappingVersion"], reviewed=True)
        adapter = state["adapters"][0]
        spec = adapter["spec"]
        fields = dict(id=adapter["id"], confirm=True, destinationId=config["destinationId"],
                      sourceVersion=spec["sourceVersion"], targetVersion=spec["targetVersion"])
        return state, fields

    def activate(self, state, fields):
        for action in ("test", "request", "approve", "stage", "activate"):
            state = self.act(state, action, id=fields["id"])
        return state

    def attempt(self, state, fields, statuses=(400, 403, 409)):
        return self.post("action", {"accountRevision": state["accountRevision"],
                                    "data": dict(action="publishNeon", **fields)},
                         workspace=state["workspace"]["id"], statuses=statuses)

    def test_remote_publication_has_an_independent_persisted_receipt(self):
        draft, fields = self.draft()
        active = self.activate(draft, fields)
        self.send.assert_not_called()
        stored = support.MemoryStore.blobs
        identifier = next(iter(stored))
        original_etag = stored[identifier][1]
        dispatched = []

        def remote(*args, **kwargs):
            # Observe the committed account revision at the exact moment of dispatch.
            dispatched.append(stored[identifier][1])
            return self.send.return_value

        self.send.side_effect = remote
        result = self.act(active, "publishNeon", **fields)
        self.send.assert_called_once()
        self.assertNotEqual(dispatched[0], original_etag)
        self.assertEqual(result["production"]["total"], 0)
        self.assertEqual(result["executions"], active["executions"])
        receipt, = result["neon"]["receipts"]
        self.assertTrue(receipt["created"] and receipt["batchId"])
        self.assertEqual(receipt["adapterId"], fields["id"])
        self.assertEqual((receipt["inserted"], receipt["duplicates"]), (6, 0))
        persisted = self.account(self.post("state"))
        self.assertEqual(persisted["neon"]["receipts"], [receipt])
        simulated = self.act(persisted, "run", id=fields["id"])
        self.assertEqual(simulated["executions"][0]["success"], 6)
        private = self.act(simulated, "publish", **{k: v for k, v in fields.items() if k != "destinationId"})
        self.assertEqual(private["production"]["total"], 6)
        self.assertEqual(private["neon"]["receipts"], [receipt])
        self.send.assert_called_once()

    def test_missing_configuration_disables_destination(self):
        draft, fields = self.draft()
        active = self.activate(draft, fields)
        with patch.dict(os.environ):
            os.environ.pop("INTEROPX_NEON_DSN")
            self.assertFalse(self.account(self.post("state"))["neon"]["enabled"])
            self.attempt(active, fields, statuses=(400, 403, 409, 503))
        self.send.assert_not_called()

    def test_approval_revision_destination_confirmation_and_guest_guards(self):
        draft, fields = self.draft()
        self.attempt(draft, fields)
        active = self.activate(draft, fields)
        self.attempt(draft, fields, statuses=(409,))
        self.attempt(active, dict(fields, destinationId="different-destination"))
        self.attempt(active, dict(fields, confirm=False))
        guest = self.app.test_client()
        state = self.post("state", {"snapshot": "", "data": {}}, client=guest)
        self.post("action", {"snapshot": state["snapshot"], "data": dict(action="publishNeon", **fields)},
                  client=guest, workspace=state["workspace"]["id"], statuses=(401, 403))
        self.assertEqual(self.account(self.post("state"))["neon"]["receipts"], [])
        self.send.assert_not_called()

    def test_failed_outbox_write_cannot_dispatch(self):
        draft, fields = self.draft()
        active = self.activate(draft, fields)
        with patch.object(support.MemoryStore, "write", side_effect=Fault("conflict", 409)) as write:
            self.attempt(active, fields, statuses=(409,))
            write.assert_called_once()
        self.send.assert_not_called()
        unchanged = self.account(self.post("state"))
        self.assertEqual(unchanged["accountRevision"], active["accountRevision"])
        self.assertEqual(unchanged["neon"]["receipts"], [])

    def test_recover_uncertain_result_and_skip_confirmed_replay(self):
        draft, fields = self.draft()
        active = self.activate(draft, fields)
        self.send.side_effect = [Fault("uncertain commit", 409), {"inserted": 6, "duplicates": 0}]
        self.attempt(active, fields, statuses=(409,))
        refreshed = self.account(self.post("state"))
        self.assertEqual(refreshed["neon"]["receipts"], [])
        self.assertNotEqual(refreshed["accountRevision"], active["accountRevision"])
        result = self.act(refreshed, "publishNeon", **fields)
        first, retry = [call.args[0] for call in self.send.call_args_list]
        self.assertEqual(first["batch"], retry["batch"])
        self.assertEqual(first["payload"], retry["payload"])
        repeat = self.act(result, "publishNeon", **fields)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(len(repeat["neon"]["receipts"]), 1)
        self.assertEqual(repeat["neon"]["receipts"][0]["inserted"], 6)
