# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""锁屏动态壁纸档位。

iOS 17 起支持把实况照片设为锁屏壁纸，唤醒时自动播一次动画。
但系统对这类文件有额外要求，普通实况照片不满足——所以这是一个独立的可选档位。

## iOS 的判定条件（2026-12-25 真机实测校正）

1. **主照片必须落在片段中间**，前后各有足够动态。
   主照片贴在片段首尾时，系统直接拒绝，提示「动态效果不可用」
   （英文界面是 "Motion Not Available"）。
2. **视频轨要有两条 mebx 元数据轨**：
   - ``live-photo-info``：60 个样本，每个 144 字节；sample description
     必须是真机那套 ``keys`` 描述（带 Apple 数据类型、``qsetu`` 校准 plist、
     ``dims`` / ``ctps`` 等，见 :mod:`camera_template`）；
   - ``still-image-time`` + ``still-image-transform``：1 个样本，89 字节。
3. **视频轨时间基为 600**：60 帧，``stts`` 为 59×10 + 1×40，媒体时长 630；
   带 ``edts/elst``（裁掉开头 0.05 秒、显示 1 秒）；容器时长 630。

## 配方来源

结构逐字节对齐真机实拍的 Live Photo（goLive 项目的 ``base.mov``），
只用标准库就能复现：

- ``live-photo-info`` 的 144 字节样本在真机里就是同一段常量重复 60 次；
- 主照片轨样本为 89 字节：still-image-time(-1) + 单位变换矩阵，**没有**宽高记录；
- 视频轨编码为 10-bit Main 10 HEVC、1080×1920@60fps、60 帧、
  BT.709、x265 CRF 0（见 ``transcode.build_wallpaper_transcode_command``）；
- 配对标识走 ``moov/meta`` 的 ``content.identifier``，与静图 MakerNote 配对。

## atom 解析约定

本模块内部一律用**内容**（不含 box 头）传递 atom，子级的偏移也就相对内容；
只有最外层用 ``atom(kind, content)`` 包回去时才加上头。
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

from .apple import (
    _canonical_asset_id,
    _fullbox,
    _movie_metadata,
    _pascal,
)
from .camera_template import LIVE_PHOTO_INFO_KEYS_ATOM
from .iso_bmff import atom, parse_atoms
from .models import WALLPAPER_FPS_CHOICES


# --- 配方常量 ---

# 时间基。Apple 的实况照片用 600（1/600 秒）。
WALLPAPER_TIMESCALE = 600

# 支持的壁纸刷新率：60Hz 通用；120Hz 给 ProMotion 机型（iPhone 13 Pro 及之后
# 的 Pro / Pro Max、iPhone 17 / Air / 18 全系）。30 等更低的帧率会让部分系统
# 版本判定时间轴异常，不开放。
SUPPORTED_WALLPAPER_FPS = WALLPAPER_FPS_CHOICES

# 默认配方按 60fps、60 帧（1 秒）写。
# 下面这些同名常量保留为「60fps 默认档」的值，参数化配方见 wallpaper_recipe()。
WALLPAPER_FPS = 60

# live-photo-info 轨的时间基（1/60000 秒）。
INFO_TIMESCALE = 60_000

# 主照片轨：空编辑 300 ticks = 0.5 秒，即主照片落在片段正中。
STILL_EMPTY_EDIT = 300


