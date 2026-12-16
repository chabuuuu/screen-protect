"""Evidence Gallery dialog ('Hồ Sơ Kẻ Gian') for viewing captured intruder incidents."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from screen_protect.evidence import EvidenceStore, IntruderIncident


class EvidenceDialog(QDialog):
    """Displays recorded intruder timestamps, actions, tamper logs, and webcam photos."""

    def __init__(
        self,
        store: EvidenceStore,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.store = store
        self.setWindowTitle("📸 Hồ Sơ Kẻ Gian — Screen Protect")
        self.setMinimumSize(760, 520)

        root = QVBoxLayout(self)

        splitter = QSplitter(Qt.Orientation.Horizontal, self)
        self.list_widget = QListWidget()
        self.list_widget.currentRowChanged.connect(self._on_selected)
        splitter.addWidget(self.list_widget)

        right = QWidget()
        right_layout = QVBoxLayout(right)

        self.lbl_photo = QLabel("Chọn một sự cố để xem ảnh bằng chứng")
        self.lbl_photo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_photo.setMinimumHeight(260)
        self.lbl_photo.setStyleSheet(
            "background-color: #0f172a; color: #94a3b8; border: 1px solid #334155; border-radius: 10px;"
        )
        right_layout.addWidget(self.lbl_photo, stretch=3)

        self.txt_details = QTextEdit()
        self.txt_details.setReadOnly(True)
        right_layout.addWidget(self.txt_details, stretch=2)

        splitter.addWidget(right)
        splitter.setSizes([250, 510])
        root.addWidget(splitter)

        btn_row = QHBoxLayout()
        btn_open_dir = QPushButton("📂 Mở thư mục ảnh")
        btn_open_dir.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.photos_dir)))
        )
        self.btn_delete = QPushButton("🗑️ Xóa mục này")
        self.btn_delete.clicked.connect(self._delete_current)
        self.btn_clear = QPushButton("🧹 Xóa tất cả")
        self.btn_clear.clicked.connect(self._clear_all)
        btn_close = QPushButton("Đóng")
        btn_close.clicked.connect(self.accept)

        btn_row.addWidget(btn_open_dir)
        btn_row.addWidget(self.btn_delete)
        btn_row.addWidget(self.btn_clear)
        btn_row.addStretch()
        btn_row.addWidget(btn_close)
        root.addLayout(btn_row)

        self._incidents: list[IntruderIncident] = []
        self.refresh()

    def refresh(self) -> None:
        self.store.mark_all_read()
        self._incidents = self.store.list_incidents()
        self.list_widget.clear()
        for inc in self._incidents:
            cam_tag = "📸" if inc.photo_path and Path(inc.photo_path).exists() else "🕵️"
            item = QListWidgetItem(
                f"{cam_tag} {inc.timestamp_iso.replace('T', ' ')}\n{inc.trigger_reason}"
            )
            self.list_widget.addItem(item)

        if self._incidents:
            self.list_widget.setCurrentRow(0)
        else:
            self.lbl_photo.setPixmap(QPixmap())
            self.lbl_photo.setText("Chưa có kẻ gian nào dính bẫy 🎉")
            self.txt_details.clear()

    def _on_selected(self, row: int) -> None:
        if row < 0 or row >= len(self._incidents):
            return
        inc = self._incidents[row]
        if inc.photo_path and Path(inc.photo_path).exists():
            pix = QPixmap(inc.photo_path)
            if not pix.isNull():
                scaled = pix.scaled(
                    440,
                    280,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self.lbl_photo.setPixmap(scaled)
            else:
                self.lbl_photo.setPixmap(QPixmap())
                self.lbl_photo.setText("Không đọc được file ảnh")
        else:
            self.lbl_photo.setPixmap(QPixmap())
            self.lbl_photo.setText("🕵️ Sự cố này không có ảnh Webcam")

        tamper_lines = (
            "\n".join(f"  • {e}" for e in inc.tamper_events)
            if inc.tamper_events
            else "  (Không có thao tác phá bẫy thêm)"
        )
        os_lock_txt = "Có (Đã gửi yêu cầu khóa hệ điều hành)" if inc.os_locked else "Không"
        self.txt_details.setPlainText(
            f"ID sự cố: {inc.id}\n"
            f"Thời gian: {inc.timestamp_iso.replace('T', ' ')}\n"
            f"Nguyên nhân kích nổ: {inc.trigger_reason}\n"
            f"Khóa OS bảo vệ: {os_lock_txt}\n"
            f"Nhật ký cố phá:\n{tamper_lines}"
        )

    def _delete_current(self) -> None:
        row = self.list_widget.currentRow()
        if 0 <= row < len(self._incidents):
            self.store.delete_incident(self._incidents[row].id)
            self.refresh()

    def _clear_all(self) -> None:
        if not self._incidents:
            return
        ans = QMessageBox.question(
            self,
            "Xác nhận xóa",
            "Bạn có chắc muốn xóa toàn bộ ảnh và lịch sử kẻ gian?",
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.store.clear_all()
            self.refresh()
