# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import json
import re
from fractions import Fraction
from pathlib import Path

from .capture import parse_iso6709
from .models import VideoInfo
from .tools import Toolchain, run_capture


def _rate(value: str | int | float | None) -> float:
    if value in (None, "", "0/0"):
        return 0.0
    try:
        return float(Fraction(str(value)))
    except (ValueError, ZeroDivisionError):
        return 0.0


def _first_tag(*sources: dict, names: tuple[str, ...]) -> str:
    """按候选名顺序取出第一个非空标签值。"""
    for source in sources:
        if not source:
            continue
        for name in names:
            value = source.get(name)
            if isinstance(value, str) and value.strip():
                return value.strip()
    return ""


def _parse_sar(value: object) -> float:
    """解析 sample_aspect_ratio，取不到就按 1:1 处理。"""
    if not isinstance(value, str) or ":" not in value:
        return 1.0
    numerator, _, denominator = value.partition(":")
    try:
        top = float(numerator)
        bottom = float(denominator)
    except ValueError:
        return 1.0
    if bottom <= 0 or top <= 0:
        return 1.0
    return top / bottom


def _collect_location(*sources: dict) -> tuple[float, float] | None:
    """从若干可能的位置里找出第一个可用的坐标。"""
    for source in sources:
        if not source:
            continue
        for name in ("location", "com.apple.quicktime.location.ISO6709"):
            value = source.get(name)
            if isinstance(value, str):
                parsed = parse_iso6709(value)
                if parsed is not None:
                    return parsed
    return None


def parse_ffprobe_json(payload: str) -> VideoInfo:
    try:
        document = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ValueError("FFprobe 返回的 JSON 无效") from exc
    streams = document.get("streams", [])
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    if video is None:
        raise ValueError("文件中没有视频轨")
    try:
        duration = float(document.get("format", {}).get("duration") or video.get("duration"))
        width = int(video["width"])
        height = int(video["height"])
    except (TypeError, ValueError, KeyError) as exc:
        raise ValueError("无法读取视频时长或分辨率") from exc
    rotation = 0
    tags = video.get("tags") or {}
    if "rotate" in tags:
        rotation = int(float(tags["rotate"]))
    side_data = video.get("side_data_list") or []
    for item in side_data:
        if "rotation" in item:
            rotation = int(float(item["rotation"]))
    rotation %= 360
    if rotation in {90, 270}:
        width, height = height, width
    fps = _rate(video.get("avg_frame_rate") or video.get("r_frame_rate"))
    has_audio = any(item.get("codec_type") == "audio" for item in streams)

    format_tags = document.get("format", {}).get("tags") or {}
    creation_time = _first_tag(format_tags, names=("creation_time",))
    make = _first_tag(
        format_tags, tags, names=("com.apple.quicktime.make", "make")
    )
    model = _first_tag(
        format_tags, tags, names=("com.apple.quicktime.model", "model")
    )
    location = _collect_location(
        tags, format_tags, *(item for item in side_data if isinstance(item, dict))
    )
    sar = _parse_sar(video.get("sample_aspect_ratio"))
    return VideoInfo(
        duration,
        width,
        height,
        fps,
        has_audio,
        rotation,
        creation_time or None,
        location,
        make,
        model,
        sar,
    )


def parse_ffmpeg_banner(text: str) -> VideoInfo:
    duration_match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    video_line = next((line for line in text.splitlines() if "Video:" in line), "")
    resolution = re.search(r"(?<!\d)(\d{2,5})x(\d{2,5})(?!\d)", video_line)
    fps_match = re.search(r"(\d+(?:\.\d+)?)\s*fps\b", video_line)
    if duration_match is None or resolution is None:
        raise ValueError("无法从 FFmpeg 输出中读取视频信息")
    hours, minutes, seconds = duration_match.groups()
    duration = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
    width, height = map(int, resolution.groups())
    rotation_match = re.search(r"rotation of\s+(-?\d+(?:\.\d+)?)", text)
    if rotation_match is None:
        rotation_match = re.search(r"rotate\s*:\s*(-?\d+)", text)
    rotation = int(float(rotation_match.group(1))) % 360 if rotation_match else 0
    if rotation in {90, 270}:
        width, height = height, width
    fps = float(fps_match.group(1)) if fps_match else 0.0
    return VideoInfo(duration, width, height, fps, "Audio:" in text, rotation)


def probe_video(path: Path, toolchain: Toolchain) -> VideoInfo:
    if not path.is_file():
        raise ValueError(f"找不到输入视频：{path}")
    diagnostics: list[str] = []
    if toolchain.ffprobe:
        result = run_capture(
            [
                toolchain.ffprobe,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                path,
            ]
        )
        if result.returncode == 0:
            try:
                return parse_ffprobe_json(result.stdout)
            except ValueError as exc:
                # FFprobe 成功退出但字段不全（例如缺少 duration）时，
                # 仍尝试从 FFmpeg banner 读取，而不是直接失败。
                diagnostics.append(f"FFprobe 输出无法解析：{exc}")
        diagnostics.append(result.stderr.strip())
    result = run_capture([toolchain.ffmpeg, "-hide_banner", "-i", path])
    try:
        return parse_ffmpeg_banner(result.stderr + "\n" + result.stdout)
    except ValueError as exc:
        detail = "\n".join(item for item in diagnostics + [result.stderr.strip()] if item)
        if len(detail) > 1200:
            detail = detail[-1200:]
        raise ValueError(f"无法读取视频信息。{detail}") from exc
