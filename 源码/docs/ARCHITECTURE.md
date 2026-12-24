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
- apple_wallpaper.py：锁屏动态壁纸档——两条 mebx 元数据轨、105 字节的主照片样本与 MOV 组装。
- toolbox.py：处理**已有**实况照片的工具——提取、修复配对关系、搬运元数据。
- jpeg.py、iso_bmff.py：底层 JPEG 分段与 ISO-BMFF atom 工具。

### livephoto/ui

- main_window.py：窗口布局、静图格式选择、多片段列表、输入校验和用户交互。
- frame_preview.py：起点 / 封面 / 结束三帧缩略图——后台线程用 ffmpeg 抽帧，自绘圆角卡片按预览条宽度自适应显示。
- preview.py：转换完成后的成品确认弹窗（保存 / 放弃 / 重新生成）。
- time_spinbox.py：在 `MM:SS.cc` 与内部浮点秒之间格式化和解析。
- worker.py：探测与 `BatchConversionWorker` 多片段后台任务，避免阻塞界面。
- theme.py：界面样式（浅色画布 + 白色卡片 + 靛蓝主色，含系统弹窗高对比规则）。

### scripts

- verify_bundle.py：独立读取成品，不依赖写入结果判断成功。
- verify_ios_livephoto.py：在 iOS 模拟器上用 PhotoKit 真建资产并读回系统判定。
- av_metadata_probe.swift：用 AVFoundation 读回 MOV 的元数据键。
- heic_property_probe.swift：用 ImageIO 读 HEIC 的属性与 MakerNote。
- make_sample_video.py：生成无隐私的 H.264/AAC 测试视频。
- capture_ui.py：生成 README 使用的初始界面截图。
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

- 视频固定 **1080×1920 / 60fps / HEVC(hvc1)**，且**必须关掉 B 帧**——配方的时间戳表假设帧严格递增，有 B 帧时解码顺序会乱；
- 固定 **60 帧（1 秒）**，因为配方里的 stts 是按 60 帧写死的；
- 视频轨时间基改成 **600**，时长 620 ticks，容器时长 630 ticks；
- 追加**两条 mebx 元数据轨**：`live-photo-info`（60 个 144 字节样本）与主照片轨（`still-image-time` + `still-image-transform`，105 字节样本）；
- 主照片固定在**片段正中**（第 30 帧 / 0.5 秒）——iOS 判定壁纸动画时要求主照片前后都有足够动态。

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
