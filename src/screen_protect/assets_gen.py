"""Procedural default meme images, animated GIF, siren WAV, and shield icons."""

from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

from PIL import Image
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

MEME_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


def _draw_wrapped_text(
    painter: QPainter,
    rect: QRectF,
    text: str,
    color: QColor,
    font_size: int,
    bold: bool = True,
) -> None:
    font = QFont("Sans Serif", font_size)
    font.setBold(bold)
    painter.setFont(font)
    painter.setPen(QColor(0, 0, 0, 190))
    painter.drawText(
        rect.translated(3, 3),
        Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
        text,
    )
    painter.setPen(color)
    painter.drawText(
        rect,
        Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
        text,
    )


def _draw_hazard_strip(painter: QPainter, x: float, y: float, w: float, h: float) -> None:
    painter.save()
    painter.setClipRect(QRectF(x, y, w, h))
    painter.fillRect(QRectF(x, y, w, h), QColor("#eab308"))
    painter.setBrush(QColor("#111827"))
    painter.setPen(Qt.PenStyle.NoPen)
    step = 36
    for sx in range(int(x - h), int(x + w + h), step * 2):
        poly = QPainterPath()
        poly.moveTo(sx, y + h)
        poly.lineTo(sx + step, y + h)
        poly.lineTo(sx + step + h, y)
        poly.lineTo(sx + h, y)
        poly.closeSubpath()
        painter.drawPath(poly)
    painter.restore()


