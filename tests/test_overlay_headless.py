"""Headless GUI rendering and event-flow tests for OverlayManager."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QKeyEvent, QMouseEvent, QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from screen_protect.assets_gen import ensure_default_assets
from screen_protect.config import AppConfig, ConfigManager
from screen_protect.evidence import EvidenceStore
from screen_protect.overlay import OverlayManager
from screen_protect.sound import AlarmPlayer
from screen_protect.state_machine import TrapState, TrapStateMachine
from screen_protect.ui_control import ControlWindow
from screen_protect.ui_evidence import EvidenceDialog
from screen_protect.ui_settings import SettingsDialog
from screen_protect.webcam_capture import WebcamCapturer

_APP = QApplication.instance() or QApplication(sys.argv[:1])


class OverlayHeadlessTests(unittest.TestCase):
    def test_armed_trigger_mugshot_and_passcode_unlock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            ensure_default_assets(data_dir)
            cfg = AppConfig(
                ghost_passcode="kame",
                grace_period_sec=0.0,
                webcam_enabled=True,
                lock_os_on_tamper=False,
                lock_os_on_focus_loss=False,
            )
            sm = TrapStateMachine(cfg)
            mgr = OverlayManager(sm, cfg, data_dir / "memes")

            sm.state_changed.connect(
                lambda st, r: (
                    mgr.show_armed_overlays()
                    if st == TrapState.ARMED
                    else (mgr.hide_all() if st == TrapState.DISARMED else None)
                )
            )
            sm.triggered.connect(lambda r: mgr.show_triggered_overlays(r))

            try:
                sm.arm(instant=True)
                self.assertEqual(sm.state, TrapState.ARMED)
                self.assertGreaterEqual(len(mgr.windows), 1)
                win = mgr.windows[0]
                QTest.qWait(40)
                armed_grab = win.grab()
                self.assertFalse(armed_grab.isNull())

                # Inject synthetic mouse click onto overlay -> TRIGGERED
                click_ev = QMouseEvent(
                    QMouseEvent.Type.MouseButtonPress,
                    QPointF(100, 100),
                    QPointF(100, 100),
                    Qt.MouseButton.LeftButton,
                    Qt.MouseButton.LeftButton,
                    Qt.KeyboardModifier.NoModifier,
                )
                QApplication.sendEvent(win, click_ev)
                self.assertEqual(sm.state, TrapState.TRIGGERED)

                repeat = QKeyEvent(
                    QKeyEvent.Type.KeyPress,
                    int(Qt.Key.Key_X),
                    Qt.KeyboardModifier.NoModifier,
                    "x",
                    True,
                )
                QApplication.sendEvent(win, repeat)
                self.assertEqual(sm.tamper_count, 0)

                # Inject synthetic webcam QImage and verify triggered render
                fake_cam = QImage(320, 240, QImage.Format.Format_RGB32)
                fake_cam.fill(QColor("#2563eb"))
                mgr.set_intruder_photo(QPixmap.fromImage(fake_cam), "📸 ĐÃ CHỤP!")
                QTest.qWait(50)
                trig_grab = win.grab()
                self.assertFalse(trig_grab.isNull())

                # Type ghost passcode 'kame' directly into overlay window -> DISARMED
                for ch in "kame":
                    key = getattr(Qt.Key, f"Key_{ch.upper()}")
                    kev = QKeyEvent(
                        QKeyEvent.Type.KeyPress,
                        int(key),
                        Qt.KeyboardModifier.NoModifier,
                        ch,
                    )
                    QApplication.sendEvent(win, kev)

                self.assertEqual(sm.state, TrapState.DISARMED)
                self.assertEqual(len(mgr.windows), 0)
            finally:
                mgr.hide_all()

    def test_app_switch_triggers_when_qt_retains_the_overlay_as_active_window(self) -> None:
        cfg = AppConfig()
        sm = TrapStateMachine(cfg)
        mgr = OverlayManager(sm, cfg, Path("."))
        overlay = Mock()
        overlay.isVisible.return_value = False
        mgr.windows.append(overlay)
        requests = []
        sm.os_lock_requested.connect(requests.append)
        sm.arm(instant=True)

        with (
            patch.object(QGuiApplication, "platformName", return_value="cocoa"),
            patch.object(QGuiApplication, "applicationState", return_value=Qt.ApplicationState.ApplicationInactive),
            patch.object(QApplication, "activeWindow", return_value=overlay),
        ):
            mgr._on_application_state_changed(Qt.ApplicationState.ApplicationInactive)
            QTest.qWait(150)
            self.assertEqual(sm.state, TrapState.TRIGGERED)
            self.assertEqual(requests, [])

            mgr._check_focus_lost()
            self.assertEqual(requests, [])

            mgr.reset_focus_loss()
            mgr._check_focus_lost()
            self.assertEqual(len(requests), 1)

    def test_dialogs_and_control_window_instantiate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            assets = ensure_default_assets(data_dir)
            cfg_mgr = ConfigManager(data_dir)
            store = EvidenceStore(data_dir)
            store.start_incident("Test trigger")
            alarm = AlarmPlayer(assets["alarm"])

            ctrl = ControlWindow()
            ctrl.refresh_status(TrapState.DISARMED, cfg_mgr.config, 1, "CLI")
            settings = SettingsDialog(cfg_mgr, alarm)
            evidence = EvidenceDialog(store)
            self.assertEqual(evidence.list_widget.count(), 1)
            settings.ed_os_lock_hotkey.setText("Command+Ctrl+Q")
            settings._on_save()
            self.assertEqual(ConfigManager(data_dir).config.os_lock_hotkey, "Command+Ctrl+Q")
            settings.close()
            evidence.close()
            ctrl.close()

    def test_settings_records_physical_lock_hotkey(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_mgr = ConfigManager(Path(tmp))
            assets = ensure_default_assets(Path(tmp))
            settings = SettingsDialog(cfg_mgr, AlarmPlayer(assets["alarm"]))
            with patch("screen_protect.ui_settings.sys.platform", "darwin"):
                settings.btn_record_os_lock_hotkey.click()
                QTest.keyClick(
                    settings.ed_os_lock_hotkey,
                    Qt.Key.Key_Q,
                    Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.MetaModifier,
                )
            self.assertEqual(settings.ed_os_lock_hotkey.text(), "Command+Ctrl+Q")
            settings.btn_record_os_lock_hotkey.click()
            QTest.keyClick(settings.ed_os_lock_hotkey, Qt.Key.Key_A)
            QTest.keyClick(settings.ed_os_lock_hotkey, Qt.Key.Key_Escape)
            self.assertEqual(settings.ed_os_lock_hotkey.text(), "Command+Ctrl+Q")
            self.assertEqual(settings.btn_record_os_lock_hotkey.text(), "Ghi phím")
            settings._on_save()
            self.assertEqual(ConfigManager(Path(tmp)).config.os_lock_hotkey, "Command+Ctrl+Q")

    def test_settings_can_select_macos_lock_chord_without_pressing_it(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg_mgr = ConfigManager(Path(tmp))
            assets = ensure_default_assets(Path(tmp))
            with patch("screen_protect.ui_settings.sys.platform", "darwin"):
                settings = SettingsDialog(cfg_mgr, AlarmPlayer(assets["alarm"]))
                settings.btn_default_os_lock_hotkey.click()
                self.assertEqual(settings.ed_os_lock_hotkey.text(), "Command+Ctrl+Q")
                settings._on_save()
            self.assertEqual(ConfigManager(Path(tmp)).config.os_lock_hotkey, "Command+Ctrl+Q")

    def test_multimedia_missing_fallback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            assets = ensure_default_assets(data_dir)

            with patch("screen_protect.sound.QSoundEffect", None):
                alarm = AlarmPlayer(assets["alarm"])
                alarm.start_alarm()
                alarm.stop_alarm()

            with patch("screen_protect.webcam_capture._HAS_QT_MULTIMEDIA", False):
                cam = WebcamCapturer()
                unavailable = []
                cam.capture_unavailable.connect(lambda msg: unavailable.append(msg))
                with patch.object(cam, "_try_opencv_fallback", return_value=False):
                    cam.capture_to(data_dir / "shot.jpg")
                self.assertEqual(len(unavailable), 1)
                cam.cleanup()


if __name__ == "__main__":
    unittest.main()
