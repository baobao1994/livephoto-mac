# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""界面基础控件：按设计稿自绘的小部件。

QSS 很难把开关、分段按钮、主按钮、步骤条这类细节做到设计稿的质感，
这里统一用轻量 QPainter 绘制，同时保留 QPushButton / QCheckBox 的
可访问性语义（isChecked / clicked / setEnabled 等照常可用）。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QProgressBar, QTextEdit
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .icons import draw_icon, make_icon, mix


def ui_font(pixel_size: float, weight: int = 400) -> QFont:
    """按应用字体生成指定像素字号与字重的字体。"""
    font = QFont(QApplication.font())
    font.setPixelSize(int(round(pixel_size)))
    try:
        font.setWeight(QFont.Weight(int(weight)))
    except ValueError:
        font.setBold(weight >= 600)
    return font


def repolish(widget: QWidget) -> None:
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


# ── 窗口顶部 ────────────────────────────────────────────────
class TrafficLights(QWidget):
    """红黄绿三个窗口按钮（无边框窗口自绘）。"""

    close_clicked = Signal()
    minimize_clicked = Signal()
    zoom_clicked = Signal()

    _COLORS = ("#FF5F57", "#FEBC2E", "#28C840")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(66, 22)
        self.setMouseTracking(True)
        self._hover = -1

    _CENTERS = (10.0, 31.0, 52.0)

    def _index_at(self, x: float) -> int:
        for index, cx in enumerate(self._CENTERS):
            if abs(x - cx) <= 10.5:
                return index
        return -1

    def mouseMoveEvent(self, event) -> None:
        index = self._index_at(event.position().x())
        if index != self._hover:
            self._hover = index
            self.update()

    def leaveEvent(self, event) -> None:
        self._hover = -1
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        index = self._index_at(event.position().x())
        if index == 0:
            self.close_clicked.emit()
        elif index == 1:
            self.minimize_clicked.emit()
        elif index == 2:
            self.zoom_clicked.emit()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        cy = 11.0
        for index, cx in enumerate(self._CENTERS):
            color = QColor(self._COLORS[index])
            if index == self._hover:
                color = color.darker(112)
            painter.setPen(QPen(color.darker(125), 0.8))
            painter.setBrush(color)
            painter.drawEllipse(QPointF(cx, cy), 6.5, 6.5)
            if index == self._hover:
                glyph = QColor(60, 20, 10, 170)
                painter.setPen(QPen(glyph, 1.4))
                if index == 0:
                    painter.drawLine(QPointF(cx - 2.8, cy - 2.8), QPointF(cx + 2.8, cy + 2.8))
                    painter.drawLine(QPointF(cx + 2.8, cy - 2.8), QPointF(cx - 2.8, cy + 2.8))
                elif index == 1:
                    painter.drawLine(QPointF(cx - 4.3, cy), QPointF(cx + 4.3, cy))
                else:
                    painter.drawLine(QPointF(cx - 4.3, cy), QPointF(cx + 4.3, cy))
                    painter.drawLine(QPointF(cx, cy - 4.3), QPointF(cx, cy + 4.3))


