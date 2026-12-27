# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""主窗口：浅色 macOS 风格单窗口（左预览/时间轴，右设置栏）。

界面按设计稿实现：
- 无边框圆角窗口 + 自绘顶部栏（窗口按钮、品牌标、「本机处理 · 不上传」、工具图标）；
- 左侧两页：导入拖放页（大图标步骤条）与编辑页（信息条、预览舞台、片段条、
  时间尺、胶片条、文字步骤条）；
- 右侧 312px 设置栏：基础设置 / 附加输出 两个分段页，底部固定「保存路径 +
  生成实况照片」。处理日志与取消 / 打开成品按钮只在需要时出现。
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, QThread, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QCloseEvent,
    QDesktopServices,
    QDragEnterEvent,
    QDropEvent,
    QFontMetrics,
    QIcon,
    QMouseEvent,
    QPainter,
    QPen,
)
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..core.models import (
    MAX_CLIP_DURATION,
    MIN_CLIP_DURATION,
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
    END_PREVIEW_MARGIN,
    FramePreviewStrip,
    FramePreviewWorker,
    dispose_worker_thread,
    preview_thumb_size,
    stop_worker_thread,
)
from .icons import make_icon, make_pixmap
from .player import VideoPlayer
from .preview import PreviewDialog
from .theme import APP_STYLE
from .time_spinbox import TimeSpinBox, format_time
from .trim_timeline import TrimRuler
from .widgets import (
    BRAND_ICON_PATH,
    BrandBadge,
    Divider,
    DropIllustration,
    EmptyRangeBar,
    FormatOptionRow,
    IconButton,
    InlineComboBox,
    LogPopover,
    OptionCard,
    PrimaryButton,
    PrivacyPill,
    SegmentedTabs,
    SegmentChips,
    SoftCheckBox,
    SoftSwitch,
    StepBar,
    StepIconsRow,
    TrafficLights,
    repolish,
    ui_font,
)
from .worker import BatchConversionWorker, ProbeWorker


# 静图格式说明。HEIC 是 iPhone 相机原生格式，同画质体积约为 JPEG 的三分之一。
STILL_FORMAT_HINT = "iPhone 相机原生格式，同画质体积约为 JPEG 的三分之一"
# 预览抽帧的防抖间隔：拖动时间时不必每毫秒都开一个 ffmpeg。
PREVIEW_DEBOUNCE_MS = 170
# 判断封面是否在推荐位置（片段正中）的容差：起止时间精度是 0.01 秒。
RECOMMENDED_TOLERANCE = 0.006


class WindowShell(QWidget):
    """无边框窗口外壳：四周 6px 透明边用于拖拽缩放。"""

    RESIZE_MARGIN = 6

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("shell")
        self.setMouseTracking(True)

    def _edges_at(self, x: float, y: float) -> Qt.Edge:
        width = self.width()
        height = self.height()
        margin = self.RESIZE_MARGIN
        edges = Qt.Edge(0)
        if x <= margin:
            edges |= Qt.Edge.LeftEdge
        if x >= width - margin:
            edges |= Qt.Edge.RightEdge
        if y <= margin:
            edges |= Qt.Edge.TopEdge
        if y >= height - margin:
            edges |= Qt.Edge.BottomEdge
        return edges

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton:
            edges = self._edges_at(event.position().x(), event.position().y())
            if edges:
                handle = self.window().windowHandle()
                if handle is not None and handle.startSystemResize(edges):
                    event.accept()
                    return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt 命名
        edges = self._edges_at(event.position().x(), event.position().y())
        cursor = Qt.CursorShape.ArrowCursor
        if edges in (Qt.Edge.LeftEdge, Qt.Edge.RightEdge):
            cursor = Qt.CursorShape.SizeHorCursor
        elif edges in (Qt.Edge.TopEdge, Qt.Edge.BottomEdge):
            cursor = Qt.CursorShape.SizeVerCursor
        elif edges in (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.Edge.RightEdge | Qt.Edge.BottomEdge):
            cursor = Qt.CursorShape.SizeFDiagCursor
        elif edges in (Qt.Edge.RightEdge | Qt.Edge.TopEdge, Qt.Edge.LeftEdge | Qt.Edge.BottomEdge):
            cursor = Qt.CursorShape.SizeBDiagCursor
        self.setCursor(cursor)
        super().mouseMoveEvent(event)


