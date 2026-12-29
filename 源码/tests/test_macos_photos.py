# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from livephoto.core import macos_photos
from livephoto.core.macos_photos import PhotoImportError, import_live_photo


def make_pair(tmp_path: Path) -> tuple[Path, Path]:
    photo = tmp_path / "IMG_0001.jpg"
    video = tmp_path / "IMG_0001.mov"
    photo.write_bytes(b"jpeg")
    video.write_bytes(b"mov")
    return photo, video


def completed(stdout: str, returncode: int = 0, stderr: str = ""):
    return subprocess.CompletedProcess(
        args=["livephoto-photoimport"],
        returncode=returncode,
        stdout=stdout,
        stderr=stderr,
    )


def test_import_live_photo_calls_helper_and_returns_identifier(
    monkeypatch, tmp_path: Path
):
    photo, video = make_pair(tmp_path)
    helper = tmp_path / "livephoto-photoimport"
    helper.write_bytes(b"helper")
    monkeypatch.setattr(macos_photos, "helper_path", lambda: helper)
    monkeypatch.setattr(macos_photos.sys, "platform", "darwin")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return completed(
            json.dumps({"ok": True, "identifier": "photos-asset-1"}) + "\n"
        )

    monkeypatch.setattr(macos_photos.subprocess, "run", fake_run)

    identifier = import_live_photo(photo, video)

    assert identifier == "photos-asset-1"
    assert captured["command"][0] == str(helper)
    assert captured["command"][1:] == [
        "import",
        str(photo.resolve()),
        str(video.resolve()),
    ]
    assert captured["kwargs"]["timeout"] == 300.0


def test_import_live_photo_surfaces_helper_permission_error(
    monkeypatch, tmp_path: Path
):
    photo, video = make_pair(tmp_path)
    helper = tmp_path / "livephoto-photoimport"
    helper.write_bytes(b"helper")
    monkeypatch.setattr(macos_photos, "helper_path", lambda: helper)
    monkeypatch.setattr(macos_photos.sys, "platform", "darwin")
    monkeypatch.setattr(
        macos_photos.subprocess,
        "run",
        lambda *_args, **_kwargs: completed(
            json.dumps(
                {
                    "ok": False,
                    "status": "denied",
                    "error": "没有“照片”资料库写入权限（denied）",
                }
            ),
            returncode=3,
        ),
    )

    with pytest.raises(PhotoImportError, match="权限"):
        import_live_photo(photo, video)


@pytest.mark.parametrize(
    ("photo_name", "video_name", "message"),
    [
        ("a.png", "a.mov", "JPEG"),
        ("a.jpg", "a.mp4", "MOV"),
        ("a.jpg", "b.mov", "同名"),
    ],
)
def test_import_live_photo_rejects_bad_pairs(
    tmp_path: Path, photo_name: str, video_name: str, message: str
):
    photo = tmp_path / photo_name
    video = tmp_path / video_name
    photo.write_bytes(b"photo")
    video.write_bytes(b"video")

    with pytest.raises(PhotoImportError, match=message):
        import_live_photo(photo, video)


def test_import_live_photo_rejects_non_macos(monkeypatch, tmp_path: Path):
    photo, video = make_pair(tmp_path)
    monkeypatch.setattr(macos_photos.sys, "platform", "win32")

    with pytest.raises(PhotoImportError, match="macOS"):
        import_live_photo(photo, video)


def test_open_photos_app_uses_photos_bundle_id(monkeypatch):
    monkeypatch.setattr(macos_photos.sys, "platform", "darwin")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        captured["kwargs"] = kwargs
        return completed("")

    monkeypatch.setattr(macos_photos.subprocess, "run", fake_run)

    macos_photos.open_photos_app()

    assert captured["command"] == ["/usr/bin/open", "-b", "com.apple.Photos"]
    assert captured["kwargs"]["check"] is False


