# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""界面样式表（Qt Style Sheets）。

配色是一套浅色画布 + 白色卡片 + 靛蓝主色的「苹果工作台」风格：
- 画布 #F4F6FB 带极轻的上下渐变，卡片纯白、22px 圆角、细描边 + 投影；
- 主色是靛蓝渐变（#5B6CFF → #7A5CFF），只在主按钮、选中态、强调文字上出现；
- 右侧汇总栏是自绘的深色「极光」面板（SidePanel 自己画渐变与光晕，
  这里只管它的子控件配色）。
"""
APP_STYLE = r"""
QMainWindow { background: #F3F5FA; }
QWidget#root {
    color: #0F1B30;
    background: qlineargradient(x1:0, y1:0, x2:0.35, y2:1,
        stop:0 #F8F9FD, stop:0.55 #F4F6FB, stop:1 #EDF0F8);
}
QWidget {
    color: #22314C;
    font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei UI",
                 "Heiti SC", "Noto Sans CJK SC", "Segoe UI";
    font-size: 14px;
}
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QWidget#scrollContent { background: transparent; }

/* ── 顶部品牌区 ─────────────────────────────────────────── */
QFrame#headerBar { background: transparent; border: none; }
QLabel#appTitle {
    color: #0D1830; font-size: 25px; font-weight: 800; letter-spacing: 0.5px;
}
QLabel#subtitle { color: #7E8CA4; font-size: 13px; }
QLabel#privacyPill {
    color: #3A4A66; background: #FFFFFF; border: 1px solid #E2E7F2;
    border-radius: 17px; padding: 8px 16px; font-size: 12px; font-weight: 600;
}

/* ── 步骤卡片 ───────────────────────────────────────────── */
QFrame#card { background: #FFFFFF; border: 1px solid #E7EAF3; border-radius: 22px; }
QLabel#cardTitle { font-size: 16px; font-weight: 700; color: #0F1B30; }
QLabel#cardHint { color: #8491A8; font-size: 12px; }
QLabel#stepBadge {
    min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px;
    border-radius: 10px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #EEF0FF, stop:1 #E7E6FF);
    color: #4C5BEA; font-size: 12px; font-weight: 800;
}
QLabel#fieldLabel { color: #52627D; font-size: 12px; font-weight: 600; }
QLabel#mutedHint { color: #8B97AC; font-size: 12px; }
QLabel#optionTitle { color: #465772; font-size: 12px; font-weight: 700; }

/* ── 落地页三步提示条 ───────────────────────────────────── */
QFrame#welcomeStrip {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #EEF1FF, stop:1 #F2EDFF);
    border: 1px solid #DFE3FF; border-radius: 18px;
}
QLabel#welcomeNum { color: #5566F0; font-size: 11px; font-weight: 800; }
QLabel#welcomeTitle { color: #16233D; font-size: 13px; font-weight: 700; }
QLabel#welcomeHint { color: #7786A0; font-size: 11px; }

/* ── 拖放区 ─────────────────────────────────────────────── */
QFrame#dropArea {
    border: 1.5px dashed #C3CCDD; border-radius: 18px; background: #FAFBFE;
}
QFrame#dropArea:hover { border-color: #5B6CFF; background: #F4F6FF; }
QFrame#dropArea[hasFile="true"] {
    border-style: solid; border-color: #BFC9FF; background: #F3F5FF;
}
QLabel#dropIcon {
    background: #EAEDFF; border: 1px solid #D6DCFF; border-radius: 23px;
    color: #4C5BEA; font-size: 21px; font-weight: 600;
}
QLabel#dropText { color: #16233D; font-size: 15px; font-weight: 700; }
QLabel#dropSubtext { color: #8A96AB; font-size: 12px; }

