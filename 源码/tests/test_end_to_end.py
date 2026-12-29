# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""真实 FFmpeg 的端到端验证。

这些用例不 mock 转码器：用 FFmpeg 现场生成小尺寸素材，再走完整的
探测 -> 转码 -> 封装 -> 校验 -> manifest 流程，最后用成品校验器复查。
没有可用 FFmpeg 的环境会跳过，而不是失败。
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest
from PIL import ExifTags, Image, ImageChops

from livephoto.core.heic import decode_still_to_png, open_still
from livephoto.core.models import ConversionOptions

from livephoto.core.macos_photos import validate_live_photo_pair
from livephoto.core.pipeline import Converter
from livephoto.core.probe import probe_video
from livephoto.core.tools import Toolchain
from scripts.verify_bundle import verify_bundle


@pytest.fixture(scope="session")
def tools() -> Toolchain:
    try:
        return Toolchain.discover()
    except RuntimeError:
        pytest.skip("本机没有可用的 FFmpeg")


def encode_source(
    tools: Toolchain,
    output: Path,
    *,
    duration: float = 1.2,
    size: str = "160x120",
    audio: bool = False,
    sar: str | None = None,
) -> Path:
    command = [
        str(tools.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={size}:rate=30:duration={duration}",
    ]
    if audio:
        command.extend(
            ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}"]
        )
    if sar:
        command.extend(["-vf", f"setsar={sar}"])
    command.extend(["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p"])
    if audio:
        command.extend(["-c:a", "aac", "-shortest"])
    else:
        command.append("-an")
    command.append(str(output))
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if result.returncode != 0:
        pytest.skip(f"本机 FFmpeg 无法生成测试素材：{result.stderr[-500:]}")
    return output


def convert(
    tools: Toolchain,
    source: Path,
    output: Path,
    **overrides: object,
):
    values: dict[str, object] = {
        "start_time": 0.0,
        "duration": 1.0,
        "cover_time": 0.5,
        "mute": False,
        "quality": "fast",
    }
    values.update(overrides)
    options = ConversionOptions(input_path=source, output_dir=output, **values)
    return Converter(tools).convert(options)


def manifest_of(bundle) -> dict[str, object]:
    return json.loads(bundle.manifest.read_text(encoding="utf-8"))


def test_silent_source_bundle_passes_verification(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "silent.mp4")
    bundle = convert(tools, source, tmp_path / "out")

    report = verify_bundle(bundle.directory)
    manifest = manifest_of(bundle)

    assert report["asset_id"]
    assert manifest["video"]["has_audio"] is False
    assert report["apple_still_time"] == pytest.approx(0.5, abs=0.02)
    assert not list((tmp_path / "out").glob(".livephoto-*"))


def test_audio_is_kept_unless_muted(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "audible.mp4", duration=1.5, audio=True)

    kept = convert(
        tools,
        source,
        tmp_path / "kept",
        duration=1.0,
        cover_time=0.5,
    )
    muted = convert(
        tools,
        source,
        tmp_path / "muted",
        duration=1.0,
        cover_time=0.5,
        mute=True,
    )

    assert probe_video(kept.by_role("iphone_video"), tools).has_audio is True
    assert probe_video(muted.by_role("iphone_video"), tools).has_audio is False
    verify_bundle(kept.directory)
    verify_bundle(muted.directory)


def test_min_and_max_clip_lengths(tools: Toolchain, tmp_path: Path):
    one = encode_source(tools, tmp_path / "one.mp4", duration=1.0)
    five = encode_source(tools, tmp_path / "five.mp4", duration=5.0)

    short_bundle = convert(
        tools,
        one,
        tmp_path / "short",
        duration=1.0,
        cover_time=0.5,
    )
    long_bundle = convert(
        tools,
        five,
        tmp_path / "long",
        duration=5.0,
        cover_time=2.5,
    )

    assert probe_video(short_bundle.by_role("iphone_video"), tools).duration == pytest.approx(
        1.0, abs=0.05
    )
    assert probe_video(long_bundle.by_role("iphone_video"), tools).duration == pytest.approx(
        5.0, abs=0.05
    )
    verify_bundle(short_bundle.directory)
    verify_bundle(long_bundle.directory)


