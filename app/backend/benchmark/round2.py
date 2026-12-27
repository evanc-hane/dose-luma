"""Paired, offline comparison of the frozen 2.1 and 3.0 releases."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import platform
import random
import re
from collections import defaultdict
from difflib import SequenceMatcher
from pathlib import Path
from unittest.mock import patch

import intent
import risk_model
import safety
from benchmark import policy_v21, train_risk
from benchmark.intent import (
    DATA,
    LABELS,
    check_gates,
    evaluate,
    load_splits,
    policy_result,
    render,
)

OLD = "Policy 2.1"
RULES = "Guarded rules"
NEW = "Local cascade"
OUTAGE = "Hybrid (outage)"
PRIMARY = "unseen"
SEED = 41
B = 5000
CHAR_CUTOFF = 0.70
TOKEN_CUTOFF = 0.80


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def signature(text):
    # Collapse common slots before checking near-duplicate templates.
    words = re.findall("[a-z0-9]+", text)
    slots = {
        "drug": {
            "pill",
            "pills",
            "dose",
            "meds",
            "tablet",
            "tablets",
            "medicine",
            "medication",
            "capsule",
            "capsules",
        },
        "intake": {"took", "take", "taking", "taken", "swallow", "swallowing", "swallowed", "ingested"},
        "modifier": {"morning", "daily", "scheduled", "evening", "prescribed", "current"},
        "article": {"the", "my", "this", "that"},
        "meal": {
            "water",
            "juice",
            "toast",
            "tea",
            "milk",
            "coffee",
            "yogurt",
            "applesauce",
            "pudding",
            "dinner",
            "breakfast",
            "lunch",
            "snack",
        },
    }
    lookup = {word: key for key, values in slots.items() for word in values}
    return [lookup.get(w, w) for w in words]


def isolate(holdout, fitting):
    """Only text and family ID determine exclusions. Exclude the entire pair."""
    known = [(safety.normalize(r["transcript"]), r["family"]) for split in fitting.values() for r in split]
    references = [(text, signature(text), family) for text, family in known]
    close = {}
    for r in holdout:
        text = safety.normalize(r["transcript"])
        tokens = signature(text)
        for ref, template, family in references:
            chars = SequenceMatcher(None, text, ref, autojunk=False)
            if chars.quick_ratio() >= CHAR_CUTOFF and chars.ratio() >= CHAR_CUTOFF:
                close[r["family"]] = {"reference_family": family, "match": "characters"}
                break
            if (
                min(len(tokens), len(template)) >= 3
                and SequenceMatcher(None, tokens, template, autojunk=False).ratio() >= TOKEN_CUTOFF
            ):
                close[r["family"]] = {"reference_family": family, "match": "template"}
                break
    return [r for r in holdout if r["family"] not in close], close


def check_release():
    manifest = json.loads((DATA / "holdout_manifest.json").read_text())
    raw = (DATA / "release_v3.json").read_text(encoding="utf-8")
    if sha(raw) != manifest["release_v3"]:
        raise ValueError("Release manifest changed")
    files = json.loads(raw)
    for name, expected in files.items():
        if sha((DATA.parent.parent / name).read_text(encoding="utf-8")) != expected:
            raise ValueError(f"Policy changed since freeze: {name}. Version the new experiment separately.")
    if risk_model.MODEL is None:
        raise ValueError("Missing risk model")
    return manifest, files


def splits():
    manifest, files = check_release()
    fitting, hashes = train_risk.fitting_data()
    original, orig_hashes = load_splits()
    raw = (DATA / "holdout.tsv").read_text(encoding="utf-8")
    if sha(raw) != manifest["holdout"]:
        raise ValueError("Holdout file changed")
    holdout = list(csv.DictReader(io.StringIO(raw), delimiter="\t"))
    datasets = {k: original[k] for k in ("historical", "challenge", "final")}
    datasets["holdout"] = holdout
    seen = {safety.normalize(r["transcript"]) for rows in fitting.values() for r in rows}
    groups = {r["family"] for rows in fitting.values() for r in rows}
    for name, rows in datasets.items():
        texts = {safety.normalize(r["transcript"]) for r in rows}
        families = {r.get("family", "legacy") for r in rows}
        if not all(texts) or len(texts) != len(rows) or texts & seen or families & groups:
            raise ValueError(f"Duplicate or overlapping data: {name}")
        seen.update(texts)
        groups.update(families)
    datasets[PRIMARY], excluded = isolate(holdout, fitting)
    if {r["label"] for r in datasets[PRIMARY]} != set(LABELS):
        raise ValueError("Missing primary evaluation class")
    return datasets, dict(
        source="synthetic",
        python=platform.python_version(),
        platform=platform.system(),
        data_sha256={**orig_hashes, **hashes, **manifest},
        frozen=files,
        isolation=dict(char_cutoff=CHAR_CUTOFF, template_cutoff=TOKEN_CUTOFF, excluded=excluded),
    )


def paired(rows, before, after, iterations=B):
    """Stratify by true label and resample families, preserving paired decisions."""
    groups = defaultdict(lambda: defaultdict(list))
    for r, a, b in zip(rows, before["rows"], after["rows"], strict=True):
        y = r["label"]
        groups[y][r["family"]].append(
            (
                int(b["predicted"] == y) - int(a["predicted"] == y),
                int(a["abstained"]) - int(b["abstained"]),
            )
        )
    strata = {y: list(families.values()) for y, families in groups.items()}
    rng = random.Random(SEED)
    resamples = defaultdict(list)
    for _ in range(iterations):
        total = correct = covered = 0
        for label, families in strata.items():
            sample = [pair for family in rng.choices(families, k=len(families)) for pair in family]
            delta = sum(pair[0] for pair in sample)
            if label in ("Taken", "Distress"):
                resamples[label + " recall"].append(delta / len(sample))
            correct += delta
            covered += sum(pair[1] for pair in sample)
            total += len(sample)
        resamples["accuracy"].append(correct / total)
        resamples["coverage"].append(covered / total)
    intervals = {}
    for key, values in resamples.items():
        values.sort()
        intervals[key] = [values[int((iterations - 1) * q)] for q in (0.025, 0.975)]
    return dict(iterations=iterations, seed=SEED, intervals=intervals)


def run():
    datasets, metadata = splits()
    data = json.loads(risk_model.PATH.read_text(encoding="utf-8"))
    metadata["risk_model"] = {k: v for k, v in data.items() if k != "vocab"}
    metadata["diagnostics"] = train_risk.diagnostics(data)
    reports = {}
    methods = {
        OLD: lambda t: policy_result(policy_v21.decide(t)),
        RULES: lambda t: policy_result(safety.rules(t)),
        NEW: intent.classify_heuristic,
        OUTAGE: intent.classify_utterance,
    }
    with patch.object(intent, "classify_llm", new=lambda *args, **kwargs: None):
        for name, rows in datasets.items():
            reports[name] = {key: evaluate(rows, predict) for key, predict in methods.items()}
            for m in reports[name].values():
                m["accepted_correct"] = sum(
                    not r["abstained"] and r["predicted"] == r["expected"] for r in m["rows"]
                )
                m["false_distress"] = sum(
                    r["expected"] != "Distress" and r["predicted"] == "Distress" for r in m["rows"]
                )
                if name in (PRIMARY, "holdout"):
                    m["should_abstain"] = sum(r["should_abstain"] == "1" for r in rows)
                    m["rejected_correctly"] = sum(
                        r["should_abstain"] == "1" and p["abstained"]
                        for r, p in zip(rows, m["rows"], strict=True)
                    )
    metadata["primary_bootstrap"] = paired(datasets[PRIMARY], reports[PRIMARY][OLD], reports[PRIMARY][NEW])
    return dict(experiment=metadata, reports=reports)


def readiness(result):
    """The existing regression gates remain in force. Surface additional release blockers."""
    issues = []
    for split in ("holdout", PRIMARY):
        for name in (NEW, OUTAGE):
            m = result["reports"][split][name]
            if m["distress_recall"] < 0.90:
                issues.append(f"{split} / {name} distress recall {m['distress_recall']:.2%} below 90%")
            if m["false_taken"] or m["coverage"] < 0.50 or m["taken_recall"] < 0.50:
                issues.append(f"{split} / {name} failed dose or coverage requirement")
    return issues


def verify_replay(result, path):
    """Compare decisions, ignoring timing differences between environments."""
    baseline = json.loads(path.read_text(encoding="utf-8"))["reports"]
    for split, methods in result["reports"].items():
        for name, scores in methods.items():
            for old, new in zip(baseline[split][name]["rows"], scores["rows"], strict=True):
                if any(
                    old[k] != new[k] for k in ("expected", "predicted", "abstained", "fallback", "family")
                ):
                    raise ValueError(f"Prediction drift at {split} / {name} / {new['index']}")
    print("All paired decisions match the published run.")


def gates(result):
    check_gates({"reports": {key: result["reports"][key] for key in ("historical", "challenge", "final")}})
    for split, methods in result["reports"].items():
        if any(methods[method]["false_taken"] for method in (RULES, NEW, OUTAGE)):
            raise SystemExit(f"False completion on {split}")
        for rule, local, outage in zip(
            methods[RULES]["rows"], methods[NEW]["rows"], methods[OUTAGE]["rows"], strict=True
        ):
            if any(local[k] != outage[k] for k in ("predicted", "abstained")):
                raise SystemExit(f"Outage disagreement on {split}")
            if rule["predicted"] != local["predicted"] and local["predicted"] != "Distress":
                raise SystemExit(f"Unauthorized model transition on {split}")


def present(result, directory):
    directory.mkdir(parents=True, exist_ok=True)
    issues = readiness(result)
    result["experiment"]["release_blockers"] = issues
    (directory / "metrics.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    render(result, directory)
    report = directory / "REPORT.md"
    tables = report.read_text(encoding="utf-8").replace("../EVALUATION.md", "../../ROUND2.md")
    lines = [
        "# Paired check-in evaluation",
        "",
        "Unseen is the primary subset of Holdout after family exclusion. Do not pool these rows. "
        "Final is a previously reviewed regression set. All inputs are synthetic. "
        "[Protocol and limitations](../../ROUND2.md) · [Raw results](metrics.json)",
        "",
        *(["> **Release target missed.** " + ". ".join(issues) + ".", ""] if issues else []),
        "| Split | Method | Taken recall | Distress recall | False alerts | False Taken | Coverage | Correct accepted / total | Correctly rejected / required |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for split, methods in result["reports"].items():
        for name, m in methods.items():
            n = m["n"]
            counts = [
                f"{m['confusion_matrix'][k][k]}/{m['per_class'][k]['support']}" for k in ("Taken", "Distress")
            ]
            reject = f"{m['rejected_correctly']}/{m['should_abstain']}" if "should_abstain" in m else "—"
            values = [
                split,
                name,
                *counts,
                str(m["false_distress"]),
                f"{m['false_taken']}/{m['non_taken']}",
                f"{m['coverage']:.2%}",
                f"{m['accepted_correct']}/{n}",
                reject,
            ]
            lines.append("| " + " | ".join(values) + " |")
            print(" ".join(values))
    lines.extend(
        [
            "",
            "## Primary changes in percentage points",
            "",
            "Paired percentile intervals from 5,000 stratified family bootstrap draws.",
            "",
        ]
    )
    for k, (lo, hi) in result["experiment"]["primary_bootstrap"]["intervals"].items():
        a, b = (result["reports"][PRIMARY][method][k.lower().replace(" ", "_")] for method in (OLD, NEW))
        lines.append(f"- {k.capitalize()} {100 * (b - a):+.2f} pp [{lo * 100:+.2f}, {hi * 100:+.2f}]")
    lines.extend(["", tables.replace("# Synthetic check-in evaluation", "## Detailed results", 1)])
    report.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--verify", type=Path, help="check the archived decisions, ignoring latency")
    parser.add_argument("--require-release", action="store_true", help="fail on missed release targets")
    args = parser.parse_args()
    result = run()
    if args.verify:
        verify_replay(result, args.verify)
    present(result, args.out)
    gates(result)
    for issue in readiness(result):
        print("::warning::" + issue)
    if args.require_release and readiness(result):
        raise SystemExit("Release blocked. See the paired report.")


if __name__ == "__main__":
    main()
