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
from livephoto.ui.theme import APP_STYLE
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
    assert window.findChild(QWidget, "scrollContent") is not None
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
    assert window.trim_card.isHidden()
    assert window.target_card.isHidden()
    assert not window.welcome_strip.isHidden()

    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 29.97, True))

    assert not window.trim_card.isHidden()
    assert not window.target_card.isHidden()
    assert window.welcome_strip.isHidden()
    assert window.summary_input_label.text() == "input.mp4"
    assert window.summary_targets_label.text() == "HEIC"
    assert window.summary_segments_label.text() == "1 个片段 · 3.00 秒"
    window.target_checks["jpeg"].setChecked(True)
    window.target_checks["heic"].setChecked(False)
    assert window.summary_targets_label.text() == "JPEG"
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
    app.processEvents()
    tile = window.target_tiles["jpeg"]
    QTest.mouseClick(tile, Qt.MouseButton.LeftButton)
    assert tile.check.isChecked() is True
    assert window.summary_targets_label.text() == "HEIC、JPEG"
    QTest.mouseClick(tile, Qt.MouseButton.LeftButton)
    assert tile.check.isChecked() is False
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
    assert "推荐封面" in window.cover_hint_label.text()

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


def test_segment_list_has_readable_normal_hover_and_selected_states():
    list_rule = _style_rule("QListWidget#segmentList")
    item_rule = _style_rule("QListWidget#segmentList::item")
    hover_rule = _style_rule("QListWidget#segmentList::item:hover")
    selected_rule = _style_rule("QListWidget#segmentList::item:selected")

    for rule in (list_rule, item_rule, hover_rule, selected_rule):
        assert "color:" in rule
    assert "background:" in list_rule
    assert "background:" in hover_rule
    assert "background:" in selected_rule


def test_unchecked_checkbox_indicator_remains_visible_on_hover():
    unchecked = _style_rule("QCheckBox::indicator:unchecked")
    hover = _style_rule("QCheckBox::indicator:unchecked:hover")

    assert "border:" in unchecked
    assert "background:" in unchecked
    assert "border:" in hover
    assert "background:" in hover
    assert "QCheckBox::indicator:checked" not in APP_STYLE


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

    assert strip.captions["start"].text() == "起点 00:00.00"
    # 默认封面在片段正中（推荐位置），文案带「· 推荐」。
    assert strip.captions["cover"].text() == "封面 00:01.50 · 推荐"
    assert strip.captions["end"].text() == "结束 00:03.00"
    thumb = strip.thumbs["start"]
    assert thumb.width() > thumb.height()
    assert thumb._pixmap.isNull() is True

    window.start_spin.setValue(2.0)
    assert strip.captions["start"].text() == "起点 00:02.00"
    assert strip.captions["cover"].text() == "封面 00:03.50 · 推荐"
    assert strip.captions["end"].text() == "结束 00:05.00"
    assert window.player.current_position() == pytest.approx(2.0)

    window.duration_spin.setValue(2.0)
    assert strip.captions["end"].text() == "结束 00:04.00"
    assert strip.captions["cover"].text() == "封面 00:03.00 · 推荐"

    window.aspect_combo.setCurrentIndex(1)  # 竖屏 9:16
    assert strip.captions["cover"].property("accent") is True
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
    assert strip.captions["cover"].text() == "封面 · 自定义图片"
    assert strip.thumbs["cover"]._pixmap.isNull() is False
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
    app.processEvents()

    tile = window.wallpaper_tile
    assert tile.objectName() == "optionTile"
    assert tile.isHidden() is False
    assert tile.check is window.wallpaper_check
    assert window.wallpaper_check.text() == "iPhone 锁屏动态壁纸"
    assert window.long_exposure_check.text() == "长曝光照片"

    # 窄窗口下左列不能被内容撑出横向裁切（原问题：壁纸选项被挤到窗口外）。
    scroll = window.findChild(QScrollArea)
    container = window.findChild(QWidget, "scrollContent")
    assert container.width() <= scroll.viewport().width() + 1
    for widget in (window.trim_card, tile, window.long_exposure_tile):
        right = widget.mapTo(scroll.viewport(), QPoint(widget.width(), 0)).x()
        assert right <= scroll.viewport().width() + 1

    scroll.ensureWidgetVisible(tile)
    app.processEvents()
    QTest.mouseClick(tile, Qt.MouseButton.LeftButton)
    assert window.wallpaper_check.isChecked() is True
    assert tile.property("selected") is True
    QTest.mouseClick(tile, Qt.MouseButton.LeftButton)
    assert window.wallpaper_check.isChecked() is False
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
    assert window.extras_card.isHidden() is False
    assert window.wallpaper_options.isHidden() is True
    assert window.wallpaper_device_combo.currentData() == "generic"
    assert window.wallpaper_fps_combo.currentData() == 60
    window.wallpaper_check.setChecked(True)
    assert window.wallpaper_options.isHidden() is False
    assert "1080 × 1920" in window.wallpaper_hint_label.text()
    assert "60 fps" in window.wallpaper_hint_label.text()
    assert "锁屏壁纸（通用 1080 × 1920" in window.summary_extras_label.text()

    # 切到 120Hz 机型：分辨率与刷新率自动跟随，摘要同步更新。
    index = window.wallpaper_device_combo.findData("iphone-16-pro")
    assert index >= 0
    window.wallpaper_device_combo.setCurrentIndex(index)
    assert window.wallpaper_fps_combo.currentData() == 120
    assert "1206 × 2622" in window.wallpaper_hint_label.text()
    assert "120 fps" in window.wallpaper_hint_label.text()
    assert window.wallpaper_hint_label.property("warning") is False
    assert "iPhone 16 Pro" in window.summary_extras_label.text()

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

    # 取消勾选后选项区收起，摘要回到「无」。
    window.wallpaper_check.setChecked(False)
    assert window.wallpaper_options.isHidden() is True
    assert window.summary_extras_label.text() == "无"
    window.close()


