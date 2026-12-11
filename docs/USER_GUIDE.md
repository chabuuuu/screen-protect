# 📖 Screen Protect — User & Configuration Guide

This guide covers installation, permissions, secret unlocking, `config.json` tuning, custom memes, IPC automation, and troubleshooting across **Linux (Wayland & X11)**, **macOS**, and **Windows**.

---

## 1. Platform Setup & Permissions

### Linux (Ubuntu / Debian / Arch / Fedora)

1. **Install dependencies:**
   - Option A (system packages on Debian/Ubuntu):
     ```bash
     sudo apt install python3-pyqt6 python3-pyqt6.qtmultimedia python3-pyqt6.qtdbus python3-pil
     ```
   - Option B (`pip` in a virtual environment):
     ```bash
     pip install -r requirements.txt
     # Optional X11 global hotkeys:
     pip install pynput
     ```
2. **Install desktop integration:**
   ```bash
   ./screen-protect --install
   ```
   This installs:
   - `~/.local/bin/screen-protect` (CLI wrapper pinned to your verified Python binary)
   - `~/.local/share/applications/screen-protect.desktop` (with `X-KDE-Shortcuts=Ctrl+Alt+Shift+L`)
   - `~/.config/autostart/screen-protect.desktop` (`--background` tray daemon)
   - `~/.local/share/icons/hicolor/128x128/apps/screen-protect.png`
3. **Compositor shortcuts (GNOME / Hyprland / Sway):**
   Wayland restricts background apps from sniffing global keyboard input. Bind a compositor custom shortcut directly to:
   ```text
   ~/.local/bin/screen-protect --arm
   ```
   Example for **Hyprland** (`~/.config/hypr/hyprland.conf`):
   ```ini
   bind = CTRL ALT SHIFT, L, exec, ~/.local/bin/screen-protect --arm
   ```
   Example for **Sway** (`~/.config/sway/config`):
   ```ini
   bindsym Ctrl+Alt+Shift+l exec ~/.local/bin/screen-protect --arm
   ```

### macOS

1. Install Python 3.10+ and dependencies (`pip install -r requirements.txt`).
2. Run `python3 -m screen_protect --install` to add the CLI wrapper and `~/Library/LaunchAgents/com.screenprotect.agent.plist`.
3. **Grant permissions** in **System Settings → Privacy & Security**:
   - **Camera**: required for intruder mugshots (`webcam_enabled: true`).
   - **Accessibility** (if using `pynput` global hotkeys or AppleScript lock fallback).
4. Recommended shortcut setup: Open **Shortcuts.app** → create a shortcut with **Run Shell Script** running `~/.local/bin/screen-protect --arm`, then bind a keyboard shortcut under shortcut details.

### Windows 10 / 11

1. Install Python 3.10+ and `pip install -r requirements.txt`.
2. Run `python -m screen_protect --install` to register the CLI wrapper and Startup folder autostart (`ScreenProtect.cmd`).
3. Native Win32 `RegisterHotKey` registers `Ctrl+Alt+Shift+L` (Arm) and `Ctrl+Alt+Shift+U` (Secret Disarm) automatically without extra packages.

---

## 2. How Unlocking Works (Ghost Passcode & Secret Hotkey)

Screen Protect has two independent secret unlock mechanisms so you never trap yourself:

### A. Ghost Passcode (Default: `kame`)
- **In `ARMED` (stealth glass active, nobody touched the machine):**
  - Type `kame` (case-insensitive) within `passcode_timeout_sec` (`2.0s`) per keystroke and without moving the mouse.
  - Because every character matches a valid prefix (`k` → `ka` → `kam` → `kame`), the stealth overlay disappears silently **without ever showing the meme**.
  - Typing any wrong character (e.g. `x` or `kz`), clicking, scrolling, or letting the timeout expire triggers the meme immediately.
- **In `TRIGGERED` (meme wall already visible):**
  - Type `kame` at any time. Screen Protect tracks a **rolling suffix** and protects valid prefix keystrokes from incrementing `tamper_count`.
  - Even if a coworker already mashed 4 wrong keys (`max_tamper_attempts = 5`), you can still type `kame` cleanly without tripping the OS lock!

### B. Secret Disarm Hotkey (Default: `Ctrl+Alt+Shift+U`)
- Works in both `ARMED` and `TRIGGERED` states.
- Modifier-only keys (`Ctrl`, `Alt`, `Shift`, `Meta`) never trigger the trap on their own while `ARMED`; they wait up to `passcode_timeout_sec` so you can finish pressing the chord.

---

## 3. Configuration Reference (`config.json`)

All settings can be edited in the **Settings** dialog (`screen-protect --settings`) or directly in `config.json`.

### Data Directory Locations

| OS | Default Data Directory (`<data_dir>`) |
| :--- | :--- |
| **Linux** | `$XDG_DATA_HOME/screen_protect` or `~/.local/share/screen_protect` |
| **macOS** | `~/Library/Application Support/ScreenProtect` |
| **Windows** | `%APPDATA%\ScreenProtect` |

