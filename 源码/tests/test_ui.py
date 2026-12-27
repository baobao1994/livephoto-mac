# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from livephoto.qt_compat import prepare_qt_runtime

prepare_qt_runtime()

from PySide6.QtCore import QEventLoop, QPoint, QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QScrollArea, QWidget

from livephoto.core.models import OutputBundle, OutputFile, VideoInfo
from livephoto.core.tools import Toolchain
from livephoto.ui.main_window import MainWindow
from livephoto.ui.theme import APP_STYLE, PRIMARY
from livephoto.ui.worker import ConversionWorker
import livephoto.ui.worker as worker_module
from scripts.capture_ui import load_capture_font


@pytest.fixture(scope="session")
def app():
    instance = QApplication.instance() or QApplication([])
    yield instance


def _style_rule(selector: str) -> str:
    match = re.search(rf"{re.escape(selector)}\s*\{{([^}}]+)\}}", APP_STYLE)
    assert match is not None, f"缺少样式规则：{selector}"
    return match.group(1)


def test_main_window_contains_beginner_workflow_controls(app):
    window = MainWindow()
    assert window.windowTitle() == "视频转 Live 图"
    assert window.input_edit.objectName() == "inputPath"
    assert window.drop_area.acceptDrops() is True
    assert window.duration_spin.value() == 3.0
    assert window.cover_spin.value() == 1.5
    assert window.start_spin.text() == "00:00.00"
    assert window.duration_spin.text() == "00:03.00"
    assert window.quality_combo.currentData() == "balanced"
    assert window.segment_list.count() == 1
    assert window.segment_list.currentRow() == 0
    assert window.remove_segment_button.isEnabled() is False
    assert set(window.target_checks) == {"heic", "jpeg"}
    # 默认用 HEIC：iPhone 相机原生格式。
    assert window.target_checks["heic"].isChecked() is True
    assert window.target_checks["jpeg"].isChecked() is False
    assert window.convert_button.text() == "生成实况照片"
    assert window.convert_button.isEnabled() is False
    assert window.progress_bar.value() == 0
    assert window.open_folder_button.isEnabled() is False
    assert window.log_edit.isReadOnly() is True
    assert window.pages.currentWidget() is window.import_page
    assert window.side_scroll.widgetResizable() is True
    assert window.side_content.objectName() == "sideContent"
    assert window.drop_area.choose_button.text() == "选择文件"
    assert window.tabs.currentIndex() == 0
    # 状态 / 日志面板、取消与打开成品文件夹按钮默认隐藏。
    assert window.status_panel.isHidden() is True
    assert window.cancel_button.isHidden() is True
    assert window.open_folder_button.isHidden() is True
    window.close()


def test_capture_font_loader_registers_a_chinese_font(app):
    family = load_capture_font(app)

    assert family
    assert app.font().family() == family


def test_video_info_updates_ranges_and_enables_conversion(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    output = tmp_path / "output"
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(output))
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 29.97, True))

    assert "1920 × 1080" in window.info_label.text()
    assert window.start_spin.maximum() == 5.0
    assert window.cover_spin.minimum() == 0.0
    assert window.cover_spin.maximum() == 3.0
    # 视频与保存位置都就绪后可以开始转换。
    assert window.convert_button.isEnabled() is True
    # 清空保存位置就不能开始了。
    window.output_edit.setText("")
    assert window.convert_button.isEnabled() is False
    window.close()


def test_landing_focuses_on_import_then_reveals_editor(app, tmp_path: Path):
    window = MainWindow()
    assert window.pages.currentWidget() is window.import_page
    # 导入空态：画质 / 声音 / 封面编辑 / 时长编辑隐藏，侧栏显示占位说明。
    assert window.editor_only_box.isHidden() is True
    assert window.cover_editor_box.isHidden() is True
    assert window.trim_editor_box.isHidden() is True
    assert window.cover_empty_box.isHidden() is False
    assert window.trim_empty_box.isHidden() is False
    # 空态不展开右侧设置栏，顶栏的日志 / 侧栏按钮也不显示。
    assert window.sidebar.isHidden() is True
    assert window.header.log_button.isHidden() is True
    assert window.header.sidebar_button.isHidden() is True

    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 29.97, True))
    window._preview_timer.stop()

    assert window.pages.currentWidget() is window.editor_page
    assert window.step_bar.current() == 1
    # 导入视频后设置栏默认展开，顶栏两个按钮出现。
    assert window.sidebar.isHidden() is False
    assert window.header.sidebar_button.isChecked() is True
    assert window.header.sidebar_button.isHidden() is False
    assert window.header.log_button.isHidden() is False
    assert window.editor_only_box.isHidden() is False
    assert window.cover_editor_box.isHidden() is False
    assert window.trim_editor_box.isHidden() is False
    assert window.cover_empty_box.isHidden() is True
    assert window.trim_empty_box.isHidden() is True
    assert window.info_file_label.text() == "input.mp4"
    assert "00:08.00" in window.info_label.text()
    assert "1920 × 1080" in window.info_label.text()
    assert "29.97fps" in window.info_label.text()
    assert "有声音" in window.info_label.text()
    assert window.target_checks["heic"].isChecked() is True
    window.target_checks["jpeg"].setChecked(True)
    assert window.target_checks["heic"].isChecked() is False
    window.close()


