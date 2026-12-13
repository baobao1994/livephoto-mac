# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
import os
from pathlib import Path

import pytest

from livephoto.core.tools import Toolchain


FFMPEG_NAME = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
FFPROBE_NAME = "ffprobe.exe" if os.name == "nt" else "ffprobe"


def touch(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"binary")
    return path


def test_explicit_ffmpeg_environment_has_highest_priority(tmp_path: Path):
    explicit = touch(tmp_path / "explicit" / FFMPEG_NAME)
    adjacent = touch(tmp_path / "app" / "tools" / FFMPEG_NAME)
    found = Toolchain.discover(
        app_dir=tmp_path / "app",
        env={"LIVEPHOTO_FFMPEG": str(explicit)},
        which=lambda _name: str(adjacent),
        imageio_getter=lambda: str(adjacent),
    )
    assert found.ffmpeg == explicit.resolve()


def test_adjacent_tools_folder_precedes_path(tmp_path: Path):
    adjacent = touch(tmp_path / "app" / "tools" / FFMPEG_NAME)
    adjacent_probe = touch(tmp_path / "app" / "tools" / FFPROBE_NAME)
    path_copy = touch(tmp_path / "path" / FFMPEG_NAME)
    found = Toolchain.discover(
        app_dir=tmp_path / "app",
        env={},
        which=lambda _name: str(path_copy),
        imageio_getter=None,
    )
    assert found.ffmpeg == adjacent.resolve()
    assert found.ffprobe == adjacent_probe.resolve()


def test_pyinstaller_internal_tools_folder_is_supported(tmp_path: Path, monkeypatch):
    app_dir = tmp_path / "dist"
    bundled_root = app_dir / "_internal"
    bundled_ffmpeg = touch(bundled_root / "tools" / FFMPEG_NAME)
    bundled_ffprobe = touch(bundled_root / "tools" / FFPROBE_NAME)
    monkeypatch.setattr("livephoto.core.tools.sys._MEIPASS", str(bundled_root), raising=False)

    found = Toolchain.discover(
        app_dir=app_dir,
        env={},
        which=lambda _name: None,
        imageio_getter=None,
    )

    assert found.ffmpeg == bundled_ffmpeg.resolve()
    assert found.ffprobe == bundled_ffprobe.resolve()


def test_path_then_imageio_fallback(tmp_path: Path):
    path_copy = touch(tmp_path / "path" / FFMPEG_NAME)
    imageio_copy = touch(tmp_path / "imageio" / FFMPEG_NAME)
    from_path = Toolchain.discover(
        app_dir=tmp_path / "empty",
        env={},
        which=lambda name: str(path_copy) if name.startswith("ffmpeg") else None,
        imageio_getter=lambda: str(imageio_copy),
    )
    assert from_path.ffmpeg == path_copy.resolve()

    from_imageio = Toolchain.discover(
        app_dir=tmp_path / "empty",
        env={},
        which=lambda _name: None,
        imageio_getter=lambda: str(imageio_copy),
        system_paths=(),
    )
    assert from_imageio.ffmpeg == imageio_copy.resolve()


def test_missing_ffmpeg_has_actionable_chinese_error(tmp_path: Path):
    with pytest.raises(RuntimeError, match="安装依赖"):
        Toolchain.discover(
            app_dir=tmp_path,
            env={},
            which=lambda _name: None,
            imageio_getter=None,
            system_paths=(),
        )


def test_system_binaries_are_used_without_shell_path(tmp_path: Path):
    system_ffmpeg = touch(tmp_path / "system" / FFMPEG_NAME)
    found = Toolchain.discover(
        app_dir=tmp_path / "empty",
        env={},
        which=lambda _name: None,
        imageio_getter=None,
        system_paths=(system_ffmpeg,),
    )

    assert found.ffmpeg == system_ffmpeg.resolve()
