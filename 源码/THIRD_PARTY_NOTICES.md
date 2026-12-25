# Third-party notices

This application uses the following open-source components:

- FFmpeg, obtained through `imageio-ffmpeg`. FFmpeg is licensed under LGPL 2.1+ or GPL 2+ depending on build configuration. Source and license information: <https://ffmpeg.org/legal.html> and <https://ffmpeg.org/download.html>.
- Qt for Python / PySide6, licensed under LGPLv3/GPLv3/commercial terms. See <https://www.qt.io/licensing/open-source-lgpl-obligations>.
- Pillow, licensed under the HPND License. See <https://python-pillow.github.io/>.
- imageio-ffmpeg, licensed under BSD-2-Clause. See <https://github.com/imageio/imageio-ffmpeg>.
- goLive (<https://github.com/code-path/goLive>), licensed under Apache License 2.0. `livephoto/core/camera_template.py` embeds the 523-byte `live-photo-info` `keys` atom from its real-device sample `base/base.mov`; copyright belongs to the goLive contributors.

The generated media files do not contain PySide6 or Pillow code. FFmpeg attribution and corresponding-source obligations remain applicable when redistributing the bundled application.
