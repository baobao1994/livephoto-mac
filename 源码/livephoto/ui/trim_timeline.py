# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""剪辑时间尺：整段视频刻度 + 可拖动的片段两端手柄 + 可拖动的封面标记。

只用一条尺替代旧版“深浅两条时间轴”：
- 轨道横跨整段视频，与上方播放器进度条共用同一时间刻度（左右各留 24px）；
- 浅紫带 = 当前片段区间，两端各有一个白色胶囊手柄，拖动即可调整片段开始 / 时长；
- 深紫段 = 片段起点到封面；黄色圆点 +「封面」徽标可左右拖动改写封面时刻；
- 点击空白处或拖动播放 = 跳转播放位置。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QSizePolicy, QWidget

from . import theme
from .time_spinbox import format_time

_TICK_STEPS = (0.5, 1.0, 2.0, 5.0, 10.0, 15.0, 30.0, 60.0, 120.0, 300.0, 600.0)
_MAX_LABELS = 7
_INSET = 24.0  # 与播放器进度条的轨道起止对齐（舞台边距 16 + 进度条内缩 8）
_BAR_Y = 30.0
_BAR_HEIGHT = 6.0
_HANDLE_W = 11.0
_HANDLE_H = 20.0
_COVER_SNAP = 0.06  # 拖到推荐位置（片段正中）附近时吸附


