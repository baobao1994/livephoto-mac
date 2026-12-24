# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


QUALITY_LEVELS = frozenset({"fast", "balanced", "high"})
OUTPUT_FPS = 30.0

# 目标画幅。数值是宽高比；original 表示保持源视频比例。
ASPECT_RATIOS: dict[str, float | None] = {
    "original": None,
    "1:1": 1.0,
    "9:16": 9 / 16,
    "16:9": 16 / 9,
    "3:4": 3 / 4,
}
ASPECT_ORDER = ("original", "9:16", "1:1", "16:9", "3:4")

# 锁屏动态壁纸档支持的刷新率。60Hz 通用，120Hz 对应 ProMotion 机型。
WALLPAPER_FPS_CHOICES = (60, 120)
# 默认壁纸档尺寸（通用 1080×1920 竖屏）。
DEFAULT_WALLPAPER_WIDTH = 1080
DEFAULT_WALLPAPER_HEIGHT = 1920
DEFAULT_WALLPAPER_FPS = 60

MIN_CLIP_DURATION = 1.0
MAX_CLIP_DURATION = 15.0
# iOS 判定实况照片能否作为锁屏动态壁纸时，要求主照片前后都有足够动态。
# 主照片落在片段首尾时，iOS 会直接拒绝（"Motion Not Available"）。
# 这里给出安全区间：主照片必须落在片段的 25%~75% 之间。
COVER_SAFE_START = 0.25
COVER_SAFE_END = 0.75
# 单个片段的成品体积上限。超限说明片段太长或画质档位太高。
MAX_OUTPUT_BYTES = 80 * 1024 * 1024


def square_size(width: int, height: int, sar: float = 1.0) -> tuple[int, int]:
    """把非方形像素换算成方形像素后的尺寸。

    宽高都取偶数，编码器才认这类尺寸。
    """
    ratio = sar if sar and sar > 0 else 1.0
    target_width = max(2, int(width * ratio / 2) * 2)
    target_height = max(2, int(height / 2) * 2)
    return target_width, target_height


def aspect_target_size(
    width: int, height: int, aspect: str, sar: float = 1.0
) -> tuple[int, int]:
    """算出目标画幅下的输出尺寸。

    先把像素换算成方形像素，再按"覆盖"缩放并居中裁切，且**不放大原始素材**
    ——横屏素材转成 9:16 必然损失分辨率，这是物理约束，放大只会更难看。

    ``original`` 表示保持源比例（此时就是方形化之后的源尺寸）。
    """
    square_width, square_height = square_size(width, height, sar)
    ratio = ASPECT_RATIOS.get(aspect, None)
    if ratio is None:
        return square_width, square_height
    if square_width / square_height > ratio:
        target_height = square_height
        target_width = round(square_height * ratio)
    else:
        target_width = square_width
        target_height = round(square_width / ratio)
    target_width = max(2, target_width - target_width % 2)
    target_height = max(2, target_height - target_height % 2)
    return target_width, target_height


def frame_safe_cover_time(
    start_time: float, duration: float, cover_time: float
) -> float:
    """把封面时刻钳到片段内实际存在的最后一帧。

    转码固定输出 30fps，片段最后一帧位于 ``duration - 1/30``；
    用户把封面拖到片段末尾时，直接按末尾 seek 会取不到帧，导致整次转换失败。
    """
    if duration <= 0:
        return cover_time
    last_frame = start_time + duration - 1.0 / OUTPUT_FPS
    return min(cover_time, max(start_time, last_frame))


def cover_frame_index(start_time: float, duration: float, cover_time: float) -> int:
    """返回封面在 30fps 输出时间轴上的帧序号。

    封面图和 still-image-time 共用这一个编号，保证"封面画面"和
    "长按播放时定格的那一帧"永远是同一帧。
    """
    safe_cover = frame_safe_cover_time(start_time, duration, cover_time)
    relative = max(0.0, safe_cover - start_time)
    last_frame = max(0, round(duration * OUTPUT_FPS) - 1)
    return min(max(0, round(relative * OUTPUT_FPS)), last_frame)


def cover_position_ratio(start_time: float, duration: float, cover_time: float) -> float:
    """返回主照片在片段内的相对位置（0=开头，1=结尾）。"""
    if duration <= 0:
        return 0.0
    relative = max(0.0, frame_safe_cover_time(start_time, duration, cover_time) - start_time)
    return min(1.0, relative / duration)


