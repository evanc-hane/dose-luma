# DoseLuma

[![Backend CI](https://github.com/evanc-hane/dose-luma/actions/workflows/ci.yml/badge.svg)](https://github.com/evanc-hane/dose-luma/actions/workflows/ci.yml)

A medication check-in prototype for one household. DoseLuma combines a SwiftUI app, Apple Watch companion and macOS coordinator with a FastAPI service and a LiveKit voice agent called ALI.

**“I'll take it now” describes a plan. “I just took my tablet” describes a completed action.** Confusing these replies changes an adherence record. DoseLuma treats speech recognition, intent prediction and permission to write as separate decisions.

[Evaluation report](docs/results/round2/REPORT.md) · [System design](docs/ARCHITECTURE.md) · [Engineering review](docs/REVIEW.md) · [Upgrade and rollback](docs/MIGRATION.md)

## What the prototype does

- Scan a medication label with Apple Vision, review the extracted strength and instructions, then confirm the entry. Pill appearance matching uses heuristics.
- Schedule check-ins and record explicit confirmations on iPhone or Apple Watch. The Mac shares the SwiftUI services.
- Run a voice check-in with a configurable STT, language model and TTS pipeline. Ask for clarification when evidence is insufficient.
- Show authorized caregivers alerts for distress, uncertainty, missed reminders and possible duplicate doses. An explicit help button bypasses the speech pipeline. Outbound notifications are optional.

Use synthetic examples in an isolated environment. This prototype cannot verify ingestion, prescribe medication or guarantee emergency assistance.

## System architecture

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

One backend process owns a single scheduled voice profile. Additional profiles have private snapshots. A patient can grant and revoke access using a caregiver's profile ID. A separate service credential authenticates the worker.

## Intent inference

The English policy recognizes `Taken`, `Refused`, `Delayed`, `Confused` and `Distress`. Only the silence watchdog can request `NoResponse`. The API retains the five-class contract and adds `abstained`, `confidence_kind`, a reason code and fallback metadata.

1. Run local danger rules first. On eligible replies, a small TF-IDF logistic model can also flag distress before any remote call.
2. Require explicit completion in the current check-in. Quotes, questions, past events, plans and isolated acknowledgements cannot authorize a dose.
3. Validate optional model output against a strict schema. A disagreement can block a completion. A model score alone cannot grant one.
4. Resolve the medication, then commit the transition, audit metadata and optional retry receipt together. Ambiguous check-ins can return `action=clarify`.

The worker binds reports to a recent completed user turn and the earlier duty lookup. Both processes load the same read-only model weights. Ambiguous answers during an active voice check-in get one follow-up without extending the original deadline. [Voice and fallback diagrams](docs/ARCHITECTURE.md) show both paths.

## Model comparison

**Can we catch more requests for help without letting a model mark a dose as taken?** The current policy uses a whole-utterance grammar to recognize completion. A separate binary classifier can raise a distress flag. It cannot authorize any other transition.

The primary comparison uses **108 synthetic English replies in 54 families**. Both versions saw the same inputs. The code and weights were frozen before the new examples were written. A text-only similarity screen excluded six families from the 120-row pool before scoring. The same author designed the system and examples.

| Method | Macro F1 | Taken recall | Distress recall | False Taken | Coverage | Correct among accepted |
|---|---:|---:|---:|---:|---:|---:|
| Previous policy 2.1 | 0.475 | 2/18 | 7/20 | 0/90 | 29.63% | 30/32 |
| Policy 3.0 rules alone | 0.839 | 14/18 | 14/20 | 0/90 | 71.30% | 77/77 |
| Rules and local distress model | 0.865 | 14/18 | 17/20 | 0/90 | 74.07% | 80/80 |
| Hybrid during a simulated provider outage | 0.865 | 14/18 | 17/20 | 0/90 | 74.07% | 80/80 |

![Paired synthetic evaluation](docs/results/round2/unseen.svg)

**The 90% distress recall target remains unmet.** Three distress cases went to clarification. The model recovered three cases beyond the rules alone. It produced no additional false distress flags on these examples. The 28 abstentions include 12 cases explicitly marked for clarification. The five-class accuracy of 92/108 counts these as correct through the compatibility label `Confused`.

Results depend on the wording distribution. On the original 100 examples, Taken recall increased from 8/20 to 9/20. Bare acknowledgements still require confirmation. On the older challenge set, coverage increased from 60.53% to 64.47% while accuracy among accepted replies fell from 93.48% to 91.84%. These measurements cover text classification only. Audio, real patients and a live provider were outside this experiment.

[Method and error analysis](docs/ROUND2.md) · [All splits and latency](docs/results/round2/REPORT.md) · [Prediction traces](docs/results/round2/metrics.json) · [First experiment and five-class baselines](docs/EVALUATION.md)

## Quick start

Use Python 3.12 and [uv](https://docs.astral.sh/uv/). Start in the repository root. Use a fresh checkout or set `DOSELUMA_DB_PATH` to a new file before starting the service. Startup applies the additive schema migration.

```bash
cd app/backend
uv sync --locked --no-dev
uv run --locked --no-dev uvicorn index:app --host 127.0.0.1 --port 8801
```

Open [Swagger UI](http://127.0.0.1:8801/docs). Liveness is at `/api/health` and SQLite plus scheduler readiness at `/api/ready`. No model credentials are needed for the rule path.

1. Create a synthetic patient with `POST /api/auth/register`. Supply a username, display name, role and a unique test password of at least ten characters. Keep the returned session token private.
2. Supply the token in `x-user-token` on protected endpoints. Use `PUT /api/reminders` to save a demo medication with an explicit ID, name and 24-hour time.
3. Send `POST /api/intent/classify` with `use_llm` set to `false`, that medication ID and a transcript. Check `applied.action`, then inspect `GET /api/adherence`. Reuse the same `Idempotency-Key` when retrying the same event.

### Optional voice stack

From the repository root, copy `.env.example` to a local `.env`. Set a random shared `DOSELUMA_AGENT_TOKEN` on the backend and worker. Configure the selected speech and model providers only when you intend to send audio or text to them. The default routes in `config.json` use ElevenLabs and Cerebras. Keep the development LiveKit configuration on a trusted test network.

```bash
docker compose up --build livekit backend agent
```

For a local worker without Compose, run `uv sync --locked --extra agent` followed by `uv run --locked --extra agent python ../agent/voice_agent.py dev` from `app/backend`. Provide a reachable LiveKit server. The Compose SQLite volume is `doseluma-data`.

### Apple clients

Open `app/doseluma_swift/DoseLuma.xcodeproj` on macOS. Configure signing, the iOS backend host in `ios/DoseLuma-IOS-Info.plist` and a reachable `LIVEKIT_NODE_IP` for a physical device. Test with a synthetic profile. Review [the Apple verification checklist](docs/REVIEW.md#apple-verification-checklist) before using a device. Windows validation covered Swift syntax only.

## Reproduce tests and experiments

From `app/backend`, in a clean environment without provider credentials, run the following commands. The experiment group keeps scikit-learn out of the serving image.

```bash
uv sync --locked --group eval
uv run --locked --group eval python -m unittest discover -s tests -v
uv run --locked --group eval python -m benchmark.intent --output ../../tmp/eval/metrics.json --report-dir ../../tmp/eval
uv run --locked --group eval python -m benchmark.train_risk
uv run --locked --group eval python -m benchmark.round2 --out ../../tmp/eval/round2 --verify ../../docs/results/round2/metrics.json
uv run --locked --extra agent python -m unittest discover -s ../agent -v
```

The default experiment makes no provider calls. CI validates fixture hashes, training parity, regression gates, archived predictions and image builds. The paired report surfaces unmet release targets. Add `--require-release` to make those failures return a nonzero exit code. For test isolation, set `PYTHON_DOTENV_DISABLED=1` and use a disposable database. See [evaluation instructions](docs/EVALUATION.md) for the optional provider experiment.

## Limitations and next steps

The server uses household-local dates, one voice schedule and one lock per medication ID per day. The app supports multiple windows. Only the first linked window participates in voice scheduling. Snapshot conflicts require review. External delivery and escalation timers have no durable outbox.

The next evaluation needs consented speech, speaker-separated splits, varied accents and adjudicated ambiguity. Deployment would also require stronger enrollment, revocable sessions, protected storage, TLS, review of provider data handling and recovery tests for notification delivery.

## Project history

DoseLuma builds on earlier course work. [Upstream notes](docs/UPSTREAM_SYNC.md) describe the separate history and selectively ported fixes.

**Evan Cui** · [GitHub](https://github.com/evanc-hane) · [MIT license](LICENSE)
