"""Profile registration and session recovery."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    display_name: str = Field(max_length=100)
    phone: str = Field(default="", max_length=40)
    password: str = Field(default="", max_length=256)
    role: Literal["patient", "both", "caregiver"] = "patient"


class RefreshRequest(BaseModel):
    token: str


class AuthResponse(BaseModel):
    user_id: str
    display_name: str
    role: str
    phone: str | None = None
    token: str
    api_key: str | None = None


@router.post("/register", response_model=AuthResponse)
def register(body: RegisterRequest, x_user_token: str | None = Header(default=None)):
    import users as users_mod

    try:
        user = users_mod.register_or_login(
            username=body.username,
            display_name=body.display_name,
            phone=body.phone,
            role=body.role,
            password=body.password,
            proof=x_user_token or "",
        )
    except PermissionError as exc:
        raise HTTPException(403, "Profile name or password unavailable") from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return AuthResponse(
        user_id=user["id"],
        display_name=user["display_name"],
        role=user["role"],
        phone=user.get("phone"),
        token=user["token"],
    )


@router.post("/refresh", response_model=AuthResponse)
def refresh(body: RefreshRequest):
    """Look up the session by its current token. Tokens don't expire today,
    so this just re-confirms the session rather than rotating anything."""
    import users as users_mod

    user = users_mod.find_by_token(body.token)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or expired token")

    return AuthResponse(
        user_id=user["id"],
        display_name=user["display_name"],
        role=user["role"],
        phone=user.get("phone"),
        token=user["token"],
    )
