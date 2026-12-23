# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from PIL import Image

from livephoto.core.models import ConversionOptions, VideoInfo
from livephoto.core.pipeline import Converter
from livephoto.core.tools import Toolchain


def options(tmp_path: Path, **changes) -> ConversionOptions:
    source = tmp_path / "家庭 视频.mp4"
    source.write_bytes(b"source")
    output = tmp_path / "输出"
    values = {
        "input_path": source,
        "output_dir": output,
        "start_time": 0.0,
        "duration": 3.0,
        "cover_time": 1.5,
    }
    values.update(changes)
    return ConversionOptions(**values)


def fake_dependencies(calls: list[str], fail_on_run: int | None = None):
    run_count = 0

    def probe(_path, _tools):
        calls.append("probe")
        return VideoInfo(6.0, 1280, 720, 30.0, True)

    def run(command, _duration, progress=None, cancel=None):
        nonlocal run_count
        run_count += 1
        calls.append(f"run:{Path(command[-1]).suffix}")
        if fail_on_run == run_count:
            raise RuntimeError("planned failure")
        target = Path(command[-1])
        if target.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            Image.new("RGB", (32, 18), (20, 80, 160)).save(target)
        else:
            target.write_bytes(b"fake-video")
        if progress:
            progress(1.0)

    def apple_jpeg(source, output, _asset_id, **_kwargs):
        calls.append("apple-jpeg")
        shutil.copy2(source, output)

    def apple_mov(source, output, _asset_id, _still, _duration, **_kwargs):
        calls.append("apple-mov")
        shutil.copy2(source, output)

    def verify(paths, _asset_id):
        calls.append("verify")
        assert all(path.is_file() for path in paths.values())

    return dict(
        probe_fn=probe,
        ffmpeg_fn=run,
        apple_jpeg_fn=apple_jpeg,
        apple_mov_fn=apple_mov,
        verify_fn=verify,
        photos_validate_fn=lambda _photo, _video: "",
    )