def test_drop_area_click_and_target_tile_click_work(app, monkeypatch):
    calls = []
    monkeypatch.setattr(
        QFileDialog,
        "getOpenFileName",
        lambda *_args, **_kwargs: (calls.append(True), ("", ""))[1],
    )
    window = MainWindow()
    window.show()
    app.processEvents()

    QTest.mouseClick(window.drop_area, Qt.MouseButton.LeftButton)
    assert calls == [True]

    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 30.0, True))
    window._preview_timer.stop()
    app.processEvents()
    jpeg_row = window.target_tiles["jpeg"]
    heic_row = window.target_tiles["heic"]
    assert jpeg_row is window.jpeg_row
    assert jpeg_row.check.isChecked() is False

    # 点整行选中 JPEG，HEIC 自动取消（单选语义）。
    QTest.mouseClick(jpeg_row, Qt.MouseButton.LeftButton, pos=QPoint(20, jpeg_row.height() // 2))
    assert jpeg_row.check.isChecked() is True
    assert jpeg_row.property("selected") is True
    assert heic_row.check.isChecked() is False
    assert heic_row.property("selected") is False

    # 再点回 HEIC；点已选中的行不会取消选中。
    QTest.mouseClick(heic_row, Qt.MouseButton.LeftButton, pos=QPoint(20, heic_row.height() // 2))
    assert heic_row.check.isChecked() is True
    assert window.target_checks["jpeg"].isChecked() is False
    QTest.mouseClick(heic_row, Qt.MouseButton.LeftButton, pos=QPoint(20, heic_row.height() // 2))
    assert window.target_checks["heic"].isChecked() is True
    window.close()


def test_async_video_probe_keeps_worker_alive_until_result(
    app, tmp_path: Path, monkeypatch
):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    expected = VideoInfo(8.0, 1920, 1080, 30.0, True)
    monkeypatch.setattr(
        "livephoto.ui.main_window.Toolchain.discover", lambda: object()
    )
    monkeypatch.setattr(
        "livephoto.ui.main_window.probe_video", lambda _path, _tools: expected
    )
    window = MainWindow()

    try:
        window.set_input_path(str(source))
        loop = QEventLoop()
        QTimer.singleShot(300, loop.quit)
        loop.exec()

        assert window._video_info == expected
        # 选中视频后会自动填上默认的成品目录，可以直接开始转换。
        assert window.output_edit.text().strip() != ""
        assert window.convert_button.isEnabled() is True
        # 清空保存位置就不能开始了。
        window.output_edit.setText("")
        assert window.convert_button.isEnabled() is False
    finally:
        if window._probe_thread and window._probe_thread.isRunning():
            window._probe_thread.quit()
            window._probe_thread.wait(1000)
        window.close()


def test_time_spin_boxes_and_recommended_cover_stay_synchronized(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(10.0, 1280, 720, 30.0, False))

    assert not hasattr(window, "start_slider")
    assert not hasattr(window, "cover_slider")
    window.start_spin.setValue(2.0)
    assert window.cover_spin.value() == pytest.approx(3.5)
    # 手动改封面后就不再跟随推荐位置；调整时长时只做范围收敛。
    window.cover_spin.setValue(4.0)
    window.duration_spin.setValue(2.0)
    assert window.cover_spin.maximum() == 4.0
    assert window.cover_spin.value() == pytest.approx(4.0)
    assert window.player.timeline.property("hasRange") is True
    assert window.player.timeline.marks() == pytest.approx((2.0, 4.0, 4.0, 10.0))
    window.close()


def test_player_cover_selection_and_restore_recommended(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(10.0, 1280, 720, 30.0, False))

    assert window.player.windowTitle() == ""
    assert window.player.scope == "segment"
    assert window.player.timeline.isEnabled() is True
    # 默认封面在片段正中（推荐位置），此时「恢复推荐封面」不可点。
    assert window.cover_spin.value() == pytest.approx(1.5)
    assert window.recommended_cover_button.isEnabled() is False
    assert "正中" in window.cover_hint_label.text()
    assert window.current_cover_button.isEnabled() is True

    # 播放器里把当前位置设为封面：封面时刻更新，并退出自定义图片模式。
    window._set_cover_from_position(2.0)
    assert window.cover_spin.value() == pytest.approx(2.0)
    assert window.recommended_cover_button.isEnabled() is True
    assert "安全区" in window.cover_hint_label.text()

    # 靠近片段边缘时给出锁屏壁纸风险提示。
    window.cover_spin.setValue(0.1)
    assert window.cover_hint_label.property("warning") is True
    assert "靠近片段边缘" in window.cover_hint_label.text()

    # 点击缩略图把播放器 seek 到对应时间。
    window.preview_strip.thumb_clicked.emit("cover")
    assert window.player.current_position() == pytest.approx(0.1, abs=0.02)

    window.recommended_cover_button.click()
    assert window.cover_spin.value() == pytest.approx(1.5)
    assert window.cover_hint_label.property("warning") is False
    assert window.recommended_cover_button.isEnabled() is False
    window.close()


def test_segments_can_be_added_switched_and_deleted(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(20.0, 1920, 1080, 30.0, True))

    window.start_spin.setValue(2.0)
    window.duration_spin.setValue(3.0)
    window.cover_spin.setValue(3.0)
    window.add_segment()

    assert window.segment_list.count() == 2
    assert window.segment_list.currentRow() == 1
    assert window.start_spin.value() == pytest.approx(5.0)
    assert window.duration_spin.value() == pytest.approx(3.0)
    assert window.cover_spin.value() == pytest.approx(6.5)
    assert window.convert_button.text() == "生成 2 个片段的 Live 图"

    window.segment_list.setCurrentRow(0)
    assert window.start_spin.value() == pytest.approx(2.0)
    assert window.cover_spin.value() == pytest.approx(3.0)

    window.remove_segment()
    assert window.segment_list.count() == 1
    assert window.remove_segment_button.isEnabled() is False
    window.close()


def test_conversion_options_include_every_segment_and_selected_target(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(20.0, 1920, 1080, 30.0, True))
    window.add_segment()

    options = window._build_conversion_options()

    assert len(options) == 2
    assert [item.segment_label for item in options] == ["片段01", "片段02"]
    assert all(item.heic is True for item in options)
    assert all(item.output_dir == tmp_path / "out" for item in options)
    window.close()


def test_busy_state_disables_editing_and_exposes_cancel(app):
    window = MainWindow()
    window.set_busy(True)
    assert window.convert_button.isEnabled() is False
    assert window.cancel_button.isEnabled() is True
    assert window.input_edit.isEnabled() is False
    assert window.segment_list.isEnabled() is False
    assert window.add_segment_button.isEnabled() is False
    assert all(not box.isEnabled() for box in window.target_checks.values())
    window.set_busy(False)
    assert window.cancel_button.isEnabled() is False
    assert window.input_edit.isEnabled() is True
    assert window.segment_list.isEnabled() is True
    assert window.add_segment_button.isEnabled() is True
    window.close()


def test_message_boxes_have_explicit_high_contrast_colors():
    dialog_rule = _style_rule("QMessageBox")
    label_rule = _style_rule("QMessageBox QLabel")
    button_rule = _style_rule("QMessageBox QPushButton")

    assert "background: #f4f7fb" in dialog_rule
    assert "color: #17233c" in label_rule
    assert "background: #ffffff" in button_rule
    assert "color: #17233c" in button_rule


def test_message_box_labels_do_not_force_the_icon_column_wide():
    generic_label = _style_rule("QMessageBox QLabel")
    message_label = _style_rule("QMessageBox QLabel#qt_msgbox_label")
    icon_label = _style_rule("QMessageBox QLabel#qt_msgboxex_icon_label")

    assert "min-width" not in generic_label
    assert "min-width: 0px" in message_label
    assert "min-width: 0px" in icon_label


def test_segment_chips_define_readable_normal_hover_and_selected_states():
    normal = _style_rule("QPushButton#segmentChip")
    hover = _style_rule("QPushButton#segmentChip:hover")
    checked = _style_rule("QPushButton#segmentChip:checked")
    add_button = _style_rule("QPushButton#addSegmentButton")

    for rule in (normal, hover, checked, add_button):
        assert "color:" in rule
        assert "background:" in rule
    assert "border:" in normal
    assert PRIMARY in checked  # 选中的片段芯片用主色紫描边
    assert "@" not in checked  # 占位符已渲染，没有被漏掉的模板变量


def test_soft_checkbox_is_custom_painted_with_room_for_text(app):
    from PySide6.QtGui import QFontMetrics

    from livephoto.ui.widgets import SoftCheckBox, ui_font

    # 复选框改为自绘 SoftCheckBox，不再依赖 QSS 的原生 indicator 规则。
    assert "QCheckBox::indicator" not in APP_STYLE
    box = SoftCheckBox("生成后自动导入 Mac「照片」")
    metrics = QFontMetrics(ui_font(12.5, 500))
    assert box.sizeHint().width() >= 26 + metrics.horizontalAdvance(box.text())
    assert box.sizeHint().height() >= 22
    box.setChecked(True)
    assert box.isChecked() is True
    assert not box.grab().isNull()


def test_conversion_worker_emits_progress_and_completion(tmp_path: Path):
    bundle = OutputBundle(
        tmp_path,
        (),
        tmp_path / "manifest.json",
        tmp_path / "使用说明.txt",
    )

    class FakeConverter:
        def convert(self, options, progress, cancel):
            progress(50, "处理中")
            assert cancel() is False
            return bundle

    worker = ConversionWorker(FakeConverter(), object())
    progress = []
    completed = []
    worker.progress.connect(lambda value, text: progress.append((value, text)))
    worker.completed.connect(completed.append)
    worker.run()
    assert progress == [(50, "处理中")]
    assert completed == [bundle]


def _batch_bundle(tmp_path: Path, name: str) -> OutputBundle:
    directory = tmp_path / name
    return OutputBundle(
        directory,
        (),
        directory / "manifest.json",
        directory / "使用说明.txt",
    )


def test_batch_conversion_worker_runs_segments_and_aggregates_progress(tmp_path: Path):
    first = _batch_bundle(tmp_path, "first")
    second = _batch_bundle(tmp_path, "second")
    options = (type("Option", (), {"segment_label": "片段01"})(), type("Option", (), {"segment_label": "片段02"})())
    calls = []

    class FakeConverter:
        def convert(self, option, progress, cancel):
            calls.append(option.segment_label)
            assert cancel() is False
            progress(0, "开始")
            progress(50, "处理中")
            progress(100, "完成")
            return first if option.segment_label == "片段01" else second

    worker = worker_module.BatchConversionWorker(FakeConverter(), options)
    progress = []
    completed = []
    worker.progress.connect(lambda value, text: progress.append((value, text)))
    worker.completed.connect(completed.append)

    worker.run()

    assert calls == ["片段01", "片段02"]
    assert progress == [
        (0, "[片段 1/2] 开始"),
        (25, "[片段 1/2] 处理中"),
        (50, "[片段 1/2] 完成"),
        (50, "[片段 2/2] 开始"),
        (75, "[片段 2/2] 处理中"),
        (100, "[片段 2/2] 完成"),
    ]
    assert completed == [(first, second)]


def test_batch_conversion_worker_reports_failed_segment(tmp_path: Path):
    first = _batch_bundle(tmp_path, "first")
    options = (object(), object(), object())
    calls = []

    class FakeConverter:
        def convert(self, option, progress, cancel):
            calls.append(option)
            if len(calls) == 2:
                raise RuntimeError("planned failure")
            return first

    worker = worker_module.BatchConversionWorker(FakeConverter(), options)
    failed = []
    worker.failed.connect(failed.append)

    worker.run()

    assert calls == list(options[:2])
    assert failed == ["片段 2：planned failure"]


def test_batch_conversion_worker_cancel_stops_remaining_segments(tmp_path: Path):
    first = _batch_bundle(tmp_path, "first")
    options = (object(), object())
    calls = []

    class FakeConverter:
        def convert(self, option, progress, cancel):
            calls.append(option)
            worker.cancel()
            return first

    worker = worker_module.BatchConversionWorker(FakeConverter(), options)
    failed = []
    worker.failed.connect(failed.append)

    worker.run()

    assert calls == [options[0]]
    assert failed == ["用户取消了转换"]


def test_import_photos_checkbox_defaults_to_platform(app):
    window = MainWindow()
    assert window.import_photos_check.isChecked() is (sys.platform == "darwin")
    assert window.open_photos_check.isChecked() is (sys.platform == "darwin")
    assert window.open_photos_check.isEnabled() is (sys.platform == "darwin")
    if sys.platform == "darwin":
        window.import_photos_check.setChecked(False)
        assert window.open_photos_check.isEnabled() is False
        window.import_photos_check.setChecked(True)
        assert window.open_photos_check.isEnabled() is True
    window.close()


def test_completed_conversion_imports_iphone_pair_into_photos(
    app, monkeypatch, tmp_path: Path
):
    photo = tmp_path / "clip.jpg"
    video = tmp_path / "clip.mov"
    photo.write_bytes(b"jpeg")
    video.write_bytes(b"mov")
    bundle = OutputBundle(
        tmp_path,
        (
            OutputFile("iphone_photo", photo),
            OutputFile("iphone_video", video),
        ),
        tmp_path / "manifest.json",
        tmp_path / "使用说明.txt",
    )
    imported = []
    opened = []
    messages = []
    monkeypatch.setattr(
        "livephoto.ui.main_window.import_live_photo",
        lambda photo_path, video_path: imported.append((photo_path, video_path))
        or "photos-asset-1",
    )
    monkeypatch.setattr(
        "livephoto.ui.main_window.open_photos_app",
        lambda: opened.append(True),
    )
    monkeypatch.setattr(
        "livephoto.ui.main_window.QMessageBox.information",
        lambda *_args, **_kwargs: messages.append("shown"),
    )
    window = MainWindow()
    window.import_photos_check.setChecked(True)
    window.output_edit.setText(str(tmp_path))

    window._on_completed((bundle,))

    assert imported == [(photo, video)]
    assert opened == [True]
    assert "已导入 Mac「照片」" in window.log_edit.toPlainText()
    assert "已打开 Mac「照片」" in window.log_edit.toPlainText()
    assert messages == ["shown"]

    opened.clear()
    window.open_photos_check.setChecked(False)
    window._on_completed((bundle,))

    assert imported == [(photo, video), (photo, video)]
    assert opened == []
    window.close()


# ── 时间点帧预览与附加输出卡片（2026-12-24 GUI 改版）────────────────


def test_preview_strip_tracks_times_aspect_and_slider_values(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 30.0, True))
    window._preview_timer.stop()
    strip = window.preview_strip

    assert strip.caption("start") == "起点 00:00.00"
    # 默认封面在片段正中（推荐位置），文案带「· 推荐」。
    assert strip.caption("cover") == "封面 00:01.50 · 推荐"
    assert strip.caption("end") == "结束 00:03.00"
    thumb = strip.thumbs["start"]
    assert thumb.width() > thumb.height()
    assert thumb._pixmap.isNull() is True
    assert strip.thumbs["cover"]._highlight is True

    window.start_spin.setValue(2.0)
    assert strip.caption("start") == "起点 00:02.00"
    assert strip.caption("cover") == "封面 00:03.50 · 推荐"
    assert strip.caption("end") == "结束 00:05.00"
    assert window.player.current_position() == pytest.approx(2.0)
    assert window.trim_ruler._segment == pytest.approx((2.0, 5.0))

    window.duration_spin.setValue(2.0)
    assert strip.caption("end") == "结束 00:04.00"
    assert strip.caption("cover") == "封面 00:03.00 · 推荐"

    window.aspect_combo.setCurrentIndex(1)  # 竖屏 9:16
    assert strip.thumbs["cover"]._highlight is True
    assert thumb.height() > thumb.width()
    window.close()


def test_preview_marks_custom_cover_image(app, tmp_path: Path):
    from PySide6.QtGui import QColor, QPixmap

    image = tmp_path / "cover.png"
    pixmap = QPixmap(24, 24)
    pixmap.fill(QColor("#5B6CFF"))
    assert pixmap.save(str(image))

    window = MainWindow()
    # 未选图片时「选择图片」按钮应可用（修复：旧版把没有图片时也禁用导致永远选不了）。
    assert window.cover_image_button.isEnabled() is True
    assert window.use_cover_image_check.isEnabled() is False
    window._cover_image = image
    window.use_cover_image_check.setChecked(True)
    window._sync_cover_image_state(True)
    window._preview_timer.stop()

    strip = window.preview_strip
    assert strip.caption("cover") == "封面 · 自定义图片"
    assert strip.thumbs["cover"]._pixmap.isNull() is False
    assert window.cover_image_label.isHidden() is False
    assert "cover.png" in window.cover_image_label.text()
    window.clear_cover_image()
    assert window._cover_image is None
    assert window.cover_image_clear.isEnabled() is False
    window.close()


def test_lock_screen_wallpaper_option_is_visible_card_and_fits_narrow_window(
    app, tmp_path: Path
):
    window = MainWindow()
    window.resize(1040, 700)
    window.show()
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 30.0, True))
    window._preview_timer.stop()
    window.tabs.setCurrentIndex(1)  # 附加输出
    app.processEvents()

    tile = window.wallpaper_tile
    assert window.extras_page.isHidden() is False
    assert window.basic_page.isHidden() is True
    assert tile.objectName() == "optionCard"
    assert tile.isHidden() is False
    assert tile.check is window.wallpaper_check
    assert window.wallpaper_check.text() == "iPhone 锁屏动态壁纸"
    assert window.long_exposure_check.text() == "长曝光照片"
    assert window.preview_check.text() == "生成后先预览封面"

    # 窄窗口下侧栏内容不能被撑出横向裁切。
    viewport = window.side_scroll.viewport()
    assert window.side_content.width() <= viewport.width() + 1
    for widget in (tile, window.long_exposure_tile, window.mac_options, window.preview_tile):
        right = widget.mapTo(viewport, QPoint(widget.width(), 0)).x()
        assert right <= viewport.width() + 1

    # 点卡片标题区域切换卡片开关（整卡可点）。
    QTest.mouseClick(tile, Qt.MouseButton.LeftButton, pos=QPoint(24, 14))
    assert window.wallpaper_check.isChecked() is True
    assert window.wallpaper_options.isHidden() is False
    QTest.mouseClick(tile, Qt.MouseButton.LeftButton, pos=QPoint(24, 14))
    assert window.wallpaper_check.isChecked() is False
    assert window.wallpaper_options.isHidden() is True
    window.close()


def test_preview_extracts_frames_from_a_real_video(app, tmp_path: Path):
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("需要 ffmpeg 才能抽帧")
    try:
        tools = Toolchain.discover()
    except Exception as exc:  # pragma: no cover - 环境缺工具链时跳过
        pytest.skip(f"缺少工具链：{exc}")
    video = tmp_path / "clip.mp4"
    subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=30:duration=2",
            "-pix_fmt", "yuv420p", str(video),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )

    window = MainWindow()
    window.input_edit.setText(str(video))
    window.output_edit.setText(str(tmp_path / "out"))
    window._toolchain = tools
    window.apply_video_info(VideoInfo(2.0, 160, 90, 30.0, False))
    window._preview_timer.stop()
    window._request_preview()
    deadline = time.monotonic() + 20
    while window._preview_thread is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()

    strip = window.preview_strip
    frames = {key: thumb._pixmap for key, thumb in strip.thumbs.items()}
    assert all(not pixmap.isNull() for pixmap in frames.values())
    # testsrc2 是动态彩条：起点、封面、结束三帧内容应各不相同。
    assert frames["start"].toImage() != frames["cover"].toImage()
    assert frames["cover"].toImage() != frames["end"].toImage()
    window.close()


def test_wallpaper_device_and_fps_selector_follows_phone_model(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(8.0, 1080, 1920, 30.0, True))
    window._preview_timer.stop()

    # 锁屏壁纸选项默认收起；勾选后才出现机型与刷新率选择。
    assert window.wallpaper_tile.isHidden() is False
    assert window.wallpaper_options.isHidden() is True
    assert window.wallpaper_device_combo.currentData() == "generic"
    assert window.wallpaper_fps_combo.currentData() == 60
    window.wallpaper_check.setChecked(True)
    assert window.wallpaper_options.isHidden() is False
    assert "1080 × 1920" in window.wallpaper_hint_label.text()
    assert "60fps" in window.wallpaper_hint_label.text()

    # 切到 120Hz 机型：分辨率与刷新率自动跟随。
    index = window.wallpaper_device_combo.findData("iphone-16-pro")
    assert index >= 0
    window.wallpaper_device_combo.setCurrentIndex(index)
    assert window.wallpaper_fps_combo.currentData() == 120
    assert "1206 × 2622" in window.wallpaper_hint_label.text()
    assert "120fps" in window.wallpaper_hint_label.text()
    assert window.wallpaper_hint_label.property("warning") is False

    options = window._build_conversion_options()
    assert options[0].lock_screen_wallpaper is True
    assert (options[0].wallpaper_width, options[0].wallpaper_height) == (1206, 2622)
    assert options[0].wallpaper_fps == 120

    # 给 60Hz 机型强选 120fps 会给出提示，但仍允许（兼容部分用户需求）。
    index = window.wallpaper_device_combo.findData("iphone-16")
    window.wallpaper_device_combo.setCurrentIndex(index)
    assert window.wallpaper_fps_combo.currentData() == 60
    assert (window._current_wallpaper_device().width, window._current_wallpaper_device().height) == (1180, 2556)
    window.wallpaper_fps_combo.setCurrentIndex(window.wallpaper_fps_combo.findData(120))
    assert window.wallpaper_hint_label.property("warning") is True
    assert "不会更顺滑" in window.wallpaper_hint_label.text()

    # 取消勾选后选项区收起。
    window.wallpaper_check.setChecked(False)
    assert window.wallpaper_options.isHidden() is True
    window.close()


def test_extras_options_toggle_state_and_wallpaper_panel(app, tmp_path: Path):
    window = MainWindow()
    assert window.wallpaper_options.isHidden() is True
    assert window.long_exposure_check.isChecked() is False
    assert window.preview_check.isChecked() is False
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 30.0, True))
    window._preview_timer.stop()

    window.long_exposure_check.setChecked(True)
    window.wallpaper_check.setChecked(True)
    assert window.wallpaper_options.isHidden() is False
    assert window.wallpaper_tile.isHidden() is False
    options = window._build_conversion_options()
    assert options[0].long_exposure is True
    assert options[0].lock_screen_wallpaper is True
    assert options[0].defer_publish is False

    window.preview_check.setChecked(True)
    assert window._build_conversion_options()[0].defer_publish is True
    window.close()


