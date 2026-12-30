"""Offline manual retries. Only mock INBOX and SMTP endpoints are used."""
import asyncio
import smtplib
import time
import unittest
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from cryptography.fernet import Fernet

from config import Settings
from mailer import Mail, imap_client
from main import create_app
from storage import automation, failures
from tests.test_api import ORIGIN
from tests.test_worker import MAIL, TARGET


class FailureTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.cfg = Settings(
            data_dir=Path(self.enterContext(TemporaryDirectory())), desktop=True,
            master_key=Fernet.generate_key().decode(), dry_run=False,
        )
        self.app = create_app(self.cfg)
        self.worker = self.app.state.worker
        self.store = self.worker.store
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url=ORIGIN)
        self.addAsyncCleanup(self.client.aclose)
        self.account = self.store.create_account({
            "email": "me@example.org", "password_encrypted": self.worker.vault.encrypt("private-inbox-secret"),
            "imap_host": "imap.example.org", "imap_port": 993, "imap_security": "ssl",
            "smtp_host": "smtp.example.org", "smtp_port": 465, "smtp_security": "ssl",
        })
        self.aid = self.account["id"]
        self.rid = self.store.create_rule({
            "name": "咨询", "reply_enabled": True, "reply_template": "Hi {{sender_name}}",
            "forward_enabled": False, "forward_to": TARGET, "include_attachments": True, "dry_run": False,
        })["id"]
        self.imap = self.enterContext(patch.object(imap_client, "inbox"))
        self.box = self.imap.return_value.__enter__.return_value
        self.box.uidvalidity = "111"
        self.box.unseen.return_value = [42]
        self.box.fetch.return_value = MAIL
        self.connection = self.enterContext(patch("mailer.smtp_client.smtplib.SMTP_SSL"))
        self.smtp = self.connection.return_value
        self.send = self.smtp.send_message
        self.send.return_value = {}

    async def page(self, **params: object) -> dict:
        r = await self.client.get("/api/failures", params=params)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    async def retry(self, entry: dict, **changes: object) -> httpx.Response:
        return await self.client.post(
            f"/api/failures/{entry['id']}/retry",
            json={"token": entry["retry_token"], "confirm": True, **changes},
        )

    async def fail(self, error: Exception | None = None) -> dict:
        self.smtp.login.side_effect = error or smtplib.SMTPAuthenticationError(535, b"private-login")
        with self.assertLogs(level="WARNING"):
            self.worker.scan()
        self.smtp.login.side_effect = None
        entry = (await self.page())["entries"][0]
        self.assertEqual(entry["state"], "unsent", entry)
        return entry

    async def test_repaired_login_retries_just_reply_once_after_restart(self) -> None:
        self.store.update_rule(self.rid, {"forward_enabled": True})
        self.smtp.login.side_effect = [smtplib.SMTPAuthenticationError(535, b"private-login"), None]
        with self.assertLogs(level="WARNING"):
            self.worker.scan()
        self.smtp.login.side_effect = None
        entry = (await self.page())["entries"][0]
        self.assertEqual((entry["kind"], entry["target"], entry["advice"]), ("reply", MAIL.sender_email, "auth"))
        self.assertNotIn("private-login", str(entry))
        with self.store._connect() as db:
            receipt = str(dict(db.execute("SELECT * FROM delivery_failures").fetchone()))
        for field in ["private-inbox-secret", MAIL.body, "plan.txt", "private-login"]:
            self.assertNotIn(field, receipt)
        self.store.update_account(self.aid, {"password_encrypted": self.worker.vault.encrypt("fixed")})
        app = create_app(self.cfg)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as client:
            result = await client.post(f"/api/failures/{entry['id']}/retry",
                                       json={"token": entry["retry_token"], "confirm": True})
        self.assertEqual(result.json()["action"], "replied")
        self.assertEqual(self.smtp.login.call_args.args[1], "fixed")
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.worker.scan()
        self.assertEqual([x.kwargs["to_addrs"] for x in self.send.call_args_list], [[TARGET], [MAIL.sender_email]])
        self.assertEqual((await self.page(state="retried"))["total"], 1)
        self.assertEqual(self.store.counts(0), {"replied": 1, "forwarded": 1})

    async def test_forward_refusal_requires_explicit_confirmation_and_unchanged_target(self) -> None:
        self.store.update_rule(self.rid, {"forward_enabled": True})
        self.send.side_effect = [{}, smtplib.SMTPRecipientsRefused({TARGET: (550, b"mailbox")}), {}]
        with self.assertLogs(level="WARNING"):
            self.worker.scan()
        entry = (await self.page())["entries"][0]
        self.assertEqual((entry["kind"], entry["target"], entry["advice"]), ("forward", TARGET, "recipient"))
        self.assertEqual((await self.retry(entry, confirm=1)).status_code, 422)
        self.assertEqual((await self.retry(entry, confirm=False)).status_code, 422)
        self.assertEqual((await self.retry(entry, token="0" * 32)).status_code, 409)
        self.assertEqual((await self.retry(entry, target="new@example.org")).status_code, 422)
        self.store.update_rule(self.rid, {"forward_to": "new@example.org"})
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.store.update_rule(self.rid, {"forward_to": TARGET})
        self.assertEqual((await self.retry(entry)).json()["action"], "forwarded")
        self.assertEqual([x.kwargs["to_addrs"] for x in self.send.call_args_list], [[MAIL.sender_email], [TARGET], [TARGET]])
        self.assertEqual(next(self.send.call_args.args[0].iter_attachments()).get_filename(), "plan.txt")

    async def test_lost_ack_has_no_retry_even_with_internal_receipt_token(self) -> None:
        self.send.side_effect = TimeoutError("private")
        with self.assertLogs(level="WARNING"):
            self.worker.scan()
        entry = (await self.page(state="unknown"))["entries"][0]
        self.assertIsNone(entry["retry_token"])
        self.assertEqual(entry["advice"], "verify")
        with self.store._connect() as db:
            token = db.execute("SELECT token FROM delivery_failures").fetchone()[0]
        self.assertEqual((await self.retry(entry, token=token)).status_code, 409)
        self.worker.scan()
        self.send.assert_called_once()
        self.assertIn("冷却", self.store.check_limits(self.aid, MAIL.sender_email, "replied", time.time(), 120, 5, 50, False))

    async def test_new_failures_need_fresh_confirmation_and_update_health(self) -> None:
        entry = await self.fail(TimeoutError("private"))
        self.assertEqual(entry["advice"], "connection")
        self.send.side_effect = [smtplib.SMTPDataError(550, b"private"), smtplib.SMTPServerDisconnected()]
        with self.assertLogs(level="WARNING"):
            self.assertEqual((await self.retry(entry)).json()["action"], "failed")
            self.assertEqual((await self.retry(entry)).status_code, 409)
            next_entry = (await self.page(state="unsent"))["entries"][0]
            self.assertNotEqual(next_entry["retry_token"], entry["retry_token"])
            self.assertEqual((await self.retry(next_entry)).json()["action"], "failed")
        self.assertEqual((await self.page(state="unsent"))["total"], 0)
        self.assertEqual((await self.page(state="unknown"))["total"], 1)
        self.assertEqual((await self.page(state="retried"))["total"], 2)
        self.assertEqual(self.worker.health.snapshot()["active"][0]["event"], "send")

    async def test_racing_requests_reserve_once_and_clear_smtp_alert(self) -> None:
        entry = await self.fail()
        self.assertEqual(self.worker.health.snapshot()["active"][0]["event"], "smtp_auth")
        results = await asyncio.gather(self.retry(entry), self.retry(entry))
        self.assertEqual(sorted(r.status_code for r in results), [200, 409])
        self.send.assert_called_once()
        self.assertFalse(self.worker.health.snapshot()["active"])
        with self.store._connect() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM send_reservations").fetchone()[0], 2)

    async def test_crash_after_reservation_prevents_second_submission(self) -> None:
        entry = await self.fail()
        with patch.object(failures, "record", side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):
                await self.retry(entry)
        self.assertEqual((await self.page())["entries"][0]["state"], "unknown")
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.send.assert_called_once()

    async def test_preflight_blocks_policy_edits_and_changed_source_without_consuming(self) -> None:
        entry = await self.fail()
        self.worker.set_dry_run(True)
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.worker.set_dry_run(False)
        self.store.update_account(self.aid, {"enabled": False})
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.store.update_account(self.aid, {"enabled": True})
        self.box.uidvalidity = "222"
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.box.uidvalidity = "111"
        self.box.fetch.return_value = replace(MAIL, body="other")
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.box.fetch.return_value = MAIL
        for change in [{"dry_run": True}, {"reply_template": "different"}, {"enabled": False}]:
            old = self.store.rule(self.rid)
            self.store.update_rule(self.rid, change)
            self.assertEqual((await self.retry(entry)).status_code, 409)
            self.store.update_rule(self.rid, {key: old[key] for key in change})
        blocked = automation.add_sender(self.store, "block", MAIL.sender_email)
        self.assertIn("黑名单", (await self.retry(entry)).json()["detail"])
        automation.delete_sender(self.store, blocked["id"])
        self.send.assert_not_called()
        self.assertEqual((await self.retry(entry)).json()["action"], "replied")

    async def test_raw_digest_checks_unparsed_headers_and_keeps_original_fallback_date(self) -> None:
        raw = b"From: a@example.org\r\nX-Original: 1\r\n\r\nTest"
        original = imap_client.parse_message(raw)
        self.store.update_rule(self.rid, {"reply_template": "{{received_at}}"})
        self.box.fetch.return_value = original
        entry = await self.fail()
        self.box.fetch.return_value = imap_client.parse_message(raw.replace(b": 1", b": 2"))
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.box.fetch.return_value = replace(imap_client.parse_message(raw), received_at="2099-01-01")
        self.assertEqual((await self.retry(entry)).json()["action"], "replied")
        self.assertEqual(self.send.call_args.args[0].get_content().strip(), original.received_at)

    async def test_switch_to_dry_run_during_fetch_cancels_retry(self) -> None:
        entry = await self.fail()

        def switch(uid: int, limit: int) -> Mail:
            self.worker.set_dry_run(True)
            return MAIL

        self.box.fetch.side_effect = switch
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.send.assert_not_called()

    async def test_retry_respects_quota_and_other_cooldowns(self) -> None:
        entry = await self.fail()
        with self.store._connect() as db:
            db.executemany("INSERT INTO send_reservations VALUES (?,?)", [(self.aid, time.time())] * 4)
        self.assertIn("每分钟", (await self.retry(entry)).json()["detail"])
        with self.store._connect() as db:
            db.execute("DELETE FROM send_reservations")
            db.execute("UPDATE reply_cooldowns SET last_reply_at=last_reply_at+1")
        self.assertIn("冷却", (await self.retry(entry)).json()["detail"])
        self.send.assert_not_called()
        self.assertEqual((await self.page(state="unsent"))["total"], 1)

    async def test_legacy_events_paging_and_log_cleanup(self) -> None:
        entry = await self.fail()
        self.store.add_log(None, "old@example.org", "", "", "", "failed", "IMAP 登录失败", time.time())
        page = await self.page(limit=1)
        self.assertEqual(page["total"], 2)
        self.assertEqual(page["entries"][0]["state"], "other")
        self.assertIsNone(page["entries"][0]["retry_token"])
        self.assertEqual((await self.page(offset=1))["entries"][0]["id"], entry["id"])
        self.assertEqual((await self.page(account_id=self.aid))["total"], 1)
        with self.store._connect() as db:
            db.execute("DELETE FROM message_logs")
            self.assertEqual(db.execute("SELECT count(*) FROM delivery_failures").fetchone()[0], 0)
        self.assertEqual((await self.retry(entry)).status_code, 409)
        self.send.assert_not_called()
