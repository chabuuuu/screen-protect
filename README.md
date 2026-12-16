# 🛡️ Screen Protect — Honeypot Screen Lock

[![CI](https://github.com/chabuuuu/screen-protect/actions/workflows/ci.yml/badge.svg)](https://github.com/chabuuuu/screen-protect/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Platforms](https://img.shields.io/badge/Platforms-Linux%20(Wayland%2FX11)%20%7C%20macOS%20%7C%20Windows-indigo.svg)](#installation--quick-start)

A cross-platform **Honeypot Screen Lock** for **Linux (Wayland & X11), macOS, and Windows** that catches nosy coworkers when you step away from your desk — before they can send a single prank message in your chat apps.

---

## 🎯 The Problem vs. The Honeypot Solution

- **The Problem:** You step away for two minutes and forget to lock your screen (or want to catch a coworker red-handed). If a naive prank tool waits until the first keypress to pop up a window, that first `Enter` key or mouse click **already leaked into Slack, Discord, or Zalo**.
- **The Honeypot Solution:** When armed, **Screen Protect** gives you a 2-second grace period to take your hands off the keyboard, then places a **near-invisible, always-on-top glass shield across every monitor**. Your desktop looks completely unlocked, yet **100% of clicks, scrolls, mouse movements, and stray keystrokes are intercepted at millisecond zero**.

```mermaid
stateDiagram-v2
    [*] --> DISARMED
    DISARMED --> ARMING : Arm hotkey / CLI --arm / Tray
    DISARMED --> ARMED : Idle timeout / Bluetooth away / --arm-instant
    ARMING --> DISARMED : Cancel (Esc / Cancel button)
    ARMING --> ARMED : Grace period expires (2.0s)
    ARMED --> DISARMED : Ghost Passcode ("kame") or Secret Hotkey
    ARMED --> TRIGGERED : Click / Wheel / Mouse >= 15px / Wrong Key / Focus lost
    TRIGGERED --> DISARMED : Ghost Passcode or Secret Hotkey
    TRIGGERED --> OS_LOCK : Further wrong key or click with shortcut / Max attempts / Focus lost
```

---

## ✨ Key Features

- **Stealth Multi-Monitor Transparent Overlay**: Covers every connected display (including hot-plugged monitors) with an imperceptible capture shield (`alpha=3` on Linux/Windows, `alpha=14` on macOS so the OS never passes clicks through) plus configurable mouse jitter tolerance (`15px` default) to prevent false triggers from desk vibrations.
- **Instant Meme Wall ("I KNOW WHO YOU ARE") + Police Siren**: Any unauthorized interaction switches the glass shield into a flashing red/blue forensic meme wall with customizable headline text, screen-shake, rotating static images + animated `.gif` memes (4 built-in procedural assets included), and a toggleable `alarm.wav` siren.
- **Ghost Passcode & Secret Disarm Hotkey**:
  - **Untampered (`ARMED`)**: Type your secret Ghost Passcode (default `kame`) and the shield vanishes silently without ever showing a meme.
  - **Already Triggered (`TRIGGERED`)**: Type your Ghost Passcode (matched as a rolling suffix without incrementing the tamper counter) or press your secret hotkey (`Ctrl+Alt+Shift+U`) to disarm and inspect the incident.
- **Webcam Mugshot (`CAUGHT IN 4K`) & Evidence Gallery**: Captures a photo via `PyQt6.QtMultimedia` (with optional `opencv-python` fallback) on trigger, displays it live next to the meme, logs timestamps and tamper keystrokes into `incidents.json`, and alerts you when you return.
- **Forgot-to-Lock Auto-Arm**:
  - **System Idle Timer**: Automatically arms stealth mode after `60s` of inactivity (Wayland D-Bus `ScreenSaver` / `Mutter.IdleMonitor`, X11 `libXss`, Windows `GetLastInputInfo`, macOS `CGEventSourceSecondsSinceLastEventType`).
  - **Bluetooth Proximity**: Optionally monitors your phone or headphones and auto-arms when you walk away from your desk.
- **Anti-Bypass OS Lock Escalation**: Blocks `Alt+F4` / window close, detects window focus loss (`Alt+Tab`, `Meta`), counts repeated tampering (`5` wrong attempts default), and can lock the real OS session after the warning (`loginctl` / `LockWorkStation` / `CGSession`).

### Lock after the warning

In **Settings → Tự Động & Bảo Vệ**, set **Phím tắt khóa OS** to the shortcut your OS
already uses to lock the session. Click **Ghi phím** and press the chord to
record it. On macOS and Windows, choose **Dùng phím mặc định** to fill in the
system lock shortcut without pressing it. Other reserved chords can be typed
into the field. Examples include `Command+Ctrl+Q` on macOS,
`Win+L` on Windows, and `Super+L` on desktops where that shortcut locks the session.
The first unauthorized interaction shows the warning. A subsequent wrong key
or click requests the OS lock. Holding down the first key does not count as a
second press. The secret passcode and secret disarm shortcut still work. Leave the field empty to use the
existing tamper threshold and focus-loss settings.

macOS locks the session directly for `Command+Ctrl+Q`. Other chords use System
Events and may require Accessibility and Automation permissions. Windows uses its native lock for `Win+L` and
requires the optional `hotkeys` package extra to send other chords. Linux uses
`xdotool` under X11. On Wayland, or when sending the shortcut fails, the app
uses the existing platform lock methods. Successfully sending a shortcut does
not confirm that the configured key is bound to a lock action.

---

## 🚀 Installation & Quick Start

### 1. From Source (Recommended for Desktop Integration)

```bash
git clone https://github.com/chabuuuu/screen-protect.git
cd screen-protect
pip install -r requirements.txt
```

Install system-wide for your user (adds `screen-protect` to `~/.local/bin`, desktop menu entry, shield icon, KDE shortcut `Ctrl+Alt+Shift+L`, login autostart, and starts the background tray daemon):

```bash
python3 -m screen_protect --install
# Or on Linux using the included launcher:
./screen-protect --install
```

To run directly without installing into your system launcher:

```bash
python3 -m screen_protect --show
```

### 2. Via `pip`

```bash
pip install .
# Optional extras:
pip install ".[hotkeys]"          # Global hotkeys on X11 / macOS via pynput
pip install ".[webcam-fallback]"  # OpenCV webcam fallback
```

---

## ⌨️ Binding Global Shortcuts by OS

| Platform | How Global Arming Works |
| :--- | :--- |
| **Linux (KDE Plasma Wayland)** | `--install` registers `X-KDE-Shortcuts=Ctrl+Alt+Shift+L` in `~/.local/share/applications/screen-protect.desktop`. |
| **Linux (GNOME / Hyprland / Sway)** | Bind a Custom Shortcut in your compositor/DE settings to `~/.local/bin/screen-protect --arm`. |
| **Linux (X11)** | Install `pynput` (`pip install pynput`) for built-in `Ctrl+Alt+Shift+L`, or bind `~/.local/bin/screen-protect --arm`. |
| **macOS** | Open **Shortcuts.app** → **Run Shell Script** → `~/.local/bin/screen-protect --arm` and assign a keyboard shortcut (grant Accessibility & Camera permissions when prompted). |
| **Windows 10/11** | Native Win32 `RegisterHotKey` (`Ctrl+Alt+Shift+L` & `Ctrl+Alt+Shift+U`) works out-of-the-box. |

---

## 🛠️ CLI & IPC Reference

Screen Protect uses a single-instance `QLocalServer` daemon. Calling CLI commands forwards instant actions to the running tray instance:

| Flag | Description |
| :--- | :--- |
| `--show` | Open the Control Center dashboard |
| `--background` | Start silently in the System Tray (used by login autostart) |
| `--arm` | Arm the honeypot trap with the configured grace countdown |
| `--arm-instant` | Arm immediately with zero countdown |
| `--disarm` | Disarm an active trap or warning screen |
| `--demo` | Trigger an instant Demo preview (Meme + Webcam + Siren) |
| `--evidence` | Open the Evidence Gallery |
| `--settings` | Open the tabbed Settings dialog |
| `--status` | Print live daemon JSON status (`state`, `unread_incidents`, `pid`, etc.) |
| `--quit` | Shut down the background daemon cleanly |
| `--install` | Install CLI wrapper, desktop menu/autostart, icon, and launch daemon |
| `--uninstall` | Remove system integration files (preserves `config.json` & `evidence/`) |

---

## 📚 Documentation

- **[User & Configuration Guide](docs/USER_GUIDE.md)** — OS setup, all 22 `config.json` keys, custom memes/audio, IPC scripting, and troubleshooting.
- **[Architecture & Internals](docs/ARCHITECTURE.md)** — State machine rules, Wayland/macOS/Windows overlay engineering, and IPC protocol.
- **[Contributing Guide](CONTRIBUTING.md)** — Development setup, running the headless test suite, and PR checklist.
- **[Security & Privacy Policy](SECURITY.md)** — Threat model, OS lock escalation guarantees, and 100% offline local storage.
- **[Changelog](CHANGELOG.md)** — Release history.

---

## 🧪 Running Tests

All unit, headless GUI, installer, and IPC tests run without a physical display via Qt's `offscreen` platform plugin:

```bash
QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 -m unittest discover -s tests -v
```

---

## 📄 License

Released under the **[MIT License](LICENSE)** © 2026 Ha Phu Thinh.
