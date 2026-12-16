#!/bin/zsh
# 重新编译 macOS“照片”导入组件（需要 Xcode Command Line Tools）。
# 仓库内已带编译好的 universal 二进制；只有改 Swift 源码或换机器时才需要运行。
set -euo pipefail
cd "$(dirname "$0")"

swiftc -O -swift-version 5 -target arm64-apple-macosx11.0 \
  -framework Photos -framework Foundation -framework AppKit \
  -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker Info.plist \
  -o .livephoto-photoimport-arm64 LivePhotoImporter.swift
swiftc -O -swift-version 5 -target x86_64-apple-macosx11.0 \
  -framework Photos -framework Foundation -framework AppKit \
  -Xlinker -sectcreate -Xlinker __TEXT -Xlinker __info_plist -Xlinker Info.plist \
  -o .livephoto-photoimport-x86_64 LivePhotoImporter.swift
lipo -create .livephoto-photoimport-arm64 .livephoto-photoimport-x86_64 \
  -output livephoto-photoimport
rm -f .livephoto-photoimport-arm64 .livephoto-photoimport-x86_64
codesign --force --sign - livephoto-photoimport
chmod +x livephoto-photoimport
./livephoto-photoimport status
