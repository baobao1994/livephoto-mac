# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""锁屏动态壁纸档的测试。"""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from livephoto.core.apple_wallpaper import (
    INFO_SAMPLE_COUNT,
    INFO_SAMPLES_PER_CHUNK,
    INFO_SAMPLE_DELTA,
    INFO_TIMESCALE,
    LIVE_PHOTO_INFO_KEY,
    LIVE_PHOTO_INFO_SAMPLE,
    STILL_EMPTY_EDIT,
    STILL_IMAGE_TIME_KEY,
    STILL_IMAGE_TRANSFORM_KEY,
    WALLPAPER_FRAME_COUNT,
    WALLPAPER_FPS,
    WALLPAPER_MVHD_DURATION,
    WALLPAPER_TIMESCALE,
    WALLPAPER_VIDEO_MDHD_DURATION,
    WALLPAPER_VIDEO_STTS,
    info_payload,
    still_image_sample,
    write_wallpaper_mov,
)
from livephoto.core.iso_bmff import parse_atoms


ASSET_ID = "DECA08B1-6604-4E08-8174-093FCB11EC17"


def _children(content: bytes) -> list:
    return parse_atoms(content, 0, len(content))


def _find(content: bytes, kind: bytes) -> bytes | None:
    for child in _children(content):
        if child.type == kind:
            return content[child.payload_start : child.end]
    return None


def _tracks(data: bytes) -> list[bytes]:
    top = parse_atoms(data)
    moov = next(item for item in top if item.type == b"moov")
    moov_content = data[moov.payload_start : moov.end]
    return [
        moov_content[child.payload_start : child.end]
        for child in _children(moov_content)
        if child.type == b"trak"
    ]


@pytest.fixture
def hevc_video(tmp_path: Path) -> Path:
    """造一个符合锁屏壁纸要求的视频：HEVC(hvc1)、60fps、60 帧。"""
    target = tmp_path / "clip.mp4"
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=1080x1920:rate=60:duration=1",
        "-frames:v",
        str(WALLPAPER_FRAME_COUNT),
        "-c:v",
        "libx265",
        "-tag:v",
        "hvc1",
        "-bf",
        "0",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(WALLPAPER_FPS),
        "-an",
        str(target),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        pytest.skip("需要 FFmpeg 与 HEVC 编码器")
    return target


def test_the_recipe_constants_match_the_wallpaper_specification():
    assert WALLPAPER_TIMESCALE == 600
    assert WALLPAPER_FPS == 60
    assert WALLPAPER_FRAME_COUNT == 60
    assert WALLPAPER_VIDEO_MDHD_DURATION == 620
    assert WALLPAPER_MVHD_DURATION == 630
    assert WALLPAPER_VIDEO_STTS == ((59, 10), (1, 30))
    assert INFO_TIMESCALE == 60_000
    assert INFO_SAMPLE_COUNT == 60
    assert INFO_SAMPLE_DELTA == 1_000
    assert INFO_SAMPLES_PER_CHUNK == 30
    # 主照片落在 0.5 秒处（片段正中），前后都有动态。
    assert STILL_EMPTY_EDIT == 300
    assert len(LIVE_PHOTO_INFO_SAMPLE) == 144


def test_the_still_sample_matches_the_native_105_byte_layout():
    sample = still_image_sample(1080, 1920)
    assert len(sample) == 105
    # 第一条记录：still-image-time，值 -1
    assert sample[0:4] == b"\x00\x00\x00\x09"
    assert sample[8] == 0xFF
    # 第三条记录：参考宽高
    import struct

    assert struct.unpack(">ff", sample[97:105]) == (1080.0, 1920.0)


def test_the_info_payload_repeats_the_sample_sixty_times():
    payload = info_payload()
    assert len(payload) == 144 * 60
    assert payload[:144] == payload[144:288]


def test_a_wallpaper_mov_carries_both_metadata_tracks(
    tmp_path: Path, hevc_video: Path
):
    output = tmp_path / "wallpaper.mov"
    write_wallpaper_mov(hevc_video, output, ASSET_ID, 1080, 1920)

    data = output.read_bytes()
    tracks = _tracks(data)
    # 视频轨 + live-photo-info 轨 + 主照片轨
    assert len(tracks) == 3
    assert LIVE_PHOTO_INFO_KEY in data
    assert STILL_IMAGE_TIME_KEY in data
    assert STILL_IMAGE_TRANSFORM_KEY in data


