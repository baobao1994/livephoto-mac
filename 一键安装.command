#!/bin/zsh
# 双击运行：从头重建 Python 环境（网络不好或换了电脑时用）
cd "$(dirname "$0")" || exit 1

PY=""
for c in /opt/homebrew/bin/python3.12 /usr/local/bin/python3.12 python3.12; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
done

if [ -z "$PY" ]; then
  echo "没有 Python 3.12。请先安装：brew install python@3.12"
  echo "（Pillow 必须 >=10,<12，3.13+ 没有对应包，所以一定要 3.12）"
  read -r "?按回车关闭…"
  exit 1
fi

echo "用 $PY 建虚拟环境…"
rm -rf .venv
"$PY" -m venv .venv || exit 1

echo "装依赖（清华镜像）…"
.venv/bin/pip install -q --upgrade pip --index-url https://pypi.tuna.tsinghua.edu.cn/simple
.venv/bin/pip install -q --index-url https://pypi.tuna.tsinghua.edu.cn/simple \
  "Pillow>=10,<12" PySide6-Essentials shiboken6 imageio-ffmpeg
.venv/bin/pip install -q --no-deps ./源码

echo "自检…"
.venv/bin/python -c "import PIL, PySide6, livephoto; print('Pillow', PIL.__version__, '· Qt', PySide6.__version__, '· livephoto OK')"

echo
echo "好了，双击「启动图形界面.command」开始用。"
read -r "?按回车关闭…"