class TrimRuler(QWidget):
    """剪辑时间尺。"""

    seek_requested = Signal(float)
    range_dragged = Signal(str, float, float)  # edge("start"/"end"), 新起点, 新终点（整段视频的秒）
    cover_dragged = Signal(float)  # 新封面时刻（秒）

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(58)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(
            "拖动紫色带两端的手柄调整片段范围；拖动黄色「封面」标记改封面时刻；"
            "点击或拖动空白处跳转播放位置"
        )
        self._total = 0.0
        self._segment = (0.0, 0.0)
        self._cover = 0.0
        self._position = 0.0
        self._badge_rect = QRectF()
        self._hover: str | None = None
        self._drag: str | None = None
        self._press_x = 0.0
        self._drag_base: tuple[float, float] = (0.0, 0.0)
        self._cover_base = 0.0

    # ── 数据 ────────────────────────────────────────────────
    def set_state(
        self,
        total: float,
        segment: tuple[float, float],
        cover: float,
        position: float,
    ) -> None:
        self._total = max(0.0, total)
        self._segment = (max(0.0, segment[0]), max(0.0, segment[1]))
        self._cover = max(0.0, cover)
        self._position = max(0.0, position)
        self.update()

    def set_position(self, position: float) -> None:
        self._position = max(0.0, position)
        self.update()

    def total(self) -> float:
        return self._total

    # ── 坐标换算 ────────────────────────────────────────────
    def _span(self) -> tuple[float, float]:
        left = _INSET
        right = max(left + 1.0, self.width() - _INSET)
        return left, right

    def span_px(self) -> float:
        left, right = self._span()
        return max(0.0, right - left)

    def pixels_per_second(self) -> float:
        span = self.span_px()
        return span / self._total if self._total > 0 else 0.0

    def _x_of(self, seconds: float) -> float:
        left, right = self._span()
        ratio = 0.0 if self._total <= 0 else max(0.0, min(1.0, seconds / self._total))
        return left + (right - left) * ratio

    def _time_at(self, x: float) -> float:
        left, right = self._span()
        ratio = max(0.0, min(1.0, (x - left) / (right - left)))
        return ratio * self._total

    def _tick_step(self) -> float:
        if self._total <= 0:
            return 1.0
        for step in _TICK_STEPS:
            if self._total / step <= _MAX_LABELS:
                return step
        return _TICK_STEPS[-1]

    def _hit_at(self, x: float, y: float) -> str:
        """命中测试：两端手柄 > 封面徽标 / 圆点 > 空白（跳转）。"""
        if self._total <= 0:
            return "seek"
        seg_start, seg_end = self._segment
        start_x = self._x_of(seg_start)
        end_x = self._x_of(seg_end)
        handles: list[tuple[float, str]] = []
        if abs(x - start_x) <= _HANDLE_W:
            handles.append((abs(x - start_x), "start"))
        if abs(x - end_x) <= _HANDLE_W:
            handles.append((abs(x - end_x), "end"))
        if handles and 18.0 <= y <= 42.0:
            handles.sort()
            return handles[0][1]
        if self._badge_rect.contains(QPointF(x, y)):
            return "cover"
        cover_x = self._x_of(self._cover)
        if abs(x - cover_x) <= 8.0:
            return "cover"
        if handles:
            handles.sort()
            return handles[0][1]
        return "seek"

    def _cursor_for(self, mode: str | None) -> Qt.CursorShape:
        if mode in {"start", "end", "cover"}:
            return Qt.CursorShape.SizeHorCursor
        if mode == "seek":
            return Qt.CursorShape.PointingHandCursor
        return Qt.CursorShape.ArrowCursor

    # ── 交互 ────────────────────────────────────────────────
    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton and self._total > 0:
            x = event.position().x()
            y = event.position().y()
            mode = self._hit_at(x, y)
            self._drag = mode
            self._press_x = x
            self._drag_base = self._segment
            self._cover_base = self._cover
            if mode == "seek":
                self.seek_requested.emit(self._time_at(x))
            self.setCursor(self._cursor_for(mode))
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        x = event.position().x()
        if self._drag is None:
            mode = self._hit_at(x, event.position().y())
            hover = mode if mode in {"start", "end", "cover"} else None
            if hover != self._hover:
                self._hover = hover
                self.setCursor(self._cursor_for(mode))
                self.update()
            return
        if self._total <= 0:
            return
        pps = self.pixels_per_second()
        if pps <= 0:
            return
        dt = (x - self._press_x) / pps
        base_start, base_end = self._drag_base
        if self._drag == "start":
            new_start = max(0.0, min(base_end - 1.0, base_start + dt))
            self.range_dragged.emit("start", round(new_start, 2), round(base_end, 2))
        elif self._drag == "end":
            new_end = max(base_start + 1.0, min(self._total, base_end + dt))
            self.range_dragged.emit("end", round(base_start, 2), round(new_end, 2))
        elif self._drag == "cover":
            new_cover = max(base_start, min(base_end, self._cover_base + dt))
            center = (base_start + base_end) / 2.0
            if abs(new_cover - center) <= _COVER_SNAP:
                new_cover = center
            self.cover_dragged.emit(round(new_cover, 2))
        else:
            self.seek_requested.emit(self._time_at(x))
        event.accept()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton and self._drag is not None:
            self._drag = None
            self._hover = None
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if self._drag is None and self._hover is not None:
            self._hover = None
            self.update()
        super().leaveEvent(event)

    # ── 绘制 ────────────────────────────────────────────────
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = float(self.width())
        left, right = self._span()
        baseline_y = _BAR_Y

        if self._total <= 0 or right - left < 40:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#E4E4E9"))
            painter.drawRoundedRect(
                QRectF(left, baseline_y - _BAR_HEIGHT / 2.0, right - left, _BAR_HEIGHT),
                _BAR_HEIGHT / 2.0,
                _BAR_HEIGHT / 2.0,
            )
            painter.end()
            return

        # 1) 刻度
        step = self._tick_step()
        intervals = int(math.ceil(self._total / step - 1e-6))
        for index in range(intervals + 1):
            seconds = min(self._total, index * step)
            x = self._x_of(seconds)
            painter.setPen(QPen(QColor("#B0B1B9"), 1.3))
            painter.drawLine(QPointF(x, baseline_y - 11.0), QPointF(x, baseline_y - 3.0))
            painter.setPen(QPen(QColor("#D0D1D8"), 1.0))
            for sub in range(1, 5):
                sub_seconds = seconds + step * sub / 5.0
                if sub_seconds >= self._total:
                    break
                sub_x = self._x_of(sub_seconds)
                painter.drawLine(
                    QPointF(sub_x, baseline_y - 6.5), QPointF(sub_x, baseline_y - 3.0)
                )

        # 2) 底轨
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#E4E4E9"))
        painter.drawRoundedRect(
            QRectF(left, baseline_y - _BAR_HEIGHT / 2.0, right - left, _BAR_HEIGHT),
            _BAR_HEIGHT / 2.0,
            _BAR_HEIGHT / 2.0,
        )

        seg_start, seg_end = self._segment
        start_x = self._x_of(seg_start)
        end_x = self._x_of(max(seg_start, seg_end))
        cover_x = self._x_of(max(0.0, min(self._total, self._cover)))

        # 3) 片段区间（浅紫）与 起点→封面（深紫）
        if end_x - start_x > 1.0:
            painter.setBrush(QColor("#D7C8F6"))
            painter.drawRoundedRect(
                QRectF(start_x, baseline_y - _BAR_HEIGHT / 2.0, end_x - start_x, _BAR_HEIGHT),
                _BAR_HEIGHT / 2.0,
                _BAR_HEIGHT / 2.0,
            )
        solid_right = max(start_x, min(cover_x, end_x))
        if solid_right - start_x > 1.0:
            painter.setBrush(QColor("#7A46D8"))
            painter.drawRoundedRect(
                QRectF(start_x, baseline_y - _BAR_HEIGHT / 2.0, solid_right - start_x, _BAR_HEIGHT),
                _BAR_HEIGHT / 2.0,
                _BAR_HEIGHT / 2.0,
            )

        # 4) 刻度标签（与封面徽标 / 前一个标签重叠时跳过）
        badge_w, badge_h = 36.0, 18.0
        badge_x = max(2.0, min(width - badge_w - 2.0, cover_x - badge_w / 2.0))
        badge_rect = QRectF(badge_x, 0.0, badge_w, badge_h)
        self._badge_rect = badge_rect

        label_font = QFont(self.font())
        label_font.setPixelSize(10)
        label_font.setWeight(QFont.Weight.Medium)
        painter.setFont(label_font)
        metrics = painter.fontMetrics()
        label_height = metrics.height()
        last_label_right = -1.0e9
        for index in range(intervals + 1):
            seconds = min(self._total, index * step)
            text = format_time(seconds)
            text_width = metrics.horizontalAdvance(text)
            if index == 0:
                tx = left
            elif index == intervals:
                tx = right - text_width
            else:
                tx = self._x_of(seconds) - text_width / 2.0
            tx = max(2.0, min(width - text_width - 2.0, tx))
            label_rect = QRectF(tx, 0.0, text_width + 2.0, label_height + 2.0)
            if tx < last_label_right + 4.0 or label_rect.intersects(badge_rect):
                continue
            last_label_right = tx + text_width
            painter.setPen(QColor("#77777F"))
            painter.drawText(
                label_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                text,
            )

        # 5) 封面：黄色竖线 + 徽标 + 圆点
        stem_pen = QPen(QColor(245, 200, 75, 210), 1.8)
        stem_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(stem_pen)
        painter.drawLine(QPointF(cover_x, 23.0), QPointF(cover_x, float(self.height() - 2)))

        pointer = QPainterPath(QPointF(max(badge_x + 1.0, min(badge_x + badge_w - 1.0, cover_x - 5.0)), badge_rect.bottom() - 0.5))
        pointer.lineTo(
            max(badge_x + 1.0, min(badge_x + badge_w - 1.0, cover_x + 5.0)),
            badge_rect.bottom() - 0.5,
        )
        pointer.lineTo(
            max(badge_x + 2.0, min(badge_x + badge_w - 2.0, cover_x)),
            badge_rect.bottom() + 5.5,
        )
        pointer.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#F7CB55"))
        painter.drawPath(pointer)
        painter.drawRoundedRect(badge_rect, 5.5, 5.5)
        badge_font = QFont(self.font())
        badge_font.setPixelSize(10)
        badge_font.setWeight(QFont.Weight.Bold)
        painter.setFont(badge_font)
        painter.setPen(QColor(theme.YELLOW_BADGE_TEXT))
        painter.drawText(badge_rect, Qt.AlignmentFlag.AlignCenter, "封面")

        painter.setPen(QPen(QColor("#FFFFFF"), 1.6))
        painter.setBrush(QColor("#F5C84B"))
        painter.drawEllipse(QPointF(cover_x, baseline_y), 5.6, 5.6)

        # 6) 片段两端手柄（白色胶囊 + 紫色描边 + 中间小竖线）
        for edge, hx in (("start", start_x), ("end", end_x)):
            rect = QRectF(
                hx - _HANDLE_W / 2.0,
                baseline_y - _HANDLE_H / 2.0,
                _HANDLE_W,
                _HANDLE_H,
            )
            active = self._drag == edge or self._hover == edge
            painter.setPen(QPen(QColor("#7A46D8"), 1.7))
            painter.setBrush(QColor("#F0E9FD") if active else QColor("#FFFFFF"))
            painter.drawRoundedRect(rect, 5.5, 5.5)
            grip_pen = QPen(QColor("#7A46D8"), 1.8)
            grip_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            painter.setPen(grip_pen)
            painter.drawLine(
                QPointF(hx, baseline_y - 3.4), QPointF(hx, baseline_y + 3.4)
            )

        # 7) 拖动时在下方显示精确时间
        if self._drag in {"start", "end", "cover"}:
            if self._drag == "start":
                value, tip_x = seg_start, start_x
            elif self._drag == "end":
                value, tip_x = seg_end, end_x
            else:
                value, tip_x = self._cover, cover_x
            tip_font = QFont(self.font())
            tip_font.setPixelSize(10)
            tip_font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(tip_font)
            tip_text = format_time(value)
            tip_w = painter.fontMetrics().horizontalAdvance(tip_text) + 14.0
            tip_x0 = max(2.0, min(width - tip_w - 2.0, tip_x - tip_w / 2.0))
            tip_rect = QRectF(tip_x0, self.height() - 16.0, tip_w, 15.0)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#2C2C31"))
            painter.drawRoundedRect(tip_rect, 5.0, 5.0)
            painter.setPen(QColor("#FFFFFF"))
            painter.drawText(tip_rect, Qt.AlignmentFlag.AlignCenter, tip_text)

        painter.end()