# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""界面主题：浅色 macOS 风格单窗口（左侧预览 / 时间轴，右侧设置栏）。

配色与设计稿对齐：
- 画布 ``#F5F5F7``、侧栏 ``#F1F1F4``、信息条/拖放区 ``#EEEBF6``；
- 主色紫 ``#8442F1``（按钮自上而下 ``#8D4EF3 → #7A35EE``）；
- 封面标记用暖黄 ``#F5C84B``。
自定义绘制的控件（开关、按钮、时间轴等）直接引用这里的常量，
QSS 只负责文本、输入框、滚动条与系统弹窗。
"""
from __future__ import annotations

# ── 设计 token ─────────────────────────────────────────────
WINDOW_BG = "#F5F5F7"
SIDEBAR_BG = "#F1F1F4"
CARD_BG = "#ECECEF"
CARD_BORDER = "#E2E2E7"
WELL_BG = "#E7E7EC"
WELL_BORDER = "#DDDDE3"
SOFT_BG = "#EEEBF6"  # 信息条、拖放区底色
SOFT_BORDER = "#B79BE8"  # 拖放区虚线
SOFT_BORDER_SOLID = "#DCD4F3"
TRACK_BG = "#E9E9ED"
DIVIDER = "#E2E2E7"
HEADER_BORDER = "#DDDDE2"

PRIMARY = "#8442F1"
PRIMARY_TOP = "#8D4EF3"
PRIMARY_BOTTOM = "#7A35EE"
PRIMARY_HOVER_TOP = "#985CF7"
PRIMARY_HOVER_BOTTOM = "#8442F4"
PRIMARY_PRESSED_TOP = "#7B3DE6"
PRIMARY_PRESSED_BOTTOM = "#6B2CD8"
PRIMARY_SOFT = "#F1E9FD"
PRIMARY_SOFT_BORDER = "#D3C0F5"

TEXT = "#1D1D1F"
TEXT_SECONDARY = "#55565C"
TEXT_MUTED = "#8A8A91"
TEXT_FAINT = "#A6A6AD"

YELLOW = "#F5C84B"
YELLOW_BADGE_TEXT = "#3C2B00"
YELLOW_SOFT = "#FDF2CE"

GREEN = "#2E9E5B"
GREEN_SOFT = "#E3F5E8"

DANGER = "#C8433C"

BODY_FONT_PX = 13

APP_STYLE = f"""
* {{
    outline: none;
}}
QMainWindow, QWidget#shell {{
    background: transparent;
}}
QFrame#windowSurface {{
    background: {WINDOW_BG};
    border: 1px solid #CFD0D6;
    border-radius: 14px;
}}
QWidget {{
    color: {TEXT};
    font-size: {BODY_FONT_PX}px;
}}
QWidget#mainColumn, QWidget#importPage, QWidget#editorPage, QStackedWidget#pages {{
    background: transparent;
}}
QFrame#appHeader {{
    background: transparent;
    border: none;
    border-bottom: 1px solid {HEADER_BORDER};
}}
QLabel#appTitle {{
    color: {TEXT};
    font-size: 19px;
    font-weight: 600;
}}
QPushButton#headerIcon {{
    background: transparent;
    border: none;
    border-radius: 8px;
}}
QPushButton#headerIcon:hover {{
    background: #E7E7EC;
}}
QPushButton#headerIcon:pressed {{
    background: #DDDDE4;
}}
QPushButton#headerIcon:checked {{
    background: #E2DDF3;
}}

