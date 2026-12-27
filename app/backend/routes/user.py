"""Logged-in user's own profile + push token registration."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

import access

router = APIRouter(prefix="/api", tags=["user"])


class ProfileUpdateRequest(BaseModel):
    phone: str = Field(max_length=40)


@router.post("/user/profile")
def update_profile(body: ProfileUpdateRequest, user=Depends(access.current)):
    import users as users_mod

    users_mod.update_phone(user["id"], body.phone)
    return {}


class PushTokenRequest(BaseModel):
    user_id: str
    device_token: str = Field(min_length=1, max_length=512)
    device_id: str = ""


@router.post("/users/push-token")
def register_push_token(body: PushTokenRequest, user=Depends(access.current)):
    import users as users_mod

    if user["id"] != body.user_id:
        raise HTTPException(403, "Incorrect profile")
    users_mod.update_push_token(user["id"], body.device_token)
    return {}
