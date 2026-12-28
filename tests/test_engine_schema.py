import unittest

from api.engine import infer


class DiscoveryTests(unittest.TestCase):
    def test_infers_nested_nullable_promotions_and_metadata(self):
        result = infer([
            {"id": 3, "a": {"b": 1}, "at": "2026-11-03", "list": [2], "jwt_token": "x"},
            {"id": 4, "a": {"b": 1.25}, "at": "2026-02-28", "other": None},
        ])
        fields = {f["name"]: f for f in result}
        self.assertTrue(fields["id"]["keyCandidate"])
        self.assertFalse(fields["other"]["required"])
        self.assertIsNone(fields["jwt_token"]["sample"])
        self.assertEqual(fields["at"]["type"], "date")
        self.assertEqual(fields["a.b"]["type"], "number")
        self.assertEqual(fields["list"]["items"], {"type": "integer"})

    def test_ambiguous_shapes(self):
        for invalid in ([], ["text"], [{}], [{"a.b": 1}], [{"constructor": []}]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                infer(invalid)

    def test_datetime_and_literal_decimal(self):
        fields = infer([{"utc": "2026-01-01T00:00:00Z", "credit": "210.32"}])
        self.assertEqual(fields[0]["type"], "datetime")
        self.assertEqual(fields[1]["format"], "decimal")

    def test_nullable_object_keeps_optional_leaf_without_path_collision(self):
        fields = infer([{"address": {"city": "Paris"}}, {"address": None}, {"address": {}}])
        self.assertEqual([f["name"] for f in fields], ["address.city"])
        self.assertFalse(fields[0]["required"])
        with self.assertRaises(ValueError):
            infer([{"address": {"city": "Paris"}}, {"address": "London"}])
