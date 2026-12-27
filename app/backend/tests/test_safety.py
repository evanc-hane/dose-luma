import asyncio
import os
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

import adherence
import caregiver_notify
import db
import intent
import reminders
from index import app
from state_bus import StateBus

CASES = {
    "I haven't taken it.": "Delayed",
    "I didn't take it.": "Delayed",
    "I took it yesterday, not today.": "Confused",
    "I'll take it now.": "Delayed",
    "I don't remember if I took it.": "Confused",
    "I took it, but I need help.": "Distress",
}


class Policy(unittest.TestCase):
    def test_regression(self):
        for text, state in CASES.items():
            with self.subTest(text=text):
                self.assertEqual(intent.classify_heuristic(text)["state"], state)
                self.assertEqual(intent.validate_report("Taken", text)["state"], state)

    def test_high_score_is_not_authority(self):
        wrong = intent._parse_llm_json('{"state":"Taken","confidence":1}')
        for text in [
            *CASES,
            "I didn't not take it",
            "yes",
            "I took",
            "I took a taxi",
            "I’ve taken it?",
            "I have a dog",
            "I took it…",
            "she took it",
            "I took it last week",
            "I took it but now I can't breathe",
        ]:
            self.assertNotEqual(intent.combine(intent.classify_heuristic(text), wrong)["state"], "Taken")
        self.assertTrue(
            intent.combine(intent.classify_heuristic("I took it"), dict(wrong, state="Delayed"))["abstained"]
        )
        self.assertTrue(
            intent.combine(intent.classify_heuristic("yes"), dict(wrong, confidence=0.2))["fallback"]
        )

    def test_bad_json(self):
        for raw in [
            None,
            10,
            "",
            "[]",
            "false",
            "null",
            "x{}",
            '{"state":"Taken"}',
            '{"state":"NoResponse","confidence":1}',
            '{"state":"Taken","confidence":NaN}',
            '{"state":"Taken","confidence":true}',
            '{"state":"Taken","confidence":-1}',
            '{"state":"Taken","confidence":"1"}',
            '{"state":"Taken","confidence":2}',
            '{"state":"Taken","confidence":1,"state":"Delayed"}',
        ]:
            self.assertIsNone(intent._parse_llm_json(raw))
        self.assertEqual(intent._parse_llm_json('{"state":"Delayed","confidence":0.9}')["state"], "Delayed")

    def test_provider_failures(self):
        for failure in [TimeoutError(), ConnectionError(), ValueError()]:
            with (
                patch.object(intent.config, "llm_api_key", return_value="stub"),
                patch.object(intent.urllib.request, "urlopen", side_effect=failure),
            ):
                answer = intent.classify_utterance("I haven't taken it")
                self.assertTrue(answer["fallback"])
                self.assertNotEqual(answer["state"], "Taken")

    def test_emergency_skips_provider(self):
        with patch.object(intent, "classify_llm") as model:
            self.assertEqual(intent.classify_utterance("i can t breathe")["state"], "Distress")
            model.assert_not_called()


