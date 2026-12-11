"""Cross-platform alarm siren player with safe headless fallback."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QUrl
from PyQt6.QtGui import QGuiApplication

try:
    from PyQt6.QtMultimedia import QSoundEffect
except ImportError:
    QSoundEffect = None  # type: ignore[assignment,misc]


class AlarmPlayer(QObject):
    """Plays looping alarm.wav using QSoundEffect with OS fallback."""

    def __init__(
        self,
        alarm_wav_path: Path,
        volume: float = 0.75,
        enabled: bool = True,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.alarm_wav_path = Path(alarm_wav_path)
        self.volume = max(0.0, min(1.0, float(volume)))
        self.enabled = enabled
        self._playing = False
        self._sound_effect: QSoundEffect | None = None
        self._subproc: subprocess.Popen | None = None

        self._init_qt_sound()

    def _init_qt_sound(self) -> None:
        if QSoundEffect is None or QGuiApplication.platformName() == "offscreen":
            return
        try:
            effect = QSoundEffect(self)
            effect.setSource(QUrl.fromLocalFile(str(self.alarm_wav_path)))
            effect.setLoopCount(QSoundEffect.Loop.Infinite.value)
            effect.setVolume(self.volume)
            self._sound_effect = effect
        except Exception:
            self._sound_effect = None

    def update_settings(self, enabled: bool, volume: float) -> None:
        self.enabled = enabled
        self.volume = max(0.0, min(1.0, float(volume)))
        if self._sound_effect is not None:
            try:
                self._sound_effect.setVolume(self.volume)
            except Exception:
                pass
        if not self.enabled and self._playing:
            self.stop_alarm()

    def start_alarm(self, ignore_enabled: bool = False) -> None:
        if (not self.enabled and not ignore_enabled) or not self.alarm_wav_path.exists():
            return
        self.stop_alarm()
        self._playing = True

        if self._sound_effect is not None:
            try:
                self._sound_effect.setLoopCount(
                    1 if ignore_enabled else QSoundEffect.Loop.Infinite.value
                )
                self._sound_effect.setVolume(self.volume)
                self._sound_effect.play()
                return
            except Exception:
                pass

        if QGuiApplication.platformName() == "offscreen":
            return

        # Subprocess fallback
        if sys.platform == "win32":
            try:
                import winsound  # type: ignore

                flags = winsound.SND_FILENAME | winsound.SND_ASYNC
                if not ignore_enabled:
                    flags |= winsound.SND_LOOP
                winsound.PlaySound(str(self.alarm_wav_path), flags)
                return
            except Exception:
                return

        if sys.platform == "darwin" and shutil.which("afplay"):
            try:
                self._subproc = subprocess.Popen(
                    ["afplay", str(self.alarm_wav_path)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except Exception:
                return

        for player in ("paplay", "aplay", "pw-play"):
            if shutil.which(player):
                try:
                    self._subproc = subprocess.Popen(
                        [player, str(self.alarm_wav_path)],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                    )
                    return
                except Exception:
                    pass

    def stop_alarm(self) -> None:
        self._playing = False
        if self._sound_effect is not None:
            try:
                self._sound_effect.stop()
            except Exception:
                pass
        if sys.platform == "win32":
            try:
                import winsound  # type: ignore

                winsound.PlaySound(None, winsound.SND_PURGE)
            except Exception:
                pass
        if self._subproc is not None:
            try:
                self._subproc.terminate()
                self._subproc.wait(timeout=0.5)
            except Exception:
                try:
                    self._subproc.kill()
                except Exception:
                    pass
            self._subproc = None
