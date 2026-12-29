# -*- mode: python ; coding: utf-8 -*-
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""macOS 发布包（PyInstaller，.app）构建配置。

用法（在 源码/ 目录下）：
    ../.venv/bin/pyinstaller --noconfirm --clean livephoto-macos.spec
输出：源码/dist/视频转 Live 图.app
"""
import shutil

from pathlib import Path

import imageio_ffmpeg


project_root = Path(SPECPATH)
source_ffmpeg = Path(imageio_ffmpeg.get_ffmpeg_exe())
if not source_ffmpeg.is_file():
    raise FileNotFoundError("未找到 imageio-ffmpeg 自带的 ffmpeg 可执行文件")
build_tools = project_root / "build_tools"
build_tools.mkdir(exist_ok=True)
ffmpeg_binary = build_tools / "ffmpeg"
if not ffmpeg_binary.is_file() or ffmpeg_binary.stat().st_size != source_ffmpeg.stat().st_size:
    shutil.copy2(source_ffmpeg, ffmpeg_binary)

macos_dir = project_root / "livephoto" / "macos"
photoimport_helper = macos_dir / "livephoto-photoimport"
if not photoimport_helper.is_file():
    raise FileNotFoundError("缺少 macOS 照片导入组件 livephoto/macos/livephoto-photoimport")

icon_file = project_root / "livephoto" / "ui" / "assets" / "brand_icon.icns"

a = Analysis(
    [str(project_root / "run_gui.py")],
    pathex=[str(project_root)],
    binaries=[
        (str(ffmpeg_binary), "tools"),
        # 照片导入组件单独放进独立目录，不和 Resources 里的同名文件形成符号链接，
        # 否则 PyInstaller 的 codesign --deep 会报 Too many levels of symbolic links。
        (str(photoimport_helper), "photoimport"),
    ],
    datas=[
        (str(project_root / "livephoto" / "ui" / "assets"), "livephoto/ui/assets"),
        (str(macos_dir / "Info.plist"), "livephoto/macos"),
        (str(macos_dir / "LivePhotoImporter.swift"), "livephoto/macos"),
        (str(macos_dir / "build_photo_import.sh"), "livephoto/macos"),
        (str(macos_dir / "_CodeSignature" / "CodeResources"), "livephoto/macos/_CodeSignature"),
        (str(project_root / "LICENSE"), "."),
        (str(project_root / "NOTICE"), "."),
        (str(project_root / "THIRD_PARTY_NOTICES.md"), "."),
        (str(project_root / "docs" / "COMPATIBILITY.md"), "."),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "numpy", "pytest", "PyInstaller", "imageio_ffmpeg"],
    noarchive=False,
    optimize=0,
)
# 已在 binaries 中单独放入 tools/ffmpeg，不再重复打包 imageio_ffmpeg 自带的 49MB 副本。
a.binaries = [item for item in a.binaries if not item[0].startswith("imageio_ffmpeg/")]
a.datas = [item for item in a.datas if not item[0].startswith("imageio_ffmpeg/")]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="视频转 Live 图",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="视频转 Live 图",
)
app = BUNDLE(
    coll,
    name="视频转 Live 图.app",
    icon=str(icon_file) if icon_file.is_file() else None,
    bundle_identifier="com.cavan.livephoto",
    version="0.3.0",
    info_plist={
        "CFBundleDisplayName": "视频转 Live 图",
        "CFBundleName": "视频转 Live 图",
        "CFBundleShortVersionString": "0.3.0",
        "CFBundleVersion": "0.3.0",
        "LSMinimumSystemVersion": "11.0",
        "NSHighResolutionCapable": True,
        "NSPhotoLibraryUsageDescription": "用于把生成的实况照片写入 Mac 照片资料库。",
        "NSPhotoLibraryAddUsageDescription": "用于把生成的实况照片写入 Mac 照片资料库。",
    },
)