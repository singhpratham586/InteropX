"""Publication is a separate, account-scoped destination with all-or-nothing delivery."""
import json
import sqlite3
import unittest
from unittest.mock import patch

from api import access, catalog, production, service
from api.store import Fault, transaction
from test_server_runtime import deploy
from test_server_store import setup_store


class ProductionTests(unittest.TestCase):
    def setUp(self):
        setup_store(self)
        with transaction(self.path) as db:
            production.install(db)
            self.user, _ = access.enter(db)
            self.w = catalog.workspace(db, self.user, "Retail", "retail")
            self.other = catalog.workspace(db, self.user, "Finance", "finance")
            self.aid = deploy(db, self.user, self.w)
            self.data = dict(action="publish", id=self.aid, confirm=True, sourceVersion=1, targetVersion=1)

    def send(self, db, **changes):
        return production.publish(db, self.user, self.w, {**self.data, **changes})

    def test_durable_publication_separate_from_simulated_delivery(self):
        with transaction(self.path) as db:
            production.install(db)
            self.assertIn("Published 6", self.send(db)["message"])
        with transaction(self.path) as db:
            self.assertIn("Skipped 6", self.send(db)["message"])
            result = production.history(db, self.w)["production"]
            self.assertEqual(result["total"], 6)
            self.assertEqual(production.history(db, self.other)["production"], {"total":0, "records":[]})
            target = catalog.connectors(db, self.w)[1]
            self.assertEqual(target["delivered"], [])
            row = result["records"][-1]
            self.assertEqual(row["targetId"], target["id"])
            self.assertEqual(row["adapterId"], self.aid)
            self.assertEqual(row["id"], "1024")
            self.assertEqual(row["record"]["price_in_rupees"], "1249.50")
            self.assertEqual(db.execute("""SELECT count(*) FROM audit a JOIN production_jobs p
                ON p.id=a.correlation AND p.workspace=a.workspace WHERE a.action='publish'""").fetchone()[0], 2)

    def test_explicit_confirmation_scope_role_and_live_approval_required(self):
        with transaction(self.path) as db:
            for changes in (dict(confirm=False), dict(confirm=1), dict(records=[]), dict(targetVersion=2),
                            dict(sourceVersion=True), dict(id="missing"), dict(endpoint="https://example.org")):
                with self.subTest(changes=changes), self.assertRaises(Fault):
                    self.send(db, **changes)
            with self.assertRaises(Fault):
                production.publish(db, self.user, self.other, self.data)
            outsider, _ = access.enter(db)
            with self.assertRaises(Fault):
                production.publish(db, outsider, self.w, self.data)
            db.execute("UPDATE memberships SET role='Approver' WHERE workspace=?", (self.w,))
            with self.assertRaises(Fault):
                self.send(db)
            db.execute("UPDATE memberships SET role='Operator' WHERE workspace=?", (self.w,))
            for change in ("UPDATE adapters SET status='suspended'",
                           "UPDATE connectors SET status='offline'",
                           "UPDATE mappings SET reviewed=0",
                           "DELETE FROM approvals WHERE decision='approve'",
                           "UPDATE tests SET passed=0", "UPDATE tests SET suite='replay'"):
                with self.subTest(change=change):
                    db.execute("SAVEPOINT scenario")
                    db.execute(change)
                    with self.assertRaises(Fault):
                        self.send(db)
                    db.execute("ROLLBACK TO scenario")
                    db.execute("RELEASE scenario")
            db.execute("UPDATE memberships SET role='Administrator' WHERE workspace=?", (self.w,))
            service.action(db, self.user, self.w, {"action":"saveMapping"})
            with self.assertRaises(Fault):
                self.send(db)
            self.assertEqual(production.history(db, self.w)["production"]["total"], 0)

    def test_schema_unchanged_but_input_or_transformation_changed(self):
        with transaction(self.path) as db:
            with patch("api.production.engine.transform", return_value={"clientId":"wrong"}):
                with self.assertRaises(Fault):
                    self.send(db)
            source = catalog.connectors(db, self.w)[0]
            source["records"][2]["customer_name"] = "Changed"
            db.execute("UPDATE connectors SET records=? WHERE id=?", (json.dumps(source["records"]), source["id"]))
            # A non-authoritative replay on an active adapter cannot renew approval.
            service.action(db, self.user, self.w, {"action":"test", "id":self.aid})
            with self.assertRaisesRegex(Fault, "Source records changed"):
                self.send(db)
            self.assertEqual(production.history(db, self.w)["production"]["total"], 0)

    def test_new_approval_cannot_overwrite_an_existing_identity(self):
        with transaction(self.path) as db:
            self.send(db)
            before = production.history(db, self.w)
            source = catalog.connectors(db, self.w)[0]
            source["records"][1]["customer_id"] = 9000
            source["records"][-1]["customer_name"] = "Changed"
            db.execute("UPDATE connectors SET records=? WHERE id=?", (json.dumps(source["records"]), source["id"]))
            new_adapter = deploy(db, self.user, self.w)
            with self.assertRaisesRegex(Fault, "different values"):
                self.send(db, id=new_adapter)
            self.assertEqual(production.history(db, self.w), before)
            self.assertEqual(db.execute("SELECT count(*) FROM production_jobs").fetchone()[0], 1)

    def test_history_returns_only_fifty_newest_without_truncating_total(self):
        with transaction(self.path) as db:
            source = catalog.connectors(db, self.w)[0]
            records = [dict(source["records"][0], customer_id=i) for i in range(1024, 1084)]
            db.execute("UPDATE connectors SET records=? WHERE id=?", (json.dumps(records), source["id"]))
            new_adapter = deploy(db, self.user, self.w)
            db.execute("UPDATE memberships SET role='Operator' WHERE workspace=?", (self.w,))
            self.send(db, id=new_adapter)
            result = production.history(db, self.w)["production"]
            self.assertEqual(result["total"], 60)
            self.assertEqual([r["id"] for r in result["records"]], [str(i) for i in range(1083, 1033, -1)])

    def test_failure_mid_batch_rolls_back_even_if_handled_inside_transaction(self):
        with transaction(self.path) as db:
            db.execute("""CREATE TEMP TRIGGER interrupt_insert BEFORE INSERT ON production_records
                        WHEN NEW.identity='1027' BEGIN SELECT RAISE(ABORT,'interrupted'); END""")
            with self.assertRaises(sqlite3.IntegrityError):
                self.send(db)
            self.assertEqual(production.history(db, self.w)["production"]["total"], 0)
            self.assertEqual(db.execute("SELECT count(*) FROM production_jobs").fetchone()[0], 0)
