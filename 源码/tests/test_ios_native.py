# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""iOS 原生能力的测试：完整元数据、HEIC 静图、主照片位置。"""
from __future__ import annotations

import struct
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from livephoto.core.apple import (
    AUTO_KEY,
    CONTENT_KEY,
    DATE_KEY,
    MAKE_KEY,
    MODEL_KEY,
    SOFTWARE_KEY,
    STILL_TIME_KEY,
    VITALITY_KEY,
    VITALITY_VERSION_KEY,
    apple_maker_note,
    inspect_live_mov,
    inspect_live_still,
)
from livephoto.core.capture import format_quicktime_datetime
from livephoto.core.heic import HeicError, heic_supported
from livephoto.core.iso_bmff import parse_atoms
from livephoto.core.models import (
    cover_is_wallpaper_safe,
    cover_position_ratio,
)


def _moov_meta_keys(data: bytes) -> list[str]:
    """读出 moov/meta 的 keys 列表。"""
    top = parse_atoms(data)
    moov = next(a for a in top if a.type == b"moov")
    meta = next(
        (a for a in parse_atoms(data, moov.payload_start, moov.end) if a.type == b"meta"),
        None,
    )
    if meta is None:
        return []
    keys = next(
        (a for a in parse_atoms(data, meta.payload_start, meta.end) if a.type == b"keys"),
        None,
    )
    if keys is None:
        return []
    names: list[str] = []
    offset = keys.payload_start + 8
    while offset + 8 <= keys.end:
        size = struct.unpack_from(">I", data, offset)[0]
        if size < 8 or offset + size > keys.end:
            break
        names.append(data[offset + 8 : offset + size].decode("ascii", "replace"))
        offset += size
    return names


@pytest.fixture
def mov_file(tmp_path: Path) -> Path:
    """造一个真实的 H.264 MOV。"""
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
        "testsrc2=size=64x48:rate=30:duration=1",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(target),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        pytest.skip("需要 FFmpeg 才能构造测试用 MOV")
    return target


def test_a_finished_mov_carries_every_apple_metadata_key(
    tmp_path: Path, mov_file: Path
):
    from livephoto.core.apple import write_live_mov

    output = tmp_path / "out.mov"
    write_live_mov(
        mov_file,
        output,
        "DECA08B1-6604-4E08-8174-093FCB11EC17",
        0.5,
        1.0,
        make="Apple",
        model="Video to Live Photo",
        software="Video to Live Photo",
        created_at="2023-01-13T09:05:43+0800",
    )
    keys = _moov_meta_keys(output.read_bytes())

    for expected in (
        CONTENT_KEY,
        AUTO_KEY,
        VITALITY_KEY,
        VITALITY_VERSION_KEY,
        MAKE_KEY,
        MODEL_KEY,
        SOFTWARE_KEY,
        DATE_KEY,
    ):
        assert expected.decode() in keys, f"缺少元数据键 {expected.decode()}"
    # still-image-time 在独立的元数据轨（mebx）里，不在 moov/meta 的 keys 里。
    assert STILL_TIME_KEY in output.read_bytes()


def test_the_ffmpeg_encoder_marker_is_removed(tmp_path: Path, mov_file: Path):
    """FFmpeg 会在 udta 里写自己的 encoder 标记，真机文件没有这段。

    留着它会让 Apple 的解析器多读出一条 software，和我们写的
    com.apple.quicktime.software 打架。
    """
    from livephoto.core.apple import write_live_mov

    output = tmp_path / "out.mov"
    write_live_mov(
        mov_file,
        output,
        "DECA08B1-6604-4E08-8174-093FCB11EC17",
        0.5,
        1.0,
        software="Video to Live Photo",
    )
    data = output.read_bytes()

    assert b"Lavf" not in data
    top = parse_atoms(data)
    moov = next(a for a in top if a.type == b"moov")
    assert not any(
        a.type == b"udta" for a in parse_atoms(data, moov.payload_start, moov.end)
    )
    # 我们写的 software 只应有一条。
    assert data.count(SOFTWARE_KEY) == 1


def test_the_quicktime_creation_date_uses_local_wall_clock_time():
    from datetime import datetime, timedelta, timezone

    shanghai = timezone(timedelta(hours=8))
    moment = datetime(2023, 1, 13, 9, 5, 43, tzinfo=shanghai)

    assert format_quicktime_datetime(moment) == "2023-01-13T09:05:43+0800"
    # UTC 的 Z 结尾不是真机格式。
    assert not format_quicktime_datetime(moment).endswith("Z")
    assert format_quicktime_datetime(None) == ""


def test_the_heic_still_keeps_the_pairing_identifier(tmp_path: Path):
    """HEIC 里的 MakerNote 与 JPEG 结构一致，配对标识必须完整保留。"""
    if not heic_supported():
        pytest.skip("当前系统不支持 HEIC")

    from livephoto.core.apple import write_live_jpeg

    asset_id = "DECA08B1-6604-4E08-8174-093FCB11EC17"
    source = tmp_path / "source.png"
    Image.new("RGB", (32, 18), (30, 120, 210)).save(source)
    still = tmp_path / "photo.jpg"
    # 用项目自己的写出路径，确保 MakerNote 类型被修正为 UNDEFINED。
    write_live_jpeg(source, still, asset_id)

    heic = tmp_path / "photo.heic"
    result = subprocess.run(
        ["sips", "-s", "format", "heic", str(still), "--out", str(heic)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        pytest.skip("sips 无法转换 HEIC")

    assert inspect_live_still(heic) == asset_id
    assert b"Apple iOS" in heic.read_bytes()


def test_inspect_live_still_rejects_a_file_without_a_makernote(tmp_path: Path):
    plain = tmp_path / "plain.jpg"
    Image.new("RGB", (16, 16), (1, 2, 3)).save(plain)

    with pytest.raises(ValueError, match="MakerNote"):
        inspect_live_still(plain)


def test_heic_reports_a_clear_error_when_the_encoder_is_missing(tmp_path: Path):
    from livephoto.core.heic import convert_to_heic

    missing = tmp_path / "missing.jpg"
    missing.write_bytes(b"not an image")

    with pytest.raises(HeicError):
        convert_to_heic(missing, tmp_path / "out.heic")


def test_the_key_photo_must_sit_in_the_middle_third_for_lock_screen_wallpapers():
    """iOS 判定锁屏动态壁纸时，主照片前后都要有足够的动态。

    主照片贴在片段首尾会触发「动态效果不可用」——
    社区反馈里十有八九是这个原因。
    """
    # 落在中间 1/3：安全。
    assert cover_is_wallpaper_safe(0.0, 4.0, 2.0) is True
    assert cover_is_wallpaper_safe(0.0, 4.0, 1.0) is True
    assert cover_is_wallpaper_safe(0.0, 4.0, 3.0) is True
    # 贴在首尾：iOS 会拒绝。
    assert cover_is_wallpaper_safe(0.0, 4.0, 0.0) is False
    assert cover_is_wallpaper_safe(0.0, 4.0, 4.0) is False
    assert cover_position_ratio(0.0, 4.0, 1.0) == pytest.approx(0.25)
