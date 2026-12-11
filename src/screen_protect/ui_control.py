"""Control Center dashboard and Grace Period floating HUD pill."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from screen_protect.assets_gen import create_shield_icon
from screen_protect.config import AppConfig
from screen_protect.state_machine import TrapState


class GraceHudPill(QWidget):
    """Small floating corner countdown pill during ARMING grace period."""

    cancel_clicked = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        self.frame = QFrame(self)
        self.frame.setStyleSheet(
            "QFrame { background-color: rgba(15, 23, 42, 235); "
            "border: 2px solid #f59e0b; border-radius: 14px; color: #f8fafc; }"
        )
        inner = QHBoxLayout(self.frame)
        inner.setContentsMargins(14, 8, 14, 8)
        self.lbl = QLabel("🛡️ Gài bẫy sau 2.0s... (Esc để hủy)")
        f = QFont("Sans Serif", 11)
        f.setBold(True)
        self.lbl.setFont(f)
        btn_cancel = QPushButton("Hủy")
        btn_cancel.setStyleSheet(
            "QPushButton { background: #334155; color: #fff; border-radius: 6px; padding: 4px 10px; }"
            "QPushButton:hover { background: #ef4444; }"
        )
        btn_cancel.clicked.connect(self.cancel_clicked.emit)
        inner.addWidget(self.lbl)
        inner.addWidget(btn_cancel)
        layout.addWidget(self.frame)

    def show_countdown(self, remaining_sec: float) -> None:
        self.lbl.setText(f"🛡️ Gài bẫy sau {remaining_sec:.1f}s... (Rút tay khỏi phím/chuột)")
        self.adjustSize()
        screen = self.screen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(geo.right() - self.width() - 24, geo.top() + 24)
        self.show()
        self.raise_()


class ControlWindow(QMainWindow):
    """Companion dashboard window for one-click arming, demo testing, and settings."""

    arm_requested = pyqtSignal()
    demo_requested = pyqtSignal()
    evidence_requested = pyqtSignal()
    settings_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("🛡️ Screen Protect — Bẫy Đồng Nghiệp")
        self.setWindowIcon(create_shield_icon("#22c55e"))
        self.setMinimumSize(460, 390)

        central = QWidget(self)
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(14)
        layout.setContentsMargins(22, 22, 22, 22)

        title = QLabel("🛡️ Screen Protect")
        tf = QFont("Sans Serif", 20)
        tf.setBold(True)
        title.setFont(tf)
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        self.lbl_status = QLabel("Trạng thái: Sẵn sàng bảo vệ")
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status.setStyleSheet(
            "padding: 10px; border-radius: 10px; background: #1e293b; color: #86efac; font-weight: bold;"
        )
        layout.addWidget(self.lbl_status)

        self.lbl_info = QLabel("")
        self.lbl_info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setStyleSheet("color: #64748b;")
        layout.addWidget(self.lbl_info)

        btn_arm = QPushButton("🛡️ GÀI BẪY NGAY (ĐI VỆ SINH)")
        btn_arm.setMinimumHeight(50)
        btn_arm.setStyleSheet(
            "QPushButton { background-color: #4f46e5; color: white; font-size: 14px; font-weight: bold; border-radius: 10px; }"
            "QPushButton:hover { background-color: #4338ca; }"
        )
        btn_arm.clicked.connect(self.arm_requested.emit)
        layout.addWidget(btn_arm)

        row_mid = QHBoxLayout()
        btn_demo = QPushButton("🎭 Xem thử Meme (Demo)")
        btn_demo.setMinimumHeight(40)
        btn_demo.clicked.connect(self.demo_requested.emit)

        self.btn_evidence = QPushButton("📸 Hồ sơ kẻ gian")
        self.btn_evidence.setMinimumHeight(40)
        self.btn_evidence.clicked.connect(self.evidence_requested.emit)
        row_mid.addWidget(btn_demo)
        row_mid.addWidget(self.btn_evidence)
        layout.addLayout(row_mid)

        row_bot = QHBoxLayout()
        btn_settings = QPushButton("⚙️ Cài đặt")
        btn_settings.setMinimumHeight(38)
        btn_settings.clicked.connect(self.settings_requested.emit)

        btn_quit = QPushButton("🚪 Thoát hẳn")
        btn_quit.setMinimumHeight(38)
        btn_quit.clicked.connect(self.quit_requested.emit)
        row_bot.addWidget(btn_settings)
        row_bot.addWidget(btn_quit)
        layout.addLayout(row_bot)

    def refresh_status(
        self,
        state: TrapState,
        cfg: AppConfig,
        unread_count: int,
        hotkey_backend: str,
    ) -> None:
        state_map = {
            TrapState.DISARMED: ("🟢 Sẵn sàng (Chưa gài bẫy)", "#86efac"),
            TrapState.ARMING: ("🟡 Đang đếm ngược gài bẫy...", "#fde047"),
            TrapState.ARMED: ("🟣 ĐANG GÀI BẪY NGẦM!", "#c4b5fd"),
            TrapState.TRIGGERED: ("🔴 ĐÃ KÍCH NỔ BẪY!", "#fca5a5"),
        }
        text, color = state_map.get(state, ("Sẵn sàng", "#86efac"))
        self.lbl_status.setText(f"Trạng thái: {text}")
        self.lbl_status.setStyleSheet(
            f"padding: 10px; border-radius: 10px; background: #1e293b; color: {color}; font-weight: bold;"
        )

        idle_txt = f"Bật ({cfg.auto_arm_idle_sec}s)" if cfg.auto_arm_idle_enabled else "Tắt"
        bt_txt = (
            f"Bật ({cfg.bluetooth_target_name or cfg.bluetooth_target_address})"
            if cfg.bluetooth_auto_arm_enabled and cfg.bluetooth_target_address
            else "Tắt"
        )
        self.lbl_info.setText(
            f"Mã bí mật mở khóa: '{cfg.ghost_passcode}' • Phím tắt bí mật: {cfg.secret_disarm_hotkey}\n"
            f"Tự gài khi rảnh: {idle_txt} • Bluetooth: {bt_txt}\n"
            f"Global Hotkey Backend: {hotkey_backend}"
        )
        self.btn_evidence.setText(
            f"📸 Hồ sơ kẻ gian ({unread_count} mới)" if unread_count > 0 else "📸 Hồ sơ kẻ gian"
        )

    def closeEvent(self, event) -> None:
        # Closing dashboard hides to system tray if tray is available
        event.ignore()
        self.hide()
