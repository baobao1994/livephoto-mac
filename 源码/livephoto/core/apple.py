# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import re
import struct
import tempfile
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import ExifTags, Image

from .capture import apply_capture_metadata
from .heic import HeicReadError
from .iso_bmff import Atom, atom, child_atoms, first_child, parse_atoms, patch_chunk_offsets


CONTENT_KEY = b"com.apple.quicktime.content.identifier"
STILL_TIME_KEY = b"com.apple.quicktime.still-image-time"
TIMED_SAMPLE = b"\x00\x00\x00\x09\x00\x00\x00\x01\xff"

# 真实 iPhone 文件里 moov/meta 还带这几个键。缺了不影响配对，
# 但成品就不像 iPhone 原生产物，部分第三方解析器与「设为壁纸」路径会因此降级处理。
AUTO_KEY = b"com.apple.quicktime.live-photo.auto"
VITALITY_KEY = b"com.apple.quicktime.live-photo.vitality-score"
VITALITY_VERSION_KEY = b"com.apple.quicktime.live-photo.vitality-scoring-version"
MAKE_KEY = b"com.apple.quicktime.make"
MODEL_KEY = b"com.apple.quicktime.model"
SOFTWARE_KEY = b"com.apple.quicktime.software"
DATE_KEY = b"com.apple.quicktime.creationdate"

# Apple 的 ilst 数据类型编号
TYPE_TEXT = 1
TYPE_SINT = 21
TYPE_UINT = 22
TYPE_FLOAT = 23


@dataclass(frozen=True, slots=True)
class LiveMovInfo:
    asset_id: str
    still_time: float
    video_track_id: int
    metadata_track_id: int
    video_chunk_offset: int
    metadata_chunk_offset: int
    sample_value: int


def _canonical_asset_id(asset_id: str) -> str:
    try:
        return str(uuid.UUID(asset_id)).upper()
    except (ValueError, AttributeError) as exc:
        raise ValueError("Apple 资产标识必须是标准 UUID") from exc


def apple_maker_note(asset_id: str) -> bytes:
    identifier = _canonical_asset_id(asset_id).encode("ascii")
    return (
        b"Apple iOS\x00\x00\x01MM"
        + b"\x00\x01"
        + b"\x00\x11\x00\x02"
        + struct.pack(">I", len(identifier) + 1)
        + struct.pack(">I", 32)
        + b"\x00\x00\x00\x00"
        + identifier
        + b"\x00"
    )


def _patch_maker_note_type(data: bytes) -> bytes:
    """Pillow writes MakerNote as BYTE; Apple expects UNDEFINED (type 7)."""
    buffer = bytearray(data)
    position = 2
    while position + 4 <= len(buffer):
        if buffer[position] != 0xFF:
            break
        marker = buffer[position + 1]
        if marker in (0xD8, 0xD9):
            position += 2
            continue
        if marker == 0xDA:
            break
        length = int.from_bytes(buffer[position + 2 : position + 4], "big")
        if length < 2:
            break
        segment_end = position + 2 + length
        if segment_end > len(buffer):
            break
        offset = position + 4
        if marker == 0xE1 and buffer[offset : offset + 6] == b"Exif\x00\x00":
            tiff = offset + 6
            byteorder = "little" if buffer[tiff : tiff + 2] == b"II" else "big"
            if buffer[tiff : tiff + 4] not in (b"II*\x00", b"MM\x00*"):
                break
            ifd0 = tiff + int.from_bytes(
                buffer[tiff + 4 : tiff + 8], byteorder
            )
            visited: set[int] = set()

            def patch_ifd(ifd_offset: int) -> int | None:
                if ifd_offset in visited:
                    return None
                visited.add(ifd_offset)
                count = int.from_bytes(buffer[ifd_offset : ifd_offset + 2], byteorder)
                if ifd_offset + 2 + count * 12 > segment_end:
                    return None
                exif_ifd = None
                for index in range(count):
                    entry = ifd_offset + 2 + index * 12
                    tag = int.from_bytes(buffer[entry : entry + 2], byteorder)
                    if tag == 0x8769:
                        exif_ifd = tiff + int.from_bytes(
                            buffer[entry + 8 : entry + 12], byteorder
                        )
                    elif tag == 0x927C:
                        buffer[entry + 2 : entry + 4] = (7).to_bytes(
                            2, byteorder
                        )
                return exif_ifd

            exif_ifd = patch_ifd(ifd0)
            if exif_ifd is not None:
                patch_ifd(exif_ifd)
            return bytes(buffer)
        position = segment_end
    raise ValueError("JPEG 中缺少可修正的 EXIF MakerNote")


