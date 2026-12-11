"""Cross-platform OS helpers: screen locking, idle detection, global hotkeys, and desktop launcher."""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot
from PyQt6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage, QDBusObjectPath

from screen_protect.config import AppConfig


def ensure_linux_desktop_env() -> None:
    """Populate XDG_RUNTIME_DIR, DBUS_SESSION_BUS_ADDRESS, and WAYLAND_DISPLAY if missing."""
    if not sys.platform.startswith("linux"):
        return
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return

    runtime_dir = f"/run/user/{os.getuid()}"
    if not os.environ.get("XDG_RUNTIME_DIR") and os.path.isdir(runtime_dir):
        os.environ["XDG_RUNTIME_DIR"] = runtime_dir

    rt = os.environ.get("XDG_RUNTIME_DIR", runtime_dir)
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS") and os.path.exists(f"{rt}/bus"):
        os.environ["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={rt}/bus"

    if (
        not os.environ.get("WAYLAND_DISPLAY")
        and not os.environ.get("DISPLAY")
        and os.path.exists(f"{rt}/wayland-0")
    ):
        os.environ["WAYLAND_DISPLAY"] = "wayland-0"


def lock_os_screen() -> bool:
    """Lock the real operating system session immediately."""
    if sys.platform == "win32":
        try:
            res = ctypes.windll.user32.LockWorkStation()
            return bool(res)
        except Exception:
            return False

    if sys.platform == "darwin":
        commands = [
            [
                "/System/Library/CoreServices/Menu Extras/User.menu/Contents/Resources/CGSession",
                "-suspend",
            ],
            [
                "osascript",
                "-e",
                'tell application "System Events" to keystroke "q" using {control down, command down}',
            ],
            ["pmset", "displaysleepnow"],
        ]
        for cmd in commands:
            if Path(cmd[0]).exists() or shutil.which(cmd[0]):
                try:
                    proc = subprocess.run(cmd, timeout=3, check=False)
                    if proc.returncode == 0:
                        return True
                except Exception:
                    pass
        return False

    # Linux (Wayland & X11)
    linux_commands = [
        ["loginctl", "lock-session"],
        ["qdbus6", "org.freedesktop.ScreenSaver", "/ScreenSaver", "Lock"],
        [
            "gdbus",
            "call",
            "--session",
            "--dest",
            "org.freedesktop.ScreenSaver",
            "--object-path",
            "/ScreenSaver",
            "--method",
            "org.freedesktop.ScreenSaver.Lock",
        ],
        ["xdg-screensaver", "lock"],
    ]
    for cmd in linux_commands:
        if shutil.which(cmd[0]):
            try:
                proc = subprocess.run(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3,
                    check=False,
                )
                if proc.returncode == 0:
                    return True
            except Exception:
                pass
    return False


def get_system_idle_seconds() -> float | None:
    """Return seconds since last user input, or None if unavailable."""
    if sys.platform == "win32":
        try:
            class LASTINPUTINFO(ctypes.Structure):
                _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

            lii = LASTINPUTINFO()
            lii.cbSize = ctypes.sizeof(LASTINPUTINFO)
            if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
                tick = ctypes.windll.kernel32.GetTickCount64()
                idle_ms = max(0, int(tick) - int(lii.dwTime))
                return idle_ms / 1000.0
        except Exception:
            return None

    if sys.platform == "darwin":
        try:
            app_services = ctypes.CDLL(
                "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
            )
            app_services.CGEventSourceSecondsSinceLastEventType.argtypes = [
                ctypes.c_int32,
                ctypes.c_uint32,
            ]
            app_services.CGEventSourceSecondsSinceLastEventType.restype = ctypes.c_double
            # kCGEventSourceStateCombinedSessionState = 0, kCGAnyInputEventType = ~0
            val = app_services.CGEventSourceSecondsSinceLastEventType(0, 0xFFFFFFFF)
            if val >= 0:
                return float(val)
        except Exception:
            pass
        try:
            out = subprocess.check_output(
                ["ioreg", "-c", "IOHIDSystem"], text=True, timeout=2
            )
            for line in out.splitlines():
                if "HIDIdleTime" in line and "=" in line:
                    ns = int(line.split("=")[-1].strip())
                    return ns / 1_000_000_000.0
        except Exception:
            return None

    # Linux: try D-Bus ScreenSaver / Mutter IdleMonitor, then X11 XScreenSaver
    try:
        bus = QDBusConnection.sessionBus()
        if bus.isConnected():
            targets = [
                ("org.freedesktop.ScreenSaver", "/ScreenSaver", "org.freedesktop.ScreenSaver", "GetSessionIdleTime"),
                ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver", "GetSessionIdleTime"),
                ("org.gnome.Mutter.IdleMonitor", "/org/gnome/Mutter/IdleMonitor/Core", "org.gnome.Mutter.IdleMonitor", "GetIdletime"),
            ]
            for service, path, iface_name, method in targets:
                iface = QDBusInterface(service, path, iface_name, bus)
                if iface.isValid():
                    reply = iface.call(method)
                    if reply.type() == QDBusMessage.MessageType.ReplyMessage and reply.arguments():
                        ms = float(reply.arguments()[0])
                        return max(0.0, ms / 1000.0)
    except Exception:
        pass

    if os.environ.get("DISPLAY"):
        try:
            x11_name = ctypes.util.find_library("X11")
            xss_name = ctypes.util.find_library("Xss")
            if x11_name and xss_name:
                x11 = ctypes.CDLL(x11_name)
                xss = ctypes.CDLL(xss_name)

                class XScreenSaverInfo(ctypes.Structure):
                    _fields_ = [
                        ("window", ctypes.c_ulong),
                        ("state", ctypes.c_int),
                        ("kind", ctypes.c_int),
                        ("til_or_since", ctypes.c_ulong),
                        ("idle", ctypes.c_ulong),
                        ("event_mask", ctypes.c_ulong),
                    ]

                x11.XOpenDisplay.restype = ctypes.c_void_p
                x11.XDefaultRootWindow.argtypes = [ctypes.c_void_p]
                x11.XDefaultRootWindow.restype = ctypes.c_ulong
                xss.XScreenSaverAllocInfo.restype = ctypes.POINTER(XScreenSaverInfo)
                xss.XScreenSaverQueryInfo.argtypes = [
                    ctypes.c_void_p,
                    ctypes.c_ulong,
                    ctypes.POINTER(XScreenSaverInfo),
                ]
                dpy = x11.XOpenDisplay(None)
                if dpy:
                    try:
                        root = x11.XDefaultRootWindow(dpy)
                        info = xss.XScreenSaverAllocInfo()
                        if info:
                            try:
                                if xss.XScreenSaverQueryInfo(dpy, root, info):
                                    return float(info.contents.idle) / 1000.0
                            finally:
                                x11.XFree(info)
                    finally:
                        x11.XCloseDisplay(dpy)
        except Exception:
            pass

    return None


def _parse_hotkey_win32(hotkey_str: str) -> tuple[int, int] | None:
    """Parse hotkey string into Win32 (modifiers, vk_code)."""
    parts = [p.strip().lower() for p in hotkey_str.split("+") if p.strip()]
    if not parts:
        return None
    mods = 0
    key_part = ""
    for part in parts:
        if part in ("ctrl", "control"):
            mods |= 0x0002  # MOD_CONTROL
        elif part == "alt":
            mods |= 0x0001  # MOD_ALT
        elif part == "shift":
            mods |= 0x0004  # MOD_SHIFT
        elif part in ("meta", "win", "super", "cmd"):
            mods |= 0x0008  # MOD_WIN
        else:
            key_part = part

    if not key_part:
        return None
    if len(key_part) == 1 and key_part.isalnum():
        return mods, ord(key_part.upper())
    if key_part.startswith("f") and key_part[1:].isdigit():
        num = int(key_part[1:])
        if 1 <= num <= 24:
            return mods, 0x70 + (num - 1)
    special = {"space": 0x20, "esc": 0x1B, "escape": 0x1B, "enter": 0x0D, "return": 0x0D}
    if key_part in special:
        return mods, special[key_part]
    return None


class _Win32HotkeyThread(QThread):
    hotkey_pressed = pyqtSignal(int)

    def __init__(self, hotkeys: dict[int, tuple[int, int]], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._hotkeys = hotkeys
        self._thread_id: int | None = None

    def run(self) -> None:
        if sys.platform != "win32":
            return
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._thread_id = kernel32.GetCurrentThreadId()

        registered: list[int] = []
        for hid, (mods, vk) in self._hotkeys.items():
            if user32.RegisterHotKey(None, hid, mods | 0x4000, vk):
                registered.append(hid)

        class MSG(ctypes.Structure):
            _fields_ = [
                ("hwnd", ctypes.c_void_p),
                ("message", ctypes.c_uint),
                ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_ssize_t),
                ("time", ctypes.c_uint),
                ("pt_x", ctypes.c_long),
                ("pt_y", ctypes.c_long),
            ]

        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:  # WM_HOTKEY
                self.hotkey_pressed.emit(int(msg.wParam))

        for hid in registered:
            user32.UnregisterHotKey(None, hid)

    def stop(self) -> None:
        if sys.platform == "win32" and self._thread_id is not None:
            ctypes.windll.user32.PostThreadMessageW(self._thread_id, 0x0012, 0, 0)  # WM_QUIT
        self.wait(1500)


class GlobalHotkeyManager(QObject):
    """Cross-platform global hotkey registration (Wayland Portal, Win32, optional pynput)."""

    arm_activated = pyqtSignal()
    disarm_activated = pyqtSignal()

    def __init__(self, config: AppConfig, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.portal_active = False
        self.backend_description = "CLI / OS Shortcut"
        self._win_thread: _Win32HotkeyThread | None = None
        self._pynput_listener = None
        self._portal_session_handle: str | None = None

    def start(self) -> None:
        self.stop()

        if sys.platform == "win32":
            bindings: dict[int, tuple[int, int]] = {}
            arm_parsed = _parse_hotkey_win32(self.config.arm_hotkey)
            if arm_parsed:
                bindings[1] = arm_parsed
            if self.config.secret_disarm_hotkey_enabled:
                disarm_parsed = _parse_hotkey_win32(self.config.secret_disarm_hotkey)
                if disarm_parsed:
                    bindings[2] = disarm_parsed
            if bindings:
                self._win_thread = _Win32HotkeyThread(bindings, self)
                self._win_thread.hotkey_pressed.connect(self._on_win_hotkey)
                self._win_thread.start()
                self.backend_description = "Win32 RegisterHotKey"
                return

        if sys.platform.startswith("linux") and os.environ.get("WAYLAND_DISPLAY"):
            # Wayland global shortcuts are handled natively via .desktop X-KDE-Shortcuts / compositor shortcut -> `screen-protect --arm`
            self.backend_description = "Desktop Shortcut / CLI (--arm)"
            return

        # Optional pynput fallback (X11 / macOS / Windows)
        if self._try_start_pynput():
            self.backend_description = "pynput GlobalHotKeys"
            return

        self.backend_description = "Phím tắt hệ thống / CLI (--arm)"

    def update_config(self, config: AppConfig) -> None:
        self.config = config
        self.start()

    def stop(self) -> None:
        if self._win_thread is not None:
            self._win_thread.stop()
            self._win_thread = None
        if self._pynput_listener is not None:
            try:
                self._pynput_listener.stop()
            except Exception:
                pass
            self._pynput_listener = None
        self.portal_active = False

    def _on_win_hotkey(self, hid: int) -> None:
        if hid == 1:
            self.arm_activated.emit()
        elif hid == 2:
            self.disarm_activated.emit()

    def _try_start_pynput(self) -> bool:
        try:
            from pynput import keyboard  # type: ignore

            def to_pynput(hk: str) -> str:
                tokens = []
                for part in hk.split("+"):
                    p = part.strip().lower()
                    if p in ("ctrl", "control"):
                        tokens.append("<ctrl>")
                    elif p == "alt":
                        tokens.append("<alt>")
                    elif p == "shift":
                        tokens.append("<shift>")
                    elif p in ("meta", "cmd", "win", "super"):
                        tokens.append("<cmd>")
                    elif len(p) > 1:
                        tokens.append(f"<{p}>")
                    else:
                        tokens.append(p)
                return "+".join(tokens)

            mapping = {to_pynput(self.config.arm_hotkey): lambda: self.arm_activated.emit()}
            if self.config.secret_disarm_hotkey_enabled:
                mapping[to_pynput(self.config.secret_disarm_hotkey)] = (
                    lambda: self.disarm_activated.emit()
                )
            listener = keyboard.GlobalHotKeys(mapping)
            listener.start()
            self._pynput_listener = listener
            return True
        except Exception:
            return False

    def _try_start_wayland_portal(self) -> bool:
        try:
            bus = QDBusConnection.sessionBus()
            if not bus.isConnected():
                return False
            iface = QDBusInterface(
                "org.freedesktop.portal.Desktop",
                "/org/freedesktop/portal/desktop",
                "org.freedesktop.portal.GlobalShortcuts",
                bus,
            )
            if not iface.isValid():
                return False

            bus.connect(
                "org.freedesktop.portal.Desktop",
                "/org/freedesktop/portal/desktop",
                "org.freedesktop.portal.GlobalShortcuts",
                "Activated",
                self._on_portal_activated,
            )

            token = f"sp_{os.getpid()}"
            reply = iface.call(
                "CreateSession",
                {"session_handle_token": token, "handle_token": f"req_{token}"},
            )
            if reply.type() == QDBusMessage.MessageType.ErrorMessage:
                return False

            # Request handle returned; actual session path may vary by portal
            sender_part = bus.baseService().lstrip(":").replace(".", "_")
            session_path = f"/org/freedesktop/portal/desktop/session/{sender_part}/{token}"
            self._portal_session_handle = session_path

            shortcuts = [
                (
                    "arm_trap",
                    {
                        "description": "Screen Protect - Gài bẫy màn hình",
                        "preferred_trigger": self.config.arm_hotkey.upper().replace("CTRL", "CTRL"),
                    },
                )
            ]
            if self.config.secret_disarm_hotkey_enabled:
                shortcuts.append(
                    (
                        "disarm_trap",
                        {
                            "description": "Screen Protect - Tắt bẫy bí mật",
                            "preferred_trigger": self.config.secret_disarm_hotkey.upper(),
                        },
                    )
                )

            iface.call(
                "BindShortcuts",
                QDBusObjectPath(session_path),
                shortcuts,
                "",
                {"handle_token": f"bind_{token}"},
            )
            self.portal_active = True
            return True
        except Exception:
            self.portal_active = False
            return False

    @pyqtSlot(QDBusMessage)
    def _on_portal_activated(self, msg: QDBusMessage) -> None:
        args = msg.arguments()
        if len(args) >= 2:
            shortcut_id = str(args[1])
            if shortcut_id == "arm_trap":
                self.arm_activated.emit()
            elif shortcut_id == "disarm_trap":
                self.disarm_activated.emit()


def get_launcher_command() -> str:
    """Return the CLI command to bind in OS custom shortcuts."""
    user_bin = Path.home() / ".local" / "bin" / "screen-protect"
    if user_bin.exists():
        return f'"{user_bin}" --arm'
    repo_launcher = Path(__file__).resolve().parents[2] / "screen-protect"
    if repo_launcher.exists():
        return f'"{repo_launcher}" --arm'
    return f'"{sys.executable}" -m screen_protect --arm'


def install_desktop_launcher(launcher_script_path: Path | None = None) -> Path:
    """Create a Linux .desktop entry and return its path."""
    if launcher_script_path is None:
        candidate = Path(__file__).resolve().parents[2] / "screen-protect"
        launcher_script_path = candidate if candidate.exists() else Path(sys.executable)

    apps_dir = Path.home() / ".local" / "share" / "applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    desktop_path = apps_dir / "screen-protect.desktop"

    exec_cmd = f'"{launcher_script_path}" --show'
    arm_cmd = f'"{launcher_script_path}" --arm'

    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Screen Protect (Bẫy Đồng Nghiệp)\n"
        "Comment=Honeypot Screen Lock chống đồng nghiệp phá máy\n"
        f"Exec={exec_cmd}\n"
        "Icon=security-high\n"
        "Terminal=false\n"
        "Categories=Utility;Security;\n"
        "Actions=ArmTrap;\n\n"
        "[Desktop Action ArmTrap]\n"
        "Name=Gài bẫy ngay\n"
        f"Exec={arm_cmd}\n"
    )
    desktop_path.write_text(content, encoding="utf-8")
    return desktop_path
