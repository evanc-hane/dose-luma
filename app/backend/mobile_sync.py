"""Private snapshots with optional revision checks. Only the scheduled owner bridges to voice."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any

import db

_EMPTY_SNAPSHOT: dict[str, Any] = {
    "medications": [],
    "adherence_records": [],
    "time_windows": [],
    "vitals": [],
}

# Stable namespace so a given reminders.py medication id always maps to the
# same synthesized UUID across syncs (Swift's Medication.id must decode as
# a real UUID or the entry is silently dropped client-side).
_REMINDERS_UUID_NAMESPACE = uuid.UUID("6f6d6564-7363-616e-7265-6d696e646572")

# Marks a medication as one *we* synthesized from reminders.medications (see
# _merge_reminders_into_snapshot) rather than one the patient actually
# created in the app. Critical: the app's heartbeat sync re-uploads whatever
# we last returned it, so without this marker a synthesized entry gets
# treated as "new" on the next sync and re-inserted into reminders.medications
# under yet another id — an exponentially compounding feedback loop.
_SYNTHETIC_MARKER = "Synced from your care schedule"


def _reminders_uuid(reminders_id: str) -> str:
    return str(uuid.uuid5(_REMINDERS_UUID_NAMESPACE, reminders_id))


def _coerce_medication(med: dict[str, Any]) -> dict[str, Any]:
    # The upload allows null din/ndc/notes; the response schema requires
    # non-null strings for those fields.
    return {
        **med,
        "din": med.get("din") or "",
        "ndc": med.get("ndc") or "",
        "notes": med.get("notes") or "",
    }


def _coerce_adherence(rec: dict[str, Any]) -> dict[str, Any]:
    return {**rec, "takenAt": rec.get("takenAt") or ""}


def _known_reminder_ids(conn) -> set[str]:
    """Every id currently in reminders.medications, plus the synthetic UUID
    it round-trips as in the app (see _reminders_uuid). Computed fresh from
    the database — not from anything the client echoes back — so detecting
    "this is one we synthesized" never depends on the client faithfully
    preserving a marker field through local storage and re-upload."""
    ids = [row["id"] for row in conn.execute("SELECT id FROM medications")]
    known: set[str] = set()
    for rid in ids:
        known.add(rid)
        known.add(_reminders_uuid(rid))
    return known


def _sync_medications_to_reminders(user_id, doc, conn, versioned):
    """Only update rows created by this bridge. Never delete a manual reminder."""
    known = {i.lower() for i in _known_reminder_ids(conn)}
    owned = {
        r["medication_id"].lower(): r
        for r in conn.execute(
            "SELECT * FROM mobile_schedule JOIN medications ON id=medication_id WHERE user_id=?", (user_id,)
        )
    }
    windows = {w["id"]: w for w in doc["time_windows"]}
    changed = False
    for med in doc["medications"]:
        mid = med["id"]
        if not med.get("isActive", True) or med.get("notes") == _SYNTHETIC_MARKER:
            continue
        ids = med.get("timeWindows") or med.get("timeWindowIDs") or []
        window = next((windows[i] for i in ids if i in windows), None)
        if window is None:
            continue
        hhmm = f"{window['openHour']:02d}:{window['openMinute']:02d}"
        old = owned.pop(mid.lower(), None)
        if old:
            if not versioned or (old["time"], old["name"], old["window_id"]) == (
                hhmm,
                med["name"],
                window["id"],
            ):
                continue
            mid = old["id"]
            conn.execute("UPDATE medications SET time=?,name=? WHERE id=?", (hhmm, med["name"], mid))
        elif mid.lower() in known:
            continue
        else:
            conn.execute("INSERT INTO medications VALUES (?,?,?)", (mid, med["name"], hhmm))
        conn.execute("INSERT OR REPLACE INTO mobile_schedule VALUES (?,?,?)", (mid, user_id, window["id"]))
        changed = True
    if owned and versioned:
        conn.executemany("DELETE FROM medications WHERE id=?", [(r["id"],) for r in owned.values()])
        changed = True
    if changed:
        conn.execute("INSERT OR IGNORE INTO reminders_settings (id,enabled) VALUES (1,1)")
    return changed


def _project_confirmations(doc, tx):
    """Project today's server-confirmed records onto their exact, app-owned window."""
    now = datetime.now().astimezone()
    existing = {
        (str(r.get("medicationId")), str(r.get("window")))
        for r in doc["adherence_records"]
        if _local_day(r.get("scheduledDate")) == now.date()
    }
    meds = {m["id"]: m for m in doc["medications"]}
    records = list(doc["adherence_records"])
    for row in tx.execute(
        "SELECT medication_id,window_id,taken_at FROM adherence_taken "
        "JOIN mobile_schedule USING(medication_id) WHERE date=?",
        (now.date().isoformat(),),
    ):
        mid, window = row["medication_id"], row["window_id"]
        med = meds.get(mid)
        if not med or (mid, window) in existing:
            continue
        records.append(
            {
                "id": _reminders_uuid(f"{mid}/{window}/{now.date()}"),
                "medicationId": mid,
                "medicationName": med["name"],
                "dosage": med.get("dosage", ""),
                "window": window,
                "scheduledDate": now.replace(hour=0, minute=0, second=0, microsecond=0).isoformat(),
                "takenAt": datetime.fromisoformat(row["taken_at"]).astimezone().isoformat(timespec="seconds"),
                "status": "taken",
                "source": "server",
            }
        )
    return {**doc, "adherence_records": records}


