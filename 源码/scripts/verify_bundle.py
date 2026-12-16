# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image

from livephoto.core.android import inspect_motion_photo
from livephoto.core.apple import inspect_live_jpeg, inspect_live_mov
from livephoto.core.macos_photos import (
    PhotoImportError,
    photos_import_supported,
    validate_live_photo_pair,
)
from livephoto.core.models import OUTPUT_FPS, frame_safe_cover_time
from livephoto.core.probe import probe_video
from livephoto.core.tools import Toolchain, run_capture
from livephoto.core.vivo import verify_vivo_pair


TARGET_ROLES = {
    "iphone": {"iphone_photo", "iphone_video"},
    "android": {"android_motion_photo"},
    "vivo": {"vivo_live_photo_image", "vivo_live_photo_video"},
    "windows": {"windows_photo", "windows_video"},
}


def required_roles(targets: list[str]) -> set[str]:
    unknown = set(targets) - set(TARGET_ROLES)
    if unknown:
        raise ValueError(f"manifest 包含未知目标：{', '.join(sorted(unknown))}")
    roles = {"instructions"}
    for target in targets:
        roles.update(TARGET_ROLES[target])
    return roles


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
    targets = manifest.get("targets")
    if not isinstance(targets, list) or not targets:
        raise ValueError("manifest 未记录有效的输出目标")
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
    expected_roles = required_roles(targets)
    if set(records) != expected_roles:
        raise ValueError("manifest 文件角色与所选目标不一致")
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

    jpeg_id = None
    mov_info = None
    motion_info = None
    vivo_info = None
    embedded = None
    if "iphone" in targets:
        apple_photo = bundle_path(directory, records["iphone_photo"]["name"])
        apple_video = bundle_path(directory, records["iphone_video"]["name"])
        jpeg_id = inspect_live_jpeg(apple_photo)
        mov_info = inspect_live_mov(apple_video)
        if not (jpeg_id == mov_info.asset_id == manifest.get("asset_id")):
            raise ValueError("Apple 配对 UUID 不一致")
        if (
            expected_still is not None
            and abs(mov_info.still_time - expected_still) > 0.05
        ):
            raise ValueError(
                "Apple 封面时刻与转换参数不一致："
                f"{mov_info.still_time:.3f} != {expected_still:.3f}"
            )
        if photos_import_supported():
            try:
                validate_live_photo_pair(apple_photo, apple_video)
            except PhotoImportError as exc:
                raise ValueError(f"Apple Live Photo 校验失败：{exc}") from exc
    if "android" in targets:
        motion_path = bundle_path(directory, records["android_motion_photo"]["name"])
        motion_info = inspect_motion_photo(motion_path)
        motion_data = motion_path.read_bytes()
        embedded = motion_data[motion_info.video_offset :]
        if expected_still is not None:
            expected_us = round(expected_still * 1_000_000)
            # 旧版本未把片段末尾的封面钳到最后一帧，允许一帧以内的历史差异。
            frame_us = 1_000_000 / OUTPUT_FPS
            if abs(motion_info.presentation_timestamp_us - expected_us) > frame_us:
                raise ValueError("Android 封面时间戳与转换参数不一致")
    if "vivo" in targets:
        vivo_photo = bundle_path(directory, records["vivo_live_photo_image"]["name"])
        vivo_video = bundle_path(directory, records["vivo_live_photo_video"]["name"])
        vivo_info = verify_vivo_pair(vivo_photo, vivo_video)
        if vivo_info.live_photo_id != manifest.get("vivo_live_photo_id"):
            raise ValueError("vivo 配对 ID 与 manifest 不一致")
        if expected_still is not None:
            try:
                duration = float(options["duration"])
            except (KeyError, TypeError, ValueError):
                duration = 0.0
            if duration > 0:
                expected_image_time = min(
                    round(expected_still * OUTPUT_FPS),
                    max(0, round(duration * OUTPUT_FPS) - 1),
                )
                if vivo_info.video.image_time != expected_image_time:
                    raise ValueError("vivo 封面帧序号与转换参数不一致")
    if "windows" in targets:
        windows_photo = bundle_path(directory, records["windows_photo"]["name"])
        windows_video = bundle_path(directory, records["windows_video"]["name"])
        if embedded is not None and sha256_bytes(embedded) != sha256_bytes(
            windows_video.read_bytes()
        ):
            raise ValueError("Android 内嵌视频与 Windows MP4 不一致")
        if vivo_info is not None and not vivo_video.read_bytes().startswith(
            windows_video.read_bytes()
        ):
            raise ValueError("vivo MP4 的媒体内容与 Windows MP4 不一致")

    image_roles = {
        "iphone_photo",
        "android_motion_photo",
        "vivo_live_photo_image",
        "windows_photo",
    }
    for role in image_roles.intersection(records):
        path = bundle_path(directory, records[role]["name"])
        with Image.open(path) as image:
            image.load()
            if image.width <= 0 or image.height <= 0:
                raise ValueError(f"图片尺寸无效：{path.name}")

    tools = Toolchain.discover()
    video_paths = [
        bundle_path(directory, records[role]["name"])
        for role in ("iphone_video", "vivo_live_photo_video", "windows_video")
        if role in records
    ]
    temporary_video = None
    temporary_directory = None
    if not video_paths and embedded is not None:
        temporary_directory = tempfile.TemporaryDirectory()
        temporary_video = Path(temporary_directory.name) / "embedded.mp4"
        temporary_video.write_bytes(embedded)
        video_paths.append(temporary_video)
    video_infos = []
    try:
        for path in video_paths:
            video_info = probe_video(path, tools)
            video_infos.append(video_info)
            codec_banner = run_capture(
                [tools.ffmpeg, "-hide_banner", "-i", path], timeout=30
            ).stderr
            if "Video: h264" not in codec_banner:
                raise ValueError(f"输出视频不是预期的 H.264：{path.name}")
            decode = run_capture(
                [
                    tools.ffmpeg,
                    "-v",
                    "error",
                    "-xerror",
                    "-i",
                    path,
                    "-f",
                    "null",
                    "-",
                ],
                timeout=60,
            )
            if decode.returncode != 0:
                lines = [line for line in decode.stderr.strip().splitlines() if line]
                detail = (
                    lines[-1][:200]
                    if lines
                    else f"FFmpeg 退出代码 {decode.returncode}"
                )
                raise ValueError(f"输出视频无法完整解码：{path.name}（{detail}）")
            video_meta = manifest.get("video")
            source_has_audio = (
                video_meta.get("has_audio")
                if isinstance(video_meta, dict)
                else None
            )
            mute = bool(options.get("mute"))
            if source_has_audio is None:
                expect_audio = not mute
            else:
                expect_audio = bool(source_has_audio) and not mute
            if expect_audio and "Audio: aac" not in codec_banner:
                raise ValueError(f"输出视频不是预期的 AAC 音频：{path.name}")
            if (
                not expect_audio
                and source_has_audio is not None
                and "Audio:" in codec_banner
            ):
                raise ValueError(f"输出视频不应包含音频轨：{path.name}")
            if not 1.0 <= video_info.duration <= 5.1:
                raise ValueError(f"输出视频时长不在 Live Photo 范围：{path.name}")
    finally:
        if temporary_directory is not None:
            temporary_directory.cleanup()

    result: dict[str, object] = {
        "targets": targets,
        "verified_files": len(records) + 1,
    }
    if jpeg_id is not None and mov_info is not None:
        result["asset_id"] = jpeg_id
        result["apple_still_time"] = mov_info.still_time
    if motion_info is not None:
        result["android_video_length"] = motion_info.video_length
    if vivo_info is not None:
        result["vivo_live_photo_id"] = vivo_info.live_photo_id
        result["vivo_image_time"] = vivo_info.video.image_time
    if video_infos:
        first = video_infos[0]
        result["video"] = {
            "duration": first.duration,
            "width": first.width,
            "height": first.height,
            "fps": first.fps,
            "has_audio": first.has_audio,
            "codecs": "H.264/AAC" if first.has_audio else "H.264",
        }
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="独立校验动态照片兼容包")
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
