"""Offline Windows integration tests. No Explorer, registry or account access."""
import sys
import unittest
from unittest.mock import MagicMock, patch

import windows_tray as tray


class StartupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = MagicMock(REG_SZ=1)
        self.enterContext(patch.object(tray, "winreg", self.registry))
        self.enterContext(patch.object(sys, "frozen", True, create=True))
        self.enterContext(patch.object(sys, "executable", r"C:\应用 程序\MailRelay-Windows-x64.exe"))
        self.command = r'"C:\应用 程序\MailRelay-Windows-x64.exe" --tray'

    def test_startup_is_opt_in_and_quotes_the_current_user_exe(self) -> None:
        reg = self.registry
        reg.QueryValueEx.side_effect = FileNotFoundError
        self.assertFalse(tray.autostart_enabled())
        reg.SetValueEx.assert_not_called()
        reg.CreateKeyEx.assert_not_called()
        tray.set_autostart(True)
        reg.CreateKeyEx.assert_called_once_with(
            reg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, reg.KEY_SET_VALUE,
        )
        reg.SetValueEx.assert_called_once_with(
            reg.CreateKeyEx.return_value.__enter__.return_value,
            "MailRelay.Desktop", 0, reg.REG_SZ, self.command,
        )

    def test_only_removes_own_value_and_tolerates_missing_registration(self) -> None:
        reg = self.registry
        reg.QueryValueEx.return_value = (self.command, reg.REG_SZ)
        self.assertTrue(tray.autostart_enabled())
        tray.set_autostart(False)
        reg.DeleteValue.assert_called_once_with(
            reg.OpenKey.return_value.__enter__.return_value, "MailRelay.Desktop",
        )
        reg.QueryValueEx.side_effect = FileNotFoundError
        tray.set_autostart(False)
        self.assertEqual(reg.DeleteValue.call_count, 1)

    def test_foreign_registration_is_not_changed(self) -> None:
        reg = self.registry
        reg.QueryValueEx.return_value = (r'"C:\Other\Other.exe"', reg.REG_SZ)
        self.assertFalse(tray.autostart_enabled())
        for enabled in (False, True):
            with self.assertRaises(FileExistsError):
                tray.set_autostart(enabled)
        reg.DeleteValue.assert_not_called()
        reg.SetValueEx.assert_not_called()

    def test_startup_path_limit_and_moved_portable_app(self) -> None:
        reg = self.registry
        reg.QueryValueEx.return_value = (r'"C:\Old\MailRelay-Windows-x64.exe" --tray', reg.REG_SZ)
        self.assertFalse(tray.autostart_enabled())
        with patch.object(sys, "executable", "长" * 265 + ".exe"), self.assertRaises(OSError):
            tray.set_autostart(True)
        reg.SetValueEx.assert_not_called()
        tray.set_autostart(True)
        self.assertEqual(reg.SetValueEx.call_args.args[-1], self.command)


class TrayTests(unittest.TestCase):
    def test_menu_and_activation(self) -> None:
        events = []
        icon = tray.Tray(events.append)
        self.assertEqual([key for key, _ in tray._items(False)], ["open", "show", "pause", "quit"])
        icon.set_paused(True)
        self.assertEqual([key for key, _ in tray._items(True)], ["open", "show", "resume", "quit"])
        icon._icon_message(1, 0x0203)
        icon._icon_message(1, 0x0405)
        self.assertEqual(events, ["open", "open"])
        with patch.object(icon, "_menu") as menu:
            icon._icon_message(123, 0x0205)
            menu.assert_called_once_with(123)
        icon.close()

    def test_notification_sizes_use_utf16_and_do_not_split_surrogate_pairs(self) -> None:
        self.assertEqual(tray._limited("A\0B", 4), "A B")
        self.assertEqual(tray._limited("A🌏B", 3), "A")
        self.assertEqual(tray._limited("A🌏B", 4), "A🌏")
        self.assertEqual(len(tray._limited("测" * 500, 256)), 255)
