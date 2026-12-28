import unittest

from api.engine import transform


def single(value, op, expected="string", params=None, **field):
    rule = dict(source="source", target="target", op=op, params=params or {})
    target = dict(name="target", type=expected, required=True, **field)
    return transform({"source": value}, [rule], [target])["target"]


class TransformationTests(unittest.TestCase):
    def test_decimal_precision(self):
        large = "1234567890123456789012345678901234"
        self.assertEqual(single(large, "minorToMajor"), large[:-2] + ".34")
        self.assertEqual(single("-0.05", "majorToMinor", "integer"), -5)
        self.assertEqual(single(-1, "minorToMajor"), "-0.01")
        self.assertEqual(single("001.020", "decimal"), "1.020")
        self.assertEqual(single("false", "boolean", "boolean"), False)
        with self.assertRaises(ValueError):
            single("1.0000000000000000001", "number", "number")

    def test_time(self):
        iso = "2026-03-01T02:15:00+05:30"
        self.assertEqual(single(iso, "date", "date"), "2026-02-28")
        self.assertEqual(single(iso, "datetime", "datetime"), "2026-02-28T20:45:00Z")
        self.assertEqual(single("11/04/2025", "date", params={"format": "%d/%m/%Y"}), "2025-04-11")

    def test_text_and_arrays(self):
        self.assertEqual(single([" A ", "B"], "array", "array", {"op": "lower"}), ["a", "b"])
        self.assertEqual(single("a  b   c", "normalize"), "a b c")
        self.assertEqual(single("R", "enum", params={"map": {"R": "red"}}), "red")
        self.assertEqual(single(None, "default", params={"value": "anon"}), "anon")
        condition = dict(equals=1, then="paid", **{"else": "unpaid"})
        self.assertEqual(single(0, "condition", params=condition), "unpaid")
        self.assertEqual(single("one/two", "split", params={"separator": "/", "index": 1}), "two")
        rule = dict(source="a.b", target="c.d", op="merge", params={"fields": ["f"]})
        target = dict(name="c.d", type="string", required=True)
        result = transform({"a": {"b": "A"}, "f": "B"}, [rule], [target])
        self.assertEqual(result, {"c": {"d": "A B"}})

    def test_type_confusion_and_fail_closed(self):
        for args in [
            (True, "copy", "integer"), ("1.005", "majorToMinor", "integer"),
            (0.5, "integer", "integer"), ("NaN", "number", "number"),
            ("false", "eval"), ("1e100", "decimal"), ("a", "copy", "string", {"x": 1}),
            ([1], "array", "array", {"op": "array"}), ("", "string"),
            ("bad", "date"), (False, "copy", "number"), (None, "copy"),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                single(*args)
        with self.assertRaises(ValueError):
            single("not assigned", "copy", enum=["assigned"])
        with self.assertRaises(ValueError):
            single("3", "integer", "integer", maximum=2)

    def test_boolean_is_not_an_integer_condition_or_enum(self):
        params = {"equals": 1, "then": "yes", "else": "no"}
        self.assertEqual(single(True, "condition", params=params), "no")
        with self.assertRaises(ValueError):
            single(True, "copy", "boolean", enum=[1])

    def test_delivery_checks_source_before_conversion(self):
        source = [dict(name="n", type="integer", required=True, minimum=1)]
        target = [dict(name="id", type="string", required=True)]
        rules = [dict(source="n", target="id", op="string")]
        self.assertEqual(transform({"n": 12}, rules, target, source), {"id": "12"})
        for row in ({"n": "12"}, {"n": -1}, {}):
            with self.assertRaises(ValueError):
                transform(row, rules, target, source)