/* ── 输入控件 ───────────────────────────────────────────── */
QLineEdit, QDoubleSpinBox, QComboBox, QTextEdit {
    background: #F6F8FC; border: 1px solid #DCE2EE; border-radius: 12px;
    padding: 8px 11px; color: #1D2C47; selection-background-color: #5B6CFF;
    selection-color: #FFFFFF;
}
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus {
    border: 1px solid #5B6CFF; background: #FFFFFF;
}
QLineEdit:disabled, QDoubleSpinBox:disabled, QComboBox:disabled, QTextEdit:disabled {
    color: #7D8CA2; background: #EFF2F8; border-color: #DDE4EF;
}
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
    width: 0px; height: 0px; border: none; background: transparent;
}
QComboBox::drop-down { border: none; background: transparent; width: 22px; }
QComboBox QAbstractItemView {
    background: #FFFFFF; border: 1px solid #DCE2EE; padding: 4px;
    selection-background-color: #EEF0FF; selection-color: #16233D;
    outline: none;
}

/* 「数值槽」：标签在上、大号数字/下拉在下的浅色圆角块 */
QFrame#fieldWell { background: #F6F8FC; border: 1px solid #E6EAF4; border-radius: 14px; }
QFrame#fieldWell QLabel#fieldLabel { color: #7B88A0; font-size: 11px; font-weight: 600; }
QFrame#fieldWell QDoubleSpinBox {
    background: transparent; border: none; padding: 0px;
    font-size: 20px; font-weight: 700; color: #101C33;
    selection-background-color: #5B6CFF; selection-color: #FFFFFF;
}
QFrame#fieldWell QComboBox {
    background: transparent; border: none; padding: 1px 0px;
    font-size: 14px; font-weight: 600; color: #1B2A45;
}
QFrame#fieldWell QComboBox:disabled { color: #93A0B4; }
QFrame#fieldWell QCheckBox { font-size: 13px; font-weight: 600; color: #1B2A45; }

/* ── 画面预览（起点 / 封面 / 结束）──────────────────────── */
QFrame#previewStrip {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #F7F8FE, stop:1 #F2F4FB);
    border: 1px solid #E5E9F4; border-radius: 16px;
}
QLabel#previewTitle { color: #16233D; font-size: 13px; font-weight: 700; }
QLabel#previewHint { color: #8B97AC; font-size: 11px; }
QLabel#thumbCaption { color: #4F607C; font-size: 12px; font-weight: 600; }
QLabel#thumbCaption[accent="true"] { color: #4C5BEA; font-weight: 700; }

/* ── 按钮 ───────────────────────────────────────────────── */
QPushButton {
    min-height: 36px; border-radius: 12px; padding: 0 16px;
    border: 1px solid #DAE0EC; background: #FFFFFF; color: #27395A;
    font-weight: 600;
}
QPushButton:hover { background: #F5F7FF; border-color: #B6C3F4; }
QPushButton:pressed { background: #EAEEFF; }
QPushButton:disabled { color: #9AA8BC; background: #F1F4F9; border-color: #E3E9F2; }
QPushButton#smallButton { min-height: 30px; padding: 0 12px; font-size: 12px; border-radius: 9px; }
QPushButton#primaryButton {
    min-height: 50px; border: none; border-radius: 15px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6070FF, stop:1 #7F5BFF);
    color: #FFFFFF; font-size: 15px; font-weight: 700; letter-spacing: 0.5px;
}
QPushButton#primaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6E7DFF, stop:1 #8C6BFF);
}
QPushButton#primaryButton:pressed { background: #4E5DEB; }
QPushButton#primaryButton:disabled { background: #E5E9F4; color: #9AA8BC; }
QPushButton#cancelButton { color: #C9483F; border-color: #EED3CF; }
QPushButton#cancelButton:hover { background: #FFF5F4; border-color: #E2A9A2; }

QDialog { background: #F7F8FC; }
QLabel#dialogTitle { color: #0F1B30; font-size: 17px; font-weight: 700; }
QLabel#previewFrame {
    background: #F1F3FA; border: 1px solid #E2E7F2; border-radius: 16px;
    color: #8B97AC; padding: 10px;
}

/* ── 进度条 / 滑杆 ──────────────────────────────────────── */
QProgressBar {
    min-height: 6px; max-height: 6px; border: none; border-radius: 3px;
    background: #E6EBF5; text-align: center; color: transparent;
}
QProgressBar::chunk {
    border-radius: 3px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2ED5BF, stop:1 #5B6CFF);
}
QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: #DCE3F0; }
QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #5B6CFF, stop:1 #8A6BFF);
    border-radius: 2px;
}
QSlider::handle:horizontal {
    width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
    background: #FFFFFF; border: 2px solid #5B6CFF;
}
QSlider::handle:horizontal:hover { background: #EEF0FF; }

/* ── 提示条 ─────────────────────────────────────────────── */
QLabel#infoPill {
    color: #3E5478; background: #F2F5FC; border: 1px solid #E2E8F5;
    border-radius: 10px; padding: 8px 12px; font-size: 12px;
}