def cover_is_wallpaper_safe(start_time: float, duration: float, cover_time: float) -> bool:
    """判断主照片位置是否满足 iOS 锁屏动态壁纸的要求。

    iOS 需要在主照片前后各取一段动态来生成壁纸动画。主照片贴在片段首尾时
    一侧没有可用素材，系统会报 "Motion Not Available"。
    """
    ratio = cover_position_ratio(start_time, duration, cover_time)
    return COVER_SAFE_START <= ratio <= COVER_SAFE_END


def _validate_clip(
    start_time: float,
    duration: float,
    cover_time: float,
    source_duration: float,
) -> None:
    if start_time < 0:
        raise ValueError("开始时间不能小于 0 秒")
    if not MIN_CLIP_DURATION <= duration <= MAX_CLIP_DURATION:
        raise ValueError(
            f"片段时长必须在 {MIN_CLIP_DURATION:.0f} 到 {MAX_CLIP_DURATION:.0f} 秒之间"
        )
    if source_duration <= 0:
        raise ValueError("视频时长无效")
    if start_time + duration > source_duration + 1e-6:
        raise ValueError("所选片段超出视频时长")
    if not start_time <= cover_time <= start_time + duration:
        raise ValueError("封面时刻必须位于所选片段内")


@dataclass(frozen=True, slots=True)
class VideoInfo:
    duration: float
    width: int
    height: int
    fps: float
    has_audio: bool
    rotation: int = 0
    creation_time: str | None = None
    location: tuple[float, float] | None = None
    make: str = ""
    model: str = ""
    sar: float = 1.0

    @property
    def aspect_ratio(self) -> float:
        return self.width / self.height if self.height else 0.0


@dataclass(frozen=True, slots=True)
class ClipSegment:
    start_time: float = 0.0
    duration: float = 3.0
    cover_time: float = 1.5

    def validate(self, source_duration: float) -> None:
        _validate_clip(
            self.start_time,
            self.duration,
            self.cover_time,
            source_duration,
        )


@dataclass(frozen=True, slots=True)
class ConversionOptions:
    input_path: Path
    output_dir: Path
    start_time: float = 0.0
    duration: float = 3.0
    cover_time: float = 1.5
    mute: bool = False
    quality: str = "balanced"
    segment_label: str = ""
    aspect: str = "original"
    cover_image: Path | None = None
    long_exposure: bool = False
    defer_publish: bool = False
    # 静图用 HEIC（iPhone 相机原生格式，同画质体积约为 JPEG 的三分之一）。
    # 默认开启：目标平台是 iOS，HEIC 才是系统原生形态。
    heic: bool = True
    # 额外生成一套锁屏动态壁纸档（HEVC）。默认通用 1080x1920 / 60fps；
    # 可按机型改分辨率、按屏幕刷新率改 60/120fps（120 需要 ProMotion 机型）。
    lock_screen_wallpaper: bool = False
    wallpaper_width: int = DEFAULT_WALLPAPER_WIDTH
    wallpaper_height: int = DEFAULT_WALLPAPER_HEIGHT
    wallpaper_fps: int = DEFAULT_WALLPAPER_FPS

    def validate(self, source_duration: float) -> None:
        _validate_clip(
            self.start_time,
            self.duration,
            self.cover_time,
            source_duration,
        )
        if self.quality not in QUALITY_LEVELS:
            raise ValueError("画质档位无效")
        if self.aspect not in ASPECT_RATIOS:
            raise ValueError("画面比例无效")
        if self.cover_image is not None and not self.cover_image.is_file():
            raise ValueError("找不到指定的封面图片")
        if self.lock_screen_wallpaper:
            if (
                self.wallpaper_width < 240
                or self.wallpaper_height < 240
                or self.wallpaper_width > 4320
                or self.wallpaper_height > 7680
                or self.wallpaper_width % 2
                or self.wallpaper_height % 2
            ):
                raise ValueError("锁屏壁纸分辨率无效（宽高需为 240~7680 之间的偶数）")
            if self.wallpaper_fps not in WALLPAPER_FPS_CHOICES:
                raise ValueError("锁屏壁纸刷新率只支持 60 或 120 fps")


@dataclass(frozen=True, slots=True)
class OutputFile:
    role: str
    path: Path


@dataclass(frozen=True, slots=True)
class OutputBundle:
    directory: Path
    outputs: tuple[OutputFile, ...]
    manifest: Path
    instructions: Path
    warnings: tuple[str, ...] = ()
    # 预览模式下成品还留在临时目录里，planned_path 记着它最终该去的位置。
    pending: bool = False
    planned_path: Path | None = None

    def by_role(self, role: str) -> Path | None:
        return next((item.path for item in self.outputs if item.role == role), None)

    @property
    def files(self) -> tuple[Path, ...]:
        return tuple(item.path for item in self.outputs) + (
            self.manifest,
            self.instructions,
        )
