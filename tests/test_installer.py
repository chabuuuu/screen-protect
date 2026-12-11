"""Tests for system installation and uninstallation in isolated directories."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from screen_protect.installer import (
    install_system_integration,
    uninstall_system_integration,
)

_APP = QApplication.instance() or QApplication(sys.argv[:1])


class InstallerTests(unittest.TestCase):
    def test_install_and_uninstall_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tmp_home = root / "home"
            tmp_data = root / "data"
            tmp_home.mkdir()
            tmp_data.mkdir()

            info = install_system_integration(
                home_dir=tmp_home,
                data_dir=tmp_data,
                start_daemon=False,
            )
            self.assertTrue(info["ok"])

            bin_path = Path(info["bin_path"])
            self.assertTrue(bin_path.exists())
            self.assertTrue((tmp_data / "runtime" / "screen_protect" / "cli.py").exists())
            self.assertTrue((tmp_data / "config.json").exists())

            if sys.platform.startswith("linux"):
                self.assertTrue(os.access(bin_path, os.X_OK))
                first_line = bin_path.read_text(encoding="utf-8").splitlines()[0]
                self.assertTrue(first_line.startswith("#!"))
                self.assertTrue(Path(first_line[2:]).exists())

                icon_path = tmp_home / ".local" / "share" / "icons" / "hicolor" / "128x128" / "apps" / "screen-protect.png"
                self.assertTrue(icon_path.exists())
                self.assertGreater(icon_path.stat().st_size, 100)

                desktop_path = tmp_home / ".local" / "share" / "applications" / "screen-protect.desktop"
                self.assertTrue(desktop_path.exists())
                desktop_txt = desktop_path.read_text(encoding="utf-8")
                self.assertIn("X-KDE-Shortcuts=Ctrl+Alt+Shift+L", desktop_txt)
                self.assertIn("Actions=ArmTrap;", desktop_txt)

                autostart_path = tmp_home / ".config" / "autostart" / "screen-protect.desktop"
                self.assertTrue(autostart_path.exists())
                self.assertIn("--background", autostart_path.read_text(encoding="utf-8"))

            un_info = uninstall_system_integration(home_dir=tmp_home, data_dir=tmp_data)
            self.assertTrue(un_info["ok"])
            self.assertFalse(bin_path.exists())
            self.assertFalse((tmp_data / "runtime").exists())
            # User config & data remain preserved
            self.assertTrue((tmp_data / "config.json").exists())


if __name__ == "__main__":
    unittest.main()
