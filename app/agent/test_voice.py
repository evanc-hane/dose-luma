"""Run with the locked agent extra, no microphone, model or external network."""

import asyncio
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import voice_agent as v


class Voice(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.agent = v.ALIMedicationAgent(ai_initiated=False)
        self.agent._report = AsyncMock(return_value="saved")
        self.ctx = Mock()

    async def turn(self, text):
        self.agent._duty = ("a", time.monotonic())
        await self.agent.on_user_turn_completed(self.ctx, SimpleNamespace(text_content=text))

    async def test_locked_session_config(self):
        session = v.AgentSession(turn_handling={"preemptive_generation": {"enabled": False}})
        await session.aclose()

    async def test_forged_and_repeated_tool_arguments(self):
        await self.turn("I did not take it")
        await self.agent.report_medication_status(None, "Taken", "I took it")
        await self.turn("I took it")
        await self.agent.report_medication_status(None, "Taken", "I took it", "other")
        self.agent._report.assert_not_awaited()
        await self.turn("I took it")
        for _ in range(2):
            await self.agent.report_medication_status(None, "Taken", "I took it")
        self.agent._report.assert_awaited_once_with("Taken", "I took it", "a")

    async def test_immediate_distress(self):
        with (
            patch.object(v.ALIMedicationAgent, "session", Mock()) as session,
            self.assertRaises(v.StopResponse),
        ):
            await self.turn("I took it but I need help")
        session.say.assert_called_once()
        self.agent._report.assert_awaited_once_with("Distress", "I took it but I need help", "")

    async def test_clarification_keeps_original_deadline_and_requires_new_evidence(self):
        with patch.object(v.ALIMedicationAgent, "session", Mock()) as session:
            self.agent._duty = duty = ("a", time.monotonic())
            with self.assertRaises(v.StopResponse):
                await self.agent.on_user_turn_completed(self.ctx, SimpleNamespace(text_content="yes"))
            self.assertIn("help", session.say.call_args.args[0])
            self.assertEqual(self.agent._duty, duty)
            await self.agent.report_medication_status(None, "Taken", "yes")
            self.agent._report.assert_not_awaited()
            reply = "I did take my medicine"
            await self.agent.on_user_turn_completed(self.ctx, SimpleNamespace(text_content=reply))
            await self.agent.report_medication_status(None, "Taken", reply)
            self.agent._report.assert_awaited_once_with("Taken", reply, "a")

    async def test_after_clarification_danger_interrupts_or_uncertainty_ends_checkin(self):
        for second in ("help", "yes"):
            self.agent._report.reset_mock()
            with patch.object(v.ALIMedicationAgent, "session", Mock()) as session:
                self.agent._duty = ("a", time.monotonic())
                for text in ("uh", second):
                    with self.assertRaises(v.StopResponse):
                        await self.agent.on_user_turn_completed(self.ctx, SimpleNamespace(text_content=text))
                self.assertIsNone(self.agent._duty)
                self.assertIsNone(self.agent._evidence)
                self.assertEqual(session.say.call_count, 2)
                if second == "help":
                    self.agent._report.assert_awaited_once_with("Distress", second, "")
                else:
                    self.agent._report.assert_not_awaited()

    async def test_expired_followup_cannot_write(self):
        with patch.object(v.ALIMedicationAgent, "session", Mock()):
            with self.assertRaises(v.StopResponse):
                await self.turn("I did")
            start = self.agent._duty[1]
            with patch.object(v.time, "monotonic", return_value=start + 91):
                await self.agent.on_user_turn_completed(self.ctx, SimpleNamespace(text_content="I took it"))
                await self.agent.report_medication_status(None, "Taken", "I took it")
            self.agent._report.assert_not_awaited()

    async def test_local_risk_model_stops_generation(self):
        text = "My hands are shaking uncontrollably"
        with (
            patch.object(v.ALIMedicationAgent, "session", Mock()) as session,
            self.assertRaises(v.StopResponse),
        ):
            await self.turn(text)
        self.agent._report.assert_awaited_once_with("Distress", text, "")
        session.say.assert_called_once()

    async def test_advice_request_bypasses_generation(self):
        with (
            patch.object(v.ALIMedicationAgent, "session", Mock()) as session,
            self.assertRaises(v.StopResponse),
        ):
            await self.turn("Should I take another pill?")
        session.say.assert_called_once()
        self.agent._report.assert_not_awaited()

    async def test_silence_resets_and_fires_once(self):
        give_up = AsyncMock()
        watchdog = v.SilenceWatchdog(Mock(), "Test", give_up)
        with patch.object(v, "_SILENCE_NUDGE_SECONDS", 0), patch.object(v, "_MAX_SILENCE_NUDGES", 1):
            watchdog._schedule()
            watchdog.on_user_state_changed(SimpleNamespace(new_state="speaking"))
            await asyncio.sleep(0)
            self.assertEqual(watchdog._nudge_count, 0)
            for _ in range(3):
                watchdog._schedule()
                await watchdog._task
            give_up.assert_awaited_once()

    async def test_network_retry_preserves_key(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.read.return_value = b'{"applied":{},"state":"Taken"}'
        with (
            patch.object(v.urllib.request, "urlopen", side_effect=[TimeoutError(), response]) as send,
            patch.object(v.time, "sleep"),
        ):
            v._post_adherence_report("Taken", "I took it", "a")
            keys = [call.args[0].get_header("Idempotency-key") for call in send.call_args_list]
            self.assertTrue(keys[0])
            self.assertEqual(keys[0], keys[1])
