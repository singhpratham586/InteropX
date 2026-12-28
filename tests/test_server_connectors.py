import unittest

from api import openapi
from api.service import request
from api.store import Fault, transaction
from test_server_store import StoreTest as _Store


class ConnectorTest(unittest.TestCase):
    setUp = _Store.setUp

    def test_openapi_schema(self):
        rows, fields = openapi.load('''{"components":{"schemas":{"Customer":{"required":["id"],
            "properties":{"id":{"type":"integer","example":42},"email":{"type":"string","format":"email"}}}}}}''')
        self.assertEqual(rows[0]["id"], 42)
        self.assertTrue(fields[0]["required"])
        self.assertFalse(fields[1]["required"])
        with self.assertRaises(Fault):
            openapi.load('{"$ref":"https://example.com"}')

    def test_webhook_dedup_and_csv(self):
        with transaction(self.path) as db:
            state, token = request(db, "/api/state", "", None, {})

            def do(op, **data):
                return request(db, "/api/action", token, state["workspace"]["id"], dict(action=op, **data))[0]

            item = do("connector", kind="csv", name="Items", data="id,cost\n1,12.00")["connectors"][-1]
            self.assertFalse(item["writable"])
            do("testConnector", id=item["id"])
            do("toggleConnector", id=item["id"])
            with self.assertRaises(Fault):
                do("discover", id=item["id"])
            hook = do("connector", kind="webhook", name="Events")["connectors"][-1]
            for _ in range(2):
                result = do("webhook", id=hook["id"], eventId="abc", record={"event_id":"evt-2","sku":"128"})
                self.assertEqual(len(result["connectors"][-1]["records"]), 2)
                self.assertEqual(result["connectors"][-1]["version"], 2)
