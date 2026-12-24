# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""界面样式表（Qt Style Sheets）。

视觉语言分三层：
- 浅色画布 + 纯白大圆角卡片（24px）+ 极淡描边和柔和投影，留白优先；
- 主色是靛蓝渐变（#5B6CFF → #8B5CF6），只出现在按钮、选中态与强调文字；
- 播放器与右侧汇总栏是两块自绘深色面板（渐变与光晕由控件 paintEvent 画），
  这里只管它们内部的控件配色。
"""
APP_STYLE = r"""
QMainWindow { background: #F2F4F9; }
QWidget#root {
    color: #101B31;
    background: qlineargradient(x1:0, y1:0, x2:0.3, y2:1,
        stop:0 #F9FAFD, stop:0.5 #F4F6FB, stop:1 #ECF0F7);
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
    color: #0C1730; font-size: 24px; font-weight: 800; letter-spacing: 0.5px;
}
QLabel#subtitle { color: #7C8AA1; font-size: 13px; }
QLabel#privacyPill {
    color: #3B4B67; background: #FFFFFF; border: 1px solid #E4E8F2;
    border-radius: 18px; padding: 9px 18px; font-size: 12px; font-weight: 600;
}

/* ── 步骤卡片 ───────────────────────────────────────────── */
QFrame#card { background: #FFFFFF; border: 1px solid #EAEDF5; border-radius: 24px; }
QLabel#cardTitle { font-size: 17px; font-weight: 700; color: #0E1A30; }
QLabel#cardHint { color: #8591A6; font-size: 12px; }
QLabel#stepBadge {
    min-width: 32px; max-width: 32px; min-height: 32px; max-height: 32px;
    border-radius: 11px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #EEF0FF, stop:1 #EBE6FF);
    color: #4C5BEA; font-size: 12px; font-weight: 800;
}
QFrame#sectionLine { background: #EEF1F7; border: none; min-height: 1px; max-height: 1px; }
QLabel#sectionTitle {
    color: #33435E; font-size: 13px; font-weight: 700; letter-spacing: 0.2px;
}
QLabel#fieldLabel { color: #5B6982; font-size: 12px; font-weight: 600; }
QLabel#mutedHint { color: #8A96AB; font-size: 12px; }
QLabel#optionTitle { color: #44546F; font-size: 12px; font-weight: 700; }
QLabel#coverHint { color: #5B6982; font-size: 12px; }
QLabel#coverHint[warning="true"] { color: #B4690E; font-weight: 600; }
QLabel#wallpaperHint { color: #6C7A92; font-size: 12px; }
QLabel#wallpaperHint[warning="true"] { color: #B4690E; font-weight: 600; }

/* ── 落地页三步提示条 ───────────────────────────────────── */
QFrame#welcomeStrip {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #EEF1FF, stop:1 #F3EEFF);
    border: 1px solid #E1E5FF; border-radius: 20px;
}
QLabel#welcomeNum { color: #5566F0; font-size: 11px; font-weight: 800; }
QLabel#welcomeTitle { color: #16233D; font-size: 13px; font-weight: 700; }
QLabel#welcomeHint { color: #7786A0; font-size: 11px; }

/* ── 拖放区 ─────────────────────────────────────────────── */
QFrame#dropArea {
    border: 1.5px dashed #C6CFDF; border-radius: 20px; background: #FAFBFE;
}
QFrame#dropArea:hover { border-color: #5B6CFF; background: #F5F7FF; }
QFrame#dropArea[hasFile="true"] {
    border-style: solid; border-color: #C3CDFF; background: #F4F6FF;
}
QLabel#dropIcon {
    background: #EAEDFF; border: 1px solid #D8DEFF; border-radius: 23px;
    color: #4C5BEA; font-size: 21px; font-weight: 600;
}
QLabel#dropText { color: #16233D; font-size: 15px; font-weight: 700; }
QLabel#dropSubtext { color: #8A96AB; font-size: 12px; }

/* ── 输入控件 ───────────────────────────────────────────── */
QLineEdit, QDoubleSpinBox, QComboBox, QTextEdit {
    background: #F7F9FC; border: 1px solid #DFE5F0; border-radius: 12px;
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
    background: #FFFFFF; border: 1px solid #DCE2EE; padding: 6px;
    selection-background-color: #EEF0FF; selection-color: #16233D;
    outline: none;
}

