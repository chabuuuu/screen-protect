"""CLI entrypoint and single-instance IPC client for Screen Protect."""

from __future__ import annotations

import argparse
import json
import sys

from PyQt6.QtNetwork import QLocalSocket
from PyQt6.QtWidgets import QApplication

from screen_protect.config import get_ipc_socket_name
from screen_protect.platform_ops import ensure_linux_desktop_env


def send_ipc_command(cmd: str, timeout_ms: int = 1200) -> dict | None:
    """Send a JSON IPC command to a running Screen Protect instance, or return None."""
    sock = QLocalSocket()
    sock.connectToServer(get_ipc_socket_name())
    if not sock.waitForConnected(timeout_ms):
        return None
    try:
        payload = json.dumps({"cmd": cmd}).encode("utf-8")
        sock.write(payload)
        sock.flush()
        sock.waitForBytesWritten(timeout_ms)
        buf = bytearray()
        while b"\n" not in buf:
            if sock.bytesAvailable() > 0:
                buf.extend(bytes(sock.readAll()))
                if b"\n" in buf:
                    break
            if not sock.waitForReadyRead(timeout_ms):
                break
        if sock.bytesAvailable() > 0:
            buf.extend(bytes(sock.readAll()))
        raw = buf.decode("utf-8", errors="replace").strip()
        if raw:
            return json.loads(raw)
        if cmd == "status":
            return None
        return {"ok": True}
    except Exception:
        return None
    finally:
        sock.disconnectFromServer()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="screen-protect",
        description="Screen Protect — Bẫy màn hình chống đồng nghiệp phá máy (Linux, macOS, Windows)",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--arm",
        action="store_true",
        help="Gài bẫy ngay (có thời gian ân hạn để rút tay)",
    )
    group.add_argument(
        "--arm-instant",
        action="store_true",
        help="Gài bẫy ngay lập tức không đếm ngược",
    )
    group.add_argument(
        "--disarm",
        action="store_true",
        help="Tắt bẫy đang chạy",
    )
    group.add_argument(
        "--demo",
        action="store_true",
        help="Bật chế độ xem thử màn hình Meme + Webcam + Còi báo động",
    )
    group.add_argument(
        "--show",
        action="store_true",
        help="Mở cửa sổ Bảng điều khiển",
    )
    group.add_argument(
        "--background",
        action="store_true",
        help="Chạy ngầm trên khay hệ thống (không hiện cửa sổ chính)",
    )
    group.add_argument(
        "--settings",
        action="store_true",
        help="Mở hộp thoại Cài đặt",
    )
    group.add_argument(
        "--evidence",
        action="store_true",
        help="Mở Hồ sơ kẻ gian (xem ảnh webcam & nhật ký)",
    )
    group.add_argument(
        "--status",
        action="store_true",
        help="In trạng thái JSON của tiến trình đang chạy",
    )
    group.add_argument(
        "--quit",
        action="store_true",
        help="Thoát tiến trình Screen Protect đang chạy ngầm",
    )
    group.add_argument(
        "--install",
        action="store_true",
        help="Cài đặt Screen Protect vào hệ thống (CLI, Menu, Phím tắt, Autostart)",
    )
    group.add_argument(
        "--uninstall",
        action="store_true",
        help="Gỡ cài đặt launcher, shortcut và autostart khỏi hệ thống",
    )
    parser.add_argument(
        "--no-start",
        action="store_true",
        help="Chỉ cài đặt file hệ thống khi dùng với --install, không tự khởi chạy nền",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    ensure_linux_desktop_env()
    parser = build_parser()
    args = parser.parse_args(argv)

    qt_app = QApplication.instance()
    if qt_app is None:
        qt_app = QApplication([sys.argv[0]])
        qt_app.setApplicationName("ScreenProtect")

    if args.install:
        from screen_protect.installer import install_system_integration

        info = install_system_integration(start_daemon=not args.no_start)
        print("Cài đặt Screen Protect thành công!")
        for label, key in (
            ("Lệnh CLI", "bin_path"),
            ("Desktop Menu & Shortcut", "desktop_path"),
            ("Autostart khi đăng nhập", "autostart_path"),
            ("Icon", "icon_path"),
            ("Thư mục dữ liệu", "data_dir"),
        ):
            if info.get(key):
                print(f"  • {label}: {info[key]}")
        print(f"  • Phím tắt gài bẫy (KDE): {info.get('arm_hotkey')}")
        if not args.no_start:
            if info.get("daemon_running"):
                print(
                    f"  • Tiến trình chạy ngầm: ĐANG CHẠY (PID {info.get('daemon_pid')}, trạng thái: {info.get('daemon_state')})"
                )
            else:
                print("  • Tiến trình chạy ngầm: chưa phản hồi IPC")
        return 0

    if args.uninstall:
        from screen_protect.installer import uninstall_system_integration

        info = uninstall_system_integration()
        print("Đã gỡ cài đặt tích hợp hệ thống Screen Protect:")
        for p in info.get("removed", []):
            print(f"  • Đã xóa: {p}")
        if not info.get("removed"):
            print("  • Không có tệp cài đặt nào cần xóa.")
        return 0

    if args.background:
        existing = send_ipc_command("status")
        if existing is not None:
            return 0
        from screen_protect.app import ScreenProtectApp

        controller = ScreenProtectApp(
            qt_app,
            show_window=False,
            initial_action=None,
        )
        qt_app._screen_protect_controller = controller  # type: ignore[attr-defined]
        return qt_app.exec()

    # Determine command
    cmd: str | None = None
    if args.arm:
        cmd = "arm"
    elif args.arm_instant:
        cmd = "arm_instant"
    elif args.disarm:
        cmd = "disarm"
    elif args.demo:
        cmd = "demo"
    elif args.show:
        cmd = "show"
    elif args.settings:
        cmd = "settings"
    elif args.evidence:
        cmd = "evidence"
    elif args.status:
        cmd = "status"
    elif args.quit:
        cmd = "quit"

    # Try talking to existing running daemon
    ping_cmd = cmd if cmd is not None else "show"
    existing_resp = send_ipc_command(ping_cmd)
    if existing_resp is not None:
        if args.status:
            print(json.dumps(existing_resp, ensure_ascii=False))
        return 0 if existing_resp.get("ok", True) else 1

    # No running daemon found
    if args.status or args.disarm or args.quit:
        if args.status:
            print(json.dumps({"ok": False, "running": False, "state": "stopped"}))
        return 1

    from screen_protect.app import ScreenProtectApp

    initial_action = cmd if cmd in ("arm", "arm_instant", "demo", "settings", "evidence") else None
    show_window = bool(args.show or cmd is None)
    controller = ScreenProtectApp(
        qt_app,
        show_window=show_window,
        initial_action=initial_action,
    )
    # Keep strong reference to controller for entire event loop lifetime
    qt_app._screen_protect_controller = controller  # type: ignore[attr-defined]
    return qt_app.exec()
