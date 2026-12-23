# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""配对资产包、硬件解码、体积上限与磁盘预检的回归测试。"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from livephoto.core.apple_pvt import (
    METADATA_PLIST,
    pvt_directory_name,
    write_pvt,
    zip_pvt,
)
from livephoto.core.tools import Toolchain, detect_hwaccel
from livephoto.core.transcode import (
    build_cover_image_command,
    build_transcode_command,
    build_video_filter,
)
from livephoto.core.models import VideoInfo


def tools() -> Toolchain:
    return Toolchain(Path("tools/ffmpeg"), Path("tools/ffprobe"))


def test_pvt_directory_holds_the_pair_and_the_metadata_plist(tmp_path: Path):
    still = tmp_path / "照片.jpg"
    still.write_bytes(b"still")
    movie = tmp_path / "照片.mov"
    movie.write_bytes(b"movie")
    target = tmp_path / pvt_directory_name("照片")

    write_pvt(target, still, movie)

    assert target.is_dir()
    assert (target / "照片.jpg").read_bytes() == b"still"
    assert (target / "照片.mov").read_bytes() == b"movie"
    plist = (target / "metadata.plist").read_text(encoding="utf-8")
    assert plist == METADATA_PLIST
    assert "PFVideoComplementMetadataVersionKey" in plist


def test_pvt_rejects_mismatched_or_missing_files(tmp_path: Path):
    still = tmp_path / "a.jpg"
    still.write_bytes(b"still")
    movie = tmp_path / "b.mov"
    movie.write_bytes(b"movie")

    with pytest.raises(ValueError, match="同名"):
        write_pvt(tmp_path / "out.pvt", still, movie)
    with pytest.raises(ValueError, match="不存在"):
        write_pvt(tmp_path / "out.pvt", still, tmp_path / "a.mov")


def test_pvt_zip_keeps_the_folder_name(tmp_path: Path):
    still = tmp_path / "照片.jpg"
    still.write_bytes(b"still")
    movie = tmp_path / "照片.mov"
    movie.write_bytes(b"movie")
    bundle = tmp_path / pvt_directory_name("照片")
    write_pvt(bundle, still, movie)

    archive = zip_pvt(bundle, tmp_path / "照片.zip")

    import zipfile

    with zipfile.ZipFile(archive) as zf:
        names = zf.namelist()
    assert "照片.pvt/照片.jpg" in names
    assert "照片.pvt/metadata.plist" in names


def test_detect_hwaccel_honours_the_environment_override(monkeypatch):
    monkeypatch.setenv("LIVEPHOTO_HWACCEL", "off")
    assert detect_hwaccel(Path("tools/ffmpeg")) is None
    monkeypatch.setenv("LIVEPHOTO_HWACCEL", "cuda")
    assert detect_hwaccel(Path("tools/ffmpeg")) == "cuda"


def test_detect_hwaccel_never_breaks_when_the_binary_cannot_run(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("LIVEPHOTO_HWACCEL", raising=False)
    broken = tmp_path / "ffmpeg"
    broken.write_bytes(b"not an executable")
    assert detect_hwaccel(broken) is None


def test_transcode_command_can_use_hardware_decoding():
    options = _options()
    info = VideoInfo(6.0, 1280, 720, 30.0, True)
    command = build_transcode_command(
        options, info, tools(), Path("out.mp4"), hwaccel="videotoolbox"
    )
    assert command[command.index("-hwaccel") + 1] == "videotoolbox"
    # 硬件解码参数必须落在输入之前，否则对输入无效。
    assert command.index("-hwaccel") < command.index("-i")


def test_transcode_command_omits_hardware_decoding_by_default():
    options = _options()
    info = VideoInfo(6.0, 1280, 720, 30.0, True)
    command = build_transcode_command(options, info, tools(), Path("out.mp4"))
    assert "-hwaccel" not in command


def test_cover_image_command_reuses_the_video_filter(tmp_path: Path):
    info = VideoInfo(6.0, 1280, 720, 30.0, True)
    video_filter = build_video_filter("9:16", info)
    command = build_cover_image_command(
        tools(), tmp_path / "cover.jpg", video_filter, tmp_path / "out.png"
    )
    assert command[command.index("-vf") + 1] == video_filter
    assert command[command.index("-c:v") + 1] == "png"
    assert command[command.index("-frames:v") + 1] == "1"


def test_video_filter_crops_to_the_requested_aspect():
    info = VideoInfo(6.0, 1280, 720, 30.0, True)
    video_filter = build_video_filter("9:16", info)
    assert "crop=404:720" in video_filter
    assert video_filter.endswith("setsar=1")


def test_video_filter_locks_the_original_ratio_to_the_source_size():
    info = VideoInfo(6.0, 1280, 720, 30.0, True)
    video_filter = build_video_filter("original", info)
    # 即便保持原比例也必须锁死尺寸：用户自带的封面尺寸和视频往往不同，
    # 两条链必须落到同一尺寸，否则 iOS 会把静图拉伸变形。
    assert "scale=1280:720" in video_filter
    assert "crop=1280:720" in video_filter


def _options():
    from livephoto.core.models import ConversionOptions

    return ConversionOptions(
        input_path=Path("输入.mp4"), output_dir=Path("输出"), duration=3.0
    )
