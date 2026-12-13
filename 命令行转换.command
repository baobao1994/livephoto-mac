#!/bin/zsh
# 双击运行：把「示例/」里的视频转成 iPhone 实况照片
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
     "$candidate" -c "import PIL" >/dev/null 2>&1; then
    RUN_PY="$candidate"
    break
  fi
done
if [ -z "$RUN_PY" ] && [ -x ".venv/bin/python" ]; then
  RUN_PY=".venv/bin/python"
fi
if [ -z "$RUN_PY" ]; then
  echo "没找到可用的 Python（系统 Python 缺少 Pillow，且没有 .venv）。"
  echo "先双击「一键安装.command」。"
  echo
  read -r "?按回车关闭…"
  exit 1
fi

# 始终优先跑源码，避免 site-packages 里的旧副本遮蔽刚修改的代码
export PYTHONPATH="$PWD/源码${PYTHONPATH:+:$PYTHONPATH}"

OUT="./成品"
mkdir -p "$OUT"

VIDEO="${1:-示例/示例视频-2.9s-明暗循环.mp4}"

if [ ! -f "$VIDEO" ]; then
  echo "找不到视频：$VIDEO"
  echo "把视频拖到这个脚本图标上，或在命令行传路径："
  echo "  ./命令行转换.command /path/to/your.mp4"
  read -r "?按回车关闭…"
  exit 1
fi

echo "输入：$VIDEO"
echo "输出：$OUT"
echo

# 用 -m 调用，不依赖 bin/ 里脚本的绝对路径，整个文件夹随便挪都能跑
"$RUN_PY" -m livephoto convert "$VIDEO" \
  --output "$OUT" \
  --duration 2.9 \
  --cover 0.4 \
  --mute \
  --target iphone \
  --quality high \
  --json

echo
echo "完成。成品在 $OUT 里，.jpg 和 .mov 必须成对导入「照片」App。"
read -r "?按回车关闭…"
