# 🔒 Security & Privacy Policy

## Threat Model & Limitations

**Screen Protect** is a user-space **Honeypot Screen Lock** designed to deter casual office tampering and catch curious coworkers red-handed. Understanding what a user-space overlay can and cannot intercept is important:

1. **What Screen Protect intercepts**:
   - Mouse clicks, wheel events, pointer movements, and printable/function keys across all monitors while the overlay holds focus.
   - `Alt+F4` / window close attempts (`closeEvent` is rejected).
2. **What OS kernels reserve (cannot be blocked by any user-space window)**:
   - Hardware Secure Attention Sequences (`Ctrl+Alt+Del` on Windows), Linux kernel virtual terminal switching (`Ctrl+Alt+F1..F12`), or compositor-level system shortcuts (`Alt+Tab`, `Meta` / `Cmd+Tab` on Wayland/macOS).
3. **How Screen Protect mitigates kernel/compositor escapes**:
   - **Focus-loss escalation (`lock_os_on_focus_loss: true`)**: If the overlay loses window focus for any reason (`Alt+Tab`, `Meta`, `Ctrl+Alt+Del`), Screen Protect immediately triggers the real OS lock screen (`loginctl lock-session` / `LockWorkStation` / `CGSession -suspend`).
   - **Tamper-limit escalation (`lock_os_on_tamper: true`)**: Repeated wrong inputs (`max_tamper_attempts = 5` default) automatically escalate to the real OS lock screen.
   - **Bottom-line rule**: Never rely on a prank/honeypot overlay as a substitute for full-disk encryption or real OS authentication against a determined physical attacker.

---

## 100% Local & Offline Privacy Guarantee

- Screen Protect makes **zero network requests** and contains **no telemetry or analytics**.
- Webcam mugshots (`evidence/photos/*.jpg`), incident logs (`evidence/incidents.json`), and `config.json` are stored strictly on your local filesystem and are only deleted when you explicitly delete them via the Evidence Gallery or filesystem.

---

## Reporting a Vulnerability

If you discover a security bypass in the overlay lock escalation or local IPC handling, please open a private security advisory on GitHub (`https://github.com/chabuuuu/screen-protect/security/advisories/new`) or email `haphuthinh332004@gmail.com` with reproduction steps (OS, display server, desktop environment).
