# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""把生成好的 iPhone Live Photo 直接写入 macOS“照片”资料库。

实现使用随包携带的 Swift/PhotoKit 小工具，不启动 Photos.app；
首次写入时 macOS 会弹出一次“照片”访问授权，授权后后续写入无感完成。
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


HELPER_NAME = "livephoto-photoimport"


class PhotoImportError(RuntimeError):
    """照片资料库导入失败。"""


def helper_path() -> Path:
    source = Path(__file__).resolve().parents[1] / "macos" / HELPER_NAME
    if source.is_file():
        return source
    if getattr(sys, "frozen", False):
        bundle_root = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        packaged = bundle_root / "photoimport" / HELPER_NAME
        if packaged.is_file():
            return packaged
    return source


def photos_import_supported() -> bool:
    return sys.platform == "darwin" and helper_path().is_file()


def photos_validate_supported() -> bool:
    """系统级配对校验是否可用。

    ``check`` 只用 PHLivePhoto 在内存里判断配对，不碰照片资料库，
    因此不会触发授权弹窗，可以安全地在每次转换后自动跑一次。
    """
    return sys.platform == "darwin" and helper_path().is_file()


def _parse_result(stdout: str, stderr: str, returncode: int) -> dict[str, object]:
    lines = [line for line in stdout.strip().splitlines() if line.strip()]
    payload: object = None
    if lines:
        try:
            payload = json.loads(lines[-1])
        except json.JSONDecodeError:
            payload = None
    if not isinstance(payload, dict):
        detail = stderr.strip() or stdout.strip() or f"退出代码 {returncode}"
        raise PhotoImportError(f"照片导入组件返回了无法识别的内容：{detail[-500:]}")
    return payload


def _run_helper(arguments: list[str], *, timeout: float) -> dict[str, object]:
    if sys.platform != "darwin":
        raise PhotoImportError("自动导入 Mac「照片」仅支持 macOS")
    helper = helper_path()
    if not helper.is_file():
        raise PhotoImportError(
            "缺少 macOS 照片导入组件；请重新安装工具，"
            "或运行 livephoto/macos/build_photo_import.sh"
        )
    try:
        completed = subprocess.run(
            [str(helper), *arguments],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise PhotoImportError("导入 Mac「照片」超时，请确认是否已处理系统授权提示") from exc
    except OSError as exc:
        raise PhotoImportError(f"无法启动 Mac 照片导入组件：{exc}") from exc
    payload = _parse_result(completed.stdout, completed.stderr, completed.returncode)
    if completed.returncode != 0 or payload.get("ok") is not True:
        error = payload.get("error") or completed.stderr.strip() or "未知错误"
        raise PhotoImportError(str(error))
    return payload


def import_live_photo(
    photo: Path,
    video: Path,
    *,
    timeout: float = 300.0,
) -> str:
    """Import a still + paired movie as one Live Photo. Returns the Photos asset identifier."""
    photo = Path(photo)
    video = Path(video)
    if photo.suffix.lower() not in {".jpg", ".jpeg", ".heic", ".heif"}:
        raise PhotoImportError("Live Photo 静图必须是 JPEG 或 HEIC")
    if video.suffix.lower() != ".mov":
        raise PhotoImportError("Live Photo 动态部分必须是 MOV")
    if photo.stem != video.stem:
        raise PhotoImportError("Live Photo 的静图与 MOV 必须同名")
    if not photo.is_file() or not video.is_file():
        raise PhotoImportError("Live Photo 的静图或 MOV 不存在")
    payload = _run_helper(
        ["import", str(photo.resolve()), str(video.resolve())],
        timeout=timeout,
    )
    return str(payload.get("identifier") or "")


def open_photos_app(*, timeout: float = 30.0) -> None:
    """Bring the macOS Photos app to the foreground."""
    if sys.platform != "darwin":
        raise PhotoImportError("打开 Mac「照片」仅支持 macOS")
    try:
        completed = subprocess.run(
            ["/usr/bin/open", "-b", "com.apple.Photos"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise PhotoImportError("打开 Mac「照片」超时") from exc
    except OSError as exc:
        raise PhotoImportError(f"无法打开 Mac「照片」：{exc}") from exc
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        detail = detail or f"退出代码 {completed.returncode}"
        raise PhotoImportError(f"无法打开 Mac「照片」：{detail}")


def photos_import_status(*, timeout: float = 30.0) -> str:
    """Return the add-only Photos authorization status without prompting."""
    payload = _run_helper(["status"], timeout=timeout)
    return str(payload.get("status") or "unknown")


def validate_live_photo_pair(
    photo: Path,
    video: Path,
    *,
    timeout: float = 90.0,
) -> str:
    """Ask Apple's PHLivePhoto to validate the pair without touching Photos library."""
    payload = _run_helper(
        ["check", str(Path(photo).resolve()), str(Path(video).resolve())],
        timeout=timeout,
    )
    return str(payload.get("size") or "")
