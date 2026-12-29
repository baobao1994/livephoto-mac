# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""源视频拍摄信息的采集、换算与写入。

工具的目标不只是"生成一个能播放的文件"，而是"生成一张和真机拍摄一样
能排序、能定位、能被相册当成照片看待的实况照片"。拍摄时间、机型和
GPS 全部集中在这里处理，避免各平台各写一套导致结果不一致。
"""
from __future__ import annotations

import re
from datetime import datetime

from PIL import ExifTags, Image
from PIL.TiffImagePlugin import IFDRational


EXIF_DATETIME_FORMAT = "%Y:%m:%d %H:%M:%S"

# ISO 6709 坐标串，常见写法为 "+37.3317-122.0307/"，也允许带高度。
_ISO6709 = re.compile(r"([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)")


def parse_iso6709(text: str | None) -> tuple[float, float] | None:
    """把 ISO 6709 坐标串解析成 (纬度, 经度)。

    返回 None 表示源视频没有可用坐标，调用方应保持"无 GPS"而不是写 0,0。
    """
    if not text:
        return None
    match = _ISO6709.search(text.strip())
    if match is None:
        return None
    try:
        latitude = float(match.group(1))
        longitude = float(match.group(2))
    except ValueError:
        return None
    if not -90.0 <= latitude <= 90.0 or not -180.0 <= longitude <= 180.0:
        return None
    return latitude, longitude


def parse_creation_time(text: str | None) -> datetime | None:
    """解析容器里的 creation_time，返回带本地时区的拍摄时刻。

    容器里的时间通常是 UTC（例如 ``2024-05-01T12:00:00Z``），而相册里的
    "拍摄时间"是当时的当地时间，所以带时区的时间要换算到本机时区；
    没有时区信息的则视为已经是当地时间，原样保留。
    """
    if not text:
        return None
    raw = text.strip()
    if not raw:
        return None
    candidate = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        moment = datetime.fromisoformat(candidate)
    except ValueError:
        return None
    if moment.tzinfo is None:
        return moment
    return moment.astimezone()


def format_exif_datetime(moment: datetime | None) -> str | None:
    """把拍摄时刻转成 EXIF 使用的 "YYYY:MM:DD HH:MM:SS"。"""
    if moment is None:
        return None
    return moment.strftime(EXIF_DATETIME_FORMAT)


def format_quicktime_datetime(moment: datetime | None) -> str:
    """把拍摄时刻转成 QuickTime ``creationdate`` 使用的格式。

    真机文件用的是**本地墙钟时间 + UTC 偏移**（如 ``2023-01-13T09:05:43+0800``），
    不是 UTC 的 ``Z`` 结尾。两者指向同一时刻，但渲染和排序的表现不同，
    所以这里跟真机保持一致。
    """
    if moment is None:
        return ""
    offset = moment.utcoffset()
    if offset is None:
        return moment.strftime("%Y-%m-%dT%H:%M:%S")
    total_minutes = int(offset.total_seconds() // 60)
    sign = "+" if total_minutes >= 0 else "-"
    total_minutes = abs(total_minutes)
    return moment.strftime("%Y-%m-%dT%H:%M:%S") + f"{sign}{total_minutes // 60:02d}{total_minutes % 60:02d}"


def _degrees_to_dms(value: float) -> tuple[IFDRational, IFDRational, IFDRational]:
    """把十进制度转成 EXIF 要求的度/分/秒有理数三元组。

    秒必须带 10000 的分母，标准读图软件才会把它当成"秒"而不是别的单位。
    """
    magnitude = abs(value)
    degrees = int(magnitude)
    minutes = int((magnitude - degrees) * 60)
    seconds = (magnitude - degrees - minutes / 60) * 3600
    return (
        IFDRational(degrees, 1),
        IFDRational(minutes, 1),
        IFDRational(round(seconds * 10000), 10000),
    )


def apply_capture_metadata(
    exif: Image.Exif,
    *,
    captured_at: datetime | None = None,
    location: tuple[float, float] | None = None,
) -> None:
    """把拍摄时间和 GPS 写进封面 JPEG 的 EXIF。

    Make / Model / Software 由调用方自己决定（Apple 有自己的取值约定），
    这里只处理与平台无关的拍摄信息。
    """
    stamp = format_exif_datetime(captured_at)
    if stamp:
        exif[0x0132] = stamp
        exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
        exif_ifd[0x9003] = stamp
        exif_ifd[0x9004] = stamp
    if location is not None:
        latitude, longitude = location
        gps = exif.get_ifd(ExifTags.IFD.GPSInfo)
        gps[0x0001] = "N" if latitude >= 0 else "S"
        gps[0x0002] = _degrees_to_dms(latitude)
        gps[0x0003] = "E" if longitude >= 0 else "W"
        gps[0x0004] = _degrees_to_dms(longitude)