class BrandBadge(QWidget):
    """渐变紫圆角方块 + 白色播放三角 + 实况圆环（对照设计稿）。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(40, 40)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        scale = self.width() / 36.0
        painter.scale(scale, scale)
        rect = QRectF(1.5, 1.5, 33, 33)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        gradient.setColorAt(0.0, QColor("#9B66F5"))
        gradient.setColorAt(0.55, QColor(theme.PRIMARY_TOP))
        gradient.setColorAt(1.0, QColor(theme.PRIMARY_BOTTOM))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawRoundedRect(rect, 10.5, 10.5)
        painter.setPen(QPen(QColor(255, 255, 255, 46), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(0.7, 0.7, -0.7, -0.7), 9.8, 9.8)

        white = QColor("#FFFFFF")
        # 右上角实况圆环：点状外圈 + 中环 + 实心点
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 235))
        ring_center = QPointF(25.0, 13.4)
        for index in range(16):
            angle = math.radians(index * 22.5)
            painter.drawEllipse(
                QPointF(
                    ring_center.x() + math.cos(angle) * 8.6,
                    ring_center.y() + math.sin(angle) * 8.6,
                ),
                1.05,
                1.05,
            )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 240), 1.6))
        painter.drawEllipse(ring_center, 4.6, 4.6)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(white)
        painter.drawEllipse(ring_center, 1.7, 1.7)

        # 左下角白色播放三角（圆角）
        play = QPainterPath(QPointF(7.6, 12.8))
        play.lineTo(7.6, 26.8)
        play.lineTo(21.4, 19.8)
        play.closeSubpath()
        rounded = QPen(QColor("#F6F0FF"), 2.4)
        rounded.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        rounded.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(rounded)
        painter.setBrush(QColor("#F6F0FF"))
        painter.drawPath(play)


class PrivacyPill(QWidget):
    """"本机处理 · 不上传" 绿色胶囊。"""

    def __init__(self, text: str = "本机处理 · 不上传", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._text = text
        self._font = ui_font(12, 600)
        metrics = QFontMetrics(self._font)
        self.setFixedSize(metrics.horizontalAdvance(text) + 48, 30)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0, 0, self.width(), self.height())
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(theme.GREEN_SOFT))
        painter.drawRoundedRect(rect, 15, 15)

        color = QColor(theme.GREEN)
        center = QPointF(16.5, self.height() / 2.0)
        painter.setBrush(color)
        painter.drawEllipse(center, 2.0, 2.0)
        pen = QPen(color, 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for radius in (5.5, 8.8):
            arc = QPainterPath()
            arc.arcMoveTo(QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2), 140)
            arc.arcTo(QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2), 140, 80)
            painter.drawPath(arc)

        painter.setFont(self._font)
        painter.setPen(color)
        painter.drawText(
            QRectF(31, 0, self.width() - 37, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self._text,
        )


class IconButton(QPushButton):
    """方形图标按钮（顶部工具栏 / 删除片段等）。"""

    def __init__(
        self,
        icon_name: str,
        tooltip: str = "",
        *,
        size: int = 30,
        icon_size: int = 18,
        color: str = "#5E5F66",
        object_name: str = "headerIcon",
        checkable: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName(object_name)
        self._icon_name = icon_name
        self._icon_color = color
        self._icon_size = icon_size
        self.setFixedSize(size, size)
        self.setIconSize(QSize(icon_size, icon_size))
        self.setIcon(make_icon(icon_name, color, icon_size))
        if tooltip:
            self.setToolTip(tooltip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCheckable(checkable)


# ── 开关与复选框 ────────────────────────────────────────────
class SoftSwitch(QAbstractButton):
    """圆角滑动开关；``text()`` 仅用于无障碍标签，不绘制。"""

    def __init__(self, parent: QWidget | None = None, *, width: int = 40, height: int = 23) -> None:
        super().__init__(parent)
        self._track = (width, height)
        self.setCheckable(True)
        self.setFixedSize(width, height)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._hover = False

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width, height = self._track
        enabled = self.isEnabled()
        checked = self.isChecked()
        rect = QRectF(0.5, 0.5, width - 1.0, height - 1.0)
        radius = rect.height() / 2.0
        if checked:
            gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            gradient.setColorAt(0.0, QColor(theme.PRIMARY_TOP))
            gradient.setColorAt(1.0, QColor(theme.PRIMARY_BOTTOM))
            track = gradient
            if not enabled:
                track = mix(theme.PRIMARY, theme.SIDEBAR_BG, 0.55)
        else:
            base = "#CCCDD4" if self._hover and enabled else "#D5D6DC"
            track = QColor(base if enabled else "#E2E2E7")
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(track)
        painter.drawRoundedRect(rect, radius, radius)

        knob_radius = radius - 2.6
        cx = (width - radius) if checked else radius
        cy = height / 2.0
        painter.setBrush(QColor(0, 0, 0, 26))
        painter.drawEllipse(QPointF(cx, cy + 0.8), knob_radius, knob_radius)
        painter.setBrush(QColor("#FFFFFF") if enabled else QColor("#F4F4F6"))
        painter.drawEllipse(QPointF(cx, cy), knob_radius, knob_radius)


class SoftCheckBox(QCheckBox):
    """自绘圆角复选框：紫色勾选框 + 文本。"""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumHeight(24)
        self._hover = False

    def sizeHint(self) -> QSize:
        metrics = QFontMetrics(ui_font(12.5, 500))
        return QSize(26 + metrics.horizontalAdvance(self.text()) + 2, 24)

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()

    def hitButton(self, pos) -> bool:  # noqa: N802 - Qt 命名
        return self.rect().contains(pos)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        enabled = self.isEnabled()
        checked = self.isChecked()
        side = 16.0
        box = QRectF(1.0, (self.height() - side) / 2.0, side, side)
        if checked:
            fill = QColor(theme.PRIMARY) if enabled else QColor("#B9A7EC")
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(fill)
            painter.drawRoundedRect(box, 4.5, 4.5)
            draw_icon(
                painter,
                "check",
                box.adjusted(2.2, 2.2, -2.2, -2.2),
                QColor("#FFFFFF") if enabled else QColor("#F1ECFD"),
                2.6,
            )
        else:
            border = "#FFFFFF" if enabled else "#EFEFF2"
            painter.setPen(
                QPen(
                    QColor(theme.PRIMARY if (self._hover and enabled) else ("#BFBFC8" if enabled else "#DDDDE2")),
                    1.4,
                )
            )
            painter.setBrush(QColor(border))
            painter.drawRoundedRect(box.adjusted(0.7, 0.7, -0.7, -0.7), 4.0, 4.0)

        painter.setFont(ui_font(12.5, 500))
        painter.setPen(QColor(theme.TEXT if enabled else theme.TEXT_FAINT))
        painter.drawText(
            QRectF(25.0, 0.0, self.width() - 25.0, self.height()),
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
            self.text(),
        )


# ── 分段标签页 ──────────────────────────────────────────────
class SegmentedTabs(QFrame):
    currentChanged = Signal(int)

    def __init__(self, labels: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("segTrack")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(2)
        self._buttons: list[QPushButton] = []
        self._current = 0
        for index, label in enumerate(labels):
            button = QPushButton(label)
            button.setObjectName("segTab")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.clicked.connect(lambda _checked=False, i=index: self.setCurrentIndex(i))
            layout.addWidget(button)
            self._buttons.append(button)
        if self._buttons:
            self._buttons[0].setChecked(True)

    def currentIndex(self) -> int:
        return self._current

    def setCurrentIndex(self, index: int) -> None:
        if not (0 <= index < len(self._buttons)):
            return
        changed = index != self._current
        self._current = index
        for i, button in enumerate(self._buttons):
            button.setChecked(i == index)
        if changed:
            self.currentChanged.emit(index)


# ── 主操作按钮 ──────────────────────────────────────────────
class PrimaryButton(QPushButton):
    """紫色渐变主按钮：居中文字 + 右侧实况圆环图标。"""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self) -> QSize:
        metrics = QFontMetrics(ui_font(15, 600))
        return QSize(max(200, metrics.horizontalAdvance(self.text()) + 76), 46)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        enabled = self.isEnabled()
        if enabled:
            top, bottom = theme.PRIMARY_TOP, theme.PRIMARY_BOTTOM
            if self.isDown():
                top, bottom = theme.PRIMARY_PRESSED_TOP, theme.PRIMARY_PRESSED_BOTTOM
            elif self.underMouse():
                top, bottom = theme.PRIMARY_HOVER_TOP, theme.PRIMARY_HOVER_BOTTOM
            gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            gradient.setColorAt(0.0, QColor(top))
            gradient.setColorAt(1.0, QColor(bottom))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gradient)
        else:
            gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
            gradient.setColorAt(0.0, QColor("#CBB9F8"))
            gradient.setColorAt(1.0, QColor("#B79DF5"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(gradient)
        painter.drawRoundedRect(rect, 12, 12)

        color = QColor("#FFFFFF") if enabled else QColor(255, 255, 255, 235)
        painter.setFont(ui_font(15, 600))
        painter.setPen(color)
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.text())
        draw_icon(
            painter,
            "live",
            QRectF(self.width() - 38.0, (self.height() - 18.0) / 2.0, 18.0, 18.0),
            QColor(255, 255, 255, 230) if enabled else QColor(255, 255, 255, 190),
            1.7,
        )


# ── 拖放区插画与步骤条 ──────────────────────────────────────
class DropIllustration(QWidget):
    """拖放区中心的摄像机 + 实况圆环插画（对照设计稿）。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(200, 134)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.scale(self.width() / 176.0, self.height() / 118.0)
        purple = QColor("#7B45DD")

        # 浅紫大圆底
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#E6DCF8"))
        painter.drawEllipse(QPointF(88, 63), 54, 54)

        # 摄像机：圆角机身 + 右侧锥形镜头
        pen = QPen(purple, 4.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(QRectF(50, 44, 52, 37), 10, 10)
        cone = QPainterPath(QPointF(102, 55))
        cone.lineTo(121, 44)
        cone.lineTo(121, 85)
        cone.lineTo(102, 74)
        cone.closeSubpath()
        painter.drawPath(cone)

        # 右上角实况圆环：点状外圈 + 开口弧环 + 靶心环
        ring_center = QPointF(131, 32)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(purple)
        for index in range(14):
            angle = math.radians(index * 360.0 / 14 + 12)
            painter.drawEllipse(
                QPointF(
                    ring_center.x() + math.cos(angle) * 23.0,
                    ring_center.y() + math.sin(angle) * 23.0,
                ),
                2.2,
                2.2,
            )
        arc_pen = QPen(purple, 3.6)
        arc_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(arc_pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        arc_rect = QRectF(
            ring_center.x() - 13.0, ring_center.y() - 13.0, 26.0, 26.0
        )
        arc = QPainterPath()
        arc.arcMoveTo(arc_rect, 245.0)
        arc.arcTo(arc_rect, 245.0, -280.0)
        painter.drawPath(arc)
        target_pen = QPen(purple, 4.4)
        target_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(target_pen)
        painter.drawEllipse(ring_center, 5.0, 5.0)

        # 左下角加号徽标：白色描边 + 紫色渐变圆 + 白色加号
        plus_center = QPointF(44, 88)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(plus_center, 17.5, 17.5)
        gradient = QLinearGradient(
            QPointF(plus_center.x(), plus_center.y() - 14),
            QPointF(plus_center.x(), plus_center.y() + 14),
        )
        gradient.setColorAt(0.0, QColor("#9B66F5"))
        gradient.setColorAt(1.0, QColor("#7340DA"))
        painter.setBrush(gradient)
        painter.drawEllipse(plus_center, 14.0, 14.0)
        plus_pen = QPen(QColor("#FFFFFF"), 3.2)
        plus_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(plus_pen)
        painter.drawLine(QPointF(44, 81.5), QPointF(44, 94.5))
        painter.drawLine(QPointF(37.5, 88), QPointF(50.5, 88))


class StepIconsRow(QWidget):
    """导入页底部的大图标步骤条。"""

    LABELS = ("01 导入视频", "02 剪辑与选封面", "03 一键生成")
    ICONS = ("upload", "cut", "sparkle_live")

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(116)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = self.width()
        centers = (width * 0.20, width * 0.5, width * 0.80)
        icon_size = 60.0
        icon_top = 8.0
        icon_mid = icon_top + icon_size / 2.0

        connector_pen = QPen(QColor("#B9BAC2"), 1.6)
        connector_pen.setStyle(Qt.PenStyle.CustomDashLine)
        connector_pen.setDashPattern([4, 4])
        connector_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        for index in range(2):
            start = centers[index] + icon_size / 2.0 + 18
            end = centers[index + 1] - icon_size / 2.0 - 18
            y = icon_mid - 8.0
            painter.setPen(connector_pen)
            painter.drawLine(QPointF(start, y), QPointF(end - 3, y))
            painter.drawLine(QPointF(end - 9, y - 5), QPointF(end, y))
            painter.drawLine(QPointF(end - 9, y + 5), QPointF(end, y))

        for index, center in enumerate(centers):
            current = index == 0
            color = QColor("#6C6D76") if current else QColor("#A8A9B1")
            draw_icon(
                painter,
                self.ICONS[index],
                QRectF(center - icon_size / 2.0, icon_top, icon_size, icon_size),
                color,
                1.5,
            )
            painter.setFont(ui_font(14, 600 if current else 500))
            painter.setPen(QColor(theme.TEXT if current else "#63636B"))
            painter.drawText(
                QRectF(center - 100, icon_top + icon_size + 8, 200, 24),
                Qt.AlignmentFlag.AlignCenter,
                self.LABELS[index],
            )


class StepBar(QWidget):
    """编辑页底部文字步骤条：01 导入视频 —— 02 剪辑与选封面 —— 03 一键生成。"""

    LABELS = ("01 导入视频", "02 剪辑与选封面", "03 一键生成")

    def __init__(self, current: int = 1, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._current = current
        self.setFixedHeight(46)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_current(self, current: int) -> None:
        self._current = current
        self.update()

    def current(self) -> int:
        return self._current

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        fonts = [ui_font(14, 700 if i == self._current else 500) for i in range(3)]
        widths = [QFontMetrics(f).horizontalAdvance(t) for f, t in zip(fonts, self.LABELS)]
        gap = 14.0
        line = 46.0
        total = sum(widths) + 2 * (gap * 2 + line)
        x = (self.width() - total) / 2.0
        y = self.height() / 2.0

        for index, (label, font, text_width) in enumerate(zip(self.LABELS, fonts, widths)):
            if index == self._current:
                color = QColor(theme.TEXT)
            elif index < self._current:
                color = QColor(theme.TEXT)
            else:
                color = QColor("#9A9AA2")
            painter.setFont(font)
            painter.setPen(color)
            painter.drawText(
                QRectF(x, 0, text_width, self.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                label,
            )
            x += text_width
            if index < 2:
                x += gap
                pen = QPen(
                    QColor("#8E8E96") if index < self._current else QColor("#B6B7BE"),
                    1.5,
                )
                if index >= self._current:
                    pen.setStyle(Qt.PenStyle.CustomDashLine)
                    pen.setDashPattern([3.5, 4])
                pen.setCapStyle(Qt.PenCapStyle.RoundCap)
                painter.setPen(pen)
                painter.drawLine(QPointF(x, y), QPointF(x + line, y))
                x += line + gap


# ── 片段选择条 ──────────────────────────────────────────────
class SegmentChips(QWidget):
    """多片段切换条（对外保持 QListWidget 风格的 count/currentRow API）。"""

    currentRowChanged = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(8)
        self._buttons: list[QPushButton] = []
        self._current = -1

    def count(self) -> int:
        return len(self._buttons)

    def currentRow(self) -> int:
        return self._current

    def set_segments(self, labels: list[str], current: int | None = None) -> None:
        for button in self._buttons:
            self._layout.removeWidget(button)
            button.setParent(None)
            button.deleteLater()
        self._buttons = []
        for index, text in enumerate(labels):
            button = QPushButton(text)
            button.setObjectName("segmentChip")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda _checked=False, i=index: self._activate(i))
            self._layout.addWidget(button)
            self._buttons.append(button)
        target = self._current if current is None else current
        if not labels:
            target = -1
        else:
            target = max(0, min(len(labels) - 1, target))
        self._current = target
        for i, button in enumerate(self._buttons):
            button.setChecked(i == target)
        self._apply_icons(target)

    def _apply_icons(self, target: int) -> None:
        for i, button in enumerate(self._buttons):
            color = "#6A3BD0" if i == target else "#7A7A83"
            button.setIcon(make_icon("film", color, 14))
            button.setIconSize(QSize(14, 14))

    def _activate(self, index: int) -> None:
        if index == self._current:
            if 0 <= index < len(self._buttons):
                self._buttons[index].setChecked(True)
            return
        self.setCurrentRow(index)

    def setCurrentRow(self, row: int) -> None:
        if row == self._current or not (0 <= row < len(self._buttons)):
            return
        self._current = row
        for i, button in enumerate(self._buttons):
            button.setChecked(i == row)
        self._apply_icons(row)
        self.currentRowChanged.emit(row)


# ── 输出格式行 ──────────────────────────────────────────────
class FormatOptionRow(QFrame):
    """单选项行：HEIC (Live Photo) / JPEG + MOV。"""

    toggled = Signal(bool)

    def __init__(self, key: str, title: str, icon_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.key = key
        self.setObjectName("formatRow")
        self.setProperty("selected", False)
        self.setProperty("hovered", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(34)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 0, 12, 0)
        layout.setSpacing(9)
        self._icon_name = icon_name
        self._icon_label = QLabel(self)
        self._icon_label.setFixedSize(18, 18)
        self._icon_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.text_label = QLabel(title, self)
        self.text_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self._icon_label)
        layout.addWidget(self.text_label)
        layout.addStretch(1)
        # 选中时右侧出现紫色圆形对勾，配合紫色描边与浅紫底，让当前格式一眼可辨。
        self.mark_label = QLabel(self)
        self.mark_label.setObjectName("formatMark")
        self.mark_label.setFixedSize(18, 18)
        self.mark_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mark_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.mark_label.setPixmap(make_icon("check", "#FFFFFF", 11).pixmap(11, 11))
        self.mark_label.hide()
        layout.addWidget(self.mark_label)

        self.check = SoftCheckBox(title, self)
        self.check.hide()
        self.check.toggled.connect(self._on_check_toggled)
        self._apply()

    def _on_check_toggled(self, checked: bool) -> None:
        self._apply()
        self.toggled.emit(checked)

    def set_selected(self, selected: bool) -> None:
        if self.check.isChecked() != selected:
            self.check.setChecked(selected)
        else:
            self._apply()

    def _apply(self) -> None:
        selected = self.check.isChecked()
        self.setProperty("selected", selected)
        repolish(self)
        self.mark_label.setVisible(selected)
        if selected:
            color = "#6A3BD0"
            style = f"color: {color}; font-size: 13px; font-weight: 600;"
            icon_color = theme.PRIMARY
        else:
            color = theme.TEXT_MUTED
            style = f"color: {color}; font-size: 13px; font-weight: 500;"
            icon_color = "#9C9DA5"
        self.text_label.setStyleSheet(style)
        self._icon_label.setPixmap(make_icon(self._icon_name, icon_color, 18).pixmap(18, 18))

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self.setProperty("hovered", True)
        repolish(self)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self.setProperty("hovered", False)
        repolish(self)
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self.isEnabled()
            and self.rect().contains(event.position().toPoint())
            and not self.check.isChecked()
        ):
            self.check.setChecked(True)
        super().mouseReleaseEvent(event)


# ── 下拉框 ──────────────────────────────────────────────────
class InlineComboBox(QComboBox):
    """无边框下拉框，右侧自绘小箭头。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMinimumHeight(28)
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        view = self.view()
        view.setSpacing(2)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = theme.PRIMARY if (self.underMouse() and self.isEnabled()) else ("#7A7A83" if self.isEnabled() else theme.TEXT_FAINT)
        draw_icon(
            painter,
            "chevron_down",
            QRectF(self.width() - 15.0, (self.height() - 13.0) / 2.0, 13.0, 13.0),
            color,
            1.9,
        )


# ── 选项卡片 ────────────────────────────────────────────────
class OptionCard(QFrame):
    """附加输出选项卡片：标题 + 说明 + 右侧开关。"""

    def __init__(
        self,
        title: str,
        subtitle: str,
        switch_text: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("optionCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(7)
        top = QHBoxLayout()
        top.setSpacing(10)
        column = QVBoxLayout()
        column.setSpacing(1)
        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("optionTitle")
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.subtitle_label = QLabel(subtitle, self)
        self.subtitle_label.setObjectName("optionHint")
        self.subtitle_label.setWordWrap(True)
        self.subtitle_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        column.addWidget(self.title_label)
        column.addWidget(self.subtitle_label)
        self.check = SoftSwitch(self)
        self.check.setText(switch_text)
        top.addLayout(column, 1)
        top.addWidget(self.check, 0, Qt.AlignmentFlag.AlignTop)
        outer.addLayout(top)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.body.setSpacing(8)
        outer.addLayout(self.body)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if not self.check.isEnabled():
            return
        child = self.childAt(event.position().toPoint())
        if child is None or child in (self.title_label, self.subtitle_label):
            self.check.toggle()
        super().mouseReleaseEvent(event)


class EmptyRangeBar(QWidget):
    """未导入视频时占位用的灰色时长范围条。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(26)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = self.width()
        cy = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#DADAE0"))
        painter.drawRoundedRect(QRectF(8, cy - 2.5, width - 16, 5), 2.5, 2.5)
        for cx in (8.5, width - 8.5):
            painter.setBrush(QColor(0, 0, 0, 24))
            painter.drawEllipse(QPointF(cx, cy + 0.8), 8.5, 8.5)
            painter.setBrush(QColor("#FFFFFF"))
            painter.drawEllipse(QPointF(cx, cy), 8.5, 8.5)
            painter.setBrush(QColor("#D2D2D9"))
            painter.drawEllipse(QPointF(cx, cy), 6.0, 6.0)


class Divider(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("divider")
        self.setFixedHeight(1)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

# ── 顶栏日志浮层 ────────────────────────────────────────────
class LogPopover(QWidget):
    """锚定在顶栏「日志」按钮下方的浮层卡片（Qt.Popup，点外部自动收起）。

    以前日志面板塞在侧栏底部，展开时会挤压保存路径与主按钮；改成浮层后
    内容有独立空间（状态 + 进度条 + 可滚动日志），也不影响侧栏布局。
    """

    closed = Signal()
    CARD_WIDTH = 322
    CARD_MARGIN = 14

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setObjectName("logPopover")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(
            self.CARD_MARGIN, 10, self.CARD_MARGIN, 18
        )
        outer.setSpacing(0)

        card = QFrame(self)
        card.setObjectName("logPopoverCard")
        card.setFixedWidth(self.CARD_WIDTH)
        outer.addWidget(card)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(30)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(24, 18, 48, 88))
        card.setGraphicsEffect(shadow)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(4)
        title = QLabel("处理日志", card)
        title.setObjectName("logPopoverTitle")
        header.addWidget(title)
        header.addStretch(1)
        self.clear_button = QPushButton("清空", card)
        self.clear_button.setObjectName("popoverLink")
        self.clear_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.clear_button.setToolTip("清空当前日志")
        self.close_button = QPushButton("收起", card)
        self.close_button.setObjectName("popoverLink")
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.close_button.setToolTip("收起日志浮层")
        header.addWidget(self.clear_button)
        header.addWidget(self.close_button)
        layout.addLayout(header)

        self.status_label = QLabel("请先选择视频", card)
        self.status_label.setObjectName("statusLabel")
        layout.addWidget(self.status_label)

        self.progress_bar = QProgressBar(card)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        layout.addWidget(self.progress_bar)

        self.log_edit = QTextEdit(card)
        self.log_edit.setObjectName("logEdit")
        self.log_edit.setReadOnly(True)
        self.log_edit.setFrameShape(QFrame.Shape.NoFrame)
        self.log_edit.setPlaceholderText("处理进度和提示会显示在这里")
        self.log_edit.setFixedHeight(186)
        layout.addWidget(self.log_edit)

        self.clear_button.clicked.connect(self.log_edit.clear)
        self.close_button.clicked.connect(self.hide)

    def popup_at(self, anchor: QWidget) -> None:
        """在 ``anchor`` 按钮正下方靠右弹出（带屏幕边界收敛）。"""
        self.adjustSize()
        hint = self.sizeHint()
        width = max(hint.width(), self.CARD_WIDTH + self.CARD_MARGIN * 2)
        height = max(hint.height(), 200)
        bottom_right = anchor.mapToGlobal(QPoint(anchor.width(), anchor.height()))
        x = bottom_right.x() - self.CARD_WIDTH - self.CARD_MARGIN
        y = bottom_right.y() + 2
        screen = anchor.screen()
        if screen is not None:
            area = screen.availableGeometry()
            x = max(area.left() + 8, min(x, area.right() - width - 8))
            y = max(area.top() + 8, min(y, area.bottom() - height - 8))
        self.move(x, y)
        self.show()
        self.raise_()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().hideEvent(event)
        self.closed.emit()
