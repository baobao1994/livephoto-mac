# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""内置视频预览播放器（不依赖 QtMultimedia）。

PySide6 Essentials 版没有 QtMultimedia，这里用 ffmpeg 把片段解码成一张张
JPEG（MJPEG 流）从管道读出来，在后台线程里按 30fps 的节奏发给界面。
每帧先按目标画幅等比裁切，所以播放器里看到的就是成品的样子。

- 播放范围有两种：只播当前片段（默认）或整段视频；
- 暂停/拖动滑杆时用单帧抽帧刷新画面；
- 播放/暂停、跳转、切换片段或画幅都会重建 ffmpeg 会话，避免读到旧帧。
"""
from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, QThread, QTimer, Qt, Signal, Slot
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..core.models import VideoInfo
from ..core.tools import Toolchain
from .frame_preview import (
    FramePreviewWorker,
    dispose_worker_thread,
    frame_fit_size,
    stop_worker_thread,
)
from .time_spinbox import format_time

# 播放帧率：预览够顺滑，解码压力也小。
PLAYBACK_FPS = 30.0
# 从视频里解码出来的画面尺寸上限（按画幅等比塞进这个盒子）。
PLAYBACK_BOX = (640, 640)
# 拖动滑杆时的抽帧防抖。
SCRUB_DEBOUNCE_MS = 70
# 切画幅/暂停时单帧抽帧的超时（由 FramePreviewWorker 内部处理）。
_SEEK_THREAD_WAIT_MS = 900


def _even_size(size: tuple[int, int]) -> tuple[int, int]:
    width, height = size
    return max(2, width - width % 2), max(2, height - height % 2)


def build_playback_command(
    toolchain: Toolchain,
    source: Path,
    size: tuple[int, int],
    start: float,
    end: float,
) -> list[str]:
    """启动一次播放会话的 ffmpeg 命令：输出 MJPEG 到 stdout。"""
    width, height = size
    duration = max(0.02, end - start)
    video_filter = (
        f"fps={PLAYBACK_FPS:g},"
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=bilinear,"
        f"crop={width}:{height},setsar=1"
    )
    return [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-ss",
        f"{max(0.0, start):.3f}",
        "-i",
        str(source),
        "-t",
        f"{duration:.3f}",
        "-an",
        "-vf",
        video_filter,
        "-f",
        "image2pipe",
        "-c:v",
        "mjpeg",
        "-q:v",
        "4",
        "pipe:1",
    ]


def _pull_jpeg(buffer: bytearray) -> bytes | None:
    """从字节缓冲里切出下一张完整的 JPEG（FFD8 开头、FFD9 结尾）。"""
    start = buffer.find(b"\xff\xd8")
    if start < 0:
        # 末尾可能只剩半个 SOI，留 1 个字节等下一段数据。
        if len(buffer) > 1:
            del buffer[:-1]
        return None
    if start > 0:
        del buffer[:start]
    end = buffer.find(b"\xff\xd9", 2)
    if end < 0:
        return None
    frame = bytes(buffer[: end + 2])
    del buffer[: end + 2]
    return frame


class PlaybackSession(QThread):
    """一次播放会话：起一个 ffmpeg，按 30fps 节奏把画面送回主线程。"""

    frame_ready = Signal(int, object, float)

    def __init__(
        self,
        session_id: int,
        toolchain: Toolchain,
        source: Path,
        size: tuple[int, int],
        start: float,
        end: float,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.session_id = session_id
        self.toolchain = toolchain
        self.source = source
        self.size = size
        self.range_start = max(0.0, start)
        self.range_end = max(self.range_start + 0.02, end)
        self._stopped = False
        self._process: subprocess.Popen | None = None
        self._lock = threading.Lock()

    def stop(self) -> None:
        self._stopped = True
        with self._lock:
            process = self._process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass

    def run(self) -> None:  # noqa: D401 - QThread 入口
        command = build_playback_command(
            self.toolchain, self.source, self.size, self.range_start, self.range_end
        )
        process: subprocess.Popen | None = None
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                stdin=subprocess.DEVNULL,
            )
        except OSError:
            return
        with self._lock:
            self._process = process
        if self._stopped:
            process.terminate()
            return
        buffer = bytearray()
        frame_index = 0
        clock_start = time.monotonic()
        stdout = process.stdout
        try:
            while not self._stopped and stdout is not None:
                try:
                    chunk = os.read(stdout.fileno(), 65536)
                except OSError:
                    break
                if not chunk:
                    break
                buffer.extend(chunk)
                while not self._stopped:
                    frame = _pull_jpeg(buffer)
                    if frame is None:
                        break
                    deadline = clock_start + frame_index / PLAYBACK_FPS
                    adjusted = self._wait_until(deadline)
                    if adjusted is None:
                        break
                    clock_start += adjusted - deadline
                    image = QImage.fromData(frame, "JPEG")
                    position = self.range_start + frame_index / PLAYBACK_FPS
                    if not image.isNull():
                        self.frame_ready.emit(self.session_id, image, position)
                    frame_index += 1
                    if position >= self.range_end - 1e-4:
                        self._stopped = True
                        break
        finally:
            if process.poll() is None:
                try:
                    process.terminate()
                except OSError:
                    pass
            try:
                process.wait(timeout=1.0)
            except Exception:
                pass
            if stdout is not None:
                try:
                    stdout.close()
                except OSError:
                    pass

    def _wait_until(self, deadline: float) -> float | None:
        """等到 deadline（暂停期间不推进）；被停止时返回 None。"""
        while not self._stopped:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return deadline
            time.sleep(min(0.01, remaining))
        return None


class TimelineSlider(QSlider):
    """播放进度条：额外画出片段范围带与封面标记。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setFixedHeight(30)
        self.setObjectName("timelineSlider")
        self._segment = (0.0, 0.0)
        self._cover = 0.0
        self._total = 0.0

    def set_marks(
        self, segment: tuple[float, float], cover: float, total: float
    ) -> None:
        self._segment = (max(0.0, segment[0]), max(0.0, segment[1]))
        self._cover = max(0.0, cover)
        self._total = max(0.0, total)
        self.setProperty("hasRange", self._total > 0.0)
        self.update()

    def marks(self) -> tuple[float, float, float, float]:
        """返回 (片段起点, 片段终点, 封面时刻, 总时长)，供测试与调试读取。"""
        start, end = self._segment
        return (start, end, self._cover, self._total)

    def _value_from_x(self, x: float) -> int:
        left = 10.0
        right = max(left + 1.0, self.width() - 10.0)
        ratio = max(0.0, min(1.0, (x - left) / (right - left)))
        return round(ratio * self.maximum())

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton and self._total > 0:
            self.sliderPressed.emit()
            self.setValue(self._value_from_x(event.position().x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.buttons() & Qt.MouseButton.LeftButton and self._total > 0:
            self.setValue(self._value_from_x(event.position().x()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton and self._total > 0:
            self.sliderReleased.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _x_of(self, seconds: float) -> float:
        margin = 9.0
        usable = max(1.0, self.width() - 2 * margin)
        ratio = 0.0 if self._total <= 0 else max(0.0, min(1.0, seconds / self._total))
        return margin + usable * ratio

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        # 全自绘：不依赖平台样式/QSS，深浅背景下都保持同一条纤细的深色轨道。
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        width = float(self.width())
        height = float(self.height())
        center_y = height / 2.0
        left = 10.0
        right = max(left + 1.0, width - 10.0)
        span = right - left

        def x_of(seconds: float) -> float:
            ratio = 0.0 if self._total <= 0 else max(0.0, min(1.0, seconds / self._total))
            return left + span * ratio

        enabled = self.isEnabled() and self._total > 0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#233B5F") if enabled else QColor("#1A2B48"))
        painter.drawRoundedRect(QRectF(left, center_y - 3.0, span, 6.0), 3.0, 3.0)

        start, end = self._segment
        if self._total > 0 and end - start > 0.001:
            band_left = x_of(start)
            band_right = max(band_left + 4.0, x_of(end))
            painter.setBrush(QColor(124, 137, 255, 88 if enabled else 46))
            painter.drawRoundedRect(
                QRectF(band_left, center_y - 5.0, band_right - band_left, 10.0),
                5.0,
                5.0,
            )

        if self._total > 0:
            progress_x = x_of(max(0.0, min(self._total, self.value() / 1000.0)))
            if progress_x - left > 0.5:
                gradient = QLinearGradient(left, 0.0, right, 0.0)
                if enabled:
                    gradient.setColorAt(0.0, QColor("#5B6CFF"))
                    gradient.setColorAt(1.0, QColor("#9B6BFF"))
                else:
                    gradient.setColorAt(0.0, QColor("#3A527A"))
                    gradient.setColorAt(1.0, QColor("#486390"))
                painter.setBrush(QBrush(gradient))
                painter.drawRoundedRect(
                    QRectF(left, center_y - 3.0, progress_x - left, 6.0),
                    3.0,
                    3.0,
                )

            cover_x = x_of(self._cover)
            stem = QPen(QColor("#FFD27A") if enabled else QColor("#7F7A6A"))
            stem.setWidthF(2.2)
            painter.setPen(stem)
            painter.drawLine(QPointF(cover_x, 3.5), QPointF(cover_x, height - 3.5))
            painter.setPen(QPen(QColor("#0D1830"), 1.4))
            painter.setBrush(QColor("#FFD27A") if enabled else QColor("#7F7A6A"))
            painter.drawEllipse(QPointF(cover_x, 6.0), 4.2, 4.2)

            painter.setPen(
                QPen(QColor("#9AA4FF") if enabled else QColor("#5E7192"), 2.4)
            )
            painter.setBrush(QColor("#FFFFFF") if enabled else QColor("#4C6085"))
            painter.drawEllipse(QPointF(progress_x, center_y), 7.0, 7.0)
        painter.end()


class VideoStage(QWidget):
    """深色舞台：居中画出当前帧，占位时显示引导文案。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("videoStage")
        self.setMinimumHeight(256)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._pixmap = QPixmap()
        self._has_source = False
        self._playing = False

    def set_pixmap(self, pixmap: QPixmap | None) -> None:
        self._pixmap = pixmap if pixmap is not None else QPixmap()
        self.update()

    def set_has_source(self, has_source: bool) -> None:
        self._has_source = has_source
        self.update()

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        self.update()

    def _video_rect(self) -> QRectF:
        rect = QRectF(self.rect()).adjusted(6.0, 4.0, -6.0, -4.0)
        if self._pixmap.isNull() or self._pixmap.width() <= 0:
            return rect
        ratio = self._pixmap.width() / self._pixmap.height()
        if rect.width() / rect.height() > ratio:
            height = rect.height()
            width = height * ratio
        else:
            width = rect.width()
            height = width / ratio
        return QRectF(
            rect.center().x() - width / 2,
            rect.center().y() - height / 2,
            width,
            height,
        )

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect())
        if self._pixmap.isNull():
            shell = rect.adjusted(2.0, 2.0, -2.0, -2.0)
            path = QPainterPath()
            path.addRoundedRect(shell, 18.0, 18.0)
            fill = QLinearGradient(shell.topLeft(), shell.bottomRight())
            fill.setColorAt(0.0, QColor("#111C33"))
            fill.setColorAt(1.0, QColor("#0B1427"))
            painter.fillPath(path, fill)
            pen = QPen(QColor(255, 255, 255, 22))
            pen.setWidthF(1.0)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            center_x = rect.center().x()
            center_y = rect.center().y() - 14.0
            ring_pen = QPen(QColor("#4C6090"))
            ring_pen.setWidthF(2.0)
            painter.setPen(ring_pen)
            painter.setBrush(QColor(255, 255, 255, 10))
            painter.drawEllipse(QPointF(center_x, center_y), 27.0, 27.0)
            triangle = QPainterPath()
            triangle.moveTo(center_x - 7.0, center_y - 10.0)
            triangle.lineTo(center_x + 12.0, center_y)
            triangle.lineTo(center_x - 7.0, center_y + 10.0)
            triangle.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#B8C7E4"))
            painter.drawPath(triangle)
            title_font = QFont(painter.font())
            title_font.setPointSize(13)
            title_font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(title_font)
            painter.setPen(QColor("#9FB2D2"))
            painter.drawText(
                QRectF(rect.left(), center_y + 38.0, rect.width(), 24.0),
                Qt.AlignmentFlag.AlignCenter,
                "选择视频后，可以在这里播放预览",
            )
            hint_font = QFont(painter.font())
            hint_font.setPointSize(11)
            hint_font.setWeight(QFont.Weight.Normal)
            painter.setFont(hint_font)
            painter.setPen(QColor("#63799B"))
            painter.drawText(
                QRectF(rect.left(), center_y + 62.0, rect.width(), 22.0),
                Qt.AlignmentFlag.AlignCenter,
                "支持整段视频或当前片段循环播放 · 预览为静音",
            )
            painter.end()
            return

        target = self._video_rect()
        clip = QPainterPath()
        clip.addRoundedRect(target, 14.0, 14.0)
        painter.save()
        painter.setClipPath(clip)
        painter.drawPixmap(
            target.toRect(),
            self._pixmap.scaled(
                target.size().toSize(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ),
        )
        painter.restore()
        border = QPen(QColor(255, 255, 255, 26))
        border.setWidthF(1.0)
        painter.setPen(border)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(clip)
        # 右上角「静音预览」小标签
        chip = QRectF(target.right() - 82.0, target.top() + 12.0, 70.0, 24.0)
        if chip.left() > target.left() + 8.0:
            chip_path = QPainterPath()
            chip_path.addRoundedRect(chip, 12.0, 12.0)
            painter.fillPath(chip_path, QColor(10, 18, 34, 150))
            chip_font = QFont(painter.font())
            chip_font.setPointSize(10)
            chip_font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(chip_font)
            painter.setPen(QColor("#DCE7F8"))
            painter.drawText(
                chip, Qt.AlignmentFlag.AlignCenter, "静音预览"
            )
        painter.end()


class VideoPlayer(QFrame):
    """带进度条、播放范围切换和「设为封面」的播放器面板。"""

    positionChanged = Signal(float)
    playStateChanged = Signal(bool)
    scopeChanged = Signal(str)
    coverRequested = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("playerPanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._toolchain: Toolchain | None = None
        self._source: Path | None = None
        self._info: VideoInfo | None = None
        self._aspect = "original"
        self._total = 0.0
        self._segment = (0.0, 0.0)
        self._cover_time = 0.0
        self._position = 0.0
        self._frame_size = (640, 360)
        self._scope = "segment"
        self._playing = False
        self._dragging = False
        self._resume_after_drag = False
        self._active_sid: int | None = None
        self._session_seq = 0
        self._session: PlaybackSession | None = None
        self._zombies: list[PlaybackSession] = []
        self._suppress_slider = False
        self._seek_rid = 0
        self._seek_thread: QThread | None = None
        self._seek_worker: FramePreviewWorker | None = None
        self._seek_pending: float | None = None

        self._seek_timer = QTimer(self)
        self._seek_timer.setSingleShot(True)
        self._seek_timer.setInterval(SCRUB_DEBOUNCE_MS)
        self._seek_timer.timeout.connect(self._on_scrub_timeout)

        self._build_ui()
        self._connect_signals()
        self._sync_enabled()
        self._sync_time_label()

    # ── 界面 ────────────────────────────────────────────────
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(8)
        self.stage = VideoStage()
        outer.addWidget(self.stage)

        self.timeline = TimelineSlider()
        self.timeline.setRange(0, 1000)
        self.timeline.setValue(0)
        self.timeline.setToolTip("拖动选择播放位置；金色标记是当前封面时刻")
        outer.addWidget(self.timeline)

        controls = QHBoxLayout()
        controls.setContentsMargins(2, 0, 2, 0)
        controls.setSpacing(10)
        self.play_button = QPushButton("▶")
        self.play_button.setObjectName("playButton")
        self.play_button.setFixedSize(40, 40)
        self.play_button.setToolTip("播放 / 暂停")
        self.time_label = QLabel("00:00.00 / 00:00.00")
        self.time_label.setObjectName("playerTime")
        controls.addWidget(self.play_button)
        controls.addWidget(self.time_label)
        controls.addStretch(1)

        scope_group = QFrame()
        scope_group.setObjectName("scopeGroup")
        scope_layout = QHBoxLayout(scope_group)
        scope_layout.setContentsMargins(3, 3, 3, 3)
        scope_layout.setSpacing(3)
        self.scope_segment_button = QPushButton("当前片段")
        self.scope_full_button = QPushButton("整段视频")
        self.scope_buttons = QButtonGroup(self)
        self.scope_buttons.setExclusive(True)
        for index, (button, scope, tip) in enumerate(
            (
                (self.scope_segment_button, "segment", "只循环播放当前剪辑片段"),
                (self.scope_full_button, "full", "播放完整视频（进度条上的亮带是当前片段）"),
            )
        ):
            button.setObjectName("scopeButton")
            button.setCheckable(True)
            button.setToolTip(tip)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.scope_buttons.addButton(button, index)
            scope_layout.addWidget(button)
        self.scope_segment_button.setChecked(True)
        controls.addWidget(scope_group)

        self.cover_button = QPushButton("设为封面")
        self.cover_button.setObjectName("coverButton")
        self.cover_button.setToolTip(
            "把当前显示的这帧设为封面：暂停或拖动进度条到想要的画面后点击"
        )
        self.cover_button.setCursor(Qt.CursorShape.PointingHandCursor)
        controls.addWidget(self.cover_button)
        outer.addLayout(controls)

    def _connect_signals(self) -> None:
        self.play_button.clicked.connect(self.toggle_play)
        self.cover_button.clicked.connect(self._on_cover_clicked)
        self.scope_segment_button.toggled.connect(
            lambda checked: self._on_scope_toggled("segment", checked)
        )
        self.scope_full_button.toggled.connect(
            lambda checked: self._on_scope_toggled("full", checked)
        )
        self.timeline.sliderPressed.connect(self._on_slider_pressed)
        self.timeline.sliderReleased.connect(self._on_slider_released)
        self.timeline.valueChanged.connect(self._on_slider_value_changed)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, 24.0, 24.0)
        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        base.setColorAt(0.0, QColor("#12213D"))
        base.setColorAt(0.5, QColor("#0D1932"))
        base.setColorAt(1.0, QColor("#0A142A"))
        painter.fillPath(path, base)
        painter.save()
        painter.setClipPath(path)
        glow = QRadialGradient(
            QPointF(rect.width() * 0.86, rect.height() * 0.02), rect.width() * 0.75
        )
        glow.setColorAt(0.0, QColor(102, 118, 255, 72))
        glow.setColorAt(1.0, QColor(102, 118, 255, 0))
        painter.fillRect(rect, glow)
        painter.restore()
        pen = QPen(QColor(255, 255, 255, 24))
        pen.setWidthF(1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()

    # ── 对外接口 ────────────────────────────────────────────
    @property
    def is_playing(self) -> bool:
        return self._playing

    @property
    def scope(self) -> str:
        return self._scope

    def current_position(self) -> float:
        return self._position

    def set_source(
        self,
        toolchain: Toolchain,
        source: Path,
        info: VideoInfo,
        aspect: str,
    ) -> None:
        self.shutdown()
        self._toolchain = toolchain
        self._source = source
        self._info = info
        self._aspect = aspect
        self._total = max(0.0, info.duration)
        self._segment = (0.0, min(self._total, 3.0))
        self._cover_time = self._segment[1] / 2.0
        self._position = 0.0
        self._frame_size = _even_size(frame_fit_size(info, aspect, PLAYBACK_BOX))
        self._playing = False
        self.stage.set_has_source(True)
        self.stage.set_pixmap(None)
        self.stage.set_playing(False)
        self._suppress_slider = True
        self.timeline.setRange(0, max(1, round(self._total * 1000)))
        self.timeline.setValue(0)
        self.timeline.set_marks(self._segment, self._cover_time, self._total)
        self._suppress_slider = False
        self._sync_enabled()
        self._sync_time_label()
        self._update_play_button()

    def clear_source(self) -> None:
        self.shutdown()
        self._toolchain = None
        self._source = None
        self._info = None
        self._total = 0.0
        self._position = 0.0
        self._playing = False
        self._seek_pending = None
        self.stage.set_has_source(False)
        self.stage.set_pixmap(None)
        self.stage.set_playing(False)
        self.timeline.set_marks((0.0, 0.0), 0.0, 0.0)
        self._sync_enabled()
        self._sync_time_label()
        self._update_play_button()

    def set_range(self, start: float, end: float) -> None:
        self._segment = (
            max(0.0, min(start, self._total)),
            max(0.0, min(end, self._total)),
        )
        self.timeline.set_marks(self._segment, self._cover_time, self._total)
        if self._source is None:
            return
        seg_start, seg_end = self._segment
        if seg_end - seg_start < 0.01:
            return
        if self._scope == "segment" and not (seg_start - 0.01 <= self._position < seg_end):
            self.seek(seg_start)

    def set_cover_time(self, cover: float) -> None:
        self._cover_time = max(0.0, cover)
        self.timeline.set_marks(self._segment, self._cover_time, self._total)

    def set_aspect(self, aspect: str) -> None:
        if aspect == self._aspect or self._info is None:
            self._aspect = aspect
            return
        self._aspect = aspect
        self._frame_size = _even_size(frame_fit_size(self._info, aspect, PLAYBACK_BOX))
        if self._source is None:
            return
        if self._playing:
            self._stop_session()
            self._start_session(self._position)
        else:
            self._request_frame(self._position)

    def seek(self, seconds: float, *, load_frame: bool = True) -> None:
        if self._source is None:
            return
        position = max(0.0, min(self._total, seconds))
        self._stop_session()
        self._position = position
        self._sync_timeline()
        self._sync_time_label()
        self.positionChanged.emit(position)
        if self._playing:
            self._start_session(position)
        elif load_frame:
            self._request_frame(position)

    def play(self) -> None:
        if self._source is None or self._playing:
            return
        self._seek_timer.stop()
        self._playing = True
        self._start_session(self._position)
        self._update_play_button()
        self.stage.set_playing(True)
        self.playStateChanged.emit(True)

    def pause(self) -> None:
        if not self._playing:
            return
        self._seek_timer.stop()
        self._playing = False
        self._stop_session()
        self._update_play_button()
        self.stage.set_playing(False)
        self.playStateChanged.emit(False)

    def toggle_play(self) -> None:
        if self._playing:
            self.pause()
        else:
            self.play()

    def shutdown(self) -> None:
        """停掉所有后台解码/抽帧，窗口关闭或换视频时调用。"""
        self._seek_timer.stop()
        self._playing = False
        self._seek_pending = None
        self._seek_rid += 1
        self._stop_session()
        self._update_play_button()
        self.stage.set_playing(False)
        thread = self._seek_thread
        worker = self._seek_worker
        self._seek_thread = None
        self._seek_worker = None
        if thread is not None:
            stop_worker_thread(thread, worker, _SEEK_THREAD_WAIT_MS)
        pending_zombies = list(self._zombies)
        self._zombies.clear()
        for zombie in pending_zombies:
            stop_worker_thread(zombie, None, 1500)

    # ── 播放会话 ────────────────────────────────────────────
    def _range_for_playback(self) -> tuple[float, float]:
        if self._scope == "segment":
            start, end = self._segment
            if end - start >= 0.05:
                return start, min(end, self._total)
        return 0.0, self._total

    def _start_session(self, start_position: float) -> None:
        if self._toolchain is None or self._source is None:
            return
        self._stop_session()
        range_start, range_end = self._range_for_playback()
        position = max(0.0, min(self._total, start_position))
        if position < range_start - 0.01:
            position = range_start
        if position >= range_end - 0.03:
            position = range_start
        position = min(position, max(0.0, range_end - 0.03))
        self._position = position
        self._sync_timeline()
        self._sync_time_label()
        self._seek_rid += 1  # 作废还在路上的暂停抽帧
        self._session_seq += 1
        sid = self._session_seq
        session = PlaybackSession(
            sid,
            self._toolchain,
            self._source,
            self._frame_size,
            position,
            range_end,
            parent=self,
        )
        session.frame_ready.connect(self._on_frame)
        session.finished.connect(self._on_playback_thread_finished)
        self._session = session
        self._active_sid = sid
        session.start()

    def _stop_session(self) -> None:
        self._active_sid = None
        self._seek_pending = None
        session = self._session
        self._session = None
        if session is None:
            return
        session.stop()
        if session.wait(1000):
            dispose_worker_thread(session, None)
        else:
            self._zombies.append(session)
            session.finished.connect(self._on_zombie_finished)

    @Slot(int, object, float)
    def _on_frame(self, sid: int, image: object, position: float) -> None:
        if sid != self._active_sid or not self._playing:
            return
        if not isinstance(image, QImage) or image.isNull():
            return
        self.stage.set_pixmap(QPixmap.fromImage(image))
        self._position = max(0.0, min(self._total, float(position)))
        self._sync_timeline()
        self._sync_time_label()
        self.positionChanged.emit(self._position)

    @Slot()
    def _on_playback_thread_finished(self) -> None:
        session = self.sender()
        if isinstance(session, PlaybackSession):
            self._on_session_finished(session.session_id)

    @Slot()
    def _on_zombie_finished(self) -> None:
        session = self.sender()
        if isinstance(session, PlaybackSession) and session in self._zombies:
            self._zombies.remove(session)
            dispose_worker_thread(session, None)

    def _on_session_finished(self, sid: int) -> None:
        if sid != self._active_sid or not self._playing:
            return
        session = self._session
        self._session = None
        if session is not None:
            dispose_worker_thread(session, None)
        range_start, range_end = self._range_for_playback()
        if range_end - range_start < 0.05:
            self.pause()
            return
        # 循环播放：回到范围开头继续。
        self._start_session(range_start)

    # ── 暂停/拖动时的单帧抽帧 ───────────────────────────────
    def _request_frame(self, seconds: float) -> None:
        if self._toolchain is None or self._source is None or self._playing:
            return
        if self._seek_thread is not None and self._seek_thread.isRunning():
            self._seek_pending = seconds
            return
        self._seek_rid += 1
        rid = self._seek_rid
        thread = QThread(self)
        worker = FramePreviewWorker(
            rid,
            self._toolchain,
            self._source,
            {"frame": max(0.0, seconds)},
            self._frame_size,
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_seek_frame)
        worker.finished.connect(thread.quit)
        thread.finished.connect(self._on_seek_thread_finished)
        self._seek_thread = thread
        self._seek_worker = worker
        thread.start()

    @Slot(int, object)
    def _on_seek_frame(self, rid: int, frames: object) -> None:
        if rid != self._seek_rid or self._playing:
            return
        if not isinstance(frames, dict):
            return
        data = frames.get("frame")
        if not isinstance(data, (bytes, bytearray)):
            return
        pixmap = QPixmap()
        if pixmap.loadFromData(bytes(data), "PNG") and not pixmap.isNull():
            self.stage.set_pixmap(pixmap)

    def _on_seek_thread_finished(self) -> None:
        thread = self._seek_thread
        worker = self._seek_worker
        self._seek_thread = None
        self._seek_worker = None
        dispose_worker_thread(thread, worker)
        pending = self._seek_pending
        self._seek_pending = None
        if pending is not None and not self._playing and self._source is not None:
            self._request_frame(pending)

    # ── 进度条与按钮 ────────────────────────────────────────
    def _sync_timeline(self) -> None:
        value = round(max(0.0, min(self._total, self._position)) * 1000)
        self._suppress_slider = True
        self.timeline.setValue(value)
        self._suppress_slider = False

    def _sync_time_label(self) -> None:
        self.time_label.setText(
            f"{format_time(self._position)} / {format_time(self._total)}"
        )

    def _sync_enabled(self) -> None:
        has_source = self._source is not None
        for widget in (
            self.play_button,
            self.timeline,
            self.cover_button,
            self.scope_segment_button,
            self.scope_full_button,
        ):
            widget.setEnabled(has_source)

    def _update_play_button(self) -> None:
        self.play_button.setText("❚❚" if self._playing else "▶")
        self.play_button.setToolTip("暂停" if self._playing else "播放")

    def capture_cover_now(self) -> None:
        """暂停在当前位置，并请上层把这一帧设为封面。"""
        if self._source is None:
            return
        if self._playing:
            self.pause()
        self.coverRequested.emit(self._position)

    def _on_cover_clicked(self) -> None:
        self.capture_cover_now()

    def _on_scope_toggled(self, scope: str, checked: bool) -> None:
        if not checked or scope == self._scope:
            return
        self._scope = scope
        self.scopeChanged.emit(scope)
        if self._source is None:
            return
        range_start, range_end = self._range_for_playback()
        inside = range_start - 0.01 <= self._position < range_end
        if self._playing:
            self._stop_session()
            self._start_session(self._position if inside else range_start)
        elif not inside:
            self.seek(range_start)

    def _on_slider_pressed(self) -> None:
        if self._source is None:
            return
        self._dragging = True
        self._resume_after_drag = self._playing
        if self._playing:
            self._stop_session()

    def _on_slider_value_changed(self, value: int) -> None:
        if self._suppress_slider or self._source is None:
            return
        if self._dragging:
            self._position = max(0.0, min(self._total, value / 1000.0))
            self._sync_time_label()
            self.positionChanged.emit(self._position)
            self._seek_timer.start()
        else:
            self.seek(value / 1000.0)

    def _on_scrub_timeout(self) -> None:
        if self._dragging and not self._playing and self._source is not None:
            self._request_frame(self._position)

    def _on_slider_released(self) -> None:
        self._dragging = False
        if self._source is None:
            return
        self._seek_timer.stop()
        position = self._position
        if self._resume_after_drag:
            self._playing = True
            self._stop_session()
            self._position = position
            self._sync_time_label()
            self._start_session(position)
            self._update_play_button()
            self.stage.set_playing(True)
        else:
            self._stop_session()
            self._position = position
            self._sync_time_label()
            self._request_frame(position)
        self._resume_after_drag = False

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt 命名
        return QSize(560, 396)