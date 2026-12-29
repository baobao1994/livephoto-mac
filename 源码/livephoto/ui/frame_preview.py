# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""时间点帧预览：起点 / 封面 / 结束三帧胶片条。

用户调「片段开始 / 片段时长 / 封面时刻」时，如果只能看时间数字，
没人知道那一秒到底拍到了什么。这里用 ffmpeg 后台抽三帧，按目标画幅
居中裁切后画进自绘卡片里；换画幅、换自定义封面也会跟着变。

抽帧按固定分辨率（320 长边）取，显示尺寸再跟随预览条宽度自适应，
这样窄窗口（1040 宽）不会被三张缩略图撑出横向裁切。
"""
from __future__ import annotations

import subprocess
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QObject, QRectF, QSize, QThread, Qt, Signal, Slot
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
from .icons import draw_icon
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

# 极少数情况下（ffmpeg 卡在系统 IO）等待超时：把线程从父控件摘下来交给这里，
# 等它自然结束后再释放，避免父控件销毁时连带销毁仍在运行的 QThread 导致崩溃。
# 同时保活 worker，防止工作线程还没退出时 Python 包装对象被提前回收。
_ORPHAN_THREADS: list[tuple[QThread, object | None]] = []


def dispose_worker_thread(thread: QThread | None, worker: object = None) -> None:
    """在 GUI 线程释放已经结束的后台线程和 worker。

    PySide6 6.12 下如果把 ``worker.deleteLater`` / ``thread.deleteLater`` 直接
    连到工作线程发出的 ``finished`` 信号，销毁 Shiboken 包装对象会落在工作线程
    收尾阶段；同时结束多个 QThread 时会触发 SIGSEGV。统一改为等线程真正结束后
    回到 GUI 线程再 deleteLater。
    """
    if thread is not None:
        try:
            thread.deleteLater()
        except RuntimeError:
            pass
    if worker is not None:
        delete_later = getattr(worker, "deleteLater", None)
        if callable(delete_later):
            try:
                delete_later()
            except RuntimeError:
                pass


def stop_worker_thread(thread: QThread | None, worker: object = None, wait_ms: int = 3000) -> None:
    """取消后台抽帧并等待线程退出；超时就脱离父控件保活，绝不带崩界面。"""
    if thread is None:
        return
    cancel = getattr(worker, "cancel", None)
    if callable(cancel):
        try:
            cancel()
        except Exception:
            pass
    if not thread.isRunning():
        dispose_worker_thread(thread, worker)
        return
    thread.quit()
    if thread.wait(wait_ms):
        dispose_worker_thread(thread, worker)
        return
    thread.setParent(None)
    _ORPHAN_THREADS.append((thread, worker))

    def _forget() -> None:
        for item in list(_ORPHAN_THREADS):
            if item[0] is thread:
                _ORPHAN_THREADS.remove(item)
                dispose_worker_thread(item[0], item[1])

    thread.finished.connect(_forget)


def frame_ratio(info: VideoInfo | None, aspect: str) -> float:
    """目标画幅的宽高比（无视频信息时按 16:9）。"""
    if info is not None and info.width > 0 and info.height > 0:
        width, height = aspect_target_size(info.width, info.height, aspect, info.sar)
        if height:
            return width / height
    return 16 / 9


# 旧名字保留，内部调用方便。
def _ratio_for(info: VideoInfo | None, aspect: str) -> float:
    return frame_ratio(info, aspect)


def _fit_box(ratio: float, box: tuple[int, int]) -> tuple[int, int]:
    box_width, box_height = box
    if ratio >= box_width / box_height:
        return box_width, max(2, round(box_width / ratio))
    return max(2, round(box_height * ratio)), box_height


def frame_fit_size(
    info: VideoInfo | None, aspect: str, box: tuple[int, int]
) -> tuple[int, int]:
    """把目标画幅塞进给定盒子（保持比例）后的像素尺寸。"""
    return _fit_box(frame_ratio(info, aspect), box)


def preview_thumb_size(info: VideoInfo | None, aspect: str) -> tuple[int, int]:
    """抽帧分辨率：贴合 EXTRACT_BOX 并保持目标画幅比例。"""
    return frame_fit_size(info, aspect, EXTRACT_BOX)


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
        self._cancelled = threading.Event()
        self._process_lock = threading.Lock()
        self._process: subprocess.Popen | None = None

    def cancel(self) -> None:
        """线程安全地请求停止：终止当前 ffmpeg，并跳过尚未抽的帧。"""
        self._cancelled.set()
        with self._process_lock:
            process = self._process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass

    def _run_command(self, command: list[str]) -> None:
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            return
        with self._process_lock:
            self._process = process
            cancelled = self._cancelled.is_set()
        try:
            if cancelled:
                process.terminate()
            try:
                process.wait(timeout=20)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        finally:
            with self._process_lock:
                self._process = None

    @Slot()
    def run(self) -> None:
        frames: dict[str, bytes | None] = {key: None for key in self.times}
        try:
            with tempfile.TemporaryDirectory(prefix="livephoto-preview-") as folder:
                work = Path(folder)
                for key, time in self.times.items():
                    if self._cancelled.is_set():
                        break
                    output = work / f"{key}.png"
                    command = build_preview_command(
                        self.toolchain, self.source, time, self.size, output
                    )
                    try:
                        self._run_command(command)
                    except (OSError, subprocess.SubprocessError):
                        continue
                    if self._cancelled.is_set():
                        break
                    if output.is_file() and output.stat().st_size > 0:
                        try:
                            frames[key] = output.read_bytes()
                        except OSError:
                            pass
        finally:
            self.finished.emit(self.request_id, frames)



class ThumbImage(QWidget):
    """自绘圆角缩略图：铺满裁切 + 左下角时间/左上角小标题；封面格带黄色描边。"""

    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap = QPixmap()
        self._highlight = False
        self._hover = False
        self._title = ""
        self._time_text = "—"
        self._badge = ""
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setFixedSize(THUMB_DEFAULT[0], THUMB_DEFAULT[1])
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt 命名
        return self.size()

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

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

    def set_texts(self, title: str, time_text: str, badge: str = "") -> None:
        self._title = title
        self._time_text = time_text
        self._badge = badge
        self.update()

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        rect = QRectF(self.rect()).adjusted(1.2, 1.2, -1.2, -1.2)
        path = QPainterPath()
        path.addRoundedRect(rect, 8.5, 8.5)
        enabled = self.isEnabled()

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
            # 底部压暗，保证时间文字可读
            gradient = QLinearGradient(0.0, rect.bottom() - rect.height() * 0.55, 0.0, rect.bottom())
            gradient.setColorAt(0.0, QColor(0, 0, 0, 0))
            gradient.setColorAt(1.0, QColor(0, 0, 0, 158))
            painter.fillRect(rect, gradient)
            top_gradient = QLinearGradient(0.0, rect.top(), 0.0, rect.top() + rect.height() * 0.42)
            top_gradient.setColorAt(0.0, QColor(0, 0, 0, 96))
            top_gradient.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.fillRect(rect, top_gradient)
            painter.restore()
        else:
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            if enabled:
                gradient.setColorAt(0.0, QColor("#E6E6EC"))
                gradient.setColorAt(1.0, QColor("#D8D8E0"))
            else:
                gradient.setColorAt(0.0, QColor("#ECECF0"))
                gradient.setColorAt(1.0, QColor("#E2E2E8"))
            painter.fillPath(path, gradient)
            painter.save()
            painter.setClipPath(path)
            draw_icon(
                painter,
                "film",
                QRectF(rect.center().x() - 11, rect.center().y() - 11, 22, 22),
                QColor(255, 255, 255, 150) if enabled else QColor(255, 255, 255, 110),
                1.6,
            )
            painter.restore()

        # 左上角标题 / 封面徽标
        title_font = QFont(self.font())
        title_font.setPixelSize(10)
        title_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title_font)
        metrics = painter.fontMetrics()
        if self._highlight:
            badge_text = f"封面 · {self._badge}" if self._badge else "封面"
            badge_width = metrics.horizontalAdvance(badge_text) + 12.0
            badge_rect = QRectF(rect.left() + 5.0, rect.top() + 5.0, badge_width, 17.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#F7CB55") if enabled else QColor("#D9C58B"))
            painter.drawRoundedRect(badge_rect, 4.5, 4.5)
            painter.setPen(QColor("#3B2B00"))
            painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, badge_text)
        else:
            painter.setPen(QColor(0, 0, 0, 90))
            painter.drawText(
                QRectF(rect.left() + 7.0, rect.top() + 6.0, rect.width() - 14.0, 16.0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._title,
            )
            painter.setPen(QColor(255, 255, 255, 235) if enabled else QColor(255, 255, 255, 160))
            painter.drawText(
                QRectF(rect.left() + 6.0, rect.top() + 5.0, rect.width() - 14.0, 16.0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                self._title,
            )

        # 左下角时间
        time_font = QFont(self.font())
        time_font.setPixelSize(13 if len(self._time_text) <= 8 else 11)
        time_font.setWeight(QFont.Weight.Bold)
        painter.setFont(time_font)
        time_rect = QRectF(rect.left() + 6.0, rect.bottom() - 22.0, rect.width() - 12.0, 18.0)
        painter.setPen(QColor(0, 0, 0, 110))
        painter.drawText(
            time_rect.translated(0.0, 1.0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._time_text,
        )
        painter.setPen(QColor("#FFFFFF") if enabled else QColor(255, 255, 255, 175))
        painter.drawText(
            time_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self._time_text,
        )

        if self._highlight:
            pen = QPen(QColor("#F5C84B") if enabled else QColor("#D9C58B"), 2.4)
        elif self._hover and enabled:
            pen = QPen(QColor("#C9B5F5"), 1.8)
        else:
            pen = QPen(QColor(0, 0, 0, 34), 1.0)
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


class _FilmRangeArea(QWidget):
    """紫色范围框：左右两端是可拖动的手柄（‹ / ›）。"""

    grip_pressed = Signal(str)
    grip_dragged = Signal(str, float)
    grip_released = Signal(str)

    GRIP_WIDTH = 20

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(self.GRIP_WIDTH, 4, self.GRIP_WIDTH, 4)
        self._layout.setSpacing(6)
        self._hover_edge: str | None = None
        self._drag_edge: str | None = None
        self._press_x = 0.0
        self.setMouseTracking(True)

    def _edge_at(self, x: float) -> str | None:
        if x <= self.GRIP_WIDTH:
            return "start"
        if x >= self.width() - self.GRIP_WIDTH:
            return "end"
        return None

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if self._drag_edge is not None:
            self.grip_dragged.emit(self._drag_edge, event.position().x() - self._press_x)
            event.accept()
            return
        edge = self._edge_at(event.position().x()) if self.isEnabled() else None
        if edge != self._hover_edge:
            self._hover_edge = edge
            self.setCursor(
                Qt.CursorShape.SizeHorCursor if edge else Qt.CursorShape.ArrowCursor
            )
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self._hover_edge = None
        if self._drag_edge is None:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        self.update()

    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            edge = self._edge_at(event.position().x())
            if edge is not None:
                self._drag_edge = edge
                self._press_x = event.position().x()
                self.grip_pressed.emit(edge)
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton and self._drag_edge is not None:
            edge = self._drag_edge
            self._drag_edge = None
            self.grip_released.emit(edge)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        enabled = self.isEnabled()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#7A46D8") if enabled else QColor("#BBA7E4"))
        painter.drawRoundedRect(rect, 11.0, 11.0)

        # 手柄高亮
        for edge, grip_rect in (
            ("start", QRectF(0.5, 0.5, self.GRIP_WIDTH - 1, self.height() - 1)),
            ("end", QRectF(self.width() - self.GRIP_WIDTH + 0.5, 0.5, self.GRIP_WIDTH - 1, self.height() - 1)),
        ):
            if self._hover_edge == edge or self._drag_edge == edge:
                highlight = QPainterPath()
                highlight.addRoundedRect(rect, 11.0, 11.0)
                inner = QPainterPath()
                inner.addRect(grip_rect)
                painter.save()
                painter.setClipPath(highlight.intersected(inner))
                painter.fillRect(grip_rect, QColor(255, 255, 255, 34))
                painter.restore()

        icon_color = QColor(255, 255, 255, 240) if enabled else QColor(255, 255, 255, 160)
        center_y = self.height() / 2.0
        draw_icon(
            painter,
            "chevron_left",
            QRectF(4.0, center_y - 7.0, 14.0, 14.0),
            icon_color,
            2.0,
        )
        draw_icon(
            painter,
            "chevron_right",
            QRectF(self.width() - 18.0, center_y - 7.0, 14.0, 14.0),
            icon_color,
            2.0,
        )
        painter.end()


class FramePreviewStrip(QFrame):
    """胶片条：起点 / 封面 / 结束三格缩略图，外圈紫色范围框可拖两端手柄。"""

    thumb_clicked = Signal(str)
    range_dragged = Signal(str, float, float)

    STRIP_HEIGHT = 92
    THUMB_HEIGHT = 68

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("filmStrip")
        self.setFixedHeight(self.STRIP_HEIGHT)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(8, 8, 8, 8)
        outer.setSpacing(0)
        self.range_area = _FilmRangeArea(self)
        outer.addWidget(self.range_area)
        outer.addStretch(1)

        self.thumbs: dict[str, ThumbImage] = {}
        self._captions: dict[str, str] = {}
        for key, title_text in _SLOT_TITLES:
            thumb = ThumbImage()
            thumb.setToolTip(f"点击跳到{title_text}画面")
            thumb.clicked.connect(lambda key=key: self.thumb_clicked.emit(key))
            thumb.set_texts(title_text, "—")
            self.range_area._layout.addWidget(thumb)
            self.thumbs[key] = thumb
            self._captions[key] = f"{title_text} —"
        self._ratio = 16 / 9
        self._custom_cover = False
        self._start = 0.0
        self._duration = 0.0
        self._cover = 0.0
        self._recommended = False
        self._drag_base: tuple[float, float] | None = None
        self._pixels_per_second = 0.0
        self.range_area.grip_pressed.connect(self._on_grip_pressed)
        self.range_area.grip_dragged.connect(self._on_grip_dragged)
        self.range_area.grip_released.connect(self._on_grip_released)
        self._fit_thumbs()

    # ── 尺寸 ────────────────────────────────────────────────
    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt 命名
        return QSize(240, self.STRIP_HEIGHT)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        self._fit_thumbs()

    def _fit_thumbs(self) -> None:
        thumb_height = self.THUMB_HEIGHT
        width = int(round(thumb_height * self._ratio))
        width = max(38, min(132, width))
        for thumb in self.thumbs.values():
            thumb.set_size(width, thumb_height)
        grip = _FilmRangeArea.GRIP_WIDTH
        area_width = 2 * grip + 3 * width + 2 * 6
        self.range_area.setFixedWidth(area_width)

    # ── 文案 ────────────────────────────────────────────────
    def caption(self, key: str) -> str:
        return self._captions.get(key, "")

    def set_spec(
        self,
        *,
        start: float,
        duration: float,
        cover: float,
        aspect: str,
        info: VideoInfo | None,
        custom_cover: bool,
        recommended: bool = False,
    ) -> None:
        """同步时间文案、画幅比例与缩略图尺寸（不抽帧）。"""
        self._ratio = _ratio_for(info, aspect)
        self._fit_thumbs()
        self._custom_cover = custom_cover
        self._start = max(0.0, start)
        self._duration = max(0.0, duration)
        self._cover = max(0.0, cover)
        self._recommended = recommended

        start_text = format_time(self._start)
        end_text = format_time(self._start + self._duration)
        self.thumbs["start"].set_texts("起点", start_text)
        self._captions["start"] = f"起点 {start_text}"
        self.thumbs["cover"].set_highlight(True)
        if custom_cover:
            self.thumbs["cover"].set_texts("封面", "自定义图片")
            self._captions["cover"] = "封面 · 自定义图片"
        elif recommended:
            self.thumbs["cover"].set_texts("封面", format_time(self._cover), "推荐")
            self._captions["cover"] = f"封面 {format_time(self._cover)} · 推荐"
        else:
            self.thumbs["cover"].set_texts("封面", format_time(self._cover))
            self._captions["cover"] = f"封面 {format_time(self._cover)}"
        self.thumbs["end"].set_texts("结束", end_text)
        self._captions["end"] = f"结束 {end_text}"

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
            self.thumbs[key].set_texts(title_text, "—")
            self.thumbs[key].set_highlight(key == "cover")
            self._captions[key] = f"{title_text} —"

    def set_scale(self, total: float, span_px: float) -> None:
        """与时间尺共用同一时间刻度：每像素对应的秒数。"""
        self._pixels_per_second = span_px / total if total > 0 and span_px > 0 else 0.0
        self.range_area.setToolTip(
            "拖动胶片条两端手柄可微调片段范围（与上方时间尺同一刻度）"
        )

    # ── 范围手柄拖动 ────────────────────────────────────────
    def _on_grip_pressed(self, edge: str) -> None:
        self._drag_edge = edge
        self._drag_base = (self._start, self._start + self._duration)

    def _on_grip_dragged(self, edge: str, total_dx: float) -> None:
        if self._drag_base is None or self._duration <= 0:
            return
        base_start, base_end = self._drag_base
        if self._pixels_per_second > 0:
            dt = total_dx / self._pixels_per_second
        else:
            area_width = max(1.0, float(self.range_area.width()))
            dt = total_dx / area_width * self._duration
        if edge == "start":
            new_start = max(0.0, min(base_end - 0.5, base_start + dt))
            new_end = base_end
        else:
            new_start = base_start
            new_end = max(base_start + 0.5, base_end + dt)
        new_start = round(new_start, 2)
        new_end = round(new_end, 2)
        self.range_dragged.emit(edge, new_start, new_end)

    def _on_grip_released(self, edge: str) -> None:
        self._drag_edge = None
        self._drag_base = None