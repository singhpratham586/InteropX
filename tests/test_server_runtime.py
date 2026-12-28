import unittest

from api.access import enter
from api.catalog import history, workspace
from api.runtime import executions, queue, resume
from api.service import action
from api.store import Fault, transaction
from api.versions import list_adapters
from test_server_store import setup_store


def deploy(db, user, w):
    action(db, user, w, {"action": "generate", "mappingVersion": history(db, w)[0]["version"], "reviewed": True})
    aid = list_adapters(db, w)[0]["id"]
    for op in ("test", "request", "approve", "stage", "activate"):
        action(db, user, w, {"action": op, "id": aid})
    return aid


class RuntimeTest(unittest.TestCase):
    setUp = setup_store

    def test_recovery_idempotence_and_failure(self):
        with transaction(self.path) as db:
            user, _ = enter(db)
            jobs = {}
            for name in ("retail", "finance"):
                w = workspace(db, user, name, name)
                aid = deploy(db, user, w)
                jobs[w] = aid
                queue(db, user, w, aid)
                queue(db, user, w, aid)
            with self.assertRaises(Fault):
                queue(db, user, w, list(jobs.values())[0])
        resume(self.path)
        resume(self.path)
        with transaction(self.path) as db:
            for workspace_id in jobs:
                rows = executions(db, workspace_id)
                self.assertEqual([r["status"] for r in rows], ["duplicate","success"])
                self.assertEqual(rows[0]["duplicates"], 6)
                self.assertEqual(rows[1]["success"], 6)
            self.assertEqual(db.execute("SELECT count(*) FROM delivered").fetchone()[0], 12)
            db.execute("UPDATE connectors SET status='offline' WHERE workspace=?", (w,))
            queue(db, user, w, aid)
        resume(self.path)
        with transaction(self.path) as db:
            last = executions(db, w)[0]
            self.assertEqual((last["status"], last["retries"]), ("failed", 2))
            self.assertEqual(db.execute("SELECT count(*) FROM dead_letters").fetchone()[0], 1)
