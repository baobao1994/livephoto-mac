# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""剪辑时间尺：刻度、片段范围、播放头与黄色「封面」标记。

只用一条尺替代旧版“深浅两条时间轴”，和下方缩略图条一起构成剪辑区：
- 点击/拖动时间尺 → 跳转播放位置；
- 黄色「封面」徽标 → 跳到封面时刻；
- 紫色横条表示从片段起点到封面；浅紫带表示整个片段区间。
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


class TrimRuler(QWidget):
    """剪辑时间尺。"""

    seek_requested = Signal(float)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(48)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip("点击或拖动时间尺跳转播放位置；点击黄色「封面」跳到封面时刻")
        self._total = 0.0
        self._segment = (0.0, 0.0)
        self._cover = 0.0
        self._position = 0.0
        self._badge_rect = QRectF()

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
        left = 8.0
        right = max(left + 1.0, self.width() - 8.0)
        return left, right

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

    # ── 交互 ────────────────────────────────────────────────
    def mousePressEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton and self._total > 0:
            if not self._badge_rect.isEmpty() and self._badge_rect.contains(event.position()):
                self.seek_requested.emit(self._cover)
            else:
                self.seek_requested.emit(self._time_at(event.position().x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        if event.buttons() & Qt.MouseButton.LeftButton and self._total > 0:
            self.seek_requested.emit(self._time_at(event.position().x()))
            event.accept()
            return
        super().mouseMoveEvent(event)

    # ── 绘制 ────────────────────────────────────────────────
    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = float(self.width())
        left, right = self._span()
        baseline_y = 36.0

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#D6D6DC"))
        painter.drawRoundedRect(QRectF(left, baseline_y - 1.0, right - left, 2.0), 1.0, 1.0)

        if self._total <= 0 or right - left < 40:
            painter.end()
            return

        step = self._tick_step()
        intervals = int(math.ceil(self._total / step - 1e-6))
        label_font = QFont(self.font())
        label_font.setPixelSize(10)
        label_font.setWeight(QFont.Weight.Medium)
        painter.setFont(label_font)
        metrics = painter.fontMetrics()
        label_height = metrics.height()

        cover_x = self._x_of(self._cover)
        badge_width = 36.0
        badge_height = 18.0
        badge_x = max(2.0, min(width - badge_width - 2.0, cover_x - badge_width / 2.0))
        badge_rect = QRectF(badge_x, 1.0, badge_width, badge_height)

        # 刻度线 + 文字标签（重叠的标签跳过，避免末尾刻度与总时长叠字）
        last_label_right = -1.0e9
        for index in range(intervals + 1):
            seconds = min(self._total, index * step)
            x = self._x_of(seconds)
            painter.setPen(QPen(QColor("#A9AAB2"), 1.2))
            painter.drawLine(QPointF(x, baseline_y - 7.0), QPointF(x, baseline_y))
            # 次刻度
            painter.setPen(QPen(QColor("#C9C9D0"), 1.0))
            for sub in range(1, 5):
                sub_seconds = seconds + step * sub / 5.0
                if sub_seconds >= self._total:
                    break
                sub_x = self._x_of(sub_seconds)
                painter.drawLine(
                    QPointF(sub_x, baseline_y - 3.5), QPointF(sub_x, baseline_y)
                )

            text = format_time(seconds)
            text_width = metrics.horizontalAdvance(text)
            if index == 0:
                tx = left
            elif index == intervals:
                tx = right - text_width
            else:
                tx = x - text_width / 2.0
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

        seg_start, seg_end = self._segment
        start_x = self._x_of(seg_start)
        end_x = self._x_of(max(seg_start, seg_end))
        position_x = self._x_of(min(self._total, self._position))

        # 片段区间（浅紫）与 起点→封面（深紫）
        if end_x - start_x > 2.0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#DCD0F8"))
            painter.drawRoundedRect(
                QRectF(start_x, baseline_y - 2.6, end_x - start_x, 5.2), 2.6, 2.6
            )
        if cover_x - start_x > 2.0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#7C45DE"))
            painter.drawRoundedRect(
                QRectF(start_x, baseline_y - 2.8, cover_x - start_x, 5.6), 2.8, 2.8
            )

        # 播放头：深色倒三角 + 细线
        play_pen = QPen(QColor("#2C2C31"), 1.2)
        painter.setPen(play_pen)
        painter.drawLine(QPointF(position_x, 27.0), QPointF(position_x, 42.0))
        triangle = QPainterPath(QPointF(position_x - 4.5, 20.5))
        triangle.lineTo(position_x + 4.5, 20.5)
        triangle.lineTo(position_x, 27.5)
        triangle.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#2C2C31"))
        painter.drawPath(triangle)

        # 封面：黄色竖线 + 圆点 + 「封面」徽标
        stem_pen = QPen(QColor(245, 200, 75, 220), 1.6)
        stem_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(stem_pen)
        painter.drawLine(QPointF(cover_x, 22.0), QPointF(cover_x, float(self.height())))

        self._badge_rect = badge_rect
        pointer = QPainterPath(QPointF(cover_x - 4.5, badge_rect.bottom() - 0.5))
        pointer.lineTo(cover_x + 4.5, badge_rect.bottom() - 0.5)
        pointer.lineTo(cover_x, badge_rect.bottom() + 5.0)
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

        painter.setPen(QPen(QColor("#FFFFFF"), 2.0))
        painter.setBrush(QColor("#F5C84B"))
        painter.drawEllipse(QPointF(cover_x, baseline_y), 5.6, 5.6)
        painter.end()