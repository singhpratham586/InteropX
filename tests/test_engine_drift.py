import unittest

from api.engine import compare


class ContractDriftTests(unittest.TestCase):
    def test_renamed_identifier(self):
        a = dict(name="customer_id", type="integer", required=True)
        b = a | dict(name="client_identifier")
        changes = compare([a], [b])
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["to"], "client_identifier")
        self.assertEqual(changes[0]["severity"], "breaking")

    def test_constraint_direction_and_ignored_sample_values(self):
        a = dict(name="a.b", type="integer", minimum=1, maximum=5, sample=3)
        self.assertEqual(compare([a], [a | dict(sample=4)]), [])
        changes = compare([a], [a | dict(minimum=0, maximum=4)])
        self.assertEqual([f["severity"] for f in changes], ["compatible", "breaking"])

    def test_endpoint_and_enumeration(self):
        a = dict(name="id", type="integer", enum=[1, 2], endpoint="/v1")
        b = a | dict(enum=[2, 3], endpoint="/v2")
        self.assertEqual({d["kind"] for d in compare([a], [b])}, {"enum", "endpoint"})
        self.assertEqual(compare([a], [])[0]["severity"], "breaking")
        self.assertEqual(compare([], [b])[0]["severity"], "compatible")
