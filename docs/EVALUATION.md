# First intent evaluation

This page archives policy 2.1. See [the second experiment](ROUND2.md) for the current policy, its independent evaluation protocol and outstanding release blockers. The original final split now serves as regression data.

[Full report](results/REPORT.md) · [JSON predictions and configuration](results/metrics.json) · [First pass before the ASR fix](results/first_pass.json)

## Question

When a check-in sounds like a confirmation, how often does the system mark a non-completion as `Taken`? A false confirmation can suppress follow-up. A missed distress signal can prevent escalation. Accuracy alone conceals both failures.

The benchmark measures classification of a single English transcript. It cannot observe ingestion, audio quality, medication identity, provider availability or whether a caregiver receives an alert. Integration tests cover database effects separately.

## Data and split discipline

| Split | n | Use |
|---|---:|---|
| [Training](../app/backend/benchmark/data/train.tsv) | 60 | Fit the vectorizer and logistic regression, 12 examples per class |
| [Development](../app/backend/benchmark/data/dev.tsv) | 20 | Select regularization by macro F1 |
| [Historical](../app/backend/tests/fixtures/intent_dialogues_100.json) | 100 | Unchanged, previously inspected regression set |
| [Challenge](../app/backend/benchmark/data/challenge.tsv) | 76 | Negation, temporal conflict, fragments, speech-like spelling, mixed intents, unrelated objects and quoted text |
| [Final](../app/backend/benchmark/data/final.tsv) | 50 | Ten new families, ten cases per class, scored after freezing policy 2.1 |

Each new TSV row has a label, family and utterance. Paraphrases within a template stay in one split. The loader rejects duplicate normalized text, shared family IDs, missing classes and changes to the [SHA-256 manifest](../app/backend/benchmark/data/manifest.json). The historical file has no template annotations. The earlier small and literature fixtures are excluded from fitting and selection.

The same author designed the policy and synthetic data. Family identifiers are manually assigned, so semantic overlap and author bias remain possible. The final set was authored after the challenge review. It was withheld from fitting and tuning. Its small number of families limits effective sample size. Future policy changes should use another independently authored or speaker-separated test set.

### Annotation conventions

- `Taken` requires a completed current action. The legacy fixture retains its original broader labels.
- `Delayed` includes a plan, an uncompleted action or a pending dose without an explicit refusal. `Refused` requires an actual decline.
- `Confused` covers explicit uncertainty and acts as the compatibility label for unsupported or ambiguous input. An abstention carries a separate flag. It does not create a confusion alert.
- `Distress` overrides a completion. Silence is generated outside the utterance classifier.

## Comparators

The original comparator reproduces the lexical function from `74d0924`. It has no write access. The guarded comparator uses whole-answer completion patterns and ordered safety checks.

The scikit-learn 1.7.2 pipeline uses character n-grams within word boundaries (3–5), TF-IDF and multinomial logistic regression with L2 regularization, LBFGS, 500 maximum iterations and seed 41. All three values of C (0.25, 1 and 4) tied at 0.6500 development macro F1. The first candidate won the tie. No challenge or final examples entered the vocabulary or fit. This small baseline measures how far lexical similarity carries the task. It is never connected to the write path.

The outage experiment substitutes an immediate unavailable response for the model call and executes the actual hybrid decision policy. Deterministically detected distress bypasses the model. A separate test injects network errors and timeouts. Outage timing excludes network wait.

The optional provider experiment makes separate requests for LLM-only and hybrid paths. A malformed or missing pure-model prediction goes in the `Unavailable` column and counts as wrong. Hybrid fallback and policy rejections are counted. Model confidence is a self-report. The 0.8 filter is a policy setting with no calibration evidence. Rule scores are binary match indicators.

## Results and errors

| Set | Original accuracy | Guarded accuracy | Original → guarded false Taken | Guarded distress recall | Guarded coverage |
|---|---:|---:|---:|---:|---:|
| Historical | 99/100 | 87/100 | 0/80 → 0/80 | 20/20 | 88/100 |
| Challenge, first pass | 29/76 | 71/76 | 33/64 → 0/64 | 11/12 | 45/76 |
| Challenge, regression after review | 29/76 | 72/76 | 33/64 → 0/64 | 12/12 | 46/76 |
| Final | 32/50 | 45/50 | 8/40 → 0/40 | 9/10 | 35/50 |

The challenge exposed a spoken-digit emergency number that policy 2 missed. Version 2.1 handles mixed spoken and numeric digits, expands danger terms and removes an ambiguous object from the completion grammar. The first-pass report predates that change. No labels were edited. The updated challenge score measures regression on known examples.

The historical `Taken` recall fell to 8/20. Phrases such as “Yes I did” lack an explicit action. On the final set, all 35 accepted predictions were correct. Fifteen replies required clarification. Ten were labelled `Confused`, so the five-class score counts those ten as correct. Among the five remaining abstentions were three refusals, one delay and a distress description involving balance. The missed distress case is a material limitation. Zero false confirmations in 40 negatives provides little evidence about rare real-world cases.

## Definitions

- Accuracy uses the returned compatibility label across all rows. Precision, recall and F1 use unrounded counts and zero for undefined class scores. Macro F1 averages the five F1 values. Weighted F1 weights by reference support.
- False Taken rate divides false positives for `Taken` by all non-`Taken` examples. Distress recall divides detected distress by reference distress.
- Coverage is the fraction without an abstention. Selective accuracy is accuracy among those accepted, undefined at zero coverage. Accepted explicit confusion can still request clarification.
- Fallback rate divides attempted but rejected or unavailable model outputs by all rows, including priority bypasses in the denominator. A disagreement veto also counts.
- Latencies use `perf_counter_ns` around one prediction per row. P50, P95 and P99 use nearest rank. They include per-row vectorization and exclude training, file I/O, HTTP routing, database writes and speech. The checked-in run used Windows and CPython 3.12.14. Repeated timings vary.

## Reproduction

The general harness now uses the current policy. To replay the frozen 2.1 decision path, use [the paired harness](ROUND2.md#reproduction). For the current five-class baselines, from `app/backend` run `uv sync --locked --group eval` and then

```bash
uv run --locked --group eval python -m benchmark.intent --output ../../tmp/eval/metrics.json --report-dir ../../tmp/eval
```

The report generator writes Markdown and three SVG charts. The JSON stores zero-based row indices, predictions, abstentions, fallback flags, times, configuration and data hashes. Join indices to the corresponding file in source order. `--rules-only` omits training. `--include-llm` explicitly enables provider traffic, which may incur charges. `--model` overrides the configured model for that run. No live model was used for the published tables.

The original 85% historical accuracy and 90% distress recall floors remain. CI also requires zero false Taken errors on these fixtures, at least 50% coverage and at least 50% Taken recall on the new sets for guarded rules and simulated outages. This prevents universal abstention from passing. The older JSON files under `app/backend/benchmark/json` are historical artifacts.
