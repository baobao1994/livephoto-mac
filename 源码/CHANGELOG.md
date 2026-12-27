# 更新日志

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 的结构。

## 未发布

### 新增

- **界面视觉重做（2026-12-27）**：按三张 macOS 风格设计稿重做 PySide6 界面，功能与 CLI 行为不变。
  - 无边框圆角窗口 + 顶栏：红黄绿交通灯、应用徽标、绿色「本机处理 · 不上传」隐私徽标，以及日志、侧栏两个图标按钮；
    标题栏可拖动，双击最大化，四周保留拖拽缩放热区。
  - 导入页：虚线圆角拖放区（插画 + 「选择文件」按钮）与 01/02/03 大图标步骤条。
  - 编辑页：信息条（文件名 · 时长 · 分辨率 · 帧率 · 声音，右侧「更换视频」）、圆角深色视频舞台与底部渐变控制条、
    片段芯片 + 「仅片段 / 整段视频」切换、时间尺（片段区间、起点→封面、播放头与黄色「封面」标记）、
    三帧胶片条（两端手柄可拖动改区间、缩略图可点击跳转）、底部三步流程条。
  - 右侧 312px 侧栏分「基础设置 / 附加输出」两页：基础设置含画质、画面比例、声音开关、输出格式（HEIC / JPEG + MOV）、
    封面选择（封面时刻、当前画面、恢复推荐、自定义图片）与时长剪辑；附加输出含 iPhone 锁屏动态壁纸（机型 / 刷新率）、
    长曝光照片、Mac「照片」选项与生成后预览卡片；默认高度不出现滚动条，最小窗口由 4px 细滚动条承担。
  - 新增可折叠状态/日志面板与「取消」「打开成品文件夹」按钮，转换时自动展开。
  - 新增 `livephoto/ui/widgets.py`、`icons.py`、`trim_timeline.py`；重写 `main_window.py`、`player.py`、`frame_preview.py` 与 `theme.py`。
  - `scripts/capture_ui.py` 支持 `--state editor|extras` 截图，`docs/assets` 重新生成 `application.png` 并新增 `application-editor.png`、`application-extras.png`。
  - `tests/test_ui.py` 按新结构重写并新增控件与交互回归用例（全量 284 项通过）。

### 修复

- **空态精简与左上角图标更新（2026-12-27）**：
  - **未导入视频时不展开右侧设置栏**：空态隐藏右侧 312px 设置栏与顶栏「日志 / 侧栏」两个按钮，只保留全宽拖放区、步骤条和右上角隐私徽标；导入视频后侧栏默认展开、两个按钮出现；回到空态（清空、读取失败）自动收起并把侧栏开关复位。
  - **重新设计左上角应用图标**：替换为新的紫色渐变圆角方块应用图标（白色实况圆环 + 播放三角 + 星芒），存为 `livephoto/ui/assets/brand_icon.png`（256×256 透明 PNG）；`BrandBadge` 改用该位图并保留矢量兜底，窗口 / Dock 图标同步使用；`pyproject.toml` 与 `livephoto.spec` 补充资源打包配置。
  - `docs/assets/application*.png` 三张截图同步更新；补齐空态显隐与图标资源回归测试（全量 293 项通过）。

- **界面交互再调整（2026-12-27）**：
  - **短视频默认片段与新增片段不再总是整段播到最后**：默认片段时长改为 `min(3 秒, 视频时长 − 0.5 秒)`（最短 1 秒），2.9 秒示例视频默认 0~2.4 秒；新增片段时若后面放不下最短 1 秒片段，回到开头取默认时长而不是整段视频（5.04 秒视频第二段接续 3.0~5.04，第三段从头再来 3 秒）。
  - **去掉顶栏「基础设置」图标按钮**：顶栏只留「日志 / 侧栏」两个图标按钮，移除 `_focus_basic_tab`、`SegmentedTabs.flash()` 与对应样式。
  - **强化「输出格式」选中态**：选中行改为浅紫底 `#F0E8FF` + 紫色描边 `#C3A9EE` + 紫色图标与加粗紫色文字，右侧新增紫色圆形对勾（`FormatOptionRow.mark_label`）；未选中行增加悬停底色反馈。
  - `docs/assets/application*.png` 三张截图同步更新；补齐短视频默认时长与输出格式选中态回归测试（全量 292 项通过）。

