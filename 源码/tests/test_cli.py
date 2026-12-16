# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import json
from pathlib import Path

from livephoto.cli import build_parser, main
from livephoto.core.models import OUTPUT_TARGETS, OutputBundle, OutputFile


def test_cli_parser_exposes_beginner_options():
    args = build_parser().parse_args(
        [
            "convert",
            "input.mp4",
            "--output",
            "out",
            "--start",
            "1",
            "--duration",
            "2",
            "--cover",
            "2",
            "--mute",
            "--quality",
            "high",
            "--target",
            "vivo",
            "--target",
            "windows",
        ]
    )
    assert args.command == "convert"
    assert (args.start, args.duration, args.cover, args.mute, args.quality) == (
        1.0,
        2.0,
        2.0,
        True,
        "high",
    )
    assert args.target == ["vivo", "windows"]


def test_cli_json_success_uses_middle_cover_by_default(monkeypatch, tmp_path: Path, capsys):
    captured = {}
    result_dir = tmp_path / "result"
    result_dir.mkdir()
    photo = result_dir / "a.jpg"
    photo.write_bytes(b"x")
    bundle = OutputBundle(
        result_dir,
        (OutputFile("windows_photo", photo),),
        result_dir / "manifest.json",
        result_dir / "使用说明.txt",
    )

    class FakeConverter:
        def __init__(self, _tools):
            pass

        def convert(self, options, progress=None):
            captured["options"] = options
            return bundle

    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--start",
            "1",
            "--duration",
            "2",
            "--json",
        ]
    )
    output = json.loads(capsys.readouterr().out)
    assert code == 0
    assert captured["options"].cover_time == 2.0
    assert captured["options"].targets == OUTPUT_TARGETS
    assert output["output_directory"] == str(result_dir)


def test_cli_passes_only_explicit_targets(monkeypatch, tmp_path: Path):
    captured = {}
    bundle = OutputBundle(
        tmp_path,
        (),
        tmp_path / "manifest.json",
        tmp_path / "使用说明.txt",
    )

    class FakeConverter:
        def __init__(self, _tools):
            pass

        def convert(self, options, progress=None):
            captured["options"] = options
            return bundle

    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--target",
            "vivo",
            "--target",
            "windows",
            "--json",
        ]
    )

    assert code == 0
    assert captured["options"].targets == frozenset({"vivo", "windows"})


def test_cli_json_failure_returns_a_machine_readable_error(
    monkeypatch, tmp_path: Path, capsys
):
    class BrokenConverter:
        def __init__(self, _tools):
            pass

        def convert(self, options, progress=None):
            raise ValueError("测试失败")

    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.Converter", BrokenConverter)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 1
    assert payload == {"error": "测试失败"}


def _iphone_bundle(tmp_path: Path) -> OutputBundle:
    photo = tmp_path / "clip.jpg"
    video = tmp_path / "clip.mov"
    photo.write_bytes(b"jpeg")
    video.write_bytes(b"mov")
    manifest = tmp_path / "manifest.json"
    manifest.write_text("{}", encoding="utf-8")
    instructions = tmp_path / "使用说明.txt"
    instructions.write_text("说明", encoding="utf-8")
    return OutputBundle(
        tmp_path,
        (
            OutputFile("iphone_photo", photo),
            OutputFile("iphone_video", video),
        ),
        manifest,
        instructions,
    )


def test_cli_imports_iphone_live_photo_into_photos_by_default(
    monkeypatch, tmp_path: Path, capsys
):
    bundle = _iphone_bundle(tmp_path)
    captured = {}
    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.sys.platform", "darwin")

    class FakeConverter:
        def __init__(self, _tools):
            pass

        def convert(self, options, progress=None):
            return bundle

    def fake_import(photo, video):
        captured["pair"] = (photo, video)
        return "photos-asset-1"

    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    monkeypatch.setattr("livephoto.cli.import_live_photo", fake_import)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--target",
            "iphone",
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["photos_import"] == {
        "imported": True,
        "identifier": "photos-asset-1",
    }
    assert captured["pair"] == (
        bundle.by_role("iphone_photo"),
        bundle.by_role("iphone_video"),
    )


def test_cli_can_disable_automatic_photos_import(
    monkeypatch, tmp_path: Path, capsys
):
    bundle = _iphone_bundle(tmp_path)
    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.sys.platform", "darwin")

    class FakeConverter:
        def __init__(self, _tools):
            pass

        def convert(self, options, progress=None):
            return bundle

    def fail_import(_photo, _video):
        raise AssertionError("不应调用照片导入")

    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    monkeypatch.setattr("livephoto.cli.import_live_photo", fail_import)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--target",
            "iphone",
            "--no-import-photos",
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert "photos_import" not in payload


def test_cli_no_import_photos_flag_still_overrides_import_photos(
    monkeypatch, tmp_path: Path, capsys
):
    bundle = _iphone_bundle(tmp_path)
    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.sys.platform", "darwin")

    class FakeConverter:
        def __init__(self, _tools):
            pass

        def convert(self, options, progress=None):
            return bundle

    def fail_import(_photo, _video):
        raise AssertionError("不应调用照片导入")

    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    monkeypatch.setattr("livephoto.cli.import_live_photo", fail_import)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--target",
            "iphone",
            "--import-photos",
            "--no-import-photos",
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert "photos_import" not in payload


def test_cli_conversion_stays_successful_when_photos_import_fails(
    monkeypatch, tmp_path: Path, capsys
):
    bundle = _iphone_bundle(tmp_path)
    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.sys.platform", "darwin")

    class FakeConverter:
        def __init__(self, _tools):
            pass

        def convert(self, options, progress=None):
            return bundle

    def deny(_photo, _video):
        raise RuntimeError("没有权限")

    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    monkeypatch.setattr("livephoto.cli.import_live_photo", deny)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--target",
            "iphone",
            "--import-photos",
            "--json",
        ]
    )

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 0
    assert payload["photos_import"] == {"imported": False, "error": "没有权限"}
    assert "没有权限" in captured.err