> Tip: Override the data directory and IPC socket name at any time with environment variables `SCREEN_PROTECT_DATA_DIR` and `SCREEN_PROTECT_IPC_NAME`.

### Full `config.json` Keys

| Key | Type | Default | Bounds / Notes |
| :--- | :--- | :--- | :--- |
| `arm_hotkey` | `string` | `"Ctrl+Alt+Shift+L"` | Global arm shortcut (Win32 / X11 `pynput` / KDE `.desktop`) |
| `secret_disarm_hotkey` | `string` | `"Ctrl+Alt+Shift+U"` | Secret chord to disarm from `ARMED` or `TRIGGERED` |
| `secret_disarm_hotkey_enabled` | `bool` | `true` | Enable/disable secret disarm chord |
| `ghost_passcode` | `string` | `"kame"` | Minimum length `2`; matched case-insensitively |
| `passcode_timeout_sec` | `float` | `2.0` | `0.5` – `10.0` seconds between passcode characters |
| `grace_period_sec` | `float` | `2.0` | `0.0` – `15.0` seconds countdown before stealth glass locks |
| `mouse_threshold_px` | `int` | `15` | `3` – `200` pixels before mouse motion triggers trap |
| `warning_title` | `string` | Built-in localized headline | Built-in localized "I KNOW WHO YOU ARE" headline (fully customizable) |
| `warning_subtitle` | `string` | Built-in subtitle | Built-in warning subtitle (fully customizable) |
| `memes_dir` | `string` | `""` | Custom memes folder; empty uses `<data_dir>/memes` |
| `sound_enabled` | `bool` | `true` | Play looping siren on trigger |
| `sound_volume` | `float` | `0.75` | `0.0` – `1.0` audio volume |
| `webcam_enabled` | `bool` | `true` | Capture mugshot on trigger |
| `auto_arm_idle_enabled` | `bool` | `true` | Auto-arm when user forgets to lock |
| `auto_arm_idle_sec` | `int` | `60` | `10` – `3600` seconds of OS inactivity before auto-arm |
| `bluetooth_auto_arm_enabled` | `bool` | `false` | Auto-arm when paired device disconnects or RSSI drops |
| `bluetooth_target_address` | `string` | `""` | Bluetooth MAC / Device ID |
| `bluetooth_target_name` | `string` | `""` | Friendly device name |
| `bluetooth_rssi_threshold` | `int` | `-78` | `-100` to `-30` dBm; 2 consecutive weak checks trigger arm |
| `lock_os_on_tamper` | `bool` | `true` | Escalate to real OS lock on repeated wrong inputs |
| `max_tamper_attempts` | `int` | `5` | `1` – `30` tamper actions before OS lock |
| `lock_os_on_focus_loss` | `bool` | `true` | Escalate to OS lock if overlay loses focus (`Alt+Tab` / `Meta`) |

---

## 4. Custom Memes & Alarm Audio

- **Memes**: Drop any `.png`, `.jpg`, `.jpeg`, `.webp`, or animated `.gif` files into `<data_dir>/memes/` (or set a custom `memes_dir` in Settings). Screen Protect picks one at random each time the trap triggers without repeating the previous meme back-to-back.
- **Alarm Sound**: Replace `<data_dir>/sounds/alarm.wav` with any custom `.wav` file if you want a custom siren or voice line.

---

## 5. Evidence Gallery

Every trigger creates a record in `<data_dir>/evidence/incidents.json` and saves the captured photo (if available) under `<data_dir>/evidence/photos/`.
- When you disarm after an intrusion, Screen Protect shows a tray alert and quick popup to open the gallery.
- Open anytime via `screen-protect --evidence` or from the System Tray menu.

---

## 6. Troubleshooting

1. **`ModuleNotFoundError: No module named 'PyQt6'` when Conda or a virtualenv is active**
   - The repo launcher (`./screen-protect`) automatically falls back to `/usr/bin/python3` if `PyQt6` isn't installed in your active `PATH` Python, and `--install` pins `~/.local/bin/screen-protect` to the verified Python binary.
2. **Wayland global hotkey doesn't fire when pressed**
   - Wayland compositors ignore background X11-style hotkey hooks. Bind `~/.local/bin/screen-protect --arm` in your DE/compositor settings, or on KDE Plasma re-run `--install` and check **System Settings → Shortcuts → Screen Protect**.
3. **Webcam is not detected or captures a black photo**
   - Verify no other video call app holds exclusive camera access, and ensure `webcam_enabled` is `true`. On Linux V4L2, confirm your user is in the `video` group (`groups $USER`). On macOS, check Camera privacy permissions.
4. **Bluetooth auto-arm triggers while still at desk**
   - Lower `bluetooth_rssi_threshold` (e.g., from `-78` to `-88` dBm) in Settings, or use System Idle Auto-Arm if your phone sleeps its Bluetooth connection aggressively.
