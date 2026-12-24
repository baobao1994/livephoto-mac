# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
from __future__ import annotations

import sys


# 命令行子命令。走这些子命令时不开图形界面。
CLI_COMMANDS = ("convert", "extract", "repair", "copy-meta", "wallpaper-devices")


def main() -> int:
    if len(sys.argv) > 1 and (
        sys.argv[1] in CLI_COMMANDS or sys.argv[1] in {"-h", "--help"}
    ):
        from .cli import main as cli_main

        return cli_main(sys.argv[1:])
    from .app import main as app_main

    return app_main(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
