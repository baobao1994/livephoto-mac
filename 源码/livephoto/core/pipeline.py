# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import uuid
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path

from .apple import inspect_live_mov, inspect_live_still, write_live_jpeg, write_live_mov
from .apple_pvt import pvt_directory_name, write_pvt
from .apple_wallpaper import wallpaper_recipe, write_wallpaper_mov
from .capture import format_quicktime_datetime, parse_creation_time
from .heic import heic_supported, write_heic_still
from .macos_photos import photos_validate_supported, validate_live_photo_pair
from .models import (
    MAX_OUTPUT_BYTES,
    OUTPUT_FPS,
    ConversionOptions,
    OutputBundle,
    OutputFile,
    VideoInfo,
    cover_frame_index,
    cover_is_wallpaper_safe,
)
from .naming import safe_stem, unique_bundle_dir
from .probe import probe_video
from .tools import Toolchain
from .transcode import (
    ConversionCancelled,
    TranscodeError,
    build_cover_command,
    build_cover_image_command,
    build_long_exposure_command,
    build_transcode_command,
    build_video_filter,
    build_wallpaper_transcode_command,
    run_ffmpeg,
)


ProgressCallback = Callable[[int, str], None]

# 写临时文件时至少要预留的空间，避免写到一半磁盘满了。
SPACE_RESERVE_BYTES = 100 * 1024 * 1024

# 写入 MOV 的软件标识，让成品看起来像由这个工具生成。
SOFTWARE_NAME = "Video to Live Photo"

# 锁屏动态壁纸档的默认参数（通用档）。
# 具体机型与刷新率由 ConversionOptions.wallpaper_* 决定：
# 分辨率取机型屏幕像素（宽高取偶），刷新率 60/120fps。
WALLPAPER_WIDTH = 1080
WALLPAPER_HEIGHT = 1920
# 主照片固定在显示时间轴 0.5 秒处（片段正中）；视频轨开头 3 帧被
# edts 裁掉，所以 60fps 取媒体第 33 帧、120fps 取第 63 帧。
WALLPAPER_STILL_TIME = 0.5
WALLPAPER_COVER_FRAME = 33


def _ensure_free_space(output_dir: Path, source: Path) -> None:
    """转码前检查输出目录的空间，避免写到一半失败留下半组文件。"""
    try:
        usage = shutil.disk_usage(output_dir if output_dir.exists() else output_dir.parent)
    except OSError:
        return
    try:
        needed = source.stat().st_size
    except OSError:
        needed = 0
    if usage.free < needed + SPACE_RESERVE_BYTES:
        raise ValueError(
            "输出目录所在磁盘空间不足，请清理空间后重试"
        )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# 成品里的角色名。整套产物就是 Apple 实况照片的配对资源。
TARGET_ROLES = ("iphone_photo", "iphone_video")


def _output_paths(root: Path, stem: str, heic: bool) -> dict[str, Path]:
    """成品文件名。

    HEIC 是 iPhone 相机的原生静图格式，同画质体积约为 JPEG 的三分之一。
    选 HEIC 时静图用 ``.heic`` 扩展名，视频仍为 ``.mov``（两者必须同名配对）。
    """
    still = "heic" if heic else "jpg"
    return {
        "iphone_photo": root / f"{stem}.{still}",
        "iphone_video": root / f"{stem}.mov",
        "long_exposure": root / f"{stem}_长曝光.jpg",
        "wallpaper_photo": root / f"{stem}_锁屏壁纸.{still}",
        "wallpaper_video": root / f"{stem}_锁屏壁纸.mov",
    }


def _verify_outputs(
    paths: Mapping[str, Path],
    asset_id: str | None,
) -> None:
    jpeg_id = inspect_live_still(paths["iphone_photo"])
    mov_info = inspect_live_mov(paths["iphone_video"])
    if jpeg_id != asset_id or mov_info.asset_id != asset_id:
        raise ValueError("配对文件的资产标识不一致")
    if mov_info.sample_value != -1:
        raise ValueError("MOV 的封面定时样本无效")
    if "wallpaper_photo" in paths and "wallpaper_video" in paths:
        wallpaper_id = inspect_live_still(paths["wallpaper_photo"])
        wallpaper_mov = inspect_live_mov(paths["wallpaper_video"])
        if wallpaper_id != wallpaper_mov.asset_id:
            raise ValueError("锁屏壁纸档的配对标识不一致")
        if wallpaper_mov.sample_value != -1:
            raise ValueError("锁屏壁纸档的封面定时样本无效")
        expected = WALLPAPER_STILL_TIME
        if abs(wallpaper_mov.still_time - expected) > 0.05:
            raise ValueError("锁屏壁纸档的主照片不在片段正中")