def _jpeg_exif_makernote_type(data: bytes) -> int | None:
    """Return the MakerNote IFD entry type, only when it lives in the Exif IFD."""
    position = 2
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return None
        marker = data[position + 1]
        if marker in (0xD8, 0xD9):
            position += 2
            continue
        if marker == 0xDA:
            return None
        length = int.from_bytes(data[position + 2 : position + 4], "big")
        if length < 2:
            return None
        segment_end = position + 2 + length
        if segment_end > len(data):
            return None
        offset = position + 4
        if marker == 0xE1 and data[offset : offset + 6] == b"Exif\x00\x00":
            tiff = offset + 6
            byteorder = "little" if data[tiff : tiff + 2] == b"II" else "big"
            if data[tiff : tiff + 4] not in (b"II*\x00", b"MM\x00*"):
                return None
            ifd0 = tiff + int.from_bytes(data[tiff + 4 : tiff + 8], byteorder)
            ifd0_count = int.from_bytes(data[ifd0 : ifd0 + 2], byteorder)
            exif_ifd = None
            for index in range(ifd0_count):
                entry = ifd0 + 2 + index * 12
                if int.from_bytes(data[entry : entry + 2], byteorder) == 0x8769:
                    exif_ifd = tiff + int.from_bytes(
                        data[entry + 8 : entry + 12], byteorder
                    )
                    break
            if exif_ifd is None:
                return None
            count = int.from_bytes(data[exif_ifd : exif_ifd + 2], byteorder)
            for index in range(count):
                entry = exif_ifd + 2 + index * 12
                if int.from_bytes(data[entry : entry + 2], byteorder) == 0x927C:
                    return int.from_bytes(data[entry + 2 : entry + 4], byteorder)
            return None
        position = segment_end
    return None


def write_live_jpeg(
    source: Path,
    output: Path,
    asset_id: str,
    *,
    captured_at: datetime | None = None,
    model: str = "",
    location: tuple[float, float] | None = None,
) -> None:
    """写出 Apple Live Photo 的静态图。

    ``source`` 是从最终视频里抽出的无损封面帧，可以是 PNG 或 JPEG。
    """
    note = apple_maker_note(asset_id)
    with Image.open(source) as original:
        image = original.convert("RGB")
        exif = original.getexif()
        exif[0x010F] = "Apple"
        exif[0x0110] = model.strip() or "Video to Live Photo"
        exif[0x0131] = "Video to Live Photo"
        exif.pop(0x927C, None)
        exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
        exif_ifd[0x927C] = note
        apply_capture_metadata(
            exif,
            captured_at=captured_at,
            location=location,
        )
        save_args: dict[str, object] = {
            "format": "JPEG",
            "quality": 95,
            "subsampling": 0,
            "exif": exif,
        }
        if original.info.get("icc_profile"):
            save_args["icc_profile"] = original.info["icc_profile"]
        image.save(output, **save_args)
    output.write_bytes(_patch_maker_note_type(output.read_bytes()))


def rewrite_live_still_identifier(source: Path, output: Path, asset_id: str) -> None:
    """把静图的 Apple 配对标识改写成 ``asset_id``，保持载体格式不变。

    JPEG 走 Pillow 重写 EXIF；HEIC 的 MakerNote 里是等长的 ASCII UUID，
    直接在字节层原地替换，不重新编码画面、也不动其他 EXIF 字段。
    HEIC 里没有可改写的 MakerNote 时，退回"解码 → 带新 MakerNote 重写 →
    用 sips 编回 HEIC"。
    """
    canonical = _canonical_asset_id(asset_id)
    data = source.read_bytes()
    if source.suffix.lower() in {".heic", ".heif"} or data[4:12] == b"ftypheic":
        from .heic import convert_to_heic, decode_still_to_png, heic_supported

        try:
            old_id = inspect_live_still(source)
        except ValueError:
            old_id = ""
        old_bytes = old_id.encode("ascii")
        new_bytes = canonical.encode("ascii")
        if old_bytes and len(old_bytes) == len(new_bytes) and old_bytes in data:
            output.write_bytes(data.replace(old_bytes, new_bytes))
            if inspect_live_still(output) == canonical:
                return
        if not heic_supported():
            raise ValueError(
                "HEIC 里没有可改写的 Apple MakerNote，且当前系统无法编出新的 HEIC"
            )
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            png = decode_still_to_png(source, work / "frame.png")
            jpeg = work / "frame.jpg"
            write_live_jpeg(png, jpeg, canonical)
            convert_to_heic(jpeg, output)
        return
    write_live_jpeg(source, output, canonical)


