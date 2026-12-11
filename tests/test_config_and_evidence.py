"""Tests for default asset generation, ConfigManager persistence, and EvidenceStore."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt6.QtWidgets import QApplication

from screen_protect.assets_gen import ensure_default_assets, list_meme_files
from screen_protect.config import AppConfig, ConfigManager
from screen_protect.evidence import EvidenceStore

_APP = QApplication.instance() or QApplication(sys.argv[:1])


class ConfigAssetsEvidenceTests(unittest.TestCase):
    def test_default_assets_generation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp)
            assets = ensure_default_assets(data_dir)
            memes = list_meme_files(data_dir / "memes")
            self.assertGreaterEqual(len(memes), 4)

            gif_path = data_dir / "memes" / "meme_04_siren_alert.gif"
            self.assertTrue(gif_path.exists())
            with Image.open(gif_path) as im:
                self.assertGreater(getattr(im, "n_frames", 1), 1)

            alarm_path = assets["alarm"]
            self.assertTrue(alarm_path.exists())
            with wave.open(str(alarm_path), "rb") as wf:
                self.assertGreater(wf.getnframes(), 1000)

    def test_config_manager_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mgr = ConfigManager(Path(tmp))
            cfg = AppConfig(
                ghost_passcode="secret99",
                auto_arm_idle_sec=45,
                max_tamper_attempts=7,
            )
            mgr.save(cfg)

            mgr2 = ConfigManager(Path(tmp))
            self.assertEqual(mgr2.config.ghost_passcode, "secret99")
            self.assertEqual(mgr2.config.auto_arm_idle_sec, 45)
            self.assertEqual(mgr2.config.max_tamper_attempts, 7)

    def test_evidence_store_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = EvidenceStore(Path(tmp))
            inc = store.start_incident("Click chuột trái")
            self.assertEqual(store.unread_count(), 1)

            store.append_tamper(inc.id, "Bấm phím 'Enter'")
            photo = store.allocate_photo_path(inc.id)
            photo.write_bytes(b"fake-jpeg")
            store.attach_photo(inc.id, photo)
            store.mark_os_locked(inc.id)

            reloaded = EvidenceStore(Path(tmp))
            items = reloaded.list_incidents()
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].trigger_reason, "Click chuột trái")
            self.assertTrue(items[0].os_locked)
            self.assertEqual(len(items[0].tamper_events), 1)

            reloaded.mark_all_read()
            self.assertEqual(reloaded.unread_count(), 0)


if __name__ == "__main__":
    unittest.main()
