# 🤝 Contributing to Screen Protect

Contributions, bug reports, custom meme packs, and platform improvements are very welcome!

---

## Development Setup

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/<your-username>/screen-protect.git
   cd screen-protect
   ```
2. Install dependencies in a virtual environment (or use system PyQt6 + Pillow on Linux):
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate   # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   pip install -e .
   ```
3. Run the full test suite before making changes:
   ```bash
   QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 -m unittest discover -s tests -v
   ```

---

## Architecture & Coding Guidelines

- **Keep `TrapStateMachine` pure and deterministic**: State transitions in `src/screen_protect/state_machine.py` must remain decoupled from concrete widgets/OS side effects so every transition can be unit-tested headlessly.
- **Headless safety**: Any new OS/D-Bus/audio/camera integration must fail gracefully when running under `QT_QPA_PLATFORM=offscreen` or in environments without a camera, audio server, or display daemon.
- **Zero click-through overlays**: Never use `alpha=0` on `OverlayWindow` when `ARMED`; keep the minimal OS-safe opacity (`3` on Linux/Windows, `14` on macOS).
- **Test isolation**: Always use `tempfile.TemporaryDirectory()` plus `SCREEN_PROTECT_DATA_DIR` / `SCREEN_PROTECT_IPC_NAME` overrides (or `home_dir=` / `data_dir=` parameters) so tests never mutate the developer's live user directories.

---

## Pull Request Checklist

- [ ] Added or updated unit/integration tests under `tests/` for your change.
- [ ] All tests pass under `QT_QPA_PLATFORM=offscreen PYTHONPATH=src python3 -m unittest discover -s tests -v`.
- [ ] Updated `README.md` / `README.vi.md` / `docs/` if CLI flags, config keys, or shortcuts changed.
- [ ] No hardcoded personal paths, credentials, or local artifacts (`__pycache__`, `evidence/`).