- **界面重做后的交互与图标修复（2026-12-27）**：针对第一版重做反馈的 6 个问题逐项修复：
  - **图标按设计稿重绘**：`icons.py` 全部 24 栅格重画（sliders、message、sidebar、crop、speaker/volume、live、image、swap、film、file/upload 等），`BrandBadge` 与 `DropIllustration` 按设计稿重画；顶栏、信息条、片段芯片、格式行等处图标同步调大一号。
  - **「仅片段 / 整段视频」切换生效**：`TimelineSlider` 新增 `scope_mode`，整段模式下不画片段亮带与封面刻度；切换时位置与进度条同步（片段 → 片段起点、整段 → 00:00），状态文案提示当前播放范围。
  - **时间尺可拖动调整且与进度对齐**：`TrimRuler` 重写为可交互时间尺，两端胶囊手柄可改片段起止、「封面」徽标可改封面时刻（近居中自动吸附推荐位）；时间尺与胶片条共用同一每秒像素刻度，拖动胶片条手柄不再与时间尺错位；时间尺左右内缩与播放器进度条轨道对齐（`_INSET=24` = 舞台边距 16 + 滑块 inset 8），去掉时间尺上的播放头，片段区间与进度条亮带不再对不上。
  - **多片段切换可点选**：修复保存当前片段时用旧索引重建芯片、导致刚点的芯片又弹回旧片段的问题；点芯片后片段列表、数值框与芯片选中态保持同步。
  - **移除顶栏「基础设置」按钮**：设置栏顶部已有「基础设置 / 附加输出」分段切换，去掉重复入口，顶栏只保留「日志 / 侧栏」两个图标按钮。
  - **「日志」改为顶栏按钮下的浮层**：新增 `LogPopover`（标题「处理日志」、清空/收起、状态、进度条与可滚动日志区），锚定在顶栏日志按钮下方靠右并收敛在屏幕内，点外部或移动窗口自动收起；不再挤占侧栏空间。
  - **「附加输出」配置核对与整理**：修正锁屏壁纸提示为「取片段开头 1 秒；主照片取 0.50 秒处」（与 `transcode.py` 实际输出一致）；「导入后自动打开 Mac『照片』」文案与 tooltip 对齐；机型与刷新率并排一行（刷新率下拉只显示 60 / 120，为机型全名留出宽度，机型名补 12px 字号并验证 26 档全名不截断）；「生成后先预览封面」从输出卡片拆出，单独归入「生成流程」分组；紧凑化间距后 1180×740 默认窗口展开壁纸选项仍无侧栏滚动条。
  - `docs/assets/application*.png` 三张截图同步更新；`tests/test_ui.py` 新增芯片点选、时间尺手柄/封面拖拽、播放范围切换、日志浮层、附加输出文案与宽度回归用例。

- **修复拖入视频后界面崩溃（2026-12-27）**：PySide6 6.12 下将 `worker.deleteLater` / `thread.deleteLater`
  直接连到工作线程发出的 `finished` 信号时，探测、缩略图与播放器首帧等多个后台线程同时结束，
  会在工作线程收尾阶段销毁 Shiboken 包装对象并触发 SIGSEGV。新增 `dispose_worker_thread`
  统一回到 GUI 线程再 `deleteLater`，覆盖主窗口后台任务与播放器播放/抽帧会话，并补充真实视频导入链路回归测试。
