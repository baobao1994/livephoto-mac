# 项目架构

## 设计目标

项目只做 **Apple 实况照片**。把“视频处理”和“配对封装”分开：FFmpeg 只负责生成 H.264/AAC MP4 和无损封面帧，Python 负责写入 Apple 所需的 MakerNote 与 MOV 元数据轨。

只支持一个平台带来两个直接结果：

- 流水线不需要"按目标分发"的分支，产物路径与角色是固定的；
- 每一处格式细节都能做到 Apple 原生的程度，而不是多套格式里被摊薄的那一套。

UI 和 CLI 共用同一套核心流水线，避免出现“界面版与命令行版行为不一致”。

## 数据流

~~~mermaid
flowchart LR
    UI["PySide6 UI / CLI"] --> Clips["一个或多个片段"]
    Clips --> Batch["BatchConversionWorker"]
    Batch --> Pipeline["每个片段调用一次 Converter"]
    Pipeline --> FFmpeg["FFmpeg transcode"]
    FFmpeg --> Frame["按帧号抽封面（PNG，无损）"]
    FFmpeg --> Mov["H.264/AAC MOV"]
    Frame --> Jpeg["JPEG（MakerNote）"]
    Jpeg --> Heic["可选 HEIC"]
    Mov --> Meta["写入 content identifier / still-image-time / 设备信息"]
    Jpeg & Mov & Heic & Meta --> Pvt[".pvt 配对资产包"]
    Pvt --> Manifest["manifest + SHA-256"]
~~~

## 封面与帧号

转码固定输出 30fps，一次转码产出的片段会被所有平台复用。封面**不再回原视频单独 seek**，
而是从转码后的片段里用 `select=eq(n,N)` 按帧号抽出，输出 PNG 作为无损中间态。

- `models.cover_frame_index` 把用户填的封面时刻换算成唯一帧号 N，并钳制在片段实际存在的最后一帧内。
- 封面图与 Apple `still-image-time` 全部由同一个 N 推导，因此
  "封面画面"与"长按播放时定格的那一帧"必然是同一帧。
- 封面先以 PNG 无损抽出，再编码一次——不让 FFmpeg 直接出 JPEG，避免色度被压两遍。

## 目录职责

### livephoto/core

- models.py：片段、视频信息和按角色组织的输出 bundle；封面帧号换算；主照片位置判定。
- tools.py：发现 FFmpeg/FFprobe，并适配源码和打包环境。
- probe.py：读取时长、尺寸、帧率、旋转、声音轨，以及拍摄时间、机型和坐标。
- transcode.py：生成 FFmpeg 命令并报告进度。
- pipeline.py：生成共用视频与封面，写入配对元数据、校验、写清单并原子发布。
- apple.py：Apple JPEG MakerNote、MOV content identifier、still-image-time 与设备信息键。
- capture.py：拍摄时间与 GPS 的解析、时区换算和 EXIF 写入。
- heic.py：HEIC 静图输出（用 macOS 系统自带的 `sips`，不引入第三方依赖）。
- apple_pvt.py：Apple 配对资产包（`.pvt`）的写出。
- apple_wallpaper.py：锁屏动态壁纸档——按刷新率参数化的时间戳配方、两条 mebx 元数据轨（live-photo-info 使用 camera_template.py 的真机 keys 描述）、89 字节的主照片样本与 MOV 组装。
- wallpaper_devices.py：锁屏壁纸的 26 档机型表（键名、显示名、分辨率、推荐刷新率、取偶说明）与查找/分组辅助。
- toolbox.py：处理**已有**实况照片的工具——提取、修复配对关系、搬运元数据。
- jpeg.py、iso_bmff.py：底层 JPEG 分段与 ISO-BMFF atom 工具。

### livephoto/ui

