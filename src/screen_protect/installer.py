"""Cross-platform system installer & uninstaller for Screen Protect."""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
import time
from pathlib import Path

from PyQt6.QtGui import QGuiApplication

from screen_protect.assets_gen import create_shield_icon, ensure_default_assets
from screen_protect.cli import send_ipc_command
from screen_protect.config import ConfigManager, get_app_data_dir


def _copy_runtime_package(data_dir: Path) -> Path:
    """Copy `screen_protect` package into `<data_dir>/runtime/screen_protect`."""
    src_pkg = Path(__file__).resolve().parent
    runtime_root = data_dir / "runtime"
    dst_pkg = runtime_root / "screen_protect"
    runtime_root.mkdir(parents=True, exist_ok=True)
    if src_pkg.resolve() != dst_pkg.resolve():
        shutil.copytree(
            src_pkg,
            dst_pkg,
            dirs_exist_ok=True,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo"),
        )
    return runtime_root


def _resolve_python_for_wrapper() -> str:
    """Return absolute path of the verified Python interpreter (with PyQt6)."""
    return str(Path(sys.executable).resolve())


def _write_unix_wrapper(bin_path: Path, runtime_root: Path, fallback_src: Path) -> None:
    python_exe = _resolve_python_for_wrapper()
    bin_path.parent.mkdir(parents=True, exist_ok=True)
    content = (
        f"#!{python_exe}\n"
        '"""Installed launcher for Screen Protect."""\n\n'
        "from __future__ import annotations\n\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        f"RUNTIME_ROOT = Path({repr(str(runtime_root))})\n"
        f"FALLBACK_SRC = Path({repr(str(fallback_src))})\n"
        "for candidate in (RUNTIME_ROOT, FALLBACK_SRC):\n"
        "    if candidate.exists() and str(candidate) not in sys.path:\n"
        "        sys.path.insert(0, str(candidate))\n\n"
        "from screen_protect.cli import main\n\n"
        'if __name__ == "__main__":\n'
        "    raise SystemExit(main())\n"
    )
    bin_path.write_text(content, encoding="utf-8")
    bin_path.chmod(0o755)


def _save_app_icon(icon_path: Path) -> None:
    icon_path.parent.mkdir(parents=True, exist_ok=True)
    owned_app = False
    if QGuiApplication.instance() is None:
        _ = QGuiApplication([sys.argv[0]])
        owned_app = True
    try:
        icon = create_shield_icon("#4f46e5")
        pix = icon.pixmap(128, 128)
        pix.save(str(icon_path), "PNG")
    finally:
        if owned_app:
            pass


def _refresh_linux_desktop_caches(apps_dir: Path) -> None:
    for tool_cmd in (
        ["kbuildsycoca6"],
        ["update-desktop-database", str(apps_dir)],
    ):
        exe = shutil.which(tool_cmd[0])
        if exe:
            try:
                subprocess.run(
                    [exe, *tool_cmd[1:]],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=8,
                    check=False,
                )
            except Exception:
                pass