- **锁屏动态壁纸真机配方（2026-12-25）**：对照开源 goLive 附带的真机实拍 Live Photo（`base.mov`）逐字节校正壁纸档，
  并在 **iPhone 14 / iOS 27** 真机确认可正常开启锁屏动态效果（`livephoto-check` 7 项全过、模拟器 PhotoKit 通过）：
  - `live-photo-info` 轨的 `keys` 描述改用真机 523 字节完整版本（含 `dtyp`、`qsetu` 校准 plist、`dims`、`ctps`），
    新增 `livephoto/core/camera_template.py`（数据来自 goLive，Apache-2.0，已登记到 `THIRD_PARTY_NOTICES.md`）；
  - 主照片轨样本从 105 字节改为真机 **89 字节**（去掉多余的宽高记录）；
  - 视频轨写入真机同款 `edts/elst`（裁掉开头 3 帧、显示 1 秒），60fps 的 stts 改为 `59×10 + 1×40`、mdhd 630；
    120fps 按同一规律推为 `119×5 + 1×20`、mdhd 615、elst `(600, 15)`（120fps 未做真机验证）；
  - 壁纸视频改为 **10-bit HEVC Main 10（yuv420p10le）、x265 CRF 0、BT.709**；封面取媒体第 33 帧（显示时间 0.5s）；
  - 成品目录自动为壁纸档生成 `*_锁屏壁纸.pvt` 配对目录，`manifest.json` 增加 `pvt_packages`；
  - `scripts/verify_bundle.py` 增加 Main 10 / BT.709 / 真机 keys 描述校验。
  - 120fps 按同一规律生成两套验证样张：通用 1080×1920（`IMG_7686_Live图_20261225_141858`）与 iPhone 16 Pro 1206×2622
    （`IMG_7686_Live图_20261225_141911`），均过 `verify_bundle`、`livephoto-check` 与模拟器 PhotoKit，待 ProMotion 真机确认。
  - ⚠️ 12-24 记录里的旧配方（`(59, 10)+(1, 30)`、mdhd 620、无 edts、8-bit、105 字节样本）及按旧配方生成的成品已清理，
    仅作历史记录；真机请用 12-25 配方生成的成品。
- **锁屏动态壁纸按机型与刷新率生成（2026-12-24 晚，配方已被 12-25 真机配方取代）**：新增 `core/wallpaper_devices.py`，内置 26 档机型

- **只做 Apple 实况照片，移除全部 Android 支持。**
  Android Motion Photo、vivo/iQOO OriginOS 动态照片与 Windows 通用媒体档位已全部删除。
  这三套格式与 Apple 的配对机制完全不同，同时维护多套会让每一套都做不精——
  现在可以把 Apple 这一套做到原生级别。
  - 删除 `core/android.py`、`core/vivo.py`；
  - 删除命令行的 `--target` 参数与界面上的设备选择卡片；
  - `repair` 子命令改为修复**配对标识不一致**（静图与视频来自不同来源时，
    相册里只会显示静态图），而不是修复 Android 的 XMP 视频长度；
  - `extract` 子命令改为处理 Apple 的配对资源（静图与视频是两个独立文件）。
- 静图格式从"按设备选择"改为"格式选择"：HEIC（默认）或 JPEG。

### 新增

- 静图默认改用 **HEIC**（iPhone 相机原生格式，同画质体积约为 JPEG 的三分之一）。
  需要兼容 Windows 看图软件时改选 JPEG 或加 `--jpeg`。
- **锁屏动态壁纸档**：可额外生成一套 1080×1920 / 60fps / HEVC(hvc1) 的产物，
  带 iOS 判定锁屏壁纸所需的两条 mebx 元数据轨
  （`live-photo-info` 与 `still-image-time` + `still-image-transform`）。
  主照片固定在片段正中。命令行 `--lock-screen-wallpaper`，界面勾选对应选项。
  用 macOS 系统自带的 `sips` 编码，不引入任何第三方依赖，也不需要放宽 Pillow 的版本约束。
  两种格式都会写入完整的 Apple MakerNote，配对行为完全一致。
  界面勾选"HEIC（推荐）"，命令行 `--heic`。
- MOV 补齐 **7 个 Apple 元数据键**：`live-photo.auto`、`live-photo.vitality-score`、
  `live-photo.vitality-scoring-version`、`make`、`model`、`software`、`creationdate`。
  此前只有 `content.identifier` 和 `still-image-time`，成品在字节层面不像 iPhone 原生产物，
  部分第三方解析器与「设为壁纸」路径会因此降级处理。已实测补齐后不破坏配对
  （Apple `PHLivePhoto` 校验与 iOS 模拟器判定均通过）。
- MOV 的 `creationdate` 采用**本地墙钟时间 + UTC 偏移**格式（如 `2023-01-13T09:05:43+0800`），
  与真机文件一致；此前 MOV 侧完全没有拍摄时间。
- **主照片位置检查**：iOS 判定锁屏动态壁纸时要求主照片前后都有足够动态，
  主照片贴在片段首尾会触发「动态效果不可用」。转换后检查主照片位置，
  贴近片段边缘（25%~75% 之外）时给出警告。
