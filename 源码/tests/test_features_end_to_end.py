from pathlib import Path

import pytest
from PIL import Image

from livephoto.core.heic import open_still
from livephoto.core.models import ConversionOptions

from livephoto.core.pipeline import Converter
from livephoto.core.tools import Toolchain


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
        f"testsrc2=size=640x360:rate=30:duration={duration}",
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


def convert(tools: Toolchain, source: Path, output: Path, **overrides):
    values: dict[str, object] = {
        "start_time": 0.0,
        "duration": 2.0,
        "cover_time": 1.0,
        "quality": "fast",
    }
    values.update(overrides)
    options = ConversionOptions(input_path=source, output_dir=output, **values)
    return Converter(tools).convert(options)


def test_a_custom_cover_keeps_the_video_size(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "src.mp4")
    cover = tmp_path / "我的封面.jpg"
    Image.new("RGB", (1200, 1600), (30, 120, 210)).save(cover, quality=95)

    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        cover_image=cover,
    )

    with open_still(bundle.by_role("iphone_photo")) as image:
        assert image.size == (640, 360)


def test_a_custom_cover_respects_the_requested_aspect(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "src.mp4")
    cover = tmp_path / "我的封面.jpg"
    Image.new("RGB", (1200, 1600), (30, 120, 210)).save(cover, quality=95)

    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        cover_image=cover,
        aspect="9:16",
    )

    with open_still(bundle.by_role("iphone_photo")) as image:
        assert image.size == (202, 360)


def test_the_still_and_the_movie_share_the_same_size(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "src.mp4")

    for aspect, expected in (("original", (640, 360)), ("9:16", (202, 360))):
        bundle = convert(
            tools,
            source,
            tmp_path / f"out-{aspect}",
            aspect=aspect,
        )
        with open_still(bundle.by_role("iphone_photo")) as image:
            still_size = image.size
        import subprocess

        probe = subprocess.run(
            [
                str(tools.ffprobe),
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=p=0",
                str(bundle.by_role("iphone_video")),
            ],
            capture_output=True,
            text=True,
        )
        width, height = (int(part) for part in probe.stdout.strip().split(","))
        assert still_size == (width, height) == expected


def test_a_longer_clip_is_accepted(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "src.mp4", duration=8.0)

    bundle = convert(
        tools,
        source,
        tmp_path / "out",
        duration=8.0,
        cover_time=4.0,
    )

    assert bundle.by_role("iphone_video") is not None


def test_the_pvt_package_is_produced_next_to_the_pair(tools: Toolchain, tmp_path: Path):
    source = encode_source(tools, tmp_path / "src.mp4")

    bundle = convert(
        tools, source, tmp_path / "out"
    )

    pvt = bundle.directory / "src.pvt"
    assert pvt.is_dir()
    # 配对资产包里静图与视频同名，扩展名跟静图格式一致。
    assert (pvt / "src.jpg").is_file() or (pvt / "src.heic").is_file()
    assert (pvt / "src.mov").is_file()
    assert (pvt / "metadata.plist").is_file()


def test_a_narrow_aspect_crops_the_center_instead_of_stretching(
    tools: Toolchain, tmp_path: Path
):
    import subprocess

    from PIL import ImageChops, ImageStat

    from livephoto.core.heic import decode_still_to_png

    source = encode_source(tools, tmp_path / "src.mp4")
    bundle = convert(tools, source, tmp_path / "out", aspect="9:16", cover_time=1.0)

    produced_path = decode_still_to_png(
        bundle.by_role("iphone_photo"), tmp_path / "produced.png"
    )
    with Image.open(produced_path) as image:
        produced = image.convert("RGB")
    assert produced.size == (202, 360)

    def source_frame(vf: str) -> Image.Image:
        target = tmp_path / f"frame-{abs(hash(vf))}.png"
        command = [
            str(tools.ffmpeg), "-hide_banner", "-loglevel", "error", "-y",
            "-ss", "1.0", "-i", str(source), "-frames:v", "1",
            "-vf", vf, "-update", "1", str(target),
        ]
        result = subprocess.run(command, capture_output=True, text=True)
        assert result.returncode == 0, result.stderr[-300:]
        return Image.open(target).convert("RGB")

    def mean_diff(other: Image.Image) -> float:
        stat = ImageStat.Stat(ImageChops.difference(produced, other))
        return sum(stat.mean) / 3

    cropped = mean_diff(source_frame("crop=202:360"))
    stretched = mean_diff(source_frame("scale=202:360:flags=lanczos"))
    # 旧实现是直接 scale=202:360 把画面压扁；修复后应当贴近居中裁切。
    assert cropped < 8, f"与居中裁切的平均像素差过大：{cropped:.2f}"
    assert stretched > cropped * 3, (
        f"成品更像被拉伸而不是裁切：裁切差 {cropped:.2f}，拉伸差 {stretched:.2f}"
    )
