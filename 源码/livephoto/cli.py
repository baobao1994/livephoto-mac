# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core.models import (
    ASPECT_ORDER,
    WALLPAPER_FPS_CHOICES,
    ConversionOptions,
)
from .core.wallpaper_devices import (
    DEFAULT_WALLPAPER_DEVICE_KEY,
    WALLPAPER_DEVICES,
    get_wallpaper_device,
)
from .core.macos_photos import import_live_photo, open_photos_app
from .core.pipeline import Converter
from .core.tools import Toolchain


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="video-to-live-photo", description="视频转 Live 图兼容包")
    subparsers = parser.add_subparsers(dest="command", required=True)
    convert = subparsers.add_parser("convert", help="转换一个视频")
    convert.add_argument(
        "input", type=Path, nargs="+", help="输入一个或多个视频"
    )
    convert.add_argument("--output", type=Path, required=True, help="输出目录")
    convert.add_argument("--start", type=float, default=0.0, help="片段开始秒数")
    convert.add_argument("--duration", type=float, default=3.0, help="片段时长，1 到 15 秒")
    convert.add_argument("--cover", type=float, help="封面在原视频中的秒数，默认片段中点")
    convert.add_argument(
        "--aspect",
        choices=ASPECT_ORDER,
        default="original",
        help="目标画面比例，默认保持源视频比例",
    )
    convert.add_argument(
        "--cover-image",
        type=Path,
        help="用指定的图片作封面（会按目标比例居中裁切）",
    )
    convert.add_argument(
        "--lock-screen-wallpaper",
        action="store_true",
        help="额外生成一套锁屏动态壁纸档（HEVC，带 iOS 锁屏壁纸所需的元数据轨）。"
        "分辨率与刷新率默认通用 1080x1920 / 60fps，可用 --wallpaper-device "
        "和 --wallpaper-fps 按机型指定",
    )
    convert.add_argument(
        "--wallpaper-device",
        default=DEFAULT_WALLPAPER_DEVICE_KEY,
        metavar="KEY",
        help="锁屏壁纸机型档位（键名用 `wallpaper-devices` 子命令查看），默认 generic",
    )
    convert.add_argument(
        "--wallpaper-fps",
        type=int,
        choices=WALLPAPER_FPS_CHOICES,
        help="锁屏壁纸刷新率（60 或 120），默认跟随机型档位（120 需 ProMotion 机型）",
    )
    convert.add_argument(
        "--long-exposure",
        action="store_true",
        help="额外生成一张长曝光照片（把整段视频的光影累积成一张）",
    )
    convert.add_argument("--mute", action="store_true", help="移除声音")
    convert.add_argument("--quality", choices=("fast", "balanced", "high"), default="balanced")
    convert.add_argument(
        "--jpeg",
        action="store_true",
        help="静图用 JPEG 而不是 HEIC（默认 HEIC，iPhone 相机原生格式，体积更小；"
        "部分 Windows 看图软件打不开 HEIC 时用这个）",
    )
    convert.add_argument("--json", action="store_true", help="以 JSON 输出结果")
    convert.add_argument(
        "--import-photos",
        action="store_true",
        help="生成后自动导入 Mac「照片」（默认开启；保留兼容）",
    )
    convert.add_argument(
        "--no-import-photos",
        action="store_true",
        help="生成后不自动导入 Mac「照片」（仅 macOS 有效）",
    )
    convert.add_argument(
        "--open-photos",
        action="store_true",
        help="自动导入成功后打开 Mac「照片」（默认开启；保留兼容）",
    )
    extract = subparsers.add_parser(
        "extract", help="从动态照片里取出静图、视频或每一帧"
    )
    extract.add_argument("input", type=Path, help="动态照片文件")
    extract.add_argument("--output", type=Path, required=True, help="输出目录")
    extract.add_argument("--no-image", action="store_true", help="不导出静图")
    extract.add_argument("--no-video", action="store_true", help="不导出视频")
    extract.add_argument("--frames", action="store_true", help="导出每一帧")
    extract.add_argument(
        "--frame-format", default="jpg", choices=("jpg", "png", "webp"), help="帧的格式"
    )

    repair = subparsers.add_parser("repair", help="修复损坏的动态照片元数据")
    repair.add_argument("input", type=Path, help="动态照片文件")
    repair.add_argument("--output", type=Path, required=True, help="输出目录")

    copy_meta = subparsers.add_parser(
        "copy-meta", help="在两张图片之间搬运 EXIF / XMP 元数据"
    )
    copy_meta.add_argument("source", type=Path, help="提供元数据的图片")
    copy_meta.add_argument("target", type=Path, help="接收元数据的图片")
    copy_meta.add_argument("--output", type=Path, required=True, help="输出目录")
    copy_meta.add_argument(
        "--include",
        default="exif,xmp",
        help="要搬运的元数据种类，逗号分隔：exif,xmp,iptc",
    )

    subparsers.add_parser(
        "wallpaper-devices",
        help="列出锁屏动态壁纸支持的机型档位（键名、分辨率、推荐刷新率）",
    )

    convert.add_argument(
        "--no-open-photos",
        action="store_true",
        help="自动导入成功后不打开 Mac「照片」",
    )
    return parser


