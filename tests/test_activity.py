"""Read-only dashboard reports and exports on synthetic timestamped history."""
import codecs
import csv
import io
import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
from cryptography.fernet import Fernet

from api import logs
from config import Settings
from main import create_app
from tests.test_api import ACCOUNT, ORIGIN


class ActivityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.zone = ZoneInfo("America/New_York")
        cfg = Settings(
            desktop=True, data_dir=Path(self.enterContext(TemporaryDirectory())),
            master_key=Fernet.generate_key().decode(), timezone=self.zone,
        )
        self.app = create_app(cfg)
        self.store = self.app.state.worker.store
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=ORIGIN)
        self.addAsyncCleanup(self.client.aclose)
        self.day = "2026-11-01"

    def add(
        self, action: str, when: str, sender: str = "amy@example.org", rule: str = "客户咨询",
        subject: str = "合作计划", reason: str = "Hello", aid: int | None = None, email: str = "box@example.org",
    ) -> None:
        self.store.add_log(
            aid, email, sender, subject, rule, action, reason, datetime.fromisoformat(when).timestamp(),
        )

    async def get(self, path: str, **params: object) -> dict:
        response = await self.client.get("/api/" + path, params=params)
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    async def test_local_calendar_fall_back_includes_both_ones_and_exact_end(self) -> None:
        for when in ("2026-11-01T03:59:59+00:00", "2026-11-01T04:00:00+00:00",
                     "2026-11-01T01:30:00-04:00", "2026-11-01T01:30:00-05:00",
                     "2026-11-01T23:59:59.999-05:00", "2026-11-02T00:00:00-05:00"):
            self.add("replied", when)
        today = {"date_start": self.day, "date_end": self.day}
        with patch("api.routes.datetime") as now:
            now.now.return_value = datetime(2026, 11, 1, 23, 59, 59, 999999, self.zone)
            data = await self.get("overview")
        self.assertEqual(data["today"], self.day)
        self.assertEqual(data["hourly"]["replied"], [1, 2] + 21 * [0] + [1])
        self.assertEqual(data["replied"], 4)
        self.assertEqual((await self.get("logs/page", **today))["total"], 4)
        days = (await self.get("reports", date_start="2026-10-30", date_end="2026-11-03"))["daily"]
        self.assertEqual([day["replied"] for day in days], [0, 1, 4, 1, 0])
        self.assertEqual([day["total"] for day in days], [0, 1, 4, 1, 0])

    async def test_calendar_spring_forward_and_empty_days(self) -> None:
        self.add("forwarded", "2026-03-08T23:50:00-04:00")
        self.add("forwarded", "2026-03-09T00:01:00-04:00")
        with patch("api.logs.datetime") as now:
            now.now.return_value = datetime(2026, 3, 8, 23, 55, tzinfo=self.zone)
            data = await self.get("reports")
        self.assertEqual(data["date_start"], "2026-03-02")
        self.assertEqual(data["date_end"], "2026-03-08")
        self.assertEqual(data["timezone"], str(self.zone))
        self.assertEqual(data["totals"]["total"], 1)
        self.assertEqual([row["forwarded"] for row in data["daily"]], [0] * 6 + [1])
        self.assertEqual(data["failed"], [])
        self.assertEqual(len((await self.get("reports", days=90))["daily"]), 90)

    async def test_ranking_filters_match_logs_including_old_names(self) -> None:
        aid = (await self.client.post("/api/accounts", json=ACCOUNT)).json()["id"]
        stamp = "2026-11-01T09:00:00-05:00"
        for action in ("replied", "forwarded", "dry_run"):
            self.add(action, stamp, aid=aid)
        self.add("failed", stamp, aid=aid, sender="", rule="", reason="IMAP 登录失败，请检查授权码及 IMAP 服务开关")
        for mins in (25, 37):
            self.add("skipped", stamp, aid=aid, sender="Amy@example.org",
                     reason=f"自动回复已拦截 · 该发件人仍在自动回复冷却期内，约剩 {mins} 分钟")
        self.add("skipped", stamp, aid=aid, rule="备用", reason="转发已拦截 · 已达到账号每分钟发信上限（5 封），暂停发送")
        self.add("failed", stamp, email="other@example.org", reason="单封邮件处理失败")
        scope = dict(account_id=aid, date_start=self.day, date_end=self.day)
        report = await self.get("reports", **scope)
        self.assertEqual(report["totals"], dict(total=7, replied=1, forwarded=1, dry_run=1, failed=1, skipped=3))
        self.assertEqual(report["senders"][0]["count"], 6)
        self.assertEqual(report["rules"][0], {"name": "客户咨询", "count": 5})
        self.assertEqual(report["skipped"][0], {"name": "自动回复冷却期", "count": 2})
        for key, param in [("rules", "rule_name"), ("senders", "sender"), ("accounts", "account_email"),
                           ("skipped", "reason_group"), ("failed", "reason_group")]:
            for item in report[key]:
                query = {**scope, param: item["name"]}
                if param == "reason_group":
                    query["action"] = key
                page = await self.get("logs/page", **query)
                self.assertEqual(page["total"], item["count"])
        self.store.delete_account(aid)
        self.assertEqual((await self.get("logs/page", **scope))["total"], 0)
        self.assertEqual((await self.get("logs/page", account_email="BOX@example.org"))["total"], 7)
        self.assertEqual((await self.get("reports", date_start=self.day, date_end=self.day))["totals"]["total"], 8)

    async def test_literal_queries_paging_and_top_five(self) -> None:
        for i in range(7):
            self.add("replied", "2026-11-01T04:00:00-05:00", rule=f"R{i}", subject=f"{i}%_$", sender=f"a{i}@test.org")
        all_rows = await self.get("logs/page", limit=2, offset=3)
        self.assertEqual(all_rows["total"], 7)
        self.assertEqual([row["rule_name"] for row in all_rows["entries"]], ["R3", "R2"])
        self.assertEqual((await self.get("logs/page", search="2%_"))["total"], 1)
        self.assertEqual((await self.get("logs/page", account_email="' OR 1=1 --"))["total"], 0)
        self.assertEqual((await self.get("logs/page", date_end="2026-10-31"))["entries"], [])
        self.assertEqual((await self.get("logs/page", date_start=self.day, sender="A2@test.org"))["total"], 1)
        ranked = (await self.get("reports", date_start=self.day, date_end=self.day))["rules"]
        self.assertEqual([item["name"] for item in ranked], [f"R{i}" for i in range(5)])

    async def test_invalid_dates_ranges_and_request_limits(self) -> None:
        for endpoint, params in [
            ("logs", {"date_start": "2026-02-29"}), ("logs/page", {"date_end": "20260201"}),
            ("logs/export", {"date_end": "9999-12-31"}), ("logs/export", {"mode": "other"}),
            ("logs/page", {"date_start": "2026-10-09", "date_end": "2026-10-08"}),
            ("logs/page", {"limit": 201}), ("logs/page", {"offset": -1}),
            ("reports", {"date_start": "2026-01-01"}), ("reports", {"days": 91}),
            ("reports", {"date_start": "2026-01-01", "date_end": "2026-04-01"}),
        ]:
            result = await self.client.get("/api/" + endpoint, params=params)
            self.assertEqual(result.status_code, 422, str(params))

    async def test_private_export_omits_mail_and_uses_consistent_file_local_aliases(self) -> None:
        stamp = "2026-11-01T03:00:00-05:00"
        for i in range(30):
            self.add("dry_run", stamp, sender="a@example.org" if i % 2 else "b@example.org",
                     reason="将回复 · 机密内容\n正文")
        self.add("failed", stamp)
        response = await self.client.get("/api/logs/export?action=dry_run")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.content.startswith(codecs.BOM_UTF8))
        self.assertIn("text/csv", response.headers["content-type"])
        self.assertIn("attachment", response.headers["content-disposition"])
        self.assertEqual(response.headers["cache-control"], "no-store")
        for value in ("@", "客户咨询", "正文", "机密内容", "合作计划", "Hello"):
            self.assertNotIn(value, response.text)
        header, *rows = csv.reader(io.StringIO(response.content.decode("utf-8-sig")))
        self.assertEqual(len(header), 5)
        self.assertEqual(len(rows), 30)
        self.assertEqual(rows[0], ["2026-11-01T03:00:00-05:00", "演练", "M1", "S1", "R1"])
        self.assertEqual(rows[1][3], "S2")
        self.assertEqual(rows[0], rows[2])

    async def test_full_export_handles_formulas_quotes_and_line_breaks(self) -> None:
        stamp = "2026-11-01T03:00:00-05:00"
        self.add("skipped", stamp, subject="excluded")
        self.add("replied", stamp, sender="+amy@test.org", subject='  \t=1,2"quoted"',
                 rule="\ufeff@danger", reason='一行,\n二行"详情"')
        response = await self.client.get("/api/logs/export?mode=full&lang=en&action=replied")
        header, row = csv.reader(io.StringIO(response.content.decode("utf-8-sig")))
        self.assertEqual(header[-2:], ["Subject", "Details"])
        self.assertEqual(row[1:], ["Replied", "box@example.org", "'+amy@test.org", "'\ufeff@danger",
                                  '\'  \t=1,2"quoted"', '一行,\n二行"详情"'])
        self.assertEqual(self.store.logs()[0]["sender"], "+amy@test.org")

    async def test_oversize_export_never_returns_partial_data(self) -> None:
        for _ in range(3):
            self.add("replied", "2026-11-01T03:00:00-05:00")
        for field, limit in (("MAX_ROWS", 2), ("MAX_BYTES", 100)):
            with patch.object(logs, field, limit):
                res = await self.client.get("/api/logs/export?mode=full")
                self.assertEqual(res.status_code, 413)
                self.assertNotIn("合作计划", res.text)
                self.assertNotIn("Content-Disposition", res.headers)

    async def test_protected_dashboard_requires_auth_for_all_history_views(self) -> None:
        cfg = Settings(data_dir=Path(self.enterContext(TemporaryDirectory())), desktop=True,
                       admin_token="testing", master_key=Fernet.generate_key().decode())
        app = create_app(cfg)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as client:
            for path in ("logs", "logs/page", "logs/export?mode=full", "reports", "logs/retention"):
                self.assertEqual((await client.get("/api/" + path)).status_code, 401)
        self.assertIn("/api/reports", self.app.openapi()["paths"])
