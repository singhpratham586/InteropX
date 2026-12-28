import unittest
from unittest.mock import patch

from api.engine import benchmark


class BenchmarkTests(unittest.TestCase):
    @patch("api.engine_provider.http.client.HTTPSConnection")
    def test_offline_evaluation(self, client):
        data = benchmark()
        client.assert_not_called()
        self.assertEqual(data["total"], 120)
        self.assertEqual(data["drift"]["total"], 60)
        self.assertEqual(data["drift"]["critical"], data["drift"]["criticalDetected"])
        self.assertEqual(data["drift"]["falsePositives"], 0)
        self.assertEqual(data["replay"], dict(total=2, passed=2, duplicateBlocked=2))
        self.assertEqual(len(data["rows"]), 4)
        for row in data["rows"]:
            self.assertEqual(row["accuracy"], round(100 * row["correct"] / data["total"], 2))
            self.assertGreaterEqual(row["ms"], 0)
        self.assertGreater(data["rows"][-1]["accuracy"], data["rows"][0]["accuracy"])