- main_window.py：macOS 风格无边框主窗口——`WindowShell` 负责透明外边距、圆角裁剪与边缘拖拽缩放（`startSystemResize`）；顶部 `AppHeader`（红黄绿交通灯、`BrandBadge`（绘制 `ui/assets/brand_icon.png` 应用图标）、「本机处理 · 不上传」隐私徽标，以及日志 / 侧栏两个图标按钮；未导入视频时隐藏这两个按钮与右侧设置栏，导入视频后再出现）；导入页（`DropZone` 虚线拖放区 + `StepIconsRow` 三步图标）与编辑页（信息条、`VideoPlayer` 舞台、片段芯片与「仅片段 / 整段视频」切换、`TrimRuler` 时间尺、`FramePreviewStrip` 三帧胶片条、底部 `StepBar`）；右侧 312px 侧栏用 `SegmentedTabs` 分「基础设置 / 附加输出」两页（画质、画面比例、声音开关、输出格式、封面选择、时长剪辑、锁屏动态壁纸、长曝光、Mac「照片」选项；「生成后先预览封面」单独归入底部「生成流程」分组），底部是取消与打开成品文件夹按钮及主按钮。进度与日志改为顶栏「日志」按钮下的 `LogPopover` 浮层（状态、进度条、可清空/收起的日志区），点按钮外部或窗口移动/缩放时自动收起；并处理多片段芯片切换、封面推荐与跟随、壁纸机型/刷新率联动、输入校验和用户交互。默认片段取 3 秒并给视频结尾留 0.5 秒余量（最短 1 秒），短视频的新增片段也不会取满整段。
- widgets.py：自绘基础控件——`TrafficLights`、`BrandBadge`、`PrivacyPill`、`SoftSwitch`、`SoftCheckBox`、`PrimaryButton`（渐变主按钮）、`DropIllustration`、`StepIconsRow`、`StepBar`、`SegmentedTabs`、`SegmentChips`、`FormatOptionRow`（输出格式行，选中为浅紫底 + 紫色描边 + 圆形对勾）、`OptionCard`、`LogPopover`（日志浮层）、`EmptyRangeBar` 等；`ui/assets/brand_icon.png` 为应用图标资源（顶部徽标与窗口 / Dock 图标共用，缺资源时 `BrandBadge` 回退到矢量绘制）。
- icons.py：统一的矢量线框图标绘制（`draw_icon` / `make_icon` / `make_pixmap`），界面图标全部由它生成，不依赖 emoji 或外部图片。
- player.py：不依赖 QtMultimedia 的视频播放器——ffmpeg MJPEG 管道、圆角深色舞台 `VideoStage`、底部渐变控制条（播放按钮、时间、音量/全屏按钮与自绘 `TimelineSlider`）、点击/拖动跳转、当前帧设为封面；「仅片段 / 整段视频」切换会同步 `TimelineSlider.set_scope_mode`（整段模式下不画片段亮带和封面刻度），停掉会话并把位置回到片段起点或 00:00，发 `scopeChanged` 让状态文案同步。
- trim_timeline.py：可交互的剪辑时间尺 `TrimRuler`——刻度、片段区间（浅紫）、起点到封面（深紫）、两端白色胶囊手柄与黄色「封面」徽标（拖近片段正中自动吸附推荐位），无播放头；手柄与胶片条共用同一每秒像素刻度，拖动手柄发 `range_dragged(edge, start, end)` 改片段区间，拖「封面」徽标发 `cover_dragged(cover)` 改封面时刻，点空白处发 `seek_requested` 跳转播放位置；重叠的刻度标签自动省略。
- frame_preview.py：起点 / 封面 / 结束三帧胶片条 `FramePreviewStrip`——可取消的后台抽帧线程，紫色胶片框内三格缩略图，两端手柄可拖动改写片段区间，缩略图可点击跳转；转换完成后也复用来显示成品封面。
- preview.py：转换完成后的成品确认弹窗（保存 / 放弃 / 重新生成）。
- time_spinbox.py：在 `MM:SS.cc` 与内部浮点秒之间格式化和解析。
- worker.py：探测与 `BatchConversionWorker` 多片段后台任务，避免阻塞界面。
- theme.py：界面样式（#F5F5F7 窗口底 + #F1F1F4 侧栏 + 品牌紫 #8848F9 渐变主按钮，含系统弹窗高对比规则）。

