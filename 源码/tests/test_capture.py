# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 cavan
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from PIL import ExifTags, Image

from livephoto.core.capture import (
    apply_capture_metadata,
    format_exif_datetime,
    parse_creation_time,
    parse_iso6709,
)


def to_degrees(ref, dms) -> float:
    degrees, minutes, seconds = (float(item) for item in dms)
    value = degrees + minutes / 60 + seconds / 3600
    return -value if ref in {"S", "W"} else value


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("+37.3317-122.0307/", (37.3317, -122.0307)),
        ("+37.3317-122.0307+010.000/", (37.3317, -122.0307)),
        ("-33.8688+151.2093/", (-33.8688, 151.2093)),
        ("+37.3317", None),
        ("+99.0000-122.0307/", None),
        ("+37.3317-999.0000/", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_iso6709(text, expected):
    assert parse_iso6709(text) == expected


def test_parse_creation_time_converts_utc_into_local_time():
    moment = parse_creation_time("2023-05-06T07:08:09.000000Z")
    assert moment is not None
    assert moment.tzinfo is not None
    assert moment.astimezone(timezone.utc) == datetime(
        2023, 5, 6, 7, 8, 9, tzinfo=timezone.utc
    )


def test_parse_creation_time_keeps_naive_timestamps_untouched():
    moment = parse_creation_time("2023-05-06T07:08:09")
    assert moment == datetime(2023, 5, 6, 7, 8, 9)
    assert moment.tzinfo is None


@pytest.mark.parametrize("text", ["not a time", "", None, "   "])
def test_parse_creation_time_rejects_unusable_values(text):
    assert parse_creation_time(text) is None


def test_format_exif_datetime_uses_the_exif_layout():
    assert format_exif_datetime(datetime(2023, 5, 6, 7, 8, 9)) == "2023:05:06 07:08:09"
    assert format_exif_datetime(None) is None


def test_apply_capture_metadata_writes_time_and_gps(tmp_path: Path):
    exif = Image.Exif()
    apply_capture_metadata(
        exif,
        captured_at=datetime(2023, 5, 6, 7, 8, 9),
        location=(37.3317, -122.0307),
    )
    path = tmp_path / "cover.jpg"
    Image.new("RGB", (8, 8)).save(path, "JPEG", exif=exif)

    with Image.open(path) as image:
        read = image.getexif()
        exif_ifd = read.get_ifd(ExifTags.IFD.Exif)
        gps = read.get_ifd(ExifTags.IFD.GPSInfo)

    assert read[0x0132] == "2023:05:06 07:08:09"
    assert exif_ifd[0x9003] == "2023:05:06 07:08:09"
    assert exif_ifd[0x9004] == "2023:05:06 07:08:09"
    assert gps[0x0001] == "N"
    assert gps[0x0003] == "W"
    assert to_degrees(gps[0x0001], gps[0x0002]) == pytest.approx(37.3317, abs=1e-4)
    assert to_degrees(gps[0x0003], gps[0x0004]) == pytest.approx(-122.0307, abs=1e-4)


def test_apply_capture_metadata_keeps_southern_and_western_hemispheres(tmp_path: Path):
    exif = Image.Exif()
    apply_capture_metadata(exif, location=(-33.8688, 151.2093))
    path = tmp_path / "cover.jpg"
    Image.new("RGB", (8, 8)).save(path, "JPEG", exif=exif)

    with Image.open(path) as image:
        gps = image.getexif().get_ifd(ExifTags.IFD.GPSInfo)

    assert gps[0x0001] == "S"
    assert gps[0x0003] == "E"
    assert to_degrees(gps[0x0001], gps[0x0002]) == pytest.approx(-33.8688, abs=1e-4)
    assert to_degrees(gps[0x0003], gps[0x0004]) == pytest.approx(151.2093, abs=1e-4)


def test_apply_capture_metadata_leaves_gps_absent_when_unknown(tmp_path: Path):
    exif = Image.Exif()
    apply_capture_metadata(exif, captured_at=datetime(2023, 5, 6, 7, 8, 9))
    path = tmp_path / "cover.jpg"
    Image.new("RGB", (8, 8)).save(path, "JPEG", exif=exif)

    with Image.open(path) as image:
        read = image.getexif()
        gps = read.get_ifd(ExifTags.IFD.GPSInfo)

    assert read[0x0132] == "2023:05:06 07:08:09"
    assert 0x0002 not in gps
