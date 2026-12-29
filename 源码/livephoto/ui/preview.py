# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""转换完成后的预览确认对话框。

先看一眼封面和动态效果再决定要不要留下成品，比转完再去文件夹里翻要省事。
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)


class PreviewDialog(QDialog):
    """展示成品封面，让用户选择保存、放弃或重新生成。"""

    def __init__(
        self,
        photo: Path | None,
        video: Path | None,
        *,
        parent: QWidget | None = None,
        summary: str = "",
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("预览效果")
        self.setModal(True)
        self.setMinimumWidth(480)
        self.result_choice = "save"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        title = QLabel("这是即将保存的成品")
        title.setObjectName("dialogTitle")
        layout.addWidget(title)

        preview = QLabel()
        preview.setObjectName("previewFrame")
        preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        preview.setMinimumHeight(260)
        pixmap = QPixmap(str(photo)) if photo and photo.is_file() else QPixmap()
        if not pixmap.isNull():
            scaled = pixmap.scaled(
                440,
                260,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            preview.setPixmap(scaled)
        else:
            preview.setText("没有可显示的封面")
        layout.addWidget(preview)

        if summary:
            note = QLabel(summary)
            note.setObjectName("mutedHint")
            note.setWordWrap(True)
            layout.addWidget(note)

        self.video_hint = QLabel(
            f"动态部分：{video.name}" if video and video.is_file() else ""
        )
        self.video_hint.setObjectName("mutedHint")
        layout.addWidget(self.video_hint)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.discard_button = QPushButton("放弃")
        self.regenerate_button = QPushButton("重新生成")
        self.save_button = QPushButton("保存成品")
        self.save_button.setObjectName("primaryButton")
        self.save_button.setDefault(True)
        buttons.addWidget(self.discard_button)
        buttons.addWidget(self.regenerate_button)
        buttons.addStretch(1)
        buttons.addWidget(self.save_button)
        layout.addLayout(buttons)

        self.save_button.clicked.connect(self.accept)
        self.regenerate_button.clicked.connect(self._regenerate)
        self.discard_button.clicked.connect(self._discard)

    def _regenerate(self) -> None:
        self.result_choice = "regenerate"
        self.reject()

    def _discard(self) -> None:
        self.result_choice = "discard"
        self.reject()

    @property
    def choice(self) -> str:
        """用户的选择：save / regenerate / discard。"""
        return getattr(self, "result_choice", "save")
