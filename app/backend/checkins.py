"""One transaction for a check-in, its audit record, and a retry receipt."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime

import adherence
import db
import intent


class ReplayConflict(Exception):
    pass


def commit(kind: str, payload: dict, result: dict | None, key: str | None):
    """Return (response, newly created alert). Never send notifications in a transaction."""
    mid = payload.get("medication_id")
    encoded = json.dumps([kind, payload], sort_keys=True).encode()
    fingerprint = hashlib.sha256(encoded).hexdigest()
    with db.transaction() as tx:
        if key:
            tx.execute("DELETE FROM request_receipts WHERE created < ?", (int(time.time()) - 86400,))
            prior = tx.execute("SELECT * FROM request_receipts WHERE key=?", (key,)).fetchone()
            if prior:
                if prior["fingerprint"] != fingerprint:
                    raise ReplayConflict
                return json.loads(prior["response"]), None

        now = datetime.now()
        alert = None
        if kind == "manual":
            if payload.get("window") is not None:
                if (
                    payload.get("day") != now.date().isoformat()
                    or not tx.execute(
                        "SELECT 1 FROM mobile_schedule WHERE medication_id=? AND window_id=?",
                        (mid, payload["window"]),
                    ).fetchone()
                ):
                    raise ValueError("No matching reminder for this window and day")
            response = adherence.mark_taken(mid, now, conn=tx)
        else:
            state = result["state"]
            if state == "Taken" and intent.decide(payload["transcript"])[0] != "Taken":
                raise ValueError("Completion evidence required")
            med = adherence._resolve_med(mid, tx)
            if state == "Taken" and med:
                words = payload["transcript"].casefold()
                hour = int(med["time"][:2])
                if ("morning" in words and hour >= 12) or ("evening" in words and hour < 17):
                    result = {**intent.classify_heuristic(""), "rationale": "different_dose_period"}
            if state in ("Taken", "Delayed", "Refused") and not med:
                result = {**intent.classify_heuristic(""), "rationale": "unknown_or_ambiguous_medication"}
            if result["abstained"]:
                applied = dict(
                    action="clarify",
                    state="Confused",
                    locked=bool(med and adherence.is_locked(med["id"], now, tx)),
                    duplicate=False,
                    medication_id=mid,
                    alert=None,
                    agent_hint="Ask which dose and whether it has already been taken. No change saved.",
                )
            else:
                applied = adherence.apply_intent(result["state"], medication_id=mid, now=now, conn=tx)
                alert = applied["alert"]
            intent.log_classification(
                transcript="", result=result, medication_id=applied["medication_id"], now=now, conn=tx
            )
            response = {**result, "applied": applied}
        if key:
            tx.execute(
                "INSERT INTO request_receipts(key,fingerprint,response,created) VALUES(?,?,?,?)",
                (key, fingerprint, json.dumps(response), int(time.time())),
            )
        return response, alert
