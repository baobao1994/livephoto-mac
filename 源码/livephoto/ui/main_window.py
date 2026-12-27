# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QThread, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QCloseEvent,
    QDesktopServices,
    QDragEnterEvent,
    QDropEvent,
    QFontMetrics,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QListWidget,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..core.models import (
    MAX_CLIP_DURATION,
    ClipSegment,
    ConversionOptions,
    OutputBundle,
    VideoInfo,
    cover_is_wallpaper_safe,
)
from ..core.macos_photos import import_live_photo, open_photos_app
from ..core.pipeline import Converter
from ..core.probe import probe_video
from ..core.tools import Toolchain
from ..core.wallpaper_devices import (
    DEFAULT_WALLPAPER_DEVICE_KEY,
    WallpaperDevice,
    get_wallpaper_device,
    grouped_wallpaper_devices,
)
from .frame_preview import (
    FramePreviewStrip,
    FramePreviewWorker,
    END_PREVIEW_MARGIN,
    dispose_worker_thread,
    preview_thumb_size,
    stop_worker_thread,
)
from .player import VideoPlayer
from .theme import APP_STYLE
from .time_spinbox import TimeSpinBox, format_time
from .preview import PreviewDialog
from .worker import BatchConversionWorker, ProbeWorker


# 静图格式说明。HEIC 是 iPhone 相机原生格式，同画质体积约为 JPEG 的三分之一。
STILL_FORMAT_HINT = "iPhone 相机原生格式，同画质体积约为 JPEG 的三分之一"
# 预览抽帧的防抖间隔：拖动时间时不必每毫秒都开一个 ffmpeg。
PREVIEW_DEBOUNCE_MS = 170
# 判断封面是否在推荐位置（片段正中）的容差：起止时间精度是 0.01 秒。
RECOMMENDED_TOLERANCE = 0.006


class BrandIcon(QWidget):
    """顶部品牌标：靛蓝渐变圆角方块 + 同心圆环（Live 的波纹）。"""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(48, 48)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0.5, 0.5, self.width() - 1.0, self.height() - 1.0)
        path = QPainterPath()
        path.addRoundedRect(rect, 15.0, 15.0)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor("#6A7BFF"))
        gradient.setColorAt(1.0, QColor("#8B5CF6"))
        painter.fillPath(path, gradient)
        painter.save()
        painter.setClipPath(path)
        shine = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.center().y()))
        shine.setColorAt(0.0, QColor(255, 255, 255, 62))
        shine.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(rect, shine)
        painter.restore()
        center = rect.center()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for radius, alpha in ((15.5, 236), (10.2, 196)):
            pen = QPen(QColor(255, 255, 255, alpha))
            pen.setWidthF(1.8)
            painter.setPen(pen)
            painter.drawEllipse(center, radius, radius)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 242))
        painter.drawEllipse(center, 3.6, 3.6)
        painter.setBrush(QColor("#FFC24D"))
        painter.drawEllipse(QPointF(rect.right() - 10.0, rect.top() + 10.0), 2.8, 2.8)
        painter.end()


class SidePanel(QFrame):
    """右侧深色汇总栏：自绘渐变底、两团极光光晕与细描边。"""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("sidePanel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, _event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(rect, 26.0, 26.0)
        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        base.setColorAt(0.0, QColor("#12223F"))
        base.setColorAt(0.48, QColor("#0C1A34"))
        base.setColorAt(1.0, QColor("#0A142C"))
        painter.fillPath(path, base)
        painter.save()
        painter.setClipPath(path)
        top_glow = QRadialGradient(
            QPointF(rect.width() * 0.88, rect.height() * 0.06), rect.width() * 0.95
        )
        top_glow.setColorAt(0.0, QColor(102, 118, 255, 96))
        top_glow.setColorAt(1.0, QColor(102, 118, 255, 0))
        painter.fillRect(rect, top_glow)
        bottom_glow = QRadialGradient(
            QPointF(rect.width() * 0.04, rect.height() * 0.94), rect.width() * 1.0
        )
        bottom_glow.setColorAt(0.0, QColor(46, 213, 191, 44))
        bottom_glow.setColorAt(1.0, QColor(46, 213, 191, 0))
        painter.fillRect(rect, bottom_glow)
        painter.restore()
        pen = QPen(QColor(255, 255, 255, 26))
        pen.setWidthF(1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.end()


class DropArea(QFrame):
    file_dropped = Signal(str)
    clicked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("dropArea")
        self.setAcceptDrops(True)
        self.setMinimumHeight(132)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setProperty("hasFile", False)
        self.icon = QLabel("＋")
        self.icon.setObjectName("dropIcon")
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setFixedSize(46, 46)
        self.text = QLabel("把视频拖到这里")
        self.text.setObjectName("dropText")
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtext = QLabel("或点击这里选择文件 · 支持 MP4 / MOV / MKV / AVI")
        self.subtext.setObjectName("dropSubtext")
        self.subtext.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for label in (self.icon, self.text, self.subtext):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self._layout = QVBoxLayout(self)
        self._set_empty_layout()

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            child = item.layout()
            if child is not None:
                DropArea._clear_layout(child)

    def _set_empty_layout(self) -> None:
        self._clear_layout(self._layout)
        self._layout.setContentsMargins(24, 18, 24, 18)
        self._layout.setSpacing(6)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setFixedSize(46, 46)
        self.text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtext.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignHCenter)
        self._layout.addWidget(self.text)
        self._layout.addWidget(self.subtext)

    def set_selected(self, path: Path) -> None:
        """选好视频后收成一条紧凑的文件栏，把首屏空间留给播放器。"""
        metrics = QFontMetrics(self.text.font())
        display = metrics.elidedText(path.name, Qt.TextElideMode.ElideMiddle, 390)
        self.text.setText(f"已选择：{display}")
        self.text.setToolTip(path.name)
        self.text.setWordWrap(False)
        self.subtext.setText("点击可重新选择视频")
        self.icon.setText("✓")
        self._clear_layout(self._layout)
        self._layout.setContentsMargins(18, 12, 18, 12)
        self._layout.setSpacing(0)
        self._layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.icon.setFixedSize(36, 36)
        self.text.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.subtext.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        labels = QVBoxLayout()
        labels.setSpacing(1)
        labels.addWidget(self.text)
        labels.addWidget(self.subtext)
        row.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addLayout(labels, 1)
        self._layout.addLayout(row)
        self.setFixedHeight(68)
        self.setProperty("hasFile", True)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls() and any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent) -> None:
        local = next((url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()), "")
        if local:
            self.file_dropped.emit(local)
            event.acceptProposedAction()


class StepCard(QFrame):
    """白色大圆角卡片：顶部编号 + 标题 + 一句说明，下面放内容。"""

    def __init__(self, number: str, title: str, hint: str) -> None:
        super().__init__()
        self.setObjectName("card")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(26, 22, 26, 26)
        outer.setSpacing(15)
        header = QHBoxLayout()
        header.setSpacing(13)
        badge = QLabel(number)
        badge.setObjectName("stepBadge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(32, 32)
        headings = QVBoxLayout()
        headings.setSpacing(2)
        title_label = QLabel(title)
        title_label.setObjectName("cardTitle")
        hint_label = QLabel(hint)
        hint_label.setObjectName("cardHint")
        hint_label.setWordWrap(True)
        headings.addWidget(title_label)
        headings.addWidget(hint_label)
        header.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)
        header.addLayout(headings, 1)
        outer.addLayout(header)
        self.body = QVBoxLayout()
        self.body.setSpacing(16)
        outer.addLayout(self.body)