@dataclass(frozen=True)
class WallpaperRecipe:
    """一套壁纸配方在某个帧率下的全部时间轴参数。

    推导规则（单位都是各自的时间基）：

    - 视频轨时间基固定 600；每帧 600/fps ticks（60→10，120→5），共 fps 帧；
      末帧拉长到 4 个帧单位（真机 60fps 为 40 ticks），
      视频轨时长 = (fps + 3) 个帧单位（60→630，120→615）。
    - 视频轨的编辑列表裁掉开头 3 个帧单位（60fps 为 0.05 秒），显示 1 秒。
    - 容器时长与视频轨一致（60→630）。
    - live-photo-info 轨时间基 60000、每秒 fps 个样本，每个样本 60000/fps ticks，
      分两个 chunk 各 fps/2 个；空编辑 3 个帧单位（0.05 秒）。
    - 主照片在显示时间轴的 0.5 秒处（片段正中），即媒体帧
      ``3 + fps // 2``（60fps→33，120fps→63）。
    """

    fps: int
    frame_count: int
    frame_ticks: int
    video_stts: tuple[tuple[int, int], ...]
    video_mdhd_duration: int
    mvhd_duration: int
    video_trim: int
    video_edit_duration: int
    info_timescale: int
    info_sample_count: int
    info_sample_delta: int
    info_samples_per_chunk: int
    info_empty_edit: int
    still_empty_edit: int
    cover_frame: int


def wallpaper_recipe(fps: int = WALLPAPER_FPS) -> WallpaperRecipe:
    """按帧率生成壁纸配方；不支持的帧率抛 ValueError。"""
    if fps not in SUPPORTED_WALLPAPER_FPS:
        raise ValueError(f"锁屏壁纸刷新率只支持 {SUPPORTED_WALLPAPER_FPS} fps，收到 {fps}")
    unit = WALLPAPER_TIMESCALE // fps
    info_delta = INFO_TIMESCALE // fps
    return WallpaperRecipe(
        fps=fps,
        frame_count=fps,
        frame_ticks=unit,
        video_stts=((fps - 1, unit), (1, 4 * unit)),
        video_mdhd_duration=(fps + 3) * unit,
        mvhd_duration=(fps + 3) * unit,
        video_trim=3 * unit,
        video_edit_duration=WALLPAPER_TIMESCALE,
        info_timescale=INFO_TIMESCALE,
        info_sample_count=fps,
        info_sample_delta=info_delta,
        info_samples_per_chunk=fps // 2,
        info_empty_edit=3 * unit,
        still_empty_edit=STILL_EMPTY_EDIT,
        cover_frame=3 + fps // 2,
    )


_DEFAULT_RECIPE = wallpaper_recipe(WALLPAPER_FPS)

# 默认（60fps）配方的展开值，供既有代码与测试引用。
WALLPAPER_FRAME_COUNT = _DEFAULT_RECIPE.frame_count
WALLPAPER_VIDEO_MDHD_DURATION = _DEFAULT_RECIPE.video_mdhd_duration
WALLPAPER_MVHD_DURATION = _DEFAULT_RECIPE.mvhd_duration
WALLPAPER_VIDEO_STTS = _DEFAULT_RECIPE.video_stts
INFO_SAMPLE_DELTA = _DEFAULT_RECIPE.info_sample_delta
INFO_SAMPLE_COUNT = _DEFAULT_RECIPE.info_sample_count
INFO_SAMPLES_PER_CHUNK = _DEFAULT_RECIPE.info_samples_per_chunk
INFO_EMPTY_EDIT = _DEFAULT_RECIPE.info_empty_edit

# 144 字节的 live-photo-info 样本。取自 iOS 接受过的真实文件，
# 是中性样本（不含设备特有信息），可以原样复用。
LIVE_PHOTO_INFO_SAMPLE = bytes.fromhex(
    "000000900000000103000000bdc36d3ce3b5eb6d800000007b80ad425a2d6441"
    "0a08cb3e7feea6bd79e9f63f000080400400ff00000000000000000000000000"
    "000000000000000007000000525e873ee66e52bf1b2a6ac4d37862bf761ed23d"
    "de3f8ec313f52f39b2f04439ff309dbf1a17f1ed1b070000206796ed1b070000"
    "00000000000000000000000000000000"
)

# 主照片轨样本的变换矩阵：单位矩阵（9 个 double）。
IDENTITY_MATRIX = bytes.fromhex(
    "3ff0000000000000000000000000000000000000000000000000000000000000"
    "3ff0000000000000000000000000000000000000000000000000000000000000"
    "3ff0000000000000"
)

if len(LIVE_PHOTO_INFO_SAMPLE) != 144:
    raise RuntimeError("live-photo-info 样本应为 144 字节")


