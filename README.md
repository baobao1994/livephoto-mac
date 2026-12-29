# 视频转 Live 图（macOS 版）

把一段视频转成 Apple 实况照片（Live Photo）的桌面工具：Python 3.10+ / PySide6 / FFmpeg，完全本地处理，不上传视频。

支持多片段剪辑、HEIC 静图、画面比例裁切、封面选帧、长曝光，以及按机型与刷新率生成的 iPhone 锁屏动态壁纸档（10-bit HEVC Main 10，60/120fps）。

## macOS 快速开始

1. 双击 `一键安装.command`（用 Python 3.12 建虚拟环境并安装依赖）。
2. 双击 `启动图形界面.command` 打开图形界面。
3. 或双击 `命令行转换.command`，用 `示例/` 里的示例视频做一次命令行转换。

详细功能、命令行参数与成品说明见 [源码/README.md](源码/README.md)；兼容性与传输方法见 [源码/docs/COMPATIBILITY.md](源码/docs/COMPATIBILITY.md)。

## 目录结构

| 路径 | 说明 |
|---|---|
| `源码/` | 程序源码、测试、脚本与文档（`livephoto/` 为 Python 包） |
| `示例/` | 合成示例视频（用于快速体验与测试） |
| `一键安装.command` 等 | macOS 双击启动脚本 |

## 致谢与许可

本项目基于 [yangzhen-23/video-to-live-photo](https://github.com/yangzhen-23/video-to-live-photo)（作者：杨振）修改而来，在其上做了 macOS 适配、iOS 生态 All-in、HEIC 默认、锁屏动态壁纸档与界面重做等改动。

按 Apache License 2.0 授权，原项目的 `LICENSE`、`NOTICE` 与署名声明保留在 `源码/` 下。