/* 拖放区 */
QFrame#dropArea {{
    background: transparent;
    border: none;
}}
QLabel#dropTitle {{
    color: {TEXT};
    font-size: 27px;
    font-weight: 600;
}}
QLabel#dropSubtitle {{
    color: {TEXT_MUTED};
    font-size: 14px;
}}
QLabel#dropError {{
    color: {DANGER};
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#dropButton {{
    background: #FFFFFF;
    border: 1px solid #CBB9EF;
    border-radius: 11px;
    min-height: 42px;
    padding: 0 22px;
    color: {PRIMARY};
    font-size: 14px;
    font-weight: 600;
}}
QPushButton#dropButton:hover {{
    background: #F8F4FF;
    border-color: {SOFT_BORDER};
}}
QPushButton#dropButton:pressed {{
    background: #EFE7FD;
}}
QPushButton#dropButton:disabled {{
    color: {TEXT_FAINT};
    border-color: #E2E2E7;
    background: #F1F1F4;
}}

/* 顶部信息条 */
QFrame#infoBar {{
    background: {SOFT_BG};
    border: 1px solid {SOFT_BORDER_SOLID};
    border-radius: 12px;
}}
QLabel#infoFile {{
    color: {TEXT};
    font-size: 14px;
    font-weight: 600;
}}
QLabel#infoMeta {{
    color: #6F6F77;
    font-size: 13px;
}}
QPushButton#stagePlayButton {{
    background: transparent;
    border: none;
    border-radius: 15px;
}}
QPushButton#stagePlayButton:hover {{
    background: rgba(255, 255, 255, 0.16);
}}
QPushButton#stagePlayButton:pressed {{
    background: rgba(255, 255, 255, 0.24);
}}
QLabel#stageTime {{
    color: #F3F3F5;
    font-size: 12px;
    font-weight: 500;
}}
QLabel#inlineOptionLabel {{
    color: {TEXT};
    font-size: 14px;
}}
QLabel#sectionSubTitle {{
    color: {TEXT};
    font-size: 13px;
    font-weight: 600;
}}
QPushButton#ghostButton {{
    background: #FFFFFF;
    border: 1px solid #D9D5EA;
    border-radius: 9px;
    min-height: 30px;
    padding: 0 12px;
    color: #6A3BD0;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#ghostButton:hover {{
    background: #F8F4FF;
    border-color: {SOFT_BORDER};
}}
QPushButton#ghostButton:pressed {{
    background: #EFE7FD;
}}
QPushButton#ghostButton:disabled {{
    color: {TEXT_FAINT};
    border-color: #E3E0EF;
    background: #F4F2FA;
}}

/* 片段条 */
QPushButton#segmentChip {{
    border: 1px solid #E2E2E7;
    border-radius: 9px;
    min-height: 30px;
    padding: 0 12px;
    background: #F6F6F8;
    color: #55565C;
    font-size: 12.5px;
    font-weight: 500;
}}
QPushButton#segmentChip:hover {{
    background: #EFEFF3;
    border-color: #CFCFD8;
}}
QPushButton#segmentChip:checked {{
    background: #F1EAFC;
    border: 1px solid {PRIMARY};
    color: #6A3BD0;
    font-weight: 600;
}}
QPushButton#segmentChip:disabled {{
    color: {TEXT_FAINT};
    background: #F1F1F4;
    border-color: #E4E4E9;
}}
QPushButton#addSegmentButton {{
    background: #F1F1F4;
    border: 1px dashed #C9C9D2;
    border-radius: 9px;
    min-height: 30px;
    padding: 0 12px;
    color: #6F6F77;
    font-size: 12.5px;
    font-weight: 500;
}}
QPushButton#addSegmentButton:hover {{
    border-color: {PRIMARY};
    color: #6A3BD0;
    background: #F3EEFD;
}}
QPushButton#addSegmentButton:disabled {{
    color: {TEXT_FAINT};
    border-color: #DEDEE4;
    background: #F4F4F6;
}}
QPushButton#iconGhost {{
    background: transparent;
    border: none;
    border-radius: 8px;
}}
QPushButton#iconGhost:hover {{
    background: #E4E4E9;
}}
QPushButton#iconGhost:disabled {{
    background: transparent;
}}
QFrame#scopeGroup {{
    background: {TRACK_BG};
    border-radius: 9px;
}}
QPushButton#scopeButton {{
    background: transparent;
    border: none;
    border-radius: 7px;
    min-height: 24px;
    padding: 0 9px;
    color: #85858D;
    font-size: 11px;
    font-weight: 500;
}}
QPushButton#scopeButton:checked {{
    background: #FFFFFF;
    color: {TEXT};
    font-weight: 600;
}}
QPushButton#scopeButton:disabled {{
    color: {TEXT_FAINT};
}}
QFrame#footerBar {{
    background: transparent;
    border: none;
    border-top: 1px solid {HEADER_BORDER};
}}

