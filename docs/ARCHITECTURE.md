# DoseLuma architecture

The [system diagram](../README.md#system-architecture) shows the deployment topology. The backend is a single FastAPI process with APScheduler, an in-process WebSocket bus and SQLite. The worker runs separately. One scheduled profile owns the voice room, notes and daily adherence ledger.

## Voice processing

```mermaid
sequenceDiagram
    participant P as Patient
    participant A as LiveKit agent
    participant B as FastAPI
    participant D as SQLite
    participant C as Caregiver
    A->>B: Authenticated duty lookup
    B-->>A: Medication ID and scheduled time
    A->>P: Ask about this dose
    P->>A: Completed STT turn
    alt Local rules or distress model flag danger
        A->>P: Fixed request for human help
        A->>B: Report distress without waiting for model choice
    else Advice request matched by guard
        A->>P: Refer to a clinician or pharmacist
    else Unclear answer during an active check-in
        A->>P: Offer a help cue and request one clarification
    else Medication response
        A->>A: Match tool text to latest turn and prior duty
        alt Missing, expired or conflicting evidence
            A->>P: Ask for clarification
        else Valid response
            A->>B: Report state, exact words, medication and retry ID
        end
    else Repeated unanswered nudges
        A->>B: Watchdog reports NoResponse
    end
    opt Report received
        B->>B: Validate worker and recheck transcript
        B->>D: Commit decision, audit and retry receipt
        B-->>A: Return committed action
        B-->>C: Authorized state update and optional notification
    end
```

A report consumes one completed turn. A first unrecognized reply can prompt a clarification without creating evidence. A second ambiguous reply ends that check-in. The follow-up preserves the original lookup deadline. Schedule and history requests can still reach the read-only tools. The tool must quote that turn exactly, within 30 seconds. Its prior medication context expires after 90 seconds. Interruptions, unknown IDs and mismatches require a new check-in. A model-generated sentence cannot stand in for recognized user speech. A transcription error can still change the apparent meaning.

The worker disables speculative generation before the turn hook. It answers recognized danger and selected medication-advice requests with fixed speech. Prompt constraints cover other turns and cannot guarantee all model outputs. Voice schedule edits require review in the app. Persistent notes are disabled by default. The worker retries a transient report failure once with the same key. Silence during a connected call and failure to join a room are distinct conditions.

## Optional classifier and degradation

```mermaid
flowchart TD
    T[Transcript] --> D{Danger detected?}
    D -->|Yes| E[Critical alert]
    D -->|No| R[Independent rule decision]
    R --> G{Eligible for distress check?}
    G -->|No| L{Remote model enabled?}
    G -->|Yes| S{Evidence and local margin pass?}
    S -->|Yes| E
    S -->|No or scorer unavailable| L
    L -->|No| P[Review evidence]
    L -->|Yes| V{Valid response within budget?}
    V -->|Failure or low score| F[Use local policy and log fallback]
    F --> P
    V -->|Valid| H{Model suggests distress?}
    H -->|Yes| E
    H -->|No| A{Disagrees with completion?}
    A -->|Yes| Q[Clarify without dose write]
    A -->|No| P
    P -->|Unclear or unresolved ID| Q
    P -->|Explicit completion| W[Atomic daily lock or duplicate alert]
    P -->|Other supported intent| C[Caregiver event]
```

[Policy 3.0](ROUND2.md) ships the same small JSON artifact to the API and voice worker. A checksum mismatch or missing artifact disables the statistical override and emits a warning. A full completion match, an explicit symptom denial or an existing danger decision bypasses this override. A local distress flag bypasses the remote classifier. The artifact contains coefficients and IDF weights. Serving uses the Python standard library.

`POST /api/intent/classify` and `POST /api/adherence/report` share `safety.py`. The latter trusts only the authenticated worker and re-evaluates its supplied transcript. No second provider pass is needed. `POST /api/adherence/{id}/taken` is a separate authenticated manual action. A manual mobile confirmation includes its day and scheduled window. Spoken morning and evening claims are checked against the schedule before committing. The authenticated help button calls `POST /api/alerts/help` and works independently of speech providers.

## Storage and event delivery

- A write transaction uses `BEGIN IMMEDIATE`, a five-second SQLite busy timeout, and a unique daily medication key. A retry receipt stores a request digest and response. Identical keyed submissions replay for 24 hours. Reusing a key with different input returns 409. Receipts are pruned on subsequent keyed requests.
- A separate unkeyed confirmation of a locked dose raises a possible duplicate alert on the inference paths. A second manual action returns 409. A late confirmation dismisses its missed alert in the same transaction.
- Notifications run after commit. SMS, calls and webhooks are optional. An in-app alert is evidence of persistence only. Provider delivery is best effort. Acknowledgement stops pending escalation checks. Timers and outbound delivery lack a durable outbox.
- The watcher checks for missed events every 30 seconds. Scheduled dispatch skips locked doses. An in-process lock and persisted room cooldown suppress duplicate dispatch. Startup rebuilds future jobs. There is no general catch-up queue for a long outage.
- The state bus serializes snapshots and broadcasts, bounds send time per client, and removes failed connections. Reconnecting clients receive a full snapshot. A disconnected client can miss transient check-in invitations.
- `GET /api/health` checks liveness. `GET /api/ready` checks the migration table and scheduler. Neither probes a paid provider. JSON inference logs contain duration, method, prompt, fallback and abstention metadata. Worker timing is an estimate from correlated segments, not measured microphone-to-playback latency.

## Access and data boundaries

The first patient or dual-role account on a fresh instance owns its voice schedule. Other profiles cannot view this schedule by registering as a caregiver. The patient authorizes a caregiver ID in Profile. The API checks that relationship for roster, history, state and alerts. Revocation closes active caregiver sockets. Name-only re-entry is disabled. Existing sessions can set a password. Current tokens are long-lived and shared across a profile's devices.

Mobile snapshots are per profile. Versioned clients supply a revision, receive 409 on a stale conflicting write and can explicitly restore the server copy. Legacy uploads without a revision retain last-write-wins behavior. The bridge tracks the first mapped window per app medication. It updates only rows it owns. An explicit phone or watch action queues a same-day confirmation. Server confirmations project onto matching app windows. A snapshot alone cannot manufacture a server dose. Manual server reminders, multiple daily windows and time-zone differences still require review.

The active scan flow stays on device until reviewed fields are synced. The scan analytics request omits recognized text and pill features. Cloud voice providers can receive audio and transcripts. The optional classifier receives text. The local intent log omits raw speech and model rationale text. SQLite still contains identifying records, bearer tokens, optional notes, receipts and alerts. Protect the host, network and backups. Existing rows written by earlier versions are unchanged.
