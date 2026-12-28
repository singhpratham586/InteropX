import http.client
import json
import os
import threading
import unittest
from unittest.mock import patch

import run
from api import engine
from test_server_store import StoreTest as _Store


class HTTPTest(unittest.TestCase):
    def test_http_session(self):
        _Store.setUp(self)
        with patch.dict(os.environ, INTEROPX_PASSWORD=""), patch.object(engine, "recommend", return_value=[], create=True):
            with run.server(self.path, 0) as app:
                threading.Thread(target=app.serve_forever, daemon=True).start()
                try:
                    conn = http.client.HTTPConnection("127.0.0.1", app.server_port)
                    conn.request("GET", "/api/state")
                    response = conn.getresponse()
                    cookie = response.getheader("Set-Cookie").split(";")[0]
                    body = json.loads(response.read())
                    self.assertEqual(len(body["workspaces"]), 2)
                    conn.request("POST", "/api/action", "{}", {"Origin": "https://example.com"})
                    self.assertEqual(conn.getresponse().status, 403)
                    conn.request("GET", "/api/state?workspace=unknown", headers={"Cookie": cookie})
                    self.assertEqual(conn.getresponse().status, 403)
                    conn.request("GET", "/../run.py")
                    self.assertEqual(conn.getresponse().status, 404)
                    conn.close()
                finally:
                    app.shutdown()