- 可选生成**长曝光照片**：把整段视频用 `tmix` 累积成一张光影叠加的照片。
  命令行 `--long-exposure`，界面勾选"额外生成一张长曝光照片"。
- 可选**生成后先预览**：转换完成先显示封面，确认后再发布成品，也可以放弃或重做。
  界面勾选"生成后先预览效果"。成品在确认前留在临时目录，不会留下半成品。
- 命令行支持**一次转换多个视频**，每个视频各自生成独立成品目录；
  `--json` 在多文件时输出数组。
- 三个命令行子命令，用来处理**已有**的实况照片：
  `extract`（取出静图、视频或每一帧）、`repair`（修复配对标识不一致）、
  `copy-meta`（在两张图片之间搬运 EXIF / XMP）。
- 生成 `.pvt` 配对资产包（Apple 自己的配对资产格式）。
  把整个文件夹传到 iPhone，iOS 会自动组装成一张实况照片；这是给没有 macOS 的用户准备的第二条路。
- 画面比例可选：保持原比例，或裁成 9:16 / 1:1 / 16:9 / 3:4。
  静图与动态部分共用同一条滤镜链，尺寸必然一致，且不放大原始素材。
- 可以用本地图片当封面，按与视频相同的画幅居中裁切后使用。
- 片段时长上限从 5 秒放宽到 15 秒，并新增单片段成品 80 MiB 上限与输出目录空间预检。
- 支持硬件解码加速（macOS 上自动使用 VideoToolbox，Windows 上依次尝试 D3D11VA / QSV / CUDA），
  硬件解码失败时自动回退软件解码。可用 `LIVEPHOTO_HWACCEL=off` 强制关闭。
- 新增 `scripts/verify_ios_livephoto.py`：在 iOS 模拟器上用 PhotoKit 真实创建一次资产，
  再读回系统的 `mediaSubtypes` 判定成品是否被识别为实况照片，并附带一个应当被拒绝的对照组。
- macOS 上转换完成后自动把配对资源作为一张实况照片写入系统"照片"资料库；
  使用 PhotoKit add-only 权限，不启动 Photos.app；首次需系统授权一次。
  CLI 可用 `--no-import-photos` 关闭，GUI 提供默认勾选的复选框。
- 自动导入成功后默认打开 Mac「照片」；CLI 可用 `--no-open-photos` 关闭，GUI 提供对应复选框。
- 封面保留源视频的拍摄时间与 GPS：拍摄时间按本机时区换算后写入 EXIF 的 `DateTime` /
  `DateTimeOriginal` / `DateTimeDigitized`，坐标写入 GPS IFD，导入相册后日期和位置不再错位。
- macOS 上转换完成后自动用 Apple 的 `PHLivePhoto` 解析器校验配对是否被系统识别，
  结果写入 `manifest.json` 的 `verification.ios_system_check`；该校验不碰照片资料库、
  不会弹授权框，未通过只记警告不阻断交付。

- **锁屏动态壁纸按机型与刷新率生成（2026-12-24 晚）**：新增 `core/wallpaper_devices.py`，内置 26 档机型
  （通用档 + iPhone 13~18 全系 / Air / 17e / 16e / SE 3），ProMotion 机型推荐 120fps、其余 60fps；
  壁纸配方参数化支持 60fps（`(59, 10) + (1, 30)`、mdhd 620、mvhd/tkhd 630）与 120fps
  （`(119, 5) + (1, 15)`、mdhd 610、mvhd/tkhd 615、`live-photo-info` 120 样本、仍保持主照片 0.5s 居中）。
  命令行新增 `--wallpaper-device`、`--wallpaper-fps` 与 `wallpaper-devices` 子命令；
  manifest 的 `options` 记录 `wallpaper_width` / `wallpaper_height` / `wallpaper_fps`。
- **界面内视频播放器（2026-12-24 晚）**：`ui/player.py` 用 ffmpeg MJPEG 管道实现不依赖 QtMultimedia 的播放器，
  支持播放/暂停、点击或拖动全自绘时间轴跳转、在「当前片段 / 整段视频」间切换、把当前帧「设为封面」；
  导入的视频与片段列表里的每个片段都能播放，添加/切换片段自动从片段起点开始。