def test_busy_state_pauses_and_disables_the_player(app):
    window = MainWindow()
    window.set_busy(True)
    assert window.player.isEnabled() is False
    assert window.wallpaper_check.isEnabled() is False
    assert window.wallpaper_options.isEnabled() is False
    window.set_busy(False)
    assert window.player.isEnabled() is True
    assert window.wallpaper_check.isEnabled() is True
    window.close()


def _make_testsrc_video(tmp_path: Path, seconds: float = 3.0, size: str = "160x90") -> Path:
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        pytest.skip("需要 ffmpeg 才能测试播放器")
    video = tmp_path / "clip.mp4"
    subprocess.run(
        [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration={seconds}",
            "-pix_fmt", "yuv420p", str(video),
        ],
        check=True,
        capture_output=True,
        timeout=30,
    )
    return video


def _pump(app, predicate, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    app.processEvents()
    return predicate()


def test_real_video_drop_flow_and_thread_cleanup(app, tmp_path: Path):
    """真实探测 + 缩略图 + 播放器首帧同时起线程，结束后应在主线程正常回收。"""
    if shutil.which("ffmpeg") is None:
        pytest.skip("需要 ffmpeg 才能测试真实导入链路")
    video = _make_testsrc_video(tmp_path, seconds=3.0)
    window = MainWindow()
    try:
        window.set_input_path(str(video))
        assert _pump(app, lambda: window._video_info is not None, timeout=10)
        assert _pump(app, lambda: window._preview_thread is None, timeout=10)
        player = window.player
        assert _pump(
            app,
            lambda: player._seek_thread is None and not player.stage._pixmap.isNull(),
            timeout=10,
        ), "载入后没有画出首帧"

        player.play()
        assert _pump(app, lambda: player.current_position() > 0.2, timeout=8)
        player.pause()
        player.seek(1.0)
        assert _pump(app, lambda: player._seek_thread is None, timeout=8)
    finally:
        window.close()
        _pump(app, lambda: True, timeout=0.3)


def test_video_player_plays_pauses_and_seeks_real_video(app, tmp_path: Path):
    tools = Toolchain.discover()
    video = _make_testsrc_video(tmp_path)
    window = MainWindow()
    window.input_edit.setText(str(video))
    window.output_edit.setText(str(tmp_path / "out"))
    window._toolchain = tools
    window.apply_video_info(VideoInfo(3.0, 160, 90, 30.0, False))

    player = window.player
    # 暂停定位会抽出当前帧，所以刚载入就能看到起点画面。
    assert _pump(app, lambda: not player.stage._pixmap.isNull(), timeout=10), "载入后没有画出首帧"
    assert player.current_position() == pytest.approx(0.0, abs=0.02)

    # 播放：位置推进、画面持续更新。
    player.play()
    assert player.is_playing is True
    started = time.monotonic()
    assert _pump(app, lambda: player.current_position() > 0.25, timeout=8), "播放后进度没有推进"
    assert time.monotonic() - started < 5.0
    player.pause()
    assert player.is_playing is False

    # 拖动 / seek 到片段中间：时间与画面更新。
    player.seek(2.0)
    assert player.current_position() == pytest.approx(2.0, abs=0.02)
    assert _pump(app, lambda: not player.stage._pixmap.isNull())
    player.capture_cover_now()
    assert window.cover_spin.value() == pytest.approx(2.0, abs=0.02)
    window.close()


def test_added_segment_seeks_player_to_its_own_start(app, tmp_path: Path):
    tools = Toolchain.discover()
    video = _make_testsrc_video(tmp_path, seconds=6.0)
    window = MainWindow()
    window.input_edit.setText(str(video))
    window.output_edit.setText(str(tmp_path / "out"))
    window._toolchain = tools
    window.apply_video_info(VideoInfo(6.0, 160, 90, 30.0, False))
    window._preview_timer.stop()

    window.start_spin.setValue(1.0)
    window.add_segment()
    assert window.segment_list.count() == 2
    assert window.start_spin.value() == pytest.approx(4.0)
    assert window.player.current_position() == pytest.approx(4.0, abs=0.02)
    assert window.player.timeline.marks()[:2] == pytest.approx((4.0, 6.0))
    assert _pump(app, lambda: not window.player.stage._pixmap.isNull(), timeout=10)

    # 切回第一个片段也会重新定位并播放该片段范围。
    window.segment_list.setCurrentRow(0)
    assert window.player.current_position() == pytest.approx(1.0, abs=0.02)
    assert window.player.timeline.marks()[:2] == pytest.approx((1.0, 4.0))

    # 切到「整段视频」作用域后播放范围从 0 开始。
    window.player.scope_full_button.click()
    assert window.player.scope == "full"
    window.close()


def test_timeline_click_jumps_and_editor_shows_info_bar(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.show()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(10.0, 1920, 1080, 30.0, True))
    window._preview_timer.stop()
    app.processEvents()

    # 选好视频后切到编辑页；导入页拖放区保留已选标记（仍可拖入新视频替换）。
    assert window.pages.currentWidget() is window.editor_page
    assert window.drop_area.property("hasFile") is True
    assert "input.mp4" in window.drop_area.toolTip()
    assert window.info_file_label.text() == "input.mp4"

    # 点击时间轴中点应把播放位置跳到 5 秒附近（自绘轨道 + 自定义点击映射）。
    timeline = window.player.timeline
    QTest.mouseClick(
        timeline,
        Qt.MouseButton.LeftButton,
        pos=QPoint(timeline.width() // 2, timeline.height() // 2),
    )
    assert window.player.current_position() == pytest.approx(5.0, abs=0.15)
    window.close()


def test_side_panel_scrolls_instead_of_squashing_content(app):
    window = MainWindow()
    window.resize(1020, 660)
    window.show()
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 30.0, True))
    window._preview_timer.stop()
    app.processEvents()
    scroll = window.findChild(QScrollArea, "sideScroll")
    assert scroll is window.side_scroll
    # 最小窗口下基础设置放不下时由滚动区承担，内容宽度不被横向撑开。
    assert window.side_content.width() <= scroll.viewport().width() + 1
    assert scroll.verticalScrollBar().maximum() > 0
    # 控件保持自身高度，不会在矮窗口里被压扁叠字。
    assert window.cover_hint_label.height() >= 12
    assert window.cover_spin.height() >= 18
    assert window.convert_button.height() >= 44
    # 切到附加输出：预览开关卡片同样保持高度并可滚动到。
    window.tabs.setCurrentIndex(1)
    app.processEvents()
    assert window.extras_page.isHidden() is False
    assert window.preview_tile.height() >= 40
    window.close()


