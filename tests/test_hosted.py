"""Hosted demo regression checks using Flask's in-process HTTPS client."""
import base64
import importlib.util
import os
import secrets
import unittest
from unittest.mock import patch

ORIGIN = "https://localhost"


@unittest.skipUnless(importlib.util.find_spec("flask"), "Hosted tests require Flask")
class HostedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
        env = patch.dict(os.environ, INTEROPX_SNAPSHOT_KEY=key, INTEROPX_PASSWORD="",
                         INTEROPX_MAPPING_PROVIDER="local")
        env.start()
        cls.addClassCleanup(env.stop)
        from app import app
        cls.app = app

    def setUp(self):
        self.client = self.app.test_client()
        self.snapshot = ""
        self.workspace = None

    def post(self, action=None, *, status=200, client=None, origin=ORIGIN, snapshot=None, **fields):
        payload = dict(action=action, **fields) if action else {}
        result = (client or self.client).post(
            "/api/action" if action else "/api/state",
            base_url=ORIGIN,
            headers={"Origin": origin},
            query_string={"workspace": self.workspace} if self.workspace else {},
            json={"snapshot": self.snapshot if snapshot is None else snapshot, "data": payload},
        )
        self.assertEqual(result.status_code, status, action or "state")
        if status == 200:
            self.assertTrue(result.json["user"]["hosted"])
            self.snapshot = result.json["snapshot"]
            self.assertTrue(self.snapshot)
        return result

    def test_pages_and_health(self):
        for path in ("/", "/app/dashboard", "/api/health"):
            with self.subTest(path=path):
                reply = self.client.get(path, base_url=ORIGIN, headers={"Origin": ORIGIN})
                self.assertEqual(reply.status_code, 200)
                self.assertTrue(reply.data)
                reply.close()

    def test_approved_transfer_survives_refresh_and_workspace_switch(self):
        state = self.post().json
        retail, finance = state["workspaces"][:2]
        self.workspace = retail["id"]
        draft = self.post("generate", mappingVersion=state["mappingVersion"], reviewed=True).json
        aid = draft["adapters"][0]["id"]
        for action, expected in (("test", "validated"), ("request", "pending"),
                                 ("approve", "approved"), ("stage", "staged"), ("activate", "active")):
            current = self.post(action, id=aid).json["adapters"][0]
            self.assertEqual(current["status"], expected)
        summary = self.post("run", id=aid).json["executions"][0]
        self.assertEqual((summary["status"], summary["success"]), ("success", 6))
        self.workspace = finance["id"]
        self.assertEqual(self.post().json["executions"], [])
        self.workspace = retail["id"]
        self.assertEqual(self.post().json["executions"][0]["id"], summary["id"])
        duplicate = self.post("run", id=aid).json["executions"][0]
        self.assertEqual((duplicate["success"], duplicate["duplicates"]), (0, 6))

    def test_foreign_cookie_and_invalid_snapshot_require_reset(self):
        self.post()
        other = self.app.test_client()
        response = self.post(client=other, status=409)
        self.assertIs(response.json["reset"], True)
        midpoint = len(self.snapshot) // 2
        replacement = "A" if self.snapshot[midpoint] != "A" else "B"
        modified = self.snapshot[:midpoint] + replacement + self.snapshot[midpoint+1:]
        response = self.post(snapshot=modified, status=409)
        self.assertIs(response.json["reset"], True)

    def test_cross_origin_and_external_sources_denied(self):
        self.workspace = self.post().json["workspace"]["id"]
        self.post("generate", reviewed=True, mappingVersion=1, origin="https://example.org", status=403)
        for kind, data in (("rest", "https://example.invalid/customers"), ("postgres", "ORDERS")):
            self.post("connector", name="External", kind=kind, data=data, status=403)
        self.assertEqual(self.post().json["adapters"], [])

    def test_public_source_and_hybrid_recommendation(self):
        state = self.post().json
        self.workspace = state["workspace"]["id"]
        result = self.post("connector", kind="public_rest", name="Public orders",
                           endpoint="https://data.example.org/orders", data='[{"order_id":1}]').json
        source = result["connectors"][-1]
        self.assertFalse(source["writable"])
        self.post("testConnector", id=source["id"], data='[{"order_id":2}]')
        refreshed = self.post("discover", id=source["id"], data='[{"order_id":3}]').json
        self.assertEqual(refreshed["connectors"][-1]["records"], [{"order_id":3}])
        result = self.post("recommend", sourceId=state["sourceId"], targetId=state["targetId"],
                           semantic=[[90 if i == j else 0 for i in range(7)] for j in range(7)]).json
        self.assertEqual(len(result["mappings"]), 7)
        self.assertIn("AI similarity", result["mappings"][0]["reason"])

    def test_fixed_public_sample_does_not_forward_request_inputs(self):
        import app as hosted
        from unittest.mock import MagicMock
        connection = MagicMock()
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = (b'[{"epoch_no":9,"epoch_slot":1,"abs_slot":1,'
                                      b'"block_height":2,"block_time":3,"extra":1}]')
        with patch.object(hosted, "_sample_expiry", 0), patch.object(hosted, "_sample_rows", None), \
                patch.object(hosted.http.client, "HTTPSConnection", connection):
            for _ in range(2):
                r = self.client.get("/api/examples/network?url=https://example.org", base_url=ORIGIN)
                self.assertEqual(r.status_code, 200)
                self.assertNotIn("extra", r.json[0])
            connection.assert_called_once_with("api.koios.rest", timeout=6)
            connection.return_value.request.assert_called_once_with(
                "GET", "/api/v1/tip", headers={"Accept":"application/json"})
