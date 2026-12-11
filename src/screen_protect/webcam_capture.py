"""Webcam intruder capture using PyQt6.QtMultimedia with optional OpenCV fallback."""

from __future__ import annotations

import threading
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QImage

try:
    from PyQt6.QtMultimedia import (
        QCamera,
        QImageCapture,
        QMediaCaptureSession,
        QMediaDevices,
    )
    _HAS_QT_MULTIMEDIA = True
except ImportError:
    QCamera = QImageCapture = QMediaCaptureSession = QMediaDevices = None  # type: ignore[assignment,misc]
    _HAS_QT_MULTIMEDIA = False


class WebcamCapturer(QObject):
    """Captures a single intruder mugshot and releases the camera immediately."""

    photo_captured = pyqtSignal(str, QImage)
    capture_unavailable = pyqtSignal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._camera: QCamera | None = None
        self._session: QMediaCaptureSession | None = None
        self._image_capture: QImageCapture | None = None
        self._target_path: Path | None = None
        self._busy = False
        self._captured_done = False

        self._warmup_timer = QTimer(self)
        self._warmup_timer.setSingleShot(True)
        self._warmup_timer.timeout.connect(self._do_qt_capture)

        self._timeout_timer = QTimer(self)
        self._timeout_timer.setSingleShot(True)
        self._timeout_timer.timeout.connect(self._on_timeout)

    def capture_to(self, target_path: Path) -> None:
        """Start asynchronous webcam capture to `target_path`."""
        self.cleanup()
        self._target_path = Path(target_path)
        self._target_path.parent.mkdir(parents=True, exist_ok=True)
        self._busy = True
        self._captured_done = False

        if not _HAS_QT_MULTIMEDIA:
            devices = []
        else:
            try:
                devices = QMediaDevices.videoInputs()
            except Exception:
                devices = []

        if not devices:
            # Optional OpenCV fallback
            if self._try_opencv_fallback(self._target_path):
                return
            self._busy = False
            self.capture_unavailable.emit("Không tìm thấy Webcam trên thiết bị")
            return

        try:
            cam_dev = QMediaDevices.defaultVideoInput()
            if cam_dev.isNull():
                cam_dev = devices[0]

            self._camera = QCamera(cam_dev, self)
            self._session = QMediaCaptureSession(self)
            self._image_capture = QImageCapture(self)

            self._session.setCamera(self._camera)
            self._session.setImageCapture(self._image_capture)

            self._image_capture.readyForCaptureChanged.connect(self._on_ready_changed)
            self._image_capture.imageCaptured.connect(self._on_image_captured)
            self._image_capture.errorOccurred.connect(self._on_capture_error)
            self._camera.errorOccurred.connect(self._on_camera_error)

            self._timeout_timer.start(3500)
            self._camera.start()
        except Exception as exc:
            self.cleanup()
            self._busy = False
            self.capture_unavailable.emit(f"Không thể khởi động Webcam: {exc}")

    def _on_ready_changed(self, ready: bool) -> None:
        if ready and self._busy and not self._captured_done:
            # Wait 320ms for auto-exposure so frame is not black
            if not self._warmup_timer.isActive():
                self._warmup_timer.start(320)

    def _do_qt_capture(self) -> None:
        if not self._busy or self._captured_done or self._image_capture is None:
            return
        try:
            if self._image_capture.isReadyForCapture():
                self._image_capture.capture()
            else:
                self._timeout_timer.start(1000)
        except Exception as exc:
            self._fail(f"Lỗi chụp Webcam: {exc}")

    def _on_image_captured(self, _req_id: int, preview: QImage) -> None:
        if self._captured_done or self._target_path is None:
            return
        self._captured_done = True
        self._timeout_timer.stop()
        self._warmup_timer.stop()

        saved_ok = preview.save(str(self._target_path), "JPEG", 88)
        out_path = str(self._target_path)
        self.cleanup()
        self._busy = False

        if saved_ok:
            self.photo_captured.emit(out_path, preview)
        else:
            self.capture_unavailable.emit("Không thể lưu ảnh Webcam")

    def _on_capture_error(self, _req_id: int, _error: object, message: str) -> None:
        self._fail(f"Lỗi chụp ảnh: {message}")

    def _on_camera_error(self, _error: object, message: str) -> None:
        self._fail(f"Lỗi Webcam: {message}")

    def _on_timeout(self) -> None:
        if self._busy and not self._captured_done:
            self._fail("Webcam phản hồi quá chậm")

    def _fail(self, reason: str) -> None:
        if self._captured_done:
            return
        self._captured_done = True
        self.cleanup()
        self._busy = False
        self.capture_unavailable.emit(reason)

    def _try_opencv_fallback(self, target_path: Path) -> bool:
        try:
            import cv2  # type: ignore
        except ImportError:
            return False

        def worker() -> None:
            try:
                cap = cv2.VideoCapture(0)
                if not cap.isOpened():
                    self.capture_unavailable.emit("Không mở được Webcam")
                    return
                frame = None
                for _ in range(5):
                    ok, frm = cap.read()
                    if ok:
                        frame = frm
                cap.release()
                if frame is None:
                    self.capture_unavailable.emit("Không đọc được khung hình Webcam")
                    return
                cv2.imwrite(str(target_path), frame)
                img = QImage(str(target_path))
                self.photo_captured.emit(str(target_path), img)
            except Exception as exc:
                self.capture_unavailable.emit(f"Lỗi Webcam fallback: {exc}")

        threading.Thread(target=worker, daemon=True).start()
        return True

    def cleanup(self) -> None:
        self._warmup_timer.stop()
        self._timeout_timer.stop()
        if self._camera is not None:
            try:
                self._camera.stop()
            except Exception:
                pass
            self._camera.deleteLater()
            self._camera = None
        if self._image_capture is not None:
            self._image_capture.deleteLater()
            self._image_capture = None
        if self._session is not None:
            self._session.deleteLater()
            self._session = None