def test_cover_at_clip_end_is_encodable(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "three.mp4", duration=3.0)
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        duration=3.0,
        cover_time=3.0,
    )

    report = verify_bundle(bundle.directory)
    assert report["apple_still_time"] == pytest.approx(3.0 - 1.0 / 30.0, abs=0.02)


def test_anamorphic_source_gets_square_pixels(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "anamorphic.mp4", sar="4/3")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
    )

    with open_still(bundle.by_role("iphone_photo")) as image:
        assert image.size == (212, 120)
    video = probe_video(bundle.by_role("iphone_video"), tools)
    assert (video.width, video.height) == (212, 120)


def test_verify_bundle_rejects_tampered_output(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "silent.mp4")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
    )
    photo = bundle.by_role("iphone_photo")
    with photo.open("ab") as stream:
        stream.write(b"tampered")

    with pytest.raises(ValueError, match="哈希或大小不匹配"):
        verify_bundle(bundle.directory)


def test_verify_bundle_rejects_a_truncated_video(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "silent.mp4")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
    )
    video = bundle.by_role("iphone_video")
    original = video.read_bytes()
    video.write_bytes(original[: int(len(original) * 0.6)])

    manifest = manifest_of(bundle)
    for record in manifest["files"]:
        if record["role"] == "iphone_video":
            payload = video.read_bytes()
            record["size"] = len(payload)
            record["sha256"] = hashlib.sha256(payload).hexdigest()
    bundle.manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 截断的视频在解析阶段就会被拦下——错误信息比解码失败更具体。
    with pytest.raises(ValueError, match="超出文件边界|无法完整解码"):
        verify_bundle(bundle.directory)


def test_verify_bundle_rejects_wrong_cover_time(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "silent.mp4")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
    )
    manifest = manifest_of(bundle)
    manifest["options"]["cover_time"] = 1.0
    bundle.manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="封面时刻"):
        verify_bundle(bundle.directory)


@pytest.mark.skipif(sys.platform != "darwin", reason="使用 Apple PHLivePhoto 校验")
def test_apple_pair_is_valid_to_apple_livephoto_parser(
    tools: Toolchain, tmp_path: Path
):
    source = encode_source(tools, tmp_path / "silent.mp4")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
    )

    size = validate_live_photo_pair(
        bundle.by_role("iphone_photo"), bundle.by_role("iphone_video")
    )

    assert size == "160x120"


def extract_video_frame(tools: Toolchain, video: Path, index: int, output: Path) -> Path:
    """按帧号从成品视频里抽出一帧。"""
    command = [
        str(tools.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video),
        "-vf",
        f"select=eq(n\\,{index})",
        "-frames:v",
        "1",
        "-update",
        "1",
        str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        pytest.fail(f"无法从成品视频抽取第 {index} 帧：{result.stderr[-300:]}")
    return output


def mean_error(left: Image.Image, right: Image.Image) -> float:
    """两张图的平均像素差，用来量化"是不是同一帧"。"""
    difference = ImageChops.difference(left, right).convert("L")
    histogram = difference.histogram()
    total = sum(index * count for index, count in enumerate(histogram))
    return total / (left.size[0] * left.size[1])


def test_cover_picture_is_the_very_frame_the_movie_freezes_on(
    tools: Toolchain, tmp_path: Path
):
    source = encode_source(tools, tmp_path / "src.mp4", duration=2.0, size="160x120")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        duration=2.0,
        cover_time=1.0,
    )

    frozen = extract_video_frame(tools, bundle.by_role("iphone_video"), 30, tmp_path / "frozen.png")
    neighbour = extract_video_frame(tools, bundle.by_role("iphone_video"), 31, tmp_path / "next.png")

    # 静图可能是 HEIC（Pillow 读不了），先解码成 PNG 再比像素。
    cover_png = decode_still_to_png(
        bundle.by_role("iphone_photo"), tmp_path / "cover.png"
    )
    with Image.open(cover_png) as cover:
        cover_rgb = cover.convert("RGB")
        with Image.open(frozen) as frozen_image:
            error = mean_error(cover_rgb, frozen_image.convert("RGB"))
        with Image.open(neighbour) as next_image:
            neighbour_error = mean_error(cover_rgb, next_image.convert("RGB"))

    # 封面必须就是定格的那一帧；相邻帧要明显不同，否则说明对齐是巧合。
    assert error < 10.0
    assert neighbour_error > error * 3


