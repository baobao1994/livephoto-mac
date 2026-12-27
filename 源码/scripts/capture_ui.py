# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from livephoto.qt_compat import prepare_qt_runtime

prepare_qt_runtime()

from PySide6.QtCore import QBuffer, QIODevice, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QLinearGradient, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QMessageBox

from livephoto.core.models import VideoInfo
from livephoto.ui.main_window import MainWindow


def load_capture_font(app: QApplication) -> str:
    system_root = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    candidates = (
        system_root / "Fonts" / "msyh.ttc",
        system_root / "Fonts" / "Deng.ttf",
        system_root / "Fonts" / "simhei.ttf",
        # macOS：PingFang 不一定以文件形式存在，优先使用系统自带的黑体/冬青黑体。
        Path("/System/Library/Fonts/PingFang.ttc"),
        Path("/System/Library/Fonts/STHeiti Light.ttc"),
        Path("/System/Library/Fonts/Hiragino Sans GB.ttc"),
        Path("/System/Library/Fonts/Supplemental/Songti.ttc"),
        # Linux（CI / 容器里常见的中文字体）。
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"),
    )
    for path in candidates:
        if not path.is_file():
            continue
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            continue
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            family = families[0]
            app.setFont(QFont(family, 10))
            return family
    raise RuntimeError("无法加载用于 UI 截图的中文字体")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="保存 UI 验证截图")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--dialog",
        action="store_true",
        help="截取强制深色系统调色板下的完成弹窗",
    )
    parser.add_argument(
        "--state",
        choices=("landing", "editor", "extras"),
        default="landing",
        help="界面状态：landing 导入空态（默认）、editor 编辑态（基础设置）、extras 编辑态（附加输出）",
    )
    return parser


def _apply_dark_palette(app: QApplication) -> None:
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#1f1f1f"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#f3f4f6"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#191919"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#f3f4f6"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#252525"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#f3f4f6"))
    app.setPalette(palette)


def _gradient_frame(width: int, height: int, top: str, bottom: str) -> QPixmap:
    """无隐私的占位画面：顶部到底部的双色渐变（截图里代替真实视频帧）。"""
    pixmap = QPixmap(width, height)
    painter = QPainter(pixmap)
    gradient = QLinearGradient(0, 0, 0, height)
    gradient.setColorAt(0.0, QColor(top))
    gradient.setColorAt(1.0, QColor(bottom))
    painter.fillRect(0, 0, width, height, gradient)
    painter.end()
    return pixmap


def _png_bytes(pixmap: QPixmap) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buffer, "PNG")
    return bytes(buffer.data())


def _prepare_editor_state(window: MainWindow, app: QApplication, state: str) -> None:
    """把窗口摆到「已导入视频」的编辑态：用占位视频名与渐变帧，避免任何真实路径。"""
    scratch = tempfile.TemporaryDirectory(prefix="livephoto-capture-")
    window._capture_scratch = scratch  # 关闭窗口前不让临时目录被回收
    source = Path(scratch.name) / "clip_01.mov"
    source.write_bytes(b"placeholder")
    window.input_edit.setText(str(source))
    window.output_edit.setText("~/Movies/LivePhotos")
    window.output_edit.setCursorPosition(0)
    window.output_edit.setToolTip("~/Movies/LivePhotos")
    window.drop_area.set_selected(source)
    window.drop_area.set_loading(False)
    window.apply_video_info(VideoInfo(5.04, 1280, 720, 24.0, True))
    window._preview_timer.stop()
    window.log_edit.clear()
    window.log_edit.append("✓ 视频信息读取完成")
    window.status_label.setText("视频已就绪")

    window.preview_strip.set_frames(
        {
            "start": _png_bytes(_gradient_frame(168, 96, "#2C3557", "#7A5AF8")),
            "cover": _png_bytes(_gradient_frame(168, 96, "#5B3E9E", "#F0A35E")),
            "end": _png_bytes(_gradient_frame(168, 96, "#1D1D2E", "#3C7DD9")),
        }
    )
    window.player.stage.set_pixmap(
        _gradient_frame(720, 405, "#232842", "#6E4BD1")
    )
    window.player._sync_time_label()
    if state == "extras":
        window.tabs.setCurrentIndex(1)
        window.wallpaper_check.setChecked(True)
    app.processEvents()


def main() -> None:
    args = build_parser().parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    load_capture_font(app)
    if args.dialog:
        _apply_dark_palette(app)
    window = MainWindow()
    window.show()
    app.processEvents()
    if not args.dialog and args.state != "landing":
        _prepare_editor_state(window, app, args.state)
    target = window
    dialog = None
    if args.dialog:
        dialog = QMessageBox(window)
        dialog.setIcon(QMessageBox.Icon.Information)
        dialog.setWindowTitle("转换完成")
        dialog.setText("已生成 2 个独立片段。\n可点击“打开成品文件夹”查看。")
        dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
        dialog.show()
        app.processEvents()
        target = dialog
    if not target.grab().save(str(args.output)):
        raise RuntimeError("UI 截图保存失败")
    if dialog is not None:
        dialog.close()
    window.close()
    print(args.output)


if __name__ == "__main__":
    main()