def _instructions(stem: str, still_ext: str = "jpg") -> str:
    sections = [f"{stem} 实况照片成品\n============================\n"]
    sections.append(
        f"""iPhone / iPad
-------------
本目录里的 `{stem}.{still_ext}` 和 `{stem}.mov` 是一对**配对资源**，靠内部的内容标识绑定。
它们不是两个可以分开传输的普通文件——分开传或用普通文件传输，iOS 只会得到
一张静态照片加一个普通视频，Live 效果会直接丢失。

正确的传递方式（按推荐顺序）：

1. macOS：工具会把这一对资源直接写成「照片」里的一张实况照片。
   在「照片」里选中那张带 LIVE 标志的照片 → 共享 → 隔空投送，或用 iCloud 照片同步到 iPhone。
   这样过去的是一整张实况照片，iPhone 收到就是 LIVE。

2. 任意系统：把 `{stem}.pvt` 这个**整个文件夹**传给 iPhone。
   .pvt 是 Apple 自己的配对资产包，iOS 收到后会自动组装成一张实况照片。
   必须传整个文件夹，并选择「照片」接收；只传里面那两个文件不会配对。

3. 第三方导入工具：把同名 {still_ext.upper()} 和 MOV **一起**交给能识别配对的工具
   （例如 PhotoSync、Imyfone 之类），由它们按配对语义导入。

不要用聊天软件、网盘或访达直接隔空投送这两个文件，它们不会配对。
"""
    )
    sections.append(
        """隐私说明
--------
转换过程完全在本机完成，不上传视频。manifest.json 记录文件大小和 SHA-256，便于检查传输后文件是否完整。
"""
    )
    return "\n".join(sections)


