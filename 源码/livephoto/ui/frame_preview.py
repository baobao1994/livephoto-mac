# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""时间点帧预览：起点 / 封面 / 结束三帧缩略图。

用户调「片段开始 / 片段时长 / 封面时刻」时，如果只能看时间数字，
没人知道那一秒到底拍到了什么。这里用 ffmpeg 后台抽三帧，按目标画幅
居中裁切后画进自绘卡片里；换画幅、换自定义封面也会跟着变。

抽帧按固定分辨率（320 长边）取，显示尺寸再跟随预览条宽度自适应，
这样窄窗口（1040 宽）不会被三张缩略图撑出横向裁切。
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QRectF, QSize, Qt, Signal, Slot
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from ..core.models import VideoInfo, aspect_target_size
from ..core.tools import Toolchain
from .time_spinbox import format_time

# 抽帧分辨率：320 长边的盒子，够全屏缩放也够细腻，ffmpeg 出图很快。
EXTRACT_BOX = (320, 180)
# 显示尺寸上限与间距：窗口够宽时缩略图最多 212×126。
THUMB_MAX = (212, 126)
THUMB_DEFAULT = (168, 94)
THUMB_GAP = 12
STRIP_MARGINS = (12, 10, 12, 12)
# 结束帧预览提前 0.1 秒取样：贴着片段末尾 seek 到最后一帧时，ffmpeg 可能因
# 时间戳取整落在 EOF 之后而抽不到帧（短视频整段导出时会遇到）。
END_PREVIEW_MARGIN = 0.1

THUMB_RADIUS = 12.0
_SLOT_TITLES = (("start", "起点"), ("cover", "封面"), ("end", "结束"))


def _ratio_for(info: VideoInfo | None, aspect: str) -> float:
    if info is not None and info.width > 0 and info.height > 0:
        width, height = aspect_target_size(info.width, info.height, aspect, info.sar)
        if height:
            return width / height
    return 16 / 9


def _fit_box(ratio: float, box: tuple[int, int]) -> tuple[int, int]:
    box_width, box_height = box
    if ratio >= box_width / box_height:
        return box_width, max(2, round(box_width / ratio))
    return max(2, round(box_height * ratio)), box_height


def preview_thumb_size(info: VideoInfo | None, aspect: str) -> tuple[int, int]:
    """抽帧分辨率：贴合 EXTRACT_BOX 并保持目标画幅比例。"""
    return _fit_box(_ratio_for(info, aspect), EXTRACT_BOX)


def build_preview_command(
    toolchain: Toolchain,
    source: Path,
    time: float,
    size: tuple[int, int],
    output: Path,
) -> list[str]:
    """抽某一时刻的一帧，并等比覆盖裁切到目标画幅的缩略图尺寸。"""
    width, height = size
    video_filter = (
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={width}:{height},setsar=1"
    )
    return [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-ss",
        f"{max(0.0, time):.3f}",
        "-i",
        str(source),
        "-frames:v",
        "1",
        "-vf",
        video_filter,
        "-update",
        "1",
        "-c:v",
        "png",
        str(output),
    ]


class FramePreviewWorker(QObject):
    """后台抽帧线程体：返回 ``{key: png 字节或 None}``。"""

    finished = Signal(int, object)

    def __init__(
        self,
        request_id: int,
        toolchain: Toolchain,
        source: Path,
        times: dict[str, float],
        size: tuple[int, int],
    ) -> None:
        super().__init__()
        self.request_id = request_id
        self.toolchain = toolchain
        self.source = source
        self.times = dict(times)
        self.size = size

    @Slot()
    def run(self) -> None:
        frames: dict[str, bytes | None] = {key: None for key in self.times}
        try:
            with tempfile.TemporaryDirectory(prefix="livephoto-preview-") as folder:
                work = Path(folder)
                for key, time in self.times.items():
                    output = work / f"{key}.png"
                    command = build_preview_command(
                        self.toolchain, self.source, time, self.size, output
                    )
                    try:
                        subprocess.run(
                            command, capture_output=True, timeout=20, check=False
                        )
                    except (OSError, subprocess.SubprocessError):
                        continue
                    if output.is_file() and output.stat().st_size > 0:
                        try:
                            frames[key] = output.read_bytes()
                        except OSError:
                            pass
        finally:
            self.finished.emit(self.request_id, frames)


