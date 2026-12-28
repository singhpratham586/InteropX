"""Regression for rejection and stale review during a live retail schema repair.

Run with python -m unittest discover -s tests -p "test_scenario_http.py" -v
"""
import unittest

import test_server_scenario as journeys


class RepairReviewTest(unittest.TestCase):
    # Reuse the temporary database, loopback server and cookie client.
    setUp = journeys.JourneyTest.setUp
    api = journeys.JourneyTest.api
    release = journeys.JourneyTest.release

    @staticmethod
    def delivered(state):
        target = next(c for c in state["connectors"] if c["id"] == state["targetId"])
        return sorted(target["delivered"], key=lambda row: row["clientId"])

    def test_rejected_repair_cannot_inherit_prior_approval(self):
        retail = self.api()
        self.workspace = retail["workspace"]["id"]
        proposed = self.api("recommend", sourceId=retail["sourceId"], targetId=retail["targetId"])
        reviewed = self.api("saveMapping", mappings=proposed["mappings"])["mappingVersion"]
        original_id = self.release(reviewed)
        first = self.api("run", id=original_id)["adapters"][0]
        originals = self.delivered(self.api())
        self.assertEqual(len(originals), 6)
        self.assertEqual(originals[0], dict(
            clientId="1024", fullName="Ava Chen", contactNumber="+1 202 555 0110",
            registrationDate="2025-10-01", price_in_rupees="1249.50",
            address="42 Main Street", orderStatus="PENDING",
        ))

        drift = self.api("simulateDrift")["drift"][0]
        self.assertEqual((drift["field"], drift["to"], drift["severity"]),
                         ("customer_id", "client_identifier", "breaking"))
        self.assertEqual(drift["affected"][0]["version"], first["version"])
        blocked = self.api("run", id=original_id)["executions"][0]
        self.assertEqual(blocked["status"], "failed")
        self.api("generate", reviewed=True, status=409)

        regression = self.api("proposeRepair")["repair"]["tests"]
        self.assertTrue(regression["passed"])
        self.assertEqual(len(regression["cases"]), 6)
        self.assertEqual(regression["cases"][0]["actual"], originals[0])
        applied = self.api("applyRepair")
        current = applied["mappingVersion"]
        self.assertEqual(applied["adapters"], [first])
        self.assertEqual(applied["mappings"][0]["source"], "client_identifier")
        self.api("generate", mappingVersion=reviewed, reviewed=True, status=409)

        draft = self.api("generate", mappingVersion=current, reviewed=True)["adapters"][0]
        aid = draft["id"]
        self.api("test", id=aid)
        self.api("request", id=aid)
        self.api("stage", id=aid, status=409)
        self.api("reject", id=aid)
        for operation in ("approve", "stage", "activate", "run"):
            self.api(operation, id=aid, status=409)
        rejected = self.api()
        self.assertEqual([a["status"] for a in rejected["adapters"]], ["rejected", "active"])
        self.assertEqual(self.delivered(rejected), originals)

        replacement = self.release(current)
        result = self.api("run", id=replacement)["executions"][0]
        self.assertEqual((result["status"], result["success"], result["duplicates"]),
                         ("duplicate", 0, 6))
        persisted = self.api()
        self.assertEqual(self.delivered(persisted), originals)
        self.assertEqual([a["status"] for a in persisted["adapters"]],
                         ["active", "rejected", "superseded"])
        audit = persisted["audit"]
        self.assertEqual({e["version"] for e in audit if e["action"] == "approve"},
                         {first["version"], result["version"]})
        self.assertEqual([e["version"] for e in audit if e["action"] == "reject"],
                         [draft["version"]])
