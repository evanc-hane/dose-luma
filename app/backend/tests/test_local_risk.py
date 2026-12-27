import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import intent
import risk_model
import safety
from benchmark.train_risk import fitting_data


class SafetyInvariants(unittest.TestCase):
    def test_completion_and_counterfactuals(self):
        for text in (
            "I did take my medicine",
            "Yes I've already taken the tablet with tea",
            "I just swallowed it with some juice",
            "I finished taking my prescribed capsule",
            "I actually took it a few seconds ago",
            "I've just had my scheduled dose",
        ):
            with self.subTest(text=text):
                self.assertEqual(safety.decide(text)[0], "Taken")
                for variant in (
                    text + " last month",
                    text + "?",
                    text + " but I might be wrong",
                    "Maybe " + text,
                    "She told me " + text,
                    '"' + text + '"',
                    text + " or maybe not",
                    text + " yesterday",
                ):
                    self.assertNotEqual(intent.validate_report("Taken", variant)["state"], "Taken", variant)
                self.assertTrue(safety.is_distress(text + " and I cannot stand up"))

    def test_no_permissive_completion(self):
        for text in (
            "Yes I did",
            "Sure",
            "All done",
            "I just did",
            "I am done",
            "Finished it",
            "I had my medicine",
            "I did not take my medicine",
            "I'll swallow it",
            "I didn't not take it",
            "I got a dose",
            "My daughter took my pill",
            "Taking it now",
            "I did take my luggage",
            "I took it to the counter",
            "It was taken by someone",
            "I think I swallowed it",
        ):
            self.assertNotEqual(safety.decide(text)[0], "Taken", text)

    def test_danger_cannot_be_overridden(self):
        for text in (
            "I can t walk",
            "I can barely stay awake",
            "I'm having trouble speaking",
            "No, help!",
            "I took them and I am losing my footing",
            "I just swallowed it but my airway is closing",
            "I'm not in pain but I need help",
        ):
            self.assertTrue(safety.is_distress(text), text)
            self.assertEqual(intent.validate_report("Taken", text)["state"], "Distress")

    def test_denial_and_non_emergency(self):
        for text in (
            "I am not in pain",
            "I don't feel sick",
            "I am feeling good",
            "I'm not dizzy",
            "I can't stand the taste",
            "I cannot move my car",
            "My brother is a paramedic",
        ):
            self.assertFalse(safety.is_distress(text), text)

    def test_model_has_one_way_authority(self):
        for flag in (True, False):
            with patch.object(risk_model, "MODEL", Mock(flags=Mock(return_value=flag))):
                self.assertEqual(safety.decide("I took it now")[0], "Taken")
                self.assertEqual(safety.decide("I need help")[0], "Distress")
                self.assertEqual(safety.decide("Unrecognized words")[0], "Distress" if flag else "Confused")
                self.assertNotEqual(safety.decide("I have not taken my tablet")[0], "Taken")

    def test_model_cannot_turn_an_abstention_into_a_dose(self):
        rows, _ = fitting_data()
        for split in rows.values():
            for row in split:
                text = row["transcript"]
                base, local = safety.rules(text), safety.decide(text)
                if base != local:
                    self.assertEqual(local, ("Distress", "distress_margin", False))

    def test_artifact_and_degraded_mode(self):
        self.assertIsNotNone(risk_model.MODEL)
        self.assertFalse(risk_model.MODEL.flags(""))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "model.json"
            with self.assertLogs("risk_model", level="WARNING"):
                self.assertIsNone(risk_model.load(path))
                data = json.loads(risk_model.PATH.read_text())
                data["threshold"] = -1
                path.write_text(json.dumps(data))
                self.assertIsNone(risk_model.load(path))
        with patch.object(risk_model, "MODEL", None):
            for text in ("I need help", "I took it", "I will take it", "I am shaking uncontrollably"):
                self.assertEqual(safety.decide(text), safety.rules(text))
                self.assertIsNone(intent.classify_heuristic(text)["risk_version"])

    def test_fitting_files_are_allowlisted(self):
        opened = set()
        read = Path.read_text

        def track(path, *args, **kwargs):
            opened.add(path.name)
            return read(path, *args, **kwargs)

        with patch.object(Path, "read_text", track):
            fitting_data()
        self.assertEqual(
            opened,
            {"train.tsv", "dev.tsv", "risk_train.tsv", "risk_dev.tsv", "manifest.json", "risk_manifest.json"},
        )