/* 「数值槽」：标签在上、大号数字/下拉在下的浅色圆角块 */
QFrame#fieldWell { background: #F7F8FC; border: 1px solid #EDF0F6; border-radius: 16px; }
QFrame#fieldWell[elevated="true"] { background: #FFFFFF; border: 1px solid #E4E9F3; }
QFrame#fieldWell QLabel#fieldLabel { color: #7B88A0; font-size: 11px; font-weight: 600; }
QFrame#fieldWell QDoubleSpinBox {
    background: transparent; border: none; padding: 0px;
    font-size: 21px; font-weight: 700; color: #0F1B32;
    selection-background-color: #5B6CFF; selection-color: #FFFFFF;
}
QFrame#fieldWell QComboBox {
    background: transparent; border: none; padding: 1px 0px;
    font-size: 14px; font-weight: 600; color: #1B2A45;
}
QFrame#fieldWell QComboBox:disabled { color: #93A0B4; }
QFrame#fieldWell QCheckBox { font-size: 13px; font-weight: 600; color: #1B2A45; }

/* ── 播放器（深色面板由 VideoPlayer.paintEvent 自绘）───────── */
QFrame#playerPanel { background: transparent; border: none; }
QWidget#videoStage { background: transparent; }
QLabel#playerTime {
    color: #C8D6ED; font-size: 12px; font-weight: 600; letter-spacing: 0.3px;
}
QPushButton#playButton {
    border: none; border-radius: 20px; padding: 0px;
    background: #FFFFFF; color: #0E1A31; font-size: 14px; font-weight: 700;
}
QPushButton#playButton:hover { background: #E9EDFF; }
QPushButton#playButton:pressed { background: #D8DFFF; }
QPushButton#playButton:disabled { background: #223250; color: #5D7192; }
QFrame#scopeGroup {
    background: rgba(255, 255, 255, 0.08);
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 13px;
}
QPushButton#scopeButton {
    min-height: 28px; border: none; border-radius: 9px; padding: 0 13px;
    background: transparent; color: #93A7C6; font-size: 12px; font-weight: 600;
}
QPushButton#scopeButton:hover { color: #E4EDFB; }
QPushButton#scopeButton:checked { background: #FFFFFF; color: #12203A; font-weight: 700; }
QPushButton#scopeButton:disabled { color: #52658A; }
QPushButton#coverButton {
    min-height: 32px; border: none; border-radius: 11px; padding: 0 15px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6070FF, stop:1 #8A5CFF);
    color: #FFFFFF; font-size: 12px; font-weight: 700;
}
QPushButton#coverButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #7080FF, stop:1 #976CFF);
}
QPushButton#coverButton:pressed { background: #4C5BEA; }
QPushButton#coverButton:disabled { background: #22314D; color: #62779A; }
QFrame#playerPanel QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: rgba(255,255,255,0.16); }
QFrame#playerPanel QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #5B6CFF, stop:1 #9B6BFF);
    border-radius: 2px;
}
QFrame#playerPanel QSlider::handle:horizontal {
    width: 16px; height: 16px; margin: -6px 0; border-radius: 8px;
    background: #FFFFFF; border: 2px solid #8A93FF;
}
QFrame#playerPanel QSlider::handle:horizontal:hover { background: #EEF0FF; }
QFrame#playerPanel QSlider:disabled::sub-page:horizontal { background: rgba(255,255,255,0.25); }
QFrame#playerPanel QSlider:disabled::handle:horizontal { background: #5E7192; border-color: #5E7192; }

/* ── 关键帧预览（起点 / 封面 / 结束）──────────────────────── */
QFrame#previewStrip {
    background: #F8F9FD;
    border: 1px solid #EEF1F7; border-radius: 18px;
}
QLabel#previewTitle { color: #24344F; font-size: 13px; font-weight: 700; }
QLabel#previewHint { color: #8B97AC; font-size: 11px; }
QLabel#thumbCaption { color: #4F607C; font-size: 12px; font-weight: 600; }
QLabel#thumbCaption[accent="true"] { color: #4C5BEA; font-weight: 700; }

