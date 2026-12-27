"""Authenticated state stream. Reconnects always begin with a fresh snapshot."""

import asyncio

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

import access
import adherence
from state_bus import state_bus

router = APIRouter(tags=["state"])


def _snapshot(kind="snapshot"):
    return {
        "type": kind,
        "medications": adherence.today_status(),
        "alerts": adherence.list_alerts(sync=False),
    }


async def broadcast_adherence_state():
    await state_bus.broadcast(lambda: _snapshot("adherence_update"))


@router.websocket("/ws/state")
async def ws_state(websocket: WebSocket):
    try:
        token = websocket.headers.get("x-user-token")
        user = await asyncio.to_thread(access.household, token)

        def authorized_snapshot():
            access.household(token)
            return _snapshot()

        await state_bus.connect(websocket, user["id"], authorized_snapshot)
        while True:
            await websocket.receive_text()
    except HTTPException:
        await websocket.close(code=1008)
    except (WebSocketDisconnect, asyncio.TimeoutError):
        pass
    finally:
        state_bus.disconnect(websocket)
