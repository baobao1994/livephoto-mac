# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
"""Apple 配对资产（.pvt）交付。

把静图与配对视频放进一个带 ``metadata.plist`` 的目录，就是 Apple「照片」
App 认识的配对资源包。把它**整个文件夹**隔空投送到 iPhone（而不是分别发
两个文件），iOS 才会把它们组装成一张 Live Photo。

这个格式没有公开文档，是从 Apple 自己的行为反推出来的，任何一版 iOS 都
可能改。因此它只是主路径之外的补充：主路径仍然是 macOS 上直接写入「照片」
资料库，Windows 用户再靠 iCloud 照片同步。
"""
from __future__ import annotations

import shutil
import zipfile
from pathlib import Path


PVT_SUFFIX = ".pvt"

METADATA_PLIST = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
\t<key>PFVideoComplementMetadataVersionKey</key>
\t<string>1</string>
</dict>
</plist>
"""


def pvt_directory_name(stem: str) -> str:
    """配对资产目录名。"""
    return f"{stem}{PVT_SUFFIX}"


def write_pvt(directory: Path, still: Path, movie: Path) -> Path:
    """写出配对资产目录，返回它的路径。

    ``still`` 与 ``movie`` 必须同名，这是 iOS 配对的前提。
    """
    if still.stem != movie.stem:
        raise ValueError("配对资产的静图与视频必须同名")
    if not still.is_file() or not movie.is_file():
        raise ValueError("配对资产需要的文件不存在")
    if directory.exists():
        shutil.rmtree(directory)
    directory.mkdir(parents=True)
    shutil.copy2(still, directory / still.name)
    shutil.copy2(movie, directory / movie.name)
    (directory / "metadata.plist").write_text(METADATA_PLIST, encoding="utf-8")
    return directory


def zip_pvt(directory: Path, target: Path) -> Path:
    """把配对资产目录打成 zip，方便走各种传输渠道。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for child in sorted(directory.iterdir()):
            archive.write(child, arcname=f"{directory.name}/{child.name}")
    return target
