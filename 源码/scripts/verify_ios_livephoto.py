#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""在 iOS 模拟器上验证 Apple Live Photo 成品。

macOS 上的 ``PHLivePhoto`` 校验只能证明文件结构对不对，证明不了
iOS 的相册会不会把它当成实况照片。这个脚本在 iOS 模拟器里用
PhotoKit 真实创建一次资产，再读回资产的 ``mediaSubtypes``：

- 含有 ``.photoLive`` 且配对视频被系统收成 ``pairedVideo`` → iOS 认它是实况照片；
- 系统以 ``PHPhotosErrorDomain 3302`` 拒绝 → iOS 不认。

同时会跑一个对照组：拿同一张静图配一个无关的 MOV。正确配对必须通过、
错误配对必须被拒，两个条件同时成立才算验证通过。

用法：
    python scripts/verify_ios_livephoto.py <成品目录>
    python scripts/verify_ios_livephoto.py <成品目录> --device <模拟器名称>

只支持 macOS 且需要安装 Xcode。非 macOS 环境会直接跳过，不算失败。
"""
from __future__ import annotations

import argparse
import json
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

BUNDLE_ID = "com.local.livephotoverifier"
APP_NAME = "LivePhotoVerifier"
HERE = Path(__file__).resolve().parent
SWIFT_SOURCE = HERE / "ios_livephoto_verifier.swift"
PLIST_TEMPLATE = HERE / "ios_livephoto_verifier_info.plist"


class VerificationError(RuntimeError):
    """iOS 模拟器验证过程中的可读错误。"""


def _run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, **kwargs)


def _simctl(*args: str, check: bool = True) -> subprocess.CompletedProcess:
    result = _run(["xcrun", "simctl", *args])
    if check and result.returncode != 0:
        raise VerificationError(
            f"simctl {' '.join(args)} 执行失败：{(result.stderr or result.stdout).strip()[-400:]}"
        )
    return result


def available() -> tuple[bool, str]:
    """检查当前机器是否具备运行条件。"""
    if sys.platform != "darwin":
        return False, "只有 macOS 才能运行 iOS 模拟器验证"
    if shutil.which("xcrun") is None:
        return False, "找不到 xcrun，请安装 Xcode 命令行工具"
    probe = _run(["xcrun", "simctl", "list", "runtimes"])
    if probe.returncode != 0 or "iOS" not in probe.stdout:
        return False, "本机没有可用的 iOS 模拟器运行时"
    return True, "可用"


def _device_id(line: str) -> str:
    """从 ``simctl list`` 的一行里取出设备 UDID。"""
    match = re.search(r"\(([0-9A-Fa-f-]{36})\)", line)
    return match.group(1) if match else ""


def pick_device(requested: str | None) -> str:
    """选定模拟器：优先用已启动的，否则用名称匹配的。"""
    listing = _simctl("list", "devices", "booted")
    devices = listing.stdout
    if requested:
        for line in devices.splitlines():
            if requested in line:
                identifier = _device_id(line)
                if identifier:
                    return identifier
        raise VerificationError(f"没有找到名为 {requested} 的已启动模拟器")
    for line in devices.splitlines():
        if "(Booted)" in line and "iPhone" in line:
            identifier = _device_id(line)
            if identifier:
                return identifier
    raise VerificationError("没有已启动的 iOS 模拟器，请先在 Xcode 里启动一个")


def build_app(build_dir: Path) -> Path:
    """把 Swift 源码编译成可安装的 .app。"""
    sdk = _run(["xcrun", "--sdk", "iphonesimulator", "--show-sdk-path"])
    if sdk.returncode != 0:
        raise VerificationError("找不到 iOS 模拟器 SDK")
    app = build_dir / f"{APP_NAME}.app"
    app.mkdir(parents=True, exist_ok=True)
    binary = app / APP_NAME
    compile_result = _run(
        [
            "xcrun", "swiftc",
            "-sdk", sdk.stdout.strip(),
            "-target", "arm64-apple-ios17.0-simulator",
            "-swift-version", "5",
            "-parse-as-library",
            "-framework", "Photos",
            "-framework", "UIKit",
            "-o", str(binary),
            str(SWIFT_SOURCE),
        ]
    )
    if compile_result.returncode != 0 or not binary.is_file():
        detail = (compile_result.stderr or compile_result.stdout).strip()
        raise VerificationError(f"编译验证器失败：{detail[-600:]}")
    with PLIST_TEMPLATE.open("rb") as handle:
        plist = plistlib.load(handle)
    plist["CFBundleExecutable"] = APP_NAME
    with (app / "Info.plist").open("wb") as handle:
        plistlib.dump(plist, handle)
    return app


def run_once(device: str, app: Path, still: Path, movie: Path) -> dict:
    """在模拟器里跑一次验证并读回结果。"""
    _simctl("install", device, str(app))
    _simctl("privacy", device, "grant", "photos", BUNDLE_ID, check=False)
    container = _simctl(
        "get_app_container", device, BUNDLE_ID, "data"
    ).stdout.strip()
    result_file = Path(container) / "Documents" / "result.json"
    if result_file.exists():
        result_file.unlink()
    # 文件要放在模拟器能读到的目录里，模拟器与宿主机共享同一套路径视图。
    sim_tmp = (
        Path.home()
        / "Library/Developer/CoreSimulator/Devices"
        / device
        / "data/tmp"
    )
    sim_tmp.mkdir(parents=True, exist_ok=True)
    # 静图可能是 HEIC，必须保留真实扩展名：PhotoKit 靠扩展名判断资源类型。
    sim_still = sim_tmp / f"verify_still{still.suffix.lower() or '.jpg'}"
    sim_movie = sim_tmp / "verify_movie.mov"
    shutil.copy2(still, sim_still)
    shutil.copy2(movie, sim_movie)
    _simctl("launch", device, BUNDLE_ID, str(sim_still), str(sim_movie))
    for _ in range(60):
        if result_file.is_file():
            try:
                return json.loads(result_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        import time

        time.sleep(1)
    raise VerificationError("模拟器里的验证器没有产出结果")


def build_control_movie(movie: Path, work: Path) -> Path | None:
    """造一个「内容无关」的 MOV 作为对照组。

    做法是把原视频重新编码一遍：重新编码会丢掉 Apple 的 ``content.identifier``，
    配对标识因此对不上——这正是「静图与视频来自不同来源」的情形，
    iOS 应当以 ``PHPhotosErrorDomain 3302`` 拒绝。
    """
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        return None
    control = work / "control_movie.mov"
    result = _run(
        [
            ffmpeg, "-y", "-i", str(movie),
            "-an", "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", str(control),
        ]
    )
    if result.returncode != 0 or not control.is_file():
        return None
    return control


def main() -> int:
    parser = argparse.ArgumentParser(
        description="在 iOS 模拟器上验证 Apple Live Photo 成品"
    )
    parser.add_argument("bundle", type=Path, help="成品目录")
    parser.add_argument("--device", help="模拟器名称，默认用已启动的第一个 iPhone")
    parser.add_argument(
        "--skip-control",
        action="store_true",
        help="跳过对照组，只验证成品本身",
    )
    args = parser.parse_args()

    ready, reason = available()
    if not ready:
        print(f"跳过 iOS 模拟器验证：{reason}")
        return 0

    bundle = args.bundle.resolve()
    if not bundle.is_dir():
        print(f"成品目录不存在：{bundle}", file=sys.stderr)
        return 2
    manifest_path = bundle / "manifest.json"
    if not manifest_path.is_file():
        print("成品目录里没有 manifest.json", file=sys.stderr)
        return 2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    # 清单有两种写法：新版本是 target="apple-live-photo"，旧版本是 targets 数组。
    targets = manifest.get("targets")
    if isinstance(targets, list):
        has_apple = "iphone" in targets
    else:
        has_apple = manifest.get("target") == "apple-live-photo"
    if not has_apple:
        print("成品不包含 Apple 实况照片，跳过 iOS 模拟器验证")
        return 0

    files = {item["role"]: item["name"] for item in manifest.get("files", [])}
    still_name = files.get("iphone_photo")
    movie_name = files.get("iphone_video")
    if not still_name or not movie_name:
        print("manifest 里缺少 iPhone 配对文件", file=sys.stderr)
        return 2
    still = bundle / still_name
    movie = bundle / movie_name
    if not still.is_file() or not movie.is_file():
        print("iPhone 配对文件缺失", file=sys.stderr)
        return 2

    device = pick_device(args.device)
    print(f"使用模拟器：{device}")

    with tempfile.TemporaryDirectory(prefix="livephoto-ios-") as work:
        app = build_app(Path(work))
        result = run_once(device, app, still, movie)

    print("\n成品验证：")
    print(json.dumps(result, ensure_ascii=False, indent=2))

    passed = bool(result.get("is_live_photo")) and bool(result.get("asset_created"))
    if not passed:
        print("\n验证未通过：iOS 没有把成品当成实况照片。", file=sys.stderr)
        return 1

    if not args.skip_control:
        with tempfile.TemporaryDirectory(prefix="livephoto-ios-ctl-") as work:
            control_movie = build_control_movie(movie, Path(work))
            if control_movie is None:
                print("\n对照组跳过：找不到 ffmpeg 或无法生成对照 MOV。")
            else:
                app = build_app(Path(work))
                control = run_once(device, app, still, control_movie)
                rejected = not bool(control.get("asset_created"))
                print("\n对照组（静图配无关 MOV）：")
                print(json.dumps(control, ensure_ascii=False, indent=2))
                if not rejected:
                    print(
                        "\n对照组未被拒绝，判定依据不可靠。", file=sys.stderr
                    )
                    return 1
                print("\n对照组被 iOS 拒绝，判定依据成立。")

    print("\niOS 模拟器验证通过：成品被系统识别为实况照片。")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except VerificationError as error:
        print(f"验证失败：{error}", file=sys.stderr)
        raise SystemExit(1)
