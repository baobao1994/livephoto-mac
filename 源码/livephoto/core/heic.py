# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""HEIC 文件的 EXIF 读取。

HEIC 是 ISOBMFF 容器，EXIF 作为一个独立的 item 存放，靠 ``iinf`` 描述元数据、
靠 ``iloc`` 记录它在 ``mdat`` 里的位置。Pillow 读不了 HEIC 的 EXIF
（那需要 pillow-heif），所以这里直接解析容器，把 Exif item 的 TIFF 数据取出来，
再交给 Pillow 的 Exif 解析器。

这样只用标准库加 Pillow，不需要引入任何新依赖。
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image


class HeicReadError(ValueError):
    """HEIC 文件解析失败。"""


class HeicError(RuntimeError):
    """HEIC 编码失败。"""


def heic_supported() -> bool:
    """当前系统能否输出 HEIC。

    macOS 自带 ``sips``，不需要任何第三方依赖；
    其他系统没有内置 HEIC 编码器，返回 False。
    """
    if sys.platform != "darwin":
        return False
    return shutil.which("sips") is not None


def _sips_encode(source: Path, output: Path) -> None:
    # formatOptions best 不能省：sips 的默认 HEIC 质量偏低，
    # 实测在 1080x1920 上默认质量产出的文件比 JPEG 还大，
    # 用 best 才是真正的高质量 HEIC（同等画质下约为 JPEG 的三分之一）。
    result = subprocess.run(
        [
            "sips",
            "-s",
            "format",
            "heic",
            "-s",
            "formatOptions",
            "best",
            str(source),
            "--out",
            str(output),
        ],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not output.is_file():
        detail = (result.stderr or result.stdout or "").strip()
        raise HeicError(f"HEIC 编码失败：{detail or '未知错误'}")


def convert_to_heic(source: Path, output: Path) -> None:
    """把带 Apple MakerNote 的 JPEG 转换成 HEIC。

    ``source`` 必须是已经写好 MakerNote 的 JPEG——配对标识靠它传递。
    """
    if not source.is_file():
        raise HeicError(f"找不到待转换的文件：{source}")
    if not heic_supported():
        raise HeicError("当前系统不支持 HEIC 编码")
    output.parent.mkdir(parents=True, exist_ok=True)
    _sips_encode(source, output)


def write_heic_still(jpeg_source: Path, output: Path) -> Path:
    """产出 HEIC 静图，失败时回退到 JPEG 原件。

    返回实际写出的文件路径。HEIC 只是更省的容器，不该因为它让整个转换失败。
    """
    try:
        convert_to_heic(jpeg_source, output)
    except HeicError:
        fallback = output.with_suffix(".jpg")
        shutil.copy2(jpeg_source, fallback)
        return fallback
    return output


def _boxes(data: bytes, start: int, end: int):
    """遍历容器里的 box，产出 (起始偏移, 长度, 类型, 头部长度)。"""
    offset = start
    while offset + 8 <= end:
        size = int.from_bytes(data[offset : offset + 4], "big")
        kind = data[offset + 4 : offset + 8]
        header = 8
        if size == 1:
            if offset + 16 > end:
                break
            size = int.from_bytes(data[offset + 8 : offset + 16], "big")
            header = 16
        elif size == 0:
            size = end - offset
        if size < header or offset + size > end:
            break
        yield offset, size, kind, header
        offset += size


def _find_exif(data: bytes) -> Image.Exif:
    """从 HEIC 里取出 Exif item 的原始 TIFF 数据。"""
    top = list(_boxes(data, 0, len(data)))
    meta = next((item for item in top if item[2] == b"meta"), None)
    if meta is None:
        raise HeicReadError("HEIC 缺少 meta box")
    meta_off, meta_size, _kind, _hdr = meta

    # meta 是 FullBox，payload 起点要跳过 4 字节 version/flags。
    children = list(_boxes(data, meta_off + 12, meta_off + meta_size))
    iloc = next((item for item in children if item[2] == b"iloc"), None)
    if iloc is None:
        raise HeicReadError("HEIC 缺少 iloc，无法定位 EXIF")

    # --- 定位 Exif item ---
    # iloc 的布局在 v0/v1/v2 之间有差异，不同编码器的实现也不一致，
    # 靠解析结构容易出错。改成自校准：全文件扫描 "Exif\0\0" + 合法 TIFF 头，
    # 再用「能否真的解析出 EXIF」来确认。
    for offset in _find_exif_markers(data):
        payload = data[offset : offset + 4]
        header_offset = int.from_bytes(payload[0:4], "big")
        tiff = data[offset + 4 + header_offset :]
        if tiff[:4] not in (b"II*\x00", b"MM\x00*"):
            continue
        try:
            exif = Image.Exif()
            exif.load(tiff)
        except (OSError, ValueError, SyntaxError):
            continue
        if exif:
            return exif
    raise HeicReadError("HEIC 里没有可解析的 Exif item")


def _find_exif_markers(data: bytes) -> list[int]:
    """找出所有 "Exif\\0\\0" 标记的位置（升序）。

    HEIF 规定 Exif item 的内容是 4 字节 offset_to_tiff_header + "Exif\\0\\0" + TIFF 数据。
    """
    positions: list[int] = []
    index = data.find(b"Exif\x00\x00")
    while index >= 0:
        if index >= 4:
            positions.append(index - 4)
        index = data.find(b"Exif\x00\x00", index + 1)
    return positions


def read_heic_exif(path: Path) -> Image.Exif:
    """读出 HEIC 文件的 EXIF。

    返回的 Exif 对象用法与 Pillow 读 JPEG 得到的完全一样。
    """
    return _find_exif(path.read_bytes())


def is_heic(path: Path) -> bool:
    """判断文件是不是 HEIC。"""
    suffix = path.suffix.lower()
    if suffix in {".heic", ".heif"}:
        return True
    return path.read_bytes()[4:12] == b"ftypheic"


def read_still_exif(path: Path) -> Image.Exif:
    """读出静图的 EXIF，JPEG 和 HEIC 都支持。

    返回的 Exif 对象用法与 Pillow 读 JPEG 得到的完全一样。
    """
    if is_heic(path):
        return read_heic_exif(path)
    with Image.open(path) as image:
        return image.getexif()


def read_still_size(path: Path) -> tuple[int, int]:
    """读出静图的像素尺寸，JPEG 和 HEIC 都支持。"""
    if is_heic(path):
        return read_heic_size(path)
    with Image.open(path) as image:
        return image.size


class StillImage:
    """静图的只读句柄，暴露尺寸与 EXIF。

    JPEG 和 HEIC 都能用——HEIC 的 EXIF 用本模块自己的容器解析拿到。
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        width, height = read_still_size(path)
        self.width = width
        self.height = height
        self.size = (width, height)
        self._exif = read_still_exif(path)

    def getexif(self) -> Image.Exif:
        return self._exif

    def load(self) -> None:
        return None

    def __enter__(self) -> StillImage:
        return self

    def __exit__(self, *_args: object) -> None:
        return None


def open_still(path: Path) -> StillImage:
    """打开静图（JPEG 或 HEIC），拿到尺寸与 EXIF。"""
    return StillImage(path)


def decode_still_to_png(path: Path, output: Path) -> Path:
    """把静图解码成 PNG，用于像素级比对。

    HEIC 的像素解码需要 ImageIO，用 macOS 自带的 sips 转换。
    """
    if not is_heic(path):
        with Image.open(path) as image:
            image.convert("RGB").save(output, format="PNG")
        return output
    import subprocess

    result = subprocess.run(
        ["sips", "-s", "format", "png", str(path), "--out", str(output)],
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise HeicReadError(f"无法把 HEIC 解码成 PNG：{result.stderr.strip()}")
    return output


def read_heic_size(path: Path) -> tuple[int, int]:
    """读出 HEIC 的像素尺寸。

    尺寸写在 ``iprp`` → ``ipco`` → ``ispe`` 里：version/flags(4) + width(4) + height(4)。

    注意 ``ipco`` 里通常有**不止一个** ``ispe``——缩略图、网格图各有一个。
    直接在字节流里搜 ``ispe`` 会先撞上缩略图那个（常见 512x512），
    尺寸就会读错。正确做法是顺着 ``pitm``（主图 item）→ ``ipma``（item 属性关联）
    找到主图真正关联的那个 ``ispe``。
    """
    data = path.read_bytes()
    top = list(_boxes(data, 0, len(data)))
    meta = next((item for item in top if item[2] == b"meta"), None)
    if meta is None:
        raise HeicReadError("HEIC 缺少 meta box")
    meta_off, meta_size, _kind, _hdr = meta
    children = list(_boxes(data, meta_off + 12, meta_off + meta_size))

    iprp = next((item for item in children if item[2] == b"iprp"), None)
    if iprp is None:
        raise HeicReadError("HEIC 缺少 iprp，无法读取尺寸")
    iprp_off, iprp_size, _kind, _hdr = iprp
    iprp_children = list(_boxes(data, iprp_off + 8, iprp_off + iprp_size))
    ipco = next((item for item in iprp_children if item[2] == b"ipco"), None)
    if ipco is None:
        raise HeicReadError("HEIC 缺少 ipco，无法读取尺寸")
    ipco_off, ipco_size, _kind, _hdr = ipco

    # ipco 里的属性按顺序编号，从 1 开始。
    properties: list[tuple[int, bytes, int]] = []  # (序号, 类型, payload 起点)
    for index, (off, size, kind, header) in enumerate(
        _boxes(data, ipco_off + 8, ipco_off + ipco_size), start=1
    ):
        properties.append((index, kind, off + header))

    primary = _primary_item_id(data, children)
    wanted = _primary_property_indexes(data, iprp_children, primary)

    sizes: list[tuple[int, int]] = []
    rotation = 0
    for index, kind, payload in properties:
        if kind != b"ispe":
            if kind == b"irot" and (not wanted or index in wanted):
                rotation = data[payload] & 0x3
            continue
        if wanted and index not in wanted:
            continue
        width = int.from_bytes(data[payload + 4 : payload + 8], "big")
        height = int.from_bytes(data[payload + 8 : payload + 12], "big")
        if width > 0 and height > 0:
            sizes.append((width, height))

    if not sizes:
        raise HeicReadError("HEIC 缺少 ispe，无法读取尺寸")
    width, height = sizes[0]
    if rotation in (1, 3):
        # irot 里的角度单位是 90 度：1 表示顺时针 90 度。
        width, height = height, width
    return width, height


def _primary_item_id(data: bytes, meta_children: list) -> int:
    """读出 ``pitm`` 指向的主图 item ID。"""
    pitm = next((item for item in meta_children if item[2] == b"pitm"), None)
    if pitm is None:
        return 0
    off, size, _kind, header = pitm
    version = data[off + header]
    if version == 0:
        return int.from_bytes(data[off + header + 4 : off + header + 6], "big")
    return int.from_bytes(data[off + header + 4 : off + header + 8], "big")


def _primary_property_indexes(data: bytes, meta_children: list, item_id: int) -> set[int]:
    """读出 ``ipma`` 里主图关联的属性序号。

    关联项在 ``flags & 1 == 0`` 时是 8 位：低 7 位是属性序号，最高位是 essential。
    解析不了就返回空集合，调用方会退回到「取全部 ispe 的第一个」。
    """
    ipma = next((item for item in meta_children if item[2] == b"ipma"), None)
    if ipma is None or item_id == 0:
        return set()
    off, size, _kind, header = ipma
    version = data[off + header]
    flags = int.from_bytes(data[off + header + 1 : off + header + 4], "big")
    wide_index = bool(flags & 0x1)
    count = int.from_bytes(data[off + header + 4 : off + header + 8], "big")
    cursor = off + header + 8
    end = off + size
    for _ in range(count):
        if cursor + (2 if version < 1 else 4) + 1 > end:
            break
        if version < 1:
            current_id = int.from_bytes(data[cursor : cursor + 2], "big")
            cursor += 2
        else:
            current_id = int.from_bytes(data[cursor : cursor + 4], "big")
            cursor += 4
        associations = data[cursor]
        cursor += 1
        indexes: set[int] = set()
        for _ in range(associations):
            step = 2 if wide_index else 1
            if cursor + step > end:
                break
            raw = int.from_bytes(data[cursor : cursor + step], "big")
            cursor += step
            indexes.add(raw & (0x7FFF if wide_index else 0x7F))
        if current_id == item_id:
            return indexes
    return set()
