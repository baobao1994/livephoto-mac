# 视频转 Live 图

![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D4?logo=windows)
![License](https://img.shields.io/badge/License-Apache--2.0-green)

一个面向普通用户的桌面工具：从视频中添加一个或多个片段，生成 **Apple 实况照片（Live Photo）**——一组能被 iPhone、iPad 和 Mac「照片」识别为实况照片的配对资源。

![视频转 Live 图界面：导入视频后的剪辑与基础设置页](docs/assets/application-editor.png)

## 核心特性

- **专注 Apple 生态**：成品就是标准的 Apple 实况照片配对资源，iPhone / iPad / Mac 都能识别。
- **多片段独立生成**：一个视频可添加多个片段，每个片段分别得到独立成品目录。
- **六十进制时间**：开始、时长和封面显示为 `00:03.00`，长视频自动显示小时。
- **封面与定格帧严格一致**：封面直接从成片里按帧号抽出，长按播放时定格的那一帧就是封面本身。
- **界面内播放与选封面**：导入的视频和添加的片段都可以在界面里播放、拖动时间轴预览；推荐封面默认取片段正中，可在播放器里选帧、点缩略图跳转或改用本地图片，并一键恢复推荐封面。
- **保留拍摄信息**：源视频的拍摄时间与 GPS 会写进成品，导入相册后日期和位置都是对的。
- **画面比例可选**：保持原比例，或裁成 9:16 / 1:1 / 16:9 / 3:4，静图与动态部分始终同尺寸。
- **可以用自己的图当封面**：选一张本地照片，按同一套画幅裁切后作为静态封面。
- **配套资产包**：额外生成 `.pvt` 配对资产目录，整个文件夹传给 iPhone 后自动成为实况照片。
- **HEIC 静图**：默认用 HEIC（iPhone 相机原生格式，同画质体积约为 JPEG 的三分之一）。
- **锁屏动态壁纸档**：按机型（26 档，覆盖 iPhone 13~18 全系 / Air / 17e / 16e / SE 3 与通用档）和刷新率（60/120fps）生成对应分辨率、10-bit HEVC Main 10 编码的产物，逐字节对齐真机实拍 Live Photo 的元数据轨与时间轴，并额外生成 `*_锁屏壁纸.pvt` 配对目录。**60fps 配方已在 iPhone 14 / iOS 27 真机实测可开启锁屏动态开关**。
- **可选长曝光**：把整段视频的光影累积成一张长曝光照片。
- **批量转换**：命令行可以一次给多个视频，每个视频各自生成独立成品目录。
- **生成后先预览**：转换完先看封面再决定保存、放弃还是重做。
- **中文图形界面**：macOS 风格无边框窗口——未导入视频时只显示全宽拖放区；导入后左侧是视频舞台、时间尺与胶片条预览，右侧 312px 设置栏分「基础设置 / 附加输出」两页（顶栏同时出现日志、侧栏按钮），底部三步流程条；拖入视频、确认片段与封面、点「生成实况照片」即可。
- **完全本地处理**：不上传视频，不依赖云服务。
- **保留声音**：默认输出 H.264/AAC，也可选择静音。
- **安全输出**：新建带时间戳的成品目录，不覆盖原文件。
- **可验证**：manifest.json 记录文件大小和 SHA-256；macOS 上还会用 Apple 的解析器再确认一次配对是否被系统识别。

## 界面预览

| 导入视频 | 附加输出 |
|---|---|
| ![导入空态](docs/assets/application.png) | ![附加输出页](docs/assets/application-extras.png) |

## 平台兼容性

| 平台 | 支持情况 | 说明 |
|---|---|---|
| iPhone / iPad | ✅ 完整支持 | 配对资源与 `.pvt` 资产包，导入后相册显示 LIVE 标志，长按可播放 |
| Mac「照片」 | ✅ 完整支持 | 转换后可直接写入「照片」资料库 |
| iOS 17+ 锁屏动态壁纸 | ✅ 支持 | 勾选后额外生成一套专用产物（含 `_锁屏壁纸.pvt`），可按机型/刷新率（60 或 120fps）生成；60fps 配方已在 iPhone 14 / iOS 27 真机通过锁屏动态开关，其它机型分辨率与 120fps 真机兼容性待确认 |
| Windows / Linux | ⚠️ 仅生成文件 | 可产出 HEIC/JPEG + MOV，但本工具不负责写入非 Apple 相册 |

本工具只做 Apple 生态的实况照片。Android Motion Photo、vivo/iQOO OriginOS 等格式**不再支持**——
它们与 Apple 的配对机制完全不同，同时维护多套格式会让每一套都做不精。

详细传输方法与限制见 [兼容性说明](docs/COMPATIBILITY.md)。

## 下载与使用

普通用户建议从 [GitHub Releases](../../releases/latest) 下载最新 Windows ZIP：

1. 解压完整 ZIP，不能只复制其中的 EXE。
2. 双击“视频转Live图.exe”。
3. 把视频拖进虚线拖放区，或点击“选择文件”。
4. 在左侧舞台预览、点击或拖动时间尺；在右侧「基础设置」用 `00:03.00` 格式调整「片段开始 / 片段时长」（默认片段最多 3 秒，并给视频结尾留 0.5 秒余量，最短 1 秒），需要多个片段时点「+ 添加片段」；封面默认推荐片段正中，可拖动时间尺或胶片条两端手柄改区间、拖时间尺上的黄色「封面」标记微调封面时刻，或在播放器里点「当前画面」设为封面，也可「选择图片」改用本地图片；多个片段通过片段芯片切换。
5. 同一页选画面比例、声音开关与静图格式（HEIC 或 JPEG + MOV）；需要锁屏动态壁纸、长曝光或生成后预览时切到「附加输出」打开对应卡片，并选择壁纸机型与刷新率。
6. 确认底部「保存路径」后点击“生成实况照片”，进度与日志在右上角「日志」按钮的浮层里查看（可清空、收起），完成后可“打开成品文件夹”。

每个片段都会得到一个独立成品目录，并附带“使用说明.txt”。

## 成品文件说明

假设输入视频名为“假期.mp4”，成品目录里有：

| 文件 | 用途 |
|---|---|
| 假期.jpg + 假期.mov | Apple Live Photo 配对资源（**不能当两个普通文件分开传**） |
| 假期.pvt/ | Apple 配对资产包，整个文件夹传给 iPhone 即成实况照片 |
| 假期_长曝光.jpg | 可选，把整段视频的光影累积成一张 |
| 假期_锁屏壁纸.heic + 假期_锁屏壁纸.mov | 可选的锁屏动态壁纸档 |
| manifest.json | 文件角色、大小、哈希和转换参数 |
| 使用说明.txt | 针对 iOS 的传输步骤 |

`假期.jpg` 和 `假期.mov` 靠内部资产标识绑定，是**一对配对资源**，分开传或用普通文件传输都会丢失 Live 效果。
可靠的做法有三条，详见[兼容性说明](docs/COMPATIBILITY.md)：在 macOS 上从「照片」里隔空投送整张实况照片、
把 `假期.pvt` 整个文件夹传过去、或交给能识别配对的第三方导入工具。

## 从源码运行

要求 Windows 和 Python 3.10 或更高版本。

最简单的方法：

1. 双击“安装依赖.bat”。
2. 安装完成后双击“启动程序.bat”。

PowerShell 用户可以执行：

~~~powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m livephoto
~~~

命令行转换：

~~~powershell
.\.venv\Scripts\python.exe -m livephoto convert "输入.mp4" --output "成品目录"
~~~

静图改用 JPEG（需要兼容 Windows 看图软件时）：

~~~powershell
.\.venv\Scripts\python.exe -m livephoto convert "输入.mp4" --output "成品目录" --jpeg
~~~

额外生成一套锁屏动态壁纸档（默认通用 1080×1920 / 60fps / HEVC；可指定机型与刷新率）：

~~~powershell
.\.venv\Scripts\python.exe -m livephoto convert "输入.mp4" --output "成品目录" --lock-screen-wallpaper
.\.venv\Scripts\python.exe -m livephoto convert "输入.mp4" --output "成品目录" --lock-screen-wallpaper --wallpaper-device iphone-16-pro --wallpaper-fps 120
.\.venv\Scripts\python.exe -m livephoto wallpaper-devices
~~~

一次转换多个视频：

~~~powershell
.\.venv\Scripts\python.exe -m livephoto convert "输入1.mp4" "输入2.mp4" --output "成品目录"
~~~

## 测试与构建

~~~powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -q
.\build_windows.ps1
~~~

构建结果位于 dist/视频转Live图。完整开发、验证和发布流程见 [开发指南](docs/DEVELOPMENT.md)。

## 项目架构

~~~text
livephoto/
├── core/       跨平台封装、FFmpeg 转码、探测与输出流水线
├── ui/         PySide6 图形界面与后台任务
├── cli.py      命令行入口
└── app.py      桌面程序入口

scripts/        校验、截图与测试视频工具
tests/          单元、流水线和 UI 测试
docs/           架构、兼容性与开发文档
~~~

架构和数据流详见 [架构说明](docs/ARCHITECTURE.md)。

## 学习资料

如果你只掌握少量 Python 基础，可以阅读 [项目源码详解与 Git/GitHub 初学者教程](docs/PROJECT_CODE_AND_GIT_GUIDE.md)。该报告按一次转换的调用链逐个解释源码、测试、打包和 CI，并系统介绍 Git 日常命令、分支、撤销、发布与本项目练习。

## 已知限制

- Apple Live Photo 是否被识别，也取决于导入工具是否保留配对关系和元数据。
- iOS 锁屏动态壁纸要求主照片位于片段中间三分之一，且前后有足够动态；工具会在封面贴近片段边缘时给出警告。
- 锁屏壁纸档目前只在 **iPhone 14 / iOS 27 + 通用档 1080×1920@60fps** 上做过真机验证；其它机型分辨率与 120fps 档只通过文件结构、模拟器 PhotoKit 与 ffmpeg 解码验证（120fps 样张 `141858` / `141911` 已生成，待 ProMotion 机型确认），若锁屏无法开启动态效果，请先用通用档 + 60fps 重新生成确认。
- macOS 系统不支持把实况照片作为动态壁纸播放，只能作为静态图使用。
- 程序不负责把文件直接写入手机相册。

## 作者与许可

原作者：**杨振**；macOS 适配、iOS 生态扩展与界面重做：cavan。

本项目基于 [yangzhen-23/video-to-live-photo](https://github.com/yangzhen-23/video-to-live-photo) 修改而来，采用 [Apache License 2.0](LICENSE)。允许使用、修改和商用，但再分发时必须遵守许可证并保留适用的版权、许可和 [NOTICE](NOTICE) 署名信息。

第三方组件及其许可见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。欢迎阅读 [贡献指南](CONTRIBUTING.md) 后提交改进。
