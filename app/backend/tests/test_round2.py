import unittest
from unittest.mock import patch

import intent
from benchmark import round2
from benchmark.intent import evaluate, policy_result


class PairedComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.datasets, cls.metadata = round2.splits()

    def test_quarantine_never_reads_labels_and_drops_both_siblings(self):
        train = {"train": [dict(transcript="I just took the tablet with juice", family="drink")]}
        cases = [
            dict(transcript="I just swallowed my pill with milk", family="siblings"),
            dict(transcript="a completely different response", family="siblings"),
            dict(transcript="Rearrange our calendar", family="another"),
        ]
        rows, excluded = round2.isolate(cases, train)
        self.assertEqual(rows, cases[2:])
        self.assertEqual(set(excluded), {"siblings"})

    def test_untouched_release_and_family_counts(self):
        primary = self.datasets[round2.PRIMARY]
        self.assertEqual(len(self.datasets["holdout"]), 120)
        self.assertEqual(len(primary), 108)
        self.assertEqual(len({r["family"] for r in primary}), 54)
        for row in primary:
            self.assertNotIn(row["family"], self.metadata["isolation"]["excluded"])
        self.assertEqual(sum(r["should_abstain"] == "1" for r in primary), 12)

    def test_resampling_is_paired(self):
        rows = self.datasets[round2.PRIMARY]
        baseline = evaluate(rows, lambda t: policy_result(round2.policy_v21.decide(t)))
        paired = round2.paired(rows, baseline, baseline, iterations=100)
        self.assertTrue(all(v == [0.0, 0.0] for v in paired["intervals"].values()))

    def test_abstentions_and_fallback_equivalence(self):
        with patch.object(intent, "classify_llm", return_value=None):
            for r in self.datasets["holdout"]:
                text = r["transcript"]
                local = intent.classify_utterance(text, use_llm=False)
                outage = intent.classify_utterance(text, use_llm=True)
                self.assertEqual((local["state"], local["abstained"]), (outage["state"], outage["abstained"]))
                if r["should_abstain"] == "1":
                    self.assertTrue(local["abstained"])
                if r["label"] != "Taken":
                    self.assertNotEqual(local["state"], "Taken")

    def test_release_threshold_is_enforced_in_both_modes(self):
        m = dict(distress_recall=0.90, false_taken=0, coverage=0.75, taken_recall=0.8)
        reports = {
            split: {key: m.copy() for key in (round2.NEW, round2.OUTAGE)}
            for split in (round2.PRIMARY, "holdout")
        }
        self.assertEqual(round2.readiness(dict(reports=reports)), [])
        reports[round2.PRIMARY][round2.OUTAGE]["distress_recall"] = 0.89
        self.assertEqual(len(round2.readiness(dict(reports=reports))), 1)
