import unittest

from api.engine import validate


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.source = [{"name": "a", "type": "integer"}]
        self.target = [{"name": "b", "type": "string", "required": True}]
        self.rule = dict(source="a", target="b", op="string", params={})

    def test_invalid_bindings(self):
        self.assertFalse(validate([self.rule], self.source, self.target))
        for edit in ({"op": "copy"}, {"op": "unsupported"}, {"params": ["bad"]},
                     {"source": "wrong"}, {"target": "__proto__.b"}, {"script": "x"}):
            with self.subTest(edit=edit):
                self.assertTrue(validate([self.rule | edit], self.source, self.target))
        self.assertTrue(validate([self.rule, self.rule], self.source, self.target))
        self.assertTrue(validate([], self.source, self.target))
        self.assertTrue(validate([[]], self.source, self.target))

    def test_enum_coverage(self):
        self.source[0]["enum"] = [1, 2]
        self.target[0]["enum"] = ["A", "B"]
        self.rule.update(op="enum", params={"map": {"1": "A"}})
        self.assertTrue(validate([self.rule], self.source, self.target))
        self.rule["params"]["map"]["2"] = "B"
        self.assertFalse(validate([self.rule], self.source, self.target))
