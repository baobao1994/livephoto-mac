# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import json
from pathlib import Path

from livephoto.cli import build_parser, main
from livephoto.core.models import OutputBundle, OutputFile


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
            "--jpeg",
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
    assert args.jpeg is True


def test_cli_json_success_uses_middle_cover_by_default(monkeypatch, tmp_path: Path, capsys):
    captured = {}
    result_dir = tmp_path / "result"
    result_dir.mkdir()
    photo = result_dir / "a.jpg"
    photo.write_bytes(b"x")
    bundle = OutputBundle(
        result_dir,
        (OutputFile("iphone_photo", photo),),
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
    assert captured["options"].heic is True
    assert output["output_directory"] == str(result_dir)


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

    opened = []
    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    monkeypatch.setattr("livephoto.cli.import_live_photo", fake_import)
    monkeypatch.setattr("livephoto.cli.open_photos_app", lambda: opened.append(True))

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
    assert code == 0
    assert payload["photos_import"] == {
        "imported": True,
        "identifier": "photos-asset-1",
    }
    assert captured["pair"] == (
        bundle.by_role("iphone_photo"),
        bundle.by_role("iphone_video"),
    )
    assert opened == [True]


def test_cli_can_skip_opening_photos_after_import(monkeypatch, tmp_path: Path, capsys):
    bundle = _iphone_bundle(tmp_path)
    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.sys.platform", "darwin")

    class FakeConverter:
        def __init__(self, _tools):
            pass

        def convert(self, options, progress=None):
            return bundle

    def fail_open():
        raise AssertionError("不应打开 Mac「照片」")

    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    monkeypatch.setattr(
        "livephoto.cli.import_live_photo", lambda _photo, _video: "photos-asset-1"
    )
    monkeypatch.setattr("livephoto.cli.open_photos_app", fail_open)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--no-open-photos",
            "--json",
        ]
    )

    payload = json.loads(capsys.readouterr().out)
    assert code == 0
    assert payload["photos_import"]["imported"] is True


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

    def fail_open():
        raise AssertionError("不应打开 Mac「照片」")

    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    monkeypatch.setattr("livephoto.cli.import_live_photo", fail_import)
    monkeypatch.setattr("livephoto.cli.open_photos_app", fail_open)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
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

    def fail_open():
        raise AssertionError("不应打开 Mac「照片」")

    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    monkeypatch.setattr("livephoto.cli.import_live_photo", fail_import)
    monkeypatch.setattr("livephoto.cli.open_photos_app", fail_open)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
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

    def fail_open():
        raise AssertionError("导入失败时不应打开 Mac「照片」")

    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)
    monkeypatch.setattr("livephoto.cli.import_live_photo", deny)
    monkeypatch.setattr("livephoto.cli.open_photos_app", fail_open)

    code = main(
        [
            "convert",
            str(tmp_path / "input.mp4"),
            "--output",
            str(tmp_path),
            "--import-photos",
            "--json",
        ]
    )

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert code == 0
    assert payload["photos_import"] == {"imported": False, "error": "没有权限"}
    assert "没有权限" in captured.err


def test_cli_converts_several_videos_in_one_go(monkeypatch, tmp_path: Path, capsys):
    first = tmp_path / "一.mp4"
    first.write_bytes(b"a")
    second = tmp_path / "二.mp4"
    second.write_bytes(b"b")
    output = tmp_path / "成品"
    converted: list[str] = []

    class FakeBundle:
        directory = output / "成品目录"
        manifest = output / "成品目录" / "manifest.json"
        warnings = ()

        def by_role(self, _role):
            return None

    class FakeConverter:
        def __init__(self, _toolchain):
            pass

        def convert(self, options, progress=None):
            converted.append(options.input_path.name)
            return FakeBundle()

    monkeypatch.setattr("livephoto.cli.Toolchain.discover", lambda: object())
    monkeypatch.setattr("livephoto.cli.Converter", FakeConverter)

    code = main(
        [
            "convert",
            str(first),
            str(second),
            "--output",
            str(output),
        ]
    )

    assert code == 0
    assert converted == ["一.mp4", "二.mp4"]
