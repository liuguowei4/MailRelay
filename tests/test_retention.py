"""Log retention against isolated profiles, including worker scans without mail connections."""
import asyncio
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
from cryptography.fernet import Fernet

from config import Settings
from main import create_app
from storage import Store, retention
from tests.test_storage import ACCOUNT

URL = "/api/logs/retention"


class RetentionTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.zone = ZoneInfo("America/New_York")
        self.now = datetime(2026, 3, 13, 15, tzinfo=self.zone)
        self.cfg = Settings(
            data_dir=Path(self.enterContext(TemporaryDirectory())), desktop=True,
            master_key=Fernet.generate_key().decode(), timezone=self.zone, admin_token="test-only",
        )
        app = create_app(self.cfg)
        self.worker = app.state.worker
        self.store = self.worker.store
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1",
            headers={"Authorization": "Bearer test-only"},
        )
        self.addAsyncCleanup(self.client.aclose)
        clock = self.enterContext(patch.object(retention, "datetime", wraps=datetime))
        clock.now.side_effect = lambda zone: self.now.astimezone(zone)

    def add(self, when: datetime, account_id: int | None = None) -> None:
        self.store.add_log(account_id, "team@example.org", "sender@example.org", "Subject",
                           "Rule", "replied", "Reply", when.timestamp())

    async def preview(self, mode: str = "once", days: int = 7) -> dict:
        result = await self.client.post(URL + "/preview", json={"mode": mode, "days": days})
        self.assertEqual(result.status_code, 200)
        return result.json()

    async def apply(self, plan: dict, **changes: object) -> httpx.Response:
        payload = {k: plan[k] for k in ("mode", "days", "token")}
        return await self.client.post(URL + "/apply", json={**payload, "confirm": True, **changes})

    async def test_upgrade_keeps_old_logs_and_never_enables_automatic_cleanup(self) -> None:
        self.add(self.now - timedelta(days=4000))
        with self.store._connect() as db:
            db.execute("DROP TABLE log_retention")
        store = Store(self.store.path)
        self.assertEqual((await self.client.get(URL)).json(), {"days": None, "revision": 0})
        self.assertEqual(retention.run_due(store, self.zone), 0)
        self.worker.scan()
        self.assertEqual(len(store.logs()), 1)

    async def test_manual_scope_includes_all_mailboxes_and_preserves_delivery_state(self) -> None:
        aid = self.store.create_account({**ACCOUNT, "enabled": False})["id"]
        self.assertTrue(self.store.claim(aid, "A", 1))
        self.assertFalse(self.store.check_limits(aid, "sender@example.org", "replied", 1000, 400, 1, 5, True))
        # Span the start of DST. The cutoff is midnight local time, six dates before today.
        cutoff = datetime(2026, 3, 7, tzinfo=self.zone)
        self.add(cutoff - timedelta(microseconds=1))
        self.add(cutoff - timedelta(days=1), aid)
        self.add(cutoff, aid)
        self.add(self.now)
        plan = await self.preview()
        self.assertEqual(plan["count"], 2)
        self.assertEqual(plan["cutoff_date"], "2026-03-07")
        self.assertEqual(plan["timezone"], "America/New_York")
        self.assertEqual(len(self.store.logs()), 4)
        self.assertEqual((await self.apply(plan)).json(), {"deleted": 2, "days": None, "revision": 1})
        self.assertEqual([row["created_at"] for row in self.store.logs()], [self.now.timestamp(), cutoff.timestamp()])
        self.assertFalse(self.store.claim(aid, "A", 1))
        self.assertIn("冷却", self.store.check_limits(aid, "sender@example.org", "replied", 1010, 400, 1, 5, False))
        self.assertIn("每分钟", self.store.check_limits(aid, "other@example.org", "forwarded", 1010, 400, 1, 5, False))
        self.assertEqual(self.store.account(aid)["email"], ACCOUNT["email"])

    async def test_preview_is_bound_to_mode_days_count_cutoff_and_policy(self) -> None:
        self.add(self.now - timedelta(days=90))
        preview = await self.preview("automatic")
        for changes in ({"days": 8}, {"mode": "once"}, {"token": "a" * 64}):
            self.assertEqual((await self.apply(preview, **changes)).status_code, 409)
        self.add(self.now - timedelta(days=10))
        self.assertEqual((await self.apply(preview)).status_code, 409)
        preview = await self.preview()
        self.now += timedelta(days=1)
        self.assertEqual((await self.apply(preview)).status_code, 409)
        preview = await self.preview()
        enable = await self.apply(await self.preview("automatic", days=3650))
        self.assertEqual(enable.json()["deleted"], 0)
        self.assertEqual((await self.apply(preview)).status_code, 409)
        self.assertEqual(len(self.store.logs()), 2)
        self.assertEqual(retention.policy(self.store)["days"], 3650)

    async def test_confirmation_is_explicit_and_protected(self) -> None:
        self.client.headers.pop("Authorization")
        for suffix in ("preview", "apply", "disable"):
            self.assertEqual((await self.client.post(URL + "/" + suffix, json={})).status_code, 401)
        self.client.headers["Authorization"] = "Bearer test-only"
        self.add(self.now - timedelta(days=50))
        for days in (6, 3651, None, "7", 30.0, True):
            invalid = await self.client.post(URL + "/preview", json={"mode": "once", "days": days})
            self.assertEqual(invalid.status_code, 422)
        preview = await self.preview()
        for confirm in (False, "true", 1, None):
            self.assertEqual((await self.apply(preview, confirm=confirm)).status_code, 422)
        payload = {k: preview[k] for k in ("mode", "days", "token")}
        self.assertEqual((await self.client.post(URL + "/apply", json=payload)).status_code, 422)
        denied = await self.client.post(
            URL + "/apply", json={**payload, "confirm": True}, headers={"Origin": "https://other.example.org"},
        )
        self.assertEqual(denied.status_code, 403)
        self.assertEqual(len(self.store.logs()), 1)

    async def test_competing_approvals_only_apply_once_even_when_nothing_is_due(self) -> None:
        preview = await self.preview("automatic")
        first, second = await asyncio.gather(self.apply(preview), self.apply(preview))
        self.assertEqual(sorted([first.status_code, second.status_code]), [200, 409])
        self.assertEqual(retention.policy(self.store), {"days": 7, "revision": 1})
        self.assertEqual((await self.apply(preview)).status_code, 409)

    async def test_automatic_is_immediate_then_runs_once_per_day_and_can_be_disabled(self) -> None:
        self.now = datetime(2026, 11, 6, 23, 59, tzinfo=self.zone)
        cutoff = datetime(2026, 10, 31, tzinfo=self.zone)
        self.add(cutoff - timedelta(seconds=1))
        self.add(cutoff)
        result = await self.apply(await self.preview("automatic"))
        self.assertEqual(result.json()["deleted"], 1)
        self.assertEqual(len(self.store.logs()), 1)
        restarted = Store(self.store.path)
        self.assertEqual(retention.run_due(restarted, self.zone), 0)
        self.assertEqual(retention.policy(restarted)["revision"], 1)
        self.now += timedelta(minutes=1)
        self.worker.scan()
        self.assertEqual(self.store.logs(), [])
        self.add(self.now - timedelta(days=90))
        self.worker.scan()
        self.assertEqual(len(self.store.logs()), 1)
        self.assertEqual((await self.apply(await self.preview(days=30))).json()["days"], 7)
        self.assertEqual((await self.client.post(URL + "/disable", json={"revision": 1})).status_code, 409)
        revision = retention.policy(self.store)["revision"]
        self.assertIsNone((await self.client.post(URL + "/disable", json={"revision": revision})).json()["days"])
        self.add(self.now - timedelta(days=90))
        self.now += timedelta(days=1)
        self.worker.scan()
        self.assertEqual(len(self.store.logs()), 1)

    async def test_cleanup_failure_rolls_back_and_does_not_prevent_mailbox_checks(self) -> None:
        await self.apply(await self.preview("automatic"))
        self.add(self.now - timedelta(days=20))
        self.now += timedelta(days=1)
        self.store.create_account(ACCOUNT)
        with self.store._connect() as db:
            db.execute("CREATE TRIGGER fail_cleanup BEFORE UPDATE ON log_retention "
                       "BEGIN SELECT RAISE(ABORT, 'Interrupted'); END")
        with patch.object(self.worker, "_scan_account", return_value="ok") as scan:
            with self.assertLogs(level="WARNING") as log:
                self.worker.scan()
            scan.assert_called_once()
            self.assertIn("Log retention failed", log.output[0])
            self.assertEqual(len(self.store.logs()), 1)
            with self.store._connect() as db:
                db.execute("DROP TRIGGER fail_cleanup")
            self.worker.scan()
            self.assertEqual(self.store.logs(), [])