class ThumbImage(QWidget):
    """自绘圆角缩略图：有图时按比例铺满裁切，没图时画占位底。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap = QPixmap()
        self._highlight = False
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedSize(THUMB_DEFAULT[0], THUMB_DEFAULT[1])

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt 命名
        return self.size()

    def set_size(self, width: int, height: int) -> None:
        if self.width() != width or self.height() != height:
            self.setFixedSize(width, height)

    def set_pixmap(self, pixmap: QPixmap | None) -> None:
        self._pixmap = pixmap if pixmap is not None else QPixmap()
        self.update()

    def clear(self) -> None:
        self._pixmap = QPixmap()
        self.update()

    def set_highlight(self, highlight: bool) -> None:
        if self._highlight != highlight:
            self._highlight = highlight
            self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, THUMB_RADIUS, THUMB_RADIUS)
        if not self._pixmap.isNull():
            painter.save()
            painter.setClipPath(path)
            target = self._cover_rect(self._pixmap, rect)
            painter.drawPixmap(
                round(target.left()),
                round(target.top()),
                self._pixmap.scaled(
                    target.size().toSize(),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                ),
            )
            painter.restore()
        else:
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, QColor("#EEF1F8"))
            gradient.setColorAt(1.0, QColor("#E2E8F3"))
            painter.fillPath(path, gradient)
            painter.setPen(QColor("#A7B3C8"))
            font = QFont(painter.font())
            font.setPointSize(13)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "—")
        pen = QPen(QColor("#5B6CFF") if self._highlight else QColor("#DCE2EE"))
        pen.setWidthF(2.0 if self._highlight else 1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()

    @staticmethod
    def _cover_rect(pixmap: QPixmap, rect: QRectF) -> QRectF:
        """把整张图按「铺满 + 居中裁切」映射到控件里的目标矩形。"""
        if pixmap.width() <= 0 or pixmap.height() <= 0:
            return rect
        scale = max(rect.width() / pixmap.width(), rect.height() / pixmap.height())
        width = pixmap.width() * scale
        height = pixmap.height() * scale
        return QRectF(
            rect.center().x() - width / 2,
            rect.center().y() - height / 2,
            width,
            height,
        )


class FramePreviewStrip(QFrame):
    """起点 / 封面 / 结束三格预览条（宽度自适应）。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("previewStrip")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        left, top, right, bottom = STRIP_MARGINS
        outer = QVBoxLayout(self)
        outer.setContentsMargins(left, top, right, bottom)
        outer.setSpacing(9)
        header = QHBoxLayout()
        header.setSpacing(8)
        title = QLabel("画面预览")
        title.setObjectName("previewTitle")
        self.hint_label = QLabel("拖动时间、滑杆或切换画幅时会实时刷新")
        self.hint_label.setObjectName("previewHint")
        header.addWidget(title)
        header.addStretch(1)
        header.addWidget(self.hint_label)
        outer.addLayout(header)
        row = QHBoxLayout()
        row.setSpacing(THUMB_GAP)
        row.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        self.thumbs: dict[str, ThumbImage] = {}
        self.captions: dict[str, QLabel] = {}
        for key, title_text in _SLOT_TITLES:
            column = QVBoxLayout()
            column.setSpacing(6)
            column.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            thumb = ThumbImage()
            caption = QLabel(f"{title_text} —")
            caption.setObjectName("thumbCaption")
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            column.addWidget(thumb, 0, Qt.AlignmentFlag.AlignHCenter)
            column.addWidget(caption)
            self.thumbs[key] = thumb
            self.captions[key] = caption
            row.addLayout(column)
        row.addStretch(1)
        outer.addLayout(row)
        self._ratio = 16 / 9
        self._custom_cover = False

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt 命名
        # 不让三张固定尺寸的缩略图把滚动区撑宽：宽度由外部布局决定。
        return QSize(280, 112)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        self._fit_thumbs()

    def _fit_thumbs(self) -> None:
        left, _top, right, _bottom = STRIP_MARGINS
        available = max(self.width() - left - right, 300) - 2 * THUMB_GAP
        per_thumb = max(40, available // 3)
        box = (min(THUMB_MAX[0], per_thumb), THUMB_MAX[1])
        width, height = _fit_box(self._ratio, box)
        for thumb in self.thumbs.values():
            thumb.set_size(width, height)

    def set_spec(
        self,
        *,
        start: float,
        duration: float,
        cover: float,
        aspect: str,
        info: VideoInfo | None,
        custom_cover: bool,
    ) -> None:
        """同步时间文案、画幅比例与缩略图尺寸（不抽帧）。"""
        self._ratio = _ratio_for(info, aspect)
        self._fit_thumbs()
        self._custom_cover = custom_cover
        self.thumbs["cover"].set_highlight(True)
        self.captions["start"].setText(f"起点 {format_time(max(0.0, start))}")
        if custom_cover:
            self.captions["cover"].setText("封面 自定义图片")
        else:
            self.captions["cover"].setText(f"封面 {format_time(max(0.0, cover))}")
        self.captions["end"].setText(
            f"结束 {format_time(max(0.0, start + duration))}"
        )
        self.captions["cover"].setProperty("accent", True)
        self._repolish(self.captions["cover"])

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)

    def set_custom_cover(self, pixmap: QPixmap | None) -> None:
        if self._custom_cover and pixmap is not None and not pixmap.isNull():
            self.thumbs["cover"].set_pixmap(pixmap)

    def set_frames(self, frames: dict[str, bytes | None]) -> None:
        for key, data in frames.items():
            if key not in self.thumbs:
                continue
            if key == "cover" and self._custom_cover:
                continue
            if data:
                pixmap = QPixmap()
                if pixmap.loadFromData(data, "PNG") and not pixmap.isNull():
                    self.thumbs[key].set_pixmap(pixmap)
                    continue
            self.thumbs[key].clear()

    def clear_frames(self, keep_cover: bool = False) -> None:
        for key, thumb in self.thumbs.items():
            if keep_cover and key == "cover":
                continue
            thumb.clear()

    def reset(self) -> None:
        """回到「还没选视频」的占位状态。"""
        self._custom_cover = False
        self.clear_frames()
        for key, title_text in _SLOT_TITLES:
            self.captions[key].setText(f"{title_text} —")