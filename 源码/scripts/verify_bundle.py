# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from livephoto.core.apple import inspect_live_mov, inspect_live_still
from livephoto.core.heic import read_still_size
from livephoto.core.macos_photos import (
    PhotoImportError,
    photos_import_supported,
    validate_live_photo_pair,
)
from livephoto.core.models import frame_safe_cover_time
from livephoto.core.probe import probe_video
from livephoto.core.tools import Toolchain, run_capture


# 成品里必须存在的角色。
REQUIRED_ROLES = {"iphone_photo", "iphone_video", "instructions"}


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def bundle_path(directory: Path, name: object) -> Path:
    """Return a path inside the bundle, rejecting separator/traversal names."""
    if (
        not isinstance(name, str)
        or not name
        or name in {".", ".."}
        or any(separator in name for separator in ("/", "\\", "\x00"))
    ):
        raise ValueError(f"manifest 中的文件名不合法：{name!r}")
    path = directory / name
    if not path.is_file():
        raise ValueError(f"manifest 记录的文件不存在：{name}")
    return path


def load_manifest(directory: Path) -> dict[str, object]:
    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        raise ValueError("目录中缺少 manifest.json")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError("manifest.json 不是有效的 UTF-8 JSON") from exc
    if not isinstance(manifest, dict):
        raise ValueError("manifest.json 顶层必须是对象")
    return manifest


def verify_bundle(directory: Path) -> dict[str, object]:
    manifest = load_manifest(directory)
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("manifest 未记录文件清单")
    records: dict[str, dict[str, object]] = {}
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("manifest 文件清单条目必须是对象")
        role = item.get("role")
        if not isinstance(role, str) or not role:
            raise ValueError("manifest 文件清单缺少角色")
        if role in records:
            raise ValueError(f"manifest 文件角色重复：{role}")
        if not isinstance(item.get("size"), int) or not isinstance(
            item.get("sha256"), str
        ):
            raise ValueError(f"manifest 文件记录不完整：{role}")
        records[role] = item
    if not REQUIRED_ROLES <= set(records):
        missing = ", ".join(sorted(REQUIRED_ROLES - set(records)))
        raise ValueError(f"manifest 缺少必需的文件角色：{missing}")
    for record in records.values():
        path = bundle_path(directory, record["name"])
        data = path.read_bytes()
        if len(data) != record["size"] or sha256_bytes(data) != record["sha256"]:
            raise ValueError(f"哈希或大小不匹配：{path.name}")

    options = manifest.get("options")
    if not isinstance(options, dict):
        options = {}
    expected_still = None
    if {
        "start_time",
        "duration",
        "cover_time",
    } <= options.keys():
        try:
            start_time = float(options["start_time"])
            duration = float(options["duration"])
            cover_time = float(options["cover_time"])
            expected_still = (
                frame_safe_cover_time(start_time, duration, cover_time) - start_time
            )
        except (TypeError, ValueError):
            expected_still = None

    # ---- 配对校验 ----
    still_path = bundle_path(directory, records["iphone_photo"]["name"])
    video_path = bundle_path(directory, records["iphone_video"]["name"])
    still_id = inspect_live_still(still_path)
    mov_info = inspect_live_mov(video_path)
    if not (still_id == mov_info.asset_id == manifest.get("asset_id")):
        raise ValueError("Apple 配对 UUID 不一致")
    if expected_still is not None and abs(mov_info.still_time - expected_still) > 0.05:
        raise ValueError(
            "Apple 封面时刻与转换参数不一致："
            f"{mov_info.still_time:.3f} != {expected_still:.3f}"
        )
    # 静图与视频必须同名——这是配对的前提，主文件名不同系统认不出来。
    if still_path.stem != video_path.stem:
        raise ValueError(
            f"静图与视频主文件名不一致：{still_path.name} / {video_path.name}"
        )
    ios_check = "skipped"
    if photos_import_supported():
        try:
            validate_live_photo_pair(still_path, video_path)
            ios_check = "passed"
        except PhotoImportError as exc:
            raise ValueError(f"Apple Live Photo 校验失败：{exc}") from exc

    # ---- 静图尺寸 ----
    still_format = manifest.get("still_format")
    if still_format == "heic" and still_path.suffix.lower() != ".heic":
        raise ValueError("manifest 声称是 HEIC，但文件名不是 .heic")
    still_width, still_height = read_still_size(still_path)
    if still_width <= 0 or still_height <= 0:
        raise ValueError(f"图片尺寸无效：{still_path.name}")
    still_size = (still_width, still_height)

    # ---- 视频校验 ----
    tools = Toolchain.discover()
    video_info = probe_video(video_path, tools)
    codec_banner = run_capture(
        [tools.ffmpeg, "-hide_banner", "-i", video_path], timeout=30
    ).stderr
    if "Video: h264" not in codec_banner:
        raise ValueError(f"输出视频不是预期的 H.264：{video_path.name}")
    decode = run_capture(
        [
            tools.ffmpeg,
            "-v",
            "error",
            "-xerror",
            "-i",
            video_path,
            "-f",
            "null",
            "-",
        ],
        timeout=60,
    )
    if decode.returncode != 0:
        lines = [line for line in decode.stderr.strip().splitlines() if line]
        detail = lines[-1][:200] if lines else f"FFmpeg 退出代码 {decode.returncode}"
        raise ValueError(f"输出视频无法完整解码：{video_path.name}（{detail}）")
    video_meta = manifest.get("video")
    source_has_audio = (
        video_meta.get("has_audio") if isinstance(video_meta, dict) else None
    )
    mute = bool(options.get("mute"))
    if source_has_audio is None:
        expect_audio = not mute
    else:
        expect_audio = bool(source_has_audio) and not mute
    if expect_audio and "Audio: aac" not in codec_banner:
        raise ValueError(f"输出视频不是预期的 AAC 音频：{video_path.name}")
    if (
        not expect_audio
        and source_has_audio is not None
        and "Audio:" in codec_banner
    ):
        raise ValueError(f"输出视频不应包含音频轨：{video_path.name}")
    if not 1.0 <= video_info.duration <= 15.1:
        raise ValueError(f"输出视频时长不在 Live Photo 范围：{video_path.name}")

    # 静图与视频的显示比例必须一致，否则 iOS 会把静图拉伸变形。
    if still_size != (video_info.width, video_info.height):
        raise ValueError(
            f"静图与视频尺寸不一致：静图 {still_size[0]}x{still_size[1]}，"
            f"视频 {video_info.width}x{video_info.height}"
        )

    result: dict[str, object] = {
        "asset_id": still_id,
        "apple_still_time": mov_info.still_time,
        "still_format": still_format or still_path.suffix.lstrip(".").lower(),
        "still_size": f"{still_size[0]}x{still_size[1]}",
        "ios_system_check": ios_check,
        "verified_files": len(records),
    }
    result["video"] = {
        "duration": video_info.duration,
        "width": video_info.width,
        "height": video_info.height,
        "fps": video_info.fps,
        "has_audio": video_info.has_audio,
        "codecs": "H.264/AAC" if video_info.has_audio else "H.264",
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="独立校验实况照片成品")
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        result = verify_bundle(args.directory)
    except (OSError, ValueError) as exc:
        print(f"校验失败：{exc}", file=sys.stderr)
        raise SystemExit(1) from exc
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
