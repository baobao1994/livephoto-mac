# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""锁屏动态壁纸的机型档位表。

每个档位给出目标机型的屏幕像素（编码宽高取偶，HEVC 4:2:0 需要偶数尺寸）
与推荐刷新率：Pro / Pro Max、iPhone 17 全系（含 Air）、iPhone 18 全系支持
ProMotion 120Hz；数字标准版、Plus、e 系列与 SE 是 60Hz。

分辨率来自 Xcode 27.3 模拟器各机型截图的实际像素（2026-12 实测），
与 Apple 公布的原生分辨率一致；iPhone Duo 模拟器无法出图，未收录。
"""
from __future__ import annotations

from dataclasses import dataclass

DEFAULT_WALLPAPER_DEVICE_KEY = "generic"
_FPS_60 = 60
_FPS_120 = 120


def _even(value: int) -> int:
    """向上取到最近的偶数（1179 → 1180）。"""
    return value + (value % 2)


@dataclass(frozen=True)
class WallpaperDevice:
    """一个壁纸机型档位。"""

    key: str
    label: str
    width: int
    height: int
    fps: int
    series: str
    screen_width: int = 0
    screen_height: int = 0

    @property
    def resolution_text(self) -> str:
        return f"{self.width} × {self.height}"

    @property
    def resolution_compact(self) -> str:
        return f"{self.width}x{self.height}"

    @property
    def adjusted_note(self) -> str:
        """原始屏幕宽高为奇数时说明取偶后的编码尺寸。"""
        if self.screen_width and self.screen_height and (
            self.screen_width != self.width or self.screen_height != self.height
        ):
            return (
                f"屏幕分辨率 {self.screen_width}×{self.screen_height}，"
                f"编码时宽高取偶为 {self.width}×{self.height}"
            )
        return ""


def _device(
    key: str,
    label: str,
    width: int,
    height: int,
    fps: int,
    series: str,
) -> WallpaperDevice:
    return WallpaperDevice(
        key=key,
        label=label,
        width=_even(width),
        height=_even(height),
        fps=fps,
        series=series,
        screen_width=width,
        screen_height=height,
    )


WALLPAPER_DEVICES: tuple[WallpaperDevice, ...] = (
    WallpaperDevice(
        key=DEFAULT_WALLPAPER_DEVICE_KEY,
        label="通用（1080 × 1920）",
        width=1080,
        height=1920,
        fps=_FPS_60,
        series="通用",
    ),
    # iPhone 18 系列
    _device("iphone-18-pro", "iPhone 18 Pro", 1206, 2622, _FPS_120, "iPhone 18 系列"),
    _device("iphone-18-pro-max", "iPhone 18 Pro Max", 1320, 2868, _FPS_120, "iPhone 18 系列"),
    # iPhone 17 系列
    _device("iphone-17-pro", "iPhone 17 Pro", 1206, 2622, _FPS_120, "iPhone 17 系列"),
    _device("iphone-17-pro-max", "iPhone 17 Pro Max", 1320, 2868, _FPS_120, "iPhone 17 系列"),
    _device("iphone-17", "iPhone 17", 1206, 2622, _FPS_120, "iPhone 17 系列"),
    _device("iphone-air", "iPhone Air", 1260, 2736, _FPS_120, "iPhone 17 系列"),
    _device("iphone-17e", "iPhone 17e", 1170, 2532, _FPS_60, "iPhone 17 系列"),
    # iPhone 16 系列
    _device("iphone-16-pro", "iPhone 16 Pro", 1206, 2622, _FPS_120, "iPhone 16 系列"),
    _device("iphone-16-pro-max", "iPhone 16 Pro Max", 1320, 2868, _FPS_120, "iPhone 16 系列"),
    _device("iphone-16-plus", "iPhone 16 Plus", 1290, 2796, _FPS_60, "iPhone 16 系列"),
    _device("iphone-16", "iPhone 16", 1179, 2556, _FPS_60, "iPhone 16 系列"),
    _device("iphone-16e", "iPhone 16e", 1170, 2532, _FPS_60, "iPhone 16 系列"),
    # iPhone 15 系列
    _device("iphone-15-pro", "iPhone 15 Pro", 1179, 2556, _FPS_120, "iPhone 15 系列"),
    _device("iphone-15-pro-max", "iPhone 15 Pro Max", 1290, 2796, _FPS_120, "iPhone 15 系列"),
    _device("iphone-15-plus", "iPhone 15 Plus", 1290, 2796, _FPS_60, "iPhone 15 系列"),
    _device("iphone-15", "iPhone 15", 1179, 2556, _FPS_60, "iPhone 15 系列"),
    # iPhone 14 系列
    _device("iphone-14-pro", "iPhone 14 Pro", 1179, 2556, _FPS_120, "iPhone 14 系列"),
    _device("iphone-14-pro-max", "iPhone 14 Pro Max", 1290, 2796, _FPS_120, "iPhone 14 系列"),
    _device("iphone-14-plus", "iPhone 14 Plus", 1284, 2778, _FPS_60, "iPhone 14 系列"),
    _device("iphone-14", "iPhone 14", 1170, 2532, _FPS_60, "iPhone 14 系列"),
    # iPhone 13 系列
    _device("iphone-13-pro", "iPhone 13 Pro", 1170, 2532, _FPS_120, "iPhone 13 系列"),
    _device("iphone-13-pro-max", "iPhone 13 Pro Max", 1284, 2778, _FPS_120, "iPhone 13 系列"),
    _device("iphone-13", "iPhone 13", 1170, 2532, _FPS_60, "iPhone 13 系列"),
    _device("iphone-13-mini", "iPhone 13 mini", 1080, 2340, _FPS_60, "iPhone 13 系列"),
    # 小屏经典款
    _device("iphone-se-3", "iPhone SE（第 3 代）", 750, 1334, _FPS_60, "其他"),
)

_BY_KEY = {device.key: device for device in WALLPAPER_DEVICES}


def get_wallpaper_device(query: str) -> WallpaperDevice:
    """按键名或显示名查机型档位；找不到抛 ValueError。"""
    text = (query or "").strip()
    if not text:
        return _BY_KEY[DEFAULT_WALLPAPER_DEVICE_KEY]
    device = _BY_KEY.get(text.lower())
    if device is not None:
        return device
    for item in WALLPAPER_DEVICES:
        if item.label == text:
            return item
    raise ValueError(
        f"未知的壁纸机型：{text}。可用键名见 `video-to-live-photo wallpaper-devices`"
    )


def grouped_wallpaper_devices() -> tuple[tuple[str, tuple[WallpaperDevice, ...]], ...]:
    """按系列分组（保持 WALLPAPER_DEVICES 里的顺序），供界面下拉框分节显示。"""
    groups: list[tuple[str, list[WallpaperDevice]]] = []
    for device in WALLPAPER_DEVICES:
        if not groups or groups[-1][0] != device.series:
            groups.append((device.series, []))
        groups[-1][1].append(device)
    return tuple((name, tuple(items)) for name, items in groups)