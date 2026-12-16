"""Tests for OS shortcut dispatch without locking the test session."""

import unittest
from unittest.mock import patch

from screen_protect import platform_ops


class OsLockHotkeyTests(unittest.TestCase):
    def test_macos_sends_the_configured_chord(self) -> None:
        with (
            patch.object(platform_ops.sys, "platform", "darwin"),
            patch.object(platform_ops.subprocess, "run") as run,
        ):
            run.return_value.returncode = 0
            self.assertTrue(platform_ops.lock_os_screen("command ctrl k"))
            run.assert_called_once()
            self.assertEqual(
                run.call_args.args[0],
                [
                    "osascript",
                    "-e",
                    'tell application "System Events" to keystroke "k" using {control down, command down}',
                ],
            )

    def test_macos_default_chord_uses_native_lock(self) -> None:
        with (
            patch.object(platform_ops.sys, "platform", "darwin"),
            patch.object(platform_ops.ctypes, "CDLL") as load_library,
            patch.object(platform_ops.subprocess, "run") as run,
        ):
            native_lock = load_library.return_value.SACLockScreenImmediate
            native_lock.return_value = 0
            self.assertTrue(platform_ops.lock_os_screen("Command+Ctrl+Q"))
            native_lock.assert_called_once_with()
            run.assert_not_called()

    def test_failed_shortcut_uses_platform_lock(self) -> None:
        with (
            patch.object(platform_ops.sys, "platform", "linux"),
            patch.dict(platform_ops.os.environ, {"XDG_SESSION_TYPE": "wayland"}),
            patch.object(platform_ops.shutil, "which", return_value="/usr/bin/loginctl"),
            patch.object(platform_ops.subprocess, "run") as run,
        ):
            run.return_value.returncode = 0
            self.assertTrue(platform_ops.lock_os_screen("Super+L"))
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], ["loginctl", "lock-session"])

    def test_shortcut_conflicts_with_macos_qt_and_global_hotkeys(self) -> None:
        with patch.object(platform_ops.sys, "platform", "darwin"):
            self.assertTrue(platform_ops.os_lock_hotkey_conflicts("Command+Q", "Ctrl+Q"))
            self.assertTrue(platform_ops.os_lock_hotkey_conflicts("Command+Q", "Meta+Q"))
            self.assertFalse(platform_ops.os_lock_hotkey_conflicts("Command+Ctrl+Q", "Ctrl+Q"))
        self.assertIsNone(platform_ops.parse_os_lock_hotkey("Cmd+Meta+Q"))
        self.assertIsNone(platform_ops.parse_os_lock_hotkey("Ctrl+Q, Ctrl+W"))