# ── 设计稿重做后的新控件（2026-12-27）────────────────────────────


def test_header_buttons_toggle_sidebar_and_log_panel(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.show()
    app.processEvents()

    # 空态：右侧设置栏不展开，右上角两个按钮都不显示。
    assert window.sidebar.isHidden() is True
    assert window.header.log_button.isHidden() is True
    assert window.header.sidebar_button.isHidden() is True

    # 导入视频进入编辑态后按钮出现，设置栏默认展开。
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(8.0, 1280, 720, 30.0, True))
    window._preview_timer.stop()
    app.processEvents()
    assert window.header.sidebar_button.isHidden() is False
    assert window.header.log_button.isHidden() is False
    assert window.header.sidebar_button.isChecked() is True
    assert window.sidebar.isHidden() is False

    # 右上角「侧栏」按钮：显示 / 隐藏设置栏。
    window.header.sidebar_button.click()
    assert window.sidebar.isHidden() is True
    window.header.sidebar_button.click()
    assert window.sidebar.isHidden() is False

    # 状态 / 日志面板默认隐藏；顶部日志按钮可手动展开与收起。
    assert window.status_panel.isHidden() is True
    window.header.log_button.click()
    assert window.status_panel.isHidden() is False
    window.header.log_button.click()
    assert window.status_panel.isHidden() is True

    # 顶栏只保留「日志 / 侧栏」两个图标按钮，不再有基础设置入口。
    assert not hasattr(window.header, "settings_button")
    assert not hasattr(window, "_focus_basic_tab")

    # 回到空态（清空 / 探测失败回到导入页）：侧栏收起、按钮隐藏，侧栏开关复位。
    window.header.sidebar_button.click()  # 先手动收起侧栏
    assert window.sidebar.isHidden() is True
    window._video_info = None
    window._show_landing()
    app.processEvents()
    assert window.sidebar.isHidden() is True
    assert window.header.log_button.isHidden() is True
    assert window.header.sidebar_button.isHidden() is True
    assert window.header.sidebar_button.isChecked() is True
    window.close()