def test_converter_runs_stages_and_publishes_manifest(tmp_path: Path):
    calls: list[str] = []
    progress: list[tuple[int, str]] = []
    converter = Converter(
        Toolchain(Path("ffmpeg")), **fake_dependencies(calls)
    )

    bundle = converter.convert(options(tmp_path), progress=lambda value, text: progress.append((value, text)))

    assert bundle.directory.is_dir()
    apple_photo = bundle.by_role("iphone_photo")
    apple_video = bundle.by_role("iphone_video")
    assert apple_photo is not None and apple_video is not None
    assert apple_photo.stem == apple_video.stem
    assert bundle.instructions.is_file()
    instructions = bundle.instructions.read_text(encoding="utf-8")
    assert "iPhone / iPad" in instructions
    assert calls == [
        "probe",
        "run:.mp4",
        "run:.png",
        "apple-jpeg",
        "apple-mov",
        "verify",
    ]
    assert progress[0] == (0, "探测视频")
    assert progress[-1] == (100, "转换完成")
    assert [value for value, _text in progress] == sorted(value for value, _text in progress)

    manifest = json.loads(bundle.manifest.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 3
    assert manifest["source_name"] == "家庭 视频.mp4"
    assert manifest["asset_id"]
    assert manifest["target"] == "apple-live-photo"
    assert {item["role"] for item in manifest["files"]} == {
        "iphone_photo",
        "iphone_video",
        "instructions",
    }
    assert all(len(item["sha256"]) == 64 for item in manifest["files"])


def test_converter_generates_only_apple_pair(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    bundle = converter.convert(options(tmp_path))

    manifest = json.loads(bundle.manifest.read_text(encoding="utf-8"))
    expected_roles = {"iphone_photo", "iphone_video", "instructions"}
    assert {item["role"] for item in manifest["files"]} == expected_roles
    assert {item.role for item in bundle.outputs} == expected_roles - {"instructions"}
    assert calls.count("run:.mp4") == 1
    assert calls.count("run:.png") == 1
    assert manifest["schema_version"] == 3
    assert manifest["target"] == "apple-live-photo"
    assert not any(path.name.startswith(".common") for path in bundle.directory.iterdir())


def test_converter_instructions_and_directory_follow_the_segment(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    bundle = converter.convert(options(tmp_path, segment_label="片段02"))

    instructions = bundle.instructions.read_text(encoding="utf-8")
    assert "片段02" in bundle.directory.name
    assert "iPhone / iPad" in instructions
    assert ".pvt" in instructions


def test_converter_failure_removes_temporary_directory_and_publishes_nothing(tmp_path: Path):
    calls: list[str] = []
    conversion = options(tmp_path)
    converter = Converter(
        Toolchain(Path("ffmpeg")), **fake_dependencies(calls, fail_on_run=2)
    )

    with pytest.raises(RuntimeError, match="planned failure"):
        converter.convert(conversion)

    assert conversion.output_dir.is_dir()
    assert list(conversion.output_dir.iterdir()) == []


def test_converter_honors_cancellation_between_stages(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(
        Toolchain(Path("ffmpeg")), **fake_dependencies(calls)
    )
    with pytest.raises(RuntimeError, match="取消"):
        converter.convert(options(tmp_path), cancel=lambda: len(calls) >= 2)


def test_converter_rejects_an_output_path_that_is_a_file(tmp_path: Path):
    output_file = tmp_path / "output-file"
    output_file.write_text("not a directory", encoding="utf-8")
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    with pytest.raises(ValueError, match="不是文件夹"):
        converter.convert(options(tmp_path, output_dir=output_file))


def test_converter_explains_when_temp_directory_creation_fails(
    monkeypatch, tmp_path: Path
):
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    def fail(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr("livephoto.core.pipeline.tempfile.mkdtemp", fail)

    with pytest.raises(ValueError, match="临时文件"):
        converter.convert(options(tmp_path))


def test_converter_does_not_repeat_identical_progress_updates(tmp_path: Path):
    calls: list[str] = []
    dependencies = fake_dependencies(calls)
    original = dependencies["ffmpeg_fn"]

    def run(command, duration, progress=None, cancel=None):
        if Path(command[-1]).suffix == ".mp4":
            for _ in range(5):
                if progress:
                    progress(0.01)
        original(command, duration, progress=progress, cancel=cancel)

    dependencies["ffmpeg_fn"] = run
    progress: list[tuple[int, str]] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **dependencies)

    converter.convert(
        options(tmp_path),
        progress=lambda value, text: progress.append((value, text)),
    )

    assert progress.count((5, "生成共用兼容视频")) == 1


def test_system_validation_failure_warns_without_blocking_delivery(tmp_path: Path):
    calls: list[str] = []
    dependencies = fake_dependencies(calls)

    def failing_validator(_photo, _video):
        raise RuntimeError("配对无法识别")

    dependencies["photos_validate_fn"] = failing_validator
    converter = Converter(Toolchain(Path("ffmpeg")), **dependencies)

    bundle = converter.convert(options(tmp_path))

    assert bundle.directory.is_dir()
    assert bundle.by_role("iphone_photo") is not None
    assert bundle.warnings == ("iOS 系统级校验未通过：配对无法识别",)
    manifest = json.loads(bundle.manifest.read_text(encoding="utf-8"))
    assert manifest["verification"]["ios_system_check"] == "failed"
    assert manifest["verification"]["warnings"]


def test_system_validation_is_skipped_without_a_validator(tmp_path: Path, monkeypatch):
    calls: list[str] = []
    dependencies = fake_dependencies(calls)
    dependencies["photos_validate_fn"] = None
    monkeypatch.setattr(
        "livephoto.core.pipeline.photos_validate_supported", lambda: False
    )
    converter = Converter(Toolchain(Path("ffmpeg")), **dependencies)

    bundle = converter.convert(options(tmp_path))

    assert bundle.warnings == ()
    manifest = json.loads(bundle.manifest.read_text(encoding="utf-8"))
    assert manifest["verification"]["ios_system_check"] == "skipped"


def test_system_validation_runs_when_supported(tmp_path: Path, monkeypatch):
    calls: list[str] = []
    dependencies = fake_dependencies(calls)
    monkeypatch.setattr(
        "livephoto.core.pipeline.photos_validate_supported", lambda: True
    )
    converter = Converter(Toolchain(Path("ffmpeg")), **dependencies)

    bundle = converter.convert(options(tmp_path))

    manifest = json.loads(bundle.manifest.read_text(encoding="utf-8"))
    assert manifest["verification"]["ios_system_check"] == "passed"


def test_manifest_records_the_cover_frame_number(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    bundle = converter.convert(options(tmp_path, cover_time=1.5))

    manifest = json.loads(bundle.manifest.read_text(encoding="utf-8"))
    assert manifest["verification"]["cover_frame"] == 45
