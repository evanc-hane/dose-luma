# DoseLuma | Voice Medication Check-ins & Intent Classification

[**Evaluation report**](docs/results/round2/REPORT.md) · [**Try it offline**](#try-the-classifier-offline) · [Training](app/backend/benchmark/train_risk.py) · [Voice agent](app/agent/voice_agent.py) · [API](app/backend/routes/adherence.py) · [Tests](app/backend/tests/test_safety.py) · [Architecture](docs/ARCHITECTURE.md)

**“I took it, but I need help.” What should a voice assistant record?**
DoseLuma flags the request for help and leaves the dose unconfirmed.
This SwiftUI prototype connects medication reminders on iPhone, Apple Watch and Mac
to a LiveKit voice agent and a FastAPI backend.

**DoseLuma detected 17 of 20 distress cases, up from 7.** Revised rules caught
seven more cases and a local [TF-IDF classifier](app/backend/risk_model.py) added three.
In the 90 cases where a dose should remain unconfirmed, both versions made
**zero false confirmations**.

*[Synthetic English check-ins](docs/ROUND2.md#data-isolation) · 108 replies in 54 families · Text only · No clinical validation*

![Distress recall rose from 7 of 20 with the previous policy to 14 with revised rules and 17 with the local classifier. The target was 18.](docs/distress-recall.svg)

*Each square represents one distress case. Three went to clarification, leaving recall one case short of the 90% target.*

- **To inspect a decision**, [try the classifier offline](#try-the-classifier-offline).
  Compare “I'll take it now” with “I just took my tablet.” No API key or database is required.
- **To check the results**, open the [paired comparison](docs/results/round2/REPORT.md)
  and follow the `unseen` rows into the [prediction log](docs/results/round2/metrics.json).

## When a reply changes the medication record

| Spoken reply | Local decision | What happens next |
| --- | --- | --- |
| “I'll take it now.” | `Delayed` | Leave the dose pending. |
| “I just took my tablet.” | `Taken` | Check the medication and daily record before saving. |
| “I think I took it.” | Abstain | Ask for clarification and leave the dose unconfirmed. |
| “I took it, but I need help.” | `Distress` | Prioritize the caregiver alert and skip the dose update. |

**The model can flag danger. Only explicit evidence can authorize a voice confirmation.**
The [LiveKit worker](app/agent/voice_agent.py) matches tool arguments to the latest
completed speech transcript and a recent medication lookup. The [backend](app/backend/checkins.py)
checks the transcript again before writing. An optional LLM can block a conflicting
confirmation, but its confidence score cannot authorize one.

[Decision rules](app/backend/safety.py) · [Voice and fallback diagrams](docs/ARCHITECTURE.md) · [Voice tests](app/agent/test_voice.py)

## What the classifier added

The [training pipeline](app/backend/benchmark/train_risk.py) uses scikit-learn to fit
class-weighted logistic regression on 204 examples and selects a decision threshold on 90 development
examples. The model combines word and character TF-IDF features with symptom and
urgency cues. The code and weights were frozen before the new test replies were written.

| Same 108 replies | Previous policy | Revised rules | Rules + local ML |
| --- | ---: | ---: | ---: |
| Distress detected | 7/20 | 14/20 | **17/20** |
| Completed doses recognized | 2/18 | 14/18 | **14/18** |
| False dose confirmations | 0/90 | 0/90 | **0/90** |
| Coverage | 29.63% | 71.30% | **74.07%** |
| Macro F1 | 0.475 | 0.839 | **0.865** |

**The rules account for the entire gain in completed-dose recall.** The model
caught three more distress cases without changing any dose decisions. During a
simulated provider outage, every local decision and abstention stayed the same.

Coverage measures how often the system made a decision. DoseLuma classified
**80 of 108 replies** without abstaining and got all 80 right. Of the 28 abstentions, 12 were intended
rejections and 16 were missed decisions, including the three distress cases.

[Experiment design](docs/ROUND2.md) · [Grouped cross-validation](docs/ROUND2.md#training-and-ablations) · [Training data](app/backend/benchmark/data/risk_train.tsv) · [Evaluation code](app/backend/benchmark/round2.py)

<details>
<summary>Check data separation, uncertainty and results on earlier test sets</summary>

The same author designed the policy and the synthetic examples. Before scoring,
a text similarity check excluded six entire families from the
[120-reply pool](app/backend/benchmark/data/holdout.tsv). The remaining 108 replies
form the primary subset. The two sets overlap.

Across 5,000 paired bootstrap samples grouped by family, the estimated increase
in distress recall was **50 percentage points** with a 95% interval of **25 to 75 points**.
Only ten distress families contributed. The experiment does not measure speech
recognition errors, caregiver response or performance with real patients.

![Comparison of completion recall, distress recall, false confirmations and coverage across four policies](docs/results/round2/unseen.svg)

On the original 100 examples, completed-dose recall moved from 8/20 to 9/20.
Some historical labels accept a bare acknowledgement. On the older challenge
set, coverage rose from 60.53% to 64.47% while accuracy among accepted answers
fell from 93.48% to 91.84%. Double negation remains a source of error.

The API returns `Confused` for both explicit uncertainty and unsupported input.
Check `abstained` before interpreting that label. Five-class accuracy counts
12 intended rejections as correct, which brings the total to 92/108.

[First experiment](docs/EVALUATION.md) · [Confidence intervals](docs/results/round2/REPORT.md#primary-changes-in-percentage-points) · [Failure analysis](docs/ROUND2.md#failure-analysis)

</details>

## From model training to a saved check-in

**The voice worker and API share a 63 KiB model.** The [Python scorer](app/backend/risk_model.py)
loads 1,889 features from [JSON](app/backend/risk_model.json) without importing
scikit-learn. Across 294 training and development examples, its largest absolute
score difference from scikit-learn was **2.15 × 10⁻⁹**. The scores are uncalibrated
decision margins.

**Sixteen concurrent attempts produced one dose record** in the
[SQLite integration test](app/backend/tests/test_safety.py). A single
[transaction](app/backend/checkins.py) saves the update, audit entry and retry
receipt together. A retried request with the same idempotency key returns the
original result even after a restart.

**Users confirm the scan before saving.** The [SwiftUI review screen](app/doseluma_swift/ios/DoseLuma/Views/AddMedicationView.swift)
keeps the strength and instructions editable after Apple Vision OCR. Authorized
caregivers can view alerts, and an explicit help button bypasses speech recognition.

[Engineering review](docs/REVIEW.md) · [Database migration and rollback](docs/MIGRATION.md) · [Apple verification checklist](docs/REVIEW.md#apple-verification-checklist)

## Run the project

[![Backend CI](https://github.com/evanc-hane/dose-luma/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/evanc-hane/dose-luma/actions/workflows/ci.yml)

### Try the classifier offline

From the repository root with Python 3.12, start an interactive session.

```bash
cd app/backend
python -i -c "from safety import decide"
```

```pycon
>>> decide("I'll take it now.")
('Delayed', 'pending', False)
>>> decide("I just took my tablet.")
('Taken', 'explicit_completion', False)
>>> decide("I think I took it.")
('Confused', 'unclear', True)
>>> decide("I took it, but I need help.")
('Distress', 'danger', False)
>>> decide("My hands are shaking uncontrollably.")
('Distress', 'distress_margin', False)
```

The tuple contains the intent, the reason and whether the classifier abstained.
The last reply exercises the learned model. This demo only classifies text.
Type `exit()` to leave the session.

<details>
<summary>Reproduce the benchmarks and run the backend and voice tests</summary>

From `app/backend`, use [uv](https://docs.astral.sh/uv/) with Python 3.12,
a disposable database and no provider credentials. Set `PYTHON_DOTENV_DISABLED=1`
to skip local environment files.

```bash
uv sync --locked --group eval
uv run --locked --group eval python -m unittest discover -s tests -v
uv run --locked --group eval python -m benchmark.intent --output ../../tmp/eval/metrics.json --report-dir ../../tmp/eval
uv run --locked --group eval python -m benchmark.train_risk
uv run --locked --group eval python -m benchmark.round2 --out ../../tmp/eval/round2 --verify ../../docs/results/round2/metrics.json
uv run --locked --extra agent python -m unittest discover -s ../agent -v
```

Open `tmp/eval/round2/REPORT.md` from the repository root. The default run
makes no provider calls. The [CI workflow](.github/workflows/ci.yml) checks
fixture hashes, model parity, regression gates, archived predictions and image
builds. Adding `--require-release` to the paired benchmark currently returns
a nonzero exit code because distress recall falls below 90%.

[Reproduction notes](docs/ROUND2.md#reproduction) · [Optional provider evaluation](docs/EVALUATION.md#reproduction)

</details>

<details>
<summary>System architecture, API setup, voice stack and Apple clients</summary>

### System architecture

```mermaid
flowchart LR
    Watch[Apple Watch] <-->|WatchConnectivity| Phone[iPhone / Vision]
    Phone <-->|REST and WebSocket| API[FastAPI]
    Mac[macOS coordinator] <-->|REST and WebSocket| API
    API <--> DB[(SQLite WAL)]
    Jobs[APScheduler] --> API
    API -->|Dispatch| LK[LiveKit]
    Phone <-->|WebRTC| LK
    Mac <-->|WebRTC| LK
    LK <--> Worker[ALI worker]
    Worker <-->|Authenticated tools| API
    Worker <--> Speech[STT / LLM / TTS]
    API -.->|Optional| Classifier[OpenAI-compatible classifier]
    API --> Alerts[In-app alerts and optional delivery]
```

One backend process owns one scheduled voice profile. Additional profiles have
private snapshots. Patients can grant or revoke caregiver access. A separate
service credential authenticates the voice worker.

### Start the API

From the repository root, use a fresh checkout or set `DOSELUMA_DB_PATH` to a
new file before startup. The server applies the additive schema migration.

```bash
cd app/backend
uv sync --locked --no-dev
uv run --locked --no-dev uvicorn index:app --host 127.0.0.1 --port 8801
```

Open [Swagger UI](http://127.0.0.1:8801/docs). Check `/api/health` for liveness
and `/api/ready` for SQLite and scheduler readiness.

1. Create a synthetic patient with `POST /api/auth/register`. Provide a username,
   display name, role and a unique test password of at least ten characters.
2. Keep the returned token private and supply it in `x-user-token`. Use `PUT /api/reminders`
   to save a demo medication with an ID, name and 24-hour time.
3. Send `POST /api/intent/classify` with `use_llm` set to `false`, the medication
   ID and a transcript. Inspect `applied.action` and `GET /api/adherence`.
   Reuse the same `Idempotency-Key` when retrying an event.

### Optional voice stack

From the repository root, copy `.env.example` to a local `.env` and set a
random shared `DOSELUMA_AGENT_TOKEN` on the backend and worker. Configure
providers only when you intend to send audio or text to them. The default
routes use ElevenLabs and Cerebras. Keep LiveKit on a trusted test network.

```bash
docker compose up --build livekit backend agent
```

Without Compose, run `uv sync --locked --extra agent` and then
`uv run --locked --extra agent python ../agent/voice_agent.py dev` from
`app/backend`. Provide a reachable LiveKit server. Compose stores SQLite
data in the `doseluma-data` volume.

### Apple clients

Open `app/doseluma_swift/DoseLuma.xcodeproj` on macOS. Configure signing,
the backend host in `ios/DoseLuma-IOS-Info.plist` and a reachable `LIVEKIT_NODE_IP`
for a physical device. Use a synthetic profile. Windows validation covered
Swift syntax only. Xcode builds and device tests remain outstanding.

### Deployment limits

The household prototype cannot verify ingestion, prescribe treatment or
guarantee emergency assistance. The server uses household-local dates and
one daily lock per medication ID. Only the first linked reminder window
participates in voice scheduling. Snapshot conflicts require review.
External notifications and escalation timers lack a durable outbox.

Future evaluation needs consented speech, speaker-separated splits and
independent annotation. Deployment also requires stronger enrollment,
revocable sessions, protected storage, TLS and delivery recovery tests.

</details>

DoseLuma builds on earlier course work. [Project history](docs/UPSTREAM_SYNC.md) · [Evan Cui](https://github.com/evanc-hane) · [MIT license](LICENSE)
