"""Tabbed Settings Dialog for Screen Protect."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import QEvent, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QGuiApplication
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from screen_protect.assets_gen import list_meme_files
from screen_protect.bluetooth_monitor import scan_bluetooth_devices
from screen_protect.config import AppConfig, ConfigManager
from screen_protect.installer import install_system_integration
from screen_protect.platform_ops import (
    get_launcher_command,
    os_lock_hotkey_conflicts,
    parse_os_lock_hotkey,
)
from screen_protect.sound import AlarmPlayer


class SettingsDialog(QDialog):
    """Configuration dialog with Trap/Unlock, Meme/Alert, and Auto-Arm/Anti-Bypass tabs."""

    def __init__(
        self,
        config_manager: ConfigManager,
        alarm_player: AlarmPlayer | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config_manager = config_manager
        self.alarm_player = alarm_player
        self.saved_config: AppConfig | None = None

        self.setWindowTitle("⚙️ Cài đặt Screen Protect")
        self.setMinimumSize(620, 520)

        root = QVBoxLayout(self)
        tabs = QTabWidget(self)
        tabs.addTab(self._build_tab_trap(), "🔐 Bẫy & Mở Khóa")
        tabs.addTab(self._build_tab_meme(), "🎭 Meme & Cảnh Báo")
        tabs.addTab(self._build_tab_auto(), "🛡️ Tự Động & Bảo Vệ")
        root.addWidget(tabs)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("Lưu cài đặt")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Hủy")
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

        self._load_values(self.config_manager.config)

    def _build_tab_trap(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        form.setSpacing(12)

        # Ghost Passcode + show/hide
        pass_row = QHBoxLayout()
        self.ed_passcode = QLineEdit()
        self.ed_passcode.setEchoMode(QLineEdit.EchoMode.Password)
        self.ed_passcode.setPlaceholderText("VD: kame (tối thiểu 2 ký tự)")
        btn_toggle_pw = QPushButton("👁️ Hiện")
        btn_toggle_pw.setCheckable(True)
        btn_toggle_pw.toggled.connect(
            lambda checked: (
                self.ed_passcode.setEchoMode(
                    QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
                ),
                btn_toggle_pw.setText("🙈 Ẩn" if checked else "👁️ Hiện"),
            )
        )
        pass_row.addWidget(self.ed_passcode)
        pass_row.addWidget(btn_toggle_pw)
        form.addRow("Chuỗi phím bí mật (Ghost Passcode):", pass_row)

        self.sp_passcode_timeout = QDoubleSpinBox()
        self.sp_passcode_timeout.setRange(0.5, 10.0)
        self.sp_passcode_timeout.setSingleStep(0.5)
        self.sp_passcode_timeout.setSuffix(" giây")
        form.addRow("Thời gian chờ gõ nốt mật khẩu:", self.sp_passcode_timeout)

        self.chk_disarm_hk = QCheckBox("Bật phím tắt bí mật mở khóa")
        self.ed_disarm_hk = QLineEdit()
        self.ed_disarm_hk.setPlaceholderText("Ctrl+Alt+Shift+U")
        hk_row = QHBoxLayout()
        hk_row.addWidget(self.chk_disarm_hk)
        hk_row.addWidget(self.ed_disarm_hk)
        form.addRow("Phím tắt bí mật tắt bẫy:", hk_row)

        self.ed_arm_hk = QLineEdit()
        self.ed_arm_hk.setPlaceholderText("Ctrl+Alt+Shift+L")
        form.addRow("Phím tắt gài bẫy:", self.ed_arm_hk)

        self.sp_grace = QDoubleSpinBox()
        self.sp_grace.setRange(0.0, 15.0)
        self.sp_grace.setSingleStep(0.5)
        self.sp_grace.setSuffix(" giây")
        form.addRow("Thời gian ân hạn sau khi bấm (để rút tay):", self.sp_grace)

        self.sp_mouse_thresh = QSpinBox()
        self.sp_mouse_thresh.setRange(3, 200)
        self.sp_mouse_thresh.setSuffix(" px")
        form.addRow("Ngưỡng rê chuột kích nổ (chống rung bàn):", self.sp_mouse_thresh)

        # Shortcut helper for Linux Wayland / macOS
        helper_box = QVBoxLayout()
        cmd = get_launcher_command()
        self.lbl_cli_cmd = QLineEdit(cmd)
        self.lbl_cli_cmd.setReadOnly(True)
        btn_row = QHBoxLayout()
        btn_copy = QPushButton("📋 Copy lệnh gài bẫy")
        btn_copy.clicked.connect(self._copy_cli_command)
        btn_desktop = QPushButton("🚀 Tạo Desktop Launcher")
        btn_desktop.clicked.connect(self._create_desktop_launcher)
        btn_row.addWidget(btn_copy)
        btn_row.addWidget(btn_desktop)
        helper_box.addWidget(self.lbl_cli_cmd)
        helper_box.addLayout(btn_row)
        form.addRow("Lệnh gắn Custom Shortcut (Wayland/OS):", helper_box)

        return w

    def _build_tab_meme(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        form.setSpacing(12)

        self.ed_title = QLineEdit()
        form.addRow("Dòng chữ chính:", self.ed_title)

        self.ed_subtitle = QLineEdit()
        form.addRow("Dòng phụ:", self.ed_subtitle)

        meme_row = QHBoxLayout()
        self.ed_memes_dir = QLineEdit()
        btn_browse = QPushButton("Chọn thư mục...")
        btn_browse.clicked.connect(self._browse_memes_dir)
        btn_open = QPushButton("Mở thư mục")
        btn_open.clicked.connect(self._open_memes_dir)
        meme_row.addWidget(self.ed_memes_dir)
        meme_row.addWidget(btn_browse)
        meme_row.addWidget(btn_open)
        form.addRow("Thư mục ảnh/GIF Meme:", meme_row)

        self.lbl_meme_count = QLabel("")
        form.addRow("", self.lbl_meme_count)

        self.chk_sound = QCheckBox("Phát còi báo động khi dính bẫy")
        form.addRow("Âm thanh:", self.chk_sound)

        vol_row = QHBoxLayout()
        self.sl_volume = QSlider(Qt.Orientation.Horizontal)
        self.sl_volume.setRange(0, 100)
        self.lbl_vol = QLabel("75%")
        self.sl_volume.valueChanged.connect(lambda v: self.lbl_vol.setText(f"{v}%"))
        btn_test_sound = QPushButton("🔊 Nghe thử")
        btn_test_sound.clicked.connect(self._test_sound)
        vol_row.addWidget(self.sl_volume)
        vol_row.addWidget(self.lbl_vol)
        vol_row.addWidget(btn_test_sound)
        form.addRow("Âm lượng còi:", vol_row)

        self.chk_webcam = QCheckBox("Chụp ảnh mặt thủ phạm bằng Webcam khi nổ bẫy")
        form.addRow("Webcam:", self.chk_webcam)

        return w

    def _build_tab_auto(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        form.setSpacing(12)

        self.chk_idle = QCheckBox("Tự động gài bẫy khi quên khóa máy (không đụng phím/chuột)")
        form.addRow("Chống quên (Idle):", self.chk_idle)

        self.sp_idle_sec = QSpinBox()
        self.sp_idle_sec.setRange(10, 3600)
        self.sp_idle_sec.setSuffix(" giây")
        form.addRow("Tự gài sau khi rảnh:", self.sp_idle_sec)

        self.chk_bt = QCheckBox("Tự động gài bẫy khi điện thoại/tai nghe Bluetooth đi xa")
        form.addRow("Bluetooth Proximity:", self.chk_bt)

        bt_row = QHBoxLayout()
        self.cb_bt_device = QComboBox()
        self.cb_bt_device.setEditable(True)
        btn_scan_bt = QPushButton("📡 Quét thiết bị")
        btn_scan_bt.clicked.connect(self._scan_bt)
        bt_row.addWidget(self.cb_bt_device)
        bt_row.addWidget(btn_scan_bt)
        form.addRow("Thiết bị Bluetooth theo dõi:", bt_row)

        self.sp_bt_rssi = QSpinBox()
        self.sp_bt_rssi.setRange(-100, -30)
        self.sp_bt_rssi.setSuffix(" dBm")
        form.addRow("Ngưỡng sóng yếu (RSSI <):", self.sp_bt_rssi)

        self.chk_lock_tamper = QCheckBox("Tự khóa màn hình thật của OS nếu cố bấm phá bẫy")
        form.addRow("Chốt chặn chống phá:", self.chk_lock_tamper)

        self.sp_max_tamper = QSpinBox()
        self.sp_max_tamper.setRange(1, 30)
        self.sp_max_tamper.setSuffix(" lần bấm sai")
        form.addRow("Khóa OS sau:", self.sp_max_tamper)

        self.chk_lock_focus = QCheckBox(
            "Khóa OS nếu tiếp tục chuyển ứng dụng sau cảnh báo"
        )
        form.addRow("Chống Alt+Tab:", self.chk_lock_focus)

        self.ed_os_lock_hotkey = QLineEdit()
        self.ed_os_lock_hotkey.setPlaceholderText("Command+Ctrl+Q, Win+L hoặc Super+L")
        self.ed_os_lock_hotkey.setToolTip(
            "Khóa hệ điều hành nếu bấm sai phím hoặc click sau cảnh báo."
            " Để trống để dùng ngưỡng khóa ở trên."
        )
        self.btn_record_os_lock_hotkey = QPushButton("Ghi phím")
        self.btn_record_os_lock_hotkey.clicked.connect(self._start_os_lock_recording)
        self._recording_os_lock_hotkey = False
        self.ed_os_lock_hotkey.installEventFilter(self)

        lock_hotkey_row = QHBoxLayout()
        lock_hotkey_row.addWidget(self.ed_os_lock_hotkey, 1)
        lock_hotkey_row.addWidget(self.btn_record_os_lock_hotkey)
        default_hotkey = {"darwin": "Command+Ctrl+Q", "win32": "Win+L"}.get(sys.platform)
        if default_hotkey:
            self.btn_default_os_lock_hotkey = QPushButton("Dùng phím mặc định")
            self.btn_default_os_lock_hotkey.clicked.connect(
                lambda: self.ed_os_lock_hotkey.setText(default_hotkey)
            )
            lock_hotkey_row.addWidget(self.btn_default_os_lock_hotkey)
        form.addRow("Phím tắt khóa OS:", lock_hotkey_row)

        return w

    def _start_os_lock_recording(self) -> None:
        self.ed_os_lock_hotkey.setFocus()
        self._recording_os_lock_hotkey = True
        self.btn_record_os_lock_hotkey.setText("Bấm tổ hợp phím…")
        self.ed_os_lock_hotkey.selectAll()

    def _stop_os_lock_recording(self) -> None:
        self._recording_os_lock_hotkey = False
        self.btn_record_os_lock_hotkey.setText("Ghi phím")

    def eventFilter(self, watched, event) -> bool:
        if watched is not self.ed_os_lock_hotkey or not self._recording_os_lock_hotkey:
            return super().eventFilter(watched, event)
        if event.type() == QEvent.Type.FocusOut:
            self._stop_os_lock_recording()
        elif event.type() == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        elif event.type() == QEvent.Type.KeyPress:
            self._capture_os_lock_hotkey(event.key(), event.modifiers())
            return True
        return super().eventFilter(watched, event)

    def _capture_os_lock_hotkey(self, key: int, modifiers: Qt.KeyboardModifier) -> None:
        if key == Qt.Key.Key_Escape:
            self._stop_os_lock_recording()
            return
        if not (Qt.Key.Key_A <= key <= Qt.Key.Key_Z or Qt.Key.Key_0 <= key <= Qt.Key.Key_9):
            return

        mod = Qt.KeyboardModifier
        if sys.platform == "darwin":
            # Qt maps the physical Command and Control keys to Ctrl and Meta on macOS.
            names = ((mod.ControlModifier, "Command"), (mod.MetaModifier, "Ctrl"))
        else:
            meta = "Win" if sys.platform == "win32" else "Super"
            names = ((mod.ControlModifier, "Ctrl"), (mod.MetaModifier, meta))
        names += ((mod.AltModifier, "Alt"), (mod.ShiftModifier, "Shift"))
        parts = [name for flag, name in names if modifiers & flag]
        if parts:
            self.ed_os_lock_hotkey.setText("+".join([*parts, chr(key)]))
            self._stop_os_lock_recording()

    def _load_values(self, cfg: AppConfig) -> None:
        self.ed_passcode.setText(cfg.ghost_passcode)
        self.sp_passcode_timeout.setValue(cfg.passcode_timeout_sec)
        self.chk_disarm_hk.setChecked(cfg.secret_disarm_hotkey_enabled)
        self.ed_disarm_hk.setText(cfg.secret_disarm_hotkey)
        self.ed_arm_hk.setText(cfg.arm_hotkey)
        self.sp_grace.setValue(cfg.grace_period_sec)
        self.sp_mouse_thresh.setValue(cfg.mouse_threshold_px)

        self.ed_title.setText(cfg.warning_title)
        self.ed_subtitle.setText(cfg.warning_subtitle)
        memes_path = (
            Path(cfg.memes_dir).expanduser()
            if cfg.memes_dir.strip()
            else self.config_manager.resolved_memes_dir()
        )
        self.ed_memes_dir.setText(str(memes_path))
        self._refresh_meme_count()
        self.chk_sound.setChecked(cfg.sound_enabled)
        self.sl_volume.setValue(int(cfg.sound_volume * 100))
        self.chk_webcam.setChecked(cfg.webcam_enabled)

        self.chk_idle.setChecked(cfg.auto_arm_idle_enabled)
        self.sp_idle_sec.setValue(cfg.auto_arm_idle_sec)
        self.chk_bt.setChecked(cfg.bluetooth_auto_arm_enabled)
        if cfg.bluetooth_target_address:
            label = f"{cfg.bluetooth_target_name or 'Device'} [{cfg.bluetooth_target_address}]"
            self.cb_bt_device.addItem(label, (cfg.bluetooth_target_address, cfg.bluetooth_target_name))
        self.sp_bt_rssi.setValue(cfg.bluetooth_rssi_threshold)
        self.chk_lock_tamper.setChecked(cfg.lock_os_on_tamper)
        self.sp_max_tamper.setValue(cfg.max_tamper_attempts)
        self.chk_lock_focus.setChecked(cfg.lock_os_on_focus_loss)
        self.ed_os_lock_hotkey.setText(cfg.os_lock_hotkey)

    def _refresh_meme_count(self) -> None:
        p = Path(self.ed_memes_dir.text().strip()).expanduser()
        count = len(list_meme_files(p))
        self.lbl_meme_count.setText(f"Hiện có {count} ảnh/GIF meme sẵn sàng xoay vòng.")

    def _browse_memes_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Chọn thư mục chứa ảnh Meme", self.ed_memes_dir.text()
        )
        if chosen:
            self.ed_memes_dir.setText(chosen)
            self._refresh_meme_count()

    def _open_memes_dir(self) -> None:
        p = Path(self.ed_memes_dir.text().strip()).expanduser()
        p.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(p)))

    def _test_sound(self) -> None:
        if self.alarm_player is not None:
            self.alarm_player.update_settings(True, self.sl_volume.value() / 100.0)
            self.alarm_player.start_alarm(ignore_enabled=True)

    def _copy_cli_command(self) -> None:
        cb = QGuiApplication.clipboard()
        if cb is not None:
            cb.setText(self.lbl_cli_cmd.text())
        QMessageBox.information(
            self,
            "Đã copy lệnh",
            "Đã copy lệnh vào Clipboard!\n"
            "Trên Linux Wayland (KDE/GNOME) hoặc macOS, bạn có thể dán lệnh này vào Custom Shortcut của hệ thống.",
        )

    def _create_desktop_launcher(self) -> None:
        info = install_system_integration(start_daemon=False)
        self.lbl_cli_cmd.setText(get_launcher_command())
        dest = info.get("desktop_path") or info.get("autostart_path") or info.get("bin_path")
        QMessageBox.information(
            self,
            "Đã cài đặt lên hệ thống",
            f"Đã cài đặt thành công:\n• Lệnh CLI: {info.get('bin_path')}\n• Launcher/Autostart: {dest}\n\nBạn có thể tìm 'Screen Protect' trong Menu ứng dụng.",
        )

    def _scan_bt(self) -> None:
        devices = scan_bluetooth_devices()
        self.cb_bt_device.clear()
        if not devices:
            QMessageBox.information(
                self,
                "Quét Bluetooth",
                "Không tìm thấy thiết bị Bluetooth nào đã ghép đôi hoặc hệ thống không hỗ trợ quét trực tiếp.",
            )
            return
        for dev in devices:
            status = "Đã kết nối" if dev["connected"] else "Ngắt kết nối"
            rssi = f", {dev['rssi']} dBm" if dev.get("rssi") is not None else ""
            label = f"{dev['name']} [{dev['address']}] ({status}{rssi})"
            self.cb_bt_device.addItem(label, (dev["address"], dev["name"]))

    def _on_save(self) -> None:
        passcode = self.ed_passcode.text().strip()
        if len(passcode) < 2:
            QMessageBox.warning(
                self,
                "Mật khẩu quá ngắn",
                "Chuỗi phím bí mật (Ghost Passcode) phải có ít nhất 2 ký tự!",
            )
            return

        os_lock_hotkey = self.ed_os_lock_hotkey.text().strip()
        if os_lock_hotkey and parse_os_lock_hotkey(os_lock_hotkey) is None:
            QMessageBox.warning(
                self,
                "Phím tắt khóa OS không hợp lệ",
                "Nhập tổ hợp gồm Ctrl, Alt, Shift hoặc Command/Win/Super và một chữ hoặc số."
                " Ví dụ Command+Ctrl+Q.",
            )
            return

        if os_lock_hotkey_conflicts(
            os_lock_hotkey,
            self.ed_arm_hk.text(),
            self.ed_disarm_hk.text() if self.chk_disarm_hk.isChecked() else "",
        ):
            QMessageBox.warning(
                self,
                "Phím tắt khóa OS bị trùng",
                "Chọn tổ hợp khác với phím tắt bật hoặc mở bẫy.",
            )
            return

        bt_addr = ""
        bt_name = ""
        idx = self.cb_bt_device.currentIndex()
        data = self.cb_bt_device.itemData(idx) if idx >= 0 else None
        if isinstance(data, tuple) and len(data) == 2:
            bt_addr, bt_name = data
        else:
            raw_txt = self.cb_bt_device.currentText().strip()
            if "[" in raw_txt and "]" in raw_txt:
                bt_name = raw_txt.split("[", 1)[0].strip()
                bt_addr = raw_txt.split("[", 1)[1].split("]", 1)[0].strip()
            else:
                bt_addr = raw_txt
                bt_name = raw_txt

        new_cfg = replace(
            self.config_manager.config,
            arm_hotkey=self.ed_arm_hk.text().strip(),
            secret_disarm_hotkey=self.ed_disarm_hk.text().strip(),
            secret_disarm_hotkey_enabled=self.chk_disarm_hk.isChecked(),
            ghost_passcode=passcode,
            passcode_timeout_sec=self.sp_passcode_timeout.value(),
            grace_period_sec=self.sp_grace.value(),
            mouse_threshold_px=self.sp_mouse_thresh.value(),
            warning_title=self.ed_title.text().strip(),
            warning_subtitle=self.ed_subtitle.text().strip(),
            memes_dir=self.ed_memes_dir.text().strip(),
            sound_enabled=self.chk_sound.isChecked(),
            sound_volume=self.sl_volume.value() / 100.0,
            webcam_enabled=self.chk_webcam.isChecked(),
            auto_arm_idle_enabled=self.chk_idle.isChecked(),
            auto_arm_idle_sec=self.sp_idle_sec.value(),
            bluetooth_auto_arm_enabled=self.chk_bt.isChecked(),
            bluetooth_target_address=bt_addr,
            bluetooth_target_name=bt_name,
            bluetooth_rssi_threshold=self.sp_bt_rssi.value(),
            lock_os_on_tamper=self.chk_lock_tamper.isChecked(),
            max_tamper_attempts=self.sp_max_tamper.value(),
            lock_os_on_focus_loss=self.chk_lock_focus.isChecked(),
            os_lock_hotkey=os_lock_hotkey,
        )
        self.saved_config = self.config_manager.save(new_cfg)
        self.accept()
