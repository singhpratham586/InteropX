import unittest

from benchmarks import corpus


class GroundTruthTests(unittest.TestCase):
    def test_labels_and_counts(self):
        tasks = corpus.mappings()
        self.assertEqual(len(tasks), 120)
        self.assertEqual(len({t["id"] for t in tasks}), 120)
        self.assertEqual(sum(t["label"] is None for t in tasks), 40)
        for task in tasks:
            fields = {f["name"] for f in task["source"]}
            self.assertTrue(task["label"] in fields or task["label"] is None)
            self.assertEqual(task["expected"] is None, task["label"] is None)
        self.assertEqual(len(corpus.drifts()), 60)
        self.assertEqual(len(corpus.controls()), 6)
        self.assertEqual(corpus.mappings(), tasks)