### scripts

- verify_bundle.py：独立读取成品，不依赖写入结果判断成功。
- verify_ios_livephoto.py：在 iOS 模拟器上用 PhotoKit 真建资产并读回系统判定。
- av_metadata_probe.swift：用 AVFoundation 读回 MOV 的元数据键。
- heic_property_probe.swift：用 ImageIO 读 HEIC 的属性与 MakerNote。
- make_sample_video.py：生成无隐私的 H.264/AAC 测试视频。
- capture_ui.py：生成 README 使用的界面截图（默认导入空态；`--state editor` / `--state extras` 截编辑态两页，`--dialog` 截系统弹窗）。
- check_markdown_links.py：检查公开文档的相对链接。
- check_repository.py：检查大文件和私有样本是否误入公开树。

## 画幅与自定义封面

`models.aspect_target_size` 把目标画幅换算成输出尺寸，原则是**按覆盖缩放后居中裁切、绝不放大素材**。
`transcode.build_video_filter` 据此生成一条滤镜链，**静图与动态部分共用同一条**——
两者尺寸必须一致，否则 iOS 会把静图拉伸变形。

- 指定画幅时静图和视频尺寸必然相同，`aspect_target_size` 会把结果钳成偶数。
- 用了自定义封面时，封面走 `build_cover_image_command`，复用视频那条滤镜链，
  保证外部图片和动态部分比例一致。
- 封面来源有两种：默认从成片里按帧号抽（保证和定格帧是同一帧），
  用户指定了图片时改用那张图（此时定格帧仍是视频帧，界面会提示这一点）。

## 预览与发布

`ConversionOptions.defer_publish` 为真时，转换结果留在临时目录里不落盘，
`Converter.publish` 才把它原子地移动到最终位置，`Converter.discard` 直接丢弃。
预览模式因此不会产生半成品目录——用户不点"保存"就没有任何残留。

## 锁屏动态壁纸档

iOS 17 起可以把实况照片设为锁屏壁纸，唤醒时自动播一次动画。但系统对这类文件有额外要求，所以这是一个**独立档位**，与普通实况照片并行产出、互不替代。

与普通档位的差别：

- 默认 **通用档 1080×1920 / 60fps**；`wallpaper_devices.py` 提供 26 档机型（iPhone 13~18 全系 / Air / 17e / 16e / SE 3 + 通用），
  按机型输出对应分辨率与推荐刷新率，屏幕逻辑宽为奇数时（如 1179）向上取偶到 1180 并在机型说明里注明；
- 视频为 **10-bit HEVC Main 10（hvc1）、yuv420p10le、BT.709 SDR、x265 CRF 0**，必须关掉 B 帧（时间戳表假设帧严格递增）；
  这是 2026-12-25 在 iPhone 14 / iOS 27 真机实测通过锁屏动态开关的配方（8-bit 录像会被系统判为不可用）；
- 固定 **1 秒视频**，帧数随刷新率变化：60fps = 60 帧、120fps = 120 帧；
- 时间戳配方由 `wallpaper_recipe(fps)` 参数化（逐字节对齐真机实拍 Live Photo）：
  - 60fps：stts `(59, 10) + (1, 40)`、mdhd 630 ticks、mvhd/tkhd 630/630/301、视频轨 `edts/elst [(600, 30)]`、`live-photo-info` 60 样本（delta 1000）；
  - 120fps：stts `(119, 5) + (1, 20)`、mdhd 615 ticks、mvhd/tkhd 615/615/301、`edts/elst [(600, 15)]`、`live-photo-info` 120 样本（delta 500）、samples_per_chunk 60、empty_edit 15、cover_frame 63；