LIVE_PHOTO_INFO_KEY = b"com.apple.quicktime.live-photo-info"
STILL_IMAGE_TIME_KEY = b"com.apple.quicktime.still-image-time"
STILL_IMAGE_TRANSFORM_KEY = b"com.apple.quicktime.live-photo-still-image-transform"

# mebx 键的数据类型：0=原始数据，0x41=有符号 8 位，0x53=变换矩阵。
TYPE_RAW = 0
TYPE_SINT8 = 0x41
TYPE_TRANSFORM = 0x53


def still_image_sample(width: int = 0, height: int = 0) -> bytes:
    """构造主照片轨的样本（89 字节，与真机原生文件一致）。

    两条记录：still-image-time（值 -1）和 still-image-transform（单位矩阵）。
    真机文件**没有**第三条宽高记录；之前多写 16 字节会让 iOS 27 拒绝动态壁纸。
    ``width`` / ``height`` 仅为兼容旧调用保留，不参与编码。
    """
    del width, height
    record1 = struct.pack(">II", 9, 1) + b"\xff"
    record2 = struct.pack(">II", 80, 2) + IDENTITY_MATRIX
    return record1 + record2


# ------------------------------------------------------------------
# atom 解析辅助（内容制）
# ------------------------------------------------------------------


def _children(content: bytes) -> list:
    """列出一个 atom **内容**里的直接子级。"""
    return parse_atoms(content, 0, len(content))


def _replace_in_tree(content: bytes, kind: bytes, new: bytes) -> bytes:
    """在内容里，把第一个 ``kind`` 换成 ``new``（含头的完整 atom）。"""
    out = bytearray()
    for child in _children(content):
        if child.type == kind:
            out += new
            continue
        out += content[child.start : child.end]
    return bytes(out)


def _replace_in_children(
    parent: bytes, container: bytes, kind: bytes, new: bytes
) -> bytes:
    """把 ``parent`` 里名为 ``container`` 的子级里的 ``kind`` 换成 ``new``。

    ``new`` 是含头的完整 atom；``container`` 的外壳由本函数负责。
    """
    out = bytearray()
    for child in _children(parent):
        if child.type != container:
            out += parent[child.start : child.end]
            continue
        inner = _replace_in_tree(parent[child.payload_start : child.end], kind, new)
        out += atom(container, inner)
    return bytes(out)


# ------------------------------------------------------------------
# 元数据轨构造
# ------------------------------------------------------------------


def _mebx_key_entry(local_id: int, key: bytes, value_type: int) -> bytes:
    """构造 mebx keys 里的一条记录：``keyd``（键名）+ ``dtyp``（数据类型）。"""
    keyd = atom(b"keyd", b"mdta" + key)
    dtyp = atom(b"dtyp", _fullbox() + struct.pack(">I", value_type))
    return struct.pack(">II", 8 + len(keyd) + len(dtyp), local_id) + keyd + dtyp


def _mebx_keys(entries: list[tuple[int, bytes, int]]) -> bytes:
    return atom(
        b"keys",
        b"".join(
            _mebx_key_entry(local_id, key, value_type)
            for local_id, key, value_type in entries
        ),
    )


def _media_handler(subtype: bytes, name: bytes) -> bytes:
    """Apple 风格的媒体处理器。

    普通的 hdlr 是 ``handler_type + 12 字节保留 + 名称``；
    Apple 的元数据轨用的是 ``mhlr + subtype + appl`` 这一套。
    """
    return atom(
        b"hdlr",
        _fullbox()
        + b"mhlr"
        + subtype
        + b"appl"
        + struct.pack(">II", 0, 0)
        + _pascal(name),
    )


def _data_handler() -> bytes:
    return atom(
        b"hdlr",
        _fullbox()
        + b"dhlralisappl"
        + struct.pack(">II", 0, 0)
        + _pascal(b"Core Media Data Handler"),
    )


