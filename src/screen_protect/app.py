"""Main Screen Protect application controller, system tray, and single-instance IPC."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QImage, QPixmap
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

from screen_protect.assets_gen import create_shield_icon, ensure_default_assets
from screen_protect.bluetooth_monitor import BluetoothProximityMonitor
from screen_protect.config import ConfigManager, get_ipc_socket_name
from screen_protect.evidence import EvidenceStore
from screen_protect.overlay import OverlayManager
from screen_protect.platform_ops import (
    GlobalHotkeyManager,
    get_system_idle_seconds,
    lock_os_screen,
    os_lock_hotkey_conflicts,
)
from screen_protect.sound import AlarmPlayer
from screen_protect.state_machine import TrapState, TrapStateMachine
from screen_protect.ui_control import ControlWindow, GraceHudPill
from screen_protect.ui_evidence import EvidenceDialog
from screen_protect.ui_settings import SettingsDialog
from screen_protect.webcam_capture import WebcamCapturer


class ScreenProtectApp(QObject):
    """Coordinates all subsystems and serves single-instance IPC commands."""

    def __init__(
        self,
        qt_app: QApplication,
        show_window: bool = False,
        initial_action: str | None = None,
    ) -> None:
        super().__init__(qt_app)
        self.qt_app = qt_app
        self.qt_app.setQuitOnLastWindowClosed(False)

        self.config_manager = ConfigManager()
        self.cfg = self.config_manager.config
        assets = ensure_default_assets(self.config_manager.data_dir)
        self.alarm_wav_path = assets["alarm"]

        self.evidence_store = EvidenceStore(self.config_manager.data_dir)
        self.state_machine = TrapStateMachine(self.cfg, self)
        self.overlay_manager = OverlayManager(
            self.state_machine,
            self.cfg,
            self.config_manager.resolved_memes_dir(),
            self,
        )
        self.alarm_player = AlarmPlayer(
            self.alarm_wav_path,
            volume=self.cfg.sound_volume,
            enabled=self.cfg.sound_enabled,
            parent=self,
        )
        self.webcam = WebcamCapturer(self)
        self.hotkeys = GlobalHotkeyManager(self.cfg, self)
        self.bt_monitor = BluetoothProximityMonitor(self)

        self.hud_pill = GraceHudPill()
        self.hud_pill.cancel_clicked.connect(self.state_machine.cancel_arming)

        self.control_window = ControlWindow()
        self.control_window.arm_requested.connect(lambda: self.arm(instant=False, source="dashboard"))
        self.control_window.demo_requested.connect(self.demo)
        self.control_window.evidence_requested.connect(self.open_evidence)
        self.control_window.settings_requested.connect(self.open_settings)
        self.control_window.quit_requested.connect(self.shutdown)

        self._active_incident_id: str | None = None
        self._settings_dialog: SettingsDialog | None = None
        self._evidence_dialog: EvidenceDialog | None = None

        # System Tray
        self.tray: QSystemTrayIcon | None = None
        self._tray_action_idle: QAction | None = None
        self._tray_action_sound: QAction | None = None
        self._tray_action_evidence: QAction | None = None
        self._setup_tray()

        # IPC Server
        self._ipc_server = QLocalServer(self)
        self._start_ipc_server()

        # Idle auto-arm poller
        self._idle_armed_cooldown = False
        self._idle_timer = QTimer(self)
        self._idle_timer.setInterval(5000)
        self._idle_timer.timeout.connect(self._check_idle_auto_arm)
        self._idle_timer.start()

        # Connect signals
        self.state_machine.state_changed.connect(self._on_state_changed)
        self.state_machine.grace_tick.connect(self.hud_pill.show_countdown)
        self.state_machine.triggered.connect(self._on_trap_triggered)
        self.state_machine.tamper_attempt.connect(self._on_tamper_attempt)
        self.state_machine.os_lock_requested.connect(self._on_os_lock_requested)
        self.state_machine.disarmed_cleanly.connect(self._on_disarmed_cleanly)
        self.state_machine.disarmed_after_trigger.connect(self._on_disarmed_after_trigger)

        self.webcam.photo_captured.connect(self._on_webcam_photo)
        self.webcam.capture_unavailable.connect(self._on_webcam_unavailable)

        self.hotkeys.arm_activated.connect(lambda: self.arm(instant=False, source="hotkey"))
        self.hotkeys.disarm_activated.connect(
            lambda: self.state_machine.force_disarm("Tắt bẫy qua phím tắt bí mật")
        )
        self.hotkeys.start()

        self.bt_monitor.configure(
            self.cfg.bluetooth_auto_arm_enabled,
            self.cfg.bluetooth_target_address,
            self.cfg.bluetooth_target_name,
            self.cfg.bluetooth_rssi_threshold,
        )
        self.bt_monitor.proximity_lost.connect(
            lambda detail: self.arm(instant=True, source=f"Bluetooth ({detail})")
        )
        self.bt_monitor.start()

        self._refresh_ui()

        if show_window or (self.tray is None and initial_action is None):
            self.show_control_window()

        if initial_action == "arm":
            QTimer.singleShot(50, lambda: self.arm(instant=False, source="cli"))
        elif initial_action == "arm_instant":
            QTimer.singleShot(50, lambda: self.arm(instant=True, source="cli"))
        elif initial_action == "demo":
            QTimer.singleShot(50, self.demo)
        elif initial_action == "settings":
            QTimer.singleShot(50, self.open_settings)
        elif initial_action == "evidence":
            QTimer.singleShot(50, self.open_evidence)

    # ---- Tray & IPC ----

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        tray = QSystemTrayIcon(create_shield_icon("#22c55e"), self)
        tray.setToolTip("Screen Protect — Sẵn sàng bảo vệ")

        menu = QMenu()
        act_arm = menu.addAction("🛡️ Gài bẫy ngay (Đi vệ sinh)")
        act_arm.triggered.connect(lambda: self.arm(instant=False, source="tray"))

        act_demo = menu.addAction("🎭 Xem thử màn hình Meme (Demo)")
        act_demo.triggered.connect(self.demo)

        self._tray_action_evidence = menu.addAction("📸 Hồ sơ kẻ gian")
        self._tray_action_evidence.triggered.connect(self.open_evidence)

        menu.addSeparator()

        self._tray_action_idle = menu.addAction("⏱️ Tự gài bẫy khi quên (Idle)")
        self._tray_action_idle.setCheckable(True)
        self._tray_action_idle.setChecked(self.cfg.auto_arm_idle_enabled)
        self._tray_action_idle.toggled.connect(self._toggle_idle_auto_arm)

        self._tray_action_sound = menu.addAction("🔊 Còi báo động")
        self._tray_action_sound.setCheckable(True)
        self._tray_action_sound.setChecked(self.cfg.sound_enabled)
        self._tray_action_sound.toggled.connect(self._toggle_sound)

        menu.addSeparator()

        act_dashboard = menu.addAction("🖥️ Mở bảng điều khiển")
        act_dashboard.triggered.connect(self.show_control_window)

        act_settings = menu.addAction("⚙️ Cài đặt")
        act_settings.triggered.connect(self.open_settings)

        act_quit = menu.addAction("🚪 Thoát")
        act_quit.triggered.connect(self.shutdown)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()
        self.tray = tray

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_control_window()

    def _start_ipc_server(self) -> None:
        sock_name = get_ipc_socket_name()
        QLocalServer.removeServer(sock_name)
        self._ipc_server.newConnection.connect(self._on_ipc_connection)
        self._ipc_server.listen(sock_name)

    def _on_ipc_connection(self) -> None:
        while self._ipc_server.hasPendingConnections():
            sock = self._ipc_server.nextPendingConnection()
            if sock is None:
                continue
            sock.readyRead.connect(lambda s=sock: self._handle_ipc_payload(s))
            sock.disconnected.connect(sock.deleteLater)
            if sock.bytesAvailable() > 0:
                self._handle_ipc_payload(sock)

    def _handle_ipc_payload(self, sock: QLocalSocket) -> None:
        raw = bytes(sock.readAll()).decode("utf-8", errors="replace").strip()
        if not raw:
            return
        try:
            req = json.loads(raw)
        except Exception:
            req = {"cmd": raw}

        cmd = str(req.get("cmd", "")).strip().lower()
        resp: dict = {"ok": True}

        if cmd == "arm":
            self.arm(instant=False, source="cli")
        elif cmd == "arm_instant":
            self.arm(instant=True, source="cli")
        elif cmd == "disarm":
            self.state_machine.force_disarm("Tắt bẫy qua CLI")
        elif cmd == "demo":
            self.demo()
        elif cmd == "show":
            self.show_control_window()
        elif cmd == "settings":
            self.open_settings()
        elif cmd == "evidence":
            self.open_evidence()
        elif cmd == "status":
            resp = {
                "ok": True,
                "state": self.state_machine.state.value,
                "unread_incidents": self.evidence_store.unread_count(),
                "auto_arm_idle": self.cfg.auto_arm_idle_enabled,
                "bluetooth_auto_arm": self.cfg.bluetooth_auto_arm_enabled,
                "pid": os.getpid(),
            }
        elif cmd == "quit":
            sock.write((json.dumps(resp) + "\n").encode("utf-8"))
            sock.flush()
            QTimer.singleShot(120, self.shutdown)
            return
        else:
            resp = {"ok": False, "error": f"Unknown command: {cmd}"}

        sock.write((json.dumps(resp) + "\n").encode("utf-8"))
        sock.flush()
        # Child QTimer is auto-cancelled if client disconnects and deletes `sock` first
        safety = QTimer(sock)
        safety.setSingleShot(True)
        safety.timeout.connect(sock.disconnectFromServer)
        safety.start(1000)

    # ---- Actions ----

    def arm(self, instant: bool = False, source: str = "manual") -> None:
        self.control_window.hide()
        self.state_machine.arm(instant=instant, source=source)

    def demo(self) -> None:
        self.control_window.hide()
        self.state_machine.force_demo_trigger("Chế độ xem thử (Demo)")

    def show_control_window(self) -> None:
        self._refresh_ui()
        self.control_window.show()
        self.control_window.raise_()
        self.control_window.activateWindow()

    def open_settings(self) -> None:
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return
        dlg = SettingsDialog(self.config_manager, self.alarm_player)
        self._settings_dialog = dlg
        if dlg.exec():
            self.apply_config(self.config_manager.config)
        self._settings_dialog = None

    def open_evidence(self) -> None:
        if self._evidence_dialog is not None and self._evidence_dialog.isVisible():
            self._evidence_dialog.refresh()
            self._evidence_dialog.raise_()
            self._evidence_dialog.activateWindow()
            return
        dlg = EvidenceDialog(self.evidence_store)
        self._evidence_dialog = dlg
        dlg.exec()
        self._evidence_dialog = None
        self._refresh_ui()

    def apply_config(self, cfg) -> None:
        self.cfg = cfg
        self.state_machine.update_config(cfg)
        self.overlay_manager.update_config(cfg, self.config_manager.resolved_memes_dir())
        self.alarm_player.update_settings(cfg.sound_enabled, cfg.sound_volume)
        self.hotkeys.update_config(cfg)
        self.bt_monitor.configure(
            cfg.bluetooth_auto_arm_enabled,
            cfg.bluetooth_target_address,
            cfg.bluetooth_target_name,
            cfg.bluetooth_rssi_threshold,
        )
        if self._tray_action_idle is not None:
            self._tray_action_idle.setChecked(cfg.auto_arm_idle_enabled)
        if self._tray_action_sound is not None:
            self._tray_action_sound.setChecked(cfg.sound_enabled)
        self._refresh_ui()

    def _toggle_idle_auto_arm(self, checked: bool) -> None:
        self.cfg.auto_arm_idle_enabled = checked
        self.config_manager.save(self.cfg)
        self._refresh_ui()

    def _toggle_sound(self, checked: bool) -> None:
        self.cfg.sound_enabled = checked
        self.config_manager.save(self.cfg)
        self.alarm_player.update_settings(checked, self.cfg.sound_volume)
        self._refresh_ui()

    # ---- State Machine Reactions ----

    def _on_state_changed(self, state: TrapState, _reason: str) -> None:
        if state != TrapState.ARMING:
            self.hud_pill.hide()
        if state == TrapState.ARMED:
            self.overlay_manager.show_armed_overlays()
        elif state == TrapState.DISARMED:
            self.overlay_manager.hide_all()
            self.alarm_player.stop_alarm()
            self.webcam.cleanup()
        self._refresh_ui()

    def _on_trap_triggered(self, reason: str) -> None:
        self.hud_pill.hide()
        inc = self.evidence_store.start_incident(reason)
        self._active_incident_id = inc.id

        self.overlay_manager.show_triggered_overlays(reason)
        self.alarm_player.start_alarm()

        if self.cfg.webcam_enabled:
            photo_path = self.evidence_store.allocate_photo_path(inc.id)
            self.webcam.capture_to(photo_path)

    def _on_webcam_photo(self, photo_path: str, image: QImage) -> None:
        if self._active_incident_id is not None:
            self.evidence_store.attach_photo(self._active_incident_id, photo_path)
        if self.state_machine.state == TrapState.TRIGGERED:
            pix = QPixmap.fromImage(image)
            self.overlay_manager.set_intruder_photo(pix, "📸 ĐÃ CHỤP ĐƯỢC MẶT!")

    def _on_webcam_unavailable(self, reason: str) -> None:
        if self.state_machine.state == TrapState.TRIGGERED:
            self.overlay_manager.set_intruder_photo(None, f"🕵️ {reason}")

    def _on_tamper_attempt(self, _count: int, _max_attempts: int, desc: str) -> None:
        if self._active_incident_id is not None:
            self.evidence_store.append_tamper(self._active_incident_id, desc)
        self.overlay_manager.notify_tamper()

    def _on_os_lock_requested(self, reason: str) -> None:
        if self._active_incident_id is not None:
            self.evidence_store.append_tamper(
                self._active_incident_id, f"KÍCH HOẠT KHÓA OS: {reason}"
            )
        hotkey = self.cfg.os_lock_hotkey
        if os_lock_hotkey_conflicts(
            hotkey,
            self.cfg.arm_hotkey,
            self.cfg.secret_disarm_hotkey if self.cfg.secret_disarm_hotkey_enabled else "",
        ):
            hotkey = ""
        if not lock_os_screen(hotkey):
            self.state_machine.allow_os_lock_retry()
        elif self._active_incident_id is not None:
            self.evidence_store.mark_os_locked(self._active_incident_id)

    def _on_disarmed_cleanly(self) -> None:
        self._active_incident_id = None
        self.bt_monitor.notify_disarmed()
        self._idle_armed_cooldown = True
        QTimer.singleShot(15000, self._clear_idle_cooldown)

    def _on_disarmed_after_trigger(self, summary: dict) -> None:
        inc_id = self._active_incident_id
        self._active_incident_id = None
        self.bt_monitor.notify_disarmed()
        self._idle_armed_cooldown = True
        QTimer.singleShot(15000, self._clear_idle_cooldown)
        self._refresh_ui()

        reason = summary.get("reason", "")
        if "Demo" in reason:
            return

        tamper_count = summary.get("tamper_count", 0)
        msg = (
            f"Có kẻ gian vừa đụng vào máy bạn!\n"
            f"• Hành động đầu tiên: {reason}\n"
            f"• Số lần cố bấm phá: {tamper_count}"
        )
        if self.tray is not None:
            self.tray.showMessage(
                "🚨 Bắt quả tang kẻ gian!",
                msg,
                QSystemTrayIcon.MessageIcon.Warning,
                8000,
            )

        # Offer 1-click view evidence dialog
        box = QMessageBox()
        box.setWindowTitle("🚨 Bắt quả tang kẻ gian!")
        box.setIcon(QMessageBox.Icon.Warning)
        box.setText(msg)
        btn_view = box.addButton("📸 Xem ảnh & bằng chứng ngay", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Để sau", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() == btn_view and inc_id:
            self.open_evidence()

    # ---- Idle Auto-Arm ----

    def _clear_idle_cooldown(self) -> None:
        self._idle_armed_cooldown = False

    def _check_idle_auto_arm(self) -> None:
        if not self.cfg.auto_arm_idle_enabled:
            return
        if self._idle_armed_cooldown:
            return
        if self.state_machine.state != TrapState.DISARMED:
            return
        idle = get_system_idle_seconds()
        if idle is not None and idle >= float(self.cfg.auto_arm_idle_sec):
            self.arm(instant=True, source=f"Quên khóa máy ({int(idle)}s rảnh)")

    # ---- Refresh & Shutdown ----

    def _refresh_ui(self) -> None:
        unread = self.evidence_store.unread_count()
        st = self.state_machine.state
        color_map = {
            TrapState.DISARMED: "#22c55e",
            TrapState.ARMING: "#f59e0b",
            TrapState.ARMED: "#6366f1",
            TrapState.TRIGGERED: "#ef4444",
        }
        if self.tray is not None:
            self.tray.setIcon(create_shield_icon(color_map.get(st, "#22c55e")))
            if self._tray_action_evidence is not None:
                self._tray_action_evidence.setText(
                    f"📸 Hồ sơ kẻ gian ({unread} mới)"
                    if unread > 0
                    else "📸 Hồ sơ kẻ gian"
                )
        self.control_window.refresh_status(
            st, self.cfg, unread, self.hotkeys.backend_description
        )

    def shutdown(self) -> None:
        self._idle_timer.stop()
        self.overlay_manager.hide_all()
        self.alarm_player.stop_alarm()
        self.webcam.cleanup()
        self.hotkeys.stop()
        self.bt_monitor.stop()
        self._ipc_server.close()
        QLocalServer.removeServer(get_ipc_socket_name())
        if self.tray is not None:
            self.tray.hide()
        self.qt_app.quit()
