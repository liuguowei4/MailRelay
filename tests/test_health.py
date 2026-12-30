"""Mailbox health and recovery across interleaved polling and retry threads."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet

from config import Settings
from engine.health import HealthAlerts
from main import create_app


class AlertTests(unittest.TestCase):
    def test_channels_and_recovery_are_independent(self) -> None:
        notices = []
        health = HealthAlerts(notices.append)
        for event in ("send", "send", "ok", "smtp_ok", "error", "error", "error", "error"):
            health.record(3, event)
        self.assertEqual(notices, ["send", "error"])
        self.assertEqual(len(health.snapshot()["active"]), 2)
        health.record(3, "ok")
        self.assertEqual(health.snapshot()["active"][0]["event"], "send")
        health.record(3, "sent")
        health.record(3, "sent")
        self.assertEqual(notices, ["send", "error", "recovered", "smtp_recovered"])
        self.assertEqual(len(health.snapshot()["recovered"]), 2)

    def test_success_resets_failures_and_probe_only_recovers_auth(self) -> None:
        notices = []
        health = HealthAlerts(notices.append)
        for event in ("error", "error", "ok", "error", "smtp_auth", "smtp_auth", "smtp_ok"):
            health.record(1, event)
        self.assertEqual(notices, ["smtp_auth", "smtp_recovered"])
        self.assertFalse(health.snapshot()["active"])

    def test_parallel_alerts_coalesce_and_recent_history_is_bounded(self) -> None:
        notices = []
        health = HealthAlerts(notices.append)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda _: health.record(5, "auth"), range(50)))
        self.assertEqual(notices, ["auth"])
        health.forget(5)
        for ident in range(25):
            health.record(ident, "send")
            health.record(ident, "sent")
        self.assertEqual(len(health.snapshot()["recovered"]), 20)
        health.forget(24)
        self.assertEqual(health.snapshot()["recovered"][0]["account_id"], 23)
        self.assertFalse(health.snapshot()["active"])

    def test_notification_error_cannot_cancel_scan(self) -> None:
        def broken(event: str) -> None:
            raise OSError("private")

        health = HealthAlerts(broken)
        with self.assertLogs(level="WARNING") as captured:
            health.record(2, "auth")
        self.assertNotIn("private", str(captured.output))
        self.assertEqual(health.snapshot()["active"][0]["account_id"], 2)


class HealthApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_alert_lifecycle_on_saved_account(self) -> None:
        cfg = Settings(data_dir=Path(self.enterContext(TemporaryDirectory())),
                       master_key=Fernet.generate_key().decode(), admin_token="local")
        app = create_app(cfg)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client:
            self.assertEqual((await client.get("/api/overview")).status_code, 401)
            client.headers["Authorization"] = "Bearer local"
            data = dict(email="qa@example.org", imap_host="i.example.org", smtp_host="s.example.org")
            aid = (await client.post("/api/accounts", json=dict(data, password="fake"))).json()["id"]
            health = app.state.worker.health
            health.record(aid, "smtp_auth")
            health.record(aid, "ok")
            response = (await client.get("/api/overview")).json()
            self.assertEqual(response["health"]["active"][0]["event"], "smtp_auth")
            self.assertNotIn("qa@example.org", str(response["health"]))
            with patch("api.accounts.probe", return_value={"ok": True, "detail": "连接成功"}):
                checked = await client.post(f"/api/accounts/test?account_id={aid}", json=data)
            self.assertEqual(checked.status_code, 200)
            self.assertEqual(health.snapshot()["active"], [])
            self.assertEqual(len(health.snapshot()["recovered"]), 1)
            await client.delete(f"/api/accounts/{aid}")
            self.assertEqual(health.snapshot()["recovered"], [])
