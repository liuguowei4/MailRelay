"""Exercise live-mode transitions with mock IMAP and SMTP sockets, using only a temp profile."""
import imaplib
import smtplib
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import call, patch

from cryptography.fernet import Fernet

from api.accounts import public
from config import Settings
from config.secrets import Vault
from engine.worker import Worker
from storage import Store


class MailSafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        profile = Path(self.enterContext(TemporaryDirectory()))
        self.cfg = Settings(data_dir=profile, master_key=Fernet.generate_key().decode(), dry_run=False)
        self.vault = Vault(self.cfg, False)
        self.store = Store(profile / "test.sqlite")
        self.fields = {
            "email": "me@example.org", "password_encrypted": self.vault.encrypt("fake"),
            "imap_host": "imap.example.org", "imap_port": 993, "imap_security": "ssl",
            "smtp_host": "smtp.example.org", "smtp_port": 465, "smtp_security": "ssl",
            "new_only": True,
        }
        self.aid = self.store.create_account(self.fields)["id"]
        self.store.create_rule({
            "name": "forward", "forward_enabled": True, "forward_to": "other@example.net", "dry_run": False,
        })
        self.worker = Worker(self.store, self.vault, self.cfg)
        self.health: list[tuple[int, str]] = []
        self.worker.on_health = lambda ident, state: self.health.append((ident, state))

        # Only the stdlib transports are replaced. The production IMAP parsing,
        # policy, storage, MIME building and SMTP error classification all run.
        self.imap = self.enterContext(patch("imaplib.IMAP4_SSL")).return_value
        self.imap.capabilities = ()
        self.imap.select.return_value = ("OK", [b"4"])
        self.uidvalidity = b"44"
        self.uidnext = b"20"
        self.imap.response.side_effect = lambda key: (
            key, [self.uidvalidity if key == "UIDVALIDITY" else self.uidnext],
        )
        self.all = b"2 10 18 19"
        self.unseen = b"2 10"
        self.fetched: list[int] = []
        self.imap.uid.side_effect = self.command
        self.smtp = self.enterContext(patch("smtplib.SMTP_SSL")).return_value
        self.smtp.send_message.return_value = {}

    def command(self, op: str, number: str | None, query: str) -> tuple:
        if op == "SEARCH":
            return "OK", [self.all if query == "ALL" else self.unseen]
        self.assertEqual(op, "FETCH")
        self.assertIn("BODY.PEEK", query)
        self.fetched.append(int(number))
        raw = b"From: user@example.com\r\nTo: me@example.org\r\nSubject: offer\r\n\r\nhello"
        return "OK", [(b"1 (BODY[]<0>", raw), b")"]

    def test_first_sync_restart_mark_unread_and_uidvalidity_change(self) -> None:
        self.assertEqual(self.worker.pending_summary(), (0, 1))
        self.worker.scan()
        self.assertTrue(public(self.store.account(self.aid))["baseline_ready"])
        self.assertEqual(self.store.account(self.aid)["baseline_uidnext"], 20)
        self.assertEqual(self.worker.pending_summary(), (2, 0))
        self.assertEqual(self.health, [(self.aid, "ok")])
        self.assertEqual(self.fetched, [])
        self.imap.select.assert_called_once_with("INBOX", readonly=True)
        restarted = Worker(Store(self.store.path), self.vault, self.cfg)
        self.uidnext = b"21"
        # 19 was read when the boundary was made. 20 is the first new UID.
        self.unseen = b"2 10 19 20"
        restarted.scan()
        restarted.scan()
        self.assertEqual(self.fetched, [20])
        self.assertEqual(restarted.pending_summary(), (3, 0))
        self.uidvalidity, self.uidnext = b"45", b"100"
        self.unseen = b"19 20 30 99"
        restarted.scan()
        self.assertEqual(self.store.account(self.aid)["baseline_uidnext"], 100)
        self.unseen += b" 100"
        restarted.scan()
        self.assertEqual(self.fetched, [20, 100])
        self.assertEqual(self.smtp.send_message.call_count, 2)

    def test_missing_uidnext_requires_complete_search_and_successful_unseen(self) -> None:
        self.uidnext = None
        self.all = None
        with self.assertLogs(level="WARNING"):
            self.worker.scan()
        self.assertIn("无法确定新邮件起点", self.store.account(self.aid)["detail"])
        self.all = b"2 10"  # Incomplete ALL response cannot establish a safe boundary.
        with self.assertLogs(level="WARNING"):
            self.worker.scan()
        self.assertIsNone(self.store.account(self.aid)["baseline_uidnext"])
        self.all, self.unseen = b"2 10 18 89", None
        with self.assertLogs(level="WARNING"):
            self.worker.scan()
        self.assertIsNone(self.store.account(self.aid)["baseline_uidnext"])
        self.assertEqual(self.worker.pending_summary(), (0, 1))
        self.assertEqual(self.fetched, [])
        self.all, self.unseen = b"2 10 89 92", b"2 10"
        self.worker.scan()
        self.assertEqual(self.store.account(self.aid)["baseline_uidnext"], 93)
        self.imap.uid.assert_has_calls([call("SEARCH", None, "ALL"), call("SEARCH", None, "UNSEEN")])
        self.unseen = b"2 10 89 92 93"
        self.worker.scan()
        self.assertEqual(self.fetched, [93])

    def test_include_read_starts_fresh_and_respects_uidvalidity_and_unread_estimate(self) -> None:
        self.worker.scan()
        self.uidnext = b"26"
        self.assertFalse(self.store.account(self.aid)["include_read"])
        updated = self.store.update_account(self.aid, {"include_read": True})
        self.assertIsNone(updated["baseline_uidnext"])
        self.assertIsNone(updated["baseline_uidvalidity"])
        # UID n:* can return the preceding message if n does not yet exist.
        self.all = b"25"

        def arrivals(op: str, number: str | None, query: str) -> tuple:
            if op == "SEARCH" and query.startswith("UID "):
                return "OK", [self.all]
            return self.command(op, number, query)

        self.imap.uid.side_effect = arrivals
        self.worker.scan()
        self.imap.uid.assert_any_call("SEARCH", None, "UID 26:*")
        self.assertEqual(self.fetched, [])
        self.assertEqual(self.store.account(self.aid)["baseline_uidnext"], 26)
        # 26 was read on another device, 27 remains unread and 25 is old.
        self.all, self.unseen = b"25 26 27", b"2 10 27"
        restarted = Worker(Store(self.store.path), self.vault, self.cfg)
        restarted.scan()
        self.assertEqual(self.fetched, [26, 27])
        self.assertEqual(restarted.pending_summary(), (2, 0))
        restarted.scan()
        restarted.scan()
        self.imap.uid.assert_any_call("SEARCH", None, "UID 28:*")
        self.assertEqual(self.fetched, [26, 27])
        self.uidvalidity, self.uidnext = b"45", b"60"
        self.all = b"26 27 59"
        restarted.scan()
        self.imap.uid.assert_any_call("SEARCH", None, "UID 60:*")
        self.assertEqual(self.fetched, [26, 27])
        self.all = b"60"
        restarted.scan()
        self.assertEqual(self.fetched, [26, 27, 60])
        self.assertEqual(self.smtp.send_message.call_count, 3)

    def test_include_read_does_not_skip_an_unclaimed_uid_after_a_fetch_error(self) -> None:
        self.store.update_account(self.aid, {"include_read": True})
        self.worker = Worker(self.store, self.vault, replace(self.cfg, batch_size=1))
        attempts = []

        def fetch(op: str, number: str | None, query: str) -> tuple:
            if op == "SEARCH" and query.startswith("UID "):
                return "OK", [b"20 21"]
            if op == "FETCH":
                attempts.append(number)
                if len(attempts) == 1:
                    raise TimeoutError
            return self.command(op, number, query)

        self.imap.uid.side_effect = fetch
        with self.assertLogs(level="WARNING"):
            self.worker.scan()
        self.worker.scan()
        self.worker.scan()
        self.worker.scan()
        self.assertEqual(attempts, ["20", "21", "20"])
        self.assertEqual(self.fetched, [21, 20])
        self.assertEqual(self.store.account(self.aid)["baseline_uidnext"], 22)
        self.assertEqual(self.worker.pending_summary(), (2, 0))

    def test_include_read_is_never_applied_to_the_historical_backlog(self) -> None:
        self.store.update_account(self.aid, {"include_read": True})
        self.worker.set_dry_run(True)
        self.worker.set_dry_run(False, new_only=True)
        self.assertTrue(self.store.account(self.aid)["include_read"])
        self.worker.set_dry_run(True)
        self.worker.set_dry_run(False, new_only=False)
        self.assertFalse(self.store.account(self.aid)["include_read"])
        self.worker.scan()
        self.assertEqual(self.fetched, [2, 10])
        self.assertEqual([args.args[2] for args in self.imap.uid.call_args_list
                          if args.args[0] == "SEARCH"], ["UNSEEN"])

    def test_invalid_boundary_fails_closed_and_empty_mailbox_starts_at_one(self) -> None:
        for self.uidnext in (b"0", b"-1", b"4294967296", b"truncated"):
            with self.assertLogs(level="WARNING"):
                self.worker.scan()
            self.assertIsNone(self.store.account(self.aid)["baseline_uidnext"])
        self.smtp.send_message.assert_not_called()
        self.uidnext, self.all, self.unseen = None, b"", b""
        self.imap.select.return_value = ("OK", [b"0"])
        self.worker.scan()
        self.assertEqual(self.store.account(self.aid)["baseline_uidnext"], 1)
        self.unseen = b"1"
        self.worker.scan()
        self.assertEqual(self.fetched, [1])

    def test_mode_edits_keep_claims_and_changing_mailbox_resets_uid_state(self) -> None:
        self.worker.scan()
        self.store.update_account(self.aid, {"new_only": False})
        self.worker.scan()
        self.assertEqual(self.fetched, [2, 10])
        self.store.update_account(self.aid, {"new_only": True})
        self.uidnext, self.unseen = b"26", b"2 10 25"
        self.worker.scan()
        self.store.update_account(self.aid, {"smtp_port": 2465})
        self.assertEqual(self.store.account(self.aid)["baseline_uidnext"], 26)
        self.store.update_account(self.aid, {"new_only": False})
        self.worker.scan()
        self.assertEqual(self.fetched, [2, 10, 25])
        changed = self.store.update_account(self.aid, {"new_only": True, "imap_host": "imap2.example.org"})
        self.assertIsNone(changed["pending_unread"])
        self.assertIsNone(changed["baseline_uidnext"])
        self.uidnext, self.unseen = b"10", b"2"
        self.worker.scan()
        self.unseen = b"2 10"
        self.worker.scan()
        self.assertEqual(self.fetched, [2, 10, 25, 10])

    def test_live_mode_choice_includes_disabled_accounts_without_replaying_previews(self) -> None:
        disabled = self.store.create_account({
            **self.fields, "email": "disabled@example.net", "enabled": False, "new_only": False,
        })["id"]
        self.worker.set_dry_run(True)
        self.worker.scan()
        self.unseen = b"2 10 20"
        self.worker.scan()
        self.assertEqual(self.worker.pending_summary(), (2, 0))
        self.worker.set_dry_run(False, new_only=True)
        self.assertTrue(self.store.account(disabled)["new_only"])
        self.assertIsNone(self.store.account(self.aid)["baseline_uidnext"])
        self.uidnext, self.unseen = b"26", b"2 10 20 25"
        self.worker.scan()
        self.assertEqual(self.worker.pending_summary(), (3, 0))
        self.smtp.send_message.assert_not_called()
        self.worker.set_dry_run(True)
        self.worker.set_dry_run(False, new_only=False)
        self.worker.scan()
        self.assertEqual(self.fetched, [20, 2, 10, 25])
        self.assertFalse(self.store.account(disabled)["new_only"])
        self.assertEqual(self.smtp.send_message.call_count, 3)
        self.assertEqual(self.worker.pending_summary(), (0, 0))

    def test_quota_snapshot_counts_unclaimed_batch_and_unknown_accounts(self) -> None:
        worker = Worker(self.store, self.vault, replace(self.cfg, batch_size=1))
        self.store.update_account(self.aid, {"new_only": False})
        self.unseen = b"2 4 7"
        worker.scan()
        self.assertEqual(worker.pending_summary(), (2, 0))
        other = self.store.create_account({**self.fields, "email": "second@example.org"})["id"]
        self.assertEqual(worker.pending_summary(), (2, 1))
        self.store.update_account(other, {"enabled": False})
        self.assertEqual(worker.pending_summary(), (2, 0))

    def test_policy_change_during_fetch_cancels_the_old_scan_without_claiming(self) -> None:
        self.store.update_account(self.aid, {"new_only": False})
        self.worker.set_dry_run(True)

        def switch(op: str, number: str | None, query: str) -> tuple:
            if op == "FETCH":
                self.worker.set_dry_run(False, new_only=True)
            return self.command(op, number, query)

        self.imap.uid.side_effect = switch
        self.worker.scan()
        self.worker.scan()
        self.assertEqual(self.store.already_seen(self.aid, "44", [2, 10]), set())
        self.assertEqual(self.worker.pending_summary(), (2, 0))
        self.smtp.send_message.assert_not_called()

    def test_failed_mode_persistence_cannot_temporarily_enable_delivery(self) -> None:
        self.store.update_account(self.aid, {"new_only": False})
        self.worker.set_dry_run(True)
        old_processor = self.worker.processor

        def failed_write() -> None:
            self.assertTrue(Store(self.store.path).account(self.aid)["new_only"])
            self.assertTrue(self.worker.settings.dry_run)
            self.assertIs(self.worker.processor, old_processor)
            raise PermissionError

        with self.assertRaises(PermissionError):
            self.worker.set_dry_run(False, new_only=True, persist=failed_write)
        self.assertTrue(self.worker.settings.dry_run)
        self.assertIs(self.worker.processor, old_processor)
        self.worker.scan()
        self.unseen += b" 20"
        self.worker.scan()
        self.assertEqual([row["action"] for row in self.store.logs()], ["dry_run"])
        self.smtp.send_message.assert_not_called()

    def test_switch_during_processing_does_not_promote_in_flight_preview(self) -> None:
        self.store.update_account(self.aid, {"new_only": False})
        self.worker.set_dry_run(True)
        process = self.worker.processor.process
        entered, release = Event(), Event()

        def delayed(*args: object) -> dict:
            entered.set()
            if not release.wait(5):
                raise TimeoutError
            return process(*args)

        with patch.object(self.worker.processor, "process", delayed), ThreadPoolExecutor(max_workers=2) as pool:
            scan = pool.submit(self.worker.scan)
            try:
                self.assertTrue(entered.wait(5))
                pool.submit(self.worker.set_dry_run, False, new_only=True).result(timeout=2)
            finally:
                release.set()
            scan.result(timeout=5)
        self.assertEqual([row["action"] for row in self.store.logs()], ["dry_run"])
        self.worker.scan()
        self.smtp.send_message.assert_not_called()

    def test_health_distinguishes_auth_connection_and_recovery_and_hides_credentials(self) -> None:
        self.store.update_account(self.aid, {"new_only": False})
        self.imap.login.side_effect = [imaplib.IMAP4.error("private"), TimeoutError("private"), None, None]
        self.smtp.login.side_effect = smtplib.SMTPAuthenticationError(535, b"private")
        with self.assertLogs(level="WARNING") as captured:
            for _ in range(3):
                self.worker.scan()
        self.smtp.login.side_effect = None
        self.unseen = b"2 10 20"
        self.worker.scan()
        self.assertEqual(self.health, [(self.aid, state) for state in ("auth", "error", "auth", "ok")])
        self.assertNotIn("private", str(captured.output) + str(self.store.logs()))
        self.smtp.send_message.assert_called_once()

    def test_broken_health_callback_cannot_interrupt_next_account(self) -> None:
        other = self.store.create_account({**self.fields, "email": "second@example.org"})["id"]

        def broken(ident: int, state: str) -> None:
            self.health.append((ident, state))
            raise RuntimeError("private")

        self.worker.on_health = broken
        with self.assertLogs(level="WARNING") as captured:
            self.worker.scan()
        self.assertEqual(self.health, [(self.aid, "ok"), (other, "ok")])
        self.assertNotIn("private", str(captured.output))
        self.assertEqual(self.store.logs(), [])
