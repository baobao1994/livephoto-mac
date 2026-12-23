# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from pathlib import Path

import pytest

import livephoto.core.models as models
from livephoto.core.models import (
    ConversionOptions,
    cover_is_wallpaper_safe,
    cover_position_ratio,
    OutputBundle,
    VideoInfo,
    aspect_target_size,
    cover_frame_index,
    frame_safe_cover_time,
)


def make_options(**changes):
    values = {
        "input_path": Path("输入.mp4"),
        "output_dir": Path("输出"),
        "start_time": 2.0,
        "duration": 3.0,
        "cover_time": 3.5,
        "mute": False,
        "quality": "balanced",
    }
    values.update(changes)
    return ConversionOptions(**values)


def test_options_accept_valid_clip():
    make_options().validate(8.0)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"start_time": -0.1}, "开始时间"),
        ({"duration": 0.9}, "片段时长"),
        ({"duration": 15.1}, "片段时长"),
        ({"quality": "magic"}, "画质"),
        ({"cover_time": 1.9}, "封面时刻"),
        ({"cover_time": 5.1}, "封面时刻"),
        ({"aspect": "21:9"}, "画面比例"),
    ],
)
def test_options_reject_invalid_values(changes, message):
    with pytest.raises(ValueError, match=message):
        make_options(**changes).validate(8.0)


@pytest.mark.parametrize("duration", [1.0, 5.0, 15.0])
def test_options_accept_longer_clips_now(duration: float):
    make_options(start_time=0.0, duration=duration, cover_time=duration).validate(20.0)


def test_options_reject_a_missing_custom_cover(tmp_path: Path):
    with pytest.raises(ValueError, match="封面图片"):
        make_options(cover_image=tmp_path / "missing.jpg").validate(8.0)


def test_options_accept_an_existing_custom_cover(tmp_path: Path):
    cover = tmp_path / "cover.jpg"
    cover.write_bytes(b"image")
    make_options(cover_image=cover).validate(8.0)


@pytest.mark.parametrize(
    ("aspect", "expected"),
    [
        ("original", (1280, 720)),
        ("1:1", (720, 720)),
        ("9:16", (404, 720)),
        ("16:9", (1280, 720)),
        ("3:4", (540, 720)),
    ],
)
def test_aspect_target_size_crops_without_upscaling(aspect, expected):
    assert aspect_target_size(1280, 720, aspect) == expected


def test_aspect_target_size_accounts_for_non_square_pixels():
    # 4:3 的素材方形化后宽 212、高 120。
    assert aspect_target_size(160, 120, "original", 4 / 3) == (212, 120)


def test_aspect_target_size_never_upscales():
    # 竖屏素材转 16:9 时高度会低于源，不能放大。
    assert aspect_target_size(720, 1280, "16:9") == (720, 404)


def test_frame_safe_cover_time_keeps_normal_covers_and_clamps_the_end():
    assert frame_safe_cover_time(0.0, 3.0, 1.5) == 1.5
    assert frame_safe_cover_time(2.0, 3.0, 4.0) == 4.0
    assert frame_safe_cover_time(2.0, 3.0, 5.0) == pytest.approx(
        5.0 - 1.0 / 30.0
    )


def test_cover_frame_index_points_at_a_frame_that_exists():
    assert cover_frame_index(0.0, 3.0, 1.5) == 45
    assert cover_frame_index(0.0, 3.0, 0.0) == 0
    # 片段起点偏移后，帧号相对片段起点重新计算。
    assert cover_frame_index(1.0, 3.0, 1.5) == 15
    # 拖到片段末尾时落在最后一帧，而不是越界。
    assert cover_frame_index(0.0, 3.0, 3.0) == 89


def test_cover_frame_index_never_exceeds_the_clip():
    for cover in (0.0, 0.5, 1.5, 2.9, 3.0, 5.0):
        index = cover_frame_index(0.0, 3.0, cover)
        assert 0 <= index <= 89


def test_output_bundle_carries_optional_warnings():
    bundle = OutputBundle(
        directory=Path("成品"),
        outputs=(),
        manifest=Path("成品/manifest.json"),
        instructions=Path("成品/使用说明.txt"),
        warnings=("iOS 系统级校验未通过",),
    )
    assert bundle.warnings == ("iOS 系统级校验未通过",)


def test_options_reject_an_unknown_aspect_ratio():
    with pytest.raises(ValueError, match="画面比例"):
        make_options(aspect="21:9").validate(8.0)


def test_cover_position_helpers_flag_unsafe_key_photos():
    # 主照片落在片段中间，前后都有动态，iOS 才肯把它做成锁屏壁纸。
    assert cover_is_wallpaper_safe(0.0, 4.0, 2.0) is True
    # 贴在片段开头或结尾，iOS 会拒绝生成壁纸动画。
    assert cover_is_wallpaper_safe(0.0, 4.0, 0.0) is False
    assert cover_is_wallpaper_safe(0.0, 4.0, 4.0) is False
    assert cover_position_ratio(0.0, 4.0, 2.0) == pytest.approx(0.5)


def test_clip_segment_reuses_time_validation():
    models.ClipSegment(2.0, 3.0, 3.5).validate(8.0)

    with pytest.raises(ValueError, match="超出视频时长"):
        models.ClipSegment(7.0, 2.0, 7.5).validate(8.0)


def test_data_models_keep_paths_and_stream_details():
    info = VideoInfo(duration=6.0, width=1920, height=1080, fps=30.0, has_audio=True)
    photo = Path("成品/IMG_20260718_120000.jpg")
    manifest = Path("成品/manifest.json")
    instructions = Path("成品/使用说明.txt")
    bundle = OutputBundle(
        directory=Path("成品"),
        outputs=(models.OutputFile("iphone_photo", photo),),
        manifest=manifest,
        instructions=instructions,
    )
    assert info.aspect_ratio == pytest.approx(16 / 9)
    assert bundle.by_role("iphone_photo") == photo
    assert bundle.by_role("iphone_video") is None
    assert bundle.files == (photo, manifest, instructions)
    with pytest.raises(AttributeError):
        info.width = 1