def _render_meme_01(path: Path) -> None:
    img = QImage(800, 600, QImage.Format.Format_RGBA8888)
    img.fill(QColor("#0f172a"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    grad = QRadialGradient(400, 270, 320)
    grad.setColorAt(0.0, QColor("#1e293b"))
    grad.setColorAt(1.0, QColor("#090d16"))
    p.fillRect(0, 0, 800, 600, grad)

    # Radar rings & camera lens
    for r, alpha in [(210, 45), (165, 80), (120, 130)]:
        p.setPen(QPen(QColor(239, 68, 68, alpha), 3))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(QPointF(400, 255), r, r)

    lens_grad = QRadialGradient(385, 240, 100)
    lens_grad.setColorAt(0.0, QColor("#38bdf8"))
    lens_grad.setColorAt(0.35, QColor("#1d4ed8"))
    lens_grad.setColorAt(0.75, QColor("#0f172a"))
    lens_grad.setColorAt(1.0, QColor("#334155"))
    p.setBrush(lens_grad)
    p.setPen(QPen(QColor("#94a3b8"), 6))
    p.drawEllipse(QPointF(400, 255), 92, 92)

    p.setBrush(QColor("#020617"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(400, 255), 38, 38)
    p.setBrush(QColor(255, 255, 255, 180))
    p.drawEllipse(QPointF(375, 228), 14, 10)

    # REC badge
    p.setBrush(QColor("#dc2626"))
    p.drawRoundedRect(QRectF(36, 30, 140, 42), 10, 10)
    _draw_wrapped_text(p, QRectF(36, 30, 140, 42), "● REC 4K", QColor("#ffffff"), 17)

    _draw_wrapped_text(
        p,
        QRectF(40, 395, 720, 95),
        "ĐỊNH NHẮN BẬY VÀO GROUP HẢ?",
        QColor("#fde047"),
        30,
    )
    _draw_wrapped_text(
        p,
        QRectF(40, 490, 720, 75),
        "CAMERA ĐÃ CHỤP FULL HD KHÔNG CHE!",
        QColor("#f87171"),
        20,
    )
    p.end()
    img.save(str(path), "PNG")


def _render_meme_02(path: Path) -> None:
    img = QImage(800, 600, QImage.Format.Format_RGBA8888)
    img.fill(QColor("#18181b"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    _draw_hazard_strip(p, 0, 0, 800, 44)
    _draw_hazard_strip(p, 0, 556, 800, 44)

    # Warning triangle
    tri = QPainterPath()
    tri.moveTo(400, 88)
    tri.lineTo(525, 295)
    tri.lineTo(275, 295)
    tri.closeSubpath()
    p.setBrush(QColor("#facc15"))
    p.setPen(QPen(QColor("#ef4444"), 8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPath(tri)

    _draw_wrapped_text(p, QRectF(350, 145, 100, 130), "!", QColor("#111827"), 72)

    _draw_wrapped_text(
        p,
        QRectF(40, 325, 720, 95),
        "BỎ TAY KHỎI CHUỘT NGAY!",
        QColor("#facc15"),
        34,
    )
    _draw_wrapped_text(
        p,
        QRectF(50, 430, 700, 95),
        "ĐỒNG NGHIỆP TỐT KHÔNG PHÁ MÁY\nKHI BẠN BÈ ĐANG ĐI WC",
        QColor("#f4f4f5"),
        20,
    )
    p.end()
    img.save(str(path), "PNG")


def _render_meme_03(path: Path) -> None:
    img = QImage(800, 600, QImage.Format.Format_RGBA8888)
    img.fill(QColor("#1f1016"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    grad = QLinearGradient(0, 0, 800, 600)
    grad.setColorAt(0.0, QColor("#2a0a12"))
    grad.setColorAt(1.0, QColor("#111827"))
    p.fillRect(0, 0, 800, 600, grad)

    # Stamp box
    p.save()
    p.translate(400, 225)
    p.rotate(-8)
    p.setBrush(QColor(220, 38, 38, 35))
    p.setPen(QPen(QColor("#ef4444"), 8))
    p.drawRoundedRect(QRectF(-270, -90, 540, 180), 18, 18)
    _draw_wrapped_text(
        p,
        QRectF(-255, -75, 510, 85),
        "-9999 ĐIỂM NHÂN PHẨM",
        QColor("#fca5a5"),
        29,
    )
    _draw_wrapped_text(
        p,
        QRectF(-255, 10, 510, 65),
        "BẮT QUẢ TANG TÁY MÁY",
        QColor("#ffffff"),
        22,
    )
    p.restore()

    _draw_wrapped_text(
        p,
        QRectF(40, 380, 720, 80),
        "PHÁT HIỆN ĐỒNG NGHIỆP TÁY MÁY",
        QColor("#fde047"),
        28,
    )
    _draw_wrapped_text(
        p,
        QRectF(40, 465, 720, 80),
        "ĐÃ LƯU BẰNG CHỨNG & THỜI GIAN XÂM NHẬP",
        QColor("#cbd5e1"),
        20,
    )
    p.end()
    img.save(str(path), "PNG")


def _qimage_to_pil(qimage: QImage) -> Image.Image:
    converted = qimage.convertToFormat(QImage.Format.Format_RGBA8888)
    ptr = converted.constBits()
    ptr.setsize(converted.sizeInBytes())
    return Image.frombytes(
        "RGBA",
        (converted.width(), converted.height()),
        bytes(ptr),
        "raw",
        "RGBA",
    ).convert("P", palette=Image.Palette.ADAPTIVE)


def _render_meme_04_gif(path: Path) -> None:
    frames: list[Image.Image] = []
    for idx in range(6):
        img = QImage(640, 480, QImage.Format.Format_RGBA8888)
        is_red = idx % 2 == 0
        img.fill(QColor("#2b0909" if is_red else "#09172e"))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Left and right siren glows
        left_color = QColor(239, 68, 68, 220 if is_red else 65)
        right_color = QColor(59, 130, 246, 65 if is_red else 220)
        lg = QRadialGradient(140, 120, 220)
        lg.setColorAt(0.0, left_color)
        lg.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(0, 0, 320, 480, lg)

        rg = QRadialGradient(500, 120, 220)
        rg.setColorAt(0.0, right_color)
        rg.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(320, 0, 320, 480, rg)

        border_col = QColor("#ef4444" if is_red else "#3b82f6")
        p.setPen(QPen(border_col, 14))
        p.drawRect(7, 7, 626, 466)

        scale_pulse = 34 if is_red else 31
        _draw_wrapped_text(
            p,
            QRectF(30, 135, 580, 100),
            "🚨 CAUGHT IN 4K 🚨",
            QColor("#ffffff"),
            scale_pulse,
        )
        _draw_wrapped_text(
            p,
            QRectF(30, 245, 580, 90),
            "ĐỨNG YÊN ĐÓ! ĐỪNG HÒNG CHỐI!",
            QColor("#fde047" if is_red else "#93c5fd"),
            23,
        )
        _draw_wrapped_text(
            p,
            QRectF(30, 355, 580, 60),
            "Nụ cười tự tin của bạn sắp kết thúc...",
            QColor("#e2e8f0"),
            16,
            bold=False,
        )
        p.end()
        frames.append(_qimage_to_pil(img))

    frames[0].save(
        str(path),
        save_all=True,
        append_images=frames[1:],
        duration=160,
        loop=0,
    )


def _generate_alarm_wav(path: Path) -> None:
    sample_rate = 44100
    duration_sec = 1.2
    total_frames = int(sample_rate * duration_sec)
    amplitude = 21000
    phase = 0.0

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)

        frames = bytearray()
        for i in range(total_frames):
            t = i / sample_rate
            # Smooth siren sweep 640 Hz <-> 960 Hz
            freq = 800.0 + 160.0 * math.sin(2.0 * math.pi * (t / duration_sec) * 2.0)
            phase += 2.0 * math.pi * freq / sample_rate

            # Envelope to avoid click at loop boundaries
            fade_len = int(sample_rate * 0.03)
            env = 1.0
            if i < fade_len:
                env = i / fade_len
            elif i > total_frames - fade_len:
                env = (total_frames - i) / fade_len

            val = 0.72 * math.sin(phase) + 0.28 * math.sin(2.0 * phase)
            sample = int(max(-32767, min(32767, amplitude * env * val)))
            frames.extend(struct.pack("<h", sample))

        wf.writeframes(bytes(frames))


def ensure_default_assets(data_dir: Path) -> dict[str, Path]:
    """Generate default memes (PNG + animated GIF) and siren WAV if missing."""
    memes_dir = data_dir / "memes"
    sounds_dir = data_dir / "sounds"
    memes_dir.mkdir(parents=True, exist_ok=True)
    sounds_dir.mkdir(parents=True, exist_ok=True)

    existing_memes = [
        p for p in memes_dir.iterdir()
        if p.is_file() and p.suffix.lower() in MEME_EXTENSIONS
    ]

    result: dict[str, Path] = {}
    if not existing_memes:
        m1 = memes_dir / "meme_01_caught_4k.png"
        m2 = memes_dir / "meme_02_hands_off.png"
        m3 = memes_dir / "meme_03_social_credit.png"
        m4 = memes_dir / "meme_04_siren_alert.gif"
        _render_meme_01(m1)
        _render_meme_02(m2)
        _render_meme_03(m3)
        _render_meme_04_gif(m4)
        result["meme_01"] = m1
        result["meme_02"] = m2
        result["meme_03"] = m3
        result["meme_04"] = m4

    alarm_path = sounds_dir / "alarm.wav"
    if not alarm_path.exists() or alarm_path.stat().st_size == 0:
        _generate_alarm_wav(alarm_path)
    result["alarm"] = alarm_path
    return result


def list_meme_files(memes_dir: Path) -> list[Path]:
    """Return sorted list of supported meme image/GIF files in `memes_dir`."""
    if not memes_dir.exists():
        return []
    return sorted(
        p for p in memes_dir.iterdir()
        if p.is_file() and p.suffix.lower() in MEME_EXTENSIONS
    )


def create_shield_icon(state_color: str = "#22c55e") -> QIcon:
    """Draw a crisp 64x64 shield icon for system tray and windows."""
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    shield = QPainterPath()
    shield.moveTo(32, 4)
    shield.lineTo(56, 14)
    shield.quadTo(56, 42, 32, 60)
    shield.quadTo(8, 42, 8, 14)
    shield.closeSubpath()

    base_col = QColor(state_color)
    grad = QLinearGradient(0, 4, 0, 60)
    grad.setColorAt(0.0, base_col.lighter(120))
    grad.setColorAt(1.0, base_col.darker(130))

    p.setBrush(QBrush(grad))
    p.setPen(QPen(QColor("#ffffff"), 3))
    p.drawPath(shield)

    # Inner lock dot / eye symbol
    p.setBrush(QColor("#ffffff"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(32, 28), 7, 7)
    p.drawRoundedRect(QRectF(29, 31, 6, 12), 3, 3)
    p.end()
    return QIcon(pix)
