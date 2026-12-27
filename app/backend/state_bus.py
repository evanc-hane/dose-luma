"""Single-process household broadcast with bounded sends and revocation."""

import asyncio

from fastapi import WebSocket


class StateBus:
    def __init__(self):
        self._connections: dict[WebSocket, str] = {}
        self._lock = asyncio.Lock()

    async def connect(self, websocket, user_id="", snapshot=None):
        await websocket.accept()
        async with self._lock:
            if snapshot:
                await asyncio.wait_for(websocket.send_json(await asyncio.to_thread(snapshot)), 2)
            self._connections[websocket] = user_id

    def disconnect(self, websocket):
        self._connections.pop(websocket, None)

    async def revoke(self, user_id):
        async with self._lock:
            for socket, identity in tuple(self._connections.items()):
                if identity == user_id:
                    self.disconnect(socket)
                    try:
                        await asyncio.wait_for(socket.close(code=1008), 1)
                    except (RuntimeError, OSError, asyncio.TimeoutError):
                        pass

    async def _send(self, socket, message):
        try:
            await asyncio.wait_for(socket.send_json(message), timeout=1)
        except Exception:
            self.disconnect(socket)
            try:
                await asyncio.wait_for(socket.close(code=1013), timeout=0.25)
            except Exception:
                pass

    async def broadcast(self, message):
        async with self._lock:
            if self._connections and callable(message):
                message = await asyncio.to_thread(message)
            await asyncio.gather(*(self._send(ws, message) for ws in tuple(self._connections)))


state_bus = StateBus()
