# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""实况照片的提取、修复与元数据搬运。

这些是把**已有**的实况照片处理好的工具，和生成器是两条不同的路：
- ``extract``：从配对资源里取出静图、视频或每一帧；
- ``repair``：修复损坏的配对元数据（最常见的是内容标识不一致）；
- ``copy-meta``：在两张图片之间搬运 EXIF / XMP。
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .apple import inspect_live_mov, inspect_live_still, rewrite_live_still_identifier
from .heic import (
    HeicReadError,
    convert_to_heic,
    decode_still_to_png,
    heic_supported,
    is_heic,
    read_still_exif,
)
from .jpeg import extract_standard_xmp, insert_xmp


class ToolError(RuntimeError):
    """工具使用上的可读错误。"""


def _read(path: Path) -> bytes:
    """读文件并把系统错误换成可读提示。"""
    try:
        return path.read_bytes()
    except FileNotFoundError as exc:
        raise ToolError(f"找不到文件：{path}") from exc
    except OSError as exc:
        detail = exc.strerror or str(exc)
        raise ToolError(f"无法读取 {path.name}：{detail}") from exc


def detect_layout(path: Path) -> str:
    """判断一个文件属于哪种实况照片布局。

    Apple 的配对资源由**两个独立文件**组成（静图 + MOV），不是单文件容器，
    所以静图本身只能判断出"是不是普通图片"，视频另算。
    """
    data = _read(path)
    suffix = path.suffix.lower()
    if suffix in {".jpg", ".jpeg", ".heic"}:
        return "still"
    if suffix in {".mov", ".mp4"}:
        return "movie"
    if data.startswith(b"\xff\xd8"):
        return "still"
    if len(data) > 12 and data[4:8] == b"ftyp":
        return "movie"
    raise ToolError(f"{path.name} 不是可识别的图片或视频文件")


def _find_sibling_movie(source: Path) -> Path | None:
    """找同名同目录的配对视频。"""
    for suffix in (".mov", ".mp4"):
        candidate = source.with_suffix(suffix)
        if candidate.is_file() and candidate != source:
            return candidate
    return None


def extract(
    source: Path,
    output: Path,
    *,
    image: bool = True,
    video: bool = True,
    frames: bool = False,
    frame_format: str = "jpg",
) -> list[Path]:
    """从实况照片配对资源里取出静图、视频和每一帧。

    静图与视频是独立文件：给出静图时会在同目录找同名视频，反之亦然。
    """
    layout = detect_layout(source)
    produced: list[Path] = []
    output.mkdir(parents=True, exist_ok=True)
    stem = source.stem

    movie: Path | None = None
    still: Path | None = None
    if layout == "still":
        still = source
        movie = _find_sibling_movie(source)
    else:
        movie = source
        sibling = source.with_suffix(".jpg")
        if not sibling.is_file():
            sibling = source.with_suffix(".heic")
        still = sibling if sibling.is_file() else None

    if image:
        if still is None:
            raise ToolError(
                f"找不到 {source.stem} 对应的静图文件，"
                "Apple 实况照片的静图与视频必须成对存在"
            )
        target = output / still.name
        shutil.copy2(still, target)
        produced.append(target)

    if video:
        if movie is None:
            raise ToolError(
                f"找不到 {source.stem} 对应的视频文件，"
                "Apple 实况照片的静图与视频必须成对存在"
            )
        target = output / movie.name
        shutil.copy2(movie, target)
        produced.append(target)

    if frames:
        if movie is None:
            raise ToolError("导出帧需要配对的视频文件")
        produced.extend(_export_frames(movie, output, frame_format))

    return produced


