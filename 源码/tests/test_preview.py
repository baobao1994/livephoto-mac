from pathlib import Path

import pytest

from livephoto.core.models import ConversionOptions, VideoInfo
from livephoto.core.pipeline import Converter
from livephoto.core.tools import Toolchain


def options(tmp_path: Path, **changes) -> ConversionOptions:
    source = tmp_path / "来源.mp4"
    source.write_bytes(b"source")
    values = {
        "input_path": source,
        "output_dir": tmp_path / "输出",
        "start_time": 0.0,
        "duration": 3.0,
        "cover_time": 1.5,
    }
    values.update(changes)
    return ConversionOptions(**values)


def fake_dependencies(calls: list[str]):
    def probe(_path, _tools):
        calls.append("probe")
        return VideoInfo(6.0, 1280, 720, 30.0, True)

    def run(command, _duration, progress=None, cancel=None):
        calls.append(f"run:{Path(command[-1]).suffix}")
        target = Path(command[-1])
        if target.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            from PIL import Image

            Image.new("RGB", (32, 18), (20, 80, 160)).save(target)
        else:
            target.write_bytes(b"fake-video")
        if progress:
            progress(1.0)

    def apple_jpeg(source, output, _asset_id, **_kwargs):
        import shutil

        shutil.copy2(source, output)

    def apple_mov(source, output, _asset_id, _still, _duration, **_kwargs):
        import shutil

        shutil.copy2(source, output)

    def verify(paths, _asset_id):
        assert all(path.is_file() for path in paths.values())

    return dict(
        probe_fn=probe,
        ffmpeg_fn=run,
        apple_jpeg_fn=apple_jpeg,
        apple_mov_fn=apple_mov,
        verify_fn=verify,
        photos_validate_fn=lambda _photo, _video: "",
    )


def test_preview_mode_keeps_the_result_in_the_temporary_directory(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    bundle = converter.convert(options(tmp_path, defer_publish=True))

    assert bundle.pending is True
    assert bundle.directory.name.startswith(".livephoto-")
    assert bundle.by_role("iphone_photo").is_file()
    # 成品还没有出现在最终目录里。
    final = bundle.planned_path
    assert final is not None
    assert not final.exists()


def test_publishing_moves_the_result_to_the_final_directory(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    bundle = converter.convert(options(tmp_path, defer_publish=True))
    published = converter.publish(bundle)

    assert published.pending is False
    assert published.directory.is_dir()
    assert published.by_role("iphone_photo").is_file()
    assert published.manifest.is_file()
    assert published.instructions.is_file()
    assert not published.directory.name.startswith(".livephoto-")


def test_discarding_removes_the_unpublished_result(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    bundle = converter.convert(options(tmp_path, defer_publish=True))
    temporary = bundle.directory
    converter.discard(bundle)

    assert not temporary.exists()


def test_publishing_without_preview_is_a_no_op(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(Toolchain(Path("ffmpeg")), **fake_dependencies(calls))

    bundle = converter.convert(options(tmp_path))
    published = converter.publish(bundle)

    assert published is bundle
    assert published.pending is False