class Converter:
    def __init__(
        self,
        toolchain: Toolchain,
        *,
        probe_fn: Callable[[Path, Toolchain], VideoInfo] = probe_video,
        ffmpeg_fn: Callable[..., None] = run_ffmpeg,
        apple_jpeg_fn: Callable[..., None] = write_live_jpeg,
        apple_mov_fn: Callable[..., None] = write_live_mov,
        wallpaper_fn: Callable[..., None] = write_wallpaper_mov,
        verify_fn: Callable[..., None] = _verify_outputs,
        photos_validate_fn: Callable[[Path, Path], str] | None = None,
    ) -> None:
        self.toolchain = toolchain
        self.probe_fn = probe_fn
        self.ffmpeg_fn = ffmpeg_fn
        self.apple_jpeg_fn = apple_jpeg_fn
        self.apple_mov_fn = apple_mov_fn
        self.wallpaper_fn = wallpaper_fn
        self.verify_fn = verify_fn
        self.photos_validate_fn = photos_validate_fn

    def publish(self, bundle: OutputBundle) -> OutputBundle:
        """把预览模式下留在临时目录里的成品发布到最终位置。"""
        planned = bundle.planned_path
        if not bundle.pending or planned is None:
            return bundle
        target = planned
        if target.exists():
            target = unique_bundle_dir(planned.parent, planned.stem)
        try:
            os.replace(bundle.directory, target)
        except OSError as exc:
            detail = exc.strerror or str(exc)
            raise ValueError(f"无法保存成品目录：{target}（{detail}）") from exc
        outputs = tuple(
            OutputFile(item.role, target / item.path.name) for item in bundle.outputs
        )
        return OutputBundle(
            target,
            outputs,
            target / bundle.manifest.name,
            target / bundle.instructions.name,
            bundle.warnings,
            False,
            None,
        )

    def discard(self, bundle: OutputBundle) -> None:
        """丢弃预览模式下尚未发布的成品。"""
        if bundle.pending:
            shutil.rmtree(bundle.directory, ignore_errors=True)

    def _system_validator(self) -> Callable[[Path, Path], str] | None:
        """返回可用于系统级配对校验的函数，没有则返回 None。"""
        if self.photos_validate_fn is not None:
            return self.photos_validate_fn
        if photos_validate_supported():
            return validate_live_photo_pair
        return None

    def convert(
        self,
        options: ConversionOptions,
        progress: ProgressCallback | None = None,
        cancel: Callable[[], bool] | None = None,
    ) -> OutputBundle:
        last_value = -1
        last_text = ""

        def report(value: float, text: str) -> None:
            nonlocal last_value, last_text
            integer = max(last_value, min(100, max(0, round(value))))
            if integer != last_value or text != last_text:
                last_value = integer
                last_text = text
                if progress:
                    progress(integer, text)

        def check_cancel() -> None:
            if cancel and cancel():
                raise ConversionCancelled("用户取消了转换")

        report(0, "探测视频")
        info = self.probe_fn(options.input_path, self.toolchain)
        options.validate(info.duration)
        _ensure_free_space(options.output_dir, options.input_path)
        check_cancel()

        if options.output_dir.exists() and not options.output_dir.is_dir():
            raise ValueError("输出路径已存在但不是文件夹")
        try:
            options.output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            detail = exc.strerror or str(exc)
            raise ValueError(
                f"无法创建输出目录：{options.output_dir}（{detail}）"
            ) from exc
        stem = safe_stem(options.input_path.stem)
        directory_stem = safe_stem(
            f"{stem}_{options.segment_label}" if options.segment_label else stem
        )
        final_dir = unique_bundle_dir(options.output_dir, directory_stem)
        try:
            temp_dir = Path(
                tempfile.mkdtemp(prefix=".livephoto-", dir=options.output_dir)
            )
        except OSError as exc:
            detail = exc.strerror or str(exc)
            raise ValueError(
                f"无法在输出目录创建临时文件：{options.output_dir}（{detail}）"
            ) from exc
        use_heic = options.heic and heic_supported()
        paths = _output_paths(temp_dir, stem, use_heic)
        common_video = temp_dir / ".common.mp4"
        common_frame = temp_dir / ".common.png"
        common_jpeg = temp_dir / ".common.jpg"
        asset_id = str(uuid.uuid4()).upper()
        captured_at = parse_creation_time(info.creation_time)
        location = info.location

        try:
            report(5, "生成共用兼容视频")
            transcode_progress = lambda fraction: report(  # noqa: E731
                5 + fraction * 45, "生成共用兼容视频"
            )
            try:
                self.ffmpeg_fn(
                    build_transcode_command(
                        options,
                        info,
                        self.toolchain,
                        common_video,
                        hwaccel=self.toolchain.hwaccel,
                    ),
                    options.duration,
                    progress=transcode_progress,
                    cancel=cancel,
                )
            except TranscodeError:
                if not self.toolchain.hwaccel:
                    raise
                report(6, "硬件解码失败，改用软件解码")
                self.ffmpeg_fn(
                    build_transcode_command(
                        options, info, self.toolchain, common_video
                    ),
                    options.duration,
                    progress=transcode_progress,
                    cancel=cancel,
                )
            check_cancel()

            frame_index = cover_frame_index(
                options.start_time, options.duration, options.cover_time
            )
            still_time = frame_index / OUTPUT_FPS

            report(50, "提取共用封面")
            if options.cover_image is not None:
                self.ffmpeg_fn(
                    build_cover_image_command(
                        self.toolchain,
                        options.cover_image,
                        build_video_filter(options.aspect, info),
                        common_frame,
                    ),
                    1.0,
                    progress=lambda fraction: report(50 + fraction * 15, "处理自定义封面"),
                    cancel=cancel,
                )
            else:
                self.ffmpeg_fn(
                    build_cover_command(
                        self.toolchain, common_video, frame_index, common_frame
                    ),
                    1.0,
                    progress=lambda fraction: report(50 + fraction * 15, "提取共用封面"),
                    cancel=cancel,
                )
            check_cancel()

            if common_video.stat().st_size > MAX_OUTPUT_BYTES:
                raise ValueError(
                    f"片段太长，成品超过 {MAX_OUTPUT_BYTES // 1024 // 1024} MiB，"
                    "请缩短片段或降低画质档位"
                )

            selected_paths: dict[str, Path] = {}
            if options.long_exposure:
                report(62, "生成长曝光照片")
                self.ffmpeg_fn(
                    build_long_exposure_command(
                        self.toolchain,
                        common_video,
                        max(2, round(options.duration * OUTPUT_FPS)),
                        paths["long_exposure"],
                    ),
                    options.duration,
                    progress=lambda fraction: report(62 + fraction * 3, "生成长曝光照片"),
                    cancel=cancel,
                )
                selected_paths["long_exposure"] = paths["long_exposure"]
                check_cancel()
            report(65, "封装实况照片")
            self.apple_jpeg_fn(
                common_frame,
                common_jpeg,
                asset_id,
                captured_at=captured_at,
                model=info.model,
                location=location,
            )
            if use_heic:
                # HEIC 转换保留 EXIF，MakerNote 与内容标识都活下来。
                # sips 失败时 write_heic_still 会回退写出同名 JPEG 并返回实际路径，
                # 这里必须接住返回值，后续 manifest / 说明 / 壁纸档都按真实格式走。
                still_path = write_heic_still(common_jpeg, paths["iphone_photo"])
                if still_path != paths["iphone_photo"]:
                    paths["iphone_photo"] = still_path
                    paths["wallpaper_photo"] = paths["wallpaper_photo"].with_suffix(".jpg")
                    use_heic = False
            else:
                shutil.copy2(common_jpeg, paths["iphone_photo"])
            self.apple_mov_fn(
                common_video,
                paths["iphone_video"],
                asset_id,
                still_time,
                options.duration,
                make=info.make or "Apple",
                model=info.model or "Video to Live Photo",
                software=SOFTWARE_NAME,
                created_at=format_quicktime_datetime(captured_at),
            )
            for role in TARGET_ROLES:
                selected_paths[role] = paths[role]
            check_cancel()

            # --- 可选的锁屏动态壁纸档 ---
            # 这是一套独立的产物：HEVC(hvc1)，带 live-photo-info 与
            # still-image-transform 两条元数据轨；分辨率与刷新率按机型档位，
            # 默认通用 1080x1920 / 60fps。
            # 主照片固定落在片段正中——iOS 判定壁纸动画时要求前后都有动态。
            if options.lock_screen_wallpaper:
                wallpaper_width = options.wallpaper_width
                wallpaper_height = options.wallpaper_height
                wallpaper_fps = options.wallpaper_fps
                wallpaper_recipe_obj = wallpaper_recipe(wallpaper_fps)
                wallpaper_cover_frame = wallpaper_recipe_obj.cover_frame
                report(72, "生成锁屏动态壁纸档")
                wallpaper_video = temp_dir / ".wallpaper.mp4"
                wallpaper_frame = temp_dir / ".wallpaper.png"
                wallpaper_asset_id = str(uuid.uuid4()).upper()
                try:
                    self.ffmpeg_fn(
                        build_wallpaper_transcode_command(
                            options,
                            info,
                            self.toolchain,
                            wallpaper_video,
                            width=wallpaper_width,
                            height=wallpaper_height,
                            fps=wallpaper_fps,
                        ),
                        options.duration,
                        progress=lambda fraction: report(
                            72 + fraction * 8, "生成锁屏动态壁纸档"
                        ),
                        cancel=cancel,
                    )
                    check_cancel()
                    # 封面取正中那一帧（0.5 秒处），与 iOS 的要求一致。
                    self.ffmpeg_fn(
                        build_cover_command(
                            self.toolchain,
                            wallpaper_video,
                            wallpaper_cover_frame,
                            wallpaper_frame,
                        ),
                        1.0,
                        progress=lambda fraction: report(
                            80 + fraction * 3, "提取壁纸档封面"
                        ),
                        cancel=cancel,
                    )
                    check_cancel()
                    self.apple_jpeg_fn(
                        wallpaper_frame,
                        common_jpeg,
                        wallpaper_asset_id,
                        captured_at=captured_at,
                        model=info.model,
                        location=location,
                    )
                    wallpaper_jpeg = temp_dir / ".wallpaper.jpg"
                    shutil.copy2(common_jpeg, wallpaper_jpeg)
                    if use_heic:
                        paths["wallpaper_photo"] = write_heic_still(
                            wallpaper_jpeg, paths["wallpaper_photo"]
                        )
                        wallpaper_jpeg.unlink(missing_ok=True)
                    else:
                        shutil.copy2(wallpaper_jpeg, paths["wallpaper_photo"])
                        wallpaper_jpeg.unlink(missing_ok=True)
                    self.wallpaper_fn(
                        wallpaper_video,
                        paths["wallpaper_video"],
                        wallpaper_asset_id,
                        wallpaper_width,
                        wallpaper_height,
                        fps=wallpaper_fps,
                        make=info.make or "Apple",
                        model=info.model or "Video to Live Photo",
                        software=SOFTWARE_NAME,
                        created_at=format_quicktime_datetime(captured_at),
                    )
                    selected_paths["wallpaper_photo"] = paths["wallpaper_photo"]
                    selected_paths["wallpaper_video"] = paths["wallpaper_video"]
                finally:
                    wallpaper_video.unlink(missing_ok=True)
                    wallpaper_frame.unlink(missing_ok=True)
                check_cancel()

            report(90, "校验输出文件")
            self.verify_fn(selected_paths, asset_id)

            warnings: list[str] = []
            if not cover_is_wallpaper_safe(
                options.start_time, options.duration, options.cover_time
            ):
                warnings.append(
                    "主照片靠近片段边缘，设为 iOS 锁屏动态壁纸时可能提示"
                    "「动态效果不可用」。把封面移到片段中间三分之一可解决。"
                )
            pvt_paths: list[Path] = []
            ios_check = "skipped"
            validator = self._system_validator()
            if validator is not None:
                ios_check = "passed"
                try:
                    validator(selected_paths["iphone_photo"], selected_paths["iphone_video"])
                except Exception as exc:
                    ios_check = "failed"
                    warnings.append(f"iOS 系统级校验未通过：{exc}")

            pvt_dir = write_pvt(
                temp_dir / pvt_directory_name(stem),
                selected_paths["iphone_photo"],
                selected_paths["iphone_video"],
            )
            pvt_paths.append(pvt_dir)
            # 壁纸档也单独打一份 .pvt：它的静图/视频与主配对不同，直接把
            # *_锁屏壁纸.pvt 整个文件夹隔空投送，iPhone 才能按壁纸档配对。
            if "wallpaper_photo" in selected_paths and "wallpaper_video" in selected_paths:
                wallpaper_pvt_dir = write_pvt(
                    temp_dir
                    / pvt_directory_name(selected_paths["wallpaper_photo"].stem),
                    selected_paths["wallpaper_photo"],
                    selected_paths["wallpaper_video"],
                )
                pvt_paths.append(wallpaper_pvt_dir)

            common_frame.unlink(missing_ok=True)
            common_jpeg.unlink(missing_ok=True)
            common_video.unlink(missing_ok=True)
            check_cancel()

            instructions_path = temp_dir / "使用说明.txt"
            instructions_path.write_text(
                _instructions(stem, "heic" if use_heic else "jpg"), encoding="utf-8"
            )
            roles = list(selected_paths.items()) + [("instructions", instructions_path)]
            manifest = {
                "schema_version": 3,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "source_name": options.input_path.name,
                "segment_label": options.segment_label,
                "target": "apple-live-photo",
                "asset_id": asset_id,
                "still_format": "heic" if use_heic else "jpeg",
                "options": {
                    "start_time": options.start_time,
                    "duration": options.duration,
                    "cover_time": options.cover_time,
                    "mute": options.mute,
                    "quality": options.quality,
                    "aspect": options.aspect,
                    "heic": bool(options.heic),
                    "lock_screen_wallpaper": bool(options.lock_screen_wallpaper),
                    "wallpaper_width": int(options.wallpaper_width),
                    "wallpaper_height": int(options.wallpaper_height),
                    "wallpaper_fps": int(options.wallpaper_fps),
                    "long_exposure": bool(options.long_exposure),
                    "cover_image": (
                        options.cover_image.name if options.cover_image else ""
                    ),
                },
                "video": {
                    "duration": info.duration,
                    "width": info.width,
                    "height": info.height,
                    "fps": info.fps,
                    "has_audio": info.has_audio,
                },
                "verification": {
                    "cover_frame": frame_index,
                    "ios_system_check": ios_check,
                    "warnings": warnings,
                },
                "pvt_package": pvt_paths[0].name if pvt_paths else "",
                "pvt_packages": [path.name for path in pvt_paths],
                "files": [
                    {
                        "role": role,
                        "name": path.name,
                        "size": path.stat().st_size,
                        "sha256": _sha256(path),
                    }
                    for role, path in roles
                ],
            }
            manifest_path = temp_dir / "manifest.json"
            manifest_path.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            check_cancel()

            if final_dir.exists():
                final_dir = unique_bundle_dir(options.output_dir, directory_stem)
            if options.defer_publish:
                # 预览模式：先留在临时目录，用户确认后再发布。
                pending_dir = temp_dir
                outputs = tuple(
                    OutputFile(role, pending_dir / path.name)
                    for role, path in selected_paths.items()
                )
                return OutputBundle(
                    pending_dir,
                    outputs,
                    pending_dir / manifest_path.name,
                    pending_dir / instructions_path.name,
                    tuple(warnings),
                    True,
                    final_dir,
                )
            try:
                os.replace(temp_dir, final_dir)
            except OSError as exc:
                detail = exc.strerror or str(exc)
                raise ValueError(
                    f"无法保存成品目录：{final_dir}（{detail}）"
                ) from exc
            report(100, "转换完成")
            outputs = tuple(
                OutputFile(role, final_dir / path.name)
                for role, path in selected_paths.items()
            )
            return OutputBundle(
                final_dir,
                outputs,
                final_dir / manifest_path.name,
                final_dir / instructions_path.name,
                tuple(warnings),
            )
        except BaseException:
            shutil.rmtree(temp_dir, ignore_errors=True)
            raise