def _start_background_daemon(bin_path: Path) -> dict:
    # Gracefully stop an older instance so the newly installed runtime takes over
    if send_ipc_command("status", timeout_ms=400) is not None:
        send_ipc_command("quit", timeout_ms=600)
        time.sleep(0.35)

    cmd = [str(bin_path), "--background"]
    if sys.platform == "win32":
        creationflags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
        )
    else:
        subprocess.Popen(
            cmd,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    for _ in range(20):
        time.sleep(0.2)
        status = send_ipc_command("status", timeout_ms=400)
        if status is not None and status.get("ok") and status.get("pid") is not None:
            return {
                "daemon_running": True,
                "daemon_pid": status.get("pid"),
                "daemon_state": status.get("state"),
            }

    return {"daemon_running": False, "daemon_pid": None, "daemon_state": None}


def install_system_integration(
    home_dir: Path | None = None,
    data_dir: Path | None = None,
    start_daemon: bool = True,
) -> dict:
    """Install Screen Protect CLI, desktop entry, icon, autostart, and launch daemon."""
    is_real_host = home_dir is None
    home = Path(home_dir).expanduser().resolve() if home_dir is not None else Path.home()
    resolved_data = (
        Path(data_dir).expanduser().resolve()
        if data_dir is not None
        else get_app_data_dir()
    )
    resolved_data.mkdir(parents=True, exist_ok=True)

    cfg_mgr = ConfigManager(resolved_data)
    cfg = cfg_mgr.config
    ensure_default_assets(resolved_data)
    runtime_root = _copy_runtime_package(resolved_data)
    fallback_src = Path(__file__).resolve().parents[1]

    installed_files: dict[str, str] = {"runtime_dir": str(runtime_root), "data_dir": str(resolved_data)}

    if sys.platform.startswith("linux"):
        bin_path = home / ".local" / "bin" / "screen-protect"
        _write_unix_wrapper(bin_path, runtime_root, fallback_src)
        installed_files["bin_path"] = str(bin_path)

        icon_path = home / ".local" / "share" / "icons" / "hicolor" / "128x128" / "apps" / "screen-protect.png"
        _save_app_icon(icon_path)
        installed_files["icon_path"] = str(icon_path)

        apps_dir = home / ".local" / "share" / "applications"
        apps_dir.mkdir(parents=True, exist_ok=True)
        desktop_path = apps_dir / "screen-protect.desktop"
        desktop_content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Screen Protect (Bẫy Đồng Nghiệp)\n"
            "GenericName=Honeypot Screen Lock\n"
            "Comment=Bẫy màn hình chống đồng nghiệp táy máy khi quên khóa máy\n"
            f'Exec="{bin_path}" --show\n'
            f"Icon={icon_path}\n"
            "Terminal=false\n"
            "StartupNotify=false\n"
            "Categories=Utility;Security;Qt;\n"
            "Keywords=lock;screen;meme;honeypot;protect;\n"
            "Actions=ArmTrap;DemoTrap;Evidence;\n\n"
            "[Desktop Action ArmTrap]\n"
            "Name=Gài bẫy ngay (Đi vệ sinh)\n"
            f'Exec="{bin_path}" --arm\n'
            f"X-KDE-Shortcuts={cfg.arm_hotkey}\n\n"
            "[Desktop Action DemoTrap]\n"
            "Name=Xem thử màn hình Meme (Demo)\n"
            f'Exec="{bin_path}" --demo\n\n'
            "[Desktop Action Evidence]\n"
            "Name=Mở Hồ sơ kẻ gian\n"
            f'Exec="{bin_path}" --evidence\n'
        )
        desktop_path.write_text(desktop_content, encoding="utf-8")
        installed_files["desktop_path"] = str(desktop_path)

        autostart_dir = home / ".config" / "autostart"
        autostart_dir.mkdir(parents=True, exist_ok=True)
        autostart_path = autostart_dir / "screen-protect.desktop"
        autostart_content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=Screen Protect Background Daemon\n"
            "Comment=Chạy ngầm Screen Protect trên khay hệ thống\n"
            f'Exec="{bin_path}" --background\n'
            f"Icon={icon_path}\n"
            "Terminal=false\n"
            "StartupNotify=false\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
        autostart_path.write_text(autostart_content, encoding="utf-8")
        installed_files["autostart_path"] = str(autostart_path)

        if is_real_host:
            _refresh_linux_desktop_caches(apps_dir)

    elif sys.platform == "darwin":
        bin_path = home / ".local" / "bin" / "screen-protect"
        _write_unix_wrapper(bin_path, runtime_root, fallback_src)
        installed_files["bin_path"] = str(bin_path)

        launch_agents = home / "Library" / "LaunchAgents"
        launch_agents.mkdir(parents=True, exist_ok=True)
        plist_path = launch_agents / "com.screenprotect.agent.plist"
        plist_data = {
            "Label": "com.screenprotect.agent",
            "ProgramArguments": [str(bin_path), "--background"],
            "RunAtLoad": True,
            "KeepAlive": False,
        }
        with plist_path.open("wb") as fh:
            plistlib.dump(plist_data, fh)
        installed_files["autostart_path"] = str(plist_path)

    else:  # Windows
        bin_dir = home / ".local" / "bin"
        bin_dir.mkdir(parents=True, exist_ok=True)
        bin_path = bin_dir / "screen-protect.cmd"
        python_exe = _resolve_python_for_wrapper()
        bin_path.write_text(
            f'@echo off\r\nset "PYTHONPATH={runtime_root};%PYTHONPATH%"\r\n"{python_exe}" -m screen_protect %*\r\n',
            encoding="utf-8",
        )
        installed_files["bin_path"] = str(bin_path)

        appdata = (
            (home / "AppData" / "Roaming")
            if not is_real_host
            else Path(os.environ.get("APPDATA") or (home / "AppData" / "Roaming"))
        )
        startup_dir = appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        startup_dir.mkdir(parents=True, exist_ok=True)
        startup_cmd = startup_dir / "ScreenProtect.cmd"
        startup_cmd.write_text(
            f'@echo off\r\nstart "" /B "{bin_path}" --background\r\n',
            encoding="utf-8",
        )
        installed_files["autostart_path"] = str(startup_cmd)

    daemon_info = {"daemon_running": False, "daemon_pid": None, "daemon_state": None}
    if start_daemon:
        daemon_info = _start_background_daemon(Path(installed_files["bin_path"]))

    return {
        "ok": True,
        "platform": sys.platform,
        "arm_hotkey": cfg.arm_hotkey,
        **installed_files,
        **daemon_info,
    }


def uninstall_system_integration(
    home_dir: Path | None = None,
    data_dir: Path | None = None,
) -> dict:
    """Remove installed launchers, icons, autostart entries, and runtime copy (preserves config & evidence)."""
    is_real_host = home_dir is None
    home = Path(home_dir).expanduser().resolve() if home_dir is not None else Path.home()
    resolved_data = (
        Path(data_dir).expanduser().resolve()
        if data_dir is not None
        else get_app_data_dir()
    )

    if is_real_host:
        send_ipc_command("quit", timeout_ms=500)

    removed: list[str] = []
    candidates = [
        home / ".local" / "bin" / "screen-protect",
        home / ".local" / "bin" / "screen-protect.cmd",
        home / ".local" / "share" / "icons" / "hicolor" / "128x128" / "apps" / "screen-protect.png",
        home / ".local" / "share" / "applications" / "screen-protect.desktop",
        home / ".config" / "autostart" / "screen-protect.desktop",
        home / "Library" / "LaunchAgents" / "com.screenprotect.agent.plist",
    ]
    if sys.platform == "win32":
        appdata = (
            (home / "AppData" / "Roaming")
            if not is_real_host
            else Path(os.environ.get("APPDATA") or (home / "AppData" / "Roaming"))
        )
        candidates.append(
            appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "ScreenProtect.cmd"
        )

    for path in candidates:
        if path.exists():
            try:
                path.unlink()
                removed.append(str(path))
            except OSError:
                pass

    runtime_dir = resolved_data / "runtime"
    if runtime_dir.exists():
        shutil.rmtree(runtime_dir, ignore_errors=True)
        removed.append(str(runtime_dir))

    if is_real_host and sys.platform.startswith("linux"):
        _refresh_linux_desktop_caches(home / ".local" / "share" / "applications")

    return {"ok": True, "removed": removed}
