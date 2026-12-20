import unittest
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException
from starlette.requests import Request

from routes import livekit


class TestVoiceConnect(unittest.IsolatedAsyncioTestCase):
    async def test_dispatch_failure_is_not_cached_and_retry_succeeds(self):
        request = livekit.LiveKitConnectRequest(user_identity="demo-test")
        http_request = Request({"type": "http", "headers": [(b"host", b"localhost:8801")]})
        details = {
            "url": "ws://localhost:7880", "token": "test-token", "room": "doseluma-room",
            "user": "demo-test", "agent_name": "AI-LiveKit-Agent",
        }
        with (
            patch.object(livekit.voice_sessions, "get_session", return_value=None),
            patch.object(livekit.voice_sessions, "record_session") as record,
            patch.object(livekit.livekit_service, "get_connection_details", return_value=details),
            patch.object(livekit.livekit_service, "dispatch_agent", new=AsyncMock(side_effect=[False, True])),
            patch.object(livekit.state_bus, "broadcast", new=AsyncMock()),
        ):
            with self.assertRaises(HTTPException) as error:
                await livekit.connect(request, http_request)
            self.assertEqual(error.exception.status_code, 503)
            record.assert_not_called()
            result = await livekit.connect(request, http_request)
            self.assertTrue(result.agent_dispatched)
            record.assert_called_once()
