"""A single scheduled household. All other profiles own private mobile snapshots."""

import os
import secrets
from contextlib import closing

from fastapi import Header, HTTPException

import db
import users


def current(x_user_token: str | None = Header(default=None)):
    user = users.find_by_token(x_user_token)
    if not user:
        raise HTTPException(401, "Invalid or expired session")
    return user


def owner_id():
    with closing(db.get_connection()) as conn:
        row = conn.execute("SELECT user_id FROM schedule_owner").fetchone()
        return row[0] if row else None


def linked(user, patient_id):
    if user["id"] == patient_id:
        return True
    with closing(db.get_connection()) as conn:
        return user["role"] in ("caregiver", "both") and bool(
            conn.execute(
                "SELECT 1 FROM care_links WHERE caregiver_id=? AND patient_id=?",
                (user["id"], patient_id),
            ).fetchone()
        )


def owner(x_user_token: str | None = Header(default=None)):
    user = current(x_user_token)
    if user["id"] != owner_id():
        raise HTTPException(403, "This profile does not own the voice schedule")
    return user


def household(x_user_token: str | None = Header(default=None)):
    user = current(x_user_token)
    if not linked(user, owner_id()):
        raise HTTPException(403, "No access to this schedule")
    return user


def worker(x_agent_token: str | None = Header(default=None)):
    expected = os.getenv("DOSELUMA_AGENT_TOKEN")
    if (
        not expected
        or not x_agent_token
        or not secrets.compare_digest(expected.encode(), x_agent_token.encode())
    ):
        raise HTTPException(401, "Agent authentication required")
    if not owner_id():
        raise HTTPException(403, "Voice schedule needs an owner")


def operator(
    x_user_token: str | None = Header(default=None), x_agent_token: str | None = Header(default=None)
):
    if x_agent_token:
        return worker(x_agent_token)
    return owner(x_user_token)