- **封面可选择（2026-12-24 晚）**：默认推荐封面固定为片段正中；改开始/时长时推荐封面自动跟随，
  可点「恢复推荐封面」、在播放器里选帧或改用本地图片；封面提示行会标明推荐位置与 25%~75% 安全区。

### 界面

- 重新设计桌面图形界面：深色品牌头部、左侧渐进式编辑区、右侧常驻导出摘要与主按钮；
  首次启动只显示导入视频，选定后展开剪辑设置；拖放区支持点击选择，格式卡片支持整块点击，
  界面在最小窗口和宽屏下保持排版稳定。
- 移除设备选择卡片，改为静图格式选择（JPEG / HEIC）。
- **界面视觉重做（2026-12-24）**：浅色画布 + 白色大圆角卡片（细描边 + 投影），自绘品牌标，
  右侧汇总栏换成自绘的深色渐变面板；时间、画质、画面比例收进统一的「数值槽」，
  滑杆右侧显示当前时间读数；默认窗口 1280×880、最小 1040×700。
- **时间点帧预览**：调整片段开始 / 时长 / 封面时刻、画面比例或自定义封面时，
  编辑区实时显示「起点 / 封面 / 结束」三帧缩略图（按目标画幅居中裁切，结束帧提前 0.1 秒取样），
  ffmpeg 抽帧走后台线程并带 170 ms 防抖，过期结果自动丢弃。
- **附加输出卡片**：锁屏动态壁纸与长曝光从一行复选框改为两张独立可选卡片
  （整卡可点、选中态高亮）；修复窄窗口下「额外生成一套锁屏动态壁纸档」被右侧裁切看不到的问题。
- 「生成后先预览」的成品确认弹窗同步换用新配色并放大预览区。

- **图形界面第二轮重排（2026-12-24 晚）**：窗口改为 1340×900、最小 1040×700，左侧四张编号 StepCard
  （01 导入 / 02 剪辑 / 03 附加输出 / 04 画质与格式），选中视频后的拖放区收为 68px 紧凑文件栏；
  右侧汇总栏中段放入透明滚动区、底部按钮固定，解决 1040×700 时汇总行叠字；
  03 附加输出展开机型分组下拉与刷新率下拉，机型项带分辨率/推荐帧率提示，超过推荐帧率时给出黄色警示。
- 关键帧预览条的三帧缩略图改为可点击跳转播放器位置；旧的时间/封面滑杆换成三个数值槽。
- 播放器按钮、时间轴等子控件样式集中覆盖，避免全局 QSS 导致播放按钮方角、时间轴发亮。

### 修复

- 封面改用 HEIC 时，帧对齐的判定阈值需要放宽——HEIC 的有损压缩让相邻帧的差异
  被抹平，实测 JPEG 下封面与定格帧的像素差是 0.224，HEIC 是 0.507。
- HEIC 编码必须用 `sips` 的 `formatOptions best`：默认质量的 HEIC 在 1080×1920 上
  比 JPEG 还大，best 才是真正的高质量 HEIC。
- **iPhone 传递方式的说明此前是错的**：成品里的 JPG 和 MOV 是一对配对资源，
  用聊天软件、网盘或访达直接隔空投送这两个文件不会配对，iPhone 只会得到一张静态照片加一个普通视频。
  现在成品说明与兼容性文档写明了三条可行路径（macOS 从「照片」里传整张实况照片、
  传整个 `.pvt` 文件夹、交给能识别配对的第三方工具），并明确标注不要用普通文件传输。
- 成品校验器不再把本身无音轨的视频误判为"缺少 AAC 音频"。
- 封面位于片段末尾且片段结束于源视频结尾时，自动取最后一帧，避免转码失败。
- 非方形像素（SAR≠1）素材统一输出方形像素，保证封面 JPG 与视频显示比例一致。
- 输出目录不可用或权限不足时返回可读中文错误，而不是原始 `Errno`。
- 进度回调不再重复上报同一阶段的同一个百分比。
- 修正 `livephoto.__version__` 仍停留在 0.2.0 的问题。
- 自定义封面在"保持原比例"下会输出外部图片的原始尺寸，与视频尺寸不一致导致 iOS 拉伸变形。
  现在静图与动态部分锁定到同一尺寸。

- `python -m livephoto wallpaper-devices` 此前不在 `__main__.py` 的 CLI 子命令清单里，会被当成无参数启动图形界面；
  现已加入清单并补测试。