def test_the_wallpaper_movie_keeps_track_ids_durations_and_drops_the_old_edit_list(
    tmp_path: Path, hevc_video: Path
):
    """视频轨的 tkhd 改写不能写歪：旧实现把 duration 写到了 track_ID 上。"""

    def details(trak: bytes) -> tuple[bytes, int, int, list[bytes]]:
        kinds = [child.type for child in _children(trak)]
        tkhd = _find(trak, b"tkhd")
        assert tkhd is not None and tkhd[0] == 0
        track_id = int.from_bytes(tkhd[12:16], "big")
        duration = int.from_bytes(tkhd[20:24], "big")
        mdia = _find(trak, b"mdia")
        hdlr = _find(mdia, b"hdlr")
        return hdlr[8:12], track_id, duration, kinds

    output = tmp_path / "wallpaper.mov"
    write_wallpaper_mov(hevc_video, output, ASSET_ID, 1080, 1920)

    data = output.read_bytes()
    video, info, still = [details(trak) for trak in _tracks(data)]

    assert video[0] == b"vide"
    assert video[1] == 1
    assert video[2] == WALLPAPER_MVHD_DURATION
    # 原编辑列表按旧时间基算，时间基改成 600 之后必须丢掉。
    assert b"edts" not in video[3]

    # 新增的两条元数据轨接着用 2、3，不能和视频轨撞号。
    assert info[0] == b"meta" and info[1] == 2
    assert info[2] == 630
    assert still[0] == b"meta" and still[1] == 3
    assert still[2] == 301

    moov = next(item for item in parse_atoms(data) if item.type == b"moov")
    mvhd = _find(data[moov.payload_start : moov.end], b"mvhd")
    assert int.from_bytes(mvhd[-4:], "big") == 4


def test_the_video_track_uses_the_wallpaper_timebase(tmp_path: Path, hevc_video: Path):
    output = tmp_path / "wallpaper.mov"
    write_wallpaper_mov(hevc_video, output, ASSET_ID, 1080, 1920)

    data = output.read_bytes()
    tracks = _tracks(data)
    video = tracks[0]
    mdia = _find(video, b"mdia")
    assert mdia is not None
    mdhd = _find(mdia, b"mdhd")
    assert mdhd is not None
    timescale = int.from_bytes(mdhd[12:16], "big")
    duration = int.from_bytes(mdhd[16:20], "big")
    assert timescale == WALLPAPER_TIMESCALE
    assert duration == WALLPAPER_VIDEO_MDHD_DURATION


def test_the_movie_header_uses_the_wallpaper_timebase(
    tmp_path: Path, hevc_video: Path
):
    output = tmp_path / "wallpaper.mov"
    write_wallpaper_mov(hevc_video, output, ASSET_ID, 1080, 1920)

    data = output.read_bytes()
    top = parse_atoms(data)
    moov = next(item for item in top if item.type == b"moov")
    mvhd = _find(data[moov.payload_start : moov.end], b"mvhd")
    assert mvhd is not None
    assert int.from_bytes(mvhd[12:16], "big") == WALLPAPER_TIMESCALE
    assert int.from_bytes(mvhd[16:20], "big") == WALLPAPER_MVHD_DURATION


def test_the_wallpaper_mov_decodes_completely(tmp_path: Path, hevc_video: Path):
    output = tmp_path / "wallpaper.mov"
    write_wallpaper_mov(hevc_video, output, ASSET_ID, 1080, 1920)

    result = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(output),
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr[-300:]
    # 解码过程不能有 dts 乱序的抱怨——那说明时间戳表与帧数对不上。
    assert "non monotonically increasing" not in result.stderr


def test_the_wallpaper_mov_keeps_the_hevc_sample_entry(
    tmp_path: Path, hevc_video: Path
):
    output = tmp_path / "wallpaper.mov"
    write_wallpaper_mov(hevc_video, output, ASSET_ID, 1080, 1920)

    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,codec_tag_string,width,height,r_frame_rate",
            "-of",
            "default=nw=1",
            str(output),
        ],
        capture_output=True,
        text=True,
    )
    assert "codec_name=hevc" in result.stdout
    # Apple 认 hvc1 这个 sample entry，hev1 不行。
    assert "codec_tag_string=hvc1" in result.stdout
    assert "width=1080" in result.stdout
    assert "height=1920" in result.stdout
    assert "r_frame_rate=60/1" in result.stdout
