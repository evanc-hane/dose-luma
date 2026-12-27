"""Profile creation and authenticated re-entry. Names alone never recover sessions."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any

import db


def _row_to_user(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "display_name": row["display_name"],
        "phone": row["phone"],
        "role": row["role"],
        "token": row["token"],
        "created_at": row["created_at"],
        "push_token": row["push_token"],
    }


def register_or_login(
    *, username: str, display_name: str, phone: str, role: str, password: str = "", proof: str = ""
) -> dict[str, Any]:
    """Create a session or recover an existing profile with proof."""
    username = username.strip()
    if not username:
        raise ValueError("Name is required")

    if password and len(password) < 10:
        raise ValueError("Use at least ten characters")
    token = secrets.token_hex(32)
    conn = db.get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT * FROM users WHERE username = ? COLLATE NOCASE", (username,)
        ).fetchone()

        if existing is not None:
            check = conn.execute(
                "SELECT salt, verifier FROM profile_credentials WHERE user_id=?", (existing["id"],)
            ).fetchone()
            authorized = bool(proof) and secrets.compare_digest(existing["token"].encode(), proof.encode())
            if not authorized and not (
                check
                and password
                and secrets.compare_digest(check["verifier"], _derive(password, check["salt"]))
            ):
                raise PermissionError("Existing profile requires proof")
            if authorized and password:
                _set_password(conn, existing["id"], password)
            conn.commit()
            return _row_to_user(existing)

        user = {
            "id": uuid.uuid4().hex,
            "username": username,
            "display_name": display_name.strip() or username,
            "phone": phone.strip(),
            "role": role or "patient",
            "token": token,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "push_token": None,
        }
        conn.execute(
            "INSERT INTO users (id, username, display_name, phone, role, token, created_at, push_token) "
            "VALUES (:id, :username, :display_name, :phone, :role, :token, :created_at, :push_token)",
            user,
        )
        if password:
            _set_password(conn, user["id"], password)
        if (
            role in ("patient", "both")
            and not conn.execute(
                "SELECT 1 FROM users WHERE role IN ('patient','both') AND id<>?", (user["id"],)
            ).fetchone()
        ):
            conn.execute("INSERT OR IGNORE INTO schedule_owner VALUES (1,?)", (user["id"],))
        conn.commit()
        return user
    finally:
        conn.close()


def find_by_token(token: str) -> dict[str, Any] | None:
    if not token:
        return None
    conn = db.get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE token = ?", (token,)).fetchone()
        return _row_to_user(row) if row else None
    finally:
        conn.close()


def find_by_id(user_id: str) -> dict[str, Any] | None:
    conn = db.get_connection()
    try:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return _row_to_user(row) if row else None
    finally:
        conn.close()


def list_users(role: str | None = None) -> list[dict[str, Any]]:
    conn = db.get_connection()
    try:
        if role:
            rows = conn.execute("SELECT * FROM users WHERE role = ?", (role,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM users").fetchall()
        return [_row_to_user(r) for r in rows]
    finally:
        conn.close()


def update_phone(user_id: str, phone: str) -> None:
    conn = db.get_connection()
    try:
        conn.execute("UPDATE users SET phone = ? WHERE id = ?", (phone.strip(), user_id))
        conn.commit()
    finally:
        conn.close()


def update_push_token(user_id: str, push_token: str) -> None:
    conn = db.get_connection()
    try:
        conn.execute("UPDATE users SET push_token = ? WHERE id = ?", (push_token, user_id))
        conn.commit()
    finally:
        conn.close()


def _derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1)


def _set_password(conn, user_id, password):
    salt = secrets.token_bytes(16)
    conn.execute(
        "INSERT OR REPLACE INTO profile_credentials VALUES (?,?,?)", (user_id, salt, _derive(password, salt))
    )