/* 侧栏 */
QFrame#sidebar {{
    background: {SIDEBAR_BG};
    border: none;
    border-left: 1px solid {HEADER_BORDER};
}}
QFrame#divider {{
    background: {DIVIDER};
    border: none;
    max-height: 1px;
    min-height: 1px;
}}
QFrame#segTrack {{
    background: #E4E4E9;
    border: 1px solid transparent;
    border-radius: 10px;
}}
QPushButton#segTab {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    min-height: 30px;
    color: #5B5B62;
    font-size: 13px;
    font-weight: 500;
}}
QPushButton#segTab:hover {{
    color: {TEXT};
}}
QPushButton#segTab:checked {{
    background: #FFFFFF;
    border: 1px solid #DBDBE1;
    color: {TEXT};
    font-weight: 600;
}}
QLabel#sectionTitle {{
    color: {TEXT};
    font-size: 13px;
    font-weight: 600;
}}
QLabel#fieldSubLabel {{
    color: #86868D;
    font-size: 11px;
    font-weight: 500;
}}
QFrame#fieldWell {{
    background: {WELL_BG};
    border: 1px solid {WELL_BORDER};
    border-radius: 10px;
}}
QFrame#fieldWell[disabled="true"] {{
    background: #ECECEF;
    border-color: #E3E3E8;
}}
QFrame#fieldWell QDoubleSpinBox, QFrame#fieldWell QSpinBox {{
    background: transparent;
    border: none;
    padding: 0;
    margin: 0;
    color: {TEXT};
    font-size: 15px;
    font-weight: 600;
    selection-background-color: {PRIMARY};
    selection-color: #FFFFFF;
}}
QFrame#fieldWell QDoubleSpinBox:disabled {{
    color: {TEXT_FAINT};
}}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QSpinBox::up-button, QSpinBox::down-button {{
    width: 0px;
    height: 0px;
    border: none;
}}
QComboBox {{
    background: transparent;
    border: none;
    padding: 0 22px 0 0;
    color: {TEXT};
    font-size: 14px;
    font-weight: 500;
    min-height: 24px;
}}
QComboBox:hover {{
    color: #6A3BD0;
}}
/* 附加输出里的机型 / 刷新率并排放在一行，字号小一号才放得下完整机型名 */
QComboBox#wallpaperDeviceCombo, QComboBox#wallpaperFpsCombo {{
    font-size: 12px;
    padding: 0 18px 0 0;
}}
QComboBox:disabled {{
    color: {TEXT_FAINT};
}}
QComboBox::drop-down {{
    border: none;
    width: 0px;
}}
QComboBox::down-arrow {{
    image: none;
    width: 0px;
    height: 0px;
}}
QComboBox QAbstractItemView {{
    background: #FFFFFF;
    border: 1px solid #D9D9DF;
    border-radius: 8px;
    padding: 4px;
    outline: none;
    selection-background-color: {PRIMARY_SOFT};
    selection-color: {TEXT};
}}
QComboBox QAbstractItemView::item {{
    min-height: 26px;
    padding: 2px 8px;
    color: #2B2B30;
    border-radius: 5px;
}}
QFrame#optionCard {{
    background: {CARD_BG};
    border: 1px solid {CARD_BORDER};
    border-radius: 14px;
}}
QLabel#optionTitle {{
    color: {TEXT};
    font-size: 14px;
    font-weight: 600;
}}
QLabel#optionHint {{
    color: #85858D;
    font-size: 12px;
}}
QLabel#mutedHint {{
    color: #86868D;
    font-size: 11.5px;
}}
QLabel#mutedHint[warning="true"] {{
    color: {DANGER};
}}
QLabel#mutedHint[active="true"] {{
    color: #6A3BD0;
}}
QLabel#optionHint[warning="true"] {{
    color: #B45309;
}}
QLabel#emptyHint {{
    color: #9A9AA2;
    font-size: 13px;
    font-weight: 400;
}}
QLabel#emptyChoice {{
    color: #55565C;
    font-size: 13px;
    font-weight: 500;
}}
QFrame#formatRow {{
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
}}
QFrame#formatRow[hovered="true"] {{
    background: #ECECF0;
}}
QFrame#formatRow[selected="true"] {{
    background: #F0E8FF;
    border: 1px solid #C3A9EE;
}}
QFrame#formatRow[selected="true"][hovered="true"] {{
    background: #ECE0FF;
    border-color: #B08BEF;
}}
QLabel#formatMark {{
    background: {PRIMARY};
    border-radius: 9px;
}}
QFrame#saveZone {{
    background: transparent;
    border: none;
}}
QLineEdit#outputPath {{
    background: transparent;
    border: none;
    padding: 0;
    color: #3A3A40;
    font-size: 13px;
}}
QLineEdit#outputPath:disabled {{
    color: {TEXT_FAINT};
}}
QPushButton#smallButton {{
    background: #FFFFFF;
    border: 1px solid #D8D8DE;
    border-radius: 8px;
    min-height: 28px;
    padding: 0 10px;
    color: #3A3A40;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#smallButton:hover {{
    background: #F7F3FE;
    border-color: #C8B6F2;
    color: #6A3BD0;
}}
QPushButton#smallButton:pressed {{
    background: #EEE5FC;
}}
QPushButton#smallButton:disabled {{
    color: {TEXT_FAINT};
    background: #ECECEF;
    border-color: #E2E2E7;
}}
QPushButton#linkButton {{
    background: transparent;
    border: none;
    color: #6A3BD0;
    font-size: 11px;
    font-weight: 500;
    padding: 0 2px;
    min-height: 18px;
}}
QPushButton#linkButton:hover {{
    color: #5326B8;
}}
QPushButton#linkButton:disabled {{
    color: {TEXT_FAINT};
}}
QFrame#logPopoverCard {{
    background: #FFFFFF;
    border: 1px solid #E2E2E8;
    border-radius: 14px;
}}
QLabel#logPopoverTitle {{
    color: {TEXT};
    font-size: 13px;
    font-weight: 700;
}}
QPushButton#popoverLink {{
    background: transparent;
    border: none;
    border-radius: 6px;
    padding: 2px 6px;
    color: #7A45DC;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#popoverLink:hover {{
    background: #F1E9FD;
}}
QLabel#statusLabel {{
    color: #2B2B30;
    font-size: 12px;
    font-weight: 600;
}}
QProgressBar {{
    background: #D8D8DE;
    border: none;
    border-radius: 3px;
    max-height: 6px;
    min-height: 6px;
    text-align: center;
    color: transparent;
}}
QProgressBar::chunk {{
    background: {PRIMARY};
    border-radius: 3px;
}}
QTextEdit#logEdit {{
    background: transparent;
    border: none;
    color: #5E5E66;
    font-size: 12px;
    padding: 0;
    selection-background-color: #DCCDF8;
    selection-color: #1D1D1F;
}}
QPushButton#cancelButton {{
    background: #FFFFFF;
    border: 1px solid #E0C7C4;
    border-radius: 9px;
    min-height: 30px;
    padding: 0 12px;
    color: #B23A33;
    font-size: 12px;
    font-weight: 600;
}}
QPushButton#cancelButton:hover {{
    background: #FDF3F2;
    border-color: #D6A5A0;
}}
QPushButton#cancelButton:disabled {{
    color: {TEXT_FAINT};
    border-color: #E2E2E7;
    background: #F2F2F4;
}}
QPushButton#openFolderButton {{
    background: #FFFFFF;
    border: 1px solid #D8D8DE;
    border-radius: 9px;
    min-height: 30px;
    padding: 0 12px;
    color: #3A3A40;
    font-size: 12px;
    font-weight: 500;
}}
QPushButton#openFolderButton:hover {{
    background: #F7F3FE;
    border-color: #C8B6F2;
    color: #6A3BD0;
}}
QPushButton#openFolderButton:disabled {{
    color: {TEXT_FAINT};
    background: #ECECEF;
    border-color: #E2E2E7;
}}