- 播放器抽帧/探测线程改为可取消（`FramePreviewWorker.cancel` + `stop_worker_thread`），
  关窗时先终止 ffmpeg 再收尾 QThread，避免运行中的 QThread 被销毁导致崩溃。
- 修复自定义封面在没有图片时被禁用导致无法选图的问题；busy 时统一禁用播放器与机型/刷新率控件。

### 修复（2026-12-24 模拟器全矩阵自测）

- **锁屏壁纸档 MOV 头部三处偏移修正**（`apple_wallpaper.py`）：
  tkhd 的时长原本写到了 `track_ID` 字段（导致视频轨 `track_ID=630`、tkhd duration 停在 1000）；
  旧 `edts/elst` 没被删掉（残留 1000 ticks，在新时间基下折合 1.67s，与 mvhd 630 / mdhd 620 矛盾）；
  `max_id` 读错偏移导致新增元数据轨从 1 起编号（只修时长会与视频轨撞号）。
  现在轨号 1/2/3、tkhd 时长 630/630/301、视频轨无 edts、`next_track_ID=4`，并补了结构断言测试。
- **非原画幅改为真正的居中裁切**（`transcode.py`）：滤镜补上
  `force_original_aspect_ratio=increase`，此前 `scale=w:h` 会把画面直接压扁/拉长；
  自定义封面与锁屏壁纸档共用同一滤镜，一并修正。补了像素级端到端断言。
- **`repair` / `copy-meta` 支持 HEIC 静图**：HEIC 的配对标识在字节层原地替换（不重新编码、
  不改其他 EXIF）；HEIC 缺 MakerNote 时走 sips 重编码兜底；`copy-meta` 可读 HEIC 来源、
  可写 HEIC 目标；所有失败都转成中文 `ToolError`，不再抛 `PIL.UnidentifiedImageError` 堆栈。
  已知限制：写 HEIC 目标要经 sips 往返，sips 会丢弃 Exif 子 IFD（含 Apple MakerNote），
  所以不要用 `copy-meta` 给实况照片的 HEIC 改元数据（会破坏配对）；HEIC 目标的 XMP 也不支持写入。
- **`write_heic_still` 回退路径接线**：sips 失败回退写出 JPEG 后，pipeline 改用实际路径，
  manifest `still_format`、说明文件、`.pvt`、壁纸档都跟着走 `.jpg`（此前仍指向不存在的 `.heic`）。
- **H.264 level 按分辨率自动选择**：1080p 仍是 4.1，4K（3840×2160）升到 5.1，
  不再对 4K 硬写不合规的 4.1。
- **验证链路补齐**：`verify_ios_livephoto.py` 支持一次验证主配对 + 锁屏壁纸档（`--pair`）、
  未启动的 `--device` 自动 `simctl boot`、名称精确匹配优先（不再先命中 "iPhone 18 Pro Max"）、
  验证器只编译一次；`verify_bundle.py` 新增壁纸档校验（独立 UUID、1080×1920、HEVC hvc1、
  60 帧、主照片 0.5s 居中、无音轨、完整解码）；`_verify_outputs` 也校验壁纸配对；
  manifest `options` 补记 `aspect / heic / lock_screen_wallpaper / long_exposure / cover_image`。
- 文档：`使用说明.md` 更正"默认给 JPEG"为默认 HEIC，自验代码改用 `inspect_live_still`；
  `CHANGELOG.md` 去除重复段落；CI 增加 `macos-latest` 任务覆盖 sips/HEIC 等 macOS 专属路径。
- 自动化测试 235 → 249 项，全绿。
- 修复后复测（iPhone 18 Pro 模拟器 / iOS 27.2）：8 组产物 10 对配对（主配对 + 3 套壁纸档）
  全部被 PhotoKit 认成实况照片、对照组均被 `PHPhotosErrorDomain 3302` 拒绝；
  9:16 首帧与居中裁切期望图平均差 1.39（修复前 58.9）、4K 源 level=51、壁纸档轨号 1/2/3、
  tkhd 630/630/301、无视频轨 edts、`next_track_ID=4`；HEIC `repair` 原地改 UUID（体积不变）
  后在模拟器同样通过。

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
- 新增打开 Mac「照片」、跳过打开及 GUI 复选框联动的测试。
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