def _parse_apple_makernote(note: bytes) -> str:
    """从 Apple MakerNote 字节里取出配对标识。

    JPEG 和 HEIC 里的 MakerNote 结构完全一致（Apple iOS 头 + tag 17 + UUID），
    所以这段解析与载体无关。
    """
    if not note.startswith(b"Apple iOS\x00\x00\x01MM"):
        raise ValueError("静图缺少 Apple MakerNote")
    if len(note) < 69 or note[16:18] != b"\x00\x11" or note[18:20] != b"\x00\x02":
        raise ValueError("Apple MakerNote 缺少内容标识 tag 17")
    count = int.from_bytes(note[20:24], "big")
    offset = int.from_bytes(note[24:28], "big")
    raw = note[offset : offset + count].rstrip(b"\x00")
    try:
        return _canonical_asset_id(raw.decode("ascii"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise ValueError("Apple MakerNote 内容标识无效") from exc


def inspect_live_still(path: Path) -> str:
    """读出静图里的 Apple 配对标识。

    JPEG 走 Pillow 读 EXIF；HEIC 走自己的容器解析（Pillow 读不了 HEIC 的 EXIF，
    那需要 pillow-heif）。两种载体最终都拿到同一份 Apple MakerNote。
    """
    data = path.read_bytes()
    if path.suffix.lower() in {".heic", ".heif"} or data[4:12] == b"ftypheic":
        from .heic import read_heic_exif

        try:
            exif = read_heic_exif(path)
        except HeicReadError as exc:
            raise ValueError(f"无法读取 HEIC 的 EXIF：{exc}") from exc
        note = exif.get_ifd(ExifTags.IFD.Exif).get(0x927C)
        if not isinstance(note, bytes):
            raise ValueError("HEIC 缺少 Apple MakerNote")
        return _parse_apple_makernote(note)
    with Image.open(path) as image:
        exif = image.getexif()
        note = exif.get_ifd(ExifTags.IFD.Exif).get(0x927C)
    if _jpeg_exif_makernote_type(data) != 7:
        raise ValueError("Apple MakerNote 必须位于 EXIF IFD 且类型为 UNDEFINED")
    if not isinstance(note, bytes):
        raise ValueError("JPEG 缺少 Apple MakerNote")
    return _parse_apple_makernote(note)


def inspect_live_jpeg(path: Path) -> str:
    """读出 JPEG 静图里的 Apple 配对标识。"""
    return inspect_live_still(path)


def _fullbox(version: int = 0, flags: int = 0) -> bytes:
    return bytes((version,)) + flags.to_bytes(3, "big")


def _movie_metadata(
    asset_id: str,
    *,
    make: str = "",
    model: str = "",
    software: str = "",
    created_at: str = "",
) -> bytes:
    """构造 moov/meta。

    键的顺序必须和 ilst 里的索引一一对应（ilst 用 1 起始的位置寻址），
    任何增删都要同时重排两边。

    值的类型不能统一写成字符串：``live-photo.auto`` 是无符号整数、
    ``vitality-score`` 是浮点、``vitality-scoring-version`` 是有符号整数。
    类型写错的话，键名检查能过，但 Apple 的解析器读不出正确数值。
    """
    identifier = _canonical_asset_id(asset_id).encode("ascii")
    ordered: list[tuple[bytes, int, bytes]] = [
        (CONTENT_KEY, TYPE_TEXT, identifier),
        (AUTO_KEY, TYPE_UINT, struct.pack(">I", 1)),
        # 活力分低于 0.5 时 iOS 不显示影片内容，1.0 表示满活力。
        (VITALITY_KEY, TYPE_FLOAT, struct.pack(">f", 1.0)),
        (VITALITY_VERSION_KEY, TYPE_SINT, struct.pack(">q", 4)),
    ]
    for key, text in (
        (MAKE_KEY, make),
        (MODEL_KEY, model),
        (SOFTWARE_KEY, software),
        (DATE_KEY, created_at),
    ):
        if text:
            ordered.append((key, TYPE_TEXT, text.encode("utf-8")))

    hdlr = atom(
        b"hdlr",
        _fullbox() + b"\x00" * 4 + b"mdta" + b"\x00" * 12 + b"\x00\x00",
    )
    key_entries = b"".join(
        struct.pack(">I4s", 8 + len(key), b"mdta") + key
        for key, _value_type, _value in ordered
    )
    keys = atom(b"keys", _fullbox() + struct.pack(">I", len(ordered)) + key_entries)
    items = b"".join(
        atom(
            struct.pack(">I", index),
            atom(b"data", struct.pack(">II", value_type, 0) + value),
        )
        for index, (_key, value_type, value) in enumerate(ordered, start=1)
    )
    return atom(b"meta", hdlr + keys + atom(b"ilst", items))


def _pascal(text: bytes) -> bytes:
    if len(text) > 255:
        raise ValueError("Pascal 字符串过长")
    return bytes((len(text),)) + text


def _timed_metadata_track(
    track_id: int,
    video_track_id: int,
    timescale: int,
    cover_ticks: int,
    sample_offset: int,
) -> bytes:
    track_duration = cover_ticks + 1
    matrix = struct.pack(
        ">9I",
        0x00010000,
        0,
        0,
        0,
        0x00010000,
        0,
        0,
        0,
        0x40000000,
    )
    tkhd = atom(
        b"tkhd",
        _fullbox(flags=0x0F)
        + struct.pack(">IIIII", 0, 0, track_id, 0, track_duration)
        + b"\x00" * 8
        + struct.pack(">hhhh", 0, 0, 0, 0)
        + matrix
        + struct.pack(">II", 0, 0),
    )

    edits: list[bytes] = []
    if cover_ticks:
        edits.append(struct.pack(">IiHH", cover_ticks, -1, 1, 0))
    edits.append(struct.pack(">IiHH", 1, 0, 1, 0))
    elst = atom(b"elst", _fullbox() + struct.pack(">I", len(edits)) + b"".join(edits))
    edts = atom(b"edts", elst)
    tref = atom(b"tref", atom(b"cdsc", struct.pack(">I", video_track_id)))

    mdhd = atom(
        b"mdhd",
        _fullbox()
        + struct.pack(">IIII", 0, 0, timescale, 1)
        + struct.pack(">HH", 0x55C4, 0),
    )
    metadata_name = b"Core Media Metadata"
    hdlr = atom(
        b"hdlr",
        _fullbox()
        + b"mhlrmetaappl"
        + struct.pack(">II", 1, 0)
        + _pascal(metadata_name),
    )

    gmin = atom(
        b"gmin",
        _fullbox() + struct.pack(">H3HHH", 0x0040, 0x8000, 0x8000, 0x8000, 0, 0),
    )
    gmhd = atom(b"gmhd", gmin)
    data_name = b"Core Media Data Handler"
    data_hdlr = atom(
        b"hdlr",
        _fullbox()
        + b"dhlralisappl"
        + struct.pack(">II", 0, 0)
        + _pascal(data_name),
    )
    alias = atom(b"alis", _fullbox(flags=1))
    dref = atom(b"dref", _fullbox() + struct.pack(">I", 1) + alias)
    dinf = atom(b"dinf", dref)

    keyd = atom(b"keyd", b"mdta" + STILL_TIME_KEY)
    dtyp = atom(b"dtyp", _fullbox() + struct.pack(">I", 0x41))
    key_record = struct.pack(">II", 8 + len(keyd) + len(dtyp), 1) + keyd + dtyp
    keys = atom(b"keys", key_record)
    mebx = atom(b"mebx", b"\x00" * 6 + struct.pack(">H", 1) + keys)
    stsd = atom(b"stsd", _fullbox() + struct.pack(">I", 1) + mebx)
    stts = atom(b"stts", _fullbox() + struct.pack(">III", 1, 1, 1))
    stsc = atom(b"stsc", _fullbox() + struct.pack(">IIII", 1, 1, 1, 1))
    stsz = atom(b"stsz", _fullbox() + struct.pack(">II", 0, 1) + struct.pack(">I", len(TIMED_SAMPLE)))
    if sample_offset <= 0xFFFFFFFF:
        chunk_offsets = atom(b"stco", _fullbox() + struct.pack(">II", 1, sample_offset))
    else:
        chunk_offsets = atom(b"co64", _fullbox() + struct.pack(">IQ", 1, sample_offset))
    stbl = atom(b"stbl", stsd + stts + stsc + stsz + chunk_offsets)
    minf = atom(b"minf", gmhd + data_hdlr + dinf + stbl)
    mdia = atom(b"mdia", mdhd + hdlr + minf)
    return atom(b"trak", tkhd + edts + tref + mdia)


def _movie_timescale(data: bytes, moov: Atom) -> int:
    mvhd = first_child(data, moov, b"mvhd")
    if mvhd is None:
        raise ValueError("MOV 缺少 mvhd")
    version = data[mvhd.payload_start]
    position = mvhd.start + (28 if version == 1 else 20)
    if position + 4 > mvhd.end:
        raise ValueError("MOV mvhd 不完整")
    timescale = int.from_bytes(data[position : position + 4], "big")
    if timescale <= 0:
        raise ValueError("MOV 时间基无效")
    return timescale


def _track_id(data: bytes, trak: Atom) -> int:
    tkhd = first_child(data, trak, b"tkhd")
    if tkhd is None:
        raise ValueError("MOV 轨道缺少 tkhd")
    version = data[tkhd.payload_start]
    position = tkhd.start + (28 if version == 1 else 20)
    return int.from_bytes(data[position : position + 4], "big")


def _track_handler(data: bytes, trak: Atom) -> bytes | None:
    mdia = first_child(data, trak, b"mdia")
    if mdia is None:
        return None
    hdlr = first_child(data, mdia, b"hdlr")
    if hdlr is None or hdlr.start + 20 > hdlr.end:
        return None
    return data[hdlr.start + 16 : hdlr.start + 20]


def _top_required(data: bytes) -> tuple[list[Atom], Atom, Atom, Atom]:
    top = parse_atoms(data)
    try:
        ftyp = next(item for item in top if item.type == b"ftyp")
        mdat = next(item for item in top if item.type == b"mdat")
        moov = next(item for item in top if item.type == b"moov")
    except StopIteration as exc:
        raise ValueError("MOV 必须包含 ftyp、mdat 和 moov") from exc
    return top, ftyp, mdat, moov


def write_live_mov(
    source: Path,
    output: Path,
    asset_id: str,
    still_time: float,
    duration: float,
    *,
    make: str = "",
    model: str = "",
    software: str = "",
    created_at: str = "",
) -> None:
    identifier = _canonical_asset_id(asset_id)
    if duration <= 0 or not 0 <= still_time <= duration:
        raise ValueError("Apple 封面时刻必须位于视频片段内")
    data = source.read_bytes()
    top, _ftyp, mdat, moov = _top_required(data)
    timescale = _movie_timescale(data, moov)
    tracks = [item for item in child_atoms(data, moov) if item.type == b"trak"]
    ids = [_track_id(data, item) for item in tracks]
    video = next((item for item in tracks if _track_handler(data, item) == b"vide"), None)
    if video is None:
        raise ValueError("MOV 中没有可关联的视频轨")
    video_track_id = _track_id(data, video)
    metadata_track_id = max(ids, default=0) + 1
    cover_ticks = round(still_time * timescale)
    max_tick = max(0, round(duration * timescale) - 1)
    cover_ticks = min(max(0, cover_ticks), max_tick)

    prefix = b"".join(item.raw(data) for item in top if item.type not in {b"mdat", b"moov"})
    old_media = data[mdat.payload_start : mdat.end]
    new_mdat = atom(b"mdat", old_media + TIMED_SAMPLE)
    new_media_start = len(prefix) + (16 if new_mdat[:4] == b"\x00\x00\x00\x01" else 8)
    delta = new_media_start - mdat.payload_start
    sample_offset = new_media_start + len(old_media)

    patched_moov = patch_chunk_offsets(moov.raw(data), delta)
    parsed_patched_moov = parse_atoms(patched_moov)[0]
    # FFmpeg 会在 udta 里写一段自己的 encoder 标记（"Lavfxx"）。
    # 真机文件没有这段，而且它会让 Apple 的解析器多读出一条 software，
    # 与我们写的 com.apple.quicktime.software 打架——这里直接去掉整个 udta。
    original_children = b"".join(
        patched_moov[child.start : child.end]
        for child in parse_atoms(
            patched_moov, parsed_patched_moov.payload_start, parsed_patched_moov.end
        )
        if child.type != b"udta"
    )
    additions = _movie_metadata(
        identifier,
        make=make,
        model=model,
        software=software,
        created_at=created_at,
    ) + _timed_metadata_track(
        metadata_track_id,
        video_track_id,
        timescale,
        cover_ticks,
        sample_offset,
    )
    new_moov = atom(b"moov", original_children + additions)
    output.write_bytes(prefix + new_mdat + new_moov)


def _first_chunk_offset(data: bytes, trak: Atom) -> int:
    mdia = first_child(data, trak, b"mdia")
    minf = first_child(data, mdia, b"minf") if mdia else None
    stbl = first_child(data, minf, b"stbl") if minf else None
    if stbl is None:
        raise ValueError("MOV 轨道缺少 sample table")
    table = first_child(data, stbl, b"stco") or first_child(data, stbl, b"co64")
    if table is None:
        raise ValueError("MOV 轨道缺少 chunk offset")
    count = int.from_bytes(data[table.payload_start + 4 : table.payload_start + 8], "big")
    if count < 1:
        raise ValueError("MOV chunk offset 为空")
    width = 4 if table.type == b"stco" else 8
    start = table.payload_start + 8
    return int.from_bytes(data[start : start + width], "big")


def _cover_ticks(data: bytes, trak: Atom) -> int:
    edts = first_child(data, trak, b"edts")
    elst = first_child(data, edts, b"elst") if edts else None
    if elst is None:
        return 0
    version = data[elst.payload_start]
    count = int.from_bytes(data[elst.payload_start + 4 : elst.payload_start + 8], "big")
    position = elst.payload_start + 8
    if count >= 2:
        if version == 0:
            duration = int.from_bytes(data[position : position + 4], "big")
            media_time = int.from_bytes(data[position + 4 : position + 8], "big", signed=True)
        else:
            duration = int.from_bytes(data[position : position + 8], "big")
            media_time = int.from_bytes(data[position + 8 : position + 16], "big", signed=True)
        if media_time == -1:
            return duration
    return 0


def inspect_live_mov(path: Path) -> LiveMovInfo:
    data = path.read_bytes()
    _top, _ftyp, _mdat, moov = _top_required(data)
    timescale = _movie_timescale(data, moov)
    moov_bytes = moov.raw(data)
    if CONTENT_KEY not in moov_bytes:
        raise ValueError("MOV 缺少 Apple content identifier 键")
    ids = re.findall(rb"[0-9A-Fa-f]{8}(?:-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}", moov_bytes)
    if not ids:
        raise ValueError("MOV 缺少 Apple 资产 UUID")
    identifier = _canonical_asset_id(ids[-1].decode("ascii"))
    tracks = [item for item in child_atoms(data, moov) if item.type == b"trak"]
    video = next((item for item in tracks if _track_handler(data, item) == b"vide"), None)
    metadata = next(
        (
            item
            for item in tracks
            if _track_handler(data, item) == b"meta"
            and STILL_TIME_KEY in item.raw(data)
        ),
        None,
    )
    if video is None or metadata is None:
        raise ValueError("MOV 缺少视频轨或 still-image-time 元数据轨")
    metadata_offset = _first_chunk_offset(data, metadata)
    if data[metadata_offset : metadata_offset + 8] != TIMED_SAMPLE[:8]:
        raise ValueError("MOV still-image-time sample 结构无效")
    value = struct.unpack("b", data[metadata_offset + 8 : metadata_offset + 9])[0]
    return LiveMovInfo(
        asset_id=identifier,
        still_time=_cover_ticks(data, metadata) / timescale,
        video_track_id=_track_id(data, video),
        metadata_track_id=_track_id(data, metadata),
        video_chunk_offset=_first_chunk_offset(data, video),
        metadata_chunk_offset=metadata_offset,
        sample_value=value,
    )