/* 滚动条 */
QScrollArea {{
    background: transparent;
    border: none;
}}
QScrollArea > QWidget > QWidget#sideContent {{
    background: transparent;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    background: transparent;
    width: 4px;
    margin: 2px 0 2px 0;
}}
QScrollBar::handle:vertical {{
    background: #CBCBD3;
    border-radius: 3px;
    min-height: 28px;
}}
QScrollBar::handle:vertical:hover {{
    background: #B4B4BE;
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
    background: transparent;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
}}
QScrollBar::handle:horizontal {{
    background: #C9C9D1;
    border-radius: 3px;
    min-width: 28px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
    background: transparent;
}}

/* 弹窗与预览对话框 */
QDialog {{
    background: #F6F6F8;
}}
QLabel#dialogTitle {{
    color: {TEXT};
    font-size: 16px;
    font-weight: 600;
}}
QLabel#previewFrame {{
    background: #E9E9EE;
    border: 1px solid {CARD_BORDER};
    border-radius: 12px;
    color: {TEXT_MUTED};
}}
QPushButton#primaryButton {{
    min-height: 38px;
    padding: 0 18px;
    border: none;
    border-radius: 10px;
    color: #FFFFFF;
    font-size: 13px;
    font-weight: 600;
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {PRIMARY_TOP}, stop:1 {PRIMARY_BOTTOM});
}}
QPushButton#primaryButton:hover {{
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {PRIMARY_HOVER_TOP}, stop:1 {PRIMARY_HOVER_BOTTOM});
}}
QPushButton#primaryButton:pressed {{
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {PRIMARY_PRESSED_TOP}, stop:1 {PRIMARY_PRESSED_BOTTOM});
}}
QDialog QPushButton {{
    min-height: 34px;
    padding: 0 14px;
    background: #FFFFFF;
    border: 1px solid #D6D6DC;
    border-radius: 9px;
    color: #2B2B30;
    font-size: 13px;
}}
QDialog QPushButton:hover {{
    background: #F7F3FE;
    border-color: #C8B6F2;
}}
QDialog QPushButton#primaryButton {{
    background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1,
        stop:0 {PRIMARY_TOP}, stop:1 {PRIMARY_BOTTOM});
    border: none;
    color: #FFFFFF;
    font-weight: 600;
}}

QToolTip {{
    background: #2B2B30;
    color: #FFFFFF;
    border: none;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
}}

/* 系统弹窗保持高对比度（强制深色调色板下仍可读） */
QMessageBox {{ background: #f4f7fb; }}
QMessageBox QLabel {{ color: #17233c; background: transparent; }}
QMessageBox QLabel#qt_msgbox_label {{ min-width: 0px; }}
QMessageBox QLabel#qt_msgboxex_icon_label {{ min-width: 0px; }}
QMessageBox QPushButton {{
    min-width: 76px; background: #ffffff; color: #17233c;
    border: 1px solid #9db2ce;
}}
QMessageBox QPushButton:hover {{ background: #edf5ff; border-color: #1769e0; }}
QMessageBox QPushButton:pressed {{ background: #dcecff; }}
QMessageBox QPushButton:focus {{ border: 2px solid #1769e0; }}
"""