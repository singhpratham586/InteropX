"""Run the complete session, release and repair scenarios over real loopback HTTP."""
import http.client
import json
import threading
import unittest

import run
from test_server_store import setup_store


class JourneyTest(unittest.TestCase):
    def setUp(self):
        setup_store(self)
        app = run.server(self.path, 0)
        self.addCleanup(app.server_close)
        thread = threading.Thread(target=app.serve_forever, kwargs={"poll_interval": .03}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 2)
        self.addCleanup(app.shutdown)
        self.conn = http.client.HTTPConnection("127.0.0.1", app.server_port, timeout=5)
        self.addCleanup(self.conn.close)
        self.cookie = ""
        self.workspace = ""

    def api(self, action=None, status=200, **params):
        headers = {"Content-Type":"application/json", "Cookie":self.cookie}
        suffix = "?workspace=" + self.workspace if self.workspace else ""
        if action:
            self.conn.request("POST", "/api/action" + suffix, json.dumps(dict(action=action, **params)), headers)
        else:
            self.conn.request("GET", "/api/state" + suffix, headers=headers)
        response = self.conn.getresponse()
        if response.getheader("Set-Cookie"):
            self.cookie = response.getheader("Set-Cookie").split(";")[0]
        result = json.loads(response.read())
        self.assertEqual(response.status, status, (action, result.get("error")))
        return result

    def release(self, version, exercise=False):
        data = self.api("generate", mappingVersion=version, reviewed=True)
        draft = data["adapters"][0]
        aid = draft["id"]
        if exercise:
            for fault in ("missing", "invalid", "duplicate", "timeout", "partial", "malformed"):
                a = self.api("test", id=aid, scenario=fault)["adapters"][0]
                self.assertFalse(a["tests"]["passed"])
                self.assertEqual(a["status"], "draft")
                self.api("request", id=aid, status=409)
        for op in ("test", "request", "approve", "stage", "activate"):
            data = self.api(op, id=aid)
        self.assertEqual(data["adapters"][0]["status"], "active")
        return aid

    def test_two_tenants_approval_repair_and_replay(self):
        retail, finance = self.api()["workspaces"]
        self.workspace = retail["id"]
        owner = self.cookie
        self.cookie = ""
        self.api(status=403)
        self.cookie = owner
        aid = self.release(1, True)
        initial = self.api("run", id=aid)
        self.assertEqual(initial["connectors"][1]["delivered"][-1]["price_in_rupees"], "1249.50")
        self.api("simulateDrift")
        self.assertTrue(self.api("proposeRepair")["repair"]["tests"]["passed"])
        v = self.api("applyRepair")["mappingVersion"]
        replacement = self.release(v)
        self.assertEqual(self.api("run", id=replacement)["executions"][0]["duplicates"], 6)
        self.workspace = finance["id"]
        self.assertEqual(self.api()["executions"], [])
        self.api("run", id=replacement, status=409)
        fid = self.release(1)
        target = self.api("run", id=fid)["connectors"][1]
        self.assertEqual(target["delivered"][-1]["amount"], "1250.90")
        self.assertEqual(len(target["delivered"]), 6)
