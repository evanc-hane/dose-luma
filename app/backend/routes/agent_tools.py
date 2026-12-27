"""HTTP surface for the voice agent's tools — duty check, medications CRUD,
notes CRUD. Thin dispatch only; every SQL statement lives in duties.py /
medications_crud.py / notes.py, not here.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import access
from routes.state import broadcast_adherence_state

router = APIRouter(prefix="/api", tags=["agent"])


@router.get("/agent/duty")
def get_duty():
    """IDLE (companion mode) vs MEDICATION_ALERT — see duties.py."""
    import duties

    return duties.compute_duty()


CrudAction = Literal["create", "read", "update", "delete"]


class MedicationCrudBody(BaseModel):
    action: CrudAction
    medication_id: str = Field("", max_length=128)
    name: str = Field("", max_length=200)
    time: str = Field("", max_length=5)


@router.post("/medications/crud", dependencies=[Depends(access.owner)])
async def medications_crud(body: MedicationCrudBody):
    import medications_crud as crud
    import scheduler

    try:
        if body.action == "create":
            result = crud.create_medication(body.name, body.time)
        elif body.action == "read":
            result = crud.read_medications()
        elif body.action == "update":
            result = crud.update_medication(
                body.medication_id, name=body.name or None, time=body.time or None
            )
        elif body.action == "delete":
            result = {"deleted": crud.delete_medication(body.medication_id)}
        else:
            raise HTTPException(status_code=400, detail=f"Unknown action {body.action!r}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if body.action in ("create", "update", "delete"):
        scheduler.rebuild_if_running()
        await broadcast_adherence_state()
    return {"action": body.action, "result": result}


class NoteCrudBody(BaseModel):
    action: CrudAction
    note_id: str = Field("", max_length=128)
    title: str = Field("", max_length=200)
    content_markdown: str = Field("", max_length=2000)


@router.post("/notes/crud")
def notes_crud(body: NoteCrudBody):
    import notes

    try:
        if body.action == "create":
            result = notes.create_note(body.title, body.content_markdown)
        elif body.action == "read":
            result = notes.get_note(body.note_id) if body.note_id else notes.list_notes()
        elif body.action == "update":
            result = notes.update_note(
                body.note_id, title=body.title or None, content_markdown=body.content_markdown or None
            )
        elif body.action == "delete":
            result = {"deleted": notes.delete_note(body.note_id)}
        else:
            raise HTTPException(status_code=400, detail=f"Unknown action {body.action!r}")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return {"action": body.action, "result": result}
