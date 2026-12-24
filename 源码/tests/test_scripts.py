# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import capture_ui
import scripts.verify_bundle as verifier
from scripts import verify_ios_livephoto as ios_verifier


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_help(script: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / script), "--help"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def test_verify_bundle_script_can_run_directly():
    result = run_help("verify_bundle.py")
    assert result.returncode == 0, result.stderr


def test_make_sample_video_script_can_run_directly():
    result = run_help("make_sample_video.py")
    assert result.returncode == 0, result.stderr


def test_capture_ui_script_can_run_directly():
    result = run_help("capture_ui.py")
    assert result.returncode == 0, result.stderr


def test_capture_ui_parser_accepts_dialog_mode():
    args = capture_ui.build_parser().parse_args(["dialog.png", "--dialog"])

    assert args.output == Path("dialog.png")
    assert args.dialog is True


def test_markdown_link_checker_can_run_directly():
    result = run_help("check_markdown_links.py")
    assert result.returncode == 0, result.stderr


def test_repository_checker_can_run_directly():
    result = run_help("check_repository.py")
    assert result.returncode == 0, result.stderr


def test_verify_bundle_requires_the_apple_pair_roles():
    assert verifier.REQUIRED_ROLES == {
        "iphone_photo",
        "iphone_video",
        "instructions",
    }


def test_verify_bundle_rejects_path_traversal_in_manifest(tmp_path: Path):
    directory = tmp_path / "bundle"
    directory.mkdir()
    manifest = {
        "files": [
            {"role": "iphone_photo", "name": "../evil.jpg", "size": 1, "sha256": "x"},
            {"role": "iphone_video", "name": "../evil.mp4", "size": 1, "sha256": "x"},
            {"role": "instructions", "name": "../evil.txt", "size": 1, "sha256": "x"},
        ],
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="文件名"):
        verifier.verify_bundle(directory)


def test_verify_bundle_rejects_duplicate_roles(tmp_path: Path):
    directory = tmp_path / "bundle"
    directory.mkdir()
    manifest = {
        "files": [
            {"role": "iphone_photo", "name": "a.jpg", "size": 1, "sha256": "x"},
            {"role": "iphone_photo", "name": "b.jpg", "size": 1, "sha256": "x"},
        ],
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="重复"):
        verifier.verify_bundle(directory)


def test_verify_bundle_requires_a_file_list(tmp_path: Path):
    directory = tmp_path / "bundle"
    directory.mkdir()
    (directory / "manifest.json").write_text(
        json.dumps({"target": "apple-live-photo"}), encoding="utf-8"
    )

    with pytest.raises(ValueError, match="文件清单"):
        verifier.verify_bundle(directory)


def test_verify_bundle_cli_reports_errors_without_a_traceback(
    monkeypatch, tmp_path: Path, capsys
):
    monkeypatch.setattr(sys, "argv", ["verify_bundle.py", str(tmp_path)])

    with pytest.raises(SystemExit) as excinfo:
        verifier.main()

    assert excinfo.value.code == 1
    assert "校验失败" in capsys.readouterr().err


def test_match_device_prefers_the_exact_name_over_a_longer_one():
    lines = [
        "    iPhone 18 Pro Max (11111111-2222-3333-4444-555555555555) (Booted)",
        "    iPhone 18 Pro (0AF1AAF8-F64D-4F58-A898-6D7F543FF1C5) (Booted)",
    ]
    assert (
        ios_verifier._match_device("iPhone 18 Pro", lines)
        == "0AF1AAF8-F64D-4F58-A898-6D7F543FF1C5"
    )


def test_match_device_falls_back_to_a_substring_match():
    lines = ["    iPhone 18 Pro (0AF1AAF8-F64D-4F58-A898-6D7F543FF1C5) (Booted)"]
    assert (
        ios_verifier._match_device("18 Pro", lines)
        == "0AF1AAF8-F64D-4F58-A898-6D7F543FF1C5"
    )
    assert ios_verifier._match_device("iPhone 99", lines) == ""
