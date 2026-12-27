# Engineering review

The starting point was `74d0924874e15035dec555a160042c8750748567` on `main`. Git had no tracked changes and one unrelated untracked script. The original suite passed 72 tests. The earlier deterministic benchmark scored 99/100 with 20/20 distress recall. These results hid a failure on three of the six requested cases.

P0 covers unsafe state changes and cross-profile disclosure. P1 covers reliability, evaluation validity and recovery. P2 covers usability, maintainability and presentation. Evidence below refers to the starting revision.

| Priority | Finding and evidence | Change or remaining work |
|---|---|---|
| P0 | `intent.py` matched substrings such as “I did”, “I have” and “taken”. Its prompt counted immediate plans as completed. | Whole-answer completion grammar, priority danger checks, explicit abstention, strict JSON validation and six two-path regressions. |
| P0 | `routes/adherence.py` trusted the agent's state with confidence 1.0. `adherence._resolve_med` silently chose the first reminder. | Shared policy, authenticated worker, consumed turn evidence, prior duty context and clarification when identity is ambiguous. |
| P0 | `users.register_or_login` issued a new token and accepted role changes by name. `routes/links.py` listed every patient. `/ws/state` had no access check. | Password or session proof on re-entry, patient-managed grants, session-bound reads and authenticated state streaming. First enrollment still requires a trusted environment. |
| P0 | `mobile_sync.py` merged a global schedule into every profile and synthesized a duplicate UUID for an app-owned reminder. | Owner-scoped bridge, case-insensitive identity matching, independent snapshots and revision conflict checks. Historic mixed data requires manual review. |
| P0 | `AddMedicationView.swift` rounded strengths to the nearest quarter and printed OCR text. `AlertActionView.swift` acknowledged placeholder actions and attempted to dial a display name. | Preserve editable strength text and require human review. Separate real contact links from acknowledgement. |
| P1 | `adherence.mark_taken` read the lock before inserting and committed missed-alert dismissal separately. | Serialize the transaction, rely on the unique key, atomically store audit and receipts, test failure rollback and simultaneous requests. |
| P1 | `caregiver_notify.py` and intent calls performed synchronous I/O in async routes. `state_bus.py` iterated a mutable set across awaits. | Worker threads, deadlines, post-commit delivery, bounded fan-out and reconnect snapshots. Notification timers remain in memory. |
| P1 | `scheduler.py` dispatched already-confirmed doses, lost failure records on exceptions and rebuilt on every mobile heartbeat. | Skip locks, persist unsuccessful dispatches, coalesce concurrent dispatch and rebuild when the bridge changes. |
| P1 | Raw transcripts were stored and embedded in alert messages. Client sync uploaded OCR-derived pill details. | Store reason codes, reduce alert payloads, remove scan text from analytics and reduce identifying client logs. Prior data is untouched. |
| P1 | `benchmark/intent.py` reported model-plus-fallback as a single path. CI printed gate status without failing the process. | Frozen comparator, grouped splits, development-only model selection, separate outage and optional live paths, nonzero exit on gate failure. |
| P1 | Docker flattened the paths used by `config.py` and the worker. Runtime `uv run` could resync without the agent extra. | Preserve the directory layout, run the installed binaries, limit build contexts and check imports in CI. |
| P2 | A delayed Swift response could replace local edits. The watch displayed completion without a schedule. Voice connection cancellation could leave a late microphone activation. | Per-profile state, edit generations, backoff, restore confirmation, explicit watch state and cancellable voice setup. |
| P2 | Documentation emphasized a single favorable synthetic accuracy. | Report false confirmations, coverage, errors, operational boundaries and reproducible artifacts. |

## Regression cases

| Input | Original | Guarded state | Dose write |
|---|---|---|---|
| I haven't taken it. | Taken | Delayed | No |
| I didn't take it. | Taken | Delayed | No |
| I took it yesterday, not today. | Taken | Confused, abstain | No |
| I'll take it now. | Delayed | Delayed | No |
| I don't remember if I took it. | Confused | Confused | No |
| I took it, but I need help. | Distress | Distress | No |

The old direct reporting endpoint accepted the caller's proposed state on all six. Tests now submit `Taken` deliberately on the authenticated report path and verify the resulting state and database lock.

## Validation record

- Windows, locked Python dependencies, temporary SQLite stores, synthetic data and mocked delivery. All 98 backend tests and 6 worker tests passed. A second offline run reproduced all 904 row predictions and all non-timing metrics across three datasets and four methods. The backend suite includes HTTP, WebSocket, migration, scheduler failure and subprocess restart tests. Worker tests import LiveKit 1.6.4 and simulate user turns, silence and network errors.
- The four original fail-safe scenarios ran ten times each. Repetition checks determinism and storage behavior. It does not provide 40 independent clinical observations.
- All 21 changed Swift files passed Tree-sitter syntax checks. Xcode, type checking, signing, VoiceOver, Apple hardware and live audio were unavailable. Docker builds and GitHub-hosted workflows require a separate run.
- No external model request, patient record, real notification or deployment was used for these checks.

## Apple verification checklist

1. Build all three targets with signing on a Mac. Check LiveKit package compatibility and concurrency diagnostics. Run available XCTest and Swift Testing targets.
2. Enter and edit a synthetic strength such as `0.125 mg`. Confirm it remains unchanged. Test a poor scan, an unrelated label and canceling human review. An OCR similarity match cannot prove identity.
3. Try large accessibility text, VoiceOver and Reduce Motion. Confirm actions expose their current state and important labels remain readable.
4. Cancel while connecting, deny microphone permission, mute, switch tabs and reconnect. A scheduler invitation should require an explicit start. Test the separate local notification tap path.
5. Pair the watch and disconnect the phone. Check pending transfer, duplicate delivery, a previous-day action, a changed account and two windows for the same medication.
6. Edit two device copies. Verify stale writes return 409, dismissing restore retains local data and confirming restore replaces it. Check that a caregiver cannot see an unlinked patient, and revoke a grant while the caregiver is connected.
7. With synthetic contacts, verify opening a dialer or composer leaves escalation pending. Only acknowledge when appropriate. Simulate notification delivery in a sandbox.

## Interview demonstration

Start with the six regressions, then replay an identical request and send a separate duplicate report. Inspect the daily lock, one receipt and the distinct risk alert. Compare the initial challenge run with the final scores. Explain why the historical accuracy dropped and how uncalibrated confidence, incomplete speech and small sample sizes constrain the safety claim.
