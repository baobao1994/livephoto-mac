# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振

from pathlib import Path

from scripts.check_markdown_links import find_broken_links


def test_markdown_link_checker_reports_missing_relative_target(tmp_path: Path):
    readme = tmp_path / "README.md"
    readme.write_text(
        "[missing](docs/missing.md)\n[web](https://example.com)\n",
        encoding="utf-8",
    )

    assert find_broken_links(tmp_path, [readme]) == [
        "README.md -> docs/missing.md"
    ]


def test_public_documentation_links_are_valid():
    root = Path(__file__).resolve().parents[1]
    files = [root / "README.md", *sorted((root / "docs").glob("*.md"))]

    assert find_broken_links(root, files) == []


def test_public_documentation_describes_the_apple_only_workflow():
    root = Path(__file__).resolve().parents[1]
    readme = (root / "README.md").read_text(encoding="utf-8")
    architecture = (root / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    compatibility = (root / "docs" / "COMPATIBILITY.md").read_text(encoding="utf-8")
    learning_guide = (root / "docs" / "PROJECT_CODE_AND_GIT_GUIDE.md").read_text(
        encoding="utf-8"
    )

    # 只做 Apple 实况照片——文档必须说清产品边界。
    assert "Apple 实况照片" in readme
    assert "00:03.00" in readme
    assert "--jpeg" in readme
    assert "--lock-screen-wallpaper" in readme
    assert "锁屏动态壁纸" in readme
    assert "锁屏动态壁纸" in compatibility
    assert "apple_wallpaper.py" in architecture
    assert "BatchConversionWorker" in architecture
    assert "只做" in compatibility
    assert "schema_version 当前为 3" in learning_guide
    assert "time_spinbox.py" in learning_guide
    # 安卓相关的格式不应再作为能力出现在面向用户的文档里。
    # （"不再支持"这类说明性文字允许出现，但不能出现在能力介绍里。）
    readme_intro = readme.split("## 平台兼容性")[0]
    assert "Motion Photo" not in readme_intro
    assert "OriginOS" not in readme_intro
    # 兼容性文档里提到它们的地方必须都在"已移除"的语境里。
    for line in compatibility.splitlines():
        if "Motion Photo" in line or "OriginOS" in line:
            assert any(
                word in line for word in ("不再支持", "不生成", "不是同一个公开标准")
            ), f"兼容性文档里不该再把安卓格式当能力介绍：{line}"
