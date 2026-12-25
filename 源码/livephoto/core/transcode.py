# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import os
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from .models import (
    OUTPUT_FPS,
    ConversionOptions,
    VideoInfo,
    aspect_target_size,
)
from .tools import Toolchain


QUALITY = {
    "fast": ("veryfast", "24"),
    "balanced": ("medium", "20"),
    "high": ("slow", "18"),
}

# 统一把非方形像素（SAR≠1）换算成方形像素：
# - Live Photo 的静态 JPG 没有 SAR 概念，必须让两者显示比例一致；
# - 用 if(eq(sar,0),1,sar) 兼容部分容器把 SAR 标为未知（0/1）的情况。
SQUARE_PIXELS = (
    "scale='trunc(iw*if(eq(sar,0),1,sar)/2)*2':'trunc(ih/2)*2',setsar=1"
)


def build_video_filter(aspect: str, info: VideoInfo) -> str:
    """生成视频与封面共用的画面滤镜。

    滤镜链固定为"等比缩放到覆盖目标尺寸 → 居中裁切 → 方形像素"。静图和
    动态部分必须用同一条链、锁定到同一个尺寸，否则 iOS 会把静图拉伸变形——
    用户自带封面的尺寸通常和视频完全不同，这条约束是必需的。

    ``force_original_aspect_ratio=increase`` 不能省：没有它，
    ``scale=w:h`` 会把画面直接压扁/拉长到目标尺寸，而不是居中裁切。
    """
    width, height = aspect_target_size(info.width, info.height, aspect, info.sar)
    return (
        f"scale={width}:{height}:force_original_aspect_ratio=increase:flags=lanczos,"
        f"crop={width}:{height},setsar=1"
    )


# H.264 level 的 MaxFS（每帧最大宏块数）与 MaxMBPS（每秒最大宏块数）。
# 1080p30 落在 4.1；4K30（3840×2160）需要 5.1，硬写 4.1 属于不合规码流。
_H264_LEVEL_LIMITS: tuple[tuple[str, int, int], ...] = (
    ("4.1", 8_192, 245_760),
    ("4.2", 8_704, 522_240),
    ("5.0", 22_080, 589_824),
    ("5.1", 36_864, 983_040),
    ("5.2", 36_864, 2_073_600),
    ("6.0", 139_264, 4_177_920),
    ("6.1", 139_264, 8_355_840),
    ("6.2", 139_264, 16_711_680),
)


