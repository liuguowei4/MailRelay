"""The desktop process always uses an isolated profile and a reserved loopback socket."""
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from config import Settings
import desktop
from desktop_ui import HealthAlerts, LiveReview


class DesktopTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {
            "LOCALAPPDATA": str(self.folder), "DRY_RUN": "false", "HOST": "0.0.0.0",
            "MASTER_KEY": "do-not-use", "ADMIN_TOKEN": "do-not-use",
            "DATA_DIR": str(self.folder / "unrelated"),
        }))
        self.enterContext(patch.object(Settings, "load", side_effect=AssertionError("Unexpected .env load")))

    def test_profile_lock_detects_duplicate_and_releases(self) -> None:
        profile = desktop.desktop_dir()
        self.assertEqual(profile, self.folder / "MailRelay")
        with desktop.single_instance(profile) as first:
            self.assertTrue(first)
            with desktop.single_instance(profile) as second:
                self.assertFalse(second)
            self.assertTrue((profile / desktop.OPEN_REQUEST).is_file())
        with desktop.single_instance(profile) as restarted:
            self.assertTrue(restarted)

    def test_occupied_port_never_connects_to_the_other_service(self) -> None:
        with socket.socket() as occupied:
            occupied.bind((desktop.HOST, 0))
            occupied.listen()
            port = occupied.getsockname()[1]
            with desktop.reserve_socket(port) as reserved:
                self.assertEqual(reserved.getsockname()[0], "127.0.0.1")
                self.assertNotEqual(reserved.getsockname()[1], port)

    def test_mode_settings_are_independent_and_persistent(self) -> None:
        with self.assertLogs(level="WARNING"):
            service = desktop.LocalService(self.folder, 0)
        self.addCleanup(service.sock.close)
        config = service.worker.settings
        self.assertTrue(config.desktop)
        self.assertTrue(config.dry_run)
        self.assertEqual(config.host, "127.0.0.1")
        self.assertEqual(config.data_dir, self.folder)
        self.assertEqual((config.master_key, config.admin_token), ("", ""))
        self.assertTrue((self.folder / "master.key").is_file())
        service.switch_mode(False)
        self.assertFalse(service.worker.processor.settings.dry_run)
        self.assertFalse(service.worker.settings.dry_run)
        restarted = desktop.LocalService(self.folder, 0)
        self.addCleanup(restarted.sock.close)
        self.assertFalse(restarted.worker.settings.dry_run)
        restarted.switch_mode(True)
        self.assertTrue(desktop.is_dry_run(self.folder))
        self.assertTrue(restarted.worker.processor.settings.dry_run)

    def test_missing_or_invalid_mode_defaults_to_dry(self) -> None:
        self.assertTrue(desktop.is_dry_run(self.folder))
        (self.folder / desktop.MODE_FILE).write_bytes(b"\xffwrong")
        self.assertTrue(desktop.is_dry_run(self.folder))

    def test_health_alerts_are_per_account_and_reset_on_recovery(self) -> None:
        events = []
        alerts = HealthAlerts(events.append)
        alerts.record(1, "error")
        alerts.record(1, "error")
        self.assertFalse(events)
        for _ in range(4):
            alerts.record(2, "auth")
            alerts.record(1, "error")
        self.assertEqual(events, ["auth", "error"])
        alerts.record(1, "auth")
        alerts.record(2, "ok")
        alerts.record(2, "auth")
        self.assertEqual(events, ["auth", "error", "auth", "recovered", "auth"])

    def test_live_review_and_delivery_boundaries(self) -> None:
        with self.assertLogs(level="WARNING"):
            service = desktop.LocalService(self.folder, 0)
        self.addCleanup(service.sock.close)
        store = service.worker.store
        for enabled in (True, False):
            account = store.create_account({
                "email": f"test{enabled}@example.org", "enabled": enabled,
                "password_encrypted": service.worker.vault.encrypt("mock"),
                "imap_host": "imap.example.org", "smtp_host": "smtp.example.org",
                "imap_port": 993, "smtp_port": 465, "smtp_security": "ssl", "imap_security": "ssl",
            })
        store.create_rule({"name": "Dry", "reply_enabled": True, "dry_run": True})
        store.create_rule({"name": "Off", "enabled": False, "forward_enabled": True, "dry_run": False})
        store.create_rule({"name": "Both", "reply_enabled": True, "forward_enabled": True, "dry_run": False})
        store.create_rule({"name": "Inactive", "account_id": account["id"], "reply_enabled": True, "dry_run": False})
        self.assertEqual(LiveReview.snapshot(service.worker), LiveReview(1, 3, 1, 1, 0, 1))
        first = store.accounts()[0]
        store.begin_scan(first["id"], first["scan_generation"], "1", [1, 2], None)
        self.assertEqual(LiveReview.snapshot(service.worker).pending, 2)
        service.switch_mode(False)
        self.assertTrue(all(a["new_only"] and a["baseline_uidnext"] is None for a in store.accounts()))
        service.switch_mode(True)
        service.switch_mode(False, new_only=False)
        self.assertTrue(all(not a["new_only"] for a in store.accounts()))

    def test_live_switch_write_failure_leaves_dry_run_on(self) -> None:
        with self.assertLogs(level="WARNING"):
            service = desktop.LocalService(self.folder, 0)
        self.addCleanup(service.sock.close)
        with patch.object(Path, "replace", side_effect=PermissionError()), self.assertRaises(PermissionError):
            service.switch_mode(False)
        self.assertTrue(desktop.is_dry_run(self.folder))
        self.assertTrue(service.worker.settings.dry_run)

    def test_smoke_test_checks_loopback_only_and_never_opens_browser(self) -> None:
        with self.assertLogs(level="WARNING"), patch("desktop.webbrowser.open") as browser:
            desktop.smoke_test()
        browser.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])