class FormatTile(QFrame):
    """A whole-card click target around a QCheckBox for more forgiving interaction."""

    def __init__(self, target: str, label: str, hint_text: str) -> None:
        super().__init__()
        self.setObjectName("targetTile")
        self.setProperty("selected", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        outer = QHBoxLayout(self)
        outer.setContentsMargins(15, 13, 15, 13)
        outer.setSpacing(12)
        badge = QLabel({"heic": "H", "jpeg": "J"}.get(target, "•"))
        badge.setObjectName("targetIcon")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(36, 36)
        outer.addWidget(badge)
        text_column = QVBoxLayout()
        text_column.setSpacing(3)
        self.check = QCheckBox(label)
        self.check.setObjectName(f"target_{target}")
        hint = QLabel(hint_text)
        hint.setObjectName("targetHint")
        hint.setWordWrap(True)
        hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        text_column.addWidget(self.check)
        text_column.addWidget(hint)
        outer.addLayout(text_column, 1)
        self.check.toggled.connect(self._sync_selected)

    def _sync_selected(self, checked: bool) -> None:
        self.setProperty("selected", checked)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.check.isEnabled():
            self.check.toggle()
            event.accept()
            return
        super().mousePressEvent(event)


class OptionTile(QFrame):
    """附加输出开关卡片：整卡点击切换，标题 + 一句说明。"""

    def __init__(self, key: str, title: str, hint_text: str) -> None:
        super().__init__()
        self.setObjectName("optionTile")
        self.setProperty("selected", False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(15, 13, 15, 13)
        layout.setSpacing(4)
        self.check = QCheckBox(title)
        self.check.setObjectName(f"option_{key}")
        hint = QLabel(hint_text)
        hint.setObjectName("targetHint")
        hint.setWordWrap(True)
        hint.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.check)
        layout.addWidget(hint)
        self.check.toggled.connect(self._sync_selected)

    def _sync_selected(self, checked: bool) -> None:
        self.setProperty("selected", checked)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.check.isEnabled():
            self.check.toggle()
            event.accept()
            return
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("视频转 Live 图")
        self.resize(1340, 900)
        self.setMinimumSize(1040, 700)
        self.setStyleSheet(APP_STYLE)
        self._video_info: VideoInfo | None = None
        self._toolchain: Toolchain | None = None
        self._busy = False
        self._last_start = 0.0
        self._last_duration = 3.0
        self._result_dir: Path | None = None
        self._probe_thread: QThread | None = None
        self._probe_worker: ProbeWorker | None = None
        self._convert_thread: QThread | None = None
        self._convert_worker: BatchConversionWorker | None = None
        self._converter: Converter | None = None
        self._preview_thread: QThread | None = None
        self._preview_worker: FramePreviewWorker | None = None
        self._preview_request_id = 0
        self._preview_pending = False
        self._segments = [ClipSegment()]
        self._current_segment_index = 0
        self._cover_image: Path | None = None
        self._loading_segment = False
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(PREVIEW_DEBOUNCE_MS)
        self._preview_timer.timeout.connect(self._request_preview)
        self._build_ui()
        self._connect_signals()
        self.update_action_state()

    # ── 界面搭建 ────────────────────────────────────────────
    @staticmethod
    def _add_shadow(
        widget: QWidget, blur: float = 42.0, offset_y: float = 12.0, alpha: int = 26
    ) -> None:
        effect = QGraphicsDropShadowEffect(widget)
        effect.setBlurRadius(blur)
        effect.setOffset(0.0, offset_y)
        effect.setColor(QColor(15, 27, 48, alpha))
        widget.setGraphicsEffect(effect)

    @staticmethod
    def _make_well(
        label_text: str, widget: QWidget, *, elevated: bool = False
    ) -> QFrame:
        """「数值槽」：小标签在上、大号控件在下的浅色圆角块。"""
        well = QFrame()
        well.setObjectName("fieldWell")
        if elevated:
            well.setProperty("elevated", True)
        well.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(well)
        layout.setContentsMargins(16, 10, 14, 12)
        layout.setSpacing(2)
        label = QLabel(label_text)
        label.setObjectName("fieldLabel")
        layout.addWidget(label)
        layout.addWidget(widget)
        return well

    @staticmethod
    def _section_line() -> QFrame:
        line = QFrame()
        line.setObjectName("sectionLine")
        line.setFixedHeight(1)
        return line

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("headerBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(36, 22, 36, 14)
        header_layout.setSpacing(14)
        header_layout.addWidget(BrandIcon())
        heading = QVBoxLayout()
        heading.setSpacing(1)
        title = QLabel("视频转 Live 图")
        title.setObjectName("appTitle")
        subtitle = QLabel("把视频里的瞬间，做成会动的照片")
        subtitle.setObjectName("subtitle")
        heading.addWidget(title)
        heading.addWidget(subtitle)
        privacy = QLabel('<span style="color:#12B5A5;">●</span>　本机处理 · 不上传')
        privacy.setTextFormat(Qt.TextFormat.RichText)
        privacy.setObjectName("privacyPill")
        header_layout.addLayout(heading)
        header_layout.addStretch(1)
        header_layout.addWidget(privacy, 0, Qt.AlignmentFlag.AlignVCenter)
        root_layout.addWidget(header)

        body = QHBoxLayout()
        body.setContentsMargins(32, 4, 32, 28)
        body.setSpacing(24)
        root_layout.addLayout(body, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        container = QWidget()
        container.setObjectName("scrollContent")
        content = QVBoxLayout(container)
        content.setContentsMargins(2, 4, 14, 22)
        content.setSpacing(22)
        content.setAlignment(Qt.AlignmentFlag.AlignTop)

        # ── 01 导入视频 ─────────────────────────────────────
        input_card = StepCard("01", "导入视频", "拖入或选择一个视频；全程在本机处理，不会上传。")
        self.drop_area = DropArea()
        input_card.body.addWidget(self.drop_area)
        input_row = QHBoxLayout()
        input_row.setSpacing(9)
        input_label = QLabel("路径")
        input_label.setObjectName("fieldLabel")
        self.input_edit = QLineEdit()
        self.input_edit.setObjectName("inputPath")
        self.input_edit.setPlaceholderText("尚未选择视频")
        self.browse_input_button = QPushButton("浏览文件")
        input_row.addWidget(input_label)
        input_row.addWidget(self.input_edit, 1)
        input_row.addWidget(self.browse_input_button)
        input_card.body.addLayout(input_row)
        self.info_label = QLabel("选择视频后会显示时长、分辨率和声音信息")
        self.info_label.setObjectName("infoPill")
        self.info_label.setWordWrap(True)
        input_card.body.addWidget(self.info_label)
        content.addWidget(input_card)
        self._add_shadow(input_card)

        self.welcome_strip = QFrame()
        self.welcome_strip.setObjectName("welcomeStrip")
        welcome_layout = QHBoxLayout(self.welcome_strip)
        welcome_layout.setContentsMargins(24, 18, 24, 20)
        welcome_layout.setSpacing(28)
        for number, heading_text, detail in (
            ("01", "拖入视频", "只在本机处理，文件不上传"),
            ("02", "播放与剪辑", "选片段、调封面、看画面"),
            ("03", "生成 Live 图", "完成后在侧栏打开成品文件夹"),
        ):
            block = QVBoxLayout()
            block.setSpacing(2)
            number_label = QLabel(number)
            number_label.setObjectName("welcomeNum")
            heading_label = QLabel(heading_text)
            heading_label.setObjectName("welcomeTitle")
            detail_label = QLabel(detail)
            detail_label.setObjectName("welcomeHint")
            block.addWidget(number_label)
            block.addWidget(heading_label)
            block.addWidget(detail_label)
            welcome_layout.addLayout(block, 1)
        content.addWidget(self.welcome_strip)

        # ── 02 剪辑与播放 ───────────────────────────────────
        self.trim_card = StepCard(
            "02",
            "剪出想要的那一刻",
            "先播放确认画面，再调时间与封面；下方三张关键帧随时可点。",
        )
        self.player = VideoPlayer()
        self.trim_card.body.addWidget(self.player)

        self.preview_strip = FramePreviewStrip()
        self.trim_card.body.addWidget(self.preview_strip)

        fields = QHBoxLayout()
        fields.setSpacing(14)
        self.start_spin = self._time_spin()
        self.duration_spin = self._time_spin()
        self.duration_spin.setRange(1.0, MAX_CLIP_DURATION)
        self.duration_spin.setValue(3.0)
        self.cover_spin = self._time_spin()
        self.cover_spin.setValue(1.5)
        for label_text, spin in (
            ("片段开始", self.start_spin),
            ("片段时长", self.duration_spin),
            ("封面时刻", self.cover_spin),
        ):
            fields.addWidget(self._make_well(label_text, spin), 1)
        self.trim_card.body.addLayout(fields)

        cover_row = QHBoxLayout()
        cover_row.setSpacing(12)
        self.recommended_cover_button = QPushButton("恢复推荐封面")
        self.recommended_cover_button.setObjectName("quietAccentButton")
        self.recommended_cover_button.setToolTip("把封面时刻恢复为片段正中（推荐）")
        self.cover_hint_label = QLabel("推荐封面取片段正中，适合设为锁屏动态壁纸")
        self.cover_hint_label.setObjectName("coverHint")
        self.cover_hint_label.setWordWrap(True)
        cover_row.addWidget(self.recommended_cover_button)
        cover_row.addWidget(self.cover_hint_label, 1)
        self.trim_card.body.addLayout(cover_row)

        cover_panel = QFrame()
        cover_panel.setObjectName("subPanel")
        cover_panel_layout = QVBoxLayout(cover_panel)
        cover_panel_layout.setContentsMargins(15, 11, 15, 12)
        cover_panel_layout.setSpacing(7)
        cover_top = QHBoxLayout()
        cover_top.setSpacing(9)
        self.use_cover_image_check = QCheckBox("用我自己的图片作封面")
        self.cover_image_button = QPushButton("选择图片")
        self.cover_image_button.setObjectName("smallButton")
        self.cover_image_clear = QPushButton("清除")
        self.cover_image_clear.setObjectName("smallButton")
        cover_top.addWidget(self.use_cover_image_check)
        cover_top.addStretch(1)
        cover_top.addWidget(self.cover_image_button)
        cover_top.addWidget(self.cover_image_clear)
        cover_panel_layout.addLayout(cover_top)
        self.cover_image_label = QLabel(
            "默认取视频里的一帧作封面；也可以在播放器暂停后点「设为封面」"
        )
        self.cover_image_label.setObjectName("mutedHint")
        self.cover_image_label.setWordWrap(True)
        cover_panel_layout.addWidget(self.cover_image_label)
        self.trim_card.body.addWidget(cover_panel)

        self.trim_card.body.addWidget(self._section_line())
        segment_header = QHBoxLayout()
        segment_header.setSpacing(10)
        segment_label = QLabel("片段列表")
        segment_label.setObjectName("sectionTitle")
        segment_hint = QLabel("点选任意片段可切换并播放")
        segment_hint.setObjectName("mutedHint")
        segment_header.addWidget(segment_label)
        segment_header.addWidget(segment_hint)
        segment_header.addStretch(1)
        self.add_segment_button = QPushButton("＋ 添加片段")
        self.add_segment_button.setObjectName("smallButton")
        self.remove_segment_button = QPushButton("删除片段")
        self.remove_segment_button.setObjectName("smallButton")
        segment_header.addWidget(self.add_segment_button)
        segment_header.addWidget(self.remove_segment_button)
        self.trim_card.body.addLayout(segment_header)
        self.segment_list = QListWidget()
        self.segment_list.setObjectName("segmentList")
        self.segment_list.setMinimumHeight(68)
        self.segment_list.setMaximumHeight(126)
        self.segment_list.setSpacing(2)
        self.trim_card.body.addWidget(self.segment_list)
        content.addWidget(self.trim_card)
        self._add_shadow(self.trim_card)
        self.trim_card.setVisible(False)

        # ── 03 附加输出 ─────────────────────────────────────
        self.extras_card = StepCard(
            "03",
            "附加输出",
            "按需额外生成锁屏动态壁纸或长曝光照片；不需要可以都不选。",
        )
        extras_grid = QGridLayout()
        extras_grid.setHorizontalSpacing(14)
        extras_grid.setVerticalSpacing(12)
        self.wallpaper_tile = OptionTile(
            "wallpaper",
            "iPhone 锁屏动态壁纸",
            "按机型与刷新率生成带锁屏元数据的 HEVC 壁纸档，另存为同名静图 + MOV。",
        )
        self.wallpaper_check = self.wallpaper_tile.check
        self.wallpaper_check.setToolTip(
            "生成带 iOS 锁屏壁纸元数据轨的 HEVC MOV 与配对静图；勾选后可选择机型与刷新率"
        )
        self.long_exposure_tile = OptionTile(
            "long_exposure",
            "长曝光照片",
            "额外生成一张整段光影叠加的长曝光照片（JPEG）。",
        )
        self.long_exposure_check = self.long_exposure_tile.check
        extras_grid.addWidget(self.wallpaper_tile, 0, 0)
        extras_grid.addWidget(self.long_exposure_tile, 0, 1)
        extras_grid.setColumnStretch(0, 1)
        extras_grid.setColumnStretch(1, 1)
        self.extras_card.body.addLayout(extras_grid)

        self.wallpaper_options = QFrame()
        self.wallpaper_options.setObjectName("wallpaperOptions")
        wallpaper_layout = QVBoxLayout(self.wallpaper_options)
        wallpaper_layout.setContentsMargins(16, 14, 16, 15)
        wallpaper_layout.setSpacing(10)
        wallpaper_row = QHBoxLayout()
        wallpaper_row.setSpacing(12)
        self.wallpaper_device_combo = QComboBox()
        self.wallpaper_device_combo.setObjectName("wallpaperDeviceCombo")
        self.wallpaper_device_combo.setMaxVisibleItems(16)
        for group_name, devices in grouped_wallpaper_devices():
            if self.wallpaper_device_combo.count():
                self.wallpaper_device_combo.insertSeparator(
                    self.wallpaper_device_combo.count()
                )
            for device in devices:
                self.wallpaper_device_combo.addItem(device.label, device.key)
        default_index = self.wallpaper_device_combo.findData(
            DEFAULT_WALLPAPER_DEVICE_KEY
        )
        if default_index >= 0:
            self.wallpaper_device_combo.setCurrentIndex(default_index)
        self.wallpaper_fps_combo = QComboBox()
        self.wallpaper_fps_combo.setObjectName("wallpaperFpsCombo")
        self.wallpaper_fps_combo.addItem("60 fps · 通用", 60)
        self.wallpaper_fps_combo.addItem("120 fps · ProMotion", 120)
        wallpaper_row.addWidget(
            self._make_well("壁纸机型", self.wallpaper_device_combo, elevated=True), 2
        )
        wallpaper_row.addWidget(
            self._make_well("刷新率", self.wallpaper_fps_combo, elevated=True), 1
        )
        wallpaper_layout.addLayout(wallpaper_row)
        self.wallpaper_hint_label = QLabel("")
        self.wallpaper_hint_label.setObjectName("wallpaperHint")
        self.wallpaper_hint_label.setWordWrap(True)
        wallpaper_layout.addWidget(self.wallpaper_hint_label)
        self.wallpaper_options.setVisible(False)
        self.extras_card.body.addWidget(self.wallpaper_options)
        content.addWidget(self.extras_card)
        self._add_shadow(self.extras_card)
        self.extras_card.setVisible(False)

        # ── 04 画质与格式 ───────────────────────────────────
        self.target_card = StepCard(
            "04",
            "画质与格式",
            "主产物是 Apple 实况照片的配对资源：同名静图 + MOV 视频。",
        )
        option_row = QHBoxLayout()
        option_row.setSpacing(14)
        self.quality_combo = QComboBox()
        self.quality_combo.addItem("快速（文件较小）", "fast")
        self.quality_combo.addItem("均衡（推荐）", "balanced")
        self.quality_combo.addItem("高画质", "high")
        self.quality_combo.setCurrentIndex(1)
        option_row.addWidget(self._make_well("画质", self.quality_combo), 1)
        self.aspect_combo = QComboBox()
        for text, value in (
            ("保持原比例", "original"),
            ("竖屏 9:16", "9:16"),
            ("方形 1:1", "1:1"),
            ("横屏 16:9", "16:9"),
            ("竖版 3:4", "3:4"),
        ):
            self.aspect_combo.addItem(text, value)
        option_row.addWidget(self._make_well("画面比例", self.aspect_combo), 1)
        self.mute_check = QCheckBox("静音（不保留原声）")
        self.mute_check.setMinimumHeight(29)
        option_row.addWidget(self._make_well("声音", self.mute_check), 1)
        self.target_card.body.addLayout(option_row)

        target_layout = QGridLayout()
        target_layout.setSpacing(12)
        self.target_checks: dict[str, QCheckBox] = {}
        self.target_tiles: dict[str, FormatTile] = {}
        format_hints = {
            "heic": STILL_FORMAT_HINT,
            "jpeg": "通用兼容格式，任何设备都能看",
        }
        for index, target in enumerate(("heic", "jpeg")):
            label = "HEIC（推荐）" if target == "heic" else "JPEG"
            tile = FormatTile(target, label, format_hints[target])
            row, column = divmod(index, 2)
            target_layout.addWidget(tile, row, column)
            self.target_checks[target] = tile.check
            self.target_tiles[target] = tile
        self.target_checks["heic"].setChecked(True)
        target_layout.setColumnStretch(0, 1)
        target_layout.setColumnStretch(1, 1)
        self.target_card.body.addLayout(target_layout)

        preview_row = QHBoxLayout()
        preview_row.setSpacing(10)
        self.preview_check = QCheckBox("生成后先预览效果")
        self.preview_check.setToolTip("转换完成后先看封面，确认无误再保存成品")
        preview_hint = QLabel("转换完成后先看封面，确认无误再保存成品")
        preview_hint.setObjectName("mutedHint")
        preview_row.addWidget(self.preview_check)
        preview_row.addWidget(preview_hint, 1)
        self.target_card.body.addLayout(preview_row)

        self.mac_options = QFrame()
        self.mac_options.setObjectName("macOptions")
        mac_layout = QVBoxLayout(self.mac_options)
        mac_layout.setContentsMargins(16, 12, 16, 13)
        mac_layout.setSpacing(9)
        mac_title = QLabel("Mac「照片」选项")
        mac_title.setObjectName("optionTitle")
        mac_layout.addWidget(mac_title)
        self.import_photos_check = QCheckBox(
            "生成后自动导入 Mac「照片」（iPhone Live Photo）"
        )
        self.import_photos_check.setObjectName("importPhotos")
        self.import_photos_check.setChecked(sys.platform == "darwin")
        self.import_photos_check.setVisible(sys.platform == "darwin")
        self.open_photos_check = QCheckBox("转换完成后打开 Mac「照片」")
        self.open_photos_check.setObjectName("openPhotos")
        self.open_photos_check.setChecked(sys.platform == "darwin")
        self.open_photos_check.setVisible(sys.platform == "darwin")
        mac_layout.addWidget(self.import_photos_check)
        mac_layout.addWidget(self.open_photos_check)
        self.mac_options.setVisible(sys.platform == "darwin")
        self.target_card.body.addWidget(self.mac_options)
        self.import_photos_check.toggled.connect(self._sync_open_photos_enabled)
        self._sync_open_photos_enabled()
        content.addWidget(self.target_card)
        self._add_shadow(self.target_card)
        self.target_card.setVisible(False)
        content.addStretch(1)
        scroll.setWidget(container)
        body.addWidget(scroll, 1)

        # ── 右侧深色汇总栏 ─────────────────────────────────
        side_panel = SidePanel()
        side_panel.setFixedWidth(356)
        side_layout = QVBoxLayout(side_panel)
        side_layout.setContentsMargins(26, 24, 26, 24)
        side_layout.setSpacing(12)

        side_top = QHBoxLayout()
        live_badge = QLabel("LIVE")
        live_badge.setObjectName("liveBadge")
        live_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        live_badge.setFixedSize(54, 25)
        side_top.addWidget(live_badge)
        side_top.addStretch(1)
        side_layout.addLayout(side_top)
        side_title = QLabel("生成你的 Live 图")
        side_title.setObjectName("sideTitle")
        side_layout.addWidget(side_title)
        side_hint = QLabel("先选视频、片段和保存位置，再点击下方按钮。")
        side_hint.setObjectName("sideHint")
        side_hint.setWordWrap(True)
        side_layout.addWidget(side_hint)

        # 中间内容放进透明滚动区：窗口很矮（最小 700）时滚动查看，不会把汇总挤叠。
        middle_scroll = QScrollArea()
        middle_scroll.setObjectName("sideScroll")
        middle_scroll.setWidgetResizable(True)
        middle_scroll.setFrameShape(QFrame.Shape.NoFrame)
        middle_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        middle_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        middle = QWidget()
        middle.setObjectName("sideContent")
        middle_layout = QVBoxLayout(middle)
        middle_layout.setContentsMargins(0, 0, 0, 0)
        middle_layout.setSpacing(12)

        summary_grid = QGridLayout()
        summary_grid.setHorizontalSpacing(14)
        summary_grid.setVerticalSpacing(9)
        self.summary_input_label = QLabel("未选择视频")
        self.summary_targets_label = QLabel("尚未选择格式")
        self.summary_segments_label = QLabel("—")
        self.summary_extras_label = QLabel("无")
        for row, (key, value_label) in enumerate(
            (
                ("视频", self.summary_input_label),
                ("静图格式", self.summary_targets_label),
                ("片段", self.summary_segments_label),
                ("附加输出", self.summary_extras_label),
            )
        ):
            key_label = QLabel(key)
            key_label.setObjectName("summaryKey")
            value_label.setObjectName("summaryValue")
            value_label.setWordWrap(True)
            summary_grid.addWidget(key_label, row, 0, Qt.AlignmentFlag.AlignTop)
            summary_grid.addWidget(value_label, row, 1)
        summary_grid.setColumnStretch(1, 1)
        middle_layout.addLayout(summary_grid)

        divider = QFrame()
        divider.setObjectName("sideDivider")
        divider.setFixedHeight(1)
        middle_layout.addWidget(divider)
        send_label = QLabel("保存到")
        send_label.setObjectName("fieldLabelDark")
        middle_layout.addWidget(send_label)
        self.output_edit = QLineEdit()
        self.output_edit.setObjectName("outputPath")
        self.output_edit.setPlaceholderText("选择成品保存目录")
        middle_layout.addWidget(self.output_edit)
        self.browse_output_button = QPushButton("选择文件夹")
        middle_layout.addWidget(self.browse_output_button)

        second_divider = QFrame()
        second_divider.setObjectName("sideDivider")
        second_divider.setFixedHeight(1)
        middle_layout.addWidget(second_divider)
        self.status_label = QLabel("准备就绪")
        self.status_label.setObjectName("statusLabel")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)
        self.log_edit = QTextEdit()
        self.log_edit.setReadOnly(True)
        self.log_edit.setPlaceholderText("处理进度和提示会显示在这里")
        self.log_edit.setMinimumHeight(80)
        self.log_edit.setMaximumHeight(124)
        middle_layout.addWidget(self.status_label)
        middle_layout.addWidget(self.progress_bar)
        middle_layout.addWidget(self.log_edit)
        middle_layout.addStretch(1)
        middle_scroll.setWidget(middle)
        side_layout.addWidget(middle_scroll, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(9)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setObjectName("cancelButton")
        self.cancel_button.setEnabled(False)
        self.open_folder_button = QPushButton("打开成品文件夹")
        self.open_folder_button.setObjectName("openFolderButton")
        self.open_folder_button.setEnabled(False)
        buttons.addWidget(self.cancel_button)
        buttons.addWidget(self.open_folder_button, 1)
        side_layout.addLayout(buttons)
        self.convert_button = QPushButton("生成实况照片")
        self.convert_button.setObjectName("primaryButton")
        self.convert_button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        side_layout.addWidget(self.convert_button)
        self._add_shadow(side_panel, blur=52.0, offset_y=16.0, alpha=70)
        body.addWidget(side_panel)
        self._refresh_segment_list()
        self._sync_wallpaper_hint()
        self._sync_cover_image_state(False)

    @staticmethod
    def _time_spin() -> TimeSpinBox:
        return TimeSpinBox()

    def _connect_signals(self) -> None:
        self.browse_input_button.clicked.connect(self.choose_input)
        self.browse_output_button.clicked.connect(self.choose_output)
        self.drop_area.file_dropped.connect(self.set_input_path)
        self.drop_area.clicked.connect(self.choose_input)
        self.input_edit.editingFinished.connect(self._typed_input_finished)
        self.input_edit.textChanged.connect(self.update_action_state)
        self.output_edit.textChanged.connect(self.update_action_state)
        self.start_spin.valueChanged.connect(self._start_changed)
        self.duration_spin.valueChanged.connect(self._duration_changed)
        self.cover_spin.valueChanged.connect(self._cover_changed)
        self.aspect_combo.currentIndexChanged.connect(self._aspect_changed)
        self.player.coverRequested.connect(self._set_cover_from_position)
        self.preview_strip.thumb_clicked.connect(self._preview_thumb_clicked)
        self.recommended_cover_button.clicked.connect(self._restore_recommended_cover)
        self.use_cover_image_check.toggled.connect(self._sync_cover_image_state)
        self.cover_image_button.clicked.connect(self.choose_cover_image)
        self.cover_image_clear.clicked.connect(self.clear_cover_image)
        self.add_segment_button.clicked.connect(self.add_segment)
        self.remove_segment_button.clicked.connect(self.remove_segment)
        self.segment_list.currentRowChanged.connect(self._segment_selected)
        for check in self.target_checks.values():
            check.stateChanged.connect(self.update_action_state)
        self.wallpaper_check.toggled.connect(self._sync_wallpaper_panel)
        self.long_exposure_check.toggled.connect(self._sync_extras_summary)
        self.wallpaper_device_combo.currentIndexChanged.connect(
            self._wallpaper_device_changed
        )
        self.wallpaper_fps_combo.currentIndexChanged.connect(
            self._sync_wallpaper_hint
        )
        self.convert_button.clicked.connect(self.start_conversion)
        self.cancel_button.clicked.connect(self.cancel_conversion)
        self.open_folder_button.clicked.connect(self.open_result_folder)

    # ── 壁纸机型与刷新率 ────────────────────────────────────
    def _current_wallpaper_device(self) -> WallpaperDevice:
        key = self.wallpaper_device_combo.currentData()
        if not isinstance(key, str) or not key:
            key = DEFAULT_WALLPAPER_DEVICE_KEY
        return get_wallpaper_device(key)

    def _current_wallpaper_fps(self) -> int:
        device = self._current_wallpaper_device()
        fps = self.wallpaper_fps_combo.currentData()
        return int(fps) if isinstance(fps, int) else device.fps

    def _wallpaper_device_changed(self, *_args: object) -> None:
        device = self._current_wallpaper_device()
        index = self.wallpaper_fps_combo.findData(device.fps)
        if index >= 0:
            self.wallpaper_fps_combo.blockSignals(True)
            self.wallpaper_fps_combo.setCurrentIndex(index)
            self.wallpaper_fps_combo.blockSignals(False)
        self._sync_wallpaper_hint()

    def _sync_wallpaper_panel(self, *_args: object) -> None:
        if not hasattr(self, "wallpaper_options"):
            return
        checked = self.wallpaper_check.isChecked()
        self.wallpaper_options.setVisible(checked)
        self.wallpaper_options.setEnabled(checked and not self._busy)
        self._sync_wallpaper_hint()

    def _sync_wallpaper_hint(self, *_args: object) -> None:
        if not hasattr(self, "wallpaper_hint_label"):
            return
        device = self._current_wallpaper_device()
        fps = self._current_wallpaper_fps()
        lines = [
            f"输出 {device.resolution_text} · {fps} fps · HEVC（hvc1）· 主照片在 0.50 秒处"
        ]
        warning = fps > device.fps
        if warning:
            lines.append(
                f"提示：{device.label} 屏幕为 {device.fps}Hz，{fps}fps 不会更顺滑，"
                "部分系统版本可能不接受。"
            )
        elif device.adjusted_note:
            lines.append(device.adjusted_note + "。")
        self.wallpaper_hint_label.setText("\n".join(lines))
        self.wallpaper_hint_label.setProperty("warning", warning)
        self.wallpaper_hint_label.style().unpolish(self.wallpaper_hint_label)
        self.wallpaper_hint_label.style().polish(self.wallpaper_hint_label)
        self.wallpaper_device_combo.setToolTip(
            device.adjusted_note or "选择与你的 iPhone 屏幕分辨率匹配的机型"
        )
        self._sync_extras_summary()

    def _sync_extras_summary(self, *_args: object) -> None:
        if hasattr(self, "summary_extras_label"):
            self._refresh_summary()

    # ── 时间点预览 ──────────────────────────────────────────
    def _reset_preview(self) -> None:
        """回到没有视频的状态：停掉防抖、作废在途请求、清空缩略图。"""
        self._preview_timer.stop()
        self._preview_pending = False
        self._preview_request_id += 1
        self.preview_strip.reset()

    def _is_recommended_cover(self) -> bool:
        start = self.start_spin.value()
        duration = self.duration_spin.value()
        cover = self.cover_spin.value()
        return abs(cover - (start + duration / 2.0)) < RECOMMENDED_TOLERANCE

    def _refresh_cover_hint(
        self, recommended: bool, custom_cover: bool
    ) -> None:
        start = self.start_spin.value()
        duration = self.duration_spin.value()
        cover = self.cover_spin.value()
        warning = False
        if custom_cover:
            text = (
                "正在使用自定义封面图片：长按定格仍是视频画面；"
                "点播放器里的「设为封面」可切回视频帧。"
            )
        elif recommended:
            text = f"推荐封面取片段正中（{format_time(cover)}），设为锁屏动态壁纸最稳妥"
        elif cover_is_wallpaper_safe(start, duration, cover):
            text = f"已自定义封面时刻 {format_time(cover)}（位于片段 25%~75% 安全区）"
        else:
            text = "封面靠近片段边缘，设为锁屏动态壁纸可能提示「动态效果不可用」"
            warning = True
        self.cover_hint_label.setText(text)
        self.cover_hint_label.setProperty("warning", warning)
        self.cover_hint_label.style().unpolish(self.cover_hint_label)
        self.cover_hint_label.style().polish(self.cover_hint_label)
        self._refresh_cover_actions()

    def _refresh_cover_actions(self) -> None:
        if not hasattr(self, "recommended_cover_button"):
            return
        custom = self._effective_cover_image() is not None
        can_restore = (
            self._video_info is not None
            and not self._busy
            and (custom or not self._is_recommended_cover())
        )
        self.recommended_cover_button.setEnabled(can_restore)

    def _refresh_preview_spec(self) -> None:
        """同步播放器标记、缩略图文案与尺寸（不抽帧，开销可以忽略）。"""
        if not hasattr(self, "preview_strip"):
            return
        start = self.start_spin.value()
        duration = self.duration_spin.value()
        cover = self.cover_spin.value()
        aspect = str(self.aspect_combo.currentData() or "original")
        cover_image = self._effective_cover_image()
        recommended = self._is_recommended_cover()
        if self._video_info is not None:
            self.player.set_range(start, start + duration)
            self.player.set_cover_time(cover)
        self.preview_strip.set_spec(
            start=start,
            duration=duration,
            cover=cover,
            aspect=aspect,
            info=self._video_info,
            custom_cover=cover_image is not None,
            recommended=recommended,
        )
        if cover_image is not None:
            pixmap = QPixmap(str(cover_image))
            if not pixmap.isNull():
                self.preview_strip.set_custom_cover(pixmap)
        self._refresh_cover_hint(recommended, cover_image is not None)

    def _schedule_preview(self, *_args: object) -> None:
        """时间、画幅、封面变化后调用：先刷新文案，再防抖抽帧。"""
        if self._busy:
            return
        self._refresh_preview_spec()
        path_text = self.input_edit.text().strip()
        if self._video_info is None or not path_text or not Path(path_text).is_file():
            self._preview_timer.stop()
            self.preview_strip.clear_frames(
                keep_cover=self._effective_cover_image() is not None
            )
            return
        if self._preview_thread is not None and self._preview_thread.isRunning():
            self._preview_pending = True
            return
        self._preview_timer.start()

    def _request_preview(self) -> None:
        if self._busy or self._video_info is None:
            return
        source = Path(self.input_edit.text().strip())
        if not source.is_file():
            return
        info = self._video_info
        start = self.start_spin.value()
        duration = self.duration_spin.value()
        cover = self.cover_spin.value()
        aspect = str(self.aspect_combo.currentData() or "original")
        size = preview_thumb_size(info, aspect)
        times: dict[str, float] = {
            "start": max(0.0, start),
            "end": max(0.0, start + duration - END_PREVIEW_MARGIN),
        }
        if self._effective_cover_image() is None:
            times["cover"] = max(0.0, min(cover, start + duration))
        toolchain = self._toolchain
        if toolchain is None:
            try:
                toolchain = Toolchain.discover()
                self._toolchain = toolchain
            except Exception:
                return
        if self._preview_thread is not None and self._preview_thread.isRunning():
            self._preview_pending = True
            return
        self._preview_request_id += 1
        request_id = self._preview_request_id
        thread = QThread(self)
        worker = FramePreviewWorker(request_id, toolchain, source, times, size)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_preview_finished)
        worker.finished.connect(thread.quit)
        thread.finished.connect(self._preview_thread_finished)
        self._preview_thread = thread
        self._preview_worker = worker
        thread.start()

    def _on_preview_finished(self, request_id: int, frames: object) -> None:
        if request_id != self._preview_request_id or self._video_info is None:
            return
        if isinstance(frames, dict):
            self.preview_strip.set_frames(frames)

    def _preview_thread_finished(self) -> None:
        thread = self._preview_thread
        worker = self._preview_worker
        self._preview_thread = None
        self._preview_worker = None
        dispose_worker_thread(thread, worker)
        if self._preview_pending:
            self._preview_pending = False
            if not self._busy and self._video_info is not None:
                self._request_preview()

    def _preview_thumb_clicked(self, key: str) -> None:
        if self._video_info is None:
            return
        start = self.start_spin.value()
        duration = self.duration_spin.value()
        cover = self.cover_spin.value()
        targets = {
            "start": start,
            "cover": cover,
            "end": max(start, start + duration - END_PREVIEW_MARGIN),
        }
        target = targets.get(key)
        if target is not None:
            self.player.seek(target)

    # ── 封面选择 ────────────────────────────────────────────
    def _set_cover_from_position(self, position: float) -> None:
        if self._video_info is None:
            return
        start = self.start_spin.value()
        end = start + self.duration_spin.value()
        value = round(min(max(position, start), end), 2)
        if self.use_cover_image_check.isChecked():
            self.use_cover_image_check.blockSignals(True)
            self.use_cover_image_check.setChecked(False)
            self.use_cover_image_check.blockSignals(False)
            self._sync_cover_image_state(False)
        self.cover_spin.setValue(value)
        self.status_label.setText(f"封面已设为 {format_time(self.cover_spin.value())}")

    def _restore_recommended_cover(self) -> None:
        if self._video_info is None:
            return
        start = self.start_spin.value()
        duration = self.duration_spin.value()
        if self.use_cover_image_check.isChecked():
            self.use_cover_image_check.blockSignals(True)
            self.use_cover_image_check.setChecked(False)
            self.use_cover_image_check.blockSignals(False)
            self._sync_cover_image_state(False)
        self.cover_spin.setValue(round(start + duration / 2.0, 2))
        self.status_label.setText("封面已恢复为推荐位置（片段正中）")

    # ── 选择文件 ────────────────────────────────────────────
    def choose_input(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "选择视频",
            "",
            "视频文件 (*.mp4 *.mov *.mkv *.avi *.m4v *.webm);;所有文件 (*.*)",
        )
        if filename:
            self.set_input_path(filename)

    def choose_output(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "选择成品保存目录")
        if folder:
            self.output_edit.setText(folder)

    def choose_cover_image(self) -> None:
        filename, _ = QFileDialog.getOpenFileName(
            self,
            "选择封面图片",
            "",
            "图片文件 (*.jpg *.jpeg *.png *.webp *.bmp *.tif *.tiff);;所有文件 (*.*)",
        )
        if not filename:
            return
        self._cover_image = Path(filename)
        self.use_cover_image_check.blockSignals(True)
        self.use_cover_image_check.setChecked(True)
        self.use_cover_image_check.blockSignals(False)
        self._sync_cover_image_state(True)

    def clear_cover_image(self) -> None:
        self._cover_image = None
        self.use_cover_image_check.blockSignals(True)
        self.use_cover_image_check.setChecked(False)
        self.use_cover_image_check.blockSignals(False)
        self._sync_cover_image_state(False)

    def _effective_cover_image(self) -> Path | None:
        """只有勾选了并且确实选过图片时才用自定义封面。"""
        if self.use_cover_image_check.isChecked() and self._cover_image is not None:
            return self._cover_image
        return None

    def _sync_cover_image_state(self, checked: bool = False) -> None:
        has_image = self._cover_image is not None
        if not has_image:
            if self.use_cover_image_check.isChecked():
                self.use_cover_image_check.blockSignals(True)
                self.use_cover_image_check.setChecked(False)
                self.use_cover_image_check.blockSignals(False)
            self.cover_image_label.setText(
                "默认取视频里的一帧作封面；也可以在播放器暂停后点「设为封面」"
            )
        elif checked:
            self.cover_image_label.setText(
                f"{self._cover_image.name}｜静图用这张图，动态与长按定格仍是视频画面"
            )
        else:
            self.cover_image_label.setText(f"已选图片：{self._cover_image.name}（未启用）")
        self.use_cover_image_check.setEnabled(has_image and not self._busy)
        self.cover_image_button.setEnabled(not self._busy)
        self.cover_image_clear.setEnabled(has_image and not self._busy)
        self._refresh_cover_actions()
        self._schedule_preview()

    def _typed_input_finished(self) -> None:
        path = Path(self.input_edit.text().strip())
        if path.is_file() and (self._video_info is None):
            self.set_input_path(str(path))

    def set_input_path(self, filename: str) -> None:
        path = Path(filename)
        if not path.is_file():
            self.info_label.setText("找不到这个视频，请重新选择。")
            self._video_info = None
            self._show_landing()
            self.update_action_state()
            return
        self.input_edit.setText(str(path))
        self.input_edit.setCursorPosition(0)
        self.input_edit.setToolTip(str(path))
        self.drop_area.set_selected(path)
        if not self.output_edit.text().strip():
            self.output_edit.setText(str(path.parent / "Live图成品"))
        self.info_label.setText("正在读取视频信息…")
        self.status_label.setText("正在分析视频")
        self._video_info = None
        self.player.clear_source()
        self.update_action_state()
        try:
            self._toolchain = Toolchain.discover()
        except Exception as exc:
            self._probe_failed(str(exc))
            return
        thread = QThread(self)
        worker = ProbeWorker(probe_video, path, self._toolchain)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.succeeded.connect(self.apply_video_info)
        worker.failed.connect(self._probe_failed)
        worker.finished.connect(thread.quit)
        self._probe_thread = thread
        self._probe_worker = worker
        thread.finished.connect(self._probe_thread_finished)
        thread.start()

    def _probe_thread_finished(self) -> None:
        thread = self._probe_thread
        worker = self._probe_worker
        self._probe_thread = None
        self._probe_worker = None
        dispose_worker_thread(thread, worker)

    def apply_video_info(self, info: VideoInfo) -> None:
        duration = max(0.0, info.duration)
        if duration < 1.0:
            self._probe_failed("视频不足 1 秒，无法创建 Live 图片段")
            return
        self._video_info = info
        source = Path(self.input_edit.text().strip())
        if source.is_file():
            self.drop_area.set_selected(source)
        aspect = str(self.aspect_combo.currentData() or "original")
        self.player.set_source(self._toolchain, source, info, aspect)
        selected_duration = min(3.0, min(MAX_CLIP_DURATION, duration))
        midpoint = selected_duration / 2
        self._segments = [ClipSegment(0.0, selected_duration, midpoint)]
        self._current_segment_index = 0
        self._refresh_segment_list()
        self._load_segment(0)
        audio = "有声音" if info.has_audio else "无声音"
        self.info_label.setText(
            f"时长 {self._format_time(info.duration)}　｜　{info.width} × {info.height}　｜　"
            f"{info.fps:.2f} fps　｜　{audio}"
        )
        self._show_editor()
        self.status_label.setText("视频已就绪")
        self.log_edit.append("✓ 视频信息读取完成")
        self.update_action_state()

    def _show_editor(self) -> None:
        self.welcome_strip.setVisible(False)
        self.trim_card.setVisible(True)
        self.extras_card.setVisible(True)
        self.target_card.setVisible(True)

    def _show_landing(self) -> None:
        self.welcome_strip.setVisible(True)
        self.trim_card.setVisible(False)
        self.extras_card.setVisible(False)
        self.target_card.setVisible(False)
        self.player.clear_source()
        self._reset_preview()
        self._refresh_cover_hint(True, False)

    def _refresh_summary(self) -> None:
        path_text = self.input_edit.text().strip()
        if path_text:
            name = Path(path_text).name
            metrics = QFontMetrics(self.summary_input_label.font())
            display = metrics.elidedText(name, Qt.TextElideMode.ElideMiddle, 232)
        else:
            display = "未选择视频"
        self.summary_input_label.setText(display)
        self.summary_input_label.setToolTip(path_text)
        formats = [
            ("HEIC" if target == "heic" else "JPEG")
            for target, box in self.target_checks.items()
            if box.isChecked()
        ]
        self.summary_targets_label.setText(
            "、".join(formats) if formats else "尚未选择格式"
        )
        if self._video_info is None or not self._segments:
            self.summary_segments_label.setText("—")
        elif len(self._segments) == 1:
            self.summary_segments_label.setText(
                f"1 个片段 · {self._segments[0].duration:.2f} 秒"
            )
        else:
            self.summary_segments_label.setText(f"{len(self._segments)} 个片段")
        extras: list[str] = []
        if hasattr(self, "wallpaper_check") and self.wallpaper_check.isChecked():
            device = self._current_wallpaper_device()
            name = (
                f"通用 {device.resolution_text}"
                if device.key == DEFAULT_WALLPAPER_DEVICE_KEY
                else device.label
            )
            extras.append(f"锁屏壁纸（{name} · {self._current_wallpaper_fps()}fps）")
        if hasattr(self, "long_exposure_check") and self.long_exposure_check.isChecked():
            extras.append("长曝光照片")
        if hasattr(self, "summary_extras_label"):
            self.summary_extras_label.setText("、".join(extras) if extras else "无")

    @staticmethod
    def _format_time(seconds: float) -> str:
        return format_time(seconds)

    def _save_current_segment(self) -> None:
        if (
            self._loading_segment
            or not 0 <= self._current_segment_index < len(self._segments)
        ):
            return
        self._segments[self._current_segment_index] = ClipSegment(
            self.start_spin.value(),
            self.duration_spin.value(),
            self.cover_spin.value(),
        )
        self._refresh_segment_list()

    def _refresh_segment_list(self) -> None:
        self.segment_list.blockSignals(True)
        self.segment_list.clear()
        for index, segment in enumerate(self._segments, start=1):
            end = segment.start_time + segment.duration
            self.segment_list.addItem(
                f"片段 {index}　{format_time(segment.start_time)} → "
                f"{format_time(end)}　封面 {format_time(segment.cover_time)}"
            )
        if self._segments:
            self.segment_list.setCurrentRow(self._current_segment_index)
        self.segment_list.blockSignals(False)
        self.remove_segment_button.setEnabled(
            not self._busy and len(self._segments) > 1
        )
        count = len(self._segments)
        self.convert_button.setText(
            "生成实况照片"
            if count == 1
            else f"生成 {count} 个片段的 Live 图"
        )
        if hasattr(self, "summary_segments_label"):
            self._refresh_summary()

    def _load_segment(self, index: int) -> None:
        if not 0 <= index < len(self._segments):
            return
        segment = self._segments[index]
        source_duration = self._video_info.duration if self._video_info else 99_999.0
        max_duration = max(1.0, min(MAX_CLIP_DURATION, source_duration))
        max_start = max(0.0, source_duration - segment.duration)
        self._loading_segment = True
        for spin in (self.start_spin, self.duration_spin, self.cover_spin):
            spin.blockSignals(True)
        self.duration_spin.setRange(1.0, max_duration)
        self.duration_spin.setValue(segment.duration)
        self.start_spin.setRange(0.0, max_start)
        self.start_spin.setValue(segment.start_time)
        end = segment.start_time + segment.duration
        self.cover_spin.setRange(segment.start_time, end)
        self.cover_spin.setValue(segment.cover_time)
        for spin in (self.start_spin, self.duration_spin, self.cover_spin):
            spin.blockSignals(False)
        self._last_start = segment.start_time
        self._last_duration = segment.duration
        self._loading_segment = False
        self.update_action_state()
        self._schedule_preview()
        if self._video_info is not None:
            self.player.seek(segment.start_time)

    def _segment_selected(self, row: int) -> None:
        if row < 0 or row == self._current_segment_index:
            return
        self._save_current_segment()
        self._current_segment_index = row
        self._load_segment(row)

    def add_segment(self) -> None:
        self._save_current_segment()
        current = self._segments[self._current_segment_index]
        source_duration = self._video_info.duration if self._video_info else 3.0
        proposed_start = current.start_time + current.duration
        remaining = source_duration - proposed_start
        if remaining >= 1.0:
            start = proposed_start
            duration = min(3.0, remaining)
        else:
            start = 0.0
            duration = min(3.0, source_duration)
        segment = ClipSegment(start, duration, start + duration / 2)
        self._segments.append(segment)
        self._current_segment_index = len(self._segments) - 1
        self._refresh_segment_list()
        self._load_segment(self._current_segment_index)

    def remove_segment(self) -> None:
        if len(self._segments) == 1:
            return
        index = self._current_segment_index
        del self._segments[index]
        self._current_segment_index = min(index, len(self._segments) - 1)
        self._refresh_segment_list()
        self._load_segment(self._current_segment_index)

    def _probe_failed(self, message: str) -> None:
        self._video_info = None
        self._show_landing()
        self.info_label.setText(f"无法读取视频：{message}")
        self.status_label.setText("视频分析失败")
        self.log_edit.append(f"✗ {message}")
        self.update_action_state()

    def _aspect_changed(self, *_args: object) -> None:
        if hasattr(self, "player"):
            self.player.set_aspect(str(self.aspect_combo.currentData() or "original"))
        self._schedule_preview()

    def _start_changed(self, value: float) -> None:
        old_start = self._last_start
        duration = self.duration_spin.value()
        old_cover = self.cover_spin.value()
        follow_recommended = (
            abs(old_cover - (old_start + duration / 2.0)) < RECOMMENDED_TOLERANCE
        )
        delta = value - old_start
        self._last_start = value
        end = value + duration
        if follow_recommended:
            target = value + duration / 2.0
        else:
            target = min(end, max(value, old_cover + delta))
        self.cover_spin.setRange(value, end)
        self.cover_spin.setValue(target)
        self._save_current_segment()
        self.update_action_state()
        self._schedule_preview()

    def _duration_changed(self, value: float) -> None:
        old_duration = self._last_duration
        start = self.start_spin.value()
        old_cover = self.cover_spin.value()
        follow_recommended = (
            abs(old_cover - (start + old_duration / 2.0)) < RECOMMENDED_TOLERANCE
        )
        self._last_duration = value
        if self._video_info:
            max_start = max(0.0, self._video_info.duration - value)
            self.start_spin.setMaximum(max_start)
        start = self.start_spin.value()
        end = start + value
        self.cover_spin.setRange(start, end)
        if follow_recommended:
            self.cover_spin.setValue(start + value / 2.0)
        elif self.cover_spin.value() > end:
            self.cover_spin.setValue(end)
        self._save_current_segment()
        self.update_action_state()
        self._schedule_preview()

    def _cover_changed(self, value: float) -> None:
        self._save_current_segment()
        self.update_action_state()
        self._schedule_preview()

    def update_action_state(self, *_args: object) -> None:
        ready = (
            not self._busy
            and self._video_info is not None
            and Path(self.input_edit.text().strip()).is_file()
            and bool(self.output_edit.text().strip())
        )
        self.convert_button.setEnabled(ready)
        if not self._busy and self._video_info is not None:
            if self.status_label.text() == "请先选择视频":
                self.status_label.setText("视频已就绪")
        self._refresh_summary()
        self._refresh_cover_actions()

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        if busy:
            self._preview_timer.stop()
            self._preview_pending = False
            self.player.pause()
        for widget in (
            self.input_edit,
            self.browse_input_button,
            self.drop_area,
            self.start_spin,
            self.duration_spin,
            self.cover_spin,
            self.quality_combo,
            self.aspect_combo,
            self.use_cover_image_check,
            self.cover_image_button,
            self.cover_image_clear,
            self.mute_check,
            self.long_exposure_check,
            self.wallpaper_check,
            self.wallpaper_device_combo,
            self.wallpaper_fps_combo,
            self.preview_check,
            self.import_photos_check,
            self.open_photos_check,
            self.output_edit,
            self.browse_output_button,
            self.segment_list,
            self.add_segment_button,
            self.remove_segment_button,
            self.preview_strip,
        ):
            widget.setEnabled(not busy)
        self.player.setEnabled(not busy)
        for check in self.target_checks.values():
            check.setEnabled(not busy)
        if not busy:
            self.remove_segment_button.setEnabled(len(self._segments) > 1)
        self.cancel_button.setEnabled(busy)
        self.update_action_state()
        self._sync_open_photos_enabled()
        self._sync_wallpaper_panel()
        self._sync_cover_image_state()
        self._refresh_cover_actions()

    def _sync_open_photos_enabled(self, *_args: object) -> None:
        self.open_photos_check.setEnabled(
            sys.platform == "darwin"
            and self.import_photos_check.isChecked()
            and not self._busy
        )

    def _build_conversion_options(self) -> tuple[ConversionOptions, ...]:
        if self._video_info is None:
            raise ValueError("请先选择并分析视频")
        self._save_current_segment()
        use_heic = self.target_checks["heic"].isChecked()
        input_path = Path(self.input_edit.text().strip())
        output_dir = Path(self.output_edit.text().strip())
        device = self._current_wallpaper_device()
        wallpaper_fps = self._current_wallpaper_fps()
        total = len(self._segments)
        results = []
        for index, segment in enumerate(self._segments, start=1):
            try:
                segment.validate(self._video_info.duration)
            except ValueError as exc:
                self.segment_list.setCurrentRow(index - 1)
                raise ValueError(f"片段 {index}：{exc}") from exc
            results.append(
                ConversionOptions(
                    input_path=input_path,
                    output_dir=output_dir,
                    start_time=segment.start_time,
                    duration=segment.duration,
                    cover_time=segment.cover_time,
                    mute=self.mute_check.isChecked(),
                    quality=str(self.quality_combo.currentData()),
                    segment_label=f"片段{index:02d}" if total > 1 else "",
                    aspect=str(self.aspect_combo.currentData()),
                    cover_image=self._effective_cover_image(),
                    long_exposure=self.long_exposure_check.isChecked(),
                    lock_screen_wallpaper=self.wallpaper_check.isChecked(),
                    wallpaper_width=device.width,
                    wallpaper_height=device.height,
                    wallpaper_fps=wallpaper_fps,
                    defer_publish=self.preview_check.isChecked(),
                    heic=use_heic,
                )
            )
        return tuple(results)

    def start_conversion(self) -> None:
        if self._video_info is None or self._busy:
            return
        try:
            toolchain = self._toolchain or Toolchain.discover()
            options = self._build_conversion_options()
        except Exception as exc:
            QMessageBox.warning(self, "无法开始", str(exc))
            return
        self.progress_bar.setValue(0)
        self.status_label.setText("开始转换")
        self.log_edit.append(f"— 开始生成 {len(options)} 个独立片段 —")
        self.open_folder_button.setEnabled(False)
        self.set_busy(True)
        thread = QThread(self)
        worker = BatchConversionWorker(Converter(toolchain), options)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.progress.connect(self._on_progress)
        worker.completed.connect(self._on_completed)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(thread.quit)
        thread.finished.connect(self._conversion_thread_finished)
        self._convert_thread = thread
        self._convert_worker = worker
        thread.start()

    def _on_progress(self, value: int, text: str) -> None:
        self.progress_bar.setValue(value)
        self.status_label.setText(text)
        if not self.log_edit.toPlainText().endswith(text):
            self.log_edit.append(f"{value:3d}%  {text}")

    def _on_completed(self, bundles: tuple[OutputBundle, ...]) -> None:
        self.progress_bar.setValue(100)
        if self.preview_check.isChecked():
            self._show_preview(bundles)
            return
        self._result_dir = Path(self.output_edit.text().strip())
        self.status_label.setText("转换完成")
        for index, bundle in enumerate(bundles, start=1):
            self.log_edit.append(f"✓ 片段 {index} 已保存到：{bundle.directory}")
        warning_notes: list[str] = []
        for bundle in bundles:
            for warning in bundle.warnings:
                self.log_edit.append(f"⚠ {warning}")
                warning_notes.append(warning)
        import_notes, imported_any = self._import_into_photos(bundles)
        self.set_busy(False)
        self.open_folder_button.setEnabled(True)
        message = f"已生成 {len(bundles)} 个独立片段。\n可点击“打开成品文件夹”查看。"
        if import_notes:
            message += "\n\n" + "\n".join(import_notes)
        if warning_notes:
            message += "\n\n" + "\n".join(warning_notes)
        QMessageBox.information(
            self,
            "转换完成",
            message,
        )
        if imported_any and self.open_photos_check.isChecked():
            try:
                open_photos_app()
                self.log_edit.append("✓ 已打开 Mac「照片」")
            except Exception as exc:
                self.log_edit.append(f"✗ 未能打开 Mac「照片」：{exc}")

    def _import_into_photos(
        self, bundles: tuple[OutputBundle, ...]
    ) -> tuple[list[str], bool]:
        """把 iPhone 配对写进 Mac「照片」，返回提示语与是否成功。"""
        notes: list[str] = []
        imported = False
        if not self.import_photos_check.isChecked():
            return notes, imported
        for bundle in bundles:
            photo = bundle.by_role("iphone_photo")
            video = bundle.by_role("iphone_video")
            if not photo or not video or not photo.is_file() or not video.is_file():
                continue
            try:
                import_live_photo(photo, video)
                imported = True
                self.log_edit.append(f"✓ 已导入 Mac「照片」：{bundle.directory.name}")
                notes.append(f"已导入 Mac「照片」：{bundle.directory.name}")
            except Exception as exc:
                self.log_edit.append(f"✗ 未导入 Mac「照片」：{exc}")
                notes.append(f"未导入：{exc}")
        return notes, imported

    def _show_preview(self, bundles: tuple[OutputBundle, ...]) -> None:
        """展示成品封面，让用户确认后再发布。"""
        if self._converter is None:
            self.set_busy(False)
            return
        bundle = bundles[0]
        photo = bundle.by_role("iphone_photo")
        video = bundle.by_role("iphone_video")
        summary = f"共 {len(bundles)} 个片段，已全部生成。"
        dialog = PreviewDialog(photo, video, parent=self, summary=summary)
        dialog.exec()
        choice = dialog.choice
        if choice == "discard":
            for item in bundles:
                self._converter.discard(item)
            self.status_label.setText("已放弃本次转换")
            self.log_edit.append("已放弃，成品未保存")
            self.set_busy(False)
            return
        if choice == "regenerate":
            for item in bundles:
                self._converter.discard(item)
            self.log_edit.append("重新生成一次")
            self.set_busy(False)
            self.start_conversion()
            return
        published: list[OutputBundle] = []
        for item in bundles:
            published.append(self._converter.publish(item))
        self._result_dir = published[0].directory.parent
        self.status_label.setText("转换完成")
        for item in published:
            self.log_edit.append(f"✓ 已保存：{item.directory}")
        import_notes, imported_any = self._import_into_photos(published)
        self.set_busy(False)
        self.open_folder_button.setEnabled(True)
        message = f"成品已保存到：\n{published[0].directory}"
        if import_notes:
            message += "\n\n" + "\n".join(import_notes)
        QMessageBox.information(self, "已保存", message)
        if imported_any and self.open_photos_check.isChecked():
            try:
                open_photos_app()
                self.log_edit.append("✓ 已打开 Mac「照片」")
            except Exception as exc:
                self.log_edit.append(f"✗ 未能打开 Mac「照片」：{exc}")

    def _on_failed(self, message: str) -> None:
        self.set_busy(False)
        self.status_label.setText("已取消" if "取消" in message else "转换失败")
        self.log_edit.append(f"✗ {message}")
        if "取消" not in message:
            QMessageBox.warning(self, "转换失败", message)

    def _conversion_thread_finished(self) -> None:
        thread = self._convert_thread
        worker = self._convert_worker
        self._convert_thread = None
        self._convert_worker = None
        dispose_worker_thread(thread, worker)

    def cancel_conversion(self) -> None:
        if self._convert_worker:
            self.status_label.setText("正在取消…")
            self.cancel_button.setEnabled(False)
            self._convert_worker.cancel()

    def open_result_folder(self) -> None:
        if self._result_dir and self._result_dir.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._result_dir)))

    def closeEvent(self, event: QCloseEvent) -> None:
        self._preview_timer.stop()
        self._preview_pending = False
        self.player.shutdown()
        stop_worker_thread(self._preview_thread, self._preview_worker, 2500)
        self._preview_thread = None
        self._preview_worker = None
        stop_worker_thread(self._probe_thread, self._probe_worker, 1200)
        self._probe_thread = None
        self._probe_worker = None
        if self._busy and self._convert_worker:
            self._convert_worker.cancel()
        super().closeEvent(event)