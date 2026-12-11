# 🏗️ Screen Protect — Architecture & Technical Internals

This document describes the module structure, state machine guarantees, cross-platform OS integrations, IPC wire protocol, and headless testing strategy of **Screen Protect**.

---

## 1. High-Level Component Architecture

```mermaid
flowchart LR
    CLI["cli.py (IPC Client)"] -->|QLocalSocket JSON| IPC["ScreenProtectApp (app.py)"]
    HK["GlobalHotkeyManager (platform_ops.py)"] --> IPC
    IDLE["System Idle Poller"] --> IPC
    BT["BluetoothProximityMonitor"] --> IPC
    IPC --> SM["TrapStateMachine (state_machine.py)"]
    SM --> OVL["OverlayManager / OverlayWindow (overlay.py)"]
    SM --> EV["EvidenceStore (evidence.py)"]
    SM --> SND["AlarmPlayer (sound.py)"]
    SM --> CAM["WebcamCapturer (webcam_capture.py)"]
    SM --> LOCK["lock_os_screen() (platform_ops.py)"]
```

---

## 2. Module Responsibilities

| Module | Responsibility |
| :--- | :--- |
| `src/screen_protect/cli.py` | Parses CLI flags, bootstraps Linux desktop env vars, communicates over `QLocalSocket`, or boots `ScreenProtectApp`. |
| `src/screen_protect/app.py` | Central coordinator (`ScreenProtectApp`), single-instance `QLocalServer`, System Tray icon & menu, idle timer, post-intrusion alert. |
| `src/screen_protect/state_machine.py` | Pure Qt `QObject` state machine (`DISARMED` / `ARMING` / `ARMED` / `TRIGGERED`) decoupled from widgets for deterministic testing. |
| `src/screen_protect/overlay.py` | Manages one fullscreen `OverlayWindow` per `QScreen` (handling screen hotplug), stealth alpha rendering, animated GIF/meme rendering, screen-shake, and anti-bypass event interception. |
| `src/screen_protect/platform_ops.py` | OS lock commands, system idle queries, Win32/pynput global hotkeys, and Linux `XDG_RUNTIME_DIR`/`DBUS_SESSION_BUS_ADDRESS`/`WAYLAND_DISPLAY` bootstrap. |
| `src/screen_protect/webcam_capture.py` | `PyQt6.QtMultimedia` (`QCamera` + `QImageCapture`) capture pipeline with auto-exposure warmup and optional `cv2` fallback. |
| `src/screen_protect/bluetooth_monitor.py` | Background `QThread` polling paired Bluetooth RSSI / connection state (`bluetoothctl`, `system_profiler`, PowerShell `Get-PnpDevice`). |
| `src/screen_protect/evidence.py` | Atomic JSON persistence (`incidents.json`) and JPEG mugshot storage (`evidence/photos/`). |
| `src/screen_protect/sound.py` | Looping `QSoundEffect` alarm playback with subprocess fallback (`paplay`, `aplay`, `pw-play`, `afplay`, `winsound`). |
| `src/screen_protect/assets_gen.py` | Procedural generation of 3 Vietnamese PNG memes + 6-frame animated GIF + 44.1kHz dual-tone siren WAV + tray shield icons. |
| `src/screen_protect/config.py` | Atomic JSON configuration (`AppConfig` + `ConfigManager`) and env-overridable path helpers. |
| `src/screen_protect/installer.py` | Cross-platform user installation (`~/.local/bin`, `.desktop`, `X-KDE-Shortcuts`, Autostart / LaunchAgents / Windows Startup, standalone `runtime/` copy). |
| `src/screen_protect/ui_*.py` | Companion Dashboard + Grace HUD Pill (`ui_control.py`), Tabbed Settings (`ui_settings.py`), and Evidence Gallery (`ui_evidence.py`). |

---

## 3. State Machine Guarantees (`state_machine.py`)

1. **Zero Input Leakage in `ARMED`**:
   - Once `ARMING` grace countdown finishes, `OverlayWindow` covers each `QScreen` fullscreen with `WindowStaysOnTopHint` and `StrongFocus`.
   - Every `keyPressEvent`, `mousePressEvent`, `mouseMoveEvent`, `wheelEvent`, and `closeEvent` is accepted and routed to `TrapStateMachine`.
2. **Stealth Prefix Matching in `ARMED`**:
   - Characters are normalized to lowercase (falling back to `Qt.Key` ASCII mapping if an IME like `fcitx` swallows `event.text()`).
   - While `passcode.startswith(_armed_buffer + ch)`, `_armed_buffer` advances and `passcode_timeout_sec` resets. Reaching `== passcode` emits `disarmed_cleanly()` without triggering `TRIGGERED`.
   - Any mismatch, mouse click, wheel scroll, or mouse delta `>= mouse_threshold_px` transitions straight to `TRIGGERED`.
