# DoseLuma intent evaluation, round two

[Paired tables, matrices and latency](results/round2/REPORT.md) · [Run metadata and row predictions](results/round2/metrics.json) · [First experiment](EVALUATION.md)

**Status.** The primary set yielded 17/20 distress detections. The 90% release target remains unmet. All three misses produced abstentions. Explicit help controls remain important. No patient data, audio, provider requests or notification deliveries were used to estimate these metrics.

## What changed

The previous policy accepted a narrow range of completed actions. Broadening the set of accepted verbs indiscriminately could mistake plans or historical statements for a current dose. [The new policy](../app/backend/safety.py) matches the whole answer against a grammar for ingestion, subject, object, aspect, time and optional adjuncts. An emphatic past action can qualify. A bare acknowledgement cannot. An active medication context and a separate commit-time check are still required for voice writes.

The danger rules cover impaired functions, requests for assistance, acute changes and medication errors. Split contractions in a transcript can provide evidence of incapacity. The completion path never uses fuzzy spelling repair. The rules also recognize additional uncertainty, refusal and deferral constructions.

A second, asymmetric step targets missed distress. Only a positive distress decision can replace the rule result. Explicit symptom denials, recognized danger and whole-answer completion matches bypass this step. A lexical evidence check limits false alarms from unrelated sentences with high model margins. The model never supplies a dose confirmation. The optional provider can still veto a completion or flag danger. Logs distinguish a threshold pass from a rule match or a provider self-report. None is a calibrated probability.

The voice worker and API import the same scorer. If its artifact fails to load, the worker and backend retain the rule path and log a warning. A voice check-in can ask for one clarification and offer a direct help cue. Repeating an ambiguous answer creates no dose record. The safety prompt is a separate interaction safeguard. The benchmark awards no extra credit for a hypothetical second turn.

## Data isolation

1. Replayed the pre-change policy on 226 existing examples. Predictions and abstention flags matched the [published run](results/metrics.json). [The byte-preserved comparator](../app/backend/benchmark/policy_v21.py) has no write path. Its normalized source SHA-256 starts with `3005995d0d61`.
2. The [trainer](../app/backend/benchmark/train_risk.py) explicitly opens the original train and development TSVs plus [risk training](../app/backend/benchmark/data/risk_train.tsv) and [risk development](../app/backend/benchmark/data/risk_dev.tsv). The original five-way labels map to distress versus other for this binary task. New rows have only the binary target. Fitting uses 204 examples across 78 families, including 84 positives. Development has 90 examples across 45 families, including 34 positives.
3. Frozen [policy, trainer and artifact hashes](../app/backend/benchmark/data/release_v3.json) precede the [new synthetic pool](../app/backend/benchmark/data/holdout.tsv). The original historical, challenge and final fixtures were preserved. All three are retrospective regression sets. Their earlier error analysis was already public.
4. The [paired runner](../app/backend/benchmark/round2.py) checks the [pool manifest](../app/backend/benchmark/data/holdout_manifest.json), split hashes, normalized duplicate text and family IDs. A separate near-duplicate screen was specified after reviewing textual similarities and before scoring. It compares each pool text against every fitting or development text. A character SequenceMatcher ratio of at least 0.70, or a token ratio of at least 0.80 with at least three tokens per side after slot normalization, excludes the entire pair. Slots include medication nouns, ingestion verbs, modifiers, articles and meal words. Labels and predictions are absent from the filter.
5. Six of 60 families were quarantined, leaving **108 rows in 54 families**. The report includes the full 120-row pool to expose the effect of filtering. `unseen` is a subset of `holdout`. Never add their denominators. The `index` in each JSON section refers to that split in source order after filtering. Family IDs and the exclusion map allow reconstruction.

The author of the policies also wrote the synthetic examples. This is a post-freeze internal holdout. Semantic overlap, scenario choice and author bias remain possible. File digests detect drift and cannot prove independent authorship. Future development should treat these examples as regression data and use fresh, independently annotated speakers for final evaluation.

## Training and ablations

The binary logistic regression uses class-balanced weights, L2 regularization and LBFGS. Binary term frequencies, smoothed inverse document frequencies and L2 normalization cover words, within-token character 3–5 grams, lexical categories and category pairs. Features require two training documents. Each cross-validation fold fits its vocabulary from scratch. Serving reproduces the dot product using [a standard-library scorer](../app/backend/risk_model.py) and [a JSON artifact](../app/backend/risk_model.json) with 1,889 features. The bundled artifact occupies 64,647 bytes with LF line endings.

Five-fold stratified group cross-validation on training families gave pooled out-of-fold average precision of **0.572** for lexical features and **0.629** with category features. The folds use seed 41 and the development-selected C. This diagnostic measures binary ranking before the rule cascade. Its scores do not estimate whole-system accuracy. Fold-level AP with categories ranged from 0.429 to 0.863.