/* ── 按钮 ───────────────────────────────────────────────── */
QPushButton {
    min-height: 36px; border-radius: 12px; padding: 0 16px;
    border: 1px solid #DCE2EC; background: #FFFFFF; color: #27395A;
    font-weight: 600;
}
QPushButton:hover { background: #F5F7FF; border-color: #B9C5F5; }
QPushButton:pressed { background: #EAEEFF; }
QPushButton:disabled { color: #9AA8BC; background: #F2F5FA; border-color: #E4E9F2; }
QPushButton#smallButton { min-height: 30px; padding: 0 12px; font-size: 12px; border-radius: 9px; }
QPushButton#quietAccentButton {
    min-height: 30px; padding: 0 13px; font-size: 12px; border-radius: 9px;
    color: #4C5BEA; background: #F3F5FF; border: 1px solid #DADFFF;
}
QPushButton#quietAccentButton:hover { background: #E9EDFF; border-color: #BBC6FF; }
QPushButton#quietAccentButton:disabled { color: #A5B0C6; background: #F4F6FA; border-color: #E6EAF2; }
QPushButton#primaryButton {
    min-height: 52px; border: none; border-radius: 16px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6070FF, stop:1 #8A5CFF);
    color: #FFFFFF; font-size: 15px; font-weight: 700; letter-spacing: 0.5px;
}
QPushButton#primaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6E7DFF, stop:1 #976CFF);
}
QPushButton#primaryButton:pressed { background: #4E5DEB; }
QPushButton#primaryButton:disabled { background: #E6EAF5; color: #9AA8BC; }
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
    color: #3E5478; background: #F3F6FC; border: 1px solid #E4E9F5;
    border-radius: 11px; padding: 9px 13px; font-size: 12px;
}

/* ── 格式 / 附加输出 / 自定义封面 ─────────────────────────── */
QLabel#targetHint { color: #8491A8; font-size: 11px; }
QLabel#targetIcon {
    min-width: 36px; max-width: 36px; min-height: 36px; max-height: 36px;
    border-radius: 18px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #E9ECFF, stop:1 #EDE6FF);
    color: #4657E8; font-size: 14px; font-weight: 800;
}
QFrame#targetTile {
    background: #FAFBFE; border: 1px solid #E6EAF4; border-radius: 18px;
}
QFrame#targetTile:hover { background: #F5F7FF; border-color: #C2CDF9; }
QFrame#targetTile[selected="true"] {
    background: #F2F4FF; border: 1.5px solid #5B6CFF;
}
QFrame#targetTile QCheckBox { font-size: 13px; font-weight: 700; }
QFrame#optionTile {
    background: #FAFBFE; border: 1px solid #E6EAF4; border-radius: 18px;
}
QFrame#optionTile:hover { background: #F5F7FF; border-color: #C2CDF9; }
QFrame#optionTile[selected="true"] {
    background: #F2F4FF; border: 1.5px solid #5B6CFF;
}
QFrame#optionTile QCheckBox { font-size: 13px; font-weight: 700; }
QFrame#macOptions, QFrame#subPanel {
    background: #F8F9FD; border: 1px solid #EEF1F7; border-radius: 18px;
}
QFrame#wallpaperOptions {
    background: #F8F9FD; border: 1px solid #EDF0F6; border-radius: 18px;
    border-left: 3px solid #7C86FF;
}
QLabel#optionSubLabel { color: #7C88A0; font-size: 11px; font-weight: 600; }

