"""Cross-platform Bluetooth proximity monitor for auto-arming when leaving the desk."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import time

from PyQt6.QtCore import QObject, QThread, pyqtSignal


def scan_bluetooth_devices() -> list[dict]:
    """Return a list of known/paired Bluetooth devices with connection & RSSI info."""
    if sys.platform.startswith("linux") and shutil.which("bluetoothctl"):
        return _scan_linux_bluetoothctl()
    if sys.platform == "darwin" and shutil.which("system_profiler"):
        return _scan_macos_bluetooth()
    if sys.platform == "win32":
        return _scan_windows_bluetooth()
    return []


def _scan_linux_bluetoothctl() -> list[dict]:
    devices: list[dict] = []
    try:
        out = subprocess.check_output(
            ["bluetoothctl", "devices"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
    except Exception:
        return devices

    for line in out.splitlines():
        m = re.match(r"^Device\s+([0-9A-Fa-f:]{17})\s+(.+)$", line.strip())
        if not m:
            continue
        addr, name = m.group(1), m.group(2).strip()
        info = _get_linux_device_info(addr)
        devices.append(
            {
                "address": addr,
                "name": name,
                "connected": info.get("connected", False),
                "rssi": info.get("rssi"),
            }
        )
    return devices


def _get_linux_device_info(address: str) -> dict:
    connected = False
    rssi: int | None = None
    try:
        out = subprocess.check_output(
            ["bluetoothctl", "info", address],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3,
        )
        for line in out.splitlines():
            s = line.strip()
            if s.startswith("Connected:"):
                connected = s.split(":", 1)[1].strip().lower() == "yes"
            elif s.startswith("RSSI:"):
                m = re.search(r"(-?\d+)", s)
                if m:
                    rssi = int(m.group(1))
    except Exception:
        pass
    return {"connected": connected, "rssi": rssi}


def _scan_macos_bluetooth() -> list[dict]:
    devices: list[dict] = []
    try:
        out = subprocess.check_output(
            ["system_profiler", "SPBluetoothDataType", "-json"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        data = json.loads(out)
        bt_items = data.get("SPBluetoothDataType", [])
        for section in bt_items:
            for key in ("device_connected", "device_not_connected"):
                entries = section.get(key, [])
                if not isinstance(entries, list):
                    continue
                is_conn = key == "device_connected"
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    for dev_name, props in entry.items():
                        if not isinstance(props, dict):
                            continue
                        addr = str(props.get("device_address", dev_name))
                        rssi_raw = props.get("device_rssi")
                        rssi = int(rssi_raw) if rssi_raw is not None else None
                        devices.append(
                            {
                                "address": addr,
                                "name": str(dev_name),
                                "connected": is_conn,
                                "rssi": rssi,
                            }
                        )
    except Exception:
        pass
    return devices


def _scan_windows_bluetooth() -> list[dict]:
    devices: list[dict] = []
    ps_cmd = (
        "Get-PnpDevice -Class Bluetooth | "
        "Select-Object FriendlyName,InstanceId,Status | ConvertTo-Json"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
        )
        parsed = json.loads(out) if out.strip() else []
        if isinstance(parsed, dict):
            parsed = [parsed]
        for item in parsed:
            if not isinstance(item, dict):
                continue
            name = str(item.get("FriendlyName") or "").strip()
            iid = str(item.get("InstanceId") or "").strip()
            status = str(item.get("Status") or "").strip().lower()
            if name:
                devices.append(
                    {
                        "address": iid or name,
                        "name": name,
                        "connected": status == "ok",
                        "rssi": None,
                    }
                )
    except Exception:
        pass
    return devices


class BluetoothProximityMonitor(QThread):
    """Polls target Bluetooth device and emits `proximity_lost` when user walks away."""

    proximity_lost = pyqtSignal(str)
    device_status_updated = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._running = False
        self.enabled = False
        self.target_address = ""
        self.target_name = ""
        self.rssi_threshold = -78
        self._cooldown_until = 0.0
        self._away_streak = 0

    def configure(
        self,
        enabled: bool,
        address: str,
        name: str,
        rssi_threshold: int,
    ) -> None:
        self.enabled = bool(enabled and address.strip())
        self.target_address = address.strip()
        self.target_name = name.strip() or address.strip()
        self.rssi_threshold = int(rssi_threshold)
        self._away_streak = 0

    def notify_disarmed(self, cooldown_sec: float = 30.0) -> None:
        self._cooldown_until = time.monotonic() + cooldown_sec
        self._away_streak = 0

    def stop(self) -> None:
        self._running = False
        self.wait(2000)

    def run(self) -> None:
        self._running = True
        while self._running:
            for _ in range(60):
                if not self._running:
                    return
                time.sleep(0.1)

            if not self.enabled or not self.target_address:
                continue
            if time.monotonic() < self._cooldown_until:
                continue

            status = self._check_target()
            if status is None:
                continue

            connected, rssi = status
            is_away = (not connected) or (
                rssi is not None and rssi < self.rssi_threshold
            )

            if is_away:
                self._away_streak += 1
                detail = (
                    f"Mất kết nối {self.target_name}"
                    if not connected
                    else f"Tín hiệu {self.target_name} yếu ({rssi} dBm)"
                )
                self.device_status_updated.emit(detail)
                if self._away_streak >= 2:
                    self._away_streak = 0
                    self._cooldown_until = time.monotonic() + 20.0
                    self.proximity_lost.emit(detail)
            else:
                self._away_streak = 0
                rssi_txt = f" ({rssi} dBm)" if rssi is not None else ""
                self.device_status_updated.emit(f"Gần {self.target_name}{rssi_txt}")

    def _check_target(self) -> tuple[bool, int | None] | None:
        if sys.platform.startswith("linux") and shutil.which("bluetoothctl"):
            info = _get_linux_device_info(self.target_address)
            return info["connected"], info["rssi"]

        devices = scan_bluetooth_devices()
        for dev in devices:
            if dev["address"].lower() == self.target_address.lower():
                return bool(dev["connected"]), dev.get("rssi")
        return False, None
