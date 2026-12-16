# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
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
from pathlib import Path

import pytest
from PIL import Image

from livephoto.core.models import OUTPUT_TARGETS, TARGET_ORDER, ConversionOptions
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
        "targets": OUTPUT_TARGETS,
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

    assert report["targets"] == list(TARGET_ORDER)
    assert manifest["video"]["has_audio"] is False
    assert report["apple_still_time"] == pytest.approx(0.5, abs=0.02)
    assert report["vivo_image_time"] == 15
    assert report["android_video_length"] > 0
    assert not list((tmp_path / "out").glob(".livephoto-*"))


def test_audio_is_kept_unless_muted(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "audible.mp4", duration=1.5, audio=True)

    kept = convert(
        tools,
        source,
        tmp_path / "kept",
        duration=1.0,
        cover_time=0.5,
        targets=frozenset({"windows"}),
    )
    muted = convert(
        tools,
        source,
        tmp_path / "muted",
        duration=1.0,
        cover_time=0.5,
        mute=True,
        targets=frozenset({"windows"}),
    )

    assert probe_video(kept.by_role("windows_video"), tools).has_audio is True
    assert probe_video(muted.by_role("windows_video"), tools).has_audio is False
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
        targets=frozenset({"windows"}),
    )
    long_bundle = convert(
        tools,
        five,
        tmp_path / "long",
        duration=5.0,
        cover_time=2.5,
        targets=frozenset({"windows"}),
    )

    assert probe_video(short_bundle.by_role("windows_video"), tools).duration == pytest.approx(
        1.0, abs=0.05
    )
    assert probe_video(long_bundle.by_role("windows_video"), tools).duration == pytest.approx(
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
        targets=frozenset({"iphone", "vivo"}),
    )

    report = verify_bundle(bundle.directory)
    assert report["apple_still_time"] == pytest.approx(3.0 - 1.0 / 30.0, abs=0.02)
    assert report["vivo_image_time"] == 89


def test_anamorphic_source_gets_square_pixels(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "anamorphic.mp4", sar="4/3")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        targets=frozenset({"iphone", "windows"}),
    )

    with Image.open(bundle.by_role("iphone_photo")) as image:
        assert image.size == (212, 120)
    video = probe_video(bundle.by_role("windows_video"), tools)
    assert (video.width, video.height) == (212, 120)


def test_verify_bundle_rejects_tampered_output(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "silent.mp4")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        targets=frozenset({"windows"}),
    )
    photo = bundle.by_role("windows_photo")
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
        targets=frozenset({"windows"}),
    )
    video = bundle.by_role("windows_video")
    original = video.read_bytes()
    video.write_bytes(original[: int(len(original) * 0.6)])

    manifest = manifest_of(bundle)
    for record in manifest["files"]:
        if record["role"] == "windows_video":
            payload = video.read_bytes()
            record["size"] = len(payload)
            record["sha256"] = hashlib.sha256(payload).hexdigest()
    bundle.manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="无法完整解码"):
        verify_bundle(bundle.directory)


def test_verify_bundle_rejects_wrong_cover_time(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "silent.mp4")
    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        targets=frozenset({"iphone"}),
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
        targets=frozenset({"iphone"}),
    )

    size = validate_live_photo_pair(
        bundle.by_role("iphone_photo"), bundle.by_role("iphone_video")
    )

    assert size == "160x120"
