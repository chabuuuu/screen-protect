"""Multi-monitor translucent honeypot overlay and animated meme trigger screen."""

from __future__ import annotations

import math
import random
import sys
import time
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import (
    QBuffer,
    QByteArray,
    QEvent,
    QIODevice,
    QObject,
    QPointF,
    QRectF,
    Qt,
    QTimer,
)
from PyQt6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QMovie,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QScreen,
    QWheelEvent,
)
from PyQt6.QtWidgets import QApplication, QWidget

from screen_protect.assets_gen import list_meme_files
from screen_protect.config import AppConfig
from screen_protect.state_machine import TrapState, TrapStateMachine


class OverlayWindow(QWidget):
    """Fullscreen per-monitor overlay: stealth glass when ARMED, meme wall when TRIGGERED."""

    def __init__(
        self,
        screen: QScreen,
        manager: "OverlayManager",
        is_primary: bool = False,
    ) -> None:
        super().__init__(None)
        self.target_screen = screen
        self.manager = manager
        self.is_primary = is_primary
        self._allow_close = False

        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setWindowTitle("Screen Protect Overlay")

        # Stealth tracking state
        self._armed_at = 0.0
        self._anchor_pos: QPointF | None = None

        # Triggered visual state
        self._meme_pixmap: QPixmap | None = None
        self._meme_movie: QMovie | None = None
        self._meme_buffer: QBuffer | None = None
        self._meme_bytes: QByteArray | None = None
        self._intruder_pixmap: QPixmap | None = None
        self._webcam_status_text = "📸 ĐANG CHỤP ẢNH THỦ PHẠM..."
        self._trigger_reason = ""
        self._trigger_timestamp = ""
        self._shake_until = 0.0
        self._anim_tick = 0

        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(33)
        self._anim_timer.timeout.connect(self._on_anim_tick)

    def bind_to_screen(self) -> None:
        geom = self.target_screen.geometry()
        self.setGeometry(geom)
        if self.windowHandle() is not None:
            self.windowHandle().setScreen(self.target_screen)

    def _show_over_screen(self) -> None:
        if sys.platform == "darwin":
            # Native fullscreen moves the overlay into an empty Space on macOS.
            self.show()
        else:
            self.showFullScreen()

    def show_armed(self) -> None:
        self._stop_media()
        self._allow_close = False
        self._armed_at = time.monotonic()
        self._anchor_pos = None
        self._intruder_pixmap = None
        self._anim_timer.stop()
        self.bind_to_screen()
        self._show_over_screen()
        self.raise_()
        if self.is_primary:
            self.activateWindow()
            self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
        self.update()

    def show_triggered(
        self,
        meme_path: Path | None,
        reason: str,
        timestamp_str: str,
        webcam_enabled: bool,
    ) -> None:
        self._allow_close = False
        self._trigger_reason = reason
        self._trigger_timestamp = timestamp_str
        self._intruder_pixmap = None
        self._webcam_status_text = (
            "📸 ĐANG CHỤP ẢNH THỦ PHẠM..."
            if webcam_enabled
            else "🕵️ ĐÃ GHI NHẬN HÀNH VI XÂM NHẬP"
        )
        self._load_meme(meme_path)
        self._shake_until = time.monotonic() + 1.0
        self.bind_to_screen()
        if not self.isVisible():
            self._show_over_screen()
        self.raise_()
        if self.is_primary:
            self.activateWindow()
            self.setFocus(Qt.FocusReason.ActiveWindowFocusReason)
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def trigger_tamper_shake(self) -> None:
        self._shake_until = time.monotonic() + 0.45
        self.update()

    def set_intruder_pixmap(self, pixmap: QPixmap | None, status_text: str = "") -> None:
        self._intruder_pixmap = pixmap
        if status_text:
            self._webcam_status_text = status_text
        self.update()

    def close_safely(self) -> None:
        self._allow_close = True
        self._anim_timer.stop()
        self._stop_media()
        self.hide()
        self.close()

    def _stop_media(self) -> None:
        if self._meme_movie is not None:
            try:
                self._meme_movie.stop()
                self._meme_movie.setDevice(None)
                self._meme_movie.deleteLater()
            except Exception:
                pass
            self._meme_movie = None
        if self._meme_buffer is not None:
            try:
                self._meme_buffer.close()
                self._meme_buffer.deleteLater()
            except Exception:
                pass
            self._meme_buffer = None
        self._meme_bytes = None
        self._meme_pixmap = None

    def _load_meme(self, meme_path: Path | None) -> None:
        self._stop_media()
        if meme_path is None or not meme_path.exists():
            return
        if meme_path.suffix.lower() == ".gif":
            # Load via in-memory QBuffer so QMovie never holds an OS file lock (Windows)
            raw = QByteArray(meme_path.read_bytes())
            buf = QBuffer(self)
            buf.setData(raw)
            buf.open(QIODevice.OpenModeFlag.ReadOnly)
            movie = QMovie(buf, b"gif", self)
            movie.frameChanged.connect(self.update)
            movie.start()
            self._meme_bytes = raw
            self._meme_buffer = buf
            self._meme_movie = movie
        else:
            pix = QPixmap(str(meme_path))
            if not pix.isNull():
                self._meme_pixmap = pix

    def _on_anim_tick(self) -> None:
        self._anim_tick += 1
        self.update()

    # ---- Qt Event Interception ----

    def closeEvent(self, event) -> None:
        if self._allow_close:
            event.accept()
            return
        event.ignore()
        self.manager.state_machine.handle_close_attempt()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        event.accept()
        if event.isAutoRepeat():
            return
        self.manager.state_machine.handle_key_press(
            int(event.key()),
            event.modifiers(),
            event.text(),
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        event.accept()
        btn = event.button()
        if btn == Qt.MouseButton.LeftButton:
            name = "chuột trái"
        elif btn == Qt.MouseButton.RightButton:
            name = "chuột phải"
        elif btn == Qt.MouseButton.MiddleButton:
            name = "chuột giữa"
        else:
            name = "chuột"
        self.manager.state_machine.handle_mouse_click(name)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        event.accept()
        if self.manager.state_machine.state != TrapState.ARMED:
            return
        # Ignore synthetic initial pointer-enter move events during first 150ms
        if time.monotonic() - self._armed_at < 0.15:
            return
        pos = event.position()
        if self._anchor_pos is None:
            self._anchor_pos = pos
            return
        dx = pos.x() - self._anchor_pos.x()
        dy = pos.y() - self._anchor_pos.y()
        dist = math.hypot(dx, dy)
        self.manager.state_machine.handle_mouse_delta(dist)

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.accept()
        self.manager.state_machine.handle_wheel()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowDeactivate:
            self.manager.schedule_focus_check()
        elif event.type() == QEvent.Type.WindowActivate:
            self.manager.reset_focus_loss()
        super().changeEvent(event)

    # ---- Painting ----

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        state = self.manager.state_machine.state
        if state == TrapState.ARMED:
            # Never alpha=0 (macOS/Windows treat alpha=0 as click-through!)
            alpha = 14 if sys.platform == "darwin" else 3
            p.fillRect(self.rect(), QColor(0, 0, 0, alpha))
            p.end()
            return

        if state == TrapState.TRIGGERED:
            self._paint_triggered(p)
        p.end()

    def _paint_triggered(self, p: QPainter) -> None:
        w = float(self.width())
        h = float(self.height())
        cfg = self.manager.config

        # Screen shake offset
        now = time.monotonic()
        if now < self._shake_until:
            ox = random.randint(-7, 7)
            oy = random.randint(-7, 7)
            p.translate(ox, oy)

        # Dark forensic background
        bg = QLinearGradient(0, 0, w, h)
        bg.setColorAt(0.0, QColor("#090b12"))
        bg.setColorAt(0.5, QColor("#11131f"))
        bg.setColorAt(1.0, QColor("#090b12"))
        p.fillRect(QRectF(-20, -20, w + 40, h + 40), bg)

        # Flashing red/blue siren border
        siren_red = (self._anim_tick // 5) % 2 == 0
        siren_color = QColor("#ef4444") if siren_red else QColor("#3b82f6")
        alt_color = QColor("#3b82f6") if siren_red else QColor("#ef4444")

        # Top/Bottom glowing siren bars
        p.fillRect(QRectF(0, 0, w * 0.5, 10), siren_color)
        p.fillRect(QRectF(w * 0.5, 0, w * 0.5, 10), alt_color)
        p.fillRect(QRectF(0, h - 10, w * 0.5, 10), alt_color)
        p.fillRect(QRectF(w * 0.5, h - 10, w * 0.5, 10), siren_color)

        p.setPen(QPen(siren_color, 6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRect(QRectF(6, 6, w - 12, h - 12))

        # Headline with neon glitch shadow
        title_size = max(26, min(58, int(h * 0.062)))
        title_font = QFont("Sans Serif", title_size)
        title_font.setBold(True)
        p.setFont(title_font)

        title_rect = QRectF(36, max(20.0, h * 0.03), w - 72, title_size * 1.65)
        p.setPen(QColor("#ef4444"))
        p.drawText(title_rect.translated(-3, 2), Qt.AlignmentFlag.AlignCenter, cfg.warning_title)
        p.setPen(QColor("#38bdf8"))
        p.drawText(title_rect.translated(3, -2), Qt.AlignmentFlag.AlignCenter, cfg.warning_title)
        p.setPen(QColor("#ffffff"))
        p.drawText(title_rect, Qt.AlignmentFlag.AlignCenter, cfg.warning_title)

        # Subtitle
        sub_y = title_rect.bottom() + 4
        sub_font = QFont("Sans Serif", max(13, int(h * 0.022)))
        p.setFont(sub_font)
        p.setPen(QColor("#fde047"))
        sub_rect = QRectF(40, sub_y, w - 80, 42)
        p.drawText(sub_rect, Qt.AlignmentFlag.AlignCenter, cfg.warning_subtitle)

        # Main split area: Meme card (left) + Forensic/Webcam card (right)
        content_top = sub_rect.bottom() + 18
        bottom_bar_h = 68.0
        content_h = max(220.0, h - content_top - bottom_bar_h - 22)
        margin_x = max(32.0, w * 0.04)
        gap = 28.0
        total_w = w - 2 * margin_x

        if total_w >= 860:
            meme_w = total_w * 0.58 - gap * 0.5
            cam_w = total_w * 0.42 - gap * 0.5
            meme_rect = QRectF(margin_x, content_top, meme_w, content_h)
            cam_rect = QRectF(margin_x + meme_w + gap, content_top, cam_w, content_h)
        else:
            meme_w = total_w
            meme_h = content_h * 0.58
            cam_h = content_h * 0.38
            meme_rect = QRectF(margin_x, content_top, meme_w, meme_h)
            cam_rect = QRectF(margin_x, content_top + meme_h + 16, meme_w, cam_h)

        self._paint_meme_card(p, meme_rect)
        self._paint_webcam_card(p, cam_rect, siren_red)

        # Bottom anti-tamper warning bar
        sm = self.manager.state_machine
        remaining = max(0, cfg.max_tamper_attempts - sm.tamper_count)
        if cfg.lock_os_on_tamper:
            footer_text = (
                f"🔒 Phát hiện: {self._trigger_reason} • "
                f"Cố bấm thêm {remaining} lần nữa máy sẽ KHÓA CỨNG HỆ ĐIỀU HÀNH!"
            )
        else:
            footer_text = f"🔒 Phát hiện: {self._trigger_reason} lúc {self._trigger_timestamp}"

        bar_rect = QRectF(margin_x, h - bottom_bar_h - 10, total_w, 48)
        p.setBrush(QColor(220, 38, 38, 55))
        p.setPen(QPen(QColor("#ef4444"), 2))
        p.drawRoundedRect(bar_rect, 12, 12)

        foot_font = QFont("Sans Serif", max(11, int(h * 0.019)))
        foot_font.setBold(True)
        p.setFont(foot_font)
        p.setPen(QColor("#fecaca"))
        p.drawText(bar_rect, Qt.AlignmentFlag.AlignCenter, footer_text)

    def _paint_meme_card(self, p: QPainter, rect: QRectF) -> None:
        p.setBrush(QColor("#161b26"))
        p.setPen(QPen(QColor("#334155"), 2))
        p.drawRoundedRect(rect, 18, 18)

        inner = rect.adjusted(14, 14, -14, -14)
        pix: QPixmap | None = None
        if self._meme_movie is not None:
            pix = self._meme_movie.currentPixmap()
        elif self._meme_pixmap is not None:
            pix = self._meme_pixmap

        if pix is not None and not pix.isNull():
            scaled = pix.scaled(
                int(inner.width()),
                int(inner.height()),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            px = inner.x() + (inner.width() - scaled.width()) / 2
            py = inner.y() + (inner.height() - scaled.height()) / 2
            p.drawPixmap(int(px), int(py), scaled)
        else:
            f = QFont("Sans Serif", 24)
            f.setBold(True)
            p.setFont(f)
            p.setPen(QColor("#fde047"))
            p.drawText(
                inner,
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                "🚨 ĐỪNG ĐỤNG VÀO MÁY NGƯỜI KHÁC! 🚨",
            )

    def _paint_webcam_card(self, p: QPainter, rect: QRectF, siren_red: bool) -> None:
        p.setBrush(QColor("#141824"))
        p.setPen(QPen(QColor("#ef4444" if siren_red else "#475569"), 2))
        p.drawRoundedRect(rect, 18, 18)

        # Header pill
        header_rect = QRectF(rect.x() + 18, rect.y() + 14, rect.width() - 36, 36)
        p.setBrush(QColor("#dc2626" if siren_red else "#991b1b"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawRoundedRect(header_rect, 8, 8)

        hf = QFont("Sans Serif", 13)
        hf.setBold(True)
        p.setFont(hf)
        p.setPen(QColor("#ffffff"))
        p.drawText(
            header_rect,
            Qt.AlignmentFlag.AlignCenter,
            "● REC • CAUGHT IN 4K (BẮT QUẢ TANG)",
        )

        # Photo area
        info_h = 84.0
        photo_rect = QRectF(
            rect.x() + 18,
            header_rect.bottom() + 12,
            rect.width() - 36,
            max(80.0, rect.height() - 18 - 36 - 24 - info_h),
        )

        if self._intruder_pixmap is not None and not self._intruder_pixmap.isNull():
            scaled = self._intruder_pixmap.scaled(
                int(photo_rect.width()),
                int(photo_rect.height()),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            px = photo_rect.x() + (photo_rect.width() - scaled.width()) / 2
            py = photo_rect.y() + (photo_rect.height() - scaled.height()) / 2
            p.drawPixmap(int(px), int(py), scaled)
            p.setPen(QPen(QColor("#22c55e"), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(QRectF(px, py, scaled.width(), scaled.height()))
        else:
            p.setBrush(QColor("#0b0f19"))
            p.setPen(QPen(QColor("#334155"), 1))
            p.drawRoundedRect(photo_rect, 12, 12)
            pf = QFont("Sans Serif", 15)
            pf.setBold(True)
            p.setFont(pf)
            p.setPen(QColor("#94a3b8"))
            p.drawText(
                photo_rect.adjusted(16, 16, -16, -16),
                Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                self._webcam_status_text,
            )

        # Forensic details below photo
        detail_rect = QRectF(
            rect.x() + 20,
            rect.bottom() - info_h - 8,
            rect.width() - 40,
            info_h,
        )
        df = QFont("Sans Serif", 12)
        p.setFont(df)
        p.setPen(QColor("#e2e8f0"))
        details = (
            f"⏱️ Thời gian: {self._trigger_timestamp}\n"
            f"⚡ Hành động: {self._trigger_reason}\n"
            f"🚨 Số lần cố phá: {self.manager.state_machine.tamper_count}"
        )
        p.drawText(
            detail_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            details,
        )


class OverlayManager(QObject):
    """Coordinates one OverlayWindow per connected monitor."""

    def __init__(
        self,
        state_machine: TrapStateMachine,
        config: AppConfig,
        memes_dir: Path,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.state_machine = state_machine
        self.config = config
        self.memes_dir = Path(memes_dir)
        self.windows: list[OverlayWindow] = []
        self._current_meme_path: Path | None = None
        self._current_timestamp: str = ""
        self._current_reason: str = ""
        self._last_meme_path: Path | None = None

        self._focus_loss_handled = False
        self._focus_timer = QTimer(self)
        self._focus_timer.setSingleShot(True)
        self._focus_timer.setInterval(80)
        self._focus_timer.timeout.connect(self._check_focus_lost)

        app = QGuiApplication.instance()
        if app is not None:
            app.screenAdded.connect(self._on_screens_changed)
            app.screenRemoved.connect(self._on_screens_changed)
            app.applicationStateChanged.connect(self._on_application_state_changed)

    def update_config(self, config: AppConfig, memes_dir: Path) -> None:
        self.config = config
        self.memes_dir = Path(memes_dir)

    def _pick_random_meme(self) -> Path | None:
        files = list_meme_files(self.memes_dir)
        if not files:
            return None
        if len(files) > 1 and self._last_meme_path in files:
            choices = [f for f in files if f != self._last_meme_path]
        else:
            choices = files
        chosen = random.choice(choices)
        self._last_meme_path = chosen
        return chosen

    def _rebuild_windows(self) -> None:
        self.hide_all()
        screens = QGuiApplication.screens()
        primary = QGuiApplication.primaryScreen()
        for idx, scr in enumerate(screens):
            is_prim = (scr == primary) or (primary is None and idx == 0)
            win = OverlayWindow(scr, self, is_primary=is_prim)
            self.windows.append(win)

    def _on_screens_changed(self, _screen: QScreen) -> None:
        st = self.state_machine.state
        if st == TrapState.ARMED:
            self.show_armed_overlays()
        elif st == TrapState.TRIGGERED:
            self._rebuild_windows()
            for win in self.windows:
                win.show_triggered(
                    self._current_meme_path,
                    self._current_reason,
                    self._current_timestamp,
                    self.config.webcam_enabled,
                )

    def show_armed_overlays(self) -> None:
        self._rebuild_windows()
        for win in self.windows:
            win.show_armed()

    def show_triggered_overlays(self, reason: str) -> None:
        if not self.windows:
            self._rebuild_windows()
        self._current_meme_path = self._pick_random_meme()
        self._current_reason = reason
        self._current_timestamp = datetime.now().strftime("%H:%M:%S • %d/%m/%Y")
        for win in self.windows:
            win.show_triggered(
                self._current_meme_path,
                self._current_reason,
                self._current_timestamp,
                self.config.webcam_enabled,
            )

    def set_intruder_photo(self, pixmap: QPixmap | None, status_text: str = "") -> None:
        for win in self.windows:
            win.set_intruder_pixmap(pixmap, status_text)

    def notify_tamper(self) -> None:
        for win in self.windows:
            win.trigger_tamper_shake()

    def hide_all(self) -> None:
        self._focus_timer.stop()
        self.reset_focus_loss()
        for win in self.windows:
            win.close_safely()
        self.windows.clear()

    def _on_application_state_changed(self, state: Qt.ApplicationState) -> None:
        if state != Qt.ApplicationState.ApplicationActive:
            self.schedule_focus_check()

    def reset_focus_loss(self) -> None:
        self._focus_loss_handled = False

    def schedule_focus_check(self) -> None:
        if self.state_machine.state in (TrapState.ARMED, TrapState.TRIGGERED):
            if not self._focus_timer.isActive():
                self._focus_timer.start()

    def _check_focus_lost(self) -> None:
        if self.state_machine.state not in (TrapState.ARMED, TrapState.TRIGGERED):
            return
        if self._focus_loss_handled or QGuiApplication.platformName() == "offscreen":
            return
        active = QApplication.activeWindow()
        if (
            QGuiApplication.applicationState() != Qt.ApplicationState.ApplicationActive
            or active not in self.windows
        ):
            self._focus_loss_handled = True
            self.state_machine.handle_focus_lost()
            for win in self.windows:
                if win.isVisible():
                    win.raise_()
                    if win.is_primary:
                        win.activateWindow()