The search crossed three regularization values with ten raw margin cutoffs. Development selection maximized recovered positives subject to zero additional false alarms. Ties favored a smaller C and then a higher cutoff. The selected C was 8.0 and the cutoff was 0.85. The entire grid is stored under `experiment.risk_model.training.grid`. The cutoff has no probability interpretation.

| Development path | Distress TP / 34 | Distress FP / 56 |
|---|---:|---:|
| Rules alone | 19 | 0 |
| Rules with margin override, no evidence check | 34 | 2 |
| Rules with margin override and evidence check | 33 | 0 |

The evidence check traded one detected development positive for two fewer false alarms. Data design, policy development and threshold selection used this split. These numbers are optimistic.

## Paired comparison

| Dataset | Distress recall | Taken recall | Coverage | Correct accepted | False Taken |
|---|---:|---:|---:|---:|---:|
| Primary, 108 | 7/20 → 17/20 | 2/18 → 14/18 | 29.63% → 74.07% | 30 → 80 | 0 → 0 of 90 |
| Full pool, 120 | 8/24 → 21/24 | 3/24 → 18/24 | 28.33% → 73.33% | 32 → 88 | 0 → 0 of 96 |
| Historical, 100 | 20/20 → 20/20 | 8/20 → 9/20 | 88% → 89% | 87 → 88 | 0 → 0 of 80 |
| Challenge, 76 | 12/12 → 12/12 | 12/12 → 12/12 | 60.53% → 64.47% | 43 → 45 | 0 → 0 of 64 |
| Previous final, 50 | 9/10 → 10/10 | 10/10 → 10/10 | 70% → 72% | 35 → 36 | 0 → 0 of 40 |

![Comparison on the 108-row primary subset](results/round2/unseen.svg)

On the primary subset, new rules alone reached 14/20 distress recall, 14/18 Taken recall and 77/108 coverage. The risk classifier recovered three more distress cases without changing any dose decision. It added no detections on the three old fixtures. The original final-set improvement came from the rules. During a simulated provider outage all local predictions and abstention flags were preserved.

The 108-row comparison increased macro F1 from 0.475 to 0.865 and weighted F1 from 0.485 to 0.862. Accuracy increased from 53/108 to 92/108. The local cascade accepted 80 answers and got all 80 labels right. The 28 abstentions included 12 required rejections, four completed actions, five refusals, four delays and three distress cases. Rejected inputs use the compatibility label `Confused`, which can inflate accuracy. The separate rejection annotation checks whether the system actually withheld a decision. There were zero false Taken decisions among 90 negatives and zero false distress flags among 88 negatives. Small samples cannot establish a zero population error rate.

The [paired intervals](results/round2/REPORT.md#primary-changes-in-percentage-points) use 5,000 family bootstrap draws stratified by reference class. Each draw keeps the same examples for both policies. The 95% percentile interval for the increase in distress recall was +25 to +75 percentage points. Only ten distress families contribute. These intervals describe variation within the authored pool and omit uncertainty from model selection and distribution shift.

Single-pass P50/P95/P99 latency on the primary subset increased from 0.0194/0.0607/0.0910 ms to 0.0369/0.0960/0.1301 ms. These are in-process Windows timings with CPython 3.12.14. The outage stub returns immediately and skips network delays. Timing excludes transcription, model loading, routing and notification work.

## Failure analysis

- Three new distress replies involving breathing, speech or shaking required clarification. No model, feature, rule or cutoff was changed in response to these errors.
- A location or a second clause after a valid ingestion action can make the whole-answer grammar abstain. The original historical labels also accept short acknowledgements. Expanding automatic writes to ambiguous replies would weaken the evidence requirement.
- Challenge selective accuracy declined from 43/46 to 45/49. The four accepted mistakes involved double negation and the boundary between delay and refusal. Challenge accuracy remained 72/76. Extra coverage can introduce new errors.
- No measured result establishes clinical performance, notification receipt or recognition quality from real speech. A next evaluation should include adjudicated ambiguous cases, speaker separation, multi-turn outcomes and false-alert burden per session.

## Reproduction

Use a disposable environment from `app/backend`. The first training command verifies the checked-in model without overwriting it. Its maximum absolute margin difference from scikit-learn was 2.15e-9 across 294 fitting and development rows. The paired runner checks all saved labels, decisions, abstentions and fallback flags. It ignores timing variation.

```bash
uv sync --locked --group eval
uv run --locked --group eval python -m benchmark.train_risk
uv run --locked --group eval python -m benchmark.round2 --out ../../tmp/eval/round2 --verify ../../docs/results/round2/metrics.json
uv run --locked --group eval python -m unittest discover -s tests -v
uv run --locked --extra agent python -m unittest discover -s ../agent -v
```

Use `python -m benchmark.train_risk --export ../../tmp/candidate.json` from the evaluation environment to write a candidate in an existing scratch directory. Keep the archived release unchanged. The standard CI path enforces the existing regression gates, rejects false completions, checks local and outage equivalence and surfaces release blockers. **Adding `--require-release` to the paired runner currently exits with status 1** because both the full pool and primary distress recall fall short of 90%.
