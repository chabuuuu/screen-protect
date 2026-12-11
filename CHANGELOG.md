# Changelog

All notable changes to **Screen Protect** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-11

### Added
- **Multi-Monitor Stealth Overlay (`overlay.py`)**: Translucent per-screen honeypot shield with configurable grace period (`grace_period_sec`) and mouse jitter threshold (`mouse_threshold_px`), plus Wayland pointer-enter settle filtering.
- **Triggered Meme Wall & Siren (`assets_gen.py`, `sound.py`)**: Procedural Vietnamese PNG memes, 6-frame animated GIF (`meme_04_siren_alert.gif`), 44.1kHz dual-tone `alarm.wav`, screen-shake, and red/blue police siren visuals.
- **Deterministic Trap State Machine (`state_machine.py`)**: Stealth Ghost Passcode (`kame`), rolling-suffix unlock in `TRIGGERED`, Secret Disarm Hotkey (`Ctrl+Alt+Shift+U`), and OS Lock escalation on focus loss or repeated tampering.
- **Webcam Capture & Evidence Gallery (`webcam_capture.py`, `evidence.py`, `ui_evidence.py`)**: Live `"CAUGHT IN 4K"` mugshot overlay via `PyQt6.QtMultimedia` (with optional `cv2` fallback) and persistent `incidents.json` gallery.
- **Auto-Arm Monitors (`platform_ops.py`, `bluetooth_monitor.py`)**: Cross-platform system idle detection and Bluetooth RSSI/disconnection proximity monitor.
- **Control Center, Settings & System Tray (`ui_control.py`, `ui_settings.py`, `app.py`)**: Single-instance `QLocalServer` IPC daemon, tray controls, and tabbed configuration UI.
- **Cross-Platform System Installer & CLI (`installer.py`, `cli.py`)**: `--install`, `--uninstall`, `--background`, `--arm`, `--arm-instant`, `--disarm`, `--demo`, `--evidence`, `--settings`, `--status`, `--quit`, plus Linux desktop env bootstrap and Conda-safe launcher fallback.
- **Full Documentation & Test Suite (`tests/`, `docs/`, `README.md`)**: 14 automated unit, headless GUI, installer, and IPC tests.
- **Procedural Default Memes (`assets_gen.py`)**: Note: default generated meme assets include 3 PNG memes and 1 animated GIF.