class Storage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for mocker in [
            patch.object(db, "DB_PATH", Path(tmp.name) / "isolated.db"),
            patch.dict(
                os.environ,
                {
                    "DOSELUMA_AGENT_TOKEN": "offline-worker",
                    "CAREGIVER_WEBHOOK_URL": "",
                    "TWILIO_ACCOUNT_SID": "",
                },
            ),
            patch.object(caregiver_notify, "deliver"),
            patch.object(caregiver_notify, "_schedule_escalation"),
            patch("index.medication_scheduler.start"),
            patch("index.medication_scheduler.shutdown"),
        ]:
            mocker.start()
            self.addCleanup(mocker.stop)
        db.init_db()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.owner = self.new_profile("Test")
        self.h = {"x-user-token": self.owner["token"]}
        self.agent = {"x-agent-token": "offline-worker"}
        reminders.save_reminders({"medications": [{"id": "a", "name": "Demo", "time": "23:59"}]})

    def new_profile(self, name, role="patient", password=""):
        res = self.client.post(
            "/api/auth/register",
            json={"username": name, "display_name": name, "role": role, "password": password},
        )
        self.assertEqual(res.status_code, 200)
        return res.json()

    def count(self, table):
        with closing(db.get_connection()) as conn:
            return conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]

    def test_concurrent_insert(self):
        def submit(_):
            try:
                adherence.mark_taken("a")
                return True
            except adherence.DuplicateDoseError:
                return False

        with ThreadPoolExecutor(8) as pool:
            self.assertEqual(sum(pool.map(submit, range(16))), 1)
        self.assertEqual(self.count("adherence_taken"), 1)
        self.assertEqual(self.count("adherence_dismissed"), 1)

    def test_retry_after_reinitialization(self):
        path = "/api/adherence/report"
        headers = {**self.agent, "Idempotency-Key": "turn-1"}
        body = {"state": "Taken", "transcript": "I took it", "medication_id": "a"}
        with ThreadPoolExecutor(4) as pool:
            answers = list(
                pool.map(lambda _: self.client.post(path, headers=headers, json=body).json(), range(4))
            )
        self.assertTrue(all(a["applied"]["action"] == "marked_taken" for a in answers))
        db.init_db()
        self.assertEqual(self.client.post(path, headers=headers, json=body).json(), answers[0])
        self.assertEqual(
            self.client.post(path, headers=headers, json=dict(body, transcript="yes")).status_code, 409
        )
        self.assertEqual(self.count("intent_log"), 1)
        self.assertEqual(self.count("caregiver_alerts"), 0)
        self.assertTrue(self.client.post(path, headers=self.agent, json=body).json()["applied"]["duplicate"])
        self.assertEqual(self.count("caregiver_alerts"), 1)
        caregiver_notify.deliver.assert_called_once()

    def test_rollback_if_audit_fails(self):
        import checkins

        with (
            patch.object(intent, "log_classification", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            checkins.commit(
                "report",
                {"medication_id": "a", "transcript": "I took it"},
                intent.classify_heuristic("I took it"),
                "failure",
            )
        for table in ["request_receipts", "adherence_taken", "adherence_dismissed"]:
            self.assertEqual(self.count(table), 0)

    def test_two_ingress_paths(self):
        for text, state in CASES.items():
            for path, headers, extra in [
                ("/api/adherence/report", self.agent, {"state": "Taken"}),
                ("/api/intent/classify", self.h, {"use_llm": False}),
            ]:
                body = {"medication_id": "a", "transcript": text, **extra}
                self.assertEqual(self.client.post(path, headers=headers, json=body).json()["state"], state)
        self.assertFalse(adherence.is_locked("a"))
        with closing(db.get_connection()) as conn:
            self.assertEqual(
                conn.execute("SELECT count(*) FROM intent_log WHERE transcript<>''").fetchone()[0], 0
            )
            self.assertNotIn("haven't", str(caregiver_notify.list_stored_alerts()))

    def test_invalid_input_and_missing_context(self):
        path = "/api/adherence/report"
        self.assertEqual(self.client.post(path, headers=self.h, json={"state": "Taken"}).status_code, 401)
        self.assertEqual(
            self.client.post(path, headers=self.agent, json={"state": "Taken"}).json()["applied"]["action"],
            "clarify",
        )
        bad = self.client.post(path, headers=self.agent, json={"state": "private invalid text"})
        self.assertEqual(bad.status_code, 422)
        self.assertNotIn("private invalid text", bad.text)
        reminders.save_reminders({"medications": []})
        for text, expected in [("I took it", "clarify"), ("I took it, help", "alerted")]:
            answer = self.client.post(path, headers=self.agent, json={"state": "Taken", "transcript": text})
            self.assertEqual(answer.json()["applied"]["action"], expected)

    def test_private_snapshots_and_authorization(self):
        other = self.new_profile("Other")
        other_h = {"x-user-token": other["token"]}
        path = "/api/mobile/sync"
        body = {
            "device_id": "one",
            "revision": 0,
            "snapshot": {"medications": [{"id": "x", "name": "Private"}]},
        }
        res = self.client.post(path, headers=other_h, json=body).json()
        self.assertEqual([m["id"] for m in res["medications"]], ["x"])
        self.assertEqual(self.client.post(path, headers=other_h, json=body).json()["revision"], 1)
        body["snapshot"]["medications"] = []
        self.assertEqual(self.client.post(path, headers=other_h, json=body).status_code, 409)
        self.assertNotIn("Private", self.client.get(path, headers=self.h).text)
        self.assertEqual(self.client.get("/api/adherence", headers=other_h).status_code, 403)
        self.assertEqual(self.client.get("/api/adherence").status_code, 401)
        self.assertEqual(self.client.get("/api/alerts", headers={"x-user-token": "invalid"}).status_code, 401)
        cg = self.new_profile("Carer", "caregiver")
        h = {"x-user-token": cg["token"]}
        url = "/api/patients/" + other["user_id"] + "/medications"
        self.assertEqual(self.client.get(url, headers=h).status_code, 403)
        link = "/api/link/caregivers/" + cg["user_id"]
        self.assertEqual(self.client.put(link, headers=other_h).status_code, 200)
        self.assertIn("Private", self.client.get(url, headers=h).text)
        self.assertEqual(self.client.delete(link, headers=other_h).status_code, 200)
        self.assertEqual(self.client.get(url, headers=h).status_code, 403)

    def test_no_name_only_takeover(self):
        body = {"username": "TEST", "display_name": "Someone", "role": "both"}
        self.assertEqual(self.client.post("/api/auth/register", json=body).status_code, 403)
        user = self.new_profile("Example", password="synthetic-test")
        self.assertEqual(self.new_profile("Example", "both", "synthetic-test"), user)

    def test_voice_window_bridge_and_stale_submission(self):
        path = "/api/mobile/sync"
        snapshot = {
            "time_windows": [{"id": "am", "openHour": 9, "openMinute": 0, "closeHour": 10, "closeMinute": 5}],
            "medications": [{"id": "m", "name": "Demo", "timeWindows": ["am"], "dosage": "sample"}],
        }
        body = {"device_id": "phone", "snapshot": snapshot, "revision": 0}
        first = self.client.post(path, headers=self.h, json=body).json()
        self.assertEqual(len(first["medications"]), 2)
        confirm = "/api/adherence/m/taken"
        for day, window in [("2000-01-01", "am"), (date.today().isoformat(), "pm")]:
            self.assertEqual(
                self.client.post(confirm, headers=self.h, params={"window": window, "day": day}).status_code,
                404,
            )
        self.assertFalse(adherence.is_locked("m"))
        self.assertEqual(
            self.client.post(
                confirm, headers=self.h, params={"window": "am", "day": date.today().isoformat()}
            ).status_code,
            200,
        )
        for _ in range(2):
            result = self.client.post(path, headers=self.h, json=body).json()
            self.assertEqual(len(result["adherence_records"]), 1)
            self.assertEqual(result["adherence_records"][0]["window"], "am")
            self.assertEqual(result["adherence_records"][0]["status"], "taken")
            self.assertEqual(self.count("medications"), 2)
        body["revision"] = first["revision"]
        snapshot["medications"] = []
        self.assertEqual(self.client.post(path, headers=self.h, json=body).status_code, 200)
        self.assertEqual([m["id"] for m in reminders.load_reminders()["medications"]], ["a"])
        self.assertTrue(adherence.is_locked("m"))

    def test_process_restart_recovers_receipt_and_lock(self):
        import checkins

        payload = {"medication_id": "a"}
        answer, _ = checkins.commit("manual", payload, None, "restart-test")
        code = (
            "import db,checkins,adherence; db.init_db(); "
            "assert adherence.is_locked('a'); "
            "print(checkins.commit('manual',{'medication_id':'a'},None,'restart-test')[0]['taken_at'])"
        )
        env = {k: os.environ[k] for k in ("PATH", "SystemRoot", "TEMP", "TMP") if k in os.environ}
        env.update(DOSELUMA_DB_PATH=str(db.DB_PATH), PYTHON_DOTENV_DISABLED="1")
        actual = subprocess.check_output([sys.executable, "-B", "-c", code], env=env, text=True, timeout=15)
        self.assertEqual(actual.strip(), answer["taken_at"])

    def test_readiness_tracks_scheduler(self):
        with patch("index.MedicationScheduler.running", True):
            self.assertEqual(self.client.get("/api/ready").status_code, 200)
        with patch("index.MedicationScheduler.running", False):
            self.assertEqual(self.client.get("/api/ready").status_code, 503)
            self.assertEqual(self.client.get("/api/health").status_code, 200)

    def test_missed_alert_once_and_ack_on_late_confirmation(self):
        from datetime import datetime

        now = datetime(2026, 1, 1, 21)
        reminders.save_reminders({"medications": [{"id": "a", "name": "Demo", "time": "07:00"}]})
        with ThreadPoolExecutor(4) as pool:
            created = list(pool.map(lambda _: adherence.sync_missed_alerts(now, defer=True), range(8)))
        self.assertEqual(sum(map(len, created)), 1)
        adherence.mark_taken("a", now)
        self.assertTrue(caregiver_notify.is_acknowledged("missed:2026-01-01:a"))

    def test_scheduler_failure_and_already_taken(self):
        import scheduler

        dispatch = AsyncMock(side_effect=OSError())
        instance = scheduler.MedicationScheduler(dispatch, "demo")
        asyncio.run(instance._fire("a", "Demo", "23:59"))
        self.assertFalse(scheduler.recent_events()[-1]["agent_dispatched"])
        adherence.mark_taken("a")
        asyncio.run(instance._fire("a", "Demo", "23:59"))
        dispatch.assert_awaited_once()

    def test_model_distress_override_bypasses_provider_and_dose_write(self):
        with patch.object(intent, "classify_llm", side_effect=AssertionError):
            response = self.client.post(
                "/api/intent/classify",
                headers=self.h,
                json={
                    "transcript": "My hands are shaking uncontrollably",
                    "medication_id": "a",
                    "use_llm": True,
                },
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["method"], "tfidf_risk")
        self.assertEqual(response.json()["applied"]["alert"]["priority"], "critical")
        self.assertEqual(self.count("caregiver_alerts"), 1)
        self.assertEqual(self.count("adherence_taken"), 0)

    def test_help_button_works_without_medication_or_voice(self):
        reminders.save_reminders({"medications": []})
        with patch.object(intent, "classify_llm") as llm:
            for _ in range(2):
                response = self.client.post(
                    "/api/alerts/help", headers={**self.h, "Idempotency-Key": "help1"}
                )
                self.assertEqual(response.json()["applied"]["alert"]["priority"], "critical")
            llm.assert_not_called()
        self.assertEqual(self.count("caregiver_alerts"), 1)
        self.assertEqual(self.count("adherence_taken"), 0)

    def test_earlier_period_cannot_confirm_evening_dose(self):
        response = self.client.post(
            "/api/intent/classify",
            headers=self.h,
            json={"transcript": "I took it this morning", "medication_id": "a", "use_llm": False},
        )
        self.assertEqual(response.json()["applied"]["action"], "clarify")
        self.assertFalse(adherence.is_locked("a"))

    def test_socket_reconnect(self):
        with self.assertRaises(WebSocketDisconnect), self.client.websocket_connect("/ws/state"):
            pass
        with self.client as client:
            with client.websocket_connect("/ws/state", headers=self.h) as ws:
                self.assertEqual(ws.receive_json()["type"], "snapshot")
                client.post("/api/adherence/a/taken", headers=self.h)
                self.assertEqual(ws.receive_json()["medications"][0]["status"], "taken")
            with client.websocket_connect("/ws/state", headers=self.h) as ws:
                self.assertEqual(ws.receive_json()["medications"][0]["status"], "taken")

    def test_migration_down_and_up(self):
        adherence.mark_taken("a")
        with closing(db.get_connection()) as conn:
            conn.executescript(Path("migrations/001_integrity.down.sql").read_text())
            self.assertEqual(conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")
        db.init_db()
        self.assertTrue(adherence.is_locked("a"))
        self.assertEqual(self.count("schedule_owner"), 1)


class Network(unittest.IsolatedAsyncioTestCase):
    async def test_model_does_not_block_event_loop(self):
        import time

        with patch.object(intent, "classify_llm", side_effect=lambda *a, **k: time.sleep(0.1)):
            task = asyncio.create_task(intent.infer("I'm about to take it", use_llm=True))
            await asyncio.sleep(0.01)
            self.assertFalse(task.done())
            self.assertTrue((await task)["fallback"])

    async def test_disconnect_during_broadcast(self):
        bus = StateBus()
        a, b = AsyncMock(), AsyncMock()
        await bus.connect(a)
        await bus.connect(b)
        a.send_json.side_effect = OSError
        await bus.broadcast({})
        await bus.broadcast({})
        self.assertEqual(a.send_json.await_count, 1)
        self.assertEqual(b.send_json.await_count, 2)
