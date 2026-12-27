"""Patient-managed caregiver access to individual snapshots."""

from fastapi import APIRouter, Depends, HTTPException

import access
import db
import users

router = APIRouter(prefix="/api", tags=["links"])


@router.put("/link/caregivers/{caregiver_id}")
def authorize(caregiver_id: str, patient=Depends(access.current)):
    caregiver = users.find_by_id(caregiver_id)
    if patient["role"] == "caregiver" or not caregiver or caregiver["role"] == "patient":
        raise HTTPException(403, "Invalid pairing")
    with db.transaction() as tx:
        tx.execute("INSERT OR IGNORE INTO care_links VALUES (?,?)", (patient["id"], caregiver_id))
    return {"linked": True}


@router.delete("/link/caregivers/{caregiver_id}")
async def revoke(caregiver_id: str, patient=Depends(access.current)):
    from state_bus import state_bus

    with db.transaction() as tx:
        removed = tx.execute(
            "DELETE FROM care_links WHERE patient_id=? AND caregiver_id=?", (patient["id"], caregiver_id)
        )
    if removed.rowcount and patient["id"] == access.owner_id():
        await state_bus.revoke(caregiver_id)
    return {"linked": False}


@router.get("/link/patients")
def list_patients(user=Depends(access.current)):
    if user["role"] == "patient":
        raise HTTPException(403, "Caregiver access required")
    patients = [p for p in users.list_users() if p["role"] != "caregiver" and access.linked(user, p["id"])]
    return {
        "links": [
            {
                "link_id": u["id"],
                "user_id": u["id"],
                "display_name": u["display_name"],
                "phone": u.get("phone", ""),
                "linked_at": u.get("created_at", ""),
            }
            for u in patients
        ]
    }


@router.get("/patients/{patient_id}/adherence")
def patient_adherence(patient_id: str, date: str = "", user=Depends(access.current)):
    if not access.linked(user, patient_id):
        raise HTTPException(403, "No access to this profile")
    import mobile_sync as sync_mod

    snapshot = sync_mod.get_snapshot(patient_id)
    records = [
        {
            "medication_name": r.get("medicationName", ""),
            "dosage": r.get("dosage", ""),
            "window": r.get("window", ""),
            "status": r.get("status", ""),
            "taken_at": r.get("takenAt") or None,
        }
        for r in snapshot["adherence_records"]
        if not date or str(r.get("scheduledDate", ""))[:10] == date[:10]
    ]
    return {"records": records}


@router.get("/patients/{patient_id}/medications")
def patient_medications(patient_id: str, user=Depends(access.current)):
    if not access.linked(user, patient_id):
        raise HTTPException(403, "No access to this profile")
    import mobile_sync as sync_mod

    snapshot = sync_mod.get_snapshot(patient_id)
    medications = [
        {
            "id": m.get("id", ""),
            "name": m.get("name", ""),
            "dosage": m.get("dosage", ""),
            "time_windows": m.get("timeWindows", []),
            "is_active": m.get("isActive", True),
        }
        for m in snapshot["medications"]
    ]
    return {"medications": medications}
