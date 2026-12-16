"""The desktop process always uses an isolated profile and a reserved loopback socket."""
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from config import Settings
import desktop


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

    def test_smoke_test_checks_loopback_only_and_never_opens_browser(self) -> None:
        with self.assertLogs(level="WARNING"), patch("desktop.webbrowser.open") as browser:
            desktop.smoke_test()
        browser.assert_not_called()
        self.assertEqual(list(self.folder.iterdir()), [])
