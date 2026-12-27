from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

import access

router = APIRouter(prefix="/api", tags=["mobile"])


class Window(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = Field(min_length=1, max_length=128)
    openHour: int = Field(ge=0, le=23, strict=True)
    closeHour: int = Field(ge=0, le=23, strict=True)
    openMinute: int = Field(ge=0, le=59, strict=True)
    closeMinute: int = Field(ge=0, le=59, strict=True)


class Medication(BaseModel):
    model_config = ConfigDict(extra="allow", str_strip_whitespace=True)
    id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=200)
    timeWindows: list[str] = Field(default_factory=list, max_length=100)
    timeWindowIDs: list[str] = Field(default_factory=list, max_length=100)
    isActive: bool = True


class MobileRecord(BaseModel):
    model_config = ConfigDict(extra="allow")
    medicationId: str
    window: str
    status: str
    scheduledDate: str
    takenAt: str | None = None


class Snapshot(BaseModel):
    medications: list[Medication] = Field(max_length=500)
    time_windows: list[Window] = Field(default_factory=list, max_length=100)
    adherence_records: list[MobileRecord] = Field(default_factory=list, max_length=20000)
    vitals: list[dict] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def unique_ids(self):
        for items in (self.medications, self.time_windows):
            if len({item.id.lower() for item in items}) != len(items):
                raise ValueError("Duplicate IDs")
        return self


class MobileSyncRequest(BaseModel):
    device_id: str = Field(min_length=1, max_length=128)
    current_screen: str = ""
    snapshot: Snapshot
    revision: int | None = Field(None, ge=0)


@router.get("/mobile/sync")
def restore(user=Depends(access.current)):
    from mobile_sync import get_snapshot

    return get_snapshot(user["id"])


@router.post("/mobile/sync")
async def mobile_sync(body: MobileSyncRequest, user=Depends(access.current)):
    import mobile_sync as sync_mod
    import scheduler

    try:
        echoed = await asyncio.to_thread(
            sync_mod.save_snapshot, user["id"], body.snapshot.model_dump(), body.revision
        )
    except sync_mod.StaleSnapshot as exc:
        raise HTTPException(409, "Snapshot changed on another device") from exc
    if echoed["schedule_changed"]:
        from routes.state import broadcast_adherence_state

        scheduler.rebuild_if_running()
        await broadcast_adherence_state()

    return {
        "revision": echoed["revision"],
        "server_time": datetime.now(timezone.utc).isoformat(),
        "patient": {
            "id": user["id"],
            "display_name": user["display_name"],
            "phone": user.get("phone", ""),
            "role": user.get("role", "patient"),
        },
        "time_windows": echoed["time_windows"],
        "medications": echoed["medications"],
        "adherence_records": echoed["adherence_records"],
        "vitals": echoed["vitals"],
    }


class ScanLogRequest(BaseModel):
    device_id: str
    medication_id: str | None = None
    scan_type: str
    pill_analysis: dict[str, Any] | None = None
    matches: list[dict[str, Any]] = Field(default_factory=list, max_length=100)
    scanned_at: str


@router.post("/scans", dependencies=[Depends(access.current)])
async def log_scan(body: ScanLogRequest):
    """Fire-and-forget scan analytics — accepted, not persisted."""
    return {"accepted": 1, "synced": 1, "conflicts": []}
