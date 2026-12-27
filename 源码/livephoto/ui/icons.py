# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""界面用矢量图标。

全部图标用 QPainter 现画，不依赖表情符号或外部图片资源：
换色只改一个参数，Retina 屏与离屏截图里都保持清晰。
"""
from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

_GRID = 24.0


def _pen(color: QColor, stroke: float) -> QPen:
    pen = QPen(color, stroke)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _polyline(painter: QPainter, points: list[tuple[float, float]]) -> None:
    path = QPainterPath(QPointF(*points[0]))
    for point in points[1:]:
        path.lineTo(*point)
    painter.drawPath(path)


def _dotted_ring(
    painter: QPainter,
    center: tuple[float, float],
    radius: float,
    dot_radius: float,
    count: int = 8,
) -> None:
    painter.save()
    brush = painter.brush()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(brush)
    for index in range(count):
        angle = math.radians(index * 360.0 / count + 360.0 / count / 2.0)
        x = center[0] + math.cos(angle) * radius
        y = center[1] + math.sin(angle) * radius
        painter.drawEllipse(QPointF(x, y), dot_radius, dot_radius)
    painter.restore()


def draw_icon(
    painter: QPainter,
    name: str,
    rect: QRectF,
    color: QColor | str,
    stroke: float = 1.7,
) -> None:
    """在 ``rect`` 内绘制名为 ``name`` 的线条图标（24 栅格）。"""
    color = QColor(color)
    if not color.isValid():
        color = QColor("#1D1D1F")
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    scale = min(rect.width(), rect.height()) / _GRID
    painter.translate(
        rect.x() + (rect.width() - _GRID * scale) / 2.0,
        rect.y() + (rect.height() - _GRID * scale) / 2.0,
    )
    painter.scale(scale, scale)
    pen = _pen(color, stroke)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if name == "sliders":
        for y, knob in ((7.0, 15.0), (12.0, 8.5), (17.0, 16.5)):
            painter.drawLine(QPointF(4.0, y), QPointF(knob - 3.0, y))
            painter.drawLine(QPointF(knob + 3.0, y), QPointF(20.0, y))
            painter.drawEllipse(QPointF(knob, y), 2.5, 2.5)
    elif name == "crop":
        _polyline(painter, [(7.5, 3.2), (7.5, 16.5), (20.8, 16.5)])
        _polyline(painter, [(3.2, 7.5), (16.5, 7.5), (16.5, 20.8)])
    elif name in {"speaker", "volume", "speaker_off"}:
        body = QPainterPath(QPointF(3.8, 9.4))
        body.lineTo(7.2, 9.4)
        body.lineTo(11.6, 5.6)
        body.lineTo(11.6, 18.4)
        body.lineTo(7.2, 14.6)
        body.lineTo(3.8, 14.6)
        body.closeSubpath()
        painter.drawPath(body)
        if name == "speaker_off":
            _polyline(painter, [(15.0, 9.6), (20.0, 14.6)])
            _polyline(painter, [(20.0, 9.6), (15.0, 14.6)])
        else:
            waves = (4.2,) if name == "volume" else (4.2, 7.2)
            for radius in waves:
                wave = QPainterPath()
                wave.arcMoveTo(QRectF(11.6 - radius, 12 - radius, radius * 2, radius * 2), -48)
                wave.arcTo(QRectF(11.6 - radius, 12 - radius, radius * 2, radius * 2), -48, 96)
                painter.drawPath(wave)
    elif name == "expand":
        _polyline(painter, [(9.5, 4.2), (4.2, 4.2), (4.2, 9.5)])
        _polyline(painter, [(14.5, 4.2), (19.8, 4.2), (19.8, 9.5)])
        _polyline(painter, [(19.8, 14.5), (19.8, 19.8), (14.5, 19.8)])
        _polyline(painter, [(4.2, 14.5), (4.2, 19.8), (9.5, 19.8)])
    elif name == "live":
        painter.setBrush(color)
        _dotted_ring(painter, (12, 12), 8.1, 1.35, count=8)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(QPointF(12, 12), 3.7, 3.7)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(12, 12), 1.45, 1.45)
    elif name == "live_plain":
        painter.drawEllipse(QPointF(12, 12), 8.2, 8.2)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(12, 12), 3.4, 3.4)
    elif name == "image":
        painter.drawRoundedRect(QRectF(7.2, 4.0, 12.8, 13.0), 2.6, 2.6)
        _polyline(painter, [(4.2, 8.2), (4.2, 17.4)])
        top = QPainterPath()
        top.moveTo(4.2, 17.4)
        top.quadTo(4.2, 20.0, 6.8, 20.0)
        top.lineTo(16.0, 20.0)
        painter.drawPath(top)
        _polyline(painter, [(10.0, 14.2), (12.8, 11.2), (15.6, 14.2)])
        painter.setBrush(color)
        painter.drawEllipse(QPointF(11.4, 8.4), 1.0, 1.0)
    elif name == "folder":
        path = QPainterPath(QPointF(3.4, 7.4))
        path.quadTo(3.4, 5.4, 5.4, 5.4)
        path.lineTo(9.0, 5.4)
        path.lineTo(11.0, 8.0)
        path.lineTo(18.6, 8.0)
        path.quadTo(20.6, 8.0, 20.6, 10.0)
        path.lineTo(20.6, 17.6)
        path.quadTo(20.6, 19.6, 18.6, 19.6)
        path.lineTo(5.4, 19.6)
        path.quadTo(3.4, 19.6, 3.4, 17.6)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "swap":
        _polyline(painter, [(4.6, 9.0), (16.2, 9.0)])
        _polyline(painter, [(13.0, 5.8), (16.4, 9.0), (13.0, 12.2)])
        _polyline(painter, [(19.4, 15.0), (7.8, 15.0)])
        _polyline(painter, [(11.0, 11.8), (7.6, 15.0), (11.0, 18.2)])
    elif name == "film":
        painter.drawRoundedRect(QRectF(3.2, 5.0, 17.6, 14.0), 2.6, 2.6)
        painter.drawLine(QPointF(8.4, 5.0), QPointF(8.4, 19.0))
        painter.drawLine(QPointF(15.6, 5.0), QPointF(15.6, 19.0))
    elif name == "file":
        path = QPainterPath(QPointF(6.8, 3.6))
        path.lineTo(13.6, 3.6)
        path.lineTo(18.4, 8.4)
        path.lineTo(18.4, 20.4)
        path.lineTo(6.8, 20.4)
        path.closeSubpath()
        painter.drawPath(path)
        _polyline(painter, [(13.6, 3.6), (13.6, 8.4), (18.4, 8.4)])
    elif name == "play":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        path = QPainterPath(QPointF(8.2, 5.6))
        path.lineTo(18.6, 12.0)
        path.lineTo(8.2, 18.4)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "pause":
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(6.8, 5.4, 3.8, 13.2), 1.4, 1.4)
        painter.drawRoundedRect(QRectF(13.4, 5.4, 3.8, 13.2), 1.4, 1.4)
    elif name == "plus":
        painter.drawLine(QPointF(12.0, 5.4), QPointF(12.0, 18.6))
        painter.drawLine(QPointF(5.4, 12.0), QPointF(18.6, 12.0))
    elif name == "check":
        _polyline(painter, [(5.4, 12.6), (10.0, 17.0), (18.6, 7.4)])
    elif name == "trash":
        painter.drawLine(QPointF(4.6, 7.0), QPointF(19.4, 7.0))
        _polyline(painter, [(9.2, 7.0), (9.2, 4.8), (14.8, 4.8), (14.8, 7.0)])
        path = QPainterPath(QPointF(6.6, 7.0))
        path.lineTo(7.4, 18.8)
        path.quadTo(7.5, 20.2, 8.9, 20.2)
        path.lineTo(15.1, 20.2)
        path.quadTo(16.5, 20.2, 16.6, 18.8)
        path.lineTo(17.4, 7.0)
        painter.drawPath(path)
        painter.drawLine(QPointF(10.2, 10.4), QPointF(10.5, 16.8))
        painter.drawLine(QPointF(13.8, 10.4), QPointF(13.5, 16.8))
    elif name == "chevron_left":
        _polyline(painter, [(14.6, 6.2), (8.6, 12.0), (14.6, 17.8)])
    elif name == "chevron_right":
        _polyline(painter, [(9.4, 6.2), (15.4, 12.0), (9.4, 17.8)])
    elif name == "chevron_down":
        _polyline(painter, [(6.8, 9.6), (12.0, 14.8), (17.2, 9.6)])
    elif name == "message":
        path = QPainterPath(QPointF(6.6, 4.6))
        path.lineTo(17.4, 4.6)
        path.quadTo(20.0, 4.6, 20.0, 7.2)
        path.lineTo(20.0, 14.2)
        path.quadTo(20.0, 16.8, 17.4, 16.8)
        path.lineTo(12.2, 16.8)
        path.lineTo(8.0, 20.4)
        path.lineTo(8.0, 16.8)
        path.lineTo(6.6, 16.8)
        path.quadTo(4.0, 16.8, 4.0, 14.2)
        path.lineTo(4.0, 7.2)
        path.quadTo(4.0, 4.6, 6.6, 4.6)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(12.0, 8.2), QPointF(12.0, 11.8))
        painter.setBrush(color)
        painter.drawEllipse(QPointF(12.0, 14.2), 0.95, 0.95)
    elif name == "sidebar":
        painter.drawRoundedRect(QRectF(3.8, 4.8, 16.4, 14.4), 3.0, 3.0)
        painter.drawLine(QPointF(14.6, 4.8), QPointF(14.6, 19.2))
    elif name == "upload":
        path = QPainterPath(QPointF(6.8, 3.6))
        path.lineTo(13.6, 3.6)
        path.lineTo(18.4, 8.4)
        path.lineTo(18.4, 20.4)
        path.lineTo(6.8, 20.4)
        path.closeSubpath()
        painter.drawPath(path)
        _polyline(painter, [(13.6, 3.6), (13.6, 8.4), (18.4, 8.4)])
        painter.drawLine(QPointF(12.6, 18.4), QPointF(12.6, 11.6))
        _polyline(painter, [(9.8, 14.2), (12.6, 11.4), (15.4, 14.2)])
    elif name == "cut":
        painter.drawRoundedRect(QRectF(3.0, 5.0, 11.4, 14.0), 2.4, 2.4)
        painter.drawLine(QPointF(8.7, 5.0), QPointF(8.7, 19.0))
        painter.drawEllipse(QPointF(17.6, 8.6), 2.3, 2.3)
        painter.drawEllipse(QPointF(17.6, 15.4), 2.3, 2.3)
        painter.drawLine(QPointF(15.9, 10.2), QPointF(21.4, 15.6))
        painter.drawLine(QPointF(15.9, 13.8), QPointF(21.4, 8.4))
    elif name == "sparkle_live":
        painter.drawEllipse(QPointF(10.2, 13.6), 6.6, 6.6)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(10.2, 13.6), 1.7, 1.7)
        _dotted_ring(painter, (10.2, 13.6), 9.4, 0.95, count=4)
        star = QPainterPath(QPointF(18.8, 2.4))
        star.lineTo(19.8, 5.5)
        star.lineTo(22.9, 6.5)
        star.lineTo(19.8, 7.5)
        star.lineTo(18.8, 10.6)
        star.lineTo(17.8, 7.5)
        star.lineTo(14.7, 6.5)
        star.lineTo(17.8, 5.5)
        star.closeSubpath()
        painter.drawPath(star)
    else:  # 未知图标名：画一个圆点，避免静默失败
        painter.drawEllipse(QPointF(12, 12), 5.0, 5.0)
    painter.restore()


def _render(name: str, color: QColor, size: int, stroke: float, opacity: float = 1.0) -> QPixmap:
    ratio = 2.0
    pixmap = QPixmap(int(size * ratio), int(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    if opacity < 1.0:
        painter.setOpacity(opacity)
    draw_icon(painter, name, QRectF(0, 0, size, size), color, stroke)
    painter.end()
    return pixmap


def make_icon(
    name: str,
    color: QColor | str = "#55565C",
    size: int = 18,
    *,
    disabled_color: QColor | str = "#B4B5BC",
    stroke: float = 1.7,
) -> QIcon:
    """生成包含正常 / 禁用两态的 QIcon。"""
    normal = QColor(color)
    icon = QIcon()
    icon.addPixmap(_render(name, normal, size, stroke), QIcon.Mode.Normal)
    icon.addPixmap(_render(name, normal, size, stroke, 0.45), QIcon.Mode.Active)
    icon.addPixmap(
        _render(name, QColor(disabled_color), size, stroke), QIcon.Mode.Disabled
    )
    return icon


def make_pixmap(
    name: str,
    color: QColor | str = "#55565C",
    size: int = 18,
    stroke: float = 1.7,
) -> QPixmap:
    return _render(name, QColor(color), size, stroke)


def mix(color: QColor | str, other: QColor | str, factor: float) -> QColor:
    """颜色线性插值：factor=0 返回 color，factor=1 返回 other。"""
    first = QColor(color)
    second = QColor(other)
    factor = max(0.0, min(1.0, factor))
    return QColor(
        round(first.red() + (second.red() - first.red()) * factor),
        round(first.green() + (second.green() - first.green()) * factor),
        round(first.blue() + (second.blue() - first.blue()) * factor),
    )