def _export_frames(source: Path, output: Path, frame_format: str) -> list[Path]:
    """把视频拆成每一帧。"""
    from .tools import Toolchain

    toolchain = Toolchain.discover()
    video = output / f"{source.stem}_frames"
    video.mkdir(parents=True, exist_ok=True)
    suffix = "jpg" if frame_format.lower() in {"jpg", "jpeg"} else frame_format.lower()
    command = [
        str(toolchain.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(source),
        str(video / f"frame_%04d.{suffix}"),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise ToolError(f"导出帧失败：{(result.stderr or '')[-300:]}")
    return sorted(video.glob(f"frame_*.{suffix}"))


def repair(source: Path, output: Path) -> dict[str, object]:
    """修复配对关系被破坏的实况照片。

    最常见的损坏是静图与视频的内容标识对不上——文件各自被改写、
    或者从不同来源各取一半拼在一起。这时系统认不出这是一对，
    相册里就只显示静态图。

    修法是以视频里的标识为准，重写静图的 MakerNote。
    """
    layout = detect_layout(source)
    output.mkdir(parents=True, exist_ok=True)
    if layout != "still":
        raise ToolError(
            f"请指定静图文件（{source.name} 是视频），修复以静图为准"
        )
    movie = _find_sibling_movie(source)
    if movie is None:
        raise ToolError(
            f"找不到 {source.stem} 对应的视频文件，无法确定正确的配对标识"
        )

    try:
        mov_identifier = inspect_live_mov(movie).asset_id
    except ValueError as exc:
        raise ToolError(f"视频文件读取失败：{exc}") from exc

    try:
        still_identifier = inspect_live_still(source)
    except ValueError:
        still_identifier = ""

    if still_identifier == mov_identifier:
        report: dict[str, object] = {
            "repaired": False,
            "reason": "静图与视频的配对标识一致，无需修复",
        }
    else:
        target = output / source.name
        try:
            rewrite_live_still_identifier(source, target, mov_identifier)
        except ValueError as exc:
            raise ToolError(f"修复静图失败：{exc}") from exc
        except OSError as exc:
            detail = exc.strerror or str(exc)
            raise ToolError(f"无法写入 {target.name}：{detail}") from exc
        report = {
            "repaired": True,
            "previous_identifier": still_identifier,
            "identifier": mov_identifier,
            "output": str(target),
        }
    report["layout"] = layout
    return report


def _write_exif_to_heic(target: Path, destination: Path, payload: bytes) -> None:
    """给 HEIC 目标写入 EXIF：解码 → 带 EXIF 存 JPEG → 用 sips 编回 HEIC。"""
    import tempfile

    from PIL import Image

    if not heic_supported():
        raise ToolError("当前系统不支持写入 HEIC")
    destination.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            png = decode_still_to_png(target, work / "target.png")
            jpeg = work / "target.jpg"
            with Image.open(png) as image:
                image.convert("RGB").save(
                    jpeg,
                    format="JPEG",
                    quality=95,
                    subsampling=0,
                    exif=payload,
                )
            convert_to_heic(jpeg, destination)
    except (OSError, ValueError, RuntimeError) as exc:
        detail = exc.strerror if isinstance(exc, OSError) else None
        raise ToolError(f"无法写入 {destination.name}：{detail or exc}") from exc


def copy_meta(
    source: Path,
    target: Path,
    output: Path,
    *,
    include: tuple[str, ...] = ("exif", "xmp"),
) -> dict[str, object]:
    """把一张图片的元数据搬到另一张图片上。

    JPEG 与 HEIC 都能作为元数据来源；目标为 HEIC 时通过 sips 往返写入 EXIF
    （HEIC 的 XMP 暂不支持写入）。
    """
    from PIL import Image

    if "exif" in include:
        try:
            payload = read_still_exif(source).tobytes()
        except FileNotFoundError as exc:
            raise ToolError(f"找不到文件：{source}") from exc
        except HeicReadError as exc:
            raise ToolError(f"无法读取 {source.name}：{exc}") from exc
        except OSError as exc:
            detail = exc.strerror or str(exc)
            raise ToolError(f"无法读取 {source.name}：{detail}") from exc
    else:
        payload = b""
    xmp = b""
    if "xmp" in include and not is_heic(target):
        try:
            xmp = extract_standard_xmp(_read(target))
        except ValueError:
            xmp = b""
    output.mkdir(parents=True, exist_ok=True)
    destination = output / target.name
    if payload:
        if is_heic(target):
            _write_exif_to_heic(target, destination, payload)
        else:
            try:
                with Image.open(target) as image:
                    image.save(destination, exif=payload)
            except OSError as exc:
                detail = exc.strerror or str(exc)
                raise ToolError(f"无法写入 {destination.name}：{detail}") from exc
            if xmp:
                destination.write_bytes(insert_xmp(destination.read_bytes(), xmp))
    else:
        data = _read(target)
        if xmp:
            data = insert_xmp(data, xmp)
        destination.write_bytes(data)
    return {
        "source": str(source),
        "target": str(target),
        "output": str(destination),
        "copied": list(include),
    }
