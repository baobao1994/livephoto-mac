from pathlib import Path

import pytest

from livephoto.core.models import ConversionOptions
from livephoto.core.pipeline import Converter
from livephoto.core.tools import Toolchain
from livephoto.core.transcode import build_long_exposure_command


@pytest.fixture(scope="session")
def tools() -> Toolchain:
    try:
        return Toolchain.discover()
    except RuntimeError:
        pytest.skip("本机没有可用的 FFmpeg")


def encode_source(tools: Toolchain, output: Path, duration: float = 2.0) -> Path:
    import subprocess

    command = [
        str(tools.ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size=320x180:rate=30:duration={duration}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(output),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        pytest.skip(f"本机 FFmpeg 无法生成测试素材：{result.stderr[-400:]}")
    return output


def test_long_exposure_command_accumulates_the_whole_clip():
    command = build_long_exposure_command(
        Toolchain(Path("tools/ffmpeg")), Path("clip.mp4"), 60, Path("out.jpg")
    )
    assert command[command.index("-vf") + 1] == "tmix=frames=60"
    # 不能加 -frames:v 1，那样只会拿到还没积累够的第一帧。
    assert "-frames:v" not in command
    assert command[command.index("-update") + 1] == "1"


def test_long_exposure_command_needs_at_least_two_frames():
    with pytest.raises(ValueError, match="至少需要 2 帧"):
        build_long_exposure_command(
            Toolchain(Path("tools/ffmpeg")), Path("clip.mp4"), 1, Path("out.jpg")
        )


def test_long_exposure_is_produced_when_asked(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "src.mp4")
    options = ConversionOptions(
        input_path=source,
        output_dir=tmp_path / "out",
        duration=2.0,
        cover_time=1.0,
        quality="fast",
        long_exposure=True,
    )

    bundle = Converter(tools).convert(options)

    exposure = bundle.by_role("long_exposure")
    assert exposure is not None
    assert exposure.is_file()
    from PIL import Image

    with Image.open(exposure) as image:
        assert image.size == (320, 180)


def test_no_long_exposure_without_asking(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "src.mp4")
    options = ConversionOptions(
        input_path=source,
        output_dir=tmp_path / "out",
        duration=2.0,
        cover_time=1.0,
        quality="fast",
    )

    bundle = Converter(tools).convert(options)

    assert bundle.by_role("long_exposure") is None
