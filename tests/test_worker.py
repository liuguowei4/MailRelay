"""Exercise the scheduler, SQLite, guards and MIME construction without network access."""
import asyncio
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Lock
from unittest.mock import MagicMock, call, patch

from cryptography.fernet import Fernet

from config import Settings
from config.secrets import Vault
from engine.worker import Worker
from mailer import Attachment, Mail, MailError, imap_client, smtp_client
from storage import Store

MAIL = Mail(
    "amy@example.org", sender_name="Amy", subject="合作", body="方案",
    headers={"message-id": "<1@example.org>"},
    attachments=(Attachment("plan.txt", "text/plain", b"sample"),),
)
TARGET = "team@example.org"


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.cfg = Settings(
            data_dir=folder, master_key=Fernet.generate_key().decode("ascii"), dry_run=False,
        )
        self.vault = Vault(self.cfg, has_accounts=False)
        self.store = Store(folder / "test.sqlite")
        self.account = self.store.create_account({
            "email": "me@example.org", "password_encrypted": self.vault.encrypt("test-password"),
            "imap_host": "imap.example.org", "imap_port": 993, "imap_security": "ssl",
            "smtp_host": "smtp.example.org", "smtp_port": 465, "smtp_security": "ssl",
        })
        self.rule = self.store.create_rule({
            "name": "客户咨询", "reply_enabled": True, "reply_template": "你好 {{sender_name}}",
            "forward_enabled": True, "forward_to": TARGET, "include_attachments": True,
            "dry_run": False,
        })
        self.worker = Worker(self.store, self.vault, self.cfg)
        self.inbox = self.enterContext(patch.object(imap_client, "inbox"))
        self.box = self.inbox.return_value.__enter__.return_value
        self.box.uidvalidity = "101"
        self.box.unseen.return_value = [1]
        self.box.fetch.return_value = MAIL
        self.connection = self.enterContext(patch.object(smtp_client, "_connection"))
        self.send = self.connection.return_value.__enter__.return_value.send_message
        self.send.return_value = {}

    def test_global_and_rule_dry_run_record_previews_without_smtp_or_cooldown(self) -> None:
        with patch.object(smtp_client, "send_reply") as reply, patch.object(smtp_client, "send_forward") as forward:
            Worker(self.store, self.vault, replace(self.cfg, dry_run=True)).scan()
            self.store.update_rule(self.rule["id"], {"dry_run": True})
            self.box.unseen.return_value = [1, 2]
            self.worker.scan()
            reply.assert_not_called()
            forward.assert_not_called()
            self.connection.assert_not_called()
        logs = self.store.logs()
        self.assertEqual([row["action"] for row in logs], ["dry_run"] * 4)
        for value in ("你好 Amy", TARGET):
            self.assertEqual(sum(value in row["reason"] for row in logs), 2)
        self.store.update_rule(self.rule["id"], {"dry_run": False})
        self.box.unseen.return_value = [1, 2, 3]
        self.worker.scan()
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.store.counts(0), {"replied": 1, "forwarded": 1})

    def test_live_mime_and_uid_deduplication_after_restart(self) -> None:
        self.worker.scan()
        restarted = Worker(Store(self.store.path), self.vault, self.cfg)
        restarted.scan()
        self.box.fetch.assert_called_once_with(1, self.cfg.max_bytes)
        self.assertEqual(self.inbox.call_args.args[0]["password"], "test-password")
        reply, forward = [c.args[0] for c in self.send.call_args_list]
        self.assertEqual(reply["To"], MAIL.sender_email)
        self.assertEqual(reply["In-Reply-To"], "<1@example.org>")
        self.assertEqual(reply.get_content().strip(), "你好 Amy")
        self.assertEqual(forward["To"], TARGET)
        self.assertIn(MAIL.body, forward.get_body().get_content())
        self.assertEqual(next(forward.iter_attachments()).get_filename(), "plan.txt")
        self.assertEqual(self.store.counts(0), {"replied": 1, "forwarded": 1})
        self.box.uidvalidity = "102"
        self.box.fetch.return_value = replace(MAIL, sender_email="bob@example.org")
        restarted.scan()
        self.assertEqual(self.send.call_count, 4)

    def test_dry_run_still_enforces_headers_and_forward_chain(self) -> None:
        self.store.update_rule(self.rule["id"], {"dry_run": True})
        self.box.unseen.return_value = [1, 2]
        self.box.fetch.side_effect = [
            replace(MAIL, headers={"auto-submitted": "auto-replied"}),
            replace(MAIL, headers={"x-forwarded-for": TARGET.upper()}),
        ]
        self.worker.scan()
        self.connection.assert_not_called()
        self.assertEqual(len(self.store.logs(action="dry_run")), 1)
        skipped = self.store.logs(action="skipped")
        self.assertEqual(len(skipped), 2)
        self.assertIn("Auto-Submitted", skipped[1]["reason"])
        self.assertIn("转发链", skipped[0]["reason"])

    def test_reply_cooldown_is_per_sender_not_subject_and_allows_forwarding(self) -> None:
        self.box.unseen.return_value = [1, 2]
        self.box.fetch.side_effect = [MAIL, replace(MAIL, sender_email="AMY@example.org", subject="新标题")]
        self.worker.scan()
        self.assertEqual(self.send.call_count, 3)
        self.assertEqual(self.store.counts(0), {"replied": 1, "forwarded": 2})
        self.assertIn("冷却", self.store.logs(action="skipped")[0]["reason"])

    def test_default_cooldown_updates_use_existing_history_and_expire_on_the_boundary(self) -> None:
        process = self.worker.processor.process
        clock = self.enterContext(patch("engine.processor.datetime"))
        start = 1_700_000_000
        clock.now.return_value = datetime.fromtimestamp(start, timezone.utc)
        process(self.account, MAIL)
        self.store.set_default_cooldown_minutes(2)
        clock.now.return_value = datetime.fromtimestamp(start + 119, timezone.utc)
        self.assertEqual(process(self.account, MAIL, simulate=True)["reply"], "")
        clock.now.return_value = datetime.fromtimestamp(start + 120, timezone.utc)
        self.assertEqual(process(self.account, MAIL, simulate=True)["reply"], "你好 Amy")
        self.store.set_default_cooldown_minutes(None)
        self.assertEqual(process(self.account, MAIL, simulate=True)["reply"], "")
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(len(self.store.logs()), 2)

    def test_rule_override_uses_shared_sender_history_for_dry_run_and_delivery(self) -> None:
        self.store.set_default_cooldown_minutes(1)
        second = self.store.create_rule({
            "name": "售后", "priority": 1, "subject_contains": "售后", "reply_enabled": True,
            "reply_template": "收到售后请求", "cooldown_minutes": 5, "dry_run": True,
            "forward_enabled": True, "forward_to": TARGET,
        })
        follow_up = replace(MAIL, sender_email=MAIL.sender_email.upper(), subject="售后问题")
        process = self.worker.processor.process
        clock = self.enterContext(patch("engine.processor.datetime"))
        start = 1_700_000_000
        clock.now.return_value = datetime.fromtimestamp(start, timezone.utc)
        process(self.account, MAIL)
        clock.now.return_value = datetime.fromtimestamp(start + 120, timezone.utc)
        dry = process(self.account, follow_up)
        self.assertEqual([o["action"] for o in dry["outcomes"]], ["skipped", "dry_run"])
        self.assertIn("冷却", dry["outcomes"][0]["reason"])
        self.store.update_rule(second["id"], {"dry_run": False})
        live = process(self.account, follow_up)
        self.assertEqual([o["action"] for o in live["outcomes"]], ["skipped", "forwarded"])
        clock.now.return_value = datetime.fromtimestamp(start + 300, timezone.utc)
        self.assertEqual(process(self.account, follow_up)["reply"], "收到售后请求")
        self.assertEqual(self.store.counts(0), {"replied": 2, "forwarded": 3})
        self.assertEqual(self.send.call_count, 5)

    def test_simulation_projects_the_same_shared_limit_without_spending_it(self) -> None:
        worker = Worker(self.store, self.vault, replace(self.cfg, per_minute=1))
        preview = worker.processor.process(self.account, MAIL, simulate=True)
        self.assertEqual(preview["reply"], "你好 Amy")
        self.assertEqual(preview["forward"], "")
        self.assertEqual([o["action"] for o in preview["outcomes"]], ["dry_run", "skipped"])
        self.assertEqual(self.store.logs(), [])
        self.connection.assert_not_called()
        worker.scan()
        self.send.assert_called_once()
        self.assertIn("分钟", self.store.logs(action="skipped")[0]["reason"])
        self.assertEqual(self.store.counts(0), {"replied": 1, "forwarded": 0})

    def test_isolated_fetch_and_smtp_errors_retry_only_unclaimed_messages(self) -> None:
        self.box.unseen.return_value = [1, 2, 3, 4]
        self.box.fetch.side_effect = [
            TimeoutError("private server details"), imap_client.TooLarge("过大"),
            MAIL, replace(MAIL, sender_email="bob@example.org"), MAIL,
        ]
        self.send.side_effect = [TimeoutError("private server details"), {}, {}, {}, {}]
        with self.assertLogs(level="WARNING") as warnings:
            self.worker.scan()
        self.assertEqual(self.store.account(self.account["id"])["status"], "error")
        self.assertNotIn("private server details", str(warnings.output) + str(self.store.logs()))
        self.assertEqual(len(self.store.logs(action="failed")), 2)
        self.assertEqual(len(self.store.logs(action="skipped")), 1)
        self.assertEqual(self.store.counts(0), {"replied": 1, "forwarded": 2})
        self.worker.scan()
        self.assertEqual(self.box.fetch.call_args_list, [call(i, self.cfg.max_bytes) for i in (1, 2, 3, 4, 1)])
        self.assertEqual(self.store.counts(0), {"replied": 1, "forwarded": 3})
        self.assertIn("冷却", self.store.logs(action="skipped")[0]["reason"])
        self.assertEqual(self.store.account(self.account["id"])["status"], "ok")

    def test_disabling_while_fetching_cancels_delivery(self) -> None:
        def disable(uid: int, max_bytes: int) -> Mail:
            self.store.update_account(self.account["id"], {"enabled": False})
            return MAIL

        self.box.fetch.side_effect = disable
        self.worker.scan()
        self.worker.scan()
        self.inbox.assert_called_once()
        self.connection.assert_not_called()
        self.assertEqual(self.store.already_seen(self.account["id"], "101", [1]), set())

    def test_pause_during_fetch_does_not_claim_message(self) -> None:
        def pause(uid: int, max_bytes: int) -> Mail:
            self.worker.pause(True)
            return MAIL

        self.box.fetch.side_effect = pause
        self.worker.scan()
        self.connection.assert_not_called()
        self.assertEqual(self.store.already_seen(self.account["id"], "101", [1]), set())

    def test_permanently_malformed_message_does_not_starve_next_batch(self) -> None:
        worker = Worker(self.store, self.vault, replace(self.cfg, batch_size=1))
        self.box.unseen.return_value = [1, 2]
        self.box.fetch.side_effect = [imap_client.InvalidMessage("坏邮件头"), MAIL]
        worker.scan()
        worker.scan()
        self.assertEqual(len(self.store.logs(action="failed")), 1)
        self.assertEqual(self.send.call_count, 2)
        self.assertEqual(self.store.already_seen(self.account["id"], "101", [1, 2]), {1, 2})

    def test_temporary_failure_yields_to_next_uid_and_retries_later(self) -> None:
        worker = Worker(self.store, self.vault, replace(self.cfg, batch_size=1))
        self.box.unseen.return_value = [1, 2]
        self.box.fetch.side_effect = [TimeoutError(), MAIL, MAIL]
        with self.assertLogs(level="WARNING"):
            worker.scan()
        worker.scan()
        worker.scan()
        self.assertEqual([c.args[0] for c in self.box.fetch.call_args_list], [1, 2, 1])

    def test_delivery_alert_requires_a_clean_send_to_recover(self) -> None:
        events = []
        self.worker.health.emit = events.append
        self.send.side_effect = [TimeoutError(), {}, {}]
        with self.assertLogs(level="WARNING"):
            self.worker.scan()  # reply fails, forwarding succeeds
        self.worker.scan()  # empty inbox
        self.assertEqual(events, ["send"])
        self.box.unseen.return_value = [2]
        self.worker.scan()  # cooldown applies to replies only
        self.assertEqual(events, ["send", "smtp_recovered"])

    def test_scan_workers_configuration(self) -> None:
        with patch("config.load_dotenv"), patch.dict(os.environ, {}, clear=True):
            self.assertEqual(Settings.load().scan_workers, 3)
            for n in (0, 1, 8, 9):
                os.environ["SCAN_WORKERS"] = str(n)
                if n in (1, 8):
                    self.assertEqual(Settings.load().scan_workers, n)
                else:
                    with self.assertRaisesRegex(ValueError, "SCAN_WORKERS"):
                        Settings.load()

    def add_mailboxes(self) -> None:
        for index in range(3):
            self.store.create_account({
                "email": f"mailbox{index}@example.org", "password_encrypted": self.vault.encrypt("test"),
                "imap_host": "imap.example.org", "imap_port": 993, "imap_security": "ssl",
                "smtp_host": "smtp.example.org", "smtp_port": 465, "smtp_security": "ssl",
                "enabled": index != 2,
            })

    def test_slow_or_failed_mailbox_does_not_delay_others_and_limit_is_respected(self) -> None:
        self.add_mailboxes()
        worker = Worker(self.store, self.vault, replace(self.cfg, scan_workers=2))
        first, both, release, third = Event(), Event(), Event(), Event()
        lock = Lock()
        calls = []

        def scan(account, manual, processor):
            with lock:
                calls.append(account["id"])
                if len(calls) == 2:
                    both.set()
            if account["id"] == 1:
                first.wait(5)
            elif account["id"] == 2:
                release.wait(5)
                raise MailError("IMAP 连接中断")
            else:
                third.set()
            return "ok"

        with patch.object(worker, "_scan_account", scan), ThreadPoolExecutor(max_workers=1) as driver:
            with self.assertLogs(level="WARNING"):
                job = driver.submit(worker.scan)
                try:
                    self.assertTrue(both.wait(5))
                    self.assertCountEqual(calls, [1, 2])
                    release.set()
                    self.assertTrue(third.wait(5))
                finally:
                    release.set()
                    first.set()
                job.result(timeout=5)
        self.assertCountEqual(calls, [1, 2, 3])
        self.assertEqual(self.store.account(2)["status"], "error")
        self.assertEqual(len(self.store.logs(action="failed")), 1)

    def test_stop_cancels_queued_mailboxes_and_waits_for_active_scans(self) -> None:
        self.add_mailboxes()
        worker = Worker(self.store, self.vault, replace(self.cfg, scan_workers=2))
        started, release = Event(), Event()
        calls = []
        lock = Lock()

        def scan(account, manual, processor):
            with lock:
                calls.append(account["id"])
                if len(calls) == 2:
                    started.set()
            release.wait(5)
            return None

        with patch.object(worker, "_scan_account", scan), ThreadPoolExecutor(max_workers=1) as driver:
            job = driver.submit(worker.scan)
            try:
                self.assertTrue(started.wait(5))
                worker.stop()
                self.assertFalse(job.done())
            finally:
                release.set()
            job.result(timeout=5)
        self.assertCountEqual(calls, [1, 2])

    async def test_paused_manual_scan_then_resume_and_reconnect(self) -> None:
        loop = asyncio.get_running_loop()
        worker = Worker(self.store, self.vault, replace(self.cfg, poll_interval=1))
        worker.pause(True)
        worker.scan()
        self.inbox.assert_not_called()
        self.assertTrue(worker.request_scan())
        self.assertFalse(worker.request_scan())
        attempts = []

        def connect(account: dict, timeout: float) -> MagicMock:
            attempts.append((worker.paused, worker.scanning))
            if len(attempts) == 1:
                loop.call_soon_threadsafe(worker.pause, False)
            elif len(attempts) == 2:
                # No manual wake-up: the scheduler must retry on its own.
                raise MailError("IMAP 连接中断")
            else:
                loop.call_soon_threadsafe(worker.stop)
            return self.inbox.return_value

        self.box.unseen.return_value = []
        self.inbox.side_effect = connect
        with self.assertLogs(level="WARNING"):
            await asyncio.wait_for(worker.run(), timeout=5)
        self.assertEqual(attempts, [(True, True), (False, True), (False, True)])
        self.assertFalse(worker.scanning)
        self.assertIsNotNone(worker.last_scan)
        self.assertEqual(len(self.store.logs(action="failed")), 1)
        self.assertEqual(self.store.account(self.account["id"])["status"], "ok")
