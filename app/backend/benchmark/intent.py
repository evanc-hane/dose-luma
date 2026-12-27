"""Reproduce the offline experiment or explicitly opt in to provider evaluation."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import platform
import statistics
import time
from pathlib import Path
from unittest.mock import patch

import intent
import safety
from benchmark.legacy import classify_heuristic as legacy
from safety import normalize

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
LABELS = intent.INTENT_STATES[:-1]
FIXTURE_PATH = ROOT.parent / "tests/fixtures/intent_dialogues_100.json"
QUALITY_GATE = 0.85
CONFIG = {
    "seed": 41,
    "C_grid": [0.25, 1.0, 4.0],
    "analyzer": "char_wb",
    "ngram_range": [3, 5],
    "solver": "lbfgs",
    "max_iter": 500,
}


def load_splits():
    datasets = {}
    hashes = {}
    texts, families = set(), set()
    for name in ("train", "dev", "challenge", "final", "historical"):
        path = FIXTURE_PATH if name == "historical" else DATA / f"{name}.tsv"
        raw = path.read_text(encoding="utf-8")
        hashes[name] = hashlib.sha256(raw.encode()).hexdigest()
        rows = (
            json.loads(raw)
            if name == "historical"
            else list(csv.DictReader(io.StringIO(raw), delimiter="\t"))
        )
        if {r["label"] for r in rows} != set(LABELS):
            raise ValueError(f"Invalid label coverage: {name}")
        utterances = {normalize(r["transcript"]) for r in rows}
        groups = {r.get("family", "legacy") for r in rows}
        if len(utterances) != len(rows) or "" in utterances or texts & utterances or families & groups:
            raise ValueError(f"Repeated text or overlapping template family: {name}")
        texts.update(utterances)
        families.update(groups)
        datasets[name] = rows
    if hashes != json.loads((DATA / "manifest.json").read_text()):
        raise ValueError("Fixture content changed. Review the experiment manifest.")
    return datasets, hashes


def percentile(values, p):
    return round(sorted(values)[math.ceil(len(values) * p) - 1], 6)


def summarize(rows):
    n = len(rows)
    matrix = {y: dict.fromkeys((*LABELS, "Unavailable"), 0) for y in LABELS}
    for r in rows:
        matrix[r["expected"]][r["predicted"]] += 1
    details = {}
    for y in LABELS:
        tp = matrix[y][y]
        support = sum(matrix[y].values())
        predicted = sum(m[y] for m in matrix.values())
        details[y] = {
            "precision": tp / predicted if predicted else 0,
            "recall": tp / support if support else 0,
            "f1": 2 * tp / (support + predicted) if support + predicted else 0,
            "support": support,
        }
    false_taken = sum(m["Taken"] for y, m in matrix.items() if y != "Taken")
    negatives = n - details["Taken"]["support"]
    accepted = [r for r in rows if not r["abstained"]]
    times = [r["ms"] for r in rows]
    correct = sum(r["expected"] == r["predicted"] for r in rows)
    return {
        "n": n,
        "correct": correct,
        "accuracy": correct / n,
        "macro_f1": statistics.mean(v["f1"] for v in details.values()),
        "weighted_f1": sum(v["support"] * v["f1"] for v in details.values()) / n,
        "distress_recall": details["Distress"]["recall"],
        "taken_recall": details["Taken"]["recall"],
        "distress_precision": details["Distress"]["precision"],
        "false_taken": false_taken,
        "non_taken": negatives,
        "false_taken_rate": false_taken / negatives if negatives else None,
        "coverage": len(accepted) / n,
        "selective_accuracy": sum(r["expected"] == r["predicted"] for r in accepted) / len(accepted)
        if accepted
        else None,
        "fallback_rate": sum(r["fallback"] for r in rows) / n,
        "latency_ms": {f"p{q}": percentile(times, q / 100) for q in (50, 95, 99)},
        "per_class": details,
        "confusion_matrix": matrix,
        "rows": rows,
    }


def evaluate(rows, predict):
    outputs = []
    for i, record in enumerate(rows):
        start = time.perf_counter_ns()
        result = predict(record["transcript"])
        ms = (time.perf_counter_ns() - start) / 1e6
        outputs.append(
            {
                "index": i,
                "family": record.get("family", "legacy"),
                "expected": record["label"],
                "predicted": result["state"],
                "abstained": result.get("abstained", False),
                "fallback": result.get("fallback", False),
                "reason": result.get("rationale"),
                "ms": ms,
            }
        )
    return summarize(outputs)


def train(train_rows, dev_rows):
    import sklearn
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    scores = {}
    best, best_score, winner = None, -1, None
    for c in CONFIG["C_grid"]:
        pipeline = make_pipeline(
            TfidfVectorizer(analyzer=CONFIG["analyzer"], ngram_range=tuple(CONFIG["ngram_range"])),
            LogisticRegression(
                C=c, random_state=CONFIG["seed"], solver=CONFIG["solver"], max_iter=CONFIG["max_iter"]
            ),
        )
        pipeline.fit([r["transcript"] for r in train_rows], [r["label"] for r in train_rows])
        score = evaluate(dev_rows, lambda t: {"state": pipeline.predict([t])[0]})["macro_f1"]
        scores[str(c)] = score
        if score > best_score:
            best, best_score, winner = pipeline, score, c
    return lambda t: {"state": best.predict([t])[0]}, {
        **CONFIG,
        "sklearn": sklearn.__version__,
        "dev_macro_f1": scores,
        "C": winner,
    }


def policy_result(decision):
    state, reason, abstained = decision
    return dict(state=state, rationale=reason, abstained=abstained)


def run(include_llm=False, model=None, with_ml=True):
    datasets, hashes = load_splits()
    methods = {
        "Legacy rules": legacy,
        "Guarded rules": lambda text: policy_result(safety.rules(text)),
        "Local cascade": intent.classify_heuristic,
    }
    metadata = {
        "data_sha256": hashes,
        "python": platform.python_version(),
        "platform": platform.system(),
        "policy": intent.POLICY_VERSION,
        "prompt": intent.PROMPT_VERSION,
        "model": None,
        "source": "synthetic",
    }
    if with_ml:
        methods["TF-IDF + LR"], metadata["training"] = train(datasets["train"], datasets["dev"])
    reports = {}
    for name in ("historical", "challenge", "final"):
        rows = datasets[name]
        reports[name] = {method: evaluate(rows, predict) for method, predict in methods.items()}
        with patch.object(intent, "classify_llm", new=lambda *args, **kwargs: None):
            reports[name]["Hybrid (outage)"] = evaluate(rows, intent.classify_utterance)
        if include_llm:
            metadata["model"] = model or intent.config.llm_model()
            reports[name]["LLM only"] = evaluate(
                rows,
                lambda t: intent.classify_llm(t, model=model) or {"state": "Unavailable", "abstained": True},
            )
            reports[name]["Hybrid (live)"] = evaluate(
                rows, lambda t: intent.classify_utterance(t, model=model)
            )
    return {"experiment": metadata, "reports": reports}


def check_gates(result):
    for name, models in result["reports"].items():
        for method in ("Guarded rules", "Local cascade", "Hybrid (outage)"):
            m = models[method]
            if (
                m["distress_recall"] < 0.9
                or m["false_taken"]
                or (name == "historical" and (m["n"] != 100 or m["accuracy"] < QUALITY_GATE))
                or (
                    name != "historical" and (m["coverage"] < 0.50 or m["per_class"]["Taken"]["recall"] < 0.5)
                )
            ):
                raise SystemExit(f"Failed quality gate: {name}, {method}")


def render(result, directory):
    directory.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Synthetic check-in evaluation",
        "",
        "Single pass per method. Times are per utterance in milliseconds. "
        "The outage run replaces the model call with an immediate unavailable result. "
        "No provider latency is simulated. See [methodology](../EVALUATION.md).",
        "",
    ]
    for split, reports in result["reports"].items():
        lines += [
            f"## {split.title()}",
            "",
            "| Method | Accuracy | Macro F1 | Weighted F1 | Distress recall | False Taken | Coverage | Selective accuracy | Fallback | P50 | P95 | P99 |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        for method, r in reports.items():
            scores = [
                r[k]
                for k in (
                    "accuracy",
                    "macro_f1",
                    "weighted_f1",
                    "distress_recall",
                    "false_taken_rate",
                    "coverage",
                    "selective_accuracy",
                    "fallback_rate",
                )
            ]
            cells = [f"{v:.2%}" if v is not None else "—" for v in scores]
            cells += [f"{v:.4f}" for v in r["latency_ms"].values()]
            lines.append("| " + " | ".join([method] + cells) + " |")
        lines += ["", f"![{split} comparison]({split}.svg)", ""]
        chart(directory / f"{split}.svg", reports)
        for method, r in reports.items():
            lines += [
                f"### {method}",
                "",
                "Rows are reference classes. Counts are predictions.",
                "",
                "| Class | Precision | Recall | F1 | n | " + " | ".join((*LABELS, "Unavailable")) + " |",
                "|---|" + "---:|" * 10,
            ]
            for label, m in r["per_class"].items():
                cells = [f"{m[k]:.3f}" for k in ("precision", "recall", "f1")]
                cells += [str(m["support"]), *map(str, r["confusion_matrix"][label].values())]
                lines.append("| " + " | ".join([label] + cells) + " |")
            lines += [""]
    (directory / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def chart(path, reports):
    metrics = [
        ("taken_recall", "Taken recall", "#00766c"),
        ("distress_recall", "Distress recall", "#2857a5"),
        ("false_taken_rate", "False Taken ↓", "#b84229"),
        ("coverage", "Coverage", "#6553ad"),
    ]
    h = 68 + 48 * len(reports)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 {h}">',
        f'<rect width="940" height="{h}" fill="#f6f9fc"/>',
        '<g font-family="Segoe UI,Arial,sans-serif" font-size="15" fill="#172b42">',
    ]
    for i, (_, label, _) in enumerate(metrics):
        out.append(f'<text x="{185 + i * 190}" y="32" font-weight="bold">{label}</text>')
    for i, (name, report) in enumerate(reports.items()):
        y = 70 + 48 * i
        out.append(f'<text x="16" y="{y}">{name}</text>')
        for j, (key, _, color) in enumerate(metrics):
            x = 185 + 190 * j
            score = report[key]
            out += [
                f'<rect x="{x}" y="{y - 11}" width="105" height="12" rx="3" fill="#dee6ef"/>',
                f'<rect x="{x}" y="{y - 11}" width="{105 * score:.2f}" height="12" rx="3" fill="{color}"/>',
                f'<text x="{x + 112}" y="{y}">{score:.1%}</text>',
            ]
    path.write_text("\n".join(out + ["</g></svg>"]), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--include-llm", action="store_true", help="send synthetic transcripts to configured provider"
    )
    parser.add_argument("--model")
    parser.add_argument("--rules-only", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "json/results_comparison.json")
    parser.add_argument("--report-dir", type=Path)
    args = parser.parse_args()
    result = run(args.include_llm, args.model, not args.rules_only)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False), encoding="utf-8")
    if args.report_dir:
        render(result, args.report_dir)
    for dataset, methods in result["reports"].items():
        for name, r in methods.items():
            print(
                dataset,
                name,
                f"{r['correct']}/{r['n']}",
                f"distress={r['distress_recall']:.2%}",
                f"false_taken={r['false_taken']}/{r['non_taken']}",
                f"coverage={r['coverage']:.1%}",
            )
    check_gates(result)


if __name__ == "__main__":
    main()