def test_segmented_tabs_switch_sidebar_pages(app):
    window = MainWindow()
    emitted = []
    window.tabs.currentChanged.connect(emitted.append)
    window.tabs.setCurrentIndex(1)
    assert emitted == [1]
    assert window.basic_page.isHidden() is True
    assert window.extras_page.isHidden() is False
    window.tabs.setCurrentIndex(0)
    assert emitted == [1, 0]
    assert window.basic_page.isHidden() is False
    assert window.extras_page.isHidden() is True
    # 重复设置同一个分段不会重复发信号。
    window.tabs.setCurrentIndex(0)
    assert emitted == [1, 0]
    window.close()


def test_status_panel_and_cancel_button_follow_busy_state(app, tmp_path: Path):
    window = _editor_window(app, tmp_path, duration=8.0)
    app.processEvents()
    assert window.status_panel.isHidden() is True
    assert window.cancel_button.isHidden() is True
    assert window.secondary_row.isHidden() is True

    window.set_busy(True)
    app.processEvents()
    assert window.status_panel.isHidden() is False
    assert window.header.log_button.isChecked() is True
    assert window.cancel_button.isHidden() is False
    assert window.cancel_button.isEnabled() is True
    assert window.secondary_row.isHidden() is False

    window.set_busy(False)
    app.processEvents()
    assert window.cancel_button.isHidden() is True
    assert window.cancel_button.isEnabled() is False
    # 打开成品文件夹按钮在转换完成前保持隐藏。
    assert window.open_folder_button.isHidden() is True
    assert window.secondary_row.isHidden() is True
    window.close()