/* ── 格式 / 附加输出卡片 ────────────────────────────────── */
QLabel#targetHint { color: #8491A8; font-size: 11px; padding-left: 0px; }
QLabel#targetIcon {
    min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px;
    border-radius: 17px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #E9ECFF, stop:1 #DDE2FF);
    color: #4657E8; font-size: 14px; font-weight: 800;
}
QFrame#targetTile {
    background: #FAFBFE; border: 1px solid #E4E9F3; border-radius: 16px;
}
QFrame#targetTile:hover { background: #F4F6FF; border-color: #BDC9F8; }
QFrame#targetTile[selected="true"] {
    background: #F1F3FF; border: 1.5px solid #5B6CFF;
}
QFrame#targetTile QCheckBox { font-size: 13px; font-weight: 700; }
QFrame#optionTile {
    background: #FAFBFE; border: 1px solid #E4E9F3; border-radius: 14px;
}
QFrame#optionTile:hover { background: #F4F6FF; border-color: #BDC9F8; }
QFrame#optionTile[selected="true"] {
    background: #F1F3FF; border: 1.5px solid #5B6CFF;
}
QFrame#optionTile QCheckBox { font-size: 13px; font-weight: 700; }
QFrame#macOptions {
    background: #F8FAFE; border: 1px solid #E5EBF6; border-radius: 14px;
}

/* ── 片段列表 ───────────────────────────────────────────── */
QListWidget#segmentList {
    background: #F8FAFD; color: #24344F; border: 1px solid #E2E8F3;
    border-radius: 14px; outline: none; padding: 5px;
}
QListWidget#segmentList::item {
    min-height: 30px; padding: 4px 10px; color: #24344F; border-radius: 10px;
}
QListWidget#segmentList::item:hover { background: #EEF2FF; color: #13223B; }
QListWidget#segmentList::item:selected { background: #E2E7FF; color: #0F1B30; }

