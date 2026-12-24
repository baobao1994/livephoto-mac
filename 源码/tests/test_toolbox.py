import subprocess
from pathlib import Path

import pytest
from PIL import Image

from livephoto.core.apple import (
    inspect_live_jpeg,
    inspect_live_still,
    write_live_jpeg,
    write_live_mov,
)
from livephoto.core.heic import read_still_exif, write_heic_still
from livephoto.core.toolbox import (
    ToolError,
    copy_meta,
    detect_layout,
    extract,
    repair,
)


ASSET_ID = "DECA08B1-6604-4E08-8174-093FCB11EC17"
OTHER_ID = "11111111-2222-3333-4444-555555555555"


def make_pair(tmp_path: Path, asset_id: str = ASSET_ID) -> tuple[Path, Path]:
    """造一对最小的 Apple 实况照片资源：静图 + MOV。"""
    still = tmp_path / "photo.jpg"
    Image.new("RGB", (32, 18), (30, 120, 210)).save(still, quality=92)
    write_live_jpeg(still, still, asset_id)
    movie = tmp_path / "photo.mov"
    _encode_movie(movie)
    # 写入配对标识与 still-image-time 轨，这样 MOV 才是真正的配对资源。
    write_live_mov(movie, movie, asset_id, 0.5, 1.0)
    return still, movie


def _encode_movie(target: Path) -> None:
    """用 FFmpeg 造一个真实可解析的 MOV（repair 需要读出它的资产标识）。"""
    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=32x18:rate=30:duration=1",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-an",
        str(target),
    ]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        pytest.skip("需要 FFmpeg 才能构造测试用 MOV")


def test_detect_layout_tells_stills_and_movies_apart(tmp_path: Path):
    still, movie = make_pair(tmp_path)
    assert detect_layout(still) == "still"
    assert detect_layout(movie) == "movie"


def test_detect_layout_rejects_an_unrecognised_file(tmp_path: Path):
    junk = tmp_path / "notes.bin"
    junk.write_bytes(b"nothing to see here")
    with pytest.raises(ToolError, match="不是可识别"):
        detect_layout(junk)


def test_extract_copies_both_halves_of_the_pair(tmp_path: Path):
    still, movie = make_pair(tmp_path)
    output = tmp_path / "out"

    produced = extract(still, output)

    names = sorted(path.name for path in produced)
    assert names == ["photo.jpg", "photo.mov"]
    assert (output / "photo.jpg").read_bytes() == still.read_bytes()
    assert (output / "photo.mov").read_bytes() == movie.read_bytes()


def test_extract_works_from_the_video_side(tmp_path: Path):
    still, movie = make_pair(tmp_path)
    produced = extract(movie, tmp_path / "out")
    assert sorted(path.name for path in produced) == ["photo.jpg", "photo.mov"]


def test_extract_can_skip_the_still(tmp_path: Path):
    still, _movie = make_pair(tmp_path)
    produced = extract(still, tmp_path / "out", image=False)
    assert [path.name for path in produced] == ["photo.mov"]


def test_extract_reports_a_missing_file_in_chinese(tmp_path: Path):
    with pytest.raises(ToolError, match="找不到文件"):
        extract(tmp_path / "missing.jpg", tmp_path / "out")


def test_extract_reports_a_missing_partner_in_chinese(tmp_path: Path):
    still = tmp_path / "lonely.jpg"
    Image.new("RGB", (16, 16), (1, 2, 3)).save(still)
    with pytest.raises(ToolError, match="必须成对存在"):
        extract(still, tmp_path / "out")


def test_repair_fixes_a_broken_pairing_identifier(tmp_path: Path):
    # 静图与视频来自不同来源，标识对不上——相册里就只显示静态图。
    still, _movie = make_pair(tmp_path, asset_id=OTHER_ID)
    movie = tmp_path / "photo.mov"
    write_live_mov(movie, movie, ASSET_ID, 0.5, 1.0)

    report = repair(still, tmp_path / "fixed")

    assert report["repaired"] is True
    assert report["previous_identifier"] == OTHER_ID
    assert report["identifier"] == ASSET_ID
    fixed = tmp_path / "fixed" / "photo.jpg"
    assert inspect_live_jpeg(fixed) == ASSET_ID


def test_repair_leaves_a_healthy_pair_alone(tmp_path: Path):
    still, _movie = make_pair(tmp_path)
    report = repair(still, tmp_path / "fixed")
    assert report["repaired"] is False
    assert "一致" in report["reason"]


def test_repair_refuses_a_video_as_the_target(tmp_path: Path):
    still, movie = make_pair(tmp_path)
    with pytest.raises(ToolError, match="请指定静图文件"):
        repair(movie, tmp_path / "fixed")