def _local_day(stamp):
    try:
        return datetime.fromisoformat(stamp.replace("Z", "+00:00")).astimezone().date()
    except (ValueError, TypeError, AttributeError, OverflowError, OSError):
        return None


def _closest_window_id(hhmm: str, time_windows: list[dict[str, Any]]) -> str | None:
    if not time_windows:
        return None
    hour, minute = (int(p) for p in hhmm.split(":"))
    target_minutes = hour * 60 + minute
    for w in time_windows:
        open_minutes = int(w["openHour"]) * 60 + int(w["openMinute"])
        close_minutes = int(w["closeHour"]) * 60 + int(w["closeMinute"])
        if open_minutes <= target_minutes < close_minutes:
            return w["id"]
    # No exact containing window — fall back to whichever opens closest.
    return min(
        time_windows,
        key=lambda w: abs((int(w["openHour"]) * 60 + int(w["openMinute"])) - target_minutes),
    )["id"]


def _merge_reminders_into_snapshot(doc: dict[str, Any], conn) -> dict[str, Any]:
    """Adds any reminders.medications entries the app doesn't already know
    about into the snapshot being returned, so they're visible in the UI —
    see module docstring."""
    reminder_meds = conn.execute("SELECT id, name, time FROM medications").fetchall()
    if not reminder_meds:
        return doc

    known_ids = {m["id"].lower() for m in doc["medications"]}
    time_windows = doc["time_windows"] or []
    added = list(doc["medications"])
    for row in reminder_meds:
        synthetic_id = _reminders_uuid(row["id"])
        if synthetic_id in known_ids or row["id"].lower() in known_ids:
            continue
        window_id = _closest_window_id(row["time"], time_windows)
        added.append(
            _coerce_medication(
                {
                    "id": synthetic_id,
                    "name": row["name"],
                    "dosage": "",
                    "instructions": "",
                    "timeWindows": [window_id] if window_id else [],
                    "din": "",
                    "ndc": "",
                    "notes": _SYNTHETIC_MARKER,
                    "isActive": True,
                }
            )
        )
    return {**doc, "medications": added}


class StaleSnapshot(Exception):
    pass


def _version(conn, user_id):
    row = conn.execute("SELECT revision FROM snapshot_versions WHERE user_id=?", (user_id,)).fetchone()
    return row[0] if row else 0


def _owns_schedule(conn, user_id):
    return bool(conn.execute("SELECT 1 FROM schedule_owner WHERE user_id=?", (user_id,)).fetchone())


def save_snapshot(user_id: str, snapshot: dict, revision: int | None = None) -> dict:
    doc = {
        "medications": [_coerce_medication(m) for m in snapshot.get("medications", [])],
        "adherence_records": [_coerce_adherence(r) for r in snapshot.get("adherence_records", [])],
        "time_windows": snapshot.get("time_windows", []),
        "vitals": snapshot.get("vitals", []),
    }
    encoded = json.dumps(doc, sort_keys=True)
    with db.transaction() as tx:
        current = _version(tx, user_id)
        existing = tx.execute(
            "SELECT snapshot_json FROM mobile_snapshots WHERE user_id=?", (user_id,)
        ).fetchone()
        if not existing or existing[0] != encoded:
            if revision is not None and revision != current:
                raise StaleSnapshot
            current += 1
            tx.execute("INSERT OR REPLACE INTO mobile_snapshots VALUES (?,?)", (user_id, encoded))
            tx.execute("INSERT OR REPLACE INTO snapshot_versions VALUES (?,?)", (user_id, current))
        changed = False
        if _owns_schedule(tx, user_id):
            changed = _sync_medications_to_reminders(user_id, doc, tx, revision is not None)
            doc = _project_confirmations(_merge_reminders_into_snapshot(doc, tx), tx)
        return {**doc, "revision": current, "schedule_changed": changed}


def get_snapshot(user_id: str) -> dict:
    from contextlib import closing

    with closing(db.get_connection()) as conn:
        conn.execute("BEGIN")
        row = conn.execute(
            "SELECT snapshot_json FROM mobile_snapshots WHERE user_id=?", (user_id,)
        ).fetchone()
        doc = json.loads(row[0]) if row else dict(_EMPTY_SNAPSHOT)
        if _owns_schedule(conn, user_id):
            doc = _project_confirmations(_merge_reminders_into_snapshot(doc, conn), conn)
        return {**doc, "revision": _version(conn, user_id)}