def test_completed_conversion_shows_open_folder_button(app, monkeypatch, tmp_path: Path):
    bundle = _batch_bundle(tmp_path, "clip")
    messages = []
    monkeypatch.setattr(
        "livephoto.ui.main_window.QMessageBox.information",
        lambda *_args, **_kwargs: messages.append("shown"),
    )
    window = MainWindow()
    window.show()
    window.output_edit.setText(str(tmp_path))
    window.import_photos_check.setChecked(False)
    window._on_completed((bundle,))
    app.processEvents()

    assert messages == ["shown"]
    assert window.status_label.text() == "转换完成"
    assert window.open_folder_button.isHidden() is False
    assert window.open_folder_button.isEnabled() is True
    assert window.secondary_row.isHidden() is False
    assert window.cancel_button.isHidden() is True
    assert "已保存到" in window.log_edit.toPlainText()
    window.close()


def test_drop_zone_accepts_local_file_drop(app, tmp_path: Path):
    from PySide6.QtCore import QMimeData, QUrl
    from PySide6.QtGui import QDragEnterEvent, QDropEvent

    window = MainWindow()
    dropped = []
    window.drop_area.file_dropped.connect(dropped.append)
    source = tmp_path / "demo.mov"
    source.write_bytes(b"video")
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(source))])

    enter = QDragEnterEvent(
        QPoint(20, 20),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.drop_area.dragEnterEvent(enter)
    assert enter.isAccepted() is True

    drop = QDropEvent(
        QPoint(20, 20),
        Qt.DropAction.CopyAction,
        mime,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    window.drop_area.dropEvent(drop)
    assert dropped == [str(source)]

    # 读取中禁止继续点击与拖入，按钮置灰。
    window.drop_area.set_loading(True)
    assert window.drop_area.choose_button.isEnabled() is False
    assert window.drop_area.subtitle_label.text() == "正在读取视频信息…"
    window.drop_area.set_loading(False)
    assert window.drop_area.choose_button.isEnabled() is True
    assert window.drop_area.subtitle_label.text() == "支持 MP4 / MOV / MKV / AVI"
    window.close()


def test_probe_failure_returns_to_landing_with_drop_error(app):
    window = MainWindow()
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 30.0, True))
    window._preview_timer.stop()
    assert window.pages.currentWidget() is window.editor_page

    window._probe_failed("不支持的编码")
    assert window.pages.currentWidget() is window.import_page
    assert window.drop_area.error_label.isHidden() is False
    assert "不支持的编码" in window.drop_area.error_label.text()
    assert window.status_panel.isHidden() is False
    assert window.status_label.text() == "视频分析失败"
    assert window.convert_button.isEnabled() is False
    assert window.cover_empty_box.isHidden() is False
    # 重新选中的合法视频会清掉错误提示。
    window.drop_area.set_error(None)
    assert window.drop_area.error_label.isHidden() is True
    window.close()


def test_trim_ruler_and_strip_handles_edit_segment(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(10.0, 1280, 720, 30.0, False))
    window._preview_timer.stop()

    # 胶片条左端手柄：改片段开始，时长保持 3 秒、最大不越过片段结尾 1 秒。
    window.preview_strip.range_dragged.emit("start", 2.0, 3.0)
    assert window.start_spin.value() == pytest.approx(2.0)
    assert window.duration_spin.value() == pytest.approx(3.0)
    window.preview_strip.range_dragged.emit("start", 9.5, 3.0)
    assert window.start_spin.value() == pytest.approx(2.0)

    # 右端手柄：改片段时长（最短 1 秒、最长 10 秒，且不超过视频总长）。
    window.preview_strip.range_dragged.emit("end", 2.0, 4.5)
    assert window.duration_spin.value() == pytest.approx(2.5)
    window.preview_strip.range_dragged.emit("end", 2.0, 40.0)
    assert window.start_spin.value() + window.duration_spin.value() == pytest.approx(10.0)

    # 时间尺与胶片条随片段同步。
    assert window.trim_ruler._segment == pytest.approx((2.0, 10.0))
    assert window.trim_ruler._cover == pytest.approx(window.cover_spin.value())
    assert window.preview_strip.caption("start") == "起点 00:02.00"

    # 点时间尺跳转播放位置。
    window.trim_ruler.seek_requested.emit(4.0)
    assert window.player.current_position() == pytest.approx(4.0, abs=0.02)
    window.close()


def test_sound_switch_mutes_player_icon_and_conversion(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 30.0, True))
    window._preview_timer.stop()

    assert window.sound_switch.isChecked() is True
    assert window._build_conversion_options()[0].mute is False
    window.sound_switch.setChecked(False)
    assert window._build_conversion_options()[0].mute is True
    assert window.player.stage._muted is True
    # 播放器音量图标的点击等价于切换声音开关。
    window.player.stage.volume_clicked.emit()
    assert window.sound_switch.isChecked() is True
    assert window.player.stage._muted is False
    window.close()