def test_extras_card_visible_only_after_video_is_loaded(app):
    window = MainWindow()
    assert window.extras_card.isHidden() is True
    assert window.summary_extras_label.text() == "无"
    window.apply_video_info(VideoInfo(8.0, 1920, 1080, 30.0, True))
    assert window.extras_card.isHidden() is False
    window.long_exposure_check.setChecked(True)
    assert window.summary_extras_label.text() == "长曝光照片"
    window.wallpaper_check.setChecked(True)
    assert "锁屏壁纸" in window.summary_extras_label.text()
    assert "长曝光照片" in window.summary_extras_label.text()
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


def test_timeline_click_jumps_and_selected_drop_area_becomes_compact(app, tmp_path: Path):
    source = tmp_path / "input.mp4"
    source.write_bytes(b"video")
    window = MainWindow()
    window.resize(1340, 900)
    window.show()
    window.input_edit.setText(str(source))
    window.output_edit.setText(str(tmp_path / "out"))
    window.apply_video_info(VideoInfo(10.0, 1920, 1080, 30.0, True))
    window._preview_timer.stop()
    app.processEvents()

    # 选好视频后拖放区收成一条紧凑文件栏。
    assert window.drop_area.property("hasFile") is True
    assert window.drop_area.height() == 68
    assert window.drop_area.text.text().startswith("已选择：")

    # 点击时间轴中点应把播放位置跳到 5 秒附近（自绘轨道 + 自定义点击映射）。
    timeline = window.player.timeline
    QTest.mouseClick(
        timeline,
        Qt.MouseButton.LeftButton,
        pos=QPoint(timeline.width() // 2, timeline.height() // 2),
    )
    assert window.player.current_position() == pytest.approx(5.0, abs=0.15)
    window.close()


def test_side_panel_middle_scrolls_instead_of_squashing_summary(app):
    window = MainWindow()
    window.resize(1040, 700)
    window.show()
    app.processEvents()
    scroll = window.findChild(QScrollArea, "sideScroll")
    assert scroll is not None
    # 汇总标签有独立高度，不会在矮窗口里互相叠字。
    assert window.summary_input_label.height() >= 15
    assert window.summary_extras_label.height() >= 15
    assert scroll.verticalScrollBar().maximum() >= 0
    window.close()