/* ── 片段列表 ───────────────────────────────────────────── */
QListWidget#segmentList {
    background: #F8F9FD; color: #24344F; border: 1px solid #EEF1F7;
    border-radius: 16px; outline: none; padding: 6px;
}
QListWidget#segmentList::item {
    min-height: 34px; padding: 5px 12px; color: #24344F; border-radius: 11px;
}
QListWidget#segmentList::item:hover { background: #EEF2FF; color: #13223B; }
QListWidget#segmentList::item:selected { background: #E3E8FF; color: #0F1B30; }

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
    min-width: 54px; max-width: 54px; min-height: 25px; max-height: 25px;
    border-radius: 13px; background: #3A2E16; border: 1px solid #7A5B22;
    color: #FFD27A; font-size: 11px; font-weight: 800; letter-spacing: 1px;
}
QLabel#sideTitle { color: #FFFFFF; font-size: 23px; font-weight: 800; }
QLabel#sideHint { color: #90A3C0; font-size: 12px; }
QLabel#summaryKey { color: #8496B2; font-size: 11px; font-weight: 600; }
QLabel#summaryValue { color: #E8EFFB; font-size: 12px; font-weight: 600; }
QLabel#fieldLabelDark { color: #8DA0BC; font-size: 12px; font-weight: 600; }
QFrame#sideDivider { background: #334A72; min-height: 1px; max-height: 1px; border: none; }
QFrame#sidePanel QLineEdit {
    background: #0B1628; border: 1px solid #293D5C; border-radius: 12px;
    color: #E4ECF8; padding: 9px 11px;
}
QFrame#sidePanel QLineEdit:focus { border-color: #6C7BFF; background: #0D1930; }
QFrame#sidePanel QLineEdit:disabled { background: #101C31; border-color: #223350; color: #65768E; }
QFrame#sidePanel QPushButton {
    min-height: 38px; background: #16253E; border: 1px solid #2A3F61;
    color: #D2DFF2; border-radius: 12px;
}
QFrame#sidePanel QPushButton:hover { background: #1E3150; border-color: #47648F; }
QFrame#sidePanel QPushButton:disabled { background: #12203A; border-color: #1F3050; color: #5F7290; }
QFrame#sidePanel QPushButton#primaryButton {
    min-height: 52px; border: none; border-radius: 16px;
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
    color: #93A8C6; padding: 9px; font-size: 11px;
}
QLabel#statusLabel { color: #EDF3FC; font-weight: 700; font-size: 13px; }
QScrollArea#sideScroll { background: transparent; border: none; }
QWidget#sideContent { background: transparent; }
QScrollArea#sideScroll QScrollBar::handle:vertical { background: #3D5680; }
QScrollArea#sideScroll QScrollBar::handle:vertical:hover { background: #5273A6; }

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

/* ── 播放器子控件最终覆盖（放在通用按钮/滑杆规则之后）────── */
QFrame#playerPanel QSlider { background: transparent; border: none; }
QFrame#playerPanel QSlider::groove:horizontal {
    height: 6px; border-radius: 3px; background: #223657;
}
QFrame#playerPanel QSlider::sub-page:horizontal {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #5B6CFF, stop:1 #9B6BFF);
    border-radius: 3px;
}
QFrame#playerPanel QSlider::handle:horizontal {
    width: 16px; height: 16px; margin: -5px 0; border-radius: 8px;
    background: #FFFFFF; border: 2px solid #8A93FF;
}
QFrame#playerPanel QSlider::handle:horizontal:hover { background: #EEF0FF; }
QFrame#playerPanel QSlider:disabled::groove:horizontal { background: #1B2C48; }
QFrame#playerPanel QSlider:disabled::sub-page:horizontal { background: #33496E; }
QFrame#playerPanel QSlider:disabled::handle:horizontal { background: #5E7192; border-color: #5E7192; }
QFrame#playerPanel QPushButton#playButton {
    border: none; border-radius: 20px; padding: 0px;
    min-height: 40px; max-height: 40px; min-width: 40px; max-width: 40px;
    background: #FFFFFF; color: #0E1A31; font-size: 14px; font-weight: 700;
}
QFrame#playerPanel QPushButton#playButton:hover { background: #E9EDFF; }
QFrame#playerPanel QPushButton#playButton:pressed { background: #D8DFFF; }
QFrame#playerPanel QPushButton#playButton:disabled { background: #223250; color: #5D7192; }
QFrame#playerPanel QPushButton#coverButton {
    min-height: 32px; border: none; border-radius: 11px; padding: 0 15px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6070FF, stop:1 #8A5CFF);
    color: #FFFFFF; font-size: 12px; font-weight: 700;
}
QFrame#playerPanel QPushButton#coverButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #7080FF, stop:1 #976CFF);
}
QFrame#playerPanel QPushButton#coverButton:disabled { background: #22314D; color: #62779A; }
QFrame#playerPanel QPushButton#scopeButton {
    min-height: 28px; border: none; border-radius: 9px; padding: 0 13px;
    background: transparent; color: #93A7C6; font-size: 12px; font-weight: 600;
}
QFrame#playerPanel QPushButton#scopeButton:hover { color: #E4EDFB; background: transparent; }
QFrame#playerPanel QPushButton#scopeButton:checked { background: #FFFFFF; color: #12203A; font-weight: 700; }
QFrame#playerPanel QPushButton#scopeButton:disabled { color: #52658A; }
"""