from pathlib import Path

import pytest

from livephoto.core.models import ConversionOptions, VideoInfo
from livephoto.core.pipeline import Converter, _ensure_free_space
from livephoto.core.tools import Toolchain


def options(tmp_path: Path, **changes) -> ConversionOptions:
    source = tmp_path / "来源.mp4"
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


def fake_dependencies(calls: list[str], **overrides):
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
        calls.append("apple-jpeg")
        import shutil

        shutil.copy2(source, output)

    def apple_mov(source, output, _asset_id, _still, _duration, **_kwargs):
        calls.append("apple-mov")
        import shutil

        shutil.copy2(source, output)

    def verify(paths, _asset_id):
        calls.append("verify")

    dependencies = dict(
        probe_fn=probe,
        ffmpeg_fn=run,
        apple_jpeg_fn=apple_jpeg,
        apple_mov_fn=apple_mov,
        verify_fn=verify,
        photos_validate_fn=lambda _photo, _video: "",
    )
    dependencies.update(overrides)
    return dependencies


def test_a_custom_cover_is_processed_instead_of_a_video_frame(tmp_path: Path):
    calls: list[str] = []
    cover = tmp_path / "我的封面.jpg"
    cover.write_bytes(b"cover")
    converter = Converter(
        Toolchain(Path("ffmpeg")), **fake_dependencies(calls)
    )

    bundle = converter.convert(options(tmp_path, cover_image=cover))

    assert "run:.png" in calls
    assert bundle.by_role("iphone_photo") is not None


def test_the_bundle_carries_a_pvt_package_for_apple_targets(tmp_path: Path):
    calls: list[str] = []
    converter = Converter(
        Toolchain(Path("ffmpeg")), **fake_dependencies(calls)
    )

    bundle = converter.convert(options(tmp_path))

    pvt = bundle.directory / "来源.pvt"
    assert pvt.is_dir()
    assert (pvt / "metadata.plist").is_file()
    # 配对资产包里静图与视频同名，扩展名跟静图格式一致。
    assert (pvt / "来源.jpg").is_file() or (pvt / "来源.heic").is_file()
    assert (pvt / "来源.mov").is_file()
    assert (pvt / "来源.mov").is_file()

    import json

    manifest = json.loads(bundle.manifest.read_text(encoding="utf-8"))
    assert manifest["pvt_package"] == "来源.pvt"




def test_an_oversized_result_is_rejected(tmp_path: Path, monkeypatch):
    calls: list[str] = []
    dependencies = fake_dependencies(calls)

    def run(command, duration, progress=None, cancel=None):
        target = Path(command[-1])
        if target.suffix.lower() == ".mp4":
            target.write_bytes(b"x" * (2 * 1024 * 1024))
        else:
            from PIL import Image

            Image.new("RGB", (32, 18), (20, 80, 160)).save(target)
        if progress:
            progress(1.0)

    dependencies["ffmpeg_fn"] = run
    monkeypatch.setattr(
        "livephoto.core.pipeline.MAX_OUTPUT_BYTES", 1024 * 1024
    )
    converter = Converter(Toolchain(Path("ffmpeg")), **dependencies)

    with pytest.raises(ValueError, match="片段太长"):
        converter.convert(options(tmp_path))


def test_free_space_is_checked_before_conversion(tmp_path: Path, monkeypatch):
    calls: list[str] = []
    converter = Converter(
        Toolchain(Path("ffmpeg")), **fake_dependencies(calls)
    )

    def no_space(_directory, _source):
        raise ValueError("输出目录所在磁盘空间不足，请清理空间后重试")

    monkeypatch.setattr("livephoto.core.pipeline._ensure_free_space", no_space)

    with pytest.raises(ValueError, match="磁盘空间不足"):
        converter.convert(options(tmp_path))
    # 空间检查在探测之后、转码之前，探测过了但没有开始转码。
    assert calls == ["probe"]


def test_free_space_check_is_silent_when_the_directory_cannot_be_measured(tmp_path: Path):
    # 拿不到磁盘信息时不能因此阻断转换。
    missing = tmp_path / "not-created" / "deep"
    _ensure_free_space(missing, tmp_path / "source.mp4")
