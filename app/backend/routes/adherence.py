"""Validated HTTP entry points for manual and spoken check-ins."""

from __future__ import annotations

import asyncio
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Query
from pydantic import BaseModel, Field

import access
import adherence
import caregiver_notify
import checkins
import intent
import users
from routes.state import broadcast_adherence_state

router = APIRouter(prefix="/api", tags=["adherence"])
RetryKey = Annotated[str | None, Header(alias="Idempotency-Key", pattern=r"^[a-zA-Z0-9_.:-]{1,128}$")]


@router.get("/adherence", dependencies=[Depends(access.operator)])
def get_adherence():
    return {"medications": adherence.today_status()}


@router.get("/adherence/history", dependencies=[Depends(access.operator)])
def get_adherence_history(days: int = Query(default=7, ge=1, le=90)):
    return {"days": adherence.history(days=days)}


async def _commit(background, kind, payload, result, key):
    try:
        response, alert = await asyncio.to_thread(checkins.commit, kind, payload, result, key)
    except adherence.DuplicateDoseError as exc:
        raise HTTPException(
            409, {"error": "duplicate_dose", "medication_id": exc.medication_id, "taken_at": exc.taken_at}
        ) from exc
    except checkins.ReplayConflict as exc:
        raise HTTPException(409, "Idempotency key reused with different input") from exc
    except ValueError as exc:
        raise HTTPException(404, "Unknown medication") from exc
    if alert:
        background.add_task(caregiver_notify.notify_committed, alert)
    background.add_task(broadcast_adherence_state)
    return response


@router.post("/adherence/{medication_id}/taken", dependencies=[Depends(access.owner)])
async def post_adherence_taken(
    medication_id: str,
    background: BackgroundTasks,
    key: RetryKey = None,
    window: str | None = None,
    day: str | None = None,
):
    payload = {"medication_id": medication_id, "window": window, "day": day}
    return await _commit(background, "manual", payload, None, key)


@router.post("/alerts/help", dependencies=[Depends(access.owner)])
async def request_help(background: BackgroundTasks, key: RetryKey = None):
    """An explicit button press bypasses speech recognition and model availability."""
    result = dict(
        state="Distress",
        method="manual",
        rationale="help_button",
        abstained=False,
        confidence=1.0,
        confidence_kind="user_action",
        fallback=False,
    )
    return await _commit(background, "help", {}, result, key)


class IntentClassifyBody(BaseModel):
    transcript: str = Field(max_length=2000)
    medication_id: str | None = Field(default=None, max_length=128)
    use_llm: bool = True


@router.post("/intent/classify", dependencies=[Depends(access.owner)])
async def post_intent_classify(body: IntentClassifyBody, background: BackgroundTasks, key: RetryKey = None):
    result = await intent.infer(body.transcript, use_llm=body.use_llm)
    return await _commit(background, "classify", body.model_dump(), result, key)


class ReportStateBody(BaseModel):
    state: intent.IntentState
    medication_id: str | None = Field(default=None, max_length=128)
    transcript: str = Field(default="", max_length=2000)


@router.post("/adherence/report", dependencies=[Depends(access.worker)])
async def post_adherence_report(body: ReportStateBody, background: BackgroundTasks, key: RetryKey = None):
    result = intent.validate_report(body.state, body.transcript)
    return await _commit(background, "report", body.model_dump(), result, key)


def _as_missed_alert(alert: dict, patient: dict | None) -> dict:
    created = alert.get("created_at") or ""
    scheduled_date = created.split("T")[0] if created else ""
    return {
        "id": alert["id"],
        "type": alert["type"],
        "priority": alert["priority"],
        "patient_id": patient["id"] if patient else "",
        "patient_name": patient["display_name"] if patient else "Patient",
        "medication_name": alert.get("name", ""),
        "window_name": alert.get("time", ""),
        "scheduled_date": scheduled_date,
        "alerted_at": created,
        "action": None,
        "action_by": None,
        "action_at": None,
    }


@router.get("/alerts")
async def get_alerts(background: BackgroundTasks, user=Depends(access.current)):
    owner = await asyncio.to_thread(access.owner_id)
    if not await asyncio.to_thread(access.linked, user, owner):
        return {"alerts": []}
    patient = await asyncio.to_thread(users.find_by_id, owner)
    created = await asyncio.to_thread(adherence.sync_missed_alerts, defer=True)
    for alert in created:
        background.add_task(caregiver_notify.notify_committed, alert)
    alerts = await asyncio.to_thread(adherence.list_alerts, sync=False)
    return {"alerts": [_as_missed_alert(a, patient) for a in alerts]}


@router.post("/alerts/{alert_id}/dismiss", dependencies=[Depends(access.household)])
async def post_alert_dismiss(alert_id: str):
    """Caregiver acknowledges an alert (by alert id or medication id)."""
    await asyncio.to_thread(adherence.dismiss_alert, alert_id)
    await broadcast_adherence_state()
    return {"status": "dismissed", "id": alert_id}


class AlertAction(BaseModel):
    action: Literal["acknowledged", "called", "messaged", "visit_scheduled", "delegated"]


@router.post("/alerts/{alert_id}/action", dependencies=[Depends(access.household)])
async def post_alert_action(alert_id: str, body: AlertAction):
    """DoseLuma Swift app's caregiver alert action (any action dismisses it —
    there's no per-action state machine on the backend today)."""
    await asyncio.to_thread(adherence.dismiss_alert, alert_id)
    await broadcast_adherence_state()
    return {}