def _run_extract(args) -> int:
    from .core.toolbox import ToolError, extract

    try:
        produced = extract(
            args.input,
            args.output,
            image=not args.no_image,
            video=not args.no_video,
            frames=args.frames,
            frame_format=args.frame_format,
        )
    except ToolError as exc:
        print(f"提取失败：{exc}", file=sys.stderr)
        return 1
    for path in produced:
        print(path)
    return 0


def _run_repair(args) -> int:
    from .core.toolbox import ToolError, repair

    try:
        report = repair(args.input, args.output)
    except ToolError as exc:
        print(f"修复失败：{exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def _run_copy_meta(args) -> int:
    from .core.toolbox import ToolError, copy_meta

    include = tuple(
        item.strip().lower() for item in args.include.split(",") if item.strip()
    )
    try:
        report = copy_meta(args.source, args.target, args.output, include=include)
    except ToolError as exc:
        print(f"搬运失败：{exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def _run_wallpaper_devices() -> int:
    print("键名\t机型\t分辨率（宽×高）\t推荐刷新率")
    for device in WALLPAPER_DEVICES:
        print(f"{device.key}\t{device.label}\t{device.width}×{device.height}\t{device.fps}fps")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "extract":
        return _run_extract(args)
    if args.command == "repair":
        return _run_repair(args)
    if args.command == "copy-meta":
        return _run_copy_meta(args)
    if args.command == "wallpaper-devices":
        return _run_wallpaper_devices()
    if args.command != "convert":
        return 2
    try:
        wallpaper_device = get_wallpaper_device(args.wallpaper_device)
    except ValueError as exc:
        message = f"转换失败：{exc}"
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(message, file=sys.stderr)
        return 1
    wallpaper_fps = args.wallpaper_fps or wallpaper_device.fps
    cover = args.cover if args.cover is not None else args.start + args.duration / 2
    raw = args.input
    sources = list(raw) if isinstance(raw, (list, tuple)) else [raw]
    results: list[dict[str, object]] = []
    try:
        converter = Converter(Toolchain.discover())
        for index, source in enumerate(sources, start=1):
            if len(sources) > 1 and not args.json:
                print(
                    f"—— [{index}/{len(sources)}] {source.name} ——",
                    file=sys.stderr,
                )
            results.append(
                _convert_one(
                    converter,
                    args,
                    source,
                    cover,
                    wallpaper_device=wallpaper_device,
                    wallpaper_fps=wallpaper_fps,
                )
            )
    except Exception as exc:
        if args.json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"转换失败：{exc}", file=sys.stderr)
        return 1
    if args.json:
        payload: object = results[0] if len(results) == 1 else results
        print(json.dumps(payload, ensure_ascii=False))
    else:
        for item in results:
            print(f"完成：{item['output_directory']}")
    return 0


def _convert_one(
    converter: Converter,
    args,
    source: Path,
    cover: float,
    *,
    wallpaper_device=None,
    wallpaper_fps: int | None = None,
) -> dict[str, object]:
    """转换一个视频，返回结果描述。"""
    if wallpaper_device is None:
        wallpaper_device = get_wallpaper_device(DEFAULT_WALLPAPER_DEVICE_KEY)
    options = ConversionOptions(
        input_path=source,
        output_dir=args.output,
        start_time=args.start,
        duration=args.duration,
        cover_time=cover,
        mute=args.mute,
        quality=args.quality,
        aspect=args.aspect,
        cover_image=args.cover_image,
        long_exposure=args.long_exposure,
        heic=not args.jpeg,
        lock_screen_wallpaper=args.lock_screen_wallpaper,
        wallpaper_width=wallpaper_device.width,
        wallpaper_height=wallpaper_device.height,
        wallpaper_fps=wallpaper_fps or wallpaper_device.fps,
    )
    callback = None
    if not args.json:
        callback = lambda value, text: print(f"[{value:3d}%] {text}", file=sys.stderr)
    bundle = converter.convert(options, progress=callback)
    result: dict[str, object] = {
        "output_directory": str(bundle.directory),
        "manifest": str(bundle.manifest),
    }
    if bundle.warnings:
        result["warnings"] = list(bundle.warnings)
        for warning in bundle.warnings:
            print(f"⚠ {warning}", file=sys.stderr)
    import_result: dict[str, object] | None = None
    if not args.no_import_photos and sys.platform == "darwin":
        photo = bundle.by_role("iphone_photo")
        video = bundle.by_role("iphone_video")
        if photo and video and photo.is_file() and video.is_file():
            try:
                identifier = import_live_photo(photo, video)
                import_result = {"imported": True, "identifier": identifier}
                if not args.json:
                    print(f"已导入 Mac「照片」：{identifier or bundle.directory.name}")
                if not args.no_open_photos:
                    try:
                        open_photos_app()
                        if not args.json:
                            print("已打开 Mac「照片」")
                    except Exception as exc:
                        print(f"未能打开 Mac「照片」：{exc}", file=sys.stderr)
            except Exception as exc:
                import_result = {"imported": False, "error": str(exc)}
                print(f"未导入 Mac「照片」：{exc}", file=sys.stderr)
    if import_result is not None:
        result["photos_import"] = import_result
    return result
