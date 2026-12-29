"""Public HTTP sources accept validated browser samples without server networking."""
import json
import unittest
from unittest.mock import patch

from api import catalog, connectors, imports
from api.service import request
from api.store import Fault, transaction
from test_server_store import setup_store


class PublicSourceTests(unittest.TestCase):
    setUp = setup_store

    def test_endpoint_validation(self):
        valid = "https://db-main.example.org/rest/v1/customers_2025.json"
        self.assertEqual(connectors.public_endpoint(valid), valid)
        for value in [
            None, 123, "", "http://api.example.org/v1", "postgresql://user@db.example.org/db",
            "https://user:pass@api.example.org/list", "https://api.example.org:443/list",
            "https://api.example.org/a?key=1", "https://api.example.org/#",
            "https://localhost/db", "https://svc.localhost/", "https://dev.local/data",
            "https://service.internal", "https://192.0.2.1/data", "https://[::1]/",
            "https://api.123", "https://.example.org", "https://x..org",
            "https://db-.org", "https://-db.org/", "https://" + "x"*64 + ".org/",
            "https://api.example.org/./list", "https://api.example.org/v1/../data",
            "https://api.example.org/%2e%2e/v1", "https://api.example.org/" + "x"*500,
        ]:
            with self.subTest(value=value), self.assertRaises(Fault):
                connectors.public_endpoint(value)

    @patch("api.external.rest", side_effect=AssertionError("No remote REST reads"))
    @patch("api.external.postgres", side_effect=AssertionError("No SQL reads"))
    @patch("socket.getaddrinfo", side_effect=AssertionError("No DNS lookups"))
    def test_browser_sample_lifecycle(self, *unused):
        with transaction(self.path) as db:
            state, session = request(db, "/api/state", "", None, {})
            w = state["workspace"]["id"]

            def send(op, **data):
                return request(db, "/api/action", session, w, dict(action=op, **data))[0]

            for kind in ("public_rest", "postgrest"):
                endpoint = "https://db.example.org/v1/" + kind
                item = send("connector", kind=kind, name=kind, endpoint=endpoint,
                            data='[{"id":1}]')["connectors"][-1]
                self.assertFalse(item["simulated"])
                self.assertFalse(item["writable"])
                self.assertEqual(item["endpoint"], endpoint)
                cid = item["id"]
                for op in ("testConnector", "discover"):
                    with self.assertRaises(Fault):
                        send(op, id=cid)
                    with self.assertRaises(Fault):
                        send(op, id=cid, data="[]")
                fresh = '{"id":2,"name":"Ava"}'
                checked = send("testConnector", id=cid, data=fresh)["connectors"][-1]
                self.assertEqual(checked["records"], [{"id":1}])
                self.assertEqual(checked["version"], 1)
                changed = send("discover", id=cid, data=fresh)["connectors"][-1]
                self.assertEqual(changed["records"], [json.loads(fresh)])
                self.assertEqual(changed["version"], 2)
                self.assertEqual(changed["endpoint"], endpoint)
                self.assertEqual(len(changed["history"]), 2)
                self.assertEqual(db.execute("SELECT count(*) FROM drift WHERE connector=?", (cid,)).fetchone()[0], 1)
                send("toggleConnector", id=cid)
                with self.assertRaises(Fault):
                    send("discover", id=cid, data=fresh)

            for kind in ("rest", "postgres"):
                with self.assertRaises(Fault) as denied:
                    send("connector", name=kind, kind=kind, data="ignored")
                self.assertEqual(denied.exception.status, 403)
                catalog.add(db, w, kind, kind, [{"id":1}], reference="private-reference")
            items = catalog.connectors(db, w)
            self.assertNotIn("private-reference", json.dumps(items))
            for item in items:
                self.assertNotIn("source_ref", item)
                self.assertEqual("endpoint" in item, item["kind"] in connectors.PUBLIC_KINDS)

    def test_bounded_json_only(self):
        for kind in ("public_rest", "postgrest"):
            for text in ([], "[]", "SELECT * FROM items", '{"password":"x"}',
                         '{"nested":{"x-api-key":"x"}}', '{"token":"abc"}',
                         '{"url":"postgres://example.org/db"}', '{"dsn":"hidden"}'):
                with self.subTest(kind=kind, text=text), self.assertRaises(Fault):
                    connectors.read(kind, text)
            with patch.object(imports, "MAX_ROWS", 1), self.assertRaises(Fault):
                connectors.read(kind, '[{"a":1},{"a":2}]')
            with patch.object(imports, "MAX_BYTES", 5), self.assertRaises(Fault):
                connectors.read(kind, '{"a":1}')