class AppHeader(QFrame):
    """顶部栏：窗口按钮 + 品牌 + 标题 + 隐私胶囊 + 日志 / 侧栏两个工具图标。"""

    def __init__(self, window: "MainWindow") -> None:
        super().__init__(window)
        self._window = window
        self.setObjectName("appHeader")
        self.setFixedHeight(68)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 0, 16, 0)
        layout.setSpacing(10)

        self.traffic = TrafficLights(self)
        self.badge = BrandBadge(self)
        self.title_label = QLabel("视频转 Live 图", self)
        self.title_label.setObjectName("appTitle")
        self.privacy = PrivacyPill("本机处理 · 不上传", self)
        self.log_button = IconButton(
            "message", "显示 / 收起处理日志", size=34, icon_size=21, checkable=True, parent=self
        )
        self.sidebar_button = IconButton(
            "sidebar", "显示 / 隐藏设置栏", size=34, icon_size=21, checkable=True, parent=self
        )
        self.sidebar_button.setChecked(True)

        layout.addWidget(self.traffic)
        layout.addSpacing(2)
        layout.addWidget(self.badge)
        layout.addWidget(self.title_label)
        layout.addStretch(1)
        layout.addWidget(self.privacy)
        layout.addSpacing(6)
        layout.addWidget(self.log_button)
        layout.addWidget(self.sidebar_button)

        self.traffic.close_clicked.connect(window.close)
        self.traffic.minimize_clicked.connect(window.showMinimized)
        self.traffic.zoom_clicked.connect(window._toggle_maximized)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self._window.windowHandle()
            if handle is not None and handle.startSystemMove():
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt 命名
        if event.button() == Qt.MouseButton.LeftButton:
            self._window._toggle_maximized()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class DropZone(QFrame):
    """导入页拖放区：虚线圆角框 + 插画 + 复制按钮；支持拖放与点击。"""

    file_dropped = Signal(str)
    clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("dropArea")
        self.setAcceptDrops(True)
        self.setMinimumHeight(300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._drag_over = False
        self._loading = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(0)
        layout.addStretch(1)
        self.illustration = DropIllustration(self)
        layout.addWidget(self.illustration, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(8)
        self.title_label = QLabel("拖入视频开始制作 Live 图", self)
        self.title_label.setObjectName("dropTitle")
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.title_label)
        layout.addSpacing(6)
        self.subtitle_label = QLabel("支持 MP4 / MOV / MKV / AVI", self)
        self.subtitle_label.setObjectName("dropSubtitle")
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.subtitle_label)
        self.error_label = QLabel("", self)
        self.error_label.setObjectName("dropError")
        self.error_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.error_label.setWordWrap(True)
        self.error_label.setVisible(False)
        layout.addWidget(self.error_label)
        layout.addSpacing(16)
        self.choose_button = QPushButton("选择文件", self)
        self.choose_button.setObjectName("dropButton")
        self.choose_button.setIcon(make_icon("file", "#8442F1", 16))
        self.choose_button.setIconSize(QSize(16, 16))
        self.choose_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.choose_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.choose_button.setToolTip("从磁盘选择视频文件（也可以直接把视频拖进这个区域）")
        layout.addWidget(self.choose_button, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        self._has_file = False
        self._drop_path: Path | None = None
        self.setProperty("hasFile", False)

    # ── 状态 ────────────────────────────────────────────────
    def set_selected(self, path: Path) -> None:
        self._has_file = True
        self._drop_path = Path(path)
        self.setProperty("hasFile", True)
        self.setToolTip(f"已选择：{path.name}，拖入新视频可替换")
        self.set_error(None)

    def clear_selected(self) -> None:
        self._has_file = False
        self._drop_path = None
        self.setProperty("hasFile", False)
        self.setToolTip("")
        self.set_loading(False)

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        self.choose_button.setEnabled(not loading)
        self.subtitle_label.setText("正在读取视频信息…" if loading else "支持 MP4 / MOV / MKV / AVI")

    def set_error(self, message: str | None) -> None:
        if message:
            self.error_label.setText(message)
            self.error_label.setVisible(True)
        else:
            self.error_label.clear()
            self.error_label.setVisible(False)

    # ── 拖放与点击 ──────────────────────────────────────────
    @staticmethod
    def _first_local_file(mime) -> str | None:
        if mime is None or not mime.hasUrls():
            return None
        for url in mime.urls():
            if url.isLocalFile():
                return url.toLocalFile()
        return None

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:  # noqa: N802 - Qt 命名
        if not self._loading and self._first_local_file(event.mimeData()):
            self._drag_over = True
            self.update()
            event.acceptProposedAction()
            return
        event.ignore()

    def dragLeaveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        self._drag_over = False
        self.update()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:  # noqa: N802 - Qt 命名
        self._drag_over = False
        self.update()
        path = self._first_local_file(event.mimeData())
        if path and not self._loading:
            event.acceptProposedAction()
            self.file_dropped.emit(path)
        else:
            event.ignore()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt 命名
        if (
            event.button() == Qt.MouseButton.LeftButton
            and not self._loading
            and self.rect().contains(event.position().toPoint())
        ):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1.0, 1.0, -1.0, -1.0)
        pen = QPen(
            QColor("#8442F1") if self._drag_over else QColor("#B79BE8"),
            2.0 if self._drag_over else 1.5,
        )
        pen.setStyle(Qt.PenStyle.CustomDashLine)
        pen.setDashPattern([5.0, 4.0])
        painter.setPen(pen)
        painter.setBrush(QColor("#E8E2F8") if self._drag_over else QColor("#EEEBF6"))
        painter.drawRoundedRect(rect, 16.0, 16.0)
        painter.end()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("视频转 Live 图")
        if BRAND_ICON_PATH.is_file():
            self.setWindowIcon(QIcon(str(BRAND_ICON_PATH)))
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.resize(1180, 740)
        self.setMinimumSize(1020, 660)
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
        self._status_visible = False

        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(PREVIEW_DEBOUNCE_MS)
        self._preview_timer.timeout.connect(self._request_preview)

        self._build_ui()
        self._connect_signals()

        self._show_landing()
        self._refresh_segment_list()
        self.sound_switch.setChecked(True)
        self.player.set_muted_icon(False)
        self._sync_wallpaper_panel()
        self._sync_wallpaper_hint()
        self._sync_cover_image_state(False)
        self._sync_open_photos_enabled()
        self.update_action_state()

    # ── 界面搭建 ────────────────────────────────────────────
    @staticmethod
    def _icon_label(name: str, color: str, size: int = 17) -> QLabel:
        label = QLabel()
        label.setPixmap(make_pixmap(name, color, size))
        label.setFixedSize(size, size)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        return label

    @staticmethod
    def _section_title(text: str) -> QLabel:
        label = QLabel(text)
        label.setObjectName("sectionTitle")
        return label

    @staticmethod
    def _make_well(label_text: str, widget: QWidget) -> QFrame:
        """「数值槽」：小标签在上、数值/下拉在下的圆角块。"""
        well = QFrame()
        well.setObjectName("fieldWell")
        well.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        layout = QVBoxLayout(well)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(0)
        label = QLabel(label_text)
        label.setObjectName("fieldSubLabel")
        layout.addWidget(label)
        layout.addWidget(widget)
        return well

    @staticmethod
    def _time_spin() -> TimeSpinBox:
        spin = TimeSpinBox()
        spin.setMinimumHeight(22)
        spin.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        spin.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return spin

    def _build_ui(self) -> None:
        # 隐藏的路径输入：只用来存当前视频路径（丢弃 / 拖入都走 set_input_path）
        self.input_edit = QLineEdit(self)
        self.input_edit.setObjectName("inputPath")
        self.input_edit.setVisible(False)

        shell = WindowShell()
        self.setCentralWidget(shell)
        shell_layout = QVBoxLayout(shell)
        shell_layout.setContentsMargins(6, 6, 6, 6)
        shell_layout.setSpacing(0)

        self.surface = QFrame()
        self.surface.setObjectName("windowSurface")
        shell_layout.addWidget(self.surface)
        surface_layout = QVBoxLayout(self.surface)
        surface_layout.setContentsMargins(0, 0, 0, 0)
        surface_layout.setSpacing(0)

        self.header = AppHeader(self)
        surface_layout.addWidget(self.header)

        body = QWidget()
        body.setObjectName("body")
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        main_column = QWidget()
        main_column.setObjectName("mainColumn")
        main_layout = QVBoxLayout(main_column)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)
        self.pages = QStackedWidget()
        self.pages.setObjectName("pages")
        self.import_page = self._build_import_page()
        self.editor_page = self._build_editor_page()
        self.pages.addWidget(self.import_page)
        self.pages.addWidget(self.editor_page)
        main_layout.addWidget(self.pages)
        body_layout.addWidget(main_column, 1)

        self.sidebar = self._build_sidebar()
        body_layout.addWidget(self.sidebar)
        surface_layout.addWidget(body, 1)
        self._build_log_popover()

    def _build_import_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("importPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(26, 20, 26, 4)
        layout.setSpacing(0)
        self.drop_area = DropZone()
        layout.addWidget(self.drop_area, 1)
        self.step_icons = StepIconsRow()
        layout.addWidget(self.step_icons)
        return page

    def _build_editor_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("editorPage")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.setContentsMargins(22, 14, 22, 8)
        inner_layout.setSpacing(0)

        # 顶部信息条
        self.info_bar = QFrame()
        self.info_bar.setObjectName("infoBar")
        self.info_bar.setFixedHeight(46)
        bar = QHBoxLayout(self.info_bar)
        bar.setContentsMargins(12, 0, 8, 0)
        bar.setSpacing(8)
        film_icon = QLabel()
        film_icon.setPixmap(make_pixmap("film", "#5B4A9B", 19))
        film_icon.setFixedSize(19, 19)
        self.info_file_label = QLabel("—")
        self.info_file_label.setObjectName("infoFile")
        self.info_label = QLabel("正在读取视频信息…")
        self.info_label.setObjectName("infoMeta")
        self.change_video_button = QPushButton("更换视频")
        self.change_video_button.setObjectName("ghostButton")
        self.change_video_button.setIcon(make_icon("swap", "#6A3BD0", 15))
        self.change_video_button.setIconSize(QSize(15, 15))
        self.change_video_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.change_video_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.change_video_button.setToolTip("换一个视频（也可以把新视频拖进窗口）")
        bar.addWidget(film_icon)
        bar.addWidget(self.info_file_label)
        bar.addWidget(self.info_label)
        bar.addStretch(1)
        bar.addWidget(self.change_video_button)
        inner_layout.addWidget(self.info_bar)
        inner_layout.addSpacing(10)

        # 预览舞台
        self.player = VideoPlayer()
        inner_layout.addWidget(self.player, 1)
        inner_layout.addSpacing(10)

        # 片段条：片段芯片 + 添加 + 删除 + 播放范围切换
        chip_row = QWidget()
        chip_layout = QHBoxLayout(chip_row)
        chip_layout.setContentsMargins(0, 0, 0, 0)
        chip_layout.setSpacing(8)
        self.segment_chips = SegmentChips()
        self.segment_list = self.segment_chips
        self.add_segment_button = QPushButton("添加片段")
        self.add_segment_button.setObjectName("addSegmentButton")
        self.add_segment_button.setIcon(make_icon("plus", "#7A7A83", 14))
        self.add_segment_button.setIconSize(QSize(14, 14))
        self.add_segment_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_segment_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add_segment_button.setToolTip("新增一个片段：默认接在当前片段后面（不够 1 秒时从 0 秒开始）")
        self.remove_segment_button = IconButton(
            "trash", "删除当前片段", size=30, icon_size=15, color="#8A8A92", object_name="iconGhost"
        )
        self.scope_group = QFrame()
        self.scope_group.setObjectName("scopeGroup")
        self.scope_group.setFixedHeight(30)
        scope_layout = QHBoxLayout(self.scope_group)
        scope_layout.setContentsMargins(3, 3, 3, 3)
        scope_layout.setSpacing(2)
        scope_layout.addWidget(self.player.scope_segment_button)
        scope_layout.addWidget(self.player.scope_full_button)
        chip_layout.addWidget(self.segment_chips)
        chip_layout.addWidget(self.add_segment_button)
        chip_layout.addWidget(self.remove_segment_button)
        chip_layout.addStretch(1)
        chip_layout.addWidget(self.scope_group)
        inner_layout.addWidget(chip_row)
        inner_layout.addSpacing(2)

        # 时间尺与胶片条
        self.trim_ruler = TrimRuler()
        inner_layout.addWidget(self.trim_ruler)
        self.preview_strip = FramePreviewStrip()
        inner_layout.addWidget(self.preview_strip)
        layout.addWidget(inner, 1)

        # 底部文字步骤条
        self.footer_bar = QFrame()
        self.footer_bar.setObjectName("footerBar")
        self.footer_bar.setFixedHeight(48)
        footer_layout = QVBoxLayout(self.footer_bar)
        footer_layout.setContentsMargins(0, 0, 0, 0)
        footer_layout.setSpacing(0)
        self.step_bar = StepBar(1)
        footer_layout.addWidget(self.step_bar)
        layout.addWidget(self.footer_bar)
        return page

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(312)
        sidebar.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        tabs_wrap = QWidget()
        tabs_layout = QVBoxLayout(tabs_wrap)
        tabs_layout.setContentsMargins(18, 16, 18, 10)
        tabs_layout.setSpacing(0)
        self.tabs = SegmentedTabs(["基础设置", "附加输出"])
        tabs_layout.addWidget(self.tabs)
        layout.addWidget(tabs_wrap)
        layout.addWidget(Divider())

        self.side_scroll = QScrollArea()
        self.side_scroll.setObjectName("sideScroll")
        self.side_scroll.setWidgetResizable(True)
        self.side_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.side_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.side_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.side_content = QWidget()
        self.side_content.setObjectName("sideContent")
        content_layout = QVBoxLayout(self.side_content)
        content_layout.setContentsMargins(14, 6, 14, 4)
        content_layout.setSpacing(0)
        self.basic_page = self._build_basic_page()
        self.extras_page = self._build_extras_page()
        self.extras_page.setVisible(False)
        content_layout.addWidget(self.basic_page)
        content_layout.addWidget(self.extras_page)
        content_layout.addStretch(1)
        self.side_scroll.setWidget(self.side_content)
        layout.addWidget(self.side_scroll, 1)

        layout.addWidget(Divider())

        footer = QWidget()
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(18, 6, 18, 12)
        footer_layout.setSpacing(7)

        # 状态 / 日志改为顶栏日志按钮下方的浮层（见 _build_log_popover），
        # 不再挤占侧栏底部；这里只保留保存路径、取消 / 打开成品与主按钮。
        # 保存路径
        save_title = self._section_title("保存路径")
        save_row = QWidget()
        save_layout = QHBoxLayout(save_row)
        save_layout.setContentsMargins(0, 0, 0, 0)
        save_layout.setSpacing(6)
        folder_icon = self._icon_label("folder", "#7C7C85", 16)
        self.output_edit = QLineEdit()
        self.output_edit.setObjectName("outputPath")
        self.output_edit.setReadOnly(True)
        self.output_edit.setPlaceholderText("选择成品保存目录")
        self.output_edit.setToolTip("成品保存目录，点「更改」可以换位置")
        self.browse_output_button = QPushButton("更改")
        self.browse_output_button.setObjectName("smallButton")
        self.browse_output_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_output_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.browse_output_button.setToolTip("选择成品保存目录")
        save_layout.addWidget(folder_icon)
        save_layout.addWidget(self.output_edit, 1)
        save_layout.addWidget(self.browse_output_button)
        footer_layout.addWidget(save_title)
        footer_layout.addWidget(save_row)

        # 取消 / 打开成品文件夹（按需显示）
        self.secondary_row = QWidget()
        secondary_layout = QHBoxLayout(self.secondary_row)
        secondary_layout.setContentsMargins(0, 0, 0, 0)
        secondary_layout.setSpacing(8)
        self.cancel_button = QPushButton("取消")
        self.cancel_button.setObjectName("cancelButton")
        self.cancel_button.setEnabled(False)
        self.cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.open_folder_button = QPushButton("打开成品文件夹")
        self.open_folder_button.setObjectName("openFolderButton")
        self.open_folder_button.setEnabled(False)
        self.open_folder_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cancel_button.setVisible(False)
        self.open_folder_button.setVisible(False)
        secondary_layout.addWidget(self.cancel_button, 1)
        secondary_layout.addWidget(self.open_folder_button, 1)
        self.secondary_row.setVisible(False)
        footer_layout.addWidget(self.secondary_row)

        self.convert_button = PrimaryButton("生成实况照片")
        self.convert_button.setToolTip("按当前片段与设置生成 Apple 实况照片（静图 + MOV）")
        footer_layout.addWidget(self.convert_button)
        layout.addWidget(footer)
        return sidebar

    def _build_log_popover(self) -> None:
        """顶栏日志按钮对应的浮层：状态 + 进度条 + 可滚动日志。"""
        popover = LogPopover(self)
        self._log_popover = popover
        self.status_panel = popover
        self.status_label = popover.status_label
        self.progress_bar = popover.progress_bar
        self.log_edit = popover.log_edit
        popover.closed.connect(self._on_log_popover_closed)

    def _dismiss_log_popover(self) -> None:
        popover = getattr(self, "_log_popover", None)
        if popover is not None and not popover.isHidden():
            popover.hide()

    def moveEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().moveEvent(event)
        self._dismiss_log_popover()

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt 命名
        super().resizeEvent(event)
        self._dismiss_log_popover()

    def _build_basic_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(3)

        # ── 仅在已导入视频时出现的三项：画质 / 画面比例 / 声音 ──
        self.editor_only_box = QWidget()
        editor_box = QVBoxLayout(self.editor_only_box)
        editor_box.setContentsMargins(0, 0, 0, 0)
        editor_box.setSpacing(1)

        self.quality_combo = InlineComboBox()
        self.quality_combo.addItem("快速", "fast")
        self.quality_combo.addItem("均衡", "balanced")
        self.quality_combo.addItem("高画质", "high")
        self.quality_combo.setCurrentIndex(1)
        self.quality_combo.setToolTip("画质档位：快速文件更小，均衡推荐，高画质码率更高")
        quality_row = QWidget()
        quality_layout = QHBoxLayout(quality_row)
        quality_layout.setContentsMargins(0, 0, 0, 0)
        quality_layout.setSpacing(8)
        quality_layout.addWidget(self._icon_label("sliders", "#4B4B53", 17))
        quality_layout.addWidget(self.quality_combo, 1)
        editor_box.addWidget(self._section_title("画质"))
        editor_box.addWidget(quality_row)
        editor_box.addWidget(Divider())

        self.aspect_combo = InlineComboBox()
        for text, value in (
            ("保持原比例", "original"),
            ("竖屏 9:16", "9:16"),
            ("方形 1:1", "1:1"),
            ("横屏 16:9", "16:9"),
            ("竖版 3:4", "3:4"),
        ):
            self.aspect_combo.addItem(text, value)
        self.aspect_combo.setToolTip("成品画幅：保持原比例，或裁成常见竖屏 / 方形 / 横屏")
        aspect_row = QWidget()
        aspect_layout = QHBoxLayout(aspect_row)
        aspect_layout.setContentsMargins(0, 0, 0, 0)
        aspect_layout.setSpacing(8)
        aspect_layout.addWidget(self._icon_label("crop", "#4B4B53", 17))
        aspect_layout.addWidget(self.aspect_combo, 1)
        editor_box.addWidget(self._section_title("画面比例"))
        editor_box.addWidget(aspect_row)
        editor_box.addWidget(Divider())

        self.sound_switch = SoftSwitch()
        self.sound_switch.setText("声音开关")
        self.sound_switch.setChecked(True)
        self.sound_switch.setToolTip("打开：保留原声（H.264/AAC）；关闭：静音导出")
        sound_row = QWidget()
        sound_layout = QHBoxLayout(sound_row)
        sound_layout.setContentsMargins(0, 0, 0, 0)
        sound_layout.setSpacing(8)
        sound_icon = self._icon_label("speaker", "#4B4B53", 17)
        sound_label = QLabel("声音开关")
        sound_label.setObjectName("inlineOptionLabel")
        sound_layout.addWidget(sound_icon)
        sound_layout.addWidget(sound_label)
        sound_layout.addStretch(1)
        sound_layout.addWidget(self.sound_switch)
        editor_box.addWidget(self._section_title("声音"))
        editor_box.addWidget(sound_row)
        editor_box.addWidget(Divider())
        layout.addWidget(self.editor_only_box)

        # ── 输出格式（始终显示） ─────────────────────────────
        format_block = QWidget()
        format_layout = QVBoxLayout(format_block)
        format_layout.setContentsMargins(0, 0, 0, 0)
        format_layout.setSpacing(3)
        format_layout.addWidget(self._section_title("输出格式"))
        self.heic_row = FormatOptionRow("heic", "HEIC (Live Photo)", "live_plain")
        self.heic_row.setToolTip(f"HEIC：{STILL_FORMAT_HINT}")
        self.jpeg_row = FormatOptionRow("jpeg", "JPEG + MOV", "image")
        self.jpeg_row.setToolTip("JPEG：通用兼容格式，任何设备都能看；视频仍为 MOV")
        self.target_checks = {
            "heic": self.heic_row.check,
            "jpeg": self.jpeg_row.check,
        }
        self.target_tiles = {"heic": self.heic_row, "jpeg": self.jpeg_row}
        self.heic_row.check.setChecked(True)
        format_layout.addWidget(self.heic_row)
        format_layout.addWidget(self.jpeg_row)
        layout.addWidget(format_block)
        layout.addWidget(Divider())

        # ── 封面选择（已导入视频） ───────────────────────────
        self.cover_editor_box = QWidget()
        cover_box = QVBoxLayout(self.cover_editor_box)
        cover_box.setContentsMargins(0, 0, 0, 0)
        cover_box.setSpacing(3)
        cover_box.addWidget(self._section_title("封面选择"))
        self.cover_spin = self._time_spin()
        self.cover_spin.setValue(1.5)
        self.cover_spin.setToolTip("封面时刻（MM:SS.cc）：长按定格的那一帧就是这个时间点")
        cover_row = QWidget()
        cover_row_layout = QHBoxLayout(cover_row)
        cover_row_layout.setContentsMargins(0, 0, 0, 0)
        cover_row_layout.setSpacing(6)
        cover_row_layout.addWidget(self._make_well("封面时刻", self.cover_spin), 1)
        self.current_cover_button = QPushButton("当前画面")
        self.current_cover_button.setObjectName("smallButton")
        self.current_cover_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.current_cover_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.current_cover_button.setToolTip("把当前画面设为封面：先暂停在想要的画面，再点这里")
        self.recommended_cover_button = QPushButton("恢复推荐")
        self.recommended_cover_button.setObjectName("smallButton")
        self.recommended_cover_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.recommended_cover_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.recommended_cover_button.setToolTip("把封面时刻恢复为片段正中（推荐）")
        cover_row_layout.addWidget(self.current_cover_button, 0, Qt.AlignmentFlag.AlignBottom)
        cover_row_layout.addWidget(self.recommended_cover_button, 0, Qt.AlignmentFlag.AlignBottom)
        cover_box.addWidget(cover_row)
        self.cover_hint_label = QLabel("")
        self.cover_hint_label.setObjectName("mutedHint")
        # 侧栏宽度固定（312），提示文案都控制在一行内，避免自动换行把页面撑高。
        self.cover_hint_label.setWordWrap(False)
        cover_box.addWidget(self.cover_hint_label)

        custom_row = QWidget()
        custom_layout = QHBoxLayout(custom_row)
        custom_layout.setContentsMargins(0, 0, 0, 0)
        custom_layout.setSpacing(6)
        self.use_cover_image_check = SoftCheckBox("用我自己的图片作封面")
        self.use_cover_image_check.setToolTip("勾选后静图使用你选择的图片；需要先点「选择图片」")
        self.cover_image_button = QPushButton("选择图片")
        self.cover_image_button.setObjectName("smallButton")
        self.cover_image_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cover_image_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cover_image_button.setToolTip("选一张本地照片作为静态封面（按当前画幅裁切）")
        self.cover_image_clear = QPushButton("清除")
        self.cover_image_clear.setObjectName("smallButton")
        self.cover_image_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cover_image_clear.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cover_image_clear.setToolTip("清除已选的自定义封面图片")
        custom_layout.addWidget(self.use_cover_image_check)
        custom_layout.addStretch(1)
        custom_layout.addWidget(self.cover_image_button)
        custom_layout.addWidget(self.cover_image_clear)
        cover_box.addWidget(custom_row)
        self.cover_image_label = QLabel("")
        self.cover_image_label.setObjectName("mutedHint")
        self.cover_image_label.setWordWrap(True)
        self.cover_image_label.setVisible(False)
        cover_box.addWidget(self.cover_image_label)
        layout.addWidget(self.cover_editor_box)

        # ── 封面选择（未导入视频时的占位） ───────────────────
        self.cover_empty_box = QWidget()
        empty_cover = QVBoxLayout(self.cover_empty_box)
        empty_cover.setContentsMargins(0, 3, 0, 3)
        empty_cover.setSpacing(6)
        empty_cover.addWidget(self._section_title("封面选择"))
        self.cover_waiting_label = QLabel("等待导入视频…")
        self.cover_waiting_label.setObjectName("emptyHint")
        empty_cover.addWidget(self.cover_waiting_label)
        choice_label = QLabel("首帧 / 自定义")
        choice_label.setObjectName("emptyChoice")
        empty_cover.addWidget(choice_label)
        layout.addWidget(self.cover_empty_box)
        layout.addWidget(Divider())

        # ── 时长剪辑（已导入视频） ───────────────────────────
        self.trim_editor_box = QWidget()
        trim_box = QVBoxLayout(self.trim_editor_box)
        trim_box.setContentsMargins(0, 0, 0, 0)
        trim_box.setSpacing(3)
        trim_box.addWidget(self._section_title("时长剪辑"))
        trim_row = QWidget()
        trim_row_layout = QHBoxLayout(trim_row)
        trim_row_layout.setContentsMargins(0, 0, 0, 0)
        trim_row_layout.setSpacing(8)
        self.start_spin = self._time_spin()
        self.start_spin.setValue(0.0)
        self.start_spin.setToolTip("片段开始时间（MM:SS.cc），也可以拖下方紫色范围框的左端手柄")
        self.duration_spin = self._time_spin()
        self.duration_spin.setRange(1.0, MAX_CLIP_DURATION)
        self.duration_spin.setValue(3.0)
        self.duration_spin.setToolTip("片段时长（1 秒 ~ 10 秒），也可以拖下方紫色范围框的右端手柄")
        trim_row_layout.addWidget(self._make_well("片段开始", self.start_spin), 1)
        trim_row_layout.addWidget(self._make_well("片段时长", self.duration_spin), 1)
        trim_box.addWidget(trim_row)
        layout.addWidget(self.trim_editor_box)

        # ── 时长剪辑（未导入视频时的占位） ───────────────────
        self.trim_empty_box = QWidget()
        empty_trim = QVBoxLayout(self.trim_empty_box)
        empty_trim.setContentsMargins(0, 3, 0, 3)
        empty_trim.setSpacing(6)
        empty_trim.addWidget(self._section_title("时长剪辑"))
        empty_trim.addWidget(EmptyRangeBar())
        empty_range_label = QLabel("00:00:00 - 00:00:00")
        empty_range_label.setObjectName("mutedHint")
        empty_range_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_trim.addWidget(empty_range_label)
        layout.addWidget(self.trim_empty_box)
        return page

    def _build_extras_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.wallpaper_tile = OptionCard(
            "iPhone 锁屏动态壁纸",
            "适配 iOS 锁屏实况壁纸效果",
            "iPhone 锁屏动态壁纸",
        )
        self.wallpaper_tile.setToolTip(
            "生成带 iOS 锁屏壁纸元数据轨的 HEVC MOV 与配对静图；打开后可选择机型与刷新率"
        )
        self.wallpaper_check = self.wallpaper_tile.check
        self.wallpaper_options = QWidget()
        options_layout = QVBoxLayout(self.wallpaper_options)
        options_layout.setContentsMargins(0, 2, 0, 0)
        options_layout.setSpacing(8)
        self.wallpaper_device_combo = InlineComboBox()
        self.wallpaper_device_combo.setObjectName("wallpaperDeviceCombo")
        self.wallpaper_device_combo.setMaxVisibleItems(16)
        self.wallpaper_device_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.wallpaper_device_combo.setMinimumContentsLength(6)
        for _group_name, devices in grouped_wallpaper_devices():
            if self.wallpaper_device_combo.count():
                self.wallpaper_device_combo.insertSeparator(
                    self.wallpaper_device_combo.count()
                )
            for device in devices:
                self.wallpaper_device_combo.addItem(device.label, device.key)
        default_index = self.wallpaper_device_combo.findData(DEFAULT_WALLPAPER_DEVICE_KEY)
        if default_index >= 0:
            self.wallpaper_device_combo.setCurrentIndex(default_index)
        self.wallpaper_fps_combo = InlineComboBox()
        self.wallpaper_fps_combo.setObjectName("wallpaperFpsCombo")
        self.wallpaper_fps_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.wallpaper_fps_combo.setMinimumContentsLength(6)
        self.wallpaper_fps_combo.addItem("60", 60)
        self.wallpaper_fps_combo.addItem("120", 120)
        self.wallpaper_fps_combo.setToolTip(
            "60 fps：所有机型通用；120 fps：ProMotion 机型更顺滑（需机型屏幕支持）"
        )
        # 机型与刷新率并排一行，展开壁纸选项时也不至于把侧栏撑出滚动条。
        options_row = QWidget()
        options_row_layout = QHBoxLayout(options_row)
        options_row_layout.setContentsMargins(0, 0, 0, 0)
        options_row_layout.setSpacing(8)
        options_row_layout.addWidget(
            self._make_well("壁纸机型", self.wallpaper_device_combo), 1
        )
        fps_well = self._make_well("刷新率", self.wallpaper_fps_combo)
        fps_well.setFixedWidth(72)
        options_row_layout.addWidget(fps_well)
        options_layout.addWidget(options_row)
        self.wallpaper_hint_label = QLabel("")
        self.wallpaper_hint_label.setObjectName("optionHint")
        self.wallpaper_hint_label.setWordWrap(True)
        options_layout.addWidget(self.wallpaper_hint_label)
        self.wallpaper_options.setVisible(False)
        self.wallpaper_tile.body.addWidget(self.wallpaper_options)
        layout.addWidget(self.wallpaper_tile)

        self.long_exposure_tile = OptionCard(
            "长曝光照片", "合成长曝光静态照片", "长曝光照片"
        )
        self.long_exposure_tile.setToolTip("额外生成一张整段光影叠加的长曝光照片（JPEG）")
        self.long_exposure_check = self.long_exposure_tile.check
        layout.addWidget(self.long_exposure_tile)

        self.mac_options = QFrame()
        self.mac_options.setObjectName("optionCard")
        mac_layout = QVBoxLayout(self.mac_options)
        mac_layout.setContentsMargins(14, 12, 14, 12)
        mac_layout.setSpacing(8)
        mac_title = QLabel("Mac「照片」选项")
        mac_title.setObjectName("optionTitle")
        self.import_photos_check = SoftCheckBox("生成后自动导入 Mac「照片」")
        self.import_photos_check.setObjectName("importPhotos")
        self.import_photos_check.setToolTip(
            "转换完成后自动把 iPhone 配对资源写入 Mac「照片」资料库（仅 macOS）"
        )
        self.import_photos_check.setChecked(sys.platform == "darwin")
        self.import_photos_check.setVisible(sys.platform == "darwin")
        self.open_photos_check = SoftCheckBox("导入后自动打开 Mac「照片」")
        self.open_photos_check.setObjectName("openPhotos")
        self.open_photos_check.setToolTip("成功导入 Mac「照片」后自动打开它")
        self.open_photos_check.setChecked(sys.platform == "darwin")
        self.open_photos_check.setVisible(sys.platform == "darwin")
        mac_layout.addWidget(mac_title)
        mac_layout.addWidget(self.import_photos_check)
        mac_layout.addWidget(self.open_photos_check)
        self.mac_options.setVisible(sys.platform == "darwin")
        layout.addWidget(self.mac_options)

        # 「生成后先预览封面」属于生成流程选项而不是附加输出，单独分组放底部。
        layout.addSpacing(2)
        layout.addWidget(Divider())
        flow_title = QLabel("生成流程")
        flow_title.setObjectName("fieldSubLabel")
        layout.addWidget(flow_title)
        self.preview_tile = OptionCard(
            "生成后先预览封面",
            "先看封面再保存成品",
            "生成后先预览封面",
        )
        self.preview_tile.setToolTip("转换完成后先看封面，确认无误再保存成品")
        self.preview_check = self.preview_tile.check
        layout.addWidget(self.preview_tile)
        layout.addStretch(1)
        return page

    def _connect_signals(self) -> None:
        # 顶部栏
        self.header.log_button.toggled.connect(self._on_log_button_toggled)
        self.header.sidebar_button.toggled.connect(self._on_sidebar_button_toggled)
        self.tabs.currentChanged.connect(self._switch_sidebar_tab)
        # 输入与输出
        self.drop_area.file_dropped.connect(self.set_input_path)
        self.drop_area.clicked.connect(self.choose_input)
        self.drop_area.choose_button.clicked.connect(self.choose_input)
        self.change_video_button.clicked.connect(self.choose_input)
        self.browse_output_button.clicked.connect(self.choose_output)
        self.input_edit.editingFinished.connect(self._typed_input_finished)
        self.input_edit.textChanged.connect(self.update_action_state)
        self.output_edit.textChanged.connect(self.update_action_state)
        # 剪辑
        self.start_spin.valueChanged.connect(self._start_changed)
        self.duration_spin.valueChanged.connect(self._duration_changed)
        self.cover_spin.valueChanged.connect(self._cover_changed)
        self.aspect_combo.currentIndexChanged.connect(self._aspect_changed)
        self.player.coverRequested.connect(self._set_cover_from_position)
        self.player.volumeToggleRequested.connect(self.sound_switch.toggle)
        self.player.expandRequested.connect(self._toggle_fullscreen)
        self.player.positionChanged.connect(self.trim_ruler.set_position)
        self.preview_strip.thumb_clicked.connect(self._preview_thumb_clicked)
        self.preview_strip.range_dragged.connect(self._on_strip_range_dragged)
        self.trim_ruler.seek_requested.connect(self.player.seek)
        self.trim_ruler.range_dragged.connect(self._on_strip_range_dragged)
        self.trim_ruler.cover_dragged.connect(self._on_ruler_cover_dragged)
        self.player.scopeChanged.connect(self._on_scope_changed)
        self.current_cover_button.clicked.connect(self.player.capture_cover_now)
        self.recommended_cover_button.clicked.connect(self._restore_recommended_cover)
        self.use_cover_image_check.toggled.connect(self._sync_cover_image_state)
        self.cover_image_button.clicked.connect(self.choose_cover_image)
        self.cover_image_clear.clicked.connect(self.clear_cover_image)
        self.add_segment_button.clicked.connect(self.add_segment)
        self.remove_segment_button.clicked.connect(self.remove_segment)
        self.segment_list.currentRowChanged.connect(self._segment_selected)
        # 设置项
        for key, check in self.target_checks.items():
            check.toggled.connect(lambda checked, k=key: self._on_target_toggled(k, checked))
        self.sound_switch.toggled.connect(self._on_sound_toggled)
        self.wallpaper_check.toggled.connect(self._sync_wallpaper_panel)
        self.long_exposure_check.toggled.connect(self.update_action_state)
        self.wallpaper_device_combo.currentIndexChanged.connect(self._wallpaper_device_changed)
        self.wallpaper_fps_combo.currentIndexChanged.connect(self._sync_wallpaper_hint)
        self.import_photos_check.toggled.connect(self._sync_open_photos_enabled)
        # 转换流程
        self.convert_button.clicked.connect(self.start_conversion)
        self.cancel_button.clicked.connect(self.cancel_conversion)
        self.open_folder_button.clicked.connect(self.open_result_folder)

    # ── 窗口外框与顶部栏 ────────────────────────────────────
    def _toggle_maximized(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _on_sidebar_button_toggled(self, checked: bool) -> None:
        self.sidebar.setVisible(checked)

    def _on_log_button_toggled(self, checked: bool) -> None:
        if checked:
            self._log_popover.popup_at(self.header.log_button)
            self._status_visible = True
        else:
            self._log_popover.hide()
            self._status_visible = False

    def _on_log_popover_closed(self) -> None:
        """浮层被点外部 / 收起按钮关掉时，让顶栏日志按钮同步回到未选中。"""
        self._status_visible = False
        if self.header.log_button.isChecked():
            self.header.log_button.blockSignals(True)
            self.header.log_button.setChecked(False)
            self.header.log_button.blockSignals(False)

    def _show_status_panel(self) -> None:
        if not self.header.log_button.isChecked():
            self.header.log_button.setChecked(True)
        elif self._log_popover.isHidden():
            self._log_popover.popup_at(self.header.log_button)
            self._status_visible = True

    def _hide_status_panel(self) -> None:
        if self.header.log_button.isChecked():
            self.header.log_button.setChecked(False)
        elif not self._log_popover.isHidden():
            self._log_popover.hide()

    def _switch_sidebar_tab(self, index: int) -> None:
        self.basic_page.setVisible(index == 0)
        self.extras_page.setVisible(index == 1)

    def _sync_sidebar_state(self) -> None:
        has_video = self._video_info is not None
        self.editor_only_box.setVisible(has_video)
        self.cover_editor_box.setVisible(has_video)
        self.cover_empty_box.setVisible(not has_video)
        self.trim_editor_box.setVisible(has_video)
        self.trim_empty_box.setVisible(not has_video)
        # 未导入视频时不展开右侧设置栏，顶栏的日志 / 侧栏按钮也一并隐藏，
        # 让导入空态保持干净；导入视频后再按侧栏按钮的选中状态决定是否展开。
        self.header.log_button.setVisible(has_video)
        self.header.sidebar_button.setVisible(has_video)
        if has_video:
            self.sidebar.setVisible(self.header.sidebar_button.isChecked())
        else:
            self.sidebar.setVisible(False)

    def _on_sound_toggled(self, checked: bool) -> None:
        self.player.set_muted_icon(not checked)

    def _on_target_toggled(self, key: str, checked: bool) -> None:
        if checked:
            for other_key, other in self.target_checks.items():
                if other_key != key and other.isChecked():
                    other.setChecked(False)
        self.update_action_state()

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
            f"输出 {device.resolution_text} · {fps}fps · HEVC（hvc1）",
            "取片段开头 1 秒；主照片取 0.50 秒处",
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
        repolish(self.wallpaper_hint_label)
        self.wallpaper_device_combo.setToolTip(
            device.adjusted_note or "选择与你的 iPhone 屏幕分辨率匹配的机型"
        )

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

    def _refresh_cover_hint(self, recommended: bool, custom_cover: bool) -> None:
        start = self.start_spin.value()
        duration = self.duration_spin.value()
        cover = self.cover_spin.value()
        warning = False
        if custom_cover:
            text = "自定义封面图片 · 点「当前画面」切回"
        elif recommended:
            text = f"推荐取片段正中（{format_time(cover)}）"
        elif cover_is_wallpaper_safe(start, duration, cover):
            text = f"自定义封面 {format_time(cover)} · 25%~75% 安全区"
        else:
            text = "封面靠近片段边缘，壁纸可能不可用"
            warning = True
        self.cover_hint_label.setText(text)
        self.cover_hint_label.setProperty("warning", warning)
        repolish(self.cover_hint_label)
        self._refresh_cover_actions()

    def _refresh_cover_actions(self) -> None:
        if not hasattr(self, "recommended_cover_button"):
            return
        has_video = self._video_info is not None
        custom = self._effective_cover_image() is not None
        can_restore = (
            has_video
            and not self._busy
            and (custom or not self._is_recommended_cover())
        )
        self.recommended_cover_button.setEnabled(can_restore)
        self.current_cover_button.setEnabled(has_video and not self._busy)

    def _refresh_preview_spec(self) -> None:
        """同步播放器标记、时间尺、胶片条文案与尺寸（不抽帧，开销可以忽略）。"""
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
            self.trim_ruler.set_state(
                self._video_info.duration,
                (start, start + duration),
                cover,
                self.player.current_position(),
            )
            self.preview_strip.set_scale(
                self._video_info.duration, self.trim_ruler.span_px()
            )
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
            pixmap = self._pixmap_from_path(cover_image)
            if not pixmap.isNull():
                self.preview_strip.set_custom_cover(pixmap)
        self._refresh_cover_hint(recommended, cover_image is not None)

    @staticmethod
    def _pixmap_from_path(path: Path):
        from PySide6.QtGui import QPixmap

        return QPixmap(str(path))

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

    def _on_strip_range_dragged(self, edge: str, new_start: float, new_end: float) -> None:
        """拖动胶片条紫色范围框两端：左端改片段开始，右端改片段时长。"""
        if self._video_info is None or self._busy:
            return
        total = self._video_info.duration
        if edge == "start":
            end = min(total, new_end)
            start = round(max(0.0, min(new_start, end - 1.0)), 2)
            if abs(start - self.start_spin.value()) >= 0.005:
                self.start_spin.setValue(start)
        else:
            start = self.start_spin.value()
            end = max(start + 1.0, min(total, new_end))
            duration = round(min(MAX_CLIP_DURATION, end - start), 2)
            if abs(duration - self.duration_spin.value()) >= 0.005:
                self.duration_spin.setValue(duration)

    def _on_ruler_cover_dragged(self, new_cover: float) -> None:
        """拖动时间尺上的黄色「封面」标记：改写封面时刻并吸附推荐位置。"""
        if self._video_info is None or self._busy:
            return
        start = self.start_spin.value()
        end = start + self.duration_spin.value()
        value = round(max(start, min(end, new_cover)), 2)
        if abs(value - self.cover_spin.value()) >= 0.005:
            self.cover_spin.setValue(value)

    def _on_scope_changed(self, scope: str) -> None:
        """「仅片段 / 整段视频」切换后的状态提示（播放器已跳到新范围起点）。"""
        if scope == "full":
            self.status_label.setText("播放范围：整段视频（从 00:00.00 开始）")
        else:
            start = self.start_spin.value()
            self.status_label.setText(f"播放范围：当前片段（从 {format_time(start)} 开始）")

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
            self.output_edit.setCursorPosition(0)
            self.output_edit.setToolTip(folder)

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
            self.cover_image_label.clear()
            self.cover_image_label.setVisible(False)
        elif checked:
            self.cover_image_label.setText(
                f"{self._cover_image.name}｜静图用这张图，动态与长按定格仍是视频画面"
            )
            self.cover_image_label.setVisible(True)
        else:
            self.cover_image_label.setText(f"已选图片：{self._cover_image.name}（未启用）")
            self.cover_image_label.setVisible(True)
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
            message = "找不到这个视频，请重新选择。"
            self.drop_area.set_loading(False)
            self.drop_area.set_error(message)
            self.info_label.setText(message)
            self.status_label.setText("找不到视频文件")
            self.log_edit.append(f"✗ {message}")
            self._show_status_panel()
            self._video_info = None
            self._show_landing()
            self.update_action_state()
            return
        self.input_edit.blockSignals(True)
        self.input_edit.setText(str(path))
        self.input_edit.blockSignals(False)
        self.input_edit.setCursorPosition(0)
        self.input_edit.setToolTip(str(path))
        self._hide_status_panel()
        self.drop_area.set_selected(path)
        self.drop_area.set_loading(True)
        self.drop_area.set_error(None)
        if not self.output_edit.text().strip():
            self.output_edit.setText(str(path.parent / "Live图成品"))
            self.output_edit.setCursorPosition(0)
        self.output_edit.setToolTip(self.output_edit.text().strip())
        self.info_label.setText("正在读取视频信息…")
        self.status_label.setText("正在分析视频")
        self._video_info = None
        self.player.clear_source()
        self.trim_ruler.set_state(0.0, (0.0, 0.0), 0.0, 0.0)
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

    @staticmethod
    def _format_fps(fps: float) -> str:
        text = f"{fps:.2f}".rstrip("0").rstrip(".")
        return f"{text}fps"

    @staticmethod
    def _default_clip_duration(video_duration: float) -> float:
        """默认片段时长：优先 3 秒，但给视频结尾留 0.5 秒余量（最短 1 秒）。

        短视频（如 2.9 秒）如果直接取满整段，默认片段和新增片段都会“播到最后”，
        用户必须手动改结束时间才看得到剪辑效果，所以这里主动留出一点尾巴。
        """
        duration = max(0.0, video_duration)
        preferred = min(3.0, min(MAX_CLIP_DURATION, duration - 0.5))
        return round(max(MIN_CLIP_DURATION, preferred), 2)

    def apply_video_info(self, info: VideoInfo) -> None:
        duration = max(0.0, info.duration)
        if duration < 1.0:
            self._probe_failed("视频不足 1 秒，无法创建 Live 图片段")
            return
        self._video_info = info
        source = Path(self.input_edit.text().strip())
        if source.is_file():
            self.drop_area.set_selected(source)
        self.drop_area.set_loading(False)
        self.drop_area.set_error(None)
        aspect = str(self.aspect_combo.currentData() or "original")
        self.player.set_source(self._toolchain, source, info, aspect)
        selected_duration = self._default_clip_duration(duration)
        midpoint = selected_duration / 2
        self._segments = [ClipSegment(0.0, selected_duration, midpoint)]
        self._current_segment_index = 0
        self._refresh_segment_list()
        self._load_segment(0)

        metrics = QFontMetrics(self.info_file_label.font())
        self.info_file_label.setText(
            metrics.elidedText(source.name, Qt.TextElideMode.ElideMiddle, 250)
        )
        self.info_file_label.setToolTip(str(source))
        audio = "有声音" if info.has_audio else "无声音"
        self.info_label.setText(
            f"· {self._format_time(info.duration)}　· {info.width} × {info.height}　· "
            f"{self._format_fps(info.fps)}　· {audio}"
        )
        self._show_editor()
        self.status_label.setText("视频已就绪")
        self.log_edit.append("✓ 视频信息读取完成")
        self.update_action_state()

    def _show_editor(self) -> None:
        self.pages.setCurrentWidget(self.editor_page)
        self.step_bar.set_current(1)
        self._hide_status_panel()
        self._sync_sidebar_state()

    def _show_landing(self) -> None:
        self.pages.setCurrentWidget(self.import_page)
        self.player.clear_source()
        self.trim_ruler.set_state(0.0, (0.0, 0.0), 0.0, 0.0)
        self._reset_preview()
        self._hide_status_panel()
        # 回到空态时把侧栏开关恢复为“开”，下次导入视频就会正常展开设置栏。
        self.header.sidebar_button.blockSignals(True)
        self.header.sidebar_button.setChecked(True)
        self.header.sidebar_button.blockSignals(False)
        self._sync_sidebar_state()
        self._refresh_cover_hint(True, False)

    @staticmethod
    def _format_time(seconds: float) -> str:
        return format_time(seconds)

    # ── 多片段 ──────────────────────────────────────────────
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
        # 只刷新按钮文案 / 删除按钮，不重建片段芯片：
        # 之前这里重建芯片时仍传旧的 _current_segment_index，会把刚点中的片段弹回旧选中。
        self._update_segment_controls()

    def _update_segment_controls(self) -> None:
        self.remove_segment_button.setEnabled(
            not self._busy and len(self._segments) > 1
        )
        count = len(self._segments)
        self.convert_button.setText(
            "生成实况照片"
            if count == 1
            else f"生成 {count} 个片段的 Live 图"
        )

    def _refresh_segment_list(self) -> None:
        labels = [f"片段 {index}" for index in range(1, len(self._segments) + 1)]
        self.segment_list.blockSignals(True)
        self.segment_list.set_segments(labels, self._current_segment_index)
        self.segment_list.blockSignals(False)
        self._update_segment_controls()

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
        self._refresh_segment_list()

    def add_segment(self) -> None:
        self._save_current_segment()
        current = self._segments[self._current_segment_index]
        source_duration = self._video_info.duration if self._video_info else 3.0
        default_duration = self._default_clip_duration(source_duration)
        proposed_start = current.start_time + current.duration
        remaining = source_duration - proposed_start
        if remaining >= MIN_CLIP_DURATION:
            start = proposed_start
            duration = min(default_duration, remaining)
        else:
            # 后面已经放不下最短片段了：从头再来一段默认时长，
            # 不能退回“整段视频”，否则新增片段永远播放到最后。
            start = 0.0
            duration = default_duration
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
        self.drop_area.set_loading(False)
        self.drop_area.set_error(f"无法读取视频：{message}")
        self.info_label.setText(f"无法读取视频：{message}")
        self.status_label.setText("视频分析失败")
        self.log_edit.append(f"✗ {message}")
        self._show_status_panel()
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
        if self._video_info is not None and not self._loading_segment:
            self.player.seek(value)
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

    # ── 状态与忙碌态 ────────────────────────────────────────
    def update_action_state(self, *_args: object) -> None:
        self._sync_sidebar_state()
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
        self._refresh_cover_actions()

    def _sync_secondary_row(self) -> None:
        self.secondary_row.setVisible(
            not self.cancel_button.isHidden() or not self.open_folder_button.isHidden()
        )

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        if busy:
            self._preview_timer.stop()
            self._preview_pending = False
            self.player.pause()
            self._show_status_panel()
        for widget in (
            self.input_edit,
            self.drop_area,
            self.drop_area.choose_button,
            self.change_video_button,
            self.start_spin,
            self.duration_spin,
            self.cover_spin,
            self.quality_combo,
            self.aspect_combo,
            self.sound_switch,
            self.use_cover_image_check,
            self.cover_image_button,
            self.cover_image_clear,
            self.current_cover_button,
            self.recommended_cover_button,
            self.long_exposure_check,
            self.wallpaper_tile,
            self.wallpaper_device_combo,
            self.wallpaper_fps_combo,
            self.preview_tile,
            self.import_photos_check,
            self.open_photos_check,
            self.output_edit,
            self.browse_output_button,
            self.segment_list,
            self.add_segment_button,
            self.remove_segment_button,
            self.preview_strip,
            self.trim_ruler,
        ):
            widget.setEnabled(not busy)
        self.player.setEnabled(not busy)
        has_video = self._video_info is not None
        self.player.scope_segment_button.setEnabled(not busy and has_video)
        self.player.scope_full_button.setEnabled(not busy and has_video)
        for check in self.target_checks.values():
            check.setEnabled(not busy)
        if not busy:
            self.remove_segment_button.setEnabled(len(self._segments) > 1)
        self.cancel_button.setEnabled(busy)
        self.cancel_button.setVisible(busy)
        if busy:
            self.open_folder_button.setVisible(False)
        self._sync_secondary_row()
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

    # ── 转换 ────────────────────────────────────────────────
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
                    mute=not self.sound_switch.isChecked(),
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
        self.open_folder_button.setVisible(False)
        self._sync_secondary_row()
        self.set_busy(True)
        converter = Converter(toolchain)
        self._converter = converter
        thread = QThread(self)
        worker = BatchConversionWorker(converter, options)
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
        self.open_folder_button.setVisible(True)
        self._sync_secondary_row()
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
        self.open_folder_button.setVisible(True)
        self._sync_secondary_row()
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