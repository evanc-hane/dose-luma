"""Fit and select the distress override on train and development files only."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from pathlib import Path

import risk_model
from safety import normalize, risk_eligible, rules

DATA = Path(__file__).resolve().parent / "data"
CS = (0.5, 2.0, 8.0)
THRESHOLDS = (0.1, 0.25, 0.4, 0.55, 0.7, 0.85, 1.0, 1.25, 1.5, 2.0)


def fitting_data():
    """Explicit allowlist. Evaluation files are never opened by the trainer."""
    original = json.loads((DATA / "manifest.json").read_text())
    extra = json.loads((DATA / "risk_manifest.json").read_text())
    rows = {"train": [], "dev": []}
    hashes = {}
    seen = set()
    for split in rows:
        for name in (split, "risk_" + split):
            raw = (DATA / f"{name}.tsv").read_text(encoding="utf-8")
            hashes[name] = hashlib.sha256(raw.encode()).hexdigest()
            if hashes[name] != (original if split == name else extra)[name]:
                raise ValueError(f"Fitting data changed: {name}")
            for r in csv.DictReader(io.StringIO(raw), delimiter="\t"):
                text = normalize(r["transcript"])
                if not text or text in seen or not r["family"]:
                    raise ValueError(f"Invalid or duplicate fitting row: {name}")
                seen.add(text)
                target = int(r["target"]) if "target" in r else int(r["label"] == "Distress")
                if target not in (0, 1):
                    raise ValueError("invalid distress target")
                rows[split].append(dict(transcript=r["transcript"], family=r["family"], target=target))
    if {r["family"] for r in rows["train"]} & {r["family"] for r in rows["dev"]}:
        raise ValueError("overlapping development families")
    return rows, hashes


def fit(train, c, analyzer=risk_model.features):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline

    pipeline = make_pipeline(
        TfidfVectorizer(analyzer=analyzer, binary=True, min_df=2),
        LogisticRegression(C=c, class_weight="balanced", max_iter=500, tol=1e-8, random_state=41),
    )
    return pipeline.fit([r["transcript"] for r in train], [r["target"] for r in train])


def export(pipeline, threshold, metadata):
    vectorizer, lr = pipeline.steps[0][1], pipeline.steps[1][1]
    vocab = {
        key: [round(float(idf), 9), round(float(weight), 9)]
        for key, idf, weight in zip(
            vectorizer.get_feature_names_out(), vectorizer.idf_, lr.coef_[0], strict=True
        )
    }
    data = dict(
        version=risk_model.VERSION,
        vocab=vocab,
        bias=round(float(lr.intercept_[0]), 9),
        threshold=threshold,
        training=metadata,
    )
    data["sha256"] = risk_model.digest(data)
    return data


def train():
    import sklearn

    rows, hashes = fitting_data()
    dev = rows["dev"]
    eligible = [r for r in dev if risk_eligible(rules(r["transcript"]))]
    search = []
    winner = None
    best = None
    for c in CS:
        pipeline = fit(rows["train"], c)
        margins = pipeline.decision_function([r["transcript"] for r in eligible])
        for t in THRESHOLDS:
            flagged = [
                r
                for r, score in zip(eligible, margins, strict=True)
                if risk_model.has_evidence(r["transcript"]) and score >= t
            ]
            tp = sum(r["target"] for r in flagged)
            fp = len(flagged) - tp
            search.append(dict(C=c, threshold=t, extra_tp=tp, extra_fp=fp))
            # Maximize additional recall with no additional dev false alarms.
            # Ties favor stronger regularization, then a stricter margin.
            rank = (tp, -c, t)
            if not fp and tp and (best is None or rank > best):
                best, winner = rank, pipeline
    if best is None:
        raise ValueError("No useful operating point. Keep the rule-only policy.")
    metadata = dict(
        sklearn=sklearn.__version__,
        C=-best[1],
        hashes=hashes,
        train_n=len(rows["train"]),
        dev_n=len(dev),
        eligible=len(eligible),
        eligible_positive=sum(r["target"] for r in eligible),
        grid=search,
    )
    return export(winner, best[2], metadata), winner


def diagnostics(data):
    """Train-only ranking diagnostics, plus a dev ablation at the selected operating point."""
    from sklearn.metrics import average_precision_score
    from sklearn.model_selection import StratifiedGroupKFold

    rows, _ = fitting_data()
    train_rows = rows["train"]
    labels = [r["target"] for r in train_rows]
    groups = [r["family"] for r in train_rows]
    folds = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=41)
    c = data["training"]["C"]
    out = {}
    for name, analyzer in [("lexical", risk_model.lexical), ("lexical + cues", risk_model.features)]:
        scores = [None] * len(labels)
        fold_ap = []
        for fit_idx, valid_idx in folds.split(train_rows, labels, groups):
            if {groups[i] for i in fit_idx} & {groups[i] for i in valid_idx}:
                raise ValueError("family leakage")
            pipeline = fit([train_rows[i] for i in fit_idx], c, analyzer)
            margins = pipeline.decision_function([train_rows[i]["transcript"] for i in valid_idx])
            for i, m in zip(valid_idx, margins, strict=True):
                scores[i] = float(m)
            fold_ap.append(float(average_precision_score([labels[i] for i in valid_idx], margins)))
        out[name] = dict(fold_ap=fold_ap, pooled_ap=float(average_precision_score(labels, scores)))
    dev = rows["dev"]
    pipeline = fit(train_rows, c)
    margins = pipeline.decision_function([r["transcript"] for r in dev])
    for method in ("rules", "unguarded margin", "with evidence"):
        tp = fp = 0
        for r, score in zip(dev, margins, strict=True):
            text = r["transcript"]
            rule = rules(text)
            override = method != "rules" and risk_eligible(rule) and score >= data["threshold"]
            if method == "with evidence":
                override = override and risk_model.has_evidence(text)
            if rule[0] == "Distress" or override:
                tp += r["target"]
                fp += 1 - r["target"]
        out[method] = dict(tp=tp, fp=fp, positives=sum(r["target"] for r in dev), n=len(dev))
    return out


def verify(data, pipeline, path):
    """Allow BLAS rounding differences. Reject stale or inconsistent serving artifacts."""
    model = risk_model.load(path)
    if model is None:
        raise ValueError("Invalid serving artifact")
    artifact = json.loads(path.read_text(encoding="utf-8"))
    if any(artifact[k] != data[k] for k in ("version", "training", "threshold")):
        raise ValueError("Training or operating point changed")
    if model.vocab.keys() != data["vocab"].keys() or abs(model.bias - data["bias"]) > 1e-6:
        raise ValueError("Stale model")
    for key, pair in model.vocab.items():
        if any(abs(a - b) > 1e-6 for a, b in zip(pair, data["vocab"][key], strict=True)):
            raise ValueError("Serving weights differ from retraining")
    texts = [r["transcript"] for split in fitting_data()[0].values() for r in split]
    scores = pipeline.decision_function(texts)
    error = max(abs(model.score(t) - s) for t, s in zip(texts, scores, strict=True))
    if error > 1e-5 or any(
        model.flags(t) != (risk_model.has_evidence(t) and s >= model.threshold)
        for t, s in zip(texts, scores, strict=True)
    ):
        raise ValueError("Serving parity failed")
    print(f"Verified {len(texts)} margins. Max absolute error {error:.3g}.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--export", type=Path, help="explicit destination, omit to check the bundled artifact"
    )
    args = parser.parse_args()
    data, pipeline = train()
    if args.export:
        args.export.write_text(
            json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8"
        )
    verify(data, pipeline, args.export or risk_model.PATH)
    print(f"{len(data['vocab'])} features. Margin cutoff {data['threshold']}.")
    print({k: v for k, v in data["training"].items() if k not in ("hashes", "grid")})
    print(*data["training"]["grid"], sep="\n")


if __name__ == "__main__":
    main()