def test_open_photos_app_reports_failure(monkeypatch):
    monkeypatch.setattr(macos_photos.sys, "platform", "darwin")
    monkeypatch.setattr(
        macos_photos.subprocess,
        "run",
        lambda *_args, **_kwargs: completed("", returncode=1, stderr="Unable to find application"),
    )

    with pytest.raises(PhotoImportError, match="无法打开"):
        macos_photos.open_photos_app()


def test_open_photos_app_rejects_non_macos(monkeypatch):
    monkeypatch.setattr(macos_photos.sys, "platform", "win32")
    with pytest.raises(PhotoImportError, match="macOS"):
        macos_photos.open_photos_app()


def test_photos_import_status_parses_helper_output(monkeypatch, tmp_path: Path):
    helper = tmp_path / "livephoto-photoimport"
    helper.write_bytes(b"helper")
    monkeypatch.setattr(macos_photos, "helper_path", lambda: helper)
    monkeypatch.setattr(macos_photos.sys, "platform", "darwin")
    monkeypatch.setattr(
        macos_photos.subprocess,
        "run",
        lambda *_args, **_kwargs: completed(
            json.dumps({"ok": True, "status": "authorized"})
        ),
    )

    assert macos_photos.photos_import_status() == "authorized"


def test_validate_live_photo_pair_calls_check(monkeypatch, tmp_path: Path):
    photo, video = make_pair(tmp_path)
    helper = tmp_path / "livephoto-photoimport"
    helper.write_bytes(b"helper")
    monkeypatch.setattr(macos_photos, "helper_path", lambda: helper)
    monkeypatch.setattr(macos_photos.sys, "platform", "darwin")
    captured = {}

    def fake_run(command, **kwargs):
        captured["command"] = command
        return completed(json.dumps({"ok": True, "size": "1080x720"}))

    monkeypatch.setattr(macos_photos.subprocess, "run", fake_run)

    size = macos_photos.validate_live_photo_pair(photo, video)

    assert size == "1080x720"
    assert captured["command"][1:] == [
        "check",
        str(photo.resolve()),
        str(video.resolve()),
    ]


@pytest.mark.skipif(sys.platform != "darwin", reason="macOS PhotoKit helper only")
def test_bundled_helper_reports_status_without_prompting():
    helper = macos_photos.helper_path()
    if not helper.is_file():
        pytest.skip("bundled macOS helper is not available")

    result = subprocess.run(
        [str(helper), "status"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    payload = json.loads(result.stdout.strip().splitlines()[-1])

    assert result.returncode == 0
    assert payload["ok"] is True
    assert payload["status"] in {
        "notDetermined",
        "restricted",
        "denied",
        "authorized",
        "limited",
    }


def test_import_accepts_heic_stills(tmp_path: Path):
    """HEIC 静图是 iPhone 相机的原生形态，PhotoKit 接受它。

    实测：iOS 模拟器的 PhotoKit 用 HEIC + MOV 成功建成实况照片资产
    （media_subtypes 含 .photoLive，资源类型为 image + pairedVideo）。
    """
    still = tmp_path / "photo.heic"
    still.write_bytes(b"fake heic")
    movie = tmp_path / "photo.mov"
    movie.write_bytes(b"fake mov")

    # 能走到调用 helper 这一步，说明格式检查已经放行了 HEIC；
    # 之后失败是照片资料库权限，与格式无关。
    with pytest.raises(PhotoImportError) as error:
        import_live_photo(still, movie)
    assert "JPEG 或 HEIC" not in str(error.value)


def test_import_rejects_an_unknown_still_format(tmp_path: Path):
    still = tmp_path / "photo.png"
    still.write_bytes(b"x")
    movie = tmp_path / "photo.mov"
    movie.write_bytes(b"y")

    with pytest.raises(PhotoImportError, match="JPEG 或 HEIC"):
        import_live_photo(still, movie)