def test_paico_react_project_untouched_and_design_assets_present():
    """设计稿与 paico 生成稿只作参考，不应被复制进源码仓库。"""
    root = Path(__file__).resolve().parents[1]
    assert not (root / "react").exists()
    assert (root / "livephoto" / "ui" / "icons.py").is_file()
    assert (root / "livephoto" / "ui" / "widgets.py").is_file()
    assert (root / "livephoto" / "ui" / "trim_timeline.py").is_file()


# ── 第二轮交互修复（2026-12-27）：多片段、时间尺、播放范围、顶栏按钮、日志浮层 ──


def _editor_window(app, tmp_path: Path, duration: float = 10.0) -> MainWindow:
    """带 10 秒视频的编辑态窗口（不抽帧）。"""
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(duration, 1280, 720, 30.0, True))
    window._preview_timer.stop()
    window.resize(1180, 740)
    window.show()
    app.processEvents()
    return window


def test_clicking_segment_chips_switches_and_keeps_selection(app, tmp_path: Path):
    window = _editor_window(app, tmp_path, duration=20.0)
    window.start_spin.setValue(2.0)
    window.duration_spin.setValue(3.0)
    window.cover_spin.setValue(3.0)
    window.add_segment()
    app.processEvents()
    assert window.segment_list.count() == 2
    assert window._current_segment_index == 1
    assert window.start_spin.value() == pytest.approx(5.0)

    chips = window.segment_chips._buttons
    assert len(chips) == 2

    # 点第一枚芯片：切回片段 1，芯片选中态跟着切过去且不会弹回旧片段。
    QTest.mouseClick(chips[0], Qt.MouseButton.LeftButton)
    app.processEvents()
    assert window._current_segment_index == 0
    assert window.segment_list.currentRow() == 0
    assert window.start_spin.value() == pytest.approx(2.0)
    assert window.cover_spin.value() == pytest.approx(3.0)
    chips = window.segment_chips._buttons
    assert [chip.isChecked() for chip in chips] == [True, False]

    # 再点第二枚芯片：切回片段 2。
    QTest.mouseClick(chips[1], Qt.MouseButton.LeftButton)
    app.processEvents()
    assert window._current_segment_index == 1
    assert window.segment_list.currentRow() == 1
    assert window.start_spin.value() == pytest.approx(5.0)
    assert [chip.isChecked() for chip in window.segment_chips._buttons] == [False, True]
    window.close()


