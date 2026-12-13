#!/bin/zsh
# 双击运行：打开「视频转 Live 图」图形界面
cd "$(dirname "$0")" || exit 1

# 优先使用系统自带的 FFmpeg/FFprobe；没有时才由 imageio-ffmpeg 兜底
if command -v ffmpeg >/dev/null 2>&1; then
  export LIVEPHOTO_FFMPEG="$(command -v ffmpeg)"
fi
if command -v ffprobe >/dev/null 2>&1; then
  export LIVEPHOTO_FFPROBE="$(command -v ffprobe)"
fi

# 有系统 Python 且已装好依赖时优先用系统 Python；否则用现有 .venv
RUN_PY=""
for candidate in python3.12 python3; do
  if command -v "$candidate" >/dev/null 2>&1 && \
     "$candidate" -c "import PIL, PySide6" >/dev/null 2>&1; then
    RUN_PY="$candidate"
    break
  fi
done
if [ -z "$RUN_PY" ] && [ -x ".venv/bin/python" ]; then
  RUN_PY=".venv/bin/python"
fi
if [ -z "$RUN_PY" ]; then
  echo "没找到可用的 Python（系统 Python 缺少 Pillow/PySide6，且没有 .venv）。"
  echo "先双击「一键安装.command」。"
  echo
  read -r "?按回车关闭…"
  exit 1
fi

# 始终优先跑源码，避免 site-packages 里的旧副本遮蔽刚修改的代码
export PYTHONPATH="$PWD/源码${PYTHONPATH:+:$PYTHONPATH}"
exec "$RUN_PY" "源码/run_gui.py" "$@"
