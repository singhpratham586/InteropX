import unittest

from api.engine import infer, recommend, sandbox


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"id": 1, "name": " One  "}, {"id": 2, "name": " Two "}]
        self.a = infer(self.rows)
        self.b = infer([{"id": "1", "name": "One"}])
        self.a[0]["primary"] = self.b[0]["primary"] = True
        self.rules = recommend(self.a, self.b)

    def test_replay_and_independent_assertion(self):
        result = sandbox(self.rows, self.rules, self.a, self.b)
        self.assertTrue(result["passed"], result)
        self.assertEqual(result["coverage"], 100)
        self.assertEqual(result["cases"][0]["expected"], {"id": "1", "name": "One"})
        self.rules[-1]["op"] = "upper"
        result = sandbox(self.rows, self.rules, self.a, self.b)
        self.assertFalse(result["passed"])
        self.assertIn("reference record", result["cases"][0]["error"])

    def test_failure_scenarios_leave_input_intact(self):
        for scenario in ("timeout", "partial", "malformed", "duplicate", "missing", "invalid"):
            with self.subTest(scenario=scenario):
                result = sandbox(self.rows, self.rules, self.a, self.b, scenario)
                self.assertFalse(result["passed"])
                self.assertEqual(self.rows[0], {"id": 1, "name": " One  "})
                self.assertEqual(len(self.rows), 2)

    def test_empty_input_is_not_a_pass(self):
        with self.assertRaises(ValueError):
            sandbox([], self.rules, self.a, self.b)