def test_trim_ruler_drag_handles_and_cover_badge_edit_segment(app, tmp_path: Path):
    window = _editor_window(app, tmp_path, duration=10.0)
    window.start_spin.setValue(2.0)
    window.duration_spin.setValue(4.0)
    window.cover_spin.setValue(4.0)
    app.processEvents()

    ruler = window.trim_ruler
    pps = ruler.pixels_per_second()
    assert pps > 0
    # 胶片条与时间尺共用同一刻度（每秒像素一致）。
    assert window.preview_strip._pixels_per_second == pytest.approx(pps)

    def drag(from_x: float, to_x: float, y: int = 30) -> None:
        start = QPoint(round(from_x), y)
        end = QPoint(round(to_x), y)
        QTest.mousePress(ruler, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
        QTest.mouseMove(ruler, end)
        QTest.mouseRelease(ruler, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
        app.processEvents()

    # 拖左端手柄右移 1 秒：起点 +1，时长不变，封面时刻跟随平移。
    drag(ruler._x_of(2.0), ruler._x_of(2.0) + pps)
    assert window.start_spin.value() == pytest.approx(3.0, abs=0.05)
    assert window.duration_spin.value() == pytest.approx(4.0, abs=0.05)
    assert window.cover_spin.value() == pytest.approx(5.0, abs=0.05)
    assert ruler._segment == pytest.approx((3.0, 7.0), abs=0.05)

    # 拖右端手柄左移 0.5 秒：片段缩短，封面时刻跟着夹回新范围内。
    end_x = ruler._x_of(window.start_spin.value() + window.duration_spin.value())
    drag(end_x, end_x - pps * 0.5)
    assert window.duration_spin.value() == pytest.approx(3.5, abs=0.05)
    assert window.cover_spin.value() == pytest.approx(4.75, abs=0.05)

    # 拖黄色「封面」徽标左移 0.6 秒：只改封面时刻。
    start = window.start_spin.value()
    duration = window.duration_spin.value()
    cx = ruler._badge_rect.center().x()
    drag(cx, cx - pps * 0.6, y=8)
    assert window.cover_spin.value() == pytest.approx(4.15, abs=0.06)
    assert window.start_spin.value() == pytest.approx(start, abs=0.02)
    assert window.duration_spin.value() == pytest.approx(duration, abs=0.02)
    window.close()


def test_scope_toggle_marks_timeline_and_restarts_from_new_scope(app, tmp_path: Path):
    window = _editor_window(app, tmp_path, duration=10.0)
    window.start_spin.setValue(2.0)
    window.duration_spin.setValue(4.0)
    app.processEvents()
    assert window.player.scope == "segment"
    assert window.player.timeline.scope_mode() == "segment"

    window.player.seek(4.0)
    app.processEvents()
    assert window.player.current_position() == pytest.approx(4.0, abs=0.05)

    # 切到整段视频：进度条去掉片段亮带，位置回到 00:00，状态文案同步。
    window.player.scope_full_button.click()
    app.processEvents()
    assert window.player.scope == "full"
    assert window.player.timeline.scope_mode() == "full"
    assert window.player.current_position() == pytest.approx(0.0, abs=0.05)
    assert "整段视频" in window.status_label.text()
    assert "00:00.00" in window.status_label.text()

    # 切回仅片段：位置跳到片段起点，状态文案恢复。
    window.player.seek(5.0)
    window.player.scope_segment_button.click()
    app.processEvents()
    assert window.player.scope == "segment"
    assert window.player.timeline.scope_mode() == "segment"
    assert window.player.current_position() == pytest.approx(2.0, abs=0.05)
    assert "当前片段" in window.status_label.text()
    assert "00:02.00" in window.status_label.text()
    window.close()


def test_log_button_opens_popover_under_button_with_clear_and_close(app, tmp_path: Path):
    window = _editor_window(app, tmp_path, duration=10.0)
    popover = window._log_popover
    assert popover is window.status_panel
    assert window.log_edit is popover.log_edit
    assert popover.isHidden() is True

    button = window.header.log_button
    button.click()
    app.processEvents()
    assert popover.isHidden() is False
    assert button.isChecked() is True

    # 浮层贴着日志按钮下方、右缘对齐按钮右侧（屏幕内收敛）。
    anchor_bottom_right = button.mapToGlobal(QPoint(button.width(), button.height()))
    screen = QApplication.primaryScreen().availableGeometry()
    card_right = popover.x() + popover.CARD_MARGIN + popover.CARD_WIDTH
    assert popover.y() == anchor_bottom_right.y() + 2
    expected_right = min(anchor_bottom_right.x(), screen.right() + 1 - 8) - popover.CARD_MARGIN
    assert card_right == pytest.approx(expected_right, abs=2)
    assert popover.x() >= screen.left() + 8

    # 清空与收起按钮生效，「收起」同步取消顶栏按钮的选中态。
    window.log_edit.setPlainText("第一行日志")
    window.status_label.setText("正在处理…")
    popover.clear_button.click()
    app.processEvents()
    assert window.log_edit.toPlainText() == ""
    # 清空只清日志文本，当前状态文案保留（生成中清空也不能丢掉进度说明）。
    assert window.status_label.text() == "正在处理…"

    popover.close_button.click()
    app.processEvents()
    assert popover.isHidden() is True
    assert button.isChecked() is False
    window.close()


def test_extras_copy_matches_wallpaper_output_and_layout_fits(app, tmp_path: Path):
    window = _editor_window(app, tmp_path, duration=10.0)
    window.tabs.setCurrentIndex(1)
    window.wallpaper_check.setChecked(True)
    app.processEvents()

    hint = window.wallpaper_hint_label.text()
    assert "取片段开头 1 秒" in hint
    assert "主照片取 0.50 秒处" in hint
    assert "循环播放整段片段" not in hint
    assert window.open_photos_check.text() == "导入后自动打开 Mac「照片」"
    # 刷新率下拉紧贴「刷新率」标签只放数字，节省宽度留给机型全名。
    assert window.wallpaper_fps_combo.itemText(0) == "60"
    assert window.wallpaper_fps_combo.itemText(1) == "120"
    flow_labels = [label.text() for label in window.extras_page.findChildren(type(window.status_label))]
    assert "生成流程" in flow_labels

    # 默认窗口（1180×740）展开壁纸选项后侧栏不应出现滚动条；
    # 机型下拉框完整显示当前机型（含通用档位的分辨率）。
    assert window.side_scroll.verticalScrollBar().maximum() == 0
    combo = window.wallpaper_device_combo
    available = combo.width() - 18
    from PySide6.QtGui import QFontMetrics

    metrics = QFontMetrics(combo.font())
    # 所有机型名（含最长的「iPhone SE（第 3 代）」和「通用（1080 × 1920）」）都放得下。
    for index in range(combo.count()):
        label = combo.itemText(index)
        if label:
            assert metrics.horizontalAdvance(label) <= available, label
    window.wallpaper_device_combo.setCurrentIndex(
        window.wallpaper_device_combo.findData("iphone-17-pro-max")
    )
    app.processEvents()
    assert metrics.horizontalAdvance(combo.currentText()) <= available
    window.close()


def test_short_video_default_and_added_segment_leave_tail_room(app, tmp_path: Path):
    """短视频（如 2.9 秒）默认片段和新增片段不能直接取满整段视频。"""
    source = tmp_path / "short.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(2.9, 1280, 720, 30.0, True))
    window._preview_timer.stop()

    # 默认第一段：留 0.5 秒余量 → 2.4 秒，而不是 0~2.9 整段。
    assert window.duration_spin.value() == pytest.approx(2.4, abs=0.01)
    assert window.cover_spin.value() == pytest.approx(1.2, abs=0.01)
    assert window.player.timeline.marks()[:2] == pytest.approx((0.0, 2.4), abs=0.01)
    assert window.player._range_for_playback() == pytest.approx((0.0, 2.4), abs=0.01)
    assert window.trim_ruler._segment == pytest.approx((0.0, 2.4), abs=0.01)

    # 新增片段：后面只剩 0.5 秒放不下最短片段，回到开头也取默认 2.4 秒，
    # 不能再退回整段 2.9 秒。
    window.add_segment()
    assert window.segment_list.count() == 2
    assert window.start_spin.value() == pytest.approx(0.0, abs=0.01)
    assert window.duration_spin.value() == pytest.approx(2.4, abs=0.01)
    assert window.start_spin.value() + window.duration_spin.value() < 2.9 - 0.05
    assert window.player._range_for_playback() == pytest.approx((0.0, 2.4), abs=0.01)
    window.close()


def test_default_clip_duration_rules_for_short_and_long_videos(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))

    # 刚好 1 秒的视频无法再留余量，只能取满 1 秒。
    window.apply_video_info(VideoInfo(1.0, 1280, 720, 30.0, False))
    window._preview_timer.stop()
    assert window.duration_spin.value() == pytest.approx(1.0, abs=0.01)

    # 5.04 秒视频：首段仍是 3 秒；第二段取尾部 2.04 秒；第三段从头再来 3 秒。
    window.apply_video_info(VideoInfo(5.04, 1280, 720, 30.0, False))
    window._preview_timer.stop()
    assert window.duration_spin.value() == pytest.approx(3.0, abs=0.01)
    window.add_segment()
    assert window.start_spin.value() == pytest.approx(3.0, abs=0.01)
    assert window.duration_spin.value() == pytest.approx(2.04, abs=0.02)
    window.add_segment()
    assert window.start_spin.value() == pytest.approx(0.0, abs=0.01)
    assert window.duration_spin.value() == pytest.approx(3.0, abs=0.01)
    window.close()


def test_format_rows_show_clear_selected_state(app):
    window = MainWindow()
    window.show()
    app.processEvents()

    heic, jpeg = window.heic_row, window.jpeg_row
    # 默认选中 HEIC：右侧对勾出现，JPEG 无对勾。
    assert heic.property("selected") is True
    assert jpeg.property("selected") is False
    assert heic.mark_label.isHidden() is False
    assert jpeg.mark_label.isHidden() is True
    # 选中态样式：浅紫底 + 紫色描边 + 紫色圆形对勾。
    selected_rule = _style_rule('QFrame#formatRow[selected="true"]')
    assert "#F0E8FF" in selected_rule
    assert "#C3A9EE" in selected_rule
    mark_rule = _style_rule("QLabel#formatMark")
    assert PRIMARY in mark_rule

    # 点 JPEG 行：选中态与对勾跟着切换。
    QTest.mouseClick(jpeg, Qt.MouseButton.LeftButton)
    app.processEvents()
    assert jpeg.property("selected") is True
    assert heic.property("selected") is False
    assert jpeg.mark_label.isHidden() is False
    assert heic.mark_label.isHidden() is True
    assert window.target_checks["jpeg"].isChecked() is True
    assert window.target_checks["heic"].isChecked() is False

    # 鼠标悬停有反馈属性，离开后复位。
    from PySide6.QtCore import QEvent

    QApplication.sendEvent(jpeg, QEvent(QEvent.Type.Enter))
    assert jpeg.property("hovered") is True
    QApplication.sendEvent(jpeg, QEvent(QEvent.Type.Leave))
    assert jpeg.property("hovered") is False
    window.close()


def test_brand_badge_uses_designed_icon_asset(app):
    """左上角徽标使用新设计的应用图标资源，并且窗口图标也同步。"""
    from PySide6.QtGui import QPixmap

    from livephoto.ui.widgets import BRAND_ICON_PATH, BrandBadge

    assert BRAND_ICON_PATH.is_file()
    pixmap = QPixmap(str(BRAND_ICON_PATH))
    assert not pixmap.isNull()
    assert pixmap.hasAlphaChannel()
    assert pixmap.width() == pixmap.height()
    assert 128 <= pixmap.width() <= 512

    badge = BrandBadge()
    assert badge.width() == 40
    assert not badge._pixmap.isNull()

    window = MainWindow()
    assert not window.windowIcon().isNull()
    window.close()
