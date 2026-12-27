"""Medication adherence tracking, duplicate-dose safeguards, and alert merge.

Single-patient store backed by SQLite (see db.py) — same pattern as
reminders.py.

Safety layers:
  1. State lock — mark_taken refuses overwrite (duplicate=True)
  2. Duplicate Taken intent → overdose_risk alert (no second log)
  3. Distress/Confused intent → high-priority alert immediately
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

import caregiver_notify
import db
from reminders import load_reminders

GRACE_MINUTES = 60


class DuplicateDoseError(Exception):
    """Raised when mark_taken is called for an already-locked dose (Layer 1)."""

    def __init__(self, medication_id: str, taken_at: str):
        self.medication_id = medication_id
        self.taken_at = taken_at
        super().__init__(f"Dose already taken for {medication_id} at {taken_at}")


def _today(now: datetime) -> str:
    return now.strftime("%Y-%m-%d")


def _key(date: str, medication_id: str) -> str:
    return f"{date}:{medication_id}"


def _load_taken() -> dict[str, str]:
    """Map of "date:medication_id" -> ISO taken_at timestamp (every date)."""
    conn = db.get_connection()
    try:
        return {
            _key(row["date"], row["medication_id"]): row["taken_at"]
            for row in conn.execute("SELECT date, medication_id, taken_at FROM adherence_taken")
        }
    finally:
        conn.close()


def _load_dismissed() -> set[str]:
    conn = db.get_connection()
    try:
        return {
            _key(row["date"], row["medication_id"])
            for row in conn.execute("SELECT date, medication_id FROM adherence_dismissed")
        }
    finally:
        conn.close()


def _add_dismissed(date: str, medication_id: str) -> None:
    conn = db.get_connection()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO adherence_dismissed (date, medication_id) VALUES (?, ?)",
            (date, medication_id),
        )
        conn.commit()
    finally:
        conn.close()


def _load_missed_notified() -> set[str]:
    conn = db.get_connection()
    try:
        return {
            _key(row["date"], row["medication_id"])
            for row in conn.execute("SELECT date, medication_id FROM adherence_missed_notified")
        }
    finally:
        conn.close()


def _resolve_med(medication_id: str | None, conn=None) -> dict[str, Any] | None:
    meds = load_reminders(conn)["medications"]
    if medication_id:
        return next((m for m in meds if m["id"] == medication_id), None)
    return meds[0] if len(meds) == 1 else None


def _status_for(med: dict[str, Any], date: str, taken: dict[str, str], now: datetime) -> dict[str, Any]:
    key = _key(date, med["id"])
    taken_at = taken.get(key)
    if taken_at is not None:
        status = "taken"
    else:
        hour, minute = (int(part) for part in med["time"].split(":"))
        year, month, day = (int(part) for part in date.split("-"))
        scheduled = datetime(year, month, day, hour, minute)
        status = "missed" if now >= scheduled + timedelta(minutes=GRACE_MINUTES) else "pending"
    return {
        "id": med["id"],
        "name": med["name"],
        "time": med["time"],
        "status": status,
        "taken_at": taken_at,
        "locked": taken_at is not None,
    }


def today_status(now: datetime | None = None) -> list[dict[str, Any]]:
    """Per-medication status (taken/missed/pending) for today."""
    now = now or datetime.now()
    date = _today(now)
    doc = load_reminders()
    taken = _load_taken()
    return [_status_for(med, date, taken, now) for med in doc["medications"]]


def history(days: int = 7, now: datetime | None = None) -> list[dict[str, Any]]:
    """Per-medication status for each of the last `days` days, most recent first."""
    now = now or datetime.now()
    doc = load_reminders()
    taken = _load_taken()
    result: list[dict[str, Any]] = []
    for offset in range(days):
        day = now - timedelta(days=offset)
        date = _today(day)
        result.append(
            {
                "date": date,
                "medications": [_status_for(med, date, taken, now) for med in doc["medications"]],
            }
        )
    return result


def is_locked(medication_id: str, now: datetime | None = None, conn=None) -> bool:
    if conn is None:
        from contextlib import closing

        with closing(db.get_connection()) as reader:
            return is_locked(medication_id, now, reader)
    return (
        conn.execute(
            "SELECT 1 FROM adherence_taken WHERE date=? AND medication_id=?",
            (_today(now or datetime.now()), medication_id),
        ).fetchone()
        is not None
    )


def mark_taken(medication_id: str, now: datetime | None = None, *, conn=None) -> dict[str, Any]:
    now = now or datetime.now()
    date, taken_at = _today(now), now.isoformat()
    with db.transaction(conn) as tx:
        med = _resolve_med(medication_id, tx)
        if not med or med["id"] != medication_id:
            raise ValueError("Unknown medication")
        inserted = tx.execute(
            "INSERT INTO adherence_taken VALUES (?,?,?) ON CONFLICT(date,medication_id) DO NOTHING",
            (date, medication_id, taken_at),
        )
        if not inserted.rowcount:
            row = tx.execute(
                "SELECT taken_at FROM adherence_taken WHERE date=? AND medication_id=?", (date, medication_id)
            ).fetchone()
            raise DuplicateDoseError(medication_id, row[0])
        tx.execute("INSERT OR IGNORE INTO adherence_dismissed VALUES (?,?)", (date, medication_id))
        tx.execute(
            "UPDATE caregiver_alerts SET dismissed=1 WHERE id=?", (_missed_alert_id(date, medication_id),)
        )
        record = _status_for(med, date, {_key(date, medication_id): taken_at}, now)
        return {**record, "duplicate": False, "ok": True}


_ALERTS = {
    "Refused": ("refused", "high", "Respect their decision. Offer to contact their caregiver."),
    "Delayed": ("delayed", "normal", "Acknowledge the delay. Do not give timing advice."),
    "Confused": ("confused", "high", "Ask one clarifying question. Do not give dosing advice."),
    "Distress": (
        "distress",
        "critical",
        "Encourage immediate human assistance. Never promise help is coming.",
    ),
    "NoResponse": ("no_response", "critical", "End the unanswered call."),
    "Taken": (
        "overdose_risk",
        "high",
        "This dose was already recorded. Suggest checking with a professional.",
    ),
}


def apply_intent(
    state: str,
    *,
    medication_id: str | None = None,
    transcript: str = "",
    now: datetime | None = None,
    conn=None,
) -> dict[str, Any]:
    """Internal transition. Public voice and inference routes validate evidence first."""
    now = now or datetime.now()
    med = _resolve_med(medication_id, conn)
    if med is None and state not in ("Distress", "NoResponse", "Confused"):
        raise ValueError("Specify the medication for this check-in")
    mid, name = (med["id"], med["name"]) if med else ("", "Check-in")
    result = dict(
        state=state,
        medication_id=mid,
        name=name,
        duplicate=False,
        locked=is_locked(mid, now, conn),
        alert=None,
        action="alerted",
    )
    if state == "Taken":
        try:
            record = mark_taken(mid, now, conn=conn)
        except DuplicateDoseError:
            result.update(duplicate=True, locked=True, action="overdose_escalated")
        else:
            return dict(
                result,
                locked=True,
                action="marked_taken",
                record=record,
                agent_hint="Confirm that this dose was logged.",
            )
    kind, priority, hint = _ALERTS[state]
    result["alert"] = caregiver_notify.create_alert(
        alert_type=kind,
        medication_id=mid,
        name=name,
        intent=state,
        message=f"Check-in alert ({kind}). Review in DoseLuma.",
        priority=priority,
        now=now,
        conn=conn,
    )
    result["agent_hint"] = hint
    return result


def _missed_alert_id(date: str, medication_id: str) -> str:
    return f"missed:{date}:{medication_id}"


def sync_missed_alerts(now: datetime | None = None, *, defer=False) -> list[dict[str, Any]]:
    """Create webhook alerts the first time a dose becomes missed (grace elapsed)."""
    now = now or datetime.now()
    date = _today(now)
    if not load_reminders()["enabled"]:
        return []
    notified = _load_missed_notified()
    created: list[dict[str, Any]] = []
    for entry in today_status(now):
        if entry["status"] != "missed":
            continue
        key = _key(date, entry["id"])
        if key in notified:
            continue
        with db.transaction() as tx:
            if is_locked(entry["id"], now, tx):
                continue
            if not tx.execute(
                "INSERT OR IGNORE INTO adherence_missed_notified VALUES (?,?)", (date, entry["id"])
            ).rowcount:
                continue
            alert = caregiver_notify.create_alert(
                alert_type="missed",
                medication_id=entry["id"],
                name=entry["name"],
                message="Missed check-in. Review in DoseLuma.",
                priority="high",
                now=now,
                alert_id=_missed_alert_id(date, entry["id"]),
                conn=tx,
            )
        if not defer:
            caregiver_notify.deliver(alert)
            caregiver_notify._schedule_escalation(alert)
        created.append(alert)
    return created


def list_alerts(now: datetime | None = None, *, sync=True) -> list[dict[str, Any]]:
    """Merged caregiver alerts for *today*: stored intent/overdose/missed."""
    now = now or datetime.now()
    if sync:
        sync_missed_alerts(now)
    date = _today(now)
    dismissed_keys = _load_dismissed()

    times = {m["id"]: m["time"] for m in load_reminders()["medications"]}
    alerts: list[dict[str, Any]] = []
    for alert in caregiver_notify.list_stored_alerts(include_dismissed=False):
        created = str(alert.get("created_at") or "")
        # Keep dashboard focused on today's events
        if created and not created.startswith(date) and alert.get("priority") != "critical":
            # Also allow stable missed ids that encode the date
            if not str(alert.get("id", "")).startswith(f"missed:{date}:"):
                continue
        mid = alert.get("medication_id") or ""
        if alert.get("type") == "missed" and _key(date, mid) in dismissed_keys:
            continue
        # Skip prior-day missed ids still undismissed in store
        aid = str(alert.get("id") or "")
        if aid.startswith("missed:") and not aid.startswith(f"missed:{date}:"):
            continue
        alerts.append(
            {
                "id": alert["id"],
                "type": alert.get("type", "missed"),
                "medication_id": mid,
                "name": alert.get("name", ""),
                "time": times.get(mid, ""),
                "status": "missed" if alert.get("type") == "missed" else alert.get("type", "alert"),
                "intent": alert.get("intent"),
                "message": alert.get("message", ""),
                "priority": alert.get("priority", "normal"),
                "created_at": alert.get("created_at"),
                "taken_at": None,
            }
        )

    alerts.sort(key=lambda a: a.get("created_at") or "", reverse=True)
    return alerts


def dismiss_alert(alert_or_medication_id: str, now: datetime | None = None) -> None:
    """Dismiss by alert id, or by medication id (legacy missed path)."""
    now = now or datetime.now()
    date = _today(now)

    if caregiver_notify.dismiss_stored_alert(alert_or_medication_id):
        return

    # Legacy: treat as medication_id for missed alerts
    _add_dismissed(date, alert_or_medication_id)

    missed_id = _missed_alert_id(date, alert_or_medication_id)
    caregiver_notify.dismiss_stored_alert(missed_id)
