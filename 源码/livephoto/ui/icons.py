# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""界面用矢量图标（对照设计稿重绘）。

全部图标用 QPainter 在 24 栅格上现画，不依赖表情符号或外部图片资源：
换色只改一个参数，Retina 屏与离屏截图里都保持清晰。
线宽、圆角与部件比例按设计稿的线条风格统一。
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


def _arc(
    painter: QPainter,
    cx: float,
    cy: float,
    radius: float,
    start_deg: float,
    span_deg: float,
) -> None:
    rect = QRectF(cx - radius, cy - radius, radius * 2.0, radius * 2.0)
    path = QPainterPath()
    path.arcMoveTo(rect, start_deg)
    path.arcTo(rect, start_deg, span_deg)
    painter.drawPath(path)


def _dotted_ring(
    painter: QPainter,
    center: tuple[float, float],
    radius: float,
    dot_radius: float,
    count: int = 12,
    start_deg: float = 0.0,
) -> None:
    painter.save()
    pen = painter.pen()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(pen.color())
    for index in range(count):
        angle = math.radians(start_deg + index * 360.0 / count)
        x = center[0] + math.cos(angle) * radius
        y = center[1] - math.sin(angle) * radius
        painter.drawEllipse(QPointF(x, y), dot_radius, dot_radius)
    painter.restore()


