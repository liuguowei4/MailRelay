"""API, storage and delivery tests without network access or active background jobs."""
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet

from config import Settings
from mailer import Mail, smtp_client
from main import create_app
from storage import Store, automation
from tests.test_api import ACCOUNT, MAIL, ORIGIN, RULE
from tests.test_rich_text import _SRC

TEMPLATE = {
    "name": "Auto Reply", "reply_subject": "Re: {{subject}}", "reply_format": "html",
    "reply_template": f'<b>Hello {{{{sender_name}}}}</b><hr><img src="{_SRC}" alt="Logo">',
}


class AutomationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        directory = Path(self.enterContext(TemporaryDirectory()))
        app = create_app(Settings(
            data_dir=directory, desktop=True, master_key=Fernet.generate_key().decode(),
            dry_run=False, whitelist=("no-reply@env.org",),
        ))
        self.worker = app.state.worker
        self.store = self.worker.store
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN)
        self.addAsyncCleanup(self.client.aclose)

    async def add(self, resource: str, data: dict) -> dict:
        result = await self.client.post("/api/" + resource, json=data)
        self.assertEqual(result.status_code, 201, result.text[:200])
        return result.json()

    async def simulate(self, sender: str, **kwargs: object) -> dict:
        response = await self.client.post(
            "/api/rules/simulate", json={**MAIL, "sender_email": sender, **kwargs},
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    async def test_templates_store_snapshots_and_exclude_image_data_from_summary(self) -> None:
        saved = await self.add("templates", TEMPLATE)
        path = f"/api/templates/{saved['id']}"
        self.assertEqual((await self.client.get(path)).json(), saved)
        self.assertEqual(automation.template(Store(self.store.path), saved["id"]), saved)
        listed, = (await self.client.get("/api/templates?summary=true")).json()
        self.assertEqual(listed, {k: v for k, v in saved.items() if k != "reply_template"})
        self.assertIn(_SRC, saved["reply_template"])
        await self.add("rules", {**RULE, **TEMPLATE})
        updated = await self.client.put(path, json={"name": "New", "reply_template": "Updated"})
        self.assertEqual(updated.json()["reply_format"], "text")
        self.assertEqual(updated.json()["id"], saved["id"])
        self.assertEqual((await self.client.delete(path)).status_code, 204)
        self.assertEqual((await self.client.get(path)).status_code, 404)
        self.assertEqual((await self.client.delete(path)).status_code, 404)
        self.assertEqual((await self.client.put(path, json=TEMPLATE)).status_code, 404)
        result = await self.simulate(MAIL["sender_email"])
        self.assertIn(_SRC, result["reply_html"])
        self.assertIn(MAIL["sender_name"], result["reply_html"])
        self.assertEqual(result["reply_subject"], "Re: " + MAIL["subject"])

    async def test_templates_validate_like_rule_drafts_and_reject_duplicates(self) -> None:
        data = await self.add("templates", {**TEMPLATE, "name": "  Auto Reply  "})
        self.assertEqual(data["name"], TEMPLATE["name"])
        repeated = await self.client.post("/api/templates", json={**TEMPLATE, "name": "auto reply"})
        self.assertEqual(repeated.status_code, 409)
        for invalid in [
            {"name": " "}, {"name": "x" * 101}, {"name": "x\ny"}, {"reply_subject": "a\r\nb"},
            {"reply_template": "<script>bad()</script>"}, {"reply_template": " "},
            {"reply_template": '<img src="https://example.org/p.png">'}, {"enabled": True},
        ]:
            response = await self.client.post("/api/templates", json={**TEMPLATE, **invalid})
            self.assertEqual(response.status_code, 422, str(invalid))
        self.assertEqual((await self.client.get("/api/templates")).json(), [data])

    async def test_sender_pattern_validation_and_case_insensitive_uniqueness(self) -> None:
        for invalid in ("", "example.com", "@", "@.example.com", "@*.org", "a;b@domain.org",
                        "a@b.org,c@d.org", "a@b.org\nCc:x@example.org", "Alice <alice@example.org>"):
            response = await self.client.post("/api/senders", json={"kind": "allow", "pattern": invalid})
            self.assertEqual(response.status_code, 422, invalid)
        item = await self.add("senders", {"kind": "allow", "pattern": "  @Example.COM  "})
        self.assertEqual(item["pattern"], "@example.com")
        conflict = await self.client.post("/api/senders", json={"kind": "block", "pattern": "@EXAMPLE.com"})
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual((await self.client.get("/api/senders")).json(), {
            "entries": [item], "environment": ["no-reply@env.org"],
        })
        self.assertEqual((await self.client.delete("/api/senders/999")).status_code, 404)

    async def test_domain_is_exact_and_block_wins_over_both_allowlists(self) -> None:
        await self.add("rules", RULE)
        await self.add("senders", {"kind": "allow", "pattern": "@partner.org"})
        await self.add("senders", {"kind": "block", "pattern": "no-reply@partner.org"})
        self.assertIn("黑名单", (await self.simulate("No-Reply@Partner.org"))["blocked"])
        for address in ("noreply@sub.partner.org", "noreply@notpartner.org", "noreply@partner.org.net"):
            self.assertIn("系统", (await self.simulate(address))["blocked"])
        self.assertEqual((await self.simulate("noreply@partner.org", body="退订"))["rule"], RULE["name"])
        self.assertEqual((await self.simulate("no-reply@env.org"))["rule"], RULE["name"])
        await self.add("senders", {"kind": "allow", "pattern": "alex@env.org"})
        domain = await self.add("senders", {"kind": "block", "pattern": "@env.org"})
        for address in ("alex@env.org", "no-reply@env.org"):
            result = await self.simulate(address)
            self.assertIn("黑名单", result["blocked"])
            self.assertFalse(result["reply"] or result["forward"])
        self.assertEqual((await self.client.delete(f"/api/senders/{domain['id']}")).status_code, 204)
        self.assertEqual((await self.simulate("no-reply@env.org"))["rule"], RULE["name"])
        self.assertFalse(self.store.logs())

    async def test_allowlist_never_bypasses_loop_or_rate_checks(self) -> None:
        account = await self.add("accounts", ACCOUNT)
        await self.add("rules", RULE)
        await self.add("senders", {"kind": "allow", "pattern": "@example.org"})
        sender = "no-reply@example.org"
        self.assertIn("自身", (await self.simulate(ACCOUNT["email"]))["blocked"])
        for headers in [
            {"Auto-Submitted": "auto-replied"}, {"X-Auto-Response-Suppress": ""},
            {"Precedence": "bulk"}, {"Return-Path": "<>"}, {"X-MailRelay-Chain": ACCOUNT["email"]},
        ]:
            self.assertTrue((await self.simulate(sender, headers=headers))["blocked"], str(headers))
        self.reserve(account["id"], sender, time.time())
        result = await self.simulate(sender, account_id=account["id"], headers={"Delivered-To": RULE["forward_to"]})
        self.assertIn("冷却", result["outcomes"][0]["reason"])
        self.assertIn("转发链", result["outcomes"][1]["reason"])
        self.assertFalse(result["reply"] or result["forward"])

    async def test_live_block_prevents_both_sends_and_records_reason(self) -> None:
        account = await self.add("accounts", ACCOUNT)
        await self.add("rules", RULE)
        await self.add("senders", {"kind": "block", "pattern": MAIL["sender_email"]})
        with patch.object(smtp_client, "send_reply") as reply, patch.object(smtp_client, "send_forward") as forward:
            self.worker.processor.process(self.store.account(account["id"]), Mail(**MAIL))
            reply.assert_not_called()
            forward.assert_not_called()
        log, = self.store.logs()
        self.assertEqual(log["action"], "skipped")
        self.assertIn("黑名单", log["reason"])
        self.assertEqual((await self.client.get("/api/cooldowns")).json()["total"], 0)

    def reserve(self, aid: int, address: str, when: float) -> None:
        self.assertEqual(self.store.check_limits(aid, address, "replied", when, 1, 100, 100, reserve=True), "")

    async def test_cooldowns_query_time_scope_search_and_pagination(self) -> None:
        aid = (await self.add("accounts", ACCOUNT))["id"]
        other = (await self.add("accounts", {**ACCOUNT, "email": "other@example.org"}))["id"]
        rule = await self.add("rules", {**RULE, "account_id": aid, "cooldown_minutes": 60})
        self.store.set_default_cooldown_minutes(30)
        now = time.time()
        self.reserve(aid, "Old@example.org", now - 1800)
        self.reserve(aid, "A+tag@example.org", now - 600)
        self.reserve(other, "A+tag@example.org", now - 50)
        with patch("storage.automation.time.time", return_value=now):
            response = (await self.client.get("/api/cooldowns?limit=1&offset=1&search=TAG")).json()
            self.assertEqual(response["total"], 2)
            row, = response["entries"]
            self.assertEqual(row["account_id"], aid)
            self.assertEqual(row["remaining_seconds"], 1200)
            self.assertEqual(row["sender"], "a+tag@example.org")
            self.assertEqual((await self.client.get("/api/cooldowns?search=%25")).json()["total"], 0)
            url = f"/api/cooldowns?rule_id={rule['id']}"
            scoped = (await self.client.get(url)).json()
            self.assertEqual(scoped["cooldown_minutes"], 60)
            self.assertEqual([r["remaining_seconds"] for r in scoped["entries"]], [3000, 1800])
            self.assertEqual((await self.client.get(url + f"&account_id={other}")).status_code, 409)
            self.assertEqual((await self.client.get("/api/cooldowns?rule_id=999")).status_code, 404)

    async def test_clear_guards_against_stale_confirmation_and_keeps_limits_and_uids(self) -> None:
        aid = (await self.add("accounts", {**ACCOUNT, "new_only": False}))["id"]
        other = (await self.add("accounts", {**ACCOUNT, "email": "other@example.org"}))["id"]
        sender = MAIL["sender_email"]
        now = time.time()
        self.assertTrue(self.store.claim(aid, "1", 123))
        self.reserve(aid, sender, now - 5)
        self.reserve(other, sender, now)
        self.reserve(aid, "bob@example.org", now)
        payload = {"sender": sender, "account_id": aid, "last_reply_at": now - 5}
        self.reserve(aid, sender, now)
        path = "/api/cooldowns/clear"
        self.assertEqual((await self.client.post(path, json=payload)).status_code, 409)
        row, = (await self.client.get(f"/api/cooldowns?account_id={aid}&search=buyer")).json()["entries"]
        payload["last_reply_at"] = row["last_reply_at"]
        self.assertEqual((await self.client.post(path, json=payload)).status_code, 204)
        self.assertEqual((await self.client.post(path, json=payload)).status_code, 409)
        self.assertEqual((await self.client.get("/api/cooldowns")).json()["total"], 2)
        self.assertFalse(self.store.claim(aid, "1", 123))
        self.assertIn("每分钟", self.store.check_limits(aid, sender, "replied", now, 100, 1, 100, False))
        self.assertEqual(self.store.check_limits(aid, sender, "replied", now, 100, 100, 100, False), "")
