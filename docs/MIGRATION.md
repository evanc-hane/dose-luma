# Upgrade and rollback

Only temporary databases were used to test this change. No developer database was migrated. Stop API processes and the worker before applying or reverting a change. Use the same local day and time zone on all devices and the server.

## Schema

FastAPI lifespan calls `db.init_db()` before starting the scheduler. It enables WAL, creates the original tables if needed and applies [001_integrity.sql](../app/backend/migrations/001_integrity.sql) transactionally. Reapplying it preserves rows. Existing medication, adherence, alert, session and snapshot columns stay intact.

| New table | Purpose |
|---|---|
| `request_receipts` | Request fingerprint, response and age for keyed retries |
| `profile_credentials` | Per-user salt and password verifier |
| `schedule_owner` | One explicit owner for the singleton voice schedule |
| `care_links` | Patient-approved caregiver relationships |
| `snapshot_versions` | Monotonic optimistic concurrency revisions |
| `mobile_schedule` | Association between app-owned schedule rows and their first mapped window |

Existing snapshots start at revision 1. A single historical patient or dual-role profile can own the legacy schedule. Multiple such accounts leave the owner unset. A shared historical database may already contain merged information. Inspect a copy and reconcile ownership before serving it. Never infer historical patient attribution from a name.

## Rehearse on a copy

Run from `app/backend` with the locked Python environment active. Replace the paths with your own offline source and a new private backup location. The SQLite backup API captures committed data even with WAL enabled.

```python
from contextlib import closing
from pathlib import Path
import sqlite3

source = Path("source.db").resolve()
backup = Path("before-upgrade.db").resolve()
assert source.is_file() and not backup.exists()
with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
    with closing(sqlite3.connect(backup)) as dst:
        src.backup(dst)
        assert dst.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
```

Keep the backup immutable. Make a working copy of the closed backup. Set `DOSELUMA_DB_PATH` to the working copy before importing backend modules. Run the following in a new Python process.

```python
import db
from contextlib import closing

db.init_db()
db.init_db()
with closing(db.get_connection()) as conn:
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert not conn.execute("PRAGMA foreign_key_check").fetchall()
    print(conn.execute("SELECT count(*) FROM adherence_taken").fetchone()[0])
    print(conn.execute("SELECT count(*) FROM schedule_owner").fetchone()[0])
```

Compare row counts with the original copy. If manual binding is needed, an authorized administrator can insert a reviewed patient ID using a parameterized statement on the offline working copy. Never overwrite an existing owner to switch patients.

```python
with db.transaction() as conn:
    reviewed_id = input("Reviewed patient ID ")
    inserted = conn.execute(
        "INSERT INTO schedule_owner SELECT 1,id FROM users WHERE id=? AND role IN ('patient','both')",
        (reviewed_id,),
    )
    assert inserted.rowcount == 1
```

## Client changes

- Upgrade the Apple clients and worker together. Existing profile tokens continue to work. A signed-in legacy user should set a password in Profile before signing out. A lost legacy session without a verifier requires operator-assisted recovery. A name-only login cannot reclaim the profile.
- A fresh patient owns the schedule on a new server. Keep enrollment private. Grant access from Profile using the caregiver ID. All prior implicit caregiver permissions need explicit grants.
- Protected HTTP calls and WebSocket handshakes require `x-user-token`. The worker uses `X-Agent-Token` backed by a shared `DOSELUMA_AGENT_TOKEN`. A missing service credential disables worker API access. Unauthenticated legacy dashboards must be updated.
- Swift migrates unscoped preferences once when a cached profile exists. Review shared devices first. Local conflict recovery is an explicit replacement. Make a backup before accepting it.
- Legacy snapshots without `revision` remain supported. Legacy reminders were never marked as mobile-owned. Review them manually to avoid duplicating or suppressing a reminder.

## Rollback

Prefer restoring a verified pre-upgrade backup to a fresh path and starting the previous application version against it. Reconcile any subsequent changes separately. Never mix an old database file with newer WAL sidecars.

For a schema-only rehearsal on a disposable upgraded copy, execute [001_integrity.down.sql](../app/backend/migrations/001_integrity.down.sql) using `conn.executescript` with the server stopped. Check integrity and original table counts again. This removes all six auxiliary tables, including password verifiers, authorization links, sync revisions and retry history. The new service re-creates them at startup. The old service still has the original access weaknesses. Keep rollback tests isolated.

The automated `test_migration_down_and_up` test round-trips a synthetic locked dose. `test_process_restart_recovers_receipt_and_lock` reopens a file in a new Python process.
