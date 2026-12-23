"""Calendar restrictions and local-time simulation with disposable SQLite and no network."""
import os
import time
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
from cryptography.fernet import Fernet

from config import Settings
from engine.rule_engine import find_rule
from mailer import Mail, smtp_client
from main import create_app
from storage import Store
from tests.test_api import ACCOUNT, MAIL, ORIGIN, RULE


class ScheduleTests(unittest.TestCase):
    def matches(self, rule: dict, when: str) -> bool:
        return find_rule([rule], None, Mail(**MAIL), datetime.fromisoformat(when)) is not None

    def test_inclusive_dates_and_optional_bounds(self) -> None:
        first, last = "2028-02-29", "2028-03-01"
        rule = {"date_start": first, "date_end": last, "weekdays": []}
        self.assertFalse(self.matches(rule, "2028-02-28T23:59"))
        self.assertTrue(self.matches(rule, first + "T00:00"))
        self.assertTrue(self.matches(rule, last + "T23:59"))
        self.assertFalse(self.matches(rule, "2028-03-02T00:00"))
        self.assertTrue(self.matches({"date_start": first}, "2029-01-01T00:00"))
        self.assertTrue(self.matches({"date_end": last}, "2027-01-01T00:00"))

    def test_overnight_uses_start_day_even_across_year_boundary(self) -> None:
        rule = {
            "date_start": "2026-12-31", "date_end": "2026-12-31",
            "time_start": "18:30", "time_end": "08:30", "weekdays": [4],
        }
        for when, match in (
            ("2026-12-31T00:01", False), ("2026-12-31T18:29", False),
            ("2026-12-31T18:30", True), ("2027-01-01T00:00", True),
            ("2027-01-01T08:29", True), ("2027-01-01T08:30", False),
            ("2027-01-01T18:30", False),
        ):
            with self.subTest(when=when):
                self.assertEqual(self.matches(rule, when), match)
        self.assertFalse(self.matches({**rule, "weekdays": [5]}, "2027-01-01T08:29"))

    def test_iso_weekdays_filter_all_day_and_non_wrapping_hours(self) -> None:
        rule = {"weekdays": [1, 7]}
        self.assertFalse(self.matches(rule, "2026-12-26T12:00"))
        self.assertTrue(self.matches(rule, "2026-12-27T23:59"))
        self.assertTrue(self.matches(rule, "2026-12-28T00:00"))
        rule.update(time_start="09:00", time_end="12:00")
        self.assertTrue(self.matches(rule, "2026-12-28T09:00"))
        self.assertFalse(self.matches(rule, "2026-12-28T12:00"))
        self.assertFalse(self.matches(rule, "2026-12-29T09:00"))


class ScheduleApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.enterContext(patch.dict(os.environ))
        os.environ.pop("PUBLISHED_HOST", None)
        config = Settings(
            data_dir=Path(self.enterContext(TemporaryDirectory())),
            master_key=Fernet.generate_key().decode(), dry_run=False,
            timezone=ZoneInfo("America/New_York"), per_minute=1,
        )
        app = create_app(config)
        self.worker = app.state.worker
        self.store = self.worker.store
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN)
        self.addAsyncCleanup(self.client.aclose)

    async def simulate(self, when: str, **extra: object) -> dict:
        result = await self.client.post("/api/rules/simulate", json={**MAIL, "simulated_at": when, **extra})
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    async def test_summary_and_legacy_update_preserve_schedule_until_explicitly_cleared(self) -> None:
        dates = {"date_start": "2028-02-29", "date_end": "2028-03-01"}
        created = await self.client.post("/api/rules", json={**RULE, **dates, "weekdays": [7, 1]})
        self.assertEqual(created.status_code, 201)
        row = created.json()
        self.assertEqual(row["weekdays"], [1, 7])
        path = f"/api/rules/{row['id']}"
        self.assertEqual((await self.client.get(path)).json(), row)
        restarted = Store(self.store.path)
        self.assertEqual(restarted.rule(row["id"]), row)
        self.assertEqual((await self.client.get("/api/rules?summary=true")).json(), restarted.rules(summary=True))
        self.assertEqual((await self.client.put(path, json=RULE)).json(), row)
        # A partial date edit also has to respect the retained bound.
        invalid = await self.client.put(path, json={**RULE, "date_start": "2028-03-02"})
        self.assertEqual(invalid.status_code, 409)
        self.assertEqual(restarted.rule(row["id"]), row)
        reset = {"date_start": "", "date_end": "", "weekdays": []}
        self.assertEqual((await self.client.put(path, json={**RULE, **reset})).json(), {**row, **reset})

    async def test_reject_invalid_dates_weekdays_and_reversed_ranges(self) -> None:
        invalid = [
            {"date_start": "2026-02-29"}, {"date_end": "2026-2-28"}, {"date_start": "20260228"},
            {"date_start": "2026-W10-3"}, {"date_start": "2026-01-02", "date_end": "2026-01-01"},
        ]
        invalid.extend({"weekdays": days} for days in ([0], [8], [1, 1], [True], [1.0], ["2"], None, "1,2"))
        for fields in invalid:
            with self.subTest(fields=fields):
                result = await self.client.post("/api/rules", json={**RULE, **fields})
                self.assertEqual(result.status_code, 422)
        self.assertEqual(self.store.rules(), [])

    async def test_simulated_clock_applies_to_preview_and_rules_but_not_live_processing(self) -> None:
        aid = (await self.client.post("/api/accounts", json=ACCOUNT)).json()["id"]
        rule = {**RULE, "reply_template": "{{received_at}}", "weekdays": [4], "date_end": "2026-12-31",
                "time_start": "18:30", "time_end": "08:30"}
        self.assertEqual((await self.client.post("/api/rules", json=rule)).status_code, 201)
        with patch.object(smtp_client, "_connection") as smtp:
            preview = await self.simulate("2027-01-01T08:29", account_id=aid)
            self.assertEqual(preview["rule"], RULE["name"])
            self.assertEqual(preview["reply"], "2027-01-01T08:29:00-05:00")
            self.assertIsNone((await self.simulate("2027-01-01T08:30"))["rule"])
            self.assertEqual(self.store.logs(), [])
            with patch("engine.processor.datetime") as clock:
                clock.now.return_value = datetime(2027, 1, 1, 10, tzinfo=self.worker.settings.timezone)
                live = self.worker.processor.process(
                    self.store.account(aid), Mail(**MAIL), simulated_at=datetime(2027, 1, 1, 8, 29),
                )
                self.assertIsNone(live["rule"])
            smtp.assert_not_called()

    async def test_simulated_future_cannot_bypass_real_cooldown_or_send_limits(self) -> None:
        aid = (await self.client.post("/api/accounts", json=ACCOUNT)).json()["id"]
        self.assertEqual((await self.client.post("/api/rules", json=RULE)).status_code, 201)
        self.assertFalse(self.store.check_limits(aid, MAIL["sender_email"], "replied", time.time(),
                                                 86400, 1, 50, reserve=True))
        result = await self.simulate("2099-01-01T09:00", account_id=aid)
        self.assertIn("冷却", result["outcomes"][0]["reason"])
        self.assertIn("每分钟", result["outcomes"][1]["reason"])
        self.assertEqual(self.store.logs(), [])

    async def test_local_time_rejects_dst_gaps_offsets_and_invalid_dates(self) -> None:
        for when in ("2026-03-08T02:30", "2026-04-31T12:30", "20260401T1230", "2026-04-01 12:30",
                     "2026-04-01T12:30Z", "2026-04-01T12:30+08:00", "2026-04-01T12:30:00"):
            with self.subTest(when=when):
                result = await self.client.post("/api/rules/simulate", json={**MAIL, "simulated_at": when})
                self.assertEqual(result.status_code, 422)
        rule = {**RULE, "reply_template": "{{received_at}}"}
        self.assertEqual((await self.client.post("/api/rules", json=rule)).status_code, 201)
        repeated = await self.simulate("2026-11-01T01:30")
        self.assertEqual(repeated["reply"], "2026-11-01T01:30:00-04:00")
        self.assertEqual((await self.simulate(""))["rule"], rule["name"])
