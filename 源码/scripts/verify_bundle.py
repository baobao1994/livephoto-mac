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
from livephoto.core.camera_template import LIVE_PHOTO_INFO_KEYS_ATOM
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


# 锁屏动态壁纸档的默认参数：旧清单（无 wallpaper_* 字段）按通用档
# 1080×1920 竖屏、60fps、60 帧、主照片在 0.5 秒处校验。
WALLPAPER_WIDTH = 1080
WALLPAPER_HEIGHT = 1920
WALLPAPER_FPS = 60
WALLPAPER_STILL_TIME = 0.5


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

    if {"wallpaper_photo", "wallpaper_video"} <= set(records):
        try:
            wallpaper_width = int(options.get("wallpaper_width", WALLPAPER_WIDTH))
            wallpaper_height = int(options.get("wallpaper_height", WALLPAPER_HEIGHT))
            wallpaper_fps = int(options.get("wallpaper_fps", WALLPAPER_FPS))
        except (TypeError, ValueError) as exc:
            raise ValueError("manifest 里的壁纸分辨率/刷新率参数无效") from exc
        result["wallpaper"] = _verify_wallpaper(
            directory,
            records,
            tools,
            main_asset_id=still_id,
            width=wallpaper_width,
            height=wallpaper_height,
            fps=wallpaper_fps,
        )
    return result


def _video_frame_count(tools: Toolchain, video: Path) -> int | None:
    if tools.ffprobe is None:
        return None
    probe = run_capture(
        [
            str(tools.ffprobe),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=nb_frames",
            "-of",
            "default=nw=1:nk=1",
            str(video),
        ],
        timeout=30,
    )
    text = probe.stdout.strip()
    return int(text) if probe.returncode == 0 and text.isdigit() else None


def _verify_wallpaper(
    directory: Path,
    records: dict[str, dict[str, object]],
    tools: Toolchain,
    *,
    main_asset_id: str,
    width: int = WALLPAPER_WIDTH,
    height: int = WALLPAPER_HEIGHT,
    fps: int = WALLPAPER_FPS,
) -> dict[str, object]:
    """锁屏动态壁纸档：独立配对 + 机型分辨率 / HEVC(hvc1) / fps 帧 / 主照片居中。"""
    if fps not in (60, 120):
        raise ValueError(f"manifest 里的壁纸刷新率无效：{fps}（只支持 60 或 120）")
    still_path = bundle_path(directory, records["wallpaper_photo"]["name"])
    video_path = bundle_path(directory, records["wallpaper_video"]["name"])
    if still_path.stem != video_path.stem:
        raise ValueError(
            f"壁纸档静图与视频主文件名不一致：{still_path.name} / {video_path.name}"
        )
    still_id = inspect_live_still(still_path)
    mov_info = inspect_live_mov(video_path)
    if still_id != mov_info.asset_id:
        raise ValueError("锁屏壁纸档的配对 UUID 不一致")
    if still_id == main_asset_id:
        raise ValueError("锁屏壁纸档不应复用主配对的资产标识")
    if mov_info.sample_value != -1:
        raise ValueError("锁屏壁纸档的封面定时样本无效")
    if abs(mov_info.still_time - WALLPAPER_STILL_TIME) > 0.02:
        raise ValueError(
            f"锁屏壁纸档的主照片不在片段正中：{mov_info.still_time:.3f} 秒"
        )
    still_size = read_still_size(still_path)
    if still_size != (width, height):
        raise ValueError(
            f"锁屏壁纸档静图尺寸不是 {width}×{height}：{still_size[0]}x{still_size[1]}"
        )
    banner = run_capture(
        [tools.ffmpeg, "-hide_banner", "-i", video_path], timeout=30
    ).stderr
    if "Video: hevc" not in banner or "hvc1" not in banner:
        raise ValueError(f"锁屏壁纸档视频不是 HEVC(hvc1)：{video_path.name}")
    # 真机配方：10-bit Main 10、BT.709，且 live-photo-info 轨带完整 keys 描述。
    if "Main 10" not in banner or "yuv420p10le" not in banner:
        raise ValueError(f"锁屏壁纸档视频不是 10-bit Main 10：{video_path.name}")
    if "bt709" not in banner:
        raise ValueError(f"锁屏壁纸档视频不是 BT.709：{video_path.name}")
    video_bytes = video_path.read_bytes()
    if LIVE_PHOTO_INFO_KEYS_ATOM not in video_bytes or b"qsetu" not in video_bytes:
        raise ValueError(
            f"锁屏壁纸档缺少真机 live-photo-info keys 描述：{video_path.name}"
        )
    if "Audio:" in banner:
        raise ValueError(f"锁屏壁纸档视频不应包含音频轨：{video_path.name}")
    decode = run_capture(
        [tools.ffmpeg, "-v", "error", "-xerror", "-i", video_path, "-f", "null", "-"],
        timeout=60,
    )
    if decode.returncode != 0:
        lines = [line for line in decode.stderr.strip().splitlines() if line]
        detail = lines[-1][:200] if lines else f"FFmpeg 退出代码 {decode.returncode}"
        raise ValueError(f"锁屏壁纸档视频无法完整解码：{video_path.name}（{detail}）")
    video_info = probe_video(video_path, tools)
    if (video_info.width, video_info.height) != (width, height):
        raise ValueError(
            f"锁屏壁纸档视频尺寸不是 {width}×{height}："
            f"{video_info.width}x{video_info.height}"
        )
    # 配方规定容器时长 = (fps + 3) / fps 秒（60fps→1.05，120fps→1.025）。
    # 注意不能用平均帧率判断：最后一帧故意拉长，avg_frame_rate 会偏小。
    expected_duration = (fps + 3) / fps
    if abs(video_info.duration - expected_duration) > 0.05:
        raise ValueError(
            f"锁屏壁纸档视频时长不是 {expected_duration:.3f} 秒："
            f"{video_info.duration:.3f}"
        )
    frames = _video_frame_count(tools, video_path)
    if frames is not None and frames != fps:
        raise ValueError(f"锁屏壁纸档视频帧数不是 {fps} 帧：{frames}")
    return {
        "asset_id": still_id,
        "still_time": mov_info.still_time,
        "size": f"{width}x{height}",
        "fps": fps,
        "frames": frames if frames is not None else "unknown",
        "codec": "HEVC(hvc1)",
    }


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