def _star(
    painter: QPainter,
    cx: float,
    cy: float,
    radius: float,
    inner_ratio: float = 0.32,
) -> None:
    path = QPainterPath()
    for index in range(8):
        angle = math.radians(90.0 - index * 45.0)
        r = radius if index % 2 == 0 else radius * inner_ratio
        x = cx + math.cos(angle) * r
        y = cy - math.sin(angle) * r
        if index == 0:
            path.moveTo(x, y)
        else:
            path.lineTo(x, y)
    path.closeSubpath()
    painter.save()
    pen = painter.pen()
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(pen.color())
    painter.drawPath(path)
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
        # 三条横线 + 错位圆环旋钮（顶 / 底靠右，中间靠左）。
        for y, knob in ((7.1, 15.5), (12.0, 8.6), (16.9, 15.9)):
            painter.drawLine(QPointF(3.6, y), QPointF(knob - 2.6, y))
            painter.drawLine(QPointF(knob + 2.6, y), QPointF(20.4, y))
            painter.drawEllipse(QPointF(knob, y), 2.6, 2.6)
    elif name == "crop":
        # 圆角画框 + 对角两组取景角标。
        painter.drawRoundedRect(QRectF(4.2, 6.0, 15.6, 12.0), 2.8, 2.8)
        _polyline(painter, [(12.6, 9.2), (16.4, 9.2), (16.4, 13.0)])
        _polyline(painter, [(7.6, 11.0), (7.6, 14.8), (11.4, 14.8)])
    elif name in {"speaker", "volume", "speaker_off"}:
        body = QPainterPath(QPointF(4.6, 9.4))
        body.lineTo(8.0, 9.4)
        body.lineTo(12.4, 5.8)
        body.lineTo(12.4, 18.2)
        body.lineTo(8.0, 14.6)
        body.lineTo(4.6, 14.6)
        body.closeSubpath()
        painter.drawPath(body)
        if name == "speaker_off":
            _polyline(painter, [(15.4, 9.8), (20.0, 14.4)])
            _polyline(painter, [(20.0, 9.8), (15.4, 14.4)])
        else:
            waves = (4.2,) if name == "volume" else (4.2, 7.0)
            for radius in waves:
                _arc(painter, 12.4, 12.0, radius, -50.0, 100.0)
    elif name == "expand":
        _polyline(painter, [(9.8, 4.6), (4.6, 4.6), (4.6, 9.8)])
        _polyline(painter, [(14.2, 4.6), (19.4, 4.6), (19.4, 9.8)])
        _polyline(painter, [(19.4, 14.2), (19.4, 19.4), (14.2, 19.4)])
        _polyline(painter, [(4.6, 14.2), (4.6, 19.4), (9.8, 19.4)])
    elif name == "live":
        # 实况圆环：点状外圈 + 中环 + 实心点。
        _dotted_ring(painter, (12.0, 12.0), 8.9, 1.15, count=12)
        painter.drawEllipse(QPointF(12.0, 12.0), 4.7, 4.7)
        painter.save()
        pen = painter.pen()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pen.color())
        painter.drawEllipse(QPointF(12.0, 12.0), 1.75, 1.75)
        painter.restore()
    elif name == "live_plain":
        # HEIC (Live Photo)：细点外圈 + 中环 + 实心点。
        _dotted_ring(painter, (12.0, 12.0), 9.2, 0.82, count=16)
        painter.drawEllipse(QPointF(12.0, 12.0), 4.6, 4.6)
        painter.save()
        pen = painter.pen()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pen.color())
        painter.drawEllipse(QPointF(12.0, 12.0), 1.8, 1.8)
        painter.restore()
    elif name == "image":
        # JPEG：两张叠放的照片，前面一张带山形和太阳。
        back = QPainterPath(QPointF(8.6, 8.2))
        back.lineTo(8.6, 6.6)
        back.quadTo(8.6, 4.4, 10.8, 4.4)
        back.lineTo(18.4, 4.4)
        back.quadTo(20.6, 4.4, 20.6, 6.6)
        back.lineTo(20.6, 12.6)
        back.quadTo(20.6, 14.8, 18.4, 14.8)
        back.lineTo(16.2, 14.8)
        painter.drawPath(back)
        painter.drawRoundedRect(QRectF(3.8, 8.2, 12.6, 11.4), 2.4, 2.4)
        _polyline(painter, [(5.8, 16.8), (8.6, 13.6), (10.8, 15.8), (12.2, 14.4), (14.4, 16.8)])
        painter.save()
        pen = painter.pen()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pen.color())
        painter.drawEllipse(QPointF(12.4, 11.6), 1.0, 1.0)
        painter.restore()
    elif name == "folder":
        path = QPainterPath(QPointF(3.6, 7.6))
        path.quadTo(3.6, 5.6, 5.6, 5.6)
        path.lineTo(8.8, 5.6)
        path.lineTo(11.0, 8.2)
        path.lineTo(18.4, 8.2)
        path.quadTo(20.4, 8.2, 20.4, 10.2)
        path.lineTo(20.4, 17.4)
        path.quadTo(20.4, 19.4, 18.4, 19.4)
        path.lineTo(5.6, 19.4)
        path.quadTo(3.6, 19.4, 3.6, 17.4)
        path.closeSubpath()
        painter.drawPath(path)
    elif name == "swap":
        # 更换视频：上下两条带圆弯的换向箭头。
        top = QPainterPath(QPointF(5.2, 13.2))
        top.arcTo(QRectF(5.2, 8.6, 8.6, 8.6), 180.0, -90.0)
        top.lineTo(16.6, 8.6)
        painter.drawPath(top)
        _polyline(painter, [(14.0, 6.0), (16.6, 8.6), (14.0, 11.2)])
        bottom = QPainterPath(QPointF(18.8, 10.8))
        bottom.arcTo(QRectF(10.2, 10.8, 8.6, 8.6), 0.0, -90.0)
        bottom.lineTo(7.4, 15.4)
        painter.drawPath(bottom)
        _polyline(painter, [(10.0, 12.8), (7.4, 15.4), (10.0, 18.0)])
    elif name == "film":
        # 胶片：圆角外框 + 左右齿孔 + 上下分格。
        painter.drawRoundedRect(QRectF(3.4, 5.2, 17.2, 13.6), 2.2, 2.2)
        painter.drawLine(QPointF(7.9, 5.2), QPointF(7.9, 18.8))
        painter.drawLine(QPointF(16.1, 5.2), QPointF(16.1, 18.8))
        painter.drawLine(QPointF(7.9, 12.0), QPointF(16.1, 12.0))
        painter.save()
        pen = painter.pen()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pen.color())
        for y in (7.4, 11.0, 14.6):
            painter.drawRoundedRect(QRectF(4.9, y, 1.7, 2.0), 0.55, 0.55)
            painter.drawRoundedRect(QRectF(17.4, y, 1.7, 2.0), 0.55, 0.55)
        painter.restore()
    elif name in {"file", "upload"}:
        path = QPainterPath(QPointF(7.6, 3.4))
        path.lineTo(13.0, 3.4)
        path.lineTo(18.4, 8.8)
        path.lineTo(18.4, 18.2)
        path.quadTo(18.4, 20.6, 16.0, 20.6)
        path.lineTo(7.6, 20.6)
        path.quadTo(5.2, 20.6, 5.2, 18.2)
        path.lineTo(5.2, 5.8)
        path.quadTo(5.2, 3.4, 7.6, 3.4)
        path.closeSubpath()
        painter.drawPath(path)
        fold = QPainterPath(QPointF(13.0, 3.4))
        fold.lineTo(13.0, 6.6)
        fold.quadTo(13.0, 8.8, 15.2, 8.8)
        fold.lineTo(18.4, 8.8)
        painter.drawPath(fold)
        if name == "upload":
            painter.drawLine(QPointF(1.8, 13.0), QPointF(11.0, 13.0))
            _polyline(painter, [(8.2, 10.2), (11.0, 13.0), (8.2, 15.8)])
    elif name == "play":
        path = QPainterPath(QPointF(8.6, 5.8))
        path.lineTo(18.6, 12.0)
        path.lineTo(8.6, 18.2)
        path.closeSubpath()
        rounded = QPen(color, stroke * 0.9)
        rounded.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        rounded.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(rounded)
        painter.setBrush(color)
        painter.drawPath(path)
    elif name == "pause":
        painter.save()
        pen = painter.pen()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pen.color())
        painter.drawRoundedRect(QRectF(6.8, 5.4, 3.9, 13.2), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(13.3, 5.4, 3.9, 13.2), 1.5, 1.5)
        painter.restore()
    elif name == "plus":
        painter.drawLine(QPointF(12.0, 5.2), QPointF(12.0, 18.8))
        painter.drawLine(QPointF(5.2, 12.0), QPointF(18.8, 12.0))
    elif name == "check":
        _polyline(painter, [(5.2, 12.4), (9.8, 17.0), (18.8, 7.2)])
    elif name == "trash":
        painter.drawLine(QPointF(4.4, 7.0), QPointF(19.6, 7.0))
        _polyline(painter, [(9.4, 7.0), (9.4, 5.0), (14.6, 5.0), (14.6, 7.0)])
        path = QPainterPath(QPointF(6.6, 7.0))
        path.lineTo(7.3, 18.6)
        path.quadTo(7.4, 20.2, 9.0, 20.2)
        path.lineTo(15.0, 20.2)
        path.quadTo(16.6, 20.2, 16.7, 18.6)
        path.lineTo(17.4, 7.0)
        painter.drawPath(path)
        painter.drawLine(QPointF(10.3, 10.6), QPointF(10.5, 16.8))
        painter.drawLine(QPointF(13.7, 10.6), QPointF(13.5, 16.8))
    elif name == "chevron_left":
        _polyline(painter, [(14.6, 6.2), (8.8, 12.0), (14.6, 17.8)])
    elif name == "chevron_right":
        _polyline(painter, [(9.4, 6.2), (15.2, 12.0), (9.4, 17.8)])
    elif name == "chevron_down":
        _polyline(painter, [(6.8, 9.6), (12.0, 14.8), (17.2, 9.6)])
    elif name == "message":
        # 气泡 + 感叹号（设计稿顶栏的「日志」图标）。
        r = 3.4
        left, top, right, bottom = 3.8, 4.0, 20.2, 17.2
        path = QPainterPath(QPointF(left + r, top))
        path.lineTo(right - r, top)
        path.quadTo(right, top, right, top + r)
        path.lineTo(right, bottom - r)
        path.quadTo(right, bottom, right - r, bottom)
        path.lineTo(10.9, bottom)
        path.lineTo(7.0, 20.6)
        path.lineTo(6.8, bottom)
        path.lineTo(left + r, bottom)
        path.quadTo(left, bottom, left, bottom - r)
        path.lineTo(left, top + r)
        path.quadTo(left, top, left + r, top)
        painter.drawPath(path)
        bang = QPen(color, stroke * 1.08)
        bang.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(bang)
        painter.drawLine(QPointF(12.0, 7.4), QPointF(12.0, 11.6))
        painter.save()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(12.0, 14.4), 1.05, 1.05)
        painter.restore()
    elif name == "sidebar":
        painter.drawRoundedRect(QRectF(3.8, 4.6, 16.4, 14.8), 3.2, 3.2)
        painter.drawLine(QPointF(15.2, 5.4), QPointF(15.2, 18.6))
        bar = QPen(color, 2.2)
        bar.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(bar)
        painter.drawLine(QPointF(17.7, 9.6), QPointF(17.7, 14.4))
    elif name == "cut":
        # 胶片 + 剪刀（步骤 02）。
        painter.drawRoundedRect(QRectF(3.6, 4.4, 15.4, 13.0), 2.0, 2.0)
        painter.drawLine(QPointF(8.0, 10.9), QPointF(15.6, 10.9))
        painter.save()
        pen = painter.pen()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pen.color())
        for y in (6.3, 9.3, 12.3, 15.3):
            painter.drawRoundedRect(QRectF(5.0, y, 1.6, 1.6), 0.5, 0.5)
            painter.drawRoundedRect(QRectF(16.2, y, 1.6, 1.6), 0.5, 0.5)
        painter.restore()
        painter.drawLine(QPointF(15.2, 10.2), QPointF(20.4, 19.6))
        painter.drawLine(QPointF(21.4, 9.8), QPointF(16.6, 18.6))
        painter.drawEllipse(QPointF(16.4, 20.5), 1.85, 1.85)
        painter.drawEllipse(QPointF(20.6, 20.6), 1.85, 1.85)
    elif name == "sparkle_live":
        # 实况圆环 + 魔法棒 + 星芒（步骤 03）。
        _dotted_ring(painter, (10.4, 10.9), 8.5, 1.1, count=14)
        painter.drawEllipse(QPointF(10.4, 10.9), 4.6, 4.6)
        painter.save()
        pen = painter.pen()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(pen.color())
        painter.drawEllipse(QPointF(10.4, 10.9), 1.7, 1.7)
        painter.restore()
        wand = QPen(color, stroke * 1.5)
        wand.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(wand)
        painter.drawLine(QPointF(16.2, 15.4), QPointF(21.2, 20.6))
        _star(painter, 19.0, 4.6, 2.9)
        _star(painter, 22.1, 9.8, 1.7)
    elif name == "sparkle":
        _star(painter, 12.0, 12.0, 8.0)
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