- 视频轨时间基 **600**，追加**两条 mebx 元数据轨**：
  - `live-photo-info`：每帧 144 字节样本；sample description 的 `keys` 必须使用 `camera_template.LIVE_PHOTO_INFO_KEYS_ATOM`（523 字节，含 `dtyp`、`qsetu` 校准 plist、`dims`、`ctps`），缺这段会被 iOS 27 判为「动态效果不可用」；
  - 主照片轨 `still-image-time` + `still-image-transform`：**89 字节**样本（只含时间与单位矩阵，真机没有宽高记录）；tkhd 时长固定 301；
- 主照片固定在**显示时间轴 0.5 秒处（片段正中）**：视频轨开头 3 帧被 edts 裁掉，60fps 取媒体第 33 帧、120fps 取第 63 帧；
- 壁纸档同时自动生成 `*_锁屏壁纸.pvt` 配对目录（与主配对的 `.pvt` 并列）。

> 真机验证：2026-12-25，iPhone 14 / iOS 27，通用档 1080×1920@60fps 的壁纸 `.pvt` 可正常开启锁屏动态开关；
> `livephoto-check` 7 项与 iOS 模拟器 PhotoKit（iOS 27.2）均通过。其它机型分辨率与 120fps 档尚未做真机验证：
> 120fps 样张（通用 1080×1920 与 iPhone 16 Pro 1206×2622）已生成，均通过 `verify_bundle`、`livephoto-check`
> 与模拟器 PhotoKit，ffprobe 输出 120/1、120 帧，待 ProMotion 机型实测（见《真机验证说明》第 4 节）。

`apple_wallpaper.write_wallpaper_mov` 负责 MOV 组装。这个模块内部一律用"内容"（不含 box 头）传递 atom，只有最外层用 `atom(kind, content)` 包回去时才加上头——混用两套偏移语义是这块最容易出错的地方。

## 输出发布

Converter 为每个片段在保存目录建立唯一临时目录。所有封装和校验完成后才使用原子目录替换
发布最终成品；任一步失败都会清理当前临时目录，不留下半组配对文件。多片段批处理中，
已经完整发布的前序片段会保留。

manifest.json 记录：

- 源文件名和转换参数；
- `schema_version: 3`、片段标签、目标（固定为 `apple-live-photo`）与静图格式；
- 配对用的 Apple 资产标识；
- 仅记录实际输出文件的角色、大小和 SHA-256；
- 原视频的基本流信息；
- `verification`：封面帧号、iOS 系统级校验结果（`passed` / `failed` / `skipped`）
  与不阻断交付的警告（如主照片位置不适合做锁屏壁纸）。

## 交付前后的校验

转换完成后会做两层校验：

1. **结构自检**：回读成品文件，确认静图与 MOV 的配对 ID 一致、still-image-time 样本有效、
   静图与视频的显示尺寸相同。不一致直接判定转换失败，不发布成品。
2. **iOS 系统级校验**（仅 macOS）：调用随包的 `PHLivePhoto` 解析器判断这对文件
   是否被 Apple 框架识别。该步骤不触碰照片资料库、不会弹授权框；失败只记录为警告，
   不阻断成品发布，因为部分文件结构正确但需要第三方导入工具才能被识别。

`scripts/verify_bundle.py` 另有一套独立校验：它只读成品目录，不依赖写入时的状态，
用来检查传输后文件是否完整。

## 依赖边界

- PySide6 仅用于桌面 UI。
- Pillow 用于读取和写入 JPEG/EXIF。**不用于 HEIC**——HEIC 走 macOS 系统自带的 `sips`，
  不引入 pillow-heif，因此不需要放宽 Pillow 的版本约束。
- imageio-ffmpeg 提供可随应用携带的 FFmpeg。
- 核心封装器不依赖 UI，可直接被 CLI 和测试调用。
- HEIC 输出依赖 `sips`，仅 macOS 可用；其他平台自动回退 JPEG。

## 安全与隐私

转换不联网、不上传媒体。公开测试不包含真实手机照片或视频；
配对结构使用运行时生成的微型脱敏夹具验证。个人样本只允许保存在被 Git 忽略的 private_samples 目录。