QCheckBox { spacing: 8px; color: #24344F; }
QCheckBox:disabled { color: #8E9BB0; }
QCheckBox::indicator:unchecked {
    width: 16px; height: 16px; border: 1px solid #A9B6C9;
    border-radius: 5px; background: #FBFCFE;
}
QCheckBox::indicator:unchecked:hover {
    border: 2px solid #5B6CFF; background: #EEF0FF;
}

/* ── 右侧深色汇总栏（背景由 SidePanel.paintEvent 自绘）───── */
QFrame#sidePanel { background: transparent; border: none; }
QFrame#sidePanel QLabel { color: #DCE6F6; }
QLabel#liveBadge {
    min-width: 52px; max-width: 52px; min-height: 24px; max-height: 24px;
    border-radius: 12px; background: #3A2E16; border: 1px solid #7A5B22;
    color: #FFD27A; font-size: 11px; font-weight: 800; letter-spacing: 1px;
}
QLabel#sideTitle { color: #FFFFFF; font-size: 22px; font-weight: 800; }
QLabel#sideHint { color: #90A3C0; font-size: 12px; }
QLabel#summaryKey { color: #8496B2; font-size: 11px; font-weight: 600; }
QLabel#summaryValue { color: #E8EFFB; font-size: 12px; font-weight: 600; }
QLabel#fieldLabelDark { color: #8DA0BC; font-size: 12px; font-weight: 600; }
QFrame#sideDivider { background: #38547F; min-height: 1px; max-height: 1px; border: none; }
QFrame#sidePanel QLineEdit {
    background: #0B1628; border: 1px solid #293D5C; border-radius: 12px;
    color: #E4ECF8; padding: 9px 11px;
}
QFrame#sidePanel QLineEdit:focus { border-color: #6C7BFF; background: #0D1930; }
QFrame#sidePanel QLineEdit:disabled { background: #101C31; border-color: #223350; color: #65768E; }
QFrame#sidePanel QPushButton {
    min-height: 36px; background: #16253E; border: 1px solid #2A3F61;
    color: #D2DFF2; border-radius: 12px;
}
QFrame#sidePanel QPushButton:hover { background: #1E3150; border-color: #47648F; }
QFrame#sidePanel QPushButton:disabled { background: #12203A; border-color: #1F3050; color: #5F7290; }
QFrame#sidePanel QPushButton#primaryButton {
    min-height: 52px; border: none; border-radius: 15px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6070FF, stop:1 #8A5CFF);
    color: #FFFFFF; font-size: 15px; font-weight: 700; letter-spacing: 0.5px;
}
QFrame#sidePanel QPushButton#primaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6F7EFF, stop:1 #976CFF);
}
QFrame#sidePanel QPushButton#primaryButton:pressed { background: #4C5BEA; }
QFrame#sidePanel QPushButton#primaryButton:disabled { background: #1B2B44; color: #5F7290; }
QFrame#sidePanel QPushButton#cancelButton { color: #FF9E96; border-color: #5A363D; }
QFrame#sidePanel QPushButton#cancelButton:disabled { color: #6B555A; border-color: #3E2F37; }
QFrame#sidePanel QProgressBar {
    min-height: 6px; max-height: 6px; border: none; border-radius: 3px;
    background: #1D2E48; text-align: center; color: transparent;
}
QFrame#sidePanel QProgressBar::chunk {
    border-radius: 3px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #2ED5BF, stop:1 #56A4FF);
}
QFrame#sidePanel QTextEdit {
    background: #0A1425; border: 1px solid #1F3250; border-radius: 12px;
    color: #93A8C6; padding: 8px; font-size: 11px;
}
QLabel#statusLabel { color: #EDF3FC; font-weight: 700; font-size: 13px; }

/* ── 滚动条 / 提示气泡 ──────────────────────────────────── */
QScrollBar:vertical { background: transparent; width: 8px; margin: 6px 0; }
QScrollBar::handle:vertical { background: #C5D0E2; min-height: 32px; border-radius: 4px; }
QScrollBar::handle:vertical:hover { background: #A9BCD4; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip {
    background: #101C31; color: #F2F6FF; border: 1px solid #2B3F60;
    border-radius: 6px; padding: 6px 8px; font-size: 12px;
}

/* ── 系统弹窗（必须保持高对比，深浅系统主题下都能读）────── */
QMessageBox { background: #f4f7fb; }
QMessageBox QLabel { color: #17233c; background: transparent; }
QMessageBox QLabel#qt_msgbox_label { min-width: 0px; }
QMessageBox QLabel#qt_msgboxex_icon_label { min-width: 0px; }
QMessageBox QPushButton {
    min-width: 76px; background: #ffffff; color: #17233c;
    border: 1px solid #9db2ce;
}
QMessageBox QPushButton:hover { background: #edf5ff; border-color: #1769e0; }
QMessageBox QPushButton:pressed { background: #dcecff; }
QMessageBox QPushButton:focus { border: 2px solid #1769e0; }
"""