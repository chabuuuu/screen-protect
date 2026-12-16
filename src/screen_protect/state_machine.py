"""Deterministic trap state machine for Screen Protect."""

from __future__ import annotations

from enum import Enum
from PyQt6.QtCore import QObject, QTimer, pyqtSignal, Qt
from PyQt6.QtGui import QKeySequence

from screen_protect.config import AppConfig


class TrapState(str, Enum):
    DISARMED = "disarmed"
    ARMING = "arming"
    ARMED = "armed"
    TRIGGERED = "triggered"


_MODIFIER_KEYS = {
    int(Qt.Key.Key_Control),
    int(Qt.Key.Key_Shift),
    int(Qt.Key.Key_Alt),
    int(Qt.Key.Key_Meta),
    int(Qt.Key.Key_AltGr),
    int(Qt.Key.Key_Super_L),
    int(Qt.Key.Key_Super_R),
    int(Qt.Key.Key_CapsLock),
    int(Qt.Key.Key_NumLock),
    int(Qt.Key.Key_ScrollLock),
}


def parse_hotkey_qt(hotkey_str: str) -> tuple[int, Qt.KeyboardModifier] | None:
    """Parse a human-readable hotkey like 'Ctrl+Alt+Shift+U' into (key, modifiers)."""
    raw = (hotkey_str or "").strip()
    if not raw:
        return None
    seq = QKeySequence.fromString(raw, QKeySequence.SequenceFormat.PortableText)
    if seq.isEmpty():
        return None
    comb = seq[0]
    key = int(comb.key().value)
    mods = comb.keyboardModifiers()
    return key, mods


def _extract_key_char(key: int, modifiers: Qt.KeyboardModifier, text: str) -> str:
    """Extract normalized lowercase single character, falling back to Qt.Key ASCII."""
    # Ignore Ctrl/Alt combos as printable passcode chars
    relevant_mods = modifiers & (
        Qt.KeyboardModifier.ControlModifier
        | Qt.KeyboardModifier.AltModifier
        | Qt.KeyboardModifier.MetaModifier
    )
    if relevant_mods != Qt.KeyboardModifier.NoModifier:
        return ""

    if text and len(text) == 1 and text.isprintable() and ord(text) >= 32:
        return text.lower()

    # Fallback for IMEs (e.g. fcitx) or synthetic events where text may be empty
    if int(Qt.Key.Key_A) <= key <= int(Qt.Key.Key_Z):
        return chr(ord("a") + (key - int(Qt.Key.Key_A)))
    if int(Qt.Key.Key_0) <= key <= int(Qt.Key.Key_9):
        return chr(ord("0") + (key - int(Qt.Key.Key_0)))
    if key == int(Qt.Key.Key_Space):
        return " "
    return ""


def _describe_key(key: int, text: str) -> str:
    """Return human-readable key label for incident logs."""
    if text and text.strip() and text.isprintable():
        return f"'{text.strip()}'"
    try:
        name = Qt.Key(key).name
        if name.startswith("Key_"):
            name = name[4:]
        return f"'{name}'"
    except Exception:
        return f"key#{key}"


class TrapStateMachine(QObject):
    """Manages transitions between DISARMED -> ARMING -> ARMED -> TRIGGERED."""

    state_changed = pyqtSignal(object, str)
    grace_tick = pyqtSignal(float)
    disarmed_cleanly = pyqtSignal()
    disarmed_after_trigger = pyqtSignal(dict)
    triggered = pyqtSignal(str)
    tamper_attempt = pyqtSignal(int, int, str)
    os_lock_requested = pyqtSignal(str)

    def __init__(self, config: AppConfig, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.state = TrapState.DISARMED

        self._grace_remaining = 0.0
        self._grace_timer = QTimer(self)
        self._grace_timer.setInterval(100)
        self._grace_timer.timeout.connect(self._on_grace_tick)

        self._passcode_timer = QTimer(self)
        self._passcode_timer.setSingleShot(True)
        self._passcode_timer.timeout.connect(self._on_armed_passcode_timeout)

        self._armed_buffer = ""
        self._triggered_prefix = ""
        self._rolling_tail = ""
        self._tamper_count = 0
        self._os_locked_in_incident = False
        self._last_trigger_reason = ""
        self._tamper_history: list[str] = []
        self._parsed_disarm_hotkey = parse_hotkey_qt(config.secret_disarm_hotkey)

    def update_config(self, config: AppConfig) -> None:
        """Apply updated configuration safely."""
        self.config = config
        self._parsed_disarm_hotkey = parse_hotkey_qt(config.secret_disarm_hotkey)

    @property
    def tamper_count(self) -> int:
        return self._tamper_count

    def _set_state(self, new_state: TrapState, reason: str) -> None:
        self.state = new_state
        self.state_changed.emit(new_state, reason)

    def _reset_buffers(self) -> None:
        self._passcode_timer.stop()
        self._armed_buffer = ""
        self._triggered_prefix = ""
        self._rolling_tail = ""

    def arm(self, instant: bool = False, source: str = "manual") -> None:
        """Arm the trap (with grace period unless instant=True or grace<=0)."""
        if self.state in (TrapState.ARMED, TrapState.TRIGGERED):
            return
        if self.state == TrapState.ARMING:
            if instant:
                self._grace_timer.stop()
                self._enter_armed(f"Bật bẫy ngay ({source})")
            return

        self._reset_buffers()
        self._tamper_count = 0
        self._os_locked_in_incident = False
        self._last_trigger_reason = ""
        self._tamper_history = []

        if instant or self.config.grace_period_sec <= 0.0:
            self._enter_armed(f"Đã gài bẫy ({source})")
            return

        self._grace_remaining = float(self.config.grace_period_sec)
        self._set_state(TrapState.ARMING, f"Đang đếm ngược gài bẫy ({source})")
        self.grace_tick.emit(self._grace_remaining)
        self._grace_timer.start()

    def cancel_arming(self) -> None:
        """Cancel countdown while in ARMING state."""
        if self.state != TrapState.ARMING:
            return
        self._grace_timer.stop()
        self._grace_remaining = 0.0
        self._set_state(TrapState.DISARMED, "Đã hủy gài bẫy")

    def _on_grace_tick(self) -> None:
        if self.state != TrapState.ARMING:
            self._grace_timer.stop()
            return
        self._grace_remaining = max(0.0, self._grace_remaining - 0.1)
        if self._grace_remaining <= 0.001:
            self._grace_timer.stop()
            self._enter_armed("Hết thời gian ân hạn")
        else:
            self.grace_tick.emit(self._grace_remaining)

    def _enter_armed(self, reason: str) -> None:
        self._reset_buffers()
        self._set_state(TrapState.ARMED, reason)

    def force_demo_trigger(self, reason: str = "Chế độ xem thử (Demo)") -> None:
        """Jump straight to TRIGGERED so the user can preview meme/camera/sound."""
        self._grace_timer.stop()
        self._reset_buffers()
        self._tamper_count = 0
        self._os_locked_in_incident = False
        self._tamper_history = []
        self._trigger(reason)

    def force_disarm(self, reason: str = "Tắt bẫy từ lệnh hệ thống") -> None:
        """Force immediate disarm from CLI/tray."""
        self._grace_timer.stop()
        prev = self.state
        self._reset_buffers()
        if prev == TrapState.DISARMED:
            return
        if prev == TrapState.TRIGGERED:
            summary = self._build_incident_summary()
            self._set_state(TrapState.DISARMED, reason)
            self.disarmed_after_trigger.emit(summary)
        else:
            self._set_state(TrapState.DISARMED, reason)
            if prev == TrapState.ARMED:
                self.disarmed_cleanly.emit()

    def _matches_secret_hotkey(self, key: int, modifiers: Qt.KeyboardModifier) -> bool:
        if not self.config.secret_disarm_hotkey_enabled:
            return False
        if self._parsed_disarm_hotkey is None:
            return False
        target_key, target_mods = self._parsed_disarm_hotkey
        mask = (
            Qt.KeyboardModifier.ControlModifier
            | Qt.KeyboardModifier.AltModifier
            | Qt.KeyboardModifier.ShiftModifier
            | Qt.KeyboardModifier.MetaModifier
        )
        return key == target_key and (modifiers & mask) == (target_mods & mask)

    def _trigger(self, reason: str) -> None:
        self._passcode_timer.stop()
        self._armed_buffer = ""
        self._triggered_prefix = ""
        self._rolling_tail = ""
        self._last_trigger_reason = reason
        self._set_state(TrapState.TRIGGERED, reason)
        self.triggered.emit(reason)

    def _on_armed_passcode_timeout(self) -> None:
        if self.state == TrapState.ARMED:
            self._trigger("Hết thời gian nhập mã bí mật")

    def _disarm_from_armed(self) -> None:
        self._reset_buffers()
        self._set_state(TrapState.DISARMED, "Mở khóa bí mật thành công")
        self.disarmed_cleanly.emit()

    def _disarm_from_triggered(self) -> None:
        summary = self._build_incident_summary()
        self._reset_buffers()
        self._set_state(TrapState.DISARMED, "Đã tắt màn hình cảnh báo")
        self.disarmed_after_trigger.emit(summary)

    def _build_incident_summary(self) -> dict:
        return {
            "reason": self._last_trigger_reason,
            "tamper_count": self._tamper_count,
            "tamper_history": list(self._tamper_history),
            "os_locked": self._os_locked_in_incident,
        }

    def _request_os_lock(self, reason: str) -> None:
        if not self._os_locked_in_incident:
            self._os_locked_in_incident = True
            self.os_lock_requested.emit(reason)

    def allow_os_lock_retry(self) -> None:
        """Allow another request when the platform could not dispatch the lock."""
        self._os_locked_in_incident = False

    def _record_tamper(self, desc: str, *, lock_with_shortcut: bool = False) -> None:
        self._tamper_count += 1
        self._tamper_history.append(desc)
        self.tamper_attempt.emit(
            self._tamper_count, self.config.max_tamper_attempts, desc
        )
        if lock_with_shortcut and self.config.os_lock_hotkey:
            self._request_os_lock(desc)
        elif (
            self.config.lock_os_on_tamper
            and self._tamper_count >= self.config.max_tamper_attempts
        ):
            self._request_os_lock("Vượt quá số lần cố bấm phá bẫy")

    def handle_key_press(
        self, key: int, modifiers: Qt.KeyboardModifier, text: str = ""
    ) -> None:
        """Process a key press in ARMED or TRIGGERED state."""
        if self.state == TrapState.ARMING:
            if key == int(Qt.Key.Key_Escape):
                self.cancel_arming()
            return

        if self.state not in (TrapState.ARMED, TrapState.TRIGGERED):
            return

        # 1. Secret disarm hotkey works in both ARMED and TRIGGERED
        if self._matches_secret_hotkey(key, modifiers):
            if self.state == TrapState.ARMED:
                self._disarm_from_armed()
            else:
                self._disarm_from_triggered()
            return

        # 2. Modifier-only key press
        if key in _MODIFIER_KEYS:
            if self.state == TrapState.ARMED:
                # Allow user time to complete hotkey chord or capitalized char
                self._passcode_timer.start(int(self.config.passcode_timeout_sec * 1000))
            return

        passcode = self.config.ghost_passcode.strip().lower()
        ch = _extract_key_char(key, modifiers, text)

        if self.state == TrapState.ARMED:
            if ch:
                candidate = self._armed_buffer + ch
                if passcode.startswith(candidate):
                    self._armed_buffer = candidate
                    self._passcode_timer.start(
                        int(self.config.passcode_timeout_sec * 1000)
                    )
                    if self._armed_buffer == passcode:
                        self._disarm_from_armed()
                    return
            # Any non-matching key or wrong char triggers immediately
            self._trigger(f"Bấm phím {_describe_key(key, text)}")
            return

        # state == TrapState.TRIGGERED
        if ch:
            self._rolling_tail = (self._rolling_tail + ch)[-32:]
            next_prefix = self._triggered_prefix + ch
            if passcode.startswith(next_prefix):
                self._triggered_prefix = next_prefix
            elif passcode.startswith(ch):
                self._triggered_prefix = ch
            else:
                self._triggered_prefix = ""

            if (
                self._triggered_prefix == passcode
                or self._rolling_tail.endswith(passcode)
            ):
                self._disarm_from_triggered()
                return

            # Only count as tamper if the key is NOT part of an active passcode prefix
            if self._triggered_prefix == "":
                self._record_tamper(f"Bấm phím {_describe_key(key, text)}", lock_with_shortcut=True)
        else:
            self._triggered_prefix = ""
            self._record_tamper(f"Bấm phím {_describe_key(key, text)}", lock_with_shortcut=True)

    def handle_mouse_click(self, button_name: str = "chuột") -> None:
        """Process a mouse click in ARMED or TRIGGERED state."""
        if self.state == TrapState.ARMED:
            self._trigger(f"Click {button_name}")
        elif self.state == TrapState.TRIGGERED:
            self._triggered_prefix = ""
            self._record_tamper(f"Click {button_name}", lock_with_shortcut=True)

    def handle_wheel(self) -> None:
        """Process a scroll wheel event in ARMED or TRIGGERED state."""
        if self.state == TrapState.ARMED:
            self._trigger("Cuộn chuột trái phép")
        elif self.state == TrapState.TRIGGERED:
            self._triggered_prefix = ""
            self._record_tamper("Cuộn chuột")

    def handle_mouse_delta(self, distance_px: float) -> None:
        """Trigger if mouse moves past threshold while ARMED."""
        if self.state == TrapState.ARMED:
            if distance_px >= float(self.config.mouse_threshold_px):
                self._trigger("Rê chuột trái phép")

    def handle_close_attempt(self) -> None:
        """Process Alt+F4 / Cmd+Q / close attempt."""
        if self.state == TrapState.ARMED:
            self._trigger("Cố đóng cửa sổ (Alt+F4 / Close)")
        elif self.state == TrapState.TRIGGERED:
            self._triggered_prefix = ""
            self._record_tamper("Cố đóng cửa sổ (Alt+F4)")

    def handle_focus_lost(self) -> None:
        """Process focus loss (Alt+Tab / Meta / Ctrl+Alt+Del)."""
        if self.state == TrapState.ARMED:
            self._trigger("Cố chuyển cửa sổ (Alt+Tab / Phím hệ thống)")
        elif self.state == TrapState.TRIGGERED and self.config.lock_os_on_focus_loss:
            self._request_os_lock("Cửa sổ bẫy bị mất focus")
