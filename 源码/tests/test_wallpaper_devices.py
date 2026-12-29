# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""锁屏壁纸机型档位、60/120fps 配方与相关命令行入口的测试。"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from livephoto.cli import build_parser, main
from livephoto.core.apple_wallpaper import info_payload, wallpaper_recipe
from livephoto.core.models import ConversionOptions, VideoInfo
from livephoto.core.transcode import build_wallpaper_transcode_command
from livephoto.core.tools import Toolchain
from livephoto.core.wallpaper_devices import (
    DEFAULT_WALLPAPER_DEVICE_KEY,
    WALLPAPER_DEVICES,
    get_wallpaper_device,
    grouped_wallpaper_devices,
)


def test_wallpaper_recipe_scales_with_refresh_rate():
    recipe60 = wallpaper_recipe(60)
    recipe120 = wallpaper_recipe(120)

    assert recipe60.frame_count == 60
    assert recipe60.video_stts == ((59, 10), (1, 40))
    assert recipe60.video_mdhd_duration == 630
    assert recipe60.mvhd_duration == 630
    assert recipe60.video_trim == 30
    assert recipe60.video_edit_duration == 600
    assert recipe60.info_sample_delta == 1000
    assert recipe60.info_samples_per_chunk == 30
    assert recipe60.info_empty_edit == 30
    assert recipe60.cover_frame == 33

    # 120fps：时间基仍是 600，每帧 5 ticks；共 120 帧。
    assert recipe120.frame_count == 120
    assert recipe120.video_stts == ((119, 5), (1, 20))
    assert recipe120.video_mdhd_duration == 615
    assert recipe120.mvhd_duration == 615
    assert recipe120.video_trim == 15
    assert recipe120.info_sample_count == 120
    assert recipe120.info_sample_delta == 500
    assert recipe120.info_samples_per_chunk == 60
    assert recipe120.info_empty_edit == 15
    # 主照片依然在显示时间轴 0.5 秒处（媒体第 63 帧）。
    assert recipe120.cover_frame == 63
    assert len(info_payload(fps=120)) == 144 * 120
    with pytest.raises(ValueError):
        wallpaper_recipe(90)


def test_wallpaper_device_table_is_consistent_and_covers_current_iphones():
    keys = [device.key for device in WALLPAPER_DEVICES]
    labels = [device.label for device in WALLPAPER_DEVICES]
    assert len(keys) == len(set(keys))
    assert len(labels) == len(set(labels))
    assert keys[0] == DEFAULT_WALLPAPER_DEVICE_KEY
    assert len(WALLPAPER_DEVICES) >= 20

    for device in WALLPAPER_DEVICES:
        assert 240 <= device.width <= 7680 and device.width % 2 == 0
        assert 240 <= device.height <= 7680 and device.height % 2 == 0
        assert device.fps in (60, 120)
        assert device.width < device.height

    # ProMotion 机型（Pro 系列、iPhone 17 全系、Air）用 120fps。
    for key in (
        "iphone-18-pro",
        "iphone-18-pro-max",
        "iphone-17-pro",
        "iphone-17-pro-max",
        "iphone-17",
        "iphone-air",
        "iphone-16-pro",
        "iphone-16-pro-max",
        "iphone-15-pro",
        "iphone-14-pro",
        "iphone-13-pro",
    ):
        assert get_wallpaper_device(key).fps == 120, key
    # 标准版 / Plus / e 系列 / SE 仍是 60Hz。
    for key in (
        "iphone-17e",
        "iphone-16",
        "iphone-16-plus",
        "iphone-16e",
        "iphone-15",
        "iphone-15-plus",
        "iphone-14",
        "iphone-13",
        "iphone-13-mini",
        "iphone-se-3",
    ):
        assert get_wallpaper_device(key).fps == 60, key

    # 屏幕宽度为奇数的机型编码时向上取偶为 1180，并附带说明。
    iphone16 = get_wallpaper_device("iphone-16")
    assert (iphone16.screen_width, iphone16.screen_height) == (1179, 2556)
    assert (iphone16.width, iphone16.height) == (1180, 2556)
    assert iphone16.resolution_text == "1180 × 2556"
    assert iphone16.adjusted_note

    # 支持按键名或显示名查找；未知型号给出可用子命令提示。
    assert get_wallpaper_device("iPhone 16 Pro").key == "iphone-16-pro"
    assert get_wallpaper_device("通用（1080 × 1920）").key == DEFAULT_WALLPAPER_DEVICE_KEY
    with pytest.raises(ValueError, match="wallpaper-devices"):
        get_wallpaper_device("iphone-99")

    groups = grouped_wallpaper_devices()
    assert [name for name, _ in groups][0] == "通用"
    assert sum(len(items) for _, items in groups) == len(WALLPAPER_DEVICES)