def test_capture_time_and_location_from_the_source_reach_the_cover(
    tools: Toolchain, tmp_path: Path
):
    source = encode_source(tools, tmp_path / "src.mp4", duration=1.5)
    tagged = tmp_path / "tagged.mp4"
    result = subprocess.run(
        [
            str(tools.ffmpeg),
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-c",
            "copy",
            "-metadata",
            "creation_time=2023-05-06T07:08:09Z",
            "-metadata",
            "location=+37.3317-122.0307/",
            str(tagged),
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr[-300:]

    bundle = convert(
        tools,
        tagged,
        tmp_path / "out",
        duration=1.0,
        cover_time=0.5,
    )
    expected = (
        datetime.fromisoformat("2023-05-06T07:08:09+00:00")
        .astimezone()
        .strftime("%Y:%m:%d %H:%M:%S")
    )

    with open_still(bundle.by_role("iphone_photo")) as image:
        exif = image.getexif()
        exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
        gps = exif.get_ifd(ExifTags.IFD.GPSInfo)

    assert exif[0x0132] == expected
    assert exif_ifd[0x9003] == expected
    assert exif_ifd[0x9004] == expected
    assert gps[0x0001] == "N"
    assert gps[0x0003] == "W"


def test_a_source_without_capture_time_does_not_get_a_made_up_one(
    tools: Toolchain, tmp_path: Path
):
    source = encode_source(tools, tmp_path / "plain.mp4", duration=1.5)
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        duration=1.0,
        cover_time=0.5,
    )

    with open_still(bundle.by_role("iphone_photo")) as image:
        exif = image.getexif()

    assert 0x0132 not in exif


def test_a_lock_screen_wallpaper_bundle_passes_verification(
    tools: Toolchain, tmp_path: Path
):
    encoders = subprocess.run(
        [str(tools.ffmpeg), "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
    ).stdout
    if "libx265" not in encoders:
        pytest.skip("本机 FFmpeg 没有 libx265，无法生成壁纸档")
    source = encode_source(tools, tmp_path / "src.mp4", duration=1.2, size="160x120")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        duration=1.0,
        lock_screen_wallpaper=True,
    )

    manifest = manifest_of(bundle)
    names = {item["role"]: item["name"] for item in manifest["files"]}
    assert "wallpaper_photo" in names and "wallpaper_video" in names
    assert manifest["options"]["lock_screen_wallpaper"] is True
    # 壁纸档也会生成自己的 .pvt 配对目录，直接整包隔空投送即可。
    assert (bundle.directory / "src_锁屏壁纸.pvt").is_dir()
    assert manifest["pvt_packages"] == ["src.pvt", "src_锁屏壁纸.pvt"]

    result = verify_bundle(bundle.directory)
    wallpaper = result["wallpaper"]
    assert wallpaper["size"] == "1080x1920"
    assert wallpaper["frames"] == 60
    assert wallpaper["codec"] == "HEVC(hvc1)"
    # 壁纸档必须是独立资产，不能和主配对复用标识。
    assert wallpaper["asset_id"] != result["asset_id"]



def test_a_120fps_phone_sized_wallpaper_bundle_passes_verification(
    tools: Toolchain, tmp_path: Path
):
    """自定义分辨率 + 120fps 走完整管线，校验报告应读到新配方。"""
    encoders = subprocess.run(
        [str(tools.ffmpeg), "-hide_banner", "-encoders"],
        capture_output=True,
        text=True,
    ).stdout
    if "libx265" not in encoders:
        pytest.skip("本机 FFmpeg 没有 libx265，无法生成壁纸档")
    source = encode_source(tools, tmp_path / "src.mp4", duration=1.2, size="160x120")
    bundle = convert(
        tools,
        source,
        tmp_path / "out-120",
        duration=1.0,
        lock_screen_wallpaper=True,
        wallpaper_width=240,
        wallpaper_height=320,
        wallpaper_fps=120,
    )

    manifest = manifest_of(bundle)
    assert manifest["options"]["wallpaper_width"] == 240
    assert manifest["options"]["wallpaper_height"] == 320
    assert manifest["options"]["wallpaper_fps"] == 120

    result = verify_bundle(bundle.directory)
    wallpaper = result["wallpaper"]
    assert wallpaper["size"] == "240x320"
    assert wallpaper["frames"] == 120
    assert wallpaper["fps"] == 120
    assert wallpaper["codec"] == "HEVC(hvc1)"
