"""On-device scores are optional proposal evidence, never permissions or operations."""
import unittest
from unittest.mock import patch

from api import catalog, engine, versions
from api.access import enter
from api.store import Fault, transaction
from test_server_store import setup_store


def field(name, dtype="string", **extra):
    return dict(name=name, type=dtype, required=True, **extra)


class SemanticTests(unittest.TestCase):
    def test_target_major_matrix_adds_matches_without_changing_the_interpreter(self):
        source = [field("surname"), field("warehouse"), field("given_name")]
        target = [field("forename"), field("familyName")]
        self.assertEqual(engine.recommend(source, target), [])
        scores = [[18, 20, 75], [78, 16, 35]]
        with patch("api.engine_provider.configured_provider") as provider:
            rules = engine.recommend(source, target, configured=True, semantic=scores)
            provider.assert_not_called()
        self.assertEqual([r["source"] for r in rules], ["given_name", "surname"])
        self.assertIn("AI similarity 78%", rules[1]["reason"])
        self.assertEqual(engine.validate(rules, source, target), [])
        actual = engine.transform({"given_name": "Ava", "surname": " Chen  "}, rules, target)
        self.assertEqual(actual, {"forename": "Ava", "familyName": "Chen"})

    def test_minimum_score_and_margin_are_inclusive(self):
        source = [field("surname"), field("warehouse")]
        target = [field("familyName")]
        for row in ([54, 1], [83, 76], [92, 92]):
            self.assertEqual(engine.recommend(source, target, semantic=[row]), [])
        rules = engine.recommend(source, target, semantic=[[55, 47]])
        self.assertEqual(rules[0]["source"], "surname")

    def test_protects_strong_matches_and_corroborates_weak_matches(self):
        source = [field("customer_id", "integer"), field("customer_name"), field("nickname")]
        target = [field("clientId"), field("fullName")]
        baseline = engine.recommend(source, target)
        hybrid = engine.recommend(source, target, semantic=[[5, 0, 100], [9, 79, 13]])
        self.assertEqual(hybrid[0], baseline[0])
        self.assertEqual(hybrid[0]["op"], "string")
        self.assertGreater(hybrid[1]["confidence"], baseline[1]["confidence"])
        self.assertIn("AI similarity 79%", hybrid[1]["reason"])
        self.assertEqual(hybrid[1]["op"], baseline[1]["op"])

    def test_high_cosine_cannot_override_conflicting_metadata(self):
        for a, b in [
            (field("supplier"), field("customer")),
            (field("invoice_id"), field("account_id")),
            (field("id"), field("account_id")),
            (field("surname", description="Supplier"), field("familyName", description="Customer")),
            (field("a", references="payment.id"), field("b", references="profile.id")),
            (field("api_key"), field("value")),
            (field("location"), field("password")),
            (field("card", sensitive=True), field("pan")),
            (field("value", "array"), field("quantity", "integer")),
            (field("status", "boolean"), field("availability")),
            (field("surname", enum=["red"]), field("familyName", enum=["blue"])),
            (field("notes", format="email"), field("memo", format="decimal")),
        ]:
            with self.subTest(source=a, target=b):
                self.assertEqual(engine.recommend([a], [b], semantic=[[100]]), [])

    def test_invalid_or_oversized_scores_fail_before_contacting_a_provider(self):
        a, b = [field("surname")], [field("familyName")]
        malformed = (None, True, {}, [], [1], [[]], [[80, 90]], [[1], [2]], [[None]],
                     [[True]], [[-1]], [[101]], [[99.0]], [["64"]], [[{"op": "copy"}]])
        with patch("api.engine_provider.configured_provider") as provider:
            for matrix in malformed:
                with self.subTest(matrix=matrix), self.assertRaises(Fault):
                    engine.recommend(a, b, semantic=matrix, configured=True)
            with self.assertRaises(Fault):
                engine.recommend(a * 201, b, semantic=[[100] * 201])
            with self.assertRaises(Fault):
                engine.recommend(a, b * 201, semantic=[[100]] * 201)
            provider.assert_not_called()


class SemanticReviewTests(unittest.TestCase):
    setUp = setup_store

    def test_both_customer_contracts_keep_all_operations_and_pass_replay(self):
        with transaction(self.path) as db:
            user, _ = enter(db)
            for industry in ("retail", "finance"):
                w = catalog.workspace(db, user, industry, industry)
                a, b = catalog.connectors(db, w)[:2]
                source, target = a["fields"], b["fields"]
                baseline = engine.recommend(source, target)
                for offset in (0, 1):
                    scores = [[89 if i == (j + offset) % len(source) else 0
                               for i in range(len(source))] for j in range(len(target))]
                    rules = engine.recommend(source, target, semantic=scores)
                    for original, hybrid in zip(baseline, rules, strict=True):
                        for key in ("source", "target", "op", "params"):
                            self.assertEqual(original[key], hybrid[key])
                    suite = engine.sandbox(a["records"], rules, source, target)
                    self.assertTrue(suite["passed"], (industry, offset, suite))

    def test_persisted_proposals_still_require_review_and_retain_local_fallback(self):
        with transaction(self.path) as db:
            user, _ = enter(db)
            w = catalog.workspace(db, user, "Test", "retail")
            source, target = catalog.connectors(db, w)[:2]
            action = dict(action="recommend", sourceId=source["id"], targetId=target["id"])
            scores = [[88 if i == j else 0 for i in range(7)] for j in range(7)]
            with self.assertRaises(Fault):
                versions.map_action(db, user, w, action | dict(semantic=None))
            self.assertEqual(len(catalog.history(db, w)), 1)
            result = versions.map_action(db, user, w, action | dict(semantic=scores))
            self.assertIn("49 field pairs", result["message"])
            self.assertIn("7 proposed mappings", result["message"])
            latest = catalog.history(db, w)[0]
            self.assertFalse(latest["reviewed"])
            self.assertTrue(any("AI similarity" in r["reason"] for r in latest["mappings"]))
            with self.assertRaises(Fault):
                versions.map_action(db, user, w, dict(action="generate", mappingVersion=latest["version"]))
            self.assertEqual(versions.list_adapters(db, w), [])
            versions.map_action(db, user, w, action)
            self.assertEqual(catalog.history(db, w)[0]["mappings"],
                             engine.recommend(source["fields"], target["fields"]))
