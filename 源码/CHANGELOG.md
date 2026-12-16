# 更新日志

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 的结构。

## 未发布

### 新增

- macOS 上选择 iPhone 目标时，除把 JPG + MOV 导出到目标文件夹外，还会默认把同名 JPG + MOV 作为一张 Live Photo 写入系统“照片”资料库；使用 PhotoKit add-only 权限，不启动 Photos.app；首次需系统授权一次。CLI 可用 `--no-import-photos` 关闭，GUI 提供默认勾选的复选框。

### 修复

- 成品校验器不再把本身无音轨的视频误判为“缺少 AAC 音频”。
- 封面位于片段末尾且片段结束于源视频结尾时，自动取最后一帧，避免转码失败。
- 非方形像素（SAR≠1）素材统一输出方形像素，保证封面 JPG 与视频显示比例一致。
- 输出目录不可用或权限不足时返回可读中文错误，而不是原始 `Errno`。
- 进度回调不再重复上报同一阶段的同一个百分比。
- 修正 `livephoto.__version__` 仍停留在 0.2.0 的问题。

### 改进

- 成品校验器增加封面时刻、vivo 帧序号、文件角色重复和 manifest 路径穿越检查；命令行校验失败时输出中文错误而不是堆栈。
- 成品校验器增加完整解码检查，截断或损坏的视频会被拒绝。
- 测试与 UI 截图工具支持 macOS 字体和平台相关二进制名，macOS 上可跑完整测试。
- FFmpeg/FFprobe 优先使用系统自带（含 Homebrew 常见路径），系统缺少时才回退 imageio-ffmpeg。
- GUI 字体增加 macOS/Linux 中文字体回退。
- 启动脚本优先使用已安装依赖的系统 Python，CLI 与 GUI 分别按各自依赖判断；始终从 `源码/` 加载，避免旧安装副本。
- PySide6 依赖改为实际安装的 `PySide6-Essentials`，消除 `pip check` 的虚假缺失；PyInstaller 兼容 `PySide6/Qt/plugins` 新路径。

### 测试

- 新增真实 FFmpeg 端到端测试：四平台输出、静音/有声、1 秒和 5 秒边界、片段末尾封面、非方形像素、篡改文件与错误封面参数。
- 新增 macOS PhotoKit 导入组件的调用、授权失败、非法配对和 CLI/GUI 自动导入测试。
- 修复 JPEG MakerNote 位置与类型，使 Apple PhotoKit 能识别 Live Photo；成品校验器新增 Apple PHLivePhoto 校验。

## 0.3.0 - 2026-07-18

### 新增

- 可按需选择 iPhone/iPad、标准 Android、vivo/iQOO 和 Windows 输出目标。
- 支持为同一视频添加多个片段，每个片段生成一套独立 Live 图成品。
- 开始、时长和封面时间改为 `MM:SS.cc` / `HH:MM:SS.cc` 六十进制显示。
- CLI、manifest 与成品校验器支持选择性设备输出。

### 改进

- 片段列表明确显示每段开始、结束和封面时刻。
- 完成弹窗采用紧凑布局，并改善 Windows 深色主题下的文字对比度。
- 改善片段列表和设备复选框在普通、悬停与选中状态下的可读性。
- 更新 README 界面截图、兼容性说明、架构文档和初学者教程。

## 0.2.0 - 2026-07-18

### 新增

- vivo/iQOO OriginOS 同名 JPG+MP4 动态照片配对。
- 基于 iQOO Neo8 Pro 原生样本的 vivo JPEG 尾部和 MP4 UUID 元数据。
- 标准 Android 与 vivo/iQOO 两套 Android 输出同时保留。
- 独立 bundle 校验中的 vivo 配对检查。

### 改进

- 更新平台传输说明和 Windows 发布包。
- 增加 Apache-2.0、NOTICE、GitHub 文档与 CI。

## 0.1.1 - 2026-07-18

### 修复

- 修复选择视频后界面一直停留在“正在读取视频信息”的后台 worker 生命周期问题。

## 0.1.0 - 2026-07-18

### 新增

- PySide6 中文桌面界面和 CLI。
- Apple Live Photo、Android Motion Photo 1.0 与 Windows JPEG/MP4 输出。
- 本地 FFmpeg 转码、输出清单、SHA-256 和独立验证脚本。
