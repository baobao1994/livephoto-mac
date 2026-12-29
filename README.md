<p align="center">
  <img src="源码/livephoto/ui/assets/brand_icon.png" alt="视频转 Live 图应用图标" width="128">
</p>

<h1 align="center">视频转 Live 图</h1>

<p align="center">
  把一段视频变成 Apple 实况照片（Live Photo）的 macOS 桌面工具<br>
  完全本地处理，不上传视频
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Platform-macOS-000000?logo=apple&logoColor=white" alt="macOS">
  <img src="https://img.shields.io/badge/UI-PySide6-41CD52?logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/License-Apache--2.0-green" alt="Apache-2.0">
</p>

<p align="center">
  <img src="源码/docs/assets/readme-hero.png" alt="视频转 Live 图：把一段视频变成 iPhone 实况照片、锁屏动态壁纸" width="100%">
</p>

## 功能亮点

- **Apple 实况照片**：输出标准配对资源（`.heic`/`.jpg` + `.mov`）与 `.pvt` 配对资产包，iPhone、iPad、Mac「照片」均可识别
- **多片段独立生成**：一个视频可添加多个片段，每个片段生成独立成品目录
- **界面内播放与选封面**：视频与选定片段可直接预览，时间尺拖动手柄改区间、拖「封面」标记改封面时刻，也可用本地图片当封面
- **HEIC 静图**：默认 iPhone 相机原生格式，同画质体积约为 JPEG 的三分之一
- **锁屏动态壁纸档**：按机型（26 档，覆盖 iPhone 13~18 全系 / Air / 17e / 16e / SE 3 与通用档）和刷新率（60/120fps）生成 10-bit HEVC Main 10 产物，逐字节对齐真机实拍 Live Photo 的元数据与时间轴
- **长曝光照片**：把整段视频的光影累积成一张长曝光静图
- **Mac「照片」直写**：生成后可通过 PhotoKit 直接写入照片资料库，无需手动拖入

## 效果预览

<p align="center">
  <img src="源码/docs/assets/readme-lockscreen.gif" alt="锁屏动态壁纸档效果：iPhone 锁屏上的实况照片会动" width="340">
</p>

<p align="center">锁屏动态壁纸档预览：1080×1920 · 60fps（基于成片逐帧合成）</p>

## 界面预览

| 导入空态 | 编辑页 · 基础设置 |
|---|---|
| ![导入空态：拖入视频开始制作 Live 图](源码/docs/assets/application.png) | ![编辑页：视频舞台、时间尺、胶片条与基础设置侧栏](源码/docs/assets/application-editor.png) |
| 未导入视频时只显示全宽拖放区与三步流程条；拖入或选择视频后展开完整工作区 | 顶部显示文件信息条，左侧为视频舞台、可拖动时间尺与三帧胶片条，右侧「基础设置」可选择画质、画面比例、声音、输出格式（HEIC / JPEG + MOV）、封面与片段时长 |

| 附加输出 |
|---|
| ![附加输出页：iPhone 锁屏动态壁纸、长曝光与 Mac 照片导入选项](源码/docs/assets/application-extras.png) |
| 切到「附加输出」可开启 iPhone 锁屏动态壁纸（26 档机型 + 60/120fps）、长曝光照片、Mac「照片」自动导入与生成后预览 |

> 界面截图使用演示视频《雨夜橘猫》（1080×1920 · 60fps）在 macOS 版界面实拍；可用 `示例/` 里的示例视频快速体验。

## 下载安装（macOS）

不想配置 Python 环境，可直接到 [Releases](https://github.com/baobao1994/livephoto-mac/releases/latest) 下载 `LivePhoto-Mac-0.3.0-arm64.dmg`（Apple Silicon，macOS 11 及以上），打开后把「视频转 Live 图」拖进「应用程序」即可。

> 安装包为本地临时（ad-hoc）签名、未做 Apple 公证：首次打开如提示“无法验证开发者”，请右键点按应用选择「打开」；如提示“已损坏”，可在终端执行 `xattr -dr com.apple.quarantine "/Applications/视频转 Live 图.app"` 后重试。

## macOS 快速开始（源码运行）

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