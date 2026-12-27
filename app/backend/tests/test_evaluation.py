import unittest
from unittest.mock import patch

from benchmark import intent as evaluation


class EvaluationTests(unittest.TestCase):
    def test_metrics_distinguish_abstention_and_false_taken(self):
        samples = [
            ("Distress", "Distress", False),
            ("Distress", "Taken", False),
            ("Confused", "Confused", True),
            ("Taken", "Taken", False),
        ]
        rows = [
            dict(expected=y, predicted=prediction, abstained=abstain, fallback=abstain, ms=i)
            for i, (y, prediction, abstain) in enumerate(samples)
        ]
        scores = evaluation.summarize(rows)
        self.assertEqual(scores["accuracy"], 0.75)
        self.assertEqual(scores["coverage"], 0.75)
        self.assertEqual(scores["selective_accuracy"], 2 / 3)
        self.assertEqual(scores["false_taken_rate"], 1 / 3)
        self.assertEqual(scores["distress_recall"], 0.5)
        self.assertEqual(scores["fallback_rate"], 0.25)
        self.assertEqual(scores["latency_ms"]["p99"], 3)
        self.assertEqual(scores["confusion_matrix"]["Distress"]["Taken"], 1)

    def test_offline_regression(self):
        with patch.object(evaluation.intent.urllib.request, "urlopen", side_effect=AssertionError):
            result = evaluation.run(with_ml=False)
        evaluation.check_gates(result)
        self.assertEqual(result["reports"]["historical"]["Legacy rules"]["correct"], 99)
        self.assertEqual(result["reports"]["challenge"]["Legacy rules"]["false_taken"], 33)
        self.assertIsNone(result["experiment"]["model"])

    def test_unavailable_pure_llm_is_not_rules(self):
        with patch.object(evaluation.intent, "classify_llm", return_value=None):
            result = evaluation.run(include_llm=True, model="stub", with_ml=False)
        for report in result["reports"].values():
            self.assertEqual(report["LLM only"]["coverage"], 0)
            self.assertIsNone(report["LLM only"]["selective_accuracy"])
            self.assertEqual(report["LLM only"]["correct"], 0)
            self.assertGreater(report["Hybrid (live)"]["coverage"], 0)