def _metadata_track(
    *,
    track_id: int,
    media_timescale: int,
    media_duration: int,
    empty_edit: int,
    media_edit_duration: int,
    entries: list[tuple[int, bytes, int]],
    sample_size: int,
    sample_count: int,
    sample_delta: int,
    chunk_offsets: list[int],
    samples_per_chunk: list[tuple[int, int]],
    keys_atom: bytes | None = None,
) -> bytes:
    """构造一条 mebx 元数据轨。

    与普通实况照片的 still-image-time 轨同源，差别在时间基、样本数、
    空编辑长度和键的条数。``keys_atom`` 用于直接提供真机那份完整的
    sample description 键描述（含 qsetu 校准数据）。
    """
    matrix = struct.pack(
        ">9I",
        0x00010000, 0, 0,
        0, 0x00010000, 0,
        0, 0, 0x40000000,
    )
    track_duration = empty_edit + media_edit_duration
    elst = atom(
        b"elst",
        _fullbox()
        + struct.pack(">I", 2)
        + struct.pack(">IiHH", empty_edit, -1, 1, 0)
        + struct.pack(">IiHH", media_edit_duration, 0, 1, 0),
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
    mdhd = atom(
        b"mdhd",
        _fullbox()
        + struct.pack(">IIIIHH", 0, 0, media_timescale, media_duration, 0x55C4, 0),
    )
    gmin = atom(
        b"gmin", _fullbox() + struct.pack(">HHHHhH", 0x40, 0x8000, 0x8000, 0x8000, 0, 0)
    )
    alias = atom(b"alis", _fullbox(flags=1))
    dref = atom(b"dref", _fullbox() + struct.pack(">I", 1) + alias)
    keys = keys_atom if keys_atom is not None else _mebx_keys(entries)
    mebx = atom(b"mebx", b"\x00" * 6 + struct.pack(">H", 1) + keys)
    stsd = atom(b"stsd", _fullbox() + struct.pack(">I", 1) + mebx)
    stts = atom(b"stts", _fullbox() + struct.pack(">III", 1, sample_count, sample_delta))
    stsc_payload = struct.pack(">I", len(samples_per_chunk))
    for first_chunk, count in samples_per_chunk:
        stsc_payload += struct.pack(">III", first_chunk, count, 1)
    stsc = atom(b"stsc", _fullbox() + stsc_payload)
    stsz = atom(b"stsz", _fullbox() + struct.pack(">II", sample_size, sample_count))
    stco = atom(
        b"stco",
        _fullbox()
        + struct.pack(">I", len(chunk_offsets))
        + b"".join(struct.pack(">I", offset) for offset in chunk_offsets),
    )
    stbl = atom(b"stbl", stsd + stts + stsc + stsz + stco)
    minf = atom(
        b"minf",
        atom(b"gmhd", gmin) + _data_handler() + atom(b"dinf", dref) + stbl,
    )
    mdia = atom(
        b"mdia",
        mdhd + _media_handler(b"meta", b"Core Media Metadata") + minf,
    )
    return atom(b"trak", tkhd + atom(b"edts", elst) + mdia)


def info_track(
    track_id: int, chunk_offsets: list[int], *, fps: int = WALLPAPER_FPS
) -> bytes:
    """live-photo-info 轨：每秒 fps 个相同的 144 字节样本（默认 60 个）。"""
    recipe = wallpaper_recipe(fps)
    per_chunk = recipe.info_samples_per_chunk
    return _metadata_track(
        track_id=track_id,
        media_timescale=recipe.info_timescale,
        media_duration=recipe.info_sample_count * recipe.info_sample_delta,
        empty_edit=recipe.info_empty_edit,
        media_edit_duration=WALLPAPER_TIMESCALE,
        entries=[(1, LIVE_PHOTO_INFO_KEY, TYPE_RAW)],
        sample_size=len(LIVE_PHOTO_INFO_SAMPLE),
        sample_count=recipe.info_sample_count,
        sample_delta=recipe.info_sample_delta,
        chunk_offsets=chunk_offsets,
        samples_per_chunk=[(1, per_chunk), (2, per_chunk)],
        keys_atom=LIVE_PHOTO_INFO_KEYS_ATOM,
    )


def still_track(
    track_id: int, chunk_offset: int, width: int = 0, height: int = 0
) -> bytes:
    """主照片轨：still-image-time + still-image-transform 两键（89 字节样本）。"""
    sample = still_image_sample(width, height)
    return _metadata_track(
        track_id=track_id,
        media_timescale=WALLPAPER_TIMESCALE,
        media_duration=1,
        empty_edit=STILL_EMPTY_EDIT,
        media_edit_duration=1,
        entries=[
            (1, STILL_IMAGE_TIME_KEY, TYPE_SINT8),
            (2, STILL_IMAGE_TRANSFORM_KEY, TYPE_TRANSFORM),
        ],
        sample_size=len(sample),
        sample_count=1,
        sample_delta=1,
        chunk_offsets=[chunk_offset],
        samples_per_chunk=[(1, 1)],
    )


def info_payload(*, fps: int = WALLPAPER_FPS) -> bytes:
    """live-photo-info 轨的全部样本数据（追加到 mdat 尾部）。"""
    return LIVE_PHOTO_INFO_SAMPLE * wallpaper_recipe(fps).info_sample_count


def movie_metadata(asset_id: str, **kwargs: str) -> bytes:
    """锁屏壁纸档的 moov/meta。"""
    return _movie_metadata(asset_id, **kwargs)


def video_stts(*, fps: int = WALLPAPER_FPS) -> bytes:
    """锁屏壁纸档的视频轨时间戳表。"""
    recipe = wallpaper_recipe(fps)
    payload = struct.pack(">I", len(recipe.video_stts))
    for count, delta in recipe.video_stts:
        payload += struct.pack(">II", count, delta)
    return atom(b"stts", _fullbox() + payload)


# ------------------------------------------------------------------
# MOV 组装
# ------------------------------------------------------------------


def _is_video_track(trak_content: bytes) -> bool:
    """判断一条 trak 是不是视频轨（trak_content 为 trak 的内容）。"""
    for child in _children(trak_content):
        if child.type != b"mdia":
            continue
        mdia = trak_content[child.payload_start : child.end]
        for mdia_child in _children(mdia):
            if mdia_child.type != b"hdlr":
                continue
            if mdia[mdia_child.start + 16 : mdia_child.start + 20] == b"vide":
                return True
    return False


def _tkhd_layout(trak_content: bytes) -> tuple[int, int, int]:
    """读出一条 trak 的 tkhd：返回 (version, track_id, duration 偏移)。

    偏移相对 ``trak_content``（不含 trak 头）。tkhd 的字段排布：
    v0 —— box 头(8) + version/flags(4) + creation(4) + modification(4)
          + track_ID(4) + reserved(4) + duration(4)；
    v1 —— box 头(8) + version/flags(4) + creation(8) + modification(8)
          + track_ID(4) + reserved(4) + duration(8)。
    """
    for sub in _children(trak_content):
        if sub.type != b"tkhd":
            continue
        version = trak_content[sub.start + 8]
        if version == 1:
            track_id = int.from_bytes(
                trak_content[sub.start + 28 : sub.start + 32], "big"
            )
            return version, track_id, sub.start + 36
        track_id = int.from_bytes(
            trak_content[sub.start + 20 : sub.start + 24], "big"
        )
        return version, track_id, sub.start + 28
    raise ValueError("轨道缺少 tkhd")


def _video_edts(recipe: WallpaperRecipe) -> bytes:
    """视频轨编辑列表：裁掉开头 3 个帧单位，显示 1 秒（与真机一致）。"""
    elst = atom(
        b"elst",
        _fullbox()
        + struct.pack(">I", 1)
        + struct.pack(
            ">IiHH",
            recipe.video_edit_duration,
            recipe.video_trim,
            1,
            0,
        ),
    )
    return atom(b"edts", elst)


def _patch_video_track(trak_content: bytes, recipe: WallpaperRecipe) -> bytes:
    """改写视频轨：时间基 600、时长与 stts 换成指定帧率的壁纸配方。

    ``trak_content`` 是 trak 的内容（不含 box 头），返回的也是内容。
    同时写入 ``edts``（裁掉开头 3 个帧单位、显示 1 秒），与真机一致。
    """
    out = bytearray()
    for child in _children(trak_content):
        if child.type != b"trak":
            out += trak_content[child.start : child.end]
            continue
        trak = trak_content[child.payload_start : child.end]
        if not _is_video_track(trak):
            out += atom(b"trak", trak)
            continue

        # mdhd：时间基与时长
        mdhd_offset = None
        for sub in _children(trak):
            if sub.type != b"mdia":
                continue
            mdia = trak[sub.payload_start : sub.end]
            for mdia_child in _children(mdia):
                if mdia_child.type == b"mdhd":
                    mdhd_offset = sub.payload_start + mdia_child.start
                    break
        if mdhd_offset is None:
            raise ValueError("视频轨缺少 mdhd")
        if trak[mdhd_offset + 8] != 0:
            raise ValueError("暂不支持 mdhd v1")
        patched = bytearray(trak)
        struct.pack_into(">I", patched, mdhd_offset + 20, WALLPAPER_TIMESCALE)
        struct.pack_into(
            ">I", patched, mdhd_offset + 24, recipe.video_mdhd_duration
        )
        trak = bytes(patched)

        # tkhd：时长与 mvhd 对齐（movie 时间基 600 下按配方时长）。
        # 注意不能碰 track_ID——它是槽位固定的字段，写歪会把轨道号改成 630。
        tkhd_version, _, tkhd_duration_at = _tkhd_layout(trak)
        patched = bytearray(trak)
        if tkhd_version == 1:
            struct.pack_into(">Q", patched, tkhd_duration_at, recipe.mvhd_duration)
        else:
            struct.pack_into(">I", patched, tkhd_duration_at, recipe.mvhd_duration)
        trak = bytes(patched)

        # edts：不沿用原编辑列表（原时间基不对），按壁纸配方写入真机同款
        # 的裁剪编辑。真机 base.mov 的视频轨有 elst [(600, 30)]，删掉它
        # 会让 iOS 27 判定视频时长不完整，锁屏动态开关无法打开。
        rebuilt = bytearray()
        for child in _children(trak):
            if child.type == b"edts":
                continue
            rebuilt += trak[child.start : child.end]
            if child.type == b"tkhd":
                rebuilt += _video_edts(recipe)
        trak = bytes(rebuilt)

        # stts 在 minf/stbl 里，需要两层替换。
        stbl_content = None
        minf_content = None
        for sub in _children(trak):
            if sub.type != b"mdia":
                continue
            mdia = trak[sub.payload_start : sub.end]
            for mdia_child in _children(mdia):
                if mdia_child.type != b"minf":
                    continue
                minf = mdia[mdia_child.payload_start : mdia_child.end]
                for minf_child in _children(minf):
                    if minf_child.type == b"stbl":
                        stbl_content = minf[minf_child.payload_start : minf_child.end]
                        minf_content = minf
                        break
        if stbl_content is None:
            raise ValueError("视频轨缺少 stbl")
        # stbl_content 是 stbl 的内容；替换掉里面的 stts，再包回 minf。
        new_stbl_content = _replace_in_tree(
            stbl_content, b"stts", video_stts(fps=recipe.fps)
        )
        minf_content = _replace_in_tree(
            minf_content, b"stbl", atom(b"stbl", new_stbl_content)
        )
        trak = _replace_in_children(trak, b"mdia", b"minf", atom(b"minf", minf_content))
        out += atom(b"trak", trak)
    return bytes(out)


def _patch_movie_header(
    moov_content: bytes, next_track_id: int, recipe: WallpaperRecipe
) -> bytes:
    """改写 mvhd：时间基 600、时长按配方、next_track_id。"""
    payload = bytearray(moov_content)
    for child in _children(moov_content):
        if child.type != b"mvhd":
            continue
        if payload[child.payload_start] != 0:
            raise ValueError("暂不支持 mvhd v1")
        base = child.start
        # mvhd: version/flags(4) + creation(4) + modification(4)
        #      + timescale(4) + duration(4) + ... + next_track_ID(4)
        struct.pack_into(">I", payload, base + 20, WALLPAPER_TIMESCALE)
        struct.pack_into(">I", payload, base + 24, recipe.mvhd_duration)
        struct.pack_into(">I", payload, child.end - 4, next_track_id)
    return bytes(payload)


def write_wallpaper_mov(
    source: Path,
    output: Path,
    asset_id: str,
    width: int,
    height: int,
    *,
    fps: int = WALLPAPER_FPS,
    make: str = "",
    model: str = "",
    software: str = "",
    created_at: str = "",
) -> None:
    """把转码好的视频封装成锁屏动态壁纸档的 MOV。

    与普通实况照片相比多了这些：

    - 两条 mebx 元数据轨（``live-photo-info`` 带真机 keys 描述，与主照片轨）；
    - 视频轨的时间基、stts、时长与 edts 按 ``fps`` 对应的壁纸配方改写；
    - mdat 尾部追加了两段样本数据。

    输入应当是已经按真机配方编码的 10-bit Main 10 HEVC（hvc1）、
    ``fps`` 帧每秒且共 ``fps`` 帧的视频。
    """
    recipe = wallpaper_recipe(fps)
    identifier = _canonical_asset_id(asset_id)
    data = source.read_bytes()
    top = parse_atoms(data)
    mdat = next((item for item in top if item.type == b"mdat"), None)
    moov = next((item for item in top if item.type == b"moov"), None)
    if mdat is None or moov is None:
        raise ValueError("MOV 必须包含 mdat 和 moov")

    moov_content = moov.raw(data)[8:]

    # --- 找出最大的轨道号 ---
    max_id = 0
    for child in _children(moov_content):
        if child.type != b"trak":
            continue
        trak = moov_content[child.payload_start : child.end]
        _, track_id, _ = _tkhd_layout(trak)
        max_id = max(max_id, track_id)

    info_track_id = max_id + 1
    still_track_id = max_id + 2

    # --- 组装 mdat：原视频数据 + live-photo-info 样本 + 主照片样本 ---
    old_media = data[mdat.payload_start : mdat.end]
    info_data = info_payload(fps=fps)
    still_data = still_image_sample(width, height)
    new_mdat = atom(b"mdat", old_media + info_data + still_data)

    prefix = b"".join(
        item.raw(data) for item in top if item.type not in {b"mdat", b"moov"}
    )
    new_media_start = len(prefix) + (16 if new_mdat[:4] == b"\x00\x00\x00\x01" else 8)
    delta = new_media_start - mdat.payload_start
    info_offset = new_media_start + len(old_media)
    still_offset = info_offset + len(info_data)

    # --- 组装 moov ---
    moov_content = _patch_video_track(moov_content, recipe)
    moov_content = _patch_movie_header(moov_content, still_track_id + 1, recipe)

    # 追加样本后，mdat 里所有数据都往后挪了 delta，原有 chunk 偏移要跟着修正。
    from .iso_bmff import patch_chunk_offsets

    patched = patch_chunk_offsets(atom(b"moov", moov_content), delta)
    moov_content = patched[8:]

    kept = b"".join(
        moov_content[child.start : child.end]
        for child in _children(moov_content)
        if child.type not in {b"udta", b"meta"}
    )

    chunk_stride = recipe.info_samples_per_chunk * len(LIVE_PHOTO_INFO_SAMPLE)
    additions = (
        info_track(
            info_track_id,
            [info_offset, info_offset + chunk_stride],
            fps=recipe.fps,
        )
        + still_track(still_track_id, still_offset, width, height)
        + movie_metadata(
            identifier,
            make=make,
            model=model,
            software=software,
            created_at=created_at,
        )
    )
    new_moov = atom(b"moov", kept + additions)
    output.write_bytes(prefix + new_mdat + new_moov)