def h264_level(width: int, height: int, fps: float = OUTPUT_FPS) -> str:
    """按分辨率与帧率挑选能满足规格的最小 H.264 level。"""
    frame_mbs = ((width + 15) // 16) * ((height + 15) // 16)
    mbs_per_second = frame_mbs * fps
    for level, max_frame_mbs, max_mbs_per_second in _H264_LEVEL_LIMITS:
        if frame_mbs <= max_frame_mbs and mbs_per_second <= max_mbs_per_second:
            return level
    return _H264_LEVEL_LIMITS[-1][0]


class TranscodeError(RuntimeError):
    pass


class ConversionCancelled(RuntimeError):
    pass


def build_transcode_command(
    options: ConversionOptions,
    info: VideoInfo,
    toolchain: Toolchain,
    output: Path,
    *,
    hwaccel: str | None = None,
) -> list[str]:
    preset, crf = QUALITY[options.quality]
    width, height = aspect_target_size(
        info.width, info.height, options.aspect, info.sar
    )
    command = [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-y",
    ]
    if hwaccel:
        command.extend(["-hwaccel", hwaccel])
    command += [
        "-ss",
        f"{options.start_time:.6f}",
        "-i",
        str(options.input_path),
        "-t",
        f"{options.duration:.6f}",
        "-map",
        "0:v:0",
        "-vf",
        build_video_filter(options.aspect, info),
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        crf,
        "-profile:v",
        "high",
        "-level:v",
        h264_level(width, height),
        "-pix_fmt",
        "yuv420p",
        "-r",
        f"{OUTPUT_FPS:g}",
        "-metadata:s:v:0",
        "rotate=0",
    ]
    if info.has_audio and not options.mute:
        command.extend(
            ["-map", "0:a:0?", "-c:a", "aac", "-b:a", "160k", "-ac", "2"]
        )
    else:
        command.append("-an")
    container = "mov" if output.suffix.lower() == ".mov" else "mp4"
    if container == "mp4":
        command.extend(["-movflags", "+faststart"])
    command.extend(
        [
            "-f",
            container,
            "-progress",
            "pipe:1",
            "-nostats",
            str(output),
        ]
    )
    return command


def build_wallpaper_transcode_command(
    options: ConversionOptions,
    info: VideoInfo,
    toolchain: Toolchain,
    output: Path,
    *,
    width: int,
    height: int,
    fps: int | None = None,
) -> list[str]:
    """生成锁屏动态壁纸档的视频。

    配方按真机实拍 Live Photo（goLive base.mov）校准，2026-12-25 在
    iPhone 14 / iOS 27 上实测可开启锁屏动态效果：

    - **10-bit HEVC Main 10（hvc1）**，x265 无损（CRF 0）编码，BT.709 SDR。
      Apple 认 ``hvc1`` 这个 sample entry，``hev1`` 不行；真机视频就是
      Main 10，8-bit 会被 iOS 27 拒绝动态壁纸。
    - **按目标刷新率输出整 1 秒**：60fps 出 60 帧、120fps 出 120 帧，
      时间戳表与 live-photo-info 样本数都跟着帧率走（见 apple_wallpaper）。
    - **分辨率按机型档位**：默认 1080×1920 竖屏；选了机型时用该机型的
      屏幕像素（奇数宽高由调用方先取偶）。
    """
    # 延迟导入，避免 apple_wallpaper ← apple ← transcode 的循环依赖。
    from .apple_wallpaper import WALLPAPER_FPS, wallpaper_recipe

    recipe = wallpaper_recipe(WALLPAPER_FPS if fps is None else fps)

    command = [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-y",
        "-ss",
        f"{options.start_time:.6f}",
        "-i",
        str(options.input_path),
        "-t",
        f"{options.duration:.6f}",
        "-map",
        "0:v:0",
        "-vf",
        (
            f"scale={width}:{height}:force_original_aspect_ratio=increase:"
            f"flags=lanczos,crop={width}:{height},setsar=1,"
            "format=yuv420p10le,"
            "setparams=color_primaries=bt709:color_trc=bt709:"
            "colorspace=bt709:range=tv"
        ),
        "-frames:v",
        str(recipe.frame_count),
        "-c:v",
        "libx265",
        "-preset",
        "medium",
        "-crf",
        "0",
        "-tag:v",
        "hvc1",
        # 必须关掉 B 帧：壁纸配方的时间戳表假设帧严格递增，
        # 有 B 帧时解码顺序会乱，dts 报错。
        "-bf",
        "0",
        "-pix_fmt",
        "yuv420p10le",
        "-profile:v",
        "main10",
        "-r",
        str(recipe.fps),
        "-an",
        "-metadata:s:v:0",
        "rotate=0",
        "-f",
        "mov",
        "-progress",
        "pipe:1",
        "-nostats",
        str(output),
    ]
    return command


def build_cover_image_command(
    toolchain: Toolchain,
    image: Path,
    video_filter: str,
    output: Path,
) -> list[str]:
    """把用户指定的静态图片处理成与动态部分同样尺寸的封面。

    复用视频那条滤镜链，保证静图和动态部分的比例完全一致；否则
    iOS 会按视频尺寸拉伸静图，画面会变形。
    """
    return [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-y",
        "-i",
        str(image),
        "-vf",
        video_filter,
        "-frames:v",
        "1",
        "-update",
        "1",
        "-c:v",
        "png",
        str(output),
    ]


def build_long_exposure_command(
    toolchain: Toolchain,
    source_video: Path,
    frame_count: int,
    output: Path,
) -> list[str]:
    """把整段视频累积成一张长曝光照片。

    ``tmix`` 是一个滑动窗口平均，窗口长度取满整段视频时，输出的最后一帧
    就是全片的光影累积。这里刻意不加 ``-frames:v 1``——加上它只会拿到
    还没积累够的第一帧；靠 ``image2`` 的 ``-update 1`` 持续覆盖同一个文件，
    最后留下的才是累积结果。
    """
    if frame_count < 2:
        raise ValueError("长曝光至少需要 2 帧")
    return [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-y",
        "-i",
        str(source_video),
        "-vf",
        f"tmix=frames={frame_count}",
        "-f",
        "image2",
        "-update",
        "1",
        "-q:v",
        "2",
        str(output),
    ]


def build_cover_command(
    toolchain: Toolchain,
    source_video: Path,
    frame_index: int,
    output: Path,
) -> list[str]:
    """从转码后的片段里按帧号抽出封面。

    封面必须取自最终视频本身。如果按时间另外回原视频 seek 一次，
    源视频是非 30fps 或可变帧率时会解出不同的一帧，用户会看到
    "封面画面"和"长按播放时定格的那一帧"对不上。

    这里用 ``select=eq(n,N)`` 按帧号定位，与 still-image-time 共用
    同一个帧号，天然对齐。输出 PNG 做无损中间态，由调用方做唯一一次
    JPEG 编码。
    """
    return [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-y",
        "-i",
        str(source_video),
        "-vf",
        f"select=eq(n\\,{frame_index})",
        "-frames:v",
        "1",
        "-update",
        "1",
        "-c:v",
        "png",
        str(output),
    ]


def run_ffmpeg(
    command: Sequence[str | os.PathLike[str]],
    duration: float,
    progress: Callable[[float], None] | None = None,
    cancel: Callable[[], bool] | None = None,
) -> None:
    creationflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    process = subprocess.Popen(
        [str(item) for item in command],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        bufsize=1,
        shell=False,
        creationflags=creationflags,
    )
    assert process.stdout is not None
    last_progress = -1.0
    output_tail: list[str] = []
    for line in process.stdout:
        output_tail.append(line.rstrip())
        if len(output_tail) > 120:
            del output_tail[:20]
        if cancel and cancel():
            process.terminate()
            process.wait()
            raise ConversionCancelled("用户取消了转换")
        key, separator, value = line.strip().partition("=")
        current: float | None = None
        if separator and key in {"out_time_us", "out_time_ms"}:
            try:
                current = min(1.0, max(0.0, int(value) / 1_000_000 / duration))
            except (ValueError, ZeroDivisionError):
                current = None
        elif separator and key == "progress" and value == "end":
            current = 1.0
        if current is not None and current > last_progress:
            last_progress = current
            if progress:
                progress(current)
    returncode = process.wait()
    if returncode != 0:
        detail = "\n".join(output_tail).strip()[-2000:] or f"FFmpeg 退出代码 {returncode}"
        raise TranscodeError(f"视频处理失败：{detail}")
