"""Tests for TrapStateMachine transitions, ghost passcode, and anti-tamper OS lock."""

from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from screen_protect.config import AppConfig
from screen_protect.state_machine import TrapState, TrapStateMachine

_APP = QApplication.instance() or QApplication(sys.argv[:1])


class TrapStateMachineTests(unittest.TestCase):
    def _make_sm(self, **overrides) -> TrapStateMachine:
        params = dict(
            ghost_passcode="kame",
            secret_disarm_hotkey="Ctrl+Alt+Shift+U",
            secret_disarm_hotkey_enabled=True,
            grace_period_sec=0.2,
            passcode_timeout_sec=0.25,
            mouse_threshold_px=15,
            max_tamper_attempts=4,
            lock_os_on_tamper=True,
            lock_os_on_focus_loss=True,
        )
        params.update(overrides)
        cfg = AppConfig(**params)
        return TrapStateMachine(cfg)

    def test_grace_countdown_and_cancel(self) -> None:
        sm = self._make_sm(grace_period_sec=0.2)
        sm.arm(instant=False)
        self.assertEqual(sm.state, TrapState.ARMING)
        sm.cancel_arming()
        self.assertEqual(sm.state, TrapState.DISARMED)

        sm.arm(instant=False)
        self.assertEqual(sm.state, TrapState.ARMING)
        QTest.qWait(350)
        self.assertEqual(sm.state, TrapState.ARMED)

    def test_stealth_ghost_passcode_disarms_cleanly(self) -> None:
        sm = self._make_sm()
        clean_calls = []
        triggers = []
        sm.disarmed_cleanly.connect(lambda: clean_calls.append(True))
        sm.triggered.connect(lambda r: triggers.append(r))

        sm.arm(instant=True)
        self.assertEqual(sm.state, TrapState.ARMED)

        for ch in "kame":
            key = getattr(Qt.Key, f"Key_{ch.upper()}")
            sm.handle_key_press(int(key), Qt.KeyboardModifier.NoModifier, ch)

        self.assertEqual(sm.state, TrapState.DISARMED)
        self.assertEqual(len(clean_calls), 1)
        self.assertEqual(len(triggers), 0)

    def test_wrong_key_or_partial_then_wrong_triggers(self) -> None:
        sm = self._make_sm()
        sm.arm(instant=True)
        # Wrong first key
        sm.handle_key_press(int(Qt.Key.Key_X), Qt.KeyboardModifier.NoModifier, "x")
        self.assertEqual(sm.state, TrapState.TRIGGERED)

        # Partial correct then wrong second key
        sm2 = self._make_sm()
        sm2.arm(instant=True)
        sm2.handle_key_press(int(Qt.Key.Key_K), Qt.KeyboardModifier.NoModifier, "k")
        self.assertEqual(sm2.state, TrapState.ARMED)
        sm2.handle_key_press(int(Qt.Key.Key_Z), Qt.KeyboardModifier.NoModifier, "z")
        self.assertEqual(sm2.state, TrapState.TRIGGERED)

    def test_passcode_timeout_in_armed_triggers(self) -> None:
        sm = self._make_sm(passcode_timeout_sec=0.15)
        sm.arm(instant=True)
        sm.handle_key_press(int(Qt.Key.Key_K), Qt.KeyboardModifier.NoModifier, "k")
        self.assertEqual(sm.state, TrapState.ARMED)
        QTest.qWait(260)
        self.assertEqual(sm.state, TrapState.TRIGGERED)

    def test_mouse_threshold_and_click_during_partial_passcode(self) -> None:
        sm = self._make_sm(mouse_threshold_px=15)
        sm.arm(instant=True)
        sm.handle_mouse_delta(14.9)
        self.assertEqual(sm.state, TrapState.ARMED)
        sm.handle_mouse_delta(15.0)
        self.assertEqual(sm.state, TrapState.TRIGGERED)

        sm2 = self._make_sm()
        sm2.arm(instant=True)
        sm2.handle_key_press(int(Qt.Key.Key_K), Qt.KeyboardModifier.NoModifier, "k")
        sm2.handle_mouse_click("chuột trái")
        self.assertEqual(sm2.state, TrapState.TRIGGERED)

    def test_secret_hotkey_disarms_in_both_armed_and_triggered(self) -> None:
        mods = (
            Qt.KeyboardModifier.ControlModifier
            | Qt.KeyboardModifier.AltModifier
            | Qt.KeyboardModifier.ShiftModifier
        )
        sm = self._make_sm()
        sm.arm(instant=True)
        sm.handle_key_press(int(Qt.Key.Key_U), mods, "")
        self.assertEqual(sm.state, TrapState.DISARMED)

        sm.arm(instant=True)
        sm.handle_mouse_click("chuột trái")
        self.assertEqual(sm.state, TrapState.TRIGGERED)
        sm.handle_key_press(int(Qt.Key.Key_U), mods, "")
        self.assertEqual(sm.state, TrapState.DISARMED)

    def test_configured_lock_hotkey_requests_lock_after_warning(self) -> None:
        sm = self._make_sm(os_lock_hotkey="Command+Ctrl+Q")
        events = []
        sm.triggered.connect(lambda _: events.append("trigger"))
        sm.os_lock_requested.connect(lambda _: events.append("lock"))

        sm.arm(instant=True)
        for ch in "kame":
            key = getattr(Qt.Key, f"Key_{ch.upper()}")
            sm.handle_key_press(int(key), Qt.KeyboardModifier.NoModifier, ch)
        self.assertEqual(sm.state, TrapState.DISARMED)
        self.assertEqual(events, [])

        sm.arm(instant=True)
        sm.handle_key_press(int(Qt.Key.Key_X), Qt.KeyboardModifier.NoModifier, "x")
        self.assertEqual(events, ["trigger"])
        sm.handle_key_press(int(Qt.Key.Key_Y), Qt.KeyboardModifier.NoModifier, "y")
        self.assertEqual(sm.state, TrapState.TRIGGERED)
        self.assertEqual(events, ["trigger", "lock"])

        sm.force_disarm()
        sm.arm(instant=True)
        sm.handle_mouse_click()
        self.assertEqual(events, ["trigger", "lock", "trigger"])
        sm.handle_mouse_click()
        self.assertEqual(events, ["trigger", "lock", "trigger", "lock"])

    def test_rolling_suffix_in_triggered_and_os_lock_escalation(self) -> None:
        sm = self._make_sm(max_tamper_attempts=4)
        os_locks = []
        sm.os_lock_requested.connect(lambda r: os_locks.append(r))

        sm.arm(instant=True)
        sm.handle_mouse_click("chuột trái")
        self.assertEqual(sm.state, TrapState.TRIGGERED)

        # Coworker mashes 3 wrong keys
        for ch, key in [("a", Qt.Key.Key_A), ("b", Qt.Key.Key_B), ("c", Qt.Key.Key_C)]:
            sm.handle_key_press(int(key), Qt.KeyboardModifier.NoModifier, ch)
        self.assertEqual(sm.tamper_count, 3)
        self.assertEqual(len(os_locks), 0)

        # Owner types 'kame' while tamper_count == 3 (must unlock WITHOUT locking OS!)
        for ch in "kame":
            key = getattr(Qt.Key, f"Key_{ch.upper()}")
            sm.handle_key_press(int(key), Qt.KeyboardModifier.NoModifier, ch)
        self.assertEqual(sm.state, TrapState.DISARMED)
        self.assertEqual(len(os_locks), 0)

        # Now test coworker hitting 4th wrong key -> OS lock triggered
        sm.arm(instant=True)
        sm.handle_mouse_click("chuột trái")
        for key in (Qt.Key.Key_X, Qt.Key.Key_Y, Qt.Key.Key_Z, Qt.Key.Key_Return):
            sm.handle_key_press(int(key), Qt.KeyboardModifier.NoModifier, "")
        self.assertEqual(sm.tamper_count, 4)
        self.assertEqual(len(os_locks), 1)


if __name__ == "__main__":
    unittest.main()
