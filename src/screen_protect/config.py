"""Configuration management and platform directory helpers."""

from __future__ import annotations

import getpass
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass, fields
from pathlib import Path


def get_app_data_dir() -> Path:
    """Return platform-standard application data directory."""
    env_override = os.environ.get("SCREEN_PROTECT_DATA_DIR", "").strip()
    if env_override:
        return Path(env_override).expanduser().resolve()

    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(base) / "ScreenProtect"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "ScreenProtect"

    xdg_data = os.environ.get("XDG_DATA_HOME", "").strip()
    base = Path(xdg_data).expanduser() if xdg_data else (Path.home() / ".local" / "share")
    return base / "screen_protect"


def get_ipc_socket_name() -> str:
    """Return the QLocalServer socket name for single-instance IPC."""
    env_override = os.environ.get("SCREEN_PROTECT_IPC_NAME", "").strip()
    if env_override:
        return env_override
    try:
        user = getpass.getuser()
    except Exception:
        user = "user"
    safe_user = "".join(c if c.isalnum() or c in "-_" else "_" for c in user)
    return f"screen_protect_ipc_{safe_user}"


@dataclass
class AppConfig:
    """User-configurable settings for Screen Protect."""

    arm_hotkey: str = "Ctrl+Alt+Shift+L"
    secret_disarm_hotkey: str = "Ctrl+Alt+Shift+U"
    secret_disarm_hotkey_enabled: bool = True
    ghost_passcode: str = "kame"
    passcode_timeout_sec: float = 2.0
    grace_period_sec: float = 2.0
    mouse_threshold_px: int = 15
    warning_title: str = "TÔI BIẾT BẠN LÀ AI"
    warning_subtitle: str = "Mọi hành vi táy máy của bạn đã bị ghi lại!"
    memes_dir: str = ""
    sound_enabled: bool = True
    sound_volume: float = 0.75
    webcam_enabled: bool = True
    auto_arm_idle_enabled: bool = True
    auto_arm_idle_sec: int = 60
    bluetooth_auto_arm_enabled: bool = False
    bluetooth_target_address: str = ""
    bluetooth_target_name: str = ""
    bluetooth_rssi_threshold: int = -78
    lock_os_on_tamper: bool = True
    max_tamper_attempts: int = 5
    lock_os_on_focus_loss: bool = True
    os_lock_hotkey: str = ""

    def validated(self) -> "AppConfig":
        """Clamp and normalize configuration fields to safe bounds."""
        passcode = self.ghost_passcode.strip()
        if len(passcode) < 2:
            passcode = "kame"

        return AppConfig(
            arm_hotkey=(self.arm_hotkey or "Ctrl+Alt+Shift+L").strip(),
            secret_disarm_hotkey=(self.secret_disarm_hotkey or "Ctrl+Alt+Shift+U").strip(),
            secret_disarm_hotkey_enabled=bool(self.secret_disarm_hotkey_enabled),
            ghost_passcode=passcode,
            passcode_timeout_sec=max(0.5, min(10.0, float(self.passcode_timeout_sec))),
            grace_period_sec=max(0.0, min(15.0, float(self.grace_period_sec))),
            mouse_threshold_px=max(3, min(200, int(self.mouse_threshold_px))),
            warning_title=(self.warning_title or "TÔI BIẾT BẠN LÀ AI").strip(),
            warning_subtitle=(
                self.warning_subtitle or "Mọi hành vi táy máy của bạn đã bị ghi lại!"
            ).strip(),
            memes_dir=str(self.memes_dir or "").strip(),
            sound_enabled=bool(self.sound_enabled),
            sound_volume=max(0.0, min(1.0, float(self.sound_volume))),
            webcam_enabled=bool(self.webcam_enabled),
            auto_arm_idle_enabled=bool(self.auto_arm_idle_enabled),
            auto_arm_idle_sec=max(10, min(3600, int(self.auto_arm_idle_sec))),
            bluetooth_auto_arm_enabled=bool(self.bluetooth_auto_arm_enabled),
            bluetooth_target_address=str(self.bluetooth_target_address or "").strip(),
            bluetooth_target_name=str(self.bluetooth_target_name or "").strip(),
            bluetooth_rssi_threshold=max(-100, min(-30, int(self.bluetooth_rssi_threshold))),
            lock_os_on_tamper=bool(self.lock_os_on_tamper),
            max_tamper_attempts=max(1, min(30, int(self.max_tamper_attempts))),
            lock_os_on_focus_loss=bool(self.lock_os_on_focus_loss),
            os_lock_hotkey=str(self.os_lock_hotkey or "").strip(),
        )


class ConfigManager:
    """Atomic JSON config reader/writer."""

    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir) if data_dir is not None else get_app_data_dir()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.data_dir / "config.json"
        self.config = self.load()

    def resolved_memes_dir(self) -> Path:
        """Return the configured memes directory or default `<data_dir>/memes`."""
        custom = self.config.memes_dir.strip()
        if custom:
            path = Path(custom).expanduser()
        else:
            path = self.data_dir / "memes"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def sounds_dir(self) -> Path:
        """Return `<data_dir>/sounds`."""
        path = self.data_dir / "sounds"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def load(self) -> AppConfig:
        """Load config from disk, falling back to defaults if missing or corrupt."""
        if not self.config_path.exists():
            cfg = AppConfig().validated()
            self.config = cfg
            self.save(cfg)
            return cfg

        try:
            raw = json.loads(self.config_path.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("Config JSON root must be a dict")
            valid_names = {f.name for f in fields(AppConfig)}
            filtered = {k: v for k, v in raw.items() if k in valid_names}
            cfg = AppConfig(**filtered).validated()
        except Exception:
            cfg = AppConfig().validated()

        self.config = cfg
        return cfg

    def save(self, cfg: AppConfig | None = None) -> AppConfig:
        """Validate and atomically write config.json."""
        target = (cfg if cfg is not None else self.config).validated()
        self.config = target
        self.data_dir.mkdir(parents=True, exist_ok=True)

        payload = json.dumps(asdict(target), indent=2, ensure_ascii=False)
        fd, tmp_name = tempfile.mkstemp(
            prefix=".config_", suffix=".tmp", dir=str(self.data_dir)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self.config_path)
        finally:
            if os.path.exists(tmp_name):
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

        return target