3. **Rolling-Suffix + Prefix-Exempt Tamper Counting in `TRIGGERED`**:
   - Tracks both `_rolling_tail` (last 32 chars) and `_triggered_prefix`.
   - Tamper counter only increments when `_triggered_prefix == ""` (meaning the keystroke is not starting or continuing a valid passcode prefix). This guarantees the owner can always type `ghost_passcode` even when `tamper_count == max_tamper_attempts - 1`.

---

## 4. Cross-Platform Engineering Notes

### Translucent Overlay Hit-Testing (`overlay.py`)
- Both Windows (`WS_EX_LAYERED`) and macOS (`NSWindow`) treat fully transparent pixels (`alpha == 0`) as **click-through**, leaking clicks straight into underlying chat windows.
- In `ARMED` state, `OverlayWindow.paintEvent` fills the window with `QColor(0, 0, 0, 14)` on macOS and `QColor(0, 0, 0, 3)` on Linux/Windows — visually indistinguishable from unlocked while capturing 100% of pointer events.

### Wayland Synthetic Mouse-Enter Guard
- On Wayland compositors, mapping a fullscreen surface immediately delivers a synthetic `mouseMoveEvent` at the cursor's entry coordinates.
- `OverlayWindow` ignores move events during the first `150ms` after entering `ARMED`, anchors `_anchor_pos` on the first settled move event, and measures Euclidean delta `hypot(dx, dy)` against `mouse_threshold_px`.

### System Idle Detection Matrix
- **Linux**: `PyQt6.QtDBus` query to `org.freedesktop.ScreenSaver.GetSessionIdleTime` (KDE Plasma Wayland/X11) → `org.gnome.Mutter.IdleMonitor.GetIdletime` (GNOME) → `libXss.so.1` `XScreenSaverQueryInfo` (X11 fallback).
- **macOS**: `ApplicationServices` `CGEventSourceSecondsSinceLastEventType` → `ioreg -c IOHIDSystem` fallback.
- **Windows**: `user32.GetLastInputInfo` + `kernel32.GetTickCount64`.

### OS Session Lock Matrix
- **Linux**: `loginctl lock-session` → `qdbus6 org.freedesktop.ScreenSaver /ScreenSaver Lock` → `gdbus` → `xdg-screensaver lock`.
- **macOS**: `CGSession -suspend` → `osascript` `Ctrl+Cmd+Q` → `pmset displaysleepnow`.
- **Windows**: `ctypes.windll.user32.LockWorkStation()`.

### Webcam Warmup Pipeline (`webcam_capture.py`)
- Calling `QImageCapture.capture()` at `0ms` after `QCamera.start()` commonly yields black frames before sensor auto-exposure settles.
- `WebcamCapturer` waits for `readyForCaptureChanged(True)`, waits an additional `320ms` warmup timer (bounded by a `3.5s` safety timeout), saves the JPEG, and immediately calls `camera.stop()` to extinguish the webcam indicator LED.

---

## 5. Single-Instance IPC Wire Protocol

`ScreenProtectApp` listens on `QLocalServer` using `get_ipc_socket_name()` (`screen_protect_ipc_<user>` or `SCREEN_PROTECT_IPC_NAME`).

- **Request**: JSON object terminated/flushed by client:
  ```json
  {"cmd": "status"}
  ```
  Supported commands: `arm`, `arm_instant`, `disarm`, `demo`, `show`, `settings`, `evidence`, `status`, `quit`.
- **Response**: Single newline-delimited JSON line:
  ```json
  {"ok": true, "state": "disarmed", "unread_incidents": 0, "auto_arm_idle": true, "bluetooth_auto_arm": false, "pid": 12345}
  ```
- **Socket Lifetime**: The server flushes the response and arms a child `QTimer(sock)` (`1000ms`) rather than calling `disconnectFromServer()` synchronously, preventing client-side read race conditions and ensuring Qt auto-cancels the timer if the client closes first.

---

## 6. Headless Testing Architecture

All automated tests run under `QT_QPA_PLATFORM=offscreen` with isolated temporary directories via `SCREEN_PROTECT_DATA_DIR` and unique `SCREEN_PROTECT_IPC_NAME` sockets:
- `tests/test_state_machine.py` — state transitions, grace countdown, stealth passcode, rolling-suffix disarm, OS lock escalation.
- `tests/test_config_and_evidence.py` — procedural PNG/GIF/WAV asset generation, atomic config roundtrip, incident & photo persistence.
- `tests/test_installer.py` — isolated home/data system installation & uninstallation without touching host directories.
- `tests/test_ipc_and_cli.py` — real subprocess daemon lifecycle over `QLocalServer`/`QLocalSocket`.
- `tests/test_overlay_headless.py` — multi-stage `OverlayWindow` rendering (`ARMED` -> synthetic mouse trigger -> webcam `QPixmap` overlay -> synthetic Ghost Passcode unlock) plus `ControlWindow`, `SettingsDialog`, and `EvidenceDialog` instantiation.