def _wallpaper_options(**overrides) -> ConversionOptions:
    values = dict(
        input_path=Path("input.mp4"),
        output_dir=Path("out"),
        start_time=0.0,
        duration=3.0,
        cover_time=1.5,
        lock_screen_wallpaper=True,
    )
    values.update(overrides)
    return ConversionOptions(**values)


def test_wallpaper_options_validate_resolution_and_refresh_rate():
    options = _wallpaper_options()
    options.validate(10.0)
    assert options.wallpaper_width == 1080
    assert options.wallpaper_height == 1920
    assert options.wallpaper_fps == 60

    good = _wallpaper_options(
        wallpaper_width=1206, wallpaper_height=2622, wallpaper_fps=120
    )
    good.validate(10.0)

    with pytest.raises(ValueError, match="240~7680"):
        _wallpaper_options(wallpaper_width=1179).validate(10.0)
    with pytest.raises(ValueError, match="60 或 120"):
        _wallpaper_options(wallpaper_fps=90).validate(10.0)
    # 不开锁屏壁纸时不校验这些字段。
    off = _wallpaper_options(
        lock_screen_wallpaper=False, wallpaper_width=1179, wallpaper_fps=90
    )
    off.validate(10.0)


def test_wallpaper_transcode_command_uses_recipe_frames_and_fps():
    info = VideoInfo(10.0, 1080, 1920, 30.0, False)
    from types import SimpleNamespace

    tools = SimpleNamespace(ffmpeg=Path("ffmpeg"), ffprobe=Path("ffprobe"))
    for fps in (60, 120):
        command = build_wallpaper_transcode_command(
            _wallpaper_options(
                wallpaper_width=1206,
                wallpaper_height=2622,
                wallpaper_fps=fps,
            ),
            info,
            tools,
            Path("out.mov"),
            width=1206,
            height=2622,
            fps=fps,
        )
        assert command[command.index("-frames:v") + 1] == str(fps)
        assert command[command.index("-r") + 1] == str(fps)
        video_filter = command[command.index("-vf") + 1]
        assert "crop=1206:2622" in video_filter


def test_cli_parser_accepts_wallpaper_device_and_fps():
    args = build_parser().parse_args(
        [
            "convert",
            "input.mp4",
            "--output",
            "out",
            "--lock-screen-wallpaper",
            "--wallpaper-device",
            "iphone-16-pro",
            "--wallpaper-fps",
            "120",
        ]
    )
    assert args.wallpaper_device == "iphone-16-pro"
    assert args.wallpaper_fps == 120


def test_cli_convert_passes_selected_wallpaper_device_to_options(
    monkeypatch, tmp_path: Path, capsys
):
    captured = {}
    result_dir = tmp_path / "result"
    result_dir.mkdir()
    from livephoto.core.models import OutputBundle

    bundle = OutputBundle(
        result_dir, (), result_dir / "manifest.json", result_dir / "使用说明.txt"
    )

    class FakeConverter:
        def __init__(self, _tools):
            pass

        def convert(self, options, progress=None):
            captured["options"] = options
            return bundle

    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--lock-screen-wallpaper",
            "--wallpaper-device",
            "iphone-16-pro",
            "--json",
        ]
    )
    assert code == 0
    capsys.readouterr()
    options = captured["options"]
    assert options.lock_screen_wallpaper is True
    assert (options.wallpaper_width, options.wallpaper_height) == (1206, 2622)
    # 未显式指定 --wallpaper-fps 时跟随该机型的推荐刷新率（120）。
    assert options.wallpaper_fps == 120


def test_cli_rejects_unknown_wallpaper_device_with_json_error(
    monkeypatch, tmp_path: Path, capsys
):
    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--lock-screen-wallpaper",
            "--wallpaper-device",
            "iphone-404",
            "--json",
        ]
    )
    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert "iphone-404" in payload["error"]
    assert "wallpaper-devices" in payload["error"]


def test_cli_lists_wallpaper_devices(capsys):
    code = main(["wallpaper-devices"])
    output = capsys.readouterr().out
    assert code == 0
    assert "generic" in output
    assert "iphone-16-pro" in output
    assert "1206×2622" in output
    assert "120fps" in output

def test_wallpaper_devices_is_routed_as_cli_command():
    from livephoto.__main__ import CLI_COMMANDS

    assert "wallpaper-devices" in CLI_COMMANDS