def test_repair_reports_a_missing_partner(tmp_path: Path):
    still = tmp_path / "lonely.jpg"
    Image.new("RGB", (16, 16), (1, 2, 3)).save(still)
    with pytest.raises(ToolError, match="找不到"):
        repair(still, tmp_path / "fixed")


def test_copy_meta_moves_exif_onto_another_image(tmp_path: Path):
    donor = tmp_path / "donor.jpg"
    exif = Image.Exif()
    exif[0x010F] = "Donor"
    exif[0x0110] = "Model X"
    exif[0x0132] = "2021:03:04 05:06:07"
    Image.new("RGB", (32, 18), (1, 2, 3)).save(donor, exif=exif)

    target = tmp_path / "target.jpg"
    Image.new("RGB", (32, 18), (9, 9, 9)).save(target)

    report = copy_meta(donor, target, tmp_path / "out", include=("exif",))

    assert report["copied"] == ["exif"]
    moved = Image.open(tmp_path / "out" / "target.jpg").getexif()
    assert moved.get(0x010F) == "Donor"
    assert moved.get(0x0110) == "Model X"
    assert moved.get(0x0132) == "2021:03:04 05:06:07"


def test_copy_meta_reports_a_missing_file(tmp_path: Path):
    with pytest.raises(ToolError, match="找不到文件"):
        copy_meta(tmp_path / "missing.jpg", tmp_path / "also-missing.jpg", tmp_path / "o")


def _make_heic_pair(tmp_path: Path, asset_id: str = ASSET_ID) -> tuple[Path, Path]:
    """造一对 HEIC 静图 + MOV；没有 sips 的环境直接跳过。"""
    jpeg = tmp_path / "photo.jpg"
    Image.new("RGB", (32, 18), (30, 120, 210)).save(jpeg, quality=92)
    write_live_jpeg(jpeg, jpeg, asset_id)
    still = tmp_path / "photo.heic"
    if write_heic_still(jpeg, still) != still:
        pytest.skip("需要 macOS sips 才能生成 HEIC")
    movie = tmp_path / "photo.mov"
    _encode_movie(movie)
    write_live_mov(movie, movie, asset_id, 0.5, 1.0)
    return still, movie


def test_repair_fixes_a_broken_heic_pair_without_re_encoding(tmp_path: Path):
    still, _movie = _make_heic_pair(tmp_path, asset_id=OTHER_ID)
    movie = tmp_path / "photo.mov"
    write_live_mov(movie, movie, ASSET_ID, 0.5, 1.0)

    report = repair(still, tmp_path / "fixed")

    assert report["repaired"] is True
    assert report["previous_identifier"] == OTHER_ID
    assert report["identifier"] == ASSET_ID
    fixed = tmp_path / "fixed" / "photo.heic"
    assert inspect_live_still(fixed) == ASSET_ID
    # 原地改 UUID，不重新编码画面：文件大小不变。
    assert fixed.stat().st_size == still.stat().st_size


def test_repair_leaves_a_healthy_heic_pair_alone(tmp_path: Path):
    still, _movie = _make_heic_pair(tmp_path)
    report = repair(still, tmp_path / "fixed")
    assert report["repaired"] is False


def test_copy_meta_reads_exif_from_a_heic_donor(tmp_path: Path):
    donor_jpeg = tmp_path / "donor.jpg"
    exif = Image.Exif()
    exif[0x010F] = "Donor"
    exif[0x0110] = "Model X"
    Image.new("RGB", (32, 18), (1, 2, 3)).save(donor_jpeg, exif=exif)
    donor = tmp_path / "donor.heic"
    if write_heic_still(donor_jpeg, donor) != donor:
        pytest.skip("需要 macOS sips 才能生成 HEIC")
    target = tmp_path / "target.jpg"
    Image.new("RGB", (32, 18), (9, 9, 9)).save(target)

    copy_meta(donor, target, tmp_path / "out", include=("exif",))

    moved = Image.open(tmp_path / "out" / "target.jpg").getexif()
    assert moved.get(0x010F) == "Donor"
    assert moved.get(0x0110) == "Model X"


def test_copy_meta_writes_exif_into_a_heic_target(tmp_path: Path):
    donor = tmp_path / "donor.jpg"
    exif = Image.Exif()
    exif[0x0110] = "Model X"
    Image.new("RGB", (32, 18), (1, 2, 3)).save(donor, exif=exif)
    target_jpeg = tmp_path / "target_src.jpg"
    Image.new("RGB", (32, 18), (9, 9, 9)).save(target_jpeg)
    target = tmp_path / "target.heic"
    if write_heic_still(target_jpeg, target) != target:
        pytest.skip("需要 macOS sips 才能生成 HEIC")

    copy_meta(donor, target, tmp_path / "out", include=("exif",))

    written = read_still_exif(tmp_path / "out" / "target.heic")
    assert written.get(0x0110) == "Model X"
