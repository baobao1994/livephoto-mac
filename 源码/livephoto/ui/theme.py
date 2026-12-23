# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
APP_STYLE = r"""
QMainWindow, QWidget#root { background: #f4f7fb; color: #17233c; }
QWidget {
    color: #1b2a42;
    font-family: "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei UI",
                 "Heiti SC", "Noto Sans CJK SC", "Segoe UI";
    font-size: 14px;
}
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QWidget#scrollContent { background: transparent; }

QFrame#headerBar {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #0b1220, stop:0.55 #12213a, stop:1 #1b3051);
    border-bottom: 1px solid #243754;
}
QLabel#brandMark {
    min-width: 46px; max-width: 46px; min-height: 46px; max-height: 46px;
    border-radius: 14px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #5eead4, stop:1 #6384ff);
    color: #0b1526; font-size: 25px; font-weight: 800;
}
QLabel#appTitle { color: #ffffff; font-size: 25px; font-weight: 800; letter-spacing: 1px; }
QLabel#subtitle { color: #96a9c6; font-size: 13px; }
QLabel#privacyPill {
    color: #bfece4; background: #163247; border: 1px solid #28545e;
    border-radius: 16px; padding: 7px 14px; font-size: 12px; font-weight: 600;
}

QFrame#card { background: #ffffff; border: 1px solid #e1e8f2; border-radius: 18px; }
QLabel#cardTitle { font-size: 17px; font-weight: 700; color: #14233b; }
QLabel#cardHint { color: #7b8ca3; font-size: 12px; }
QLabel#stepBadge {
    min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px;
    border-radius: 15px; background: #eef3ff; color: #4567ef;
    font-size: 12px; font-weight: 800;
}
QLabel#fieldLabel { color: #455872; font-size: 12px; font-weight: 600; }
QLabel#mutedHint { color: #8a9ab0; font-size: 11px; }
QLabel#optionTitle { color: #435670; font-size: 12px; font-weight: 700; }

QFrame#welcomeStrip { background: #eff3ff; border: 1px solid #dce5ff; border-radius: 16px; }
QLabel#welcomeNum { color: #5470f2; font-size: 11px; font-weight: 800; }
QLabel#welcomeTitle { color: #1b2b48; font-size: 13px; font-weight: 700; }
QLabel#welcomeHint { color: #7486a0; font-size: 11px; }

QFrame#dropArea { border: 2px dashed #b9c7dc; border-radius: 14px; background: #f8faff; }
QFrame#dropArea:hover { border-color: #4f6ef7; background: #f1f5ff; }
QFrame#dropArea[hasFile="true"] { border-style: solid; border-color: #4f6ef7; background: #f3f6ff; }
QLabel#dropIcon {
    background: #e9f0ff; border: 1px solid #d6e2ff; border-radius: 25px;
    color: #4468f6; font-size: 25px; font-weight: 600;
}
QLabel#dropText { color: #1b2a42; font-size: 15px; font-weight: 700; }
QLabel#dropSubtext { color: #8695ab; font-size: 12px; }

QLineEdit, QDoubleSpinBox, QComboBox, QTextEdit {
    background: #f8fafd; border: 1px solid #d3deec; border-radius: 10px;
    padding: 7px 9px; color: #22334e; selection-background-color: #4f6ef7;
    selection-color: #ffffff;
}
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus, QTextEdit:focus {
    border: 1px solid #4f6ef7; background: #ffffff;
}
QLineEdit:disabled, QDoubleSpinBox:disabled, QComboBox:disabled, QTextEdit:disabled {
    color: #7d8ca2; background: #eff3f8; border-color: #dce4ee;
}
QPushButton {
    min-height: 34px; border-radius: 10px; padding: 0 15px;
    border: 1px solid #d4deee; background: #ffffff; color: #273c56; font-weight: 600;
}
QPushButton:hover { background: #f4f7ff; border-color: #a9bcec; }
QPushButton:pressed { background: #eaf0ff; }
QPushButton:disabled { color: #9aa9bd; background: #f0f3f8; border-color: #e1e8f1; }
QPushButton#smallButton { min-height: 29px; padding: 0 10px; font-size: 12px; border-radius: 8px; }
QPushButton#primaryButton {
    min-height: 48px; border: none; border-radius: 13px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #5877ff, stop:1 #4260ee);
    color: #ffffff; font-size: 15px; font-weight: 700;
}
QPushButton#primaryButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #6684ff, stop:1 #4b6af5);
}
QPushButton#primaryButton:pressed { background: #3654df; }
QPushButton#primaryButton:disabled { background: #e7ecf6; color: #9aa9bd; }
QPushButton#cancelButton { color: #bd4b40; border-color: #e8c5c1; }

QProgressBar {
    min-height: 8px; max-height: 8px; border: none; border-radius: 4px;
    background: #e7edf5; text-align: center; color: transparent;
}
QProgressBar::chunk { border-radius: 4px; background: #2dcdb9; }
QSlider::groove:horizontal { height: 5px; border-radius: 2px; background: #dce5f0; }
QSlider::sub-page:horizontal { background: #4f6ef7; border-radius: 2px; }
QSlider::handle:horizontal {
    width: 17px; height: 17px; margin: -6px 0; border-radius: 8px;
    background: #ffffff; border: 2px solid #4f6ef7;
}
QSlider::handle:horizontal:hover { background: #eef3ff; }

QLabel#infoPill {
    color: #375373; background: #eef4ff; border: 1px solid #dee8fb;
    border-radius: 9px; padding: 7px 10px; font-size: 12px;
}
QLabel#targetHint { color: #7b8ca3; font-size: 11px; padding-left: 23px; }
QLabel#targetIcon {
    min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px;
    border-radius: 15px; background: #eaf0ff; color: #4361ee;
    font-size: 14px; font-weight: 800;
}
QFrame#targetTile { background: #f8fafe; border: 1px solid #e3eaf5; border-radius: 13px; }
QFrame#targetTile:hover { background: #f4f7ff; border-color: #b9c8f8; }
QFrame#targetTile[selected="true"] { background: #eef3ff; border: 1.5px solid #4f6ef7; }
QFrame#targetTile QCheckBox { font-size: 13px; font-weight: 650; }
QFrame#macOptions { background: #f8fafe; border: 1px solid #e5ecf7; border-radius: 13px; }

QListWidget#segmentList {
    background: #f8fafd; color: #22334e; border: 1px solid #d7e2f0;
    border-radius: 10px; outline: none; padding: 4px;
}
QListWidget#segmentList::item {
    min-height: 28px; padding: 2px 8px; color: #22334e; border-radius: 6px;
}
QListWidget#segmentList::item:hover { background: #eef4ff; color: #14233b; }
QListWidget#segmentList::item:selected { background: #e0eaff; color: #13223a; }

QCheckBox { spacing: 8px; color: #263650; }
QCheckBox:disabled { color: #8a98ac; }
QCheckBox::indicator:unchecked {
    width: 16px; height: 16px; border: 1px solid #aab8cb;
    border-radius: 4px; background: #f9fbfd;
}
QCheckBox::indicator:unchecked:hover {
    border: 2px solid #4f6ef7; background: #edf3ff;
}

QFrame#sidePanel { background: #0f1b30; border: 1px solid #1e304b; border-radius: 22px; }
QFrame#sidePanel QLabel { color: #dce7f5; }
QLabel#liveBadge {
    min-width: 48px; max-width: 48px; min-height: 24px; max-height: 24px;
    border-radius: 12px; background: #173f4b; border: 1px solid #2a6972;
    color: #8ce9dd; font-size: 11px; font-weight: 800; letter-spacing: 1px;
}
QLabel#sideTitle { color: #ffffff; font-size: 22px; font-weight: 800; }
QLabel#sideHint { color: #91a4bf; font-size: 12px; }
QLabel#summaryKey { color: #8398b2; font-size: 11px; font-weight: 600; }
QLabel#summaryValue { color: #e5edf8; font-size: 12px; font-weight: 600; }
QLabel#fieldLabelDark { color: #8fa2bc; font-size: 12px; font-weight: 600; }
QFrame#sideDivider { background: #25374f; min-height: 1px; max-height: 1px; border: none; }
QFrame#sidePanel QLineEdit {
    background: #0b1628; border: 1px solid #2c405b; border-radius: 10px;
    color: #e4ecf8; padding: 8px 10px;
}
QFrame#sidePanel QLineEdit:focus { border-color: #6384ff; background: #0d1a2e; }
QFrame#sidePanel QLineEdit:disabled { background: #111d30; border-color: #22324a; color: #65768e; }
QFrame#sidePanel QPushButton {
    min-height: 34px; background: #1a2940; border: 1px solid #2c405b;
    color: #d7e3f5; border-radius: 10px;
}
QFrame#sidePanel QPushButton:hover { background: #233555; border-color: #4c6792; }
QFrame#sidePanel QPushButton:disabled { background: #142137; border-color: #203048; color: #62758f; }
QFrame#sidePanel QPushButton#primaryButton {
    min-height: 48px; border: none; border-radius: 13px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #5879ff, stop:1 #4662f0);
    color: #ffffff; font-size: 15px; font-weight: 700;
}
QFrame#sidePanel QPushButton#primaryButton:hover { background: #5d7cff; }
QFrame#sidePanel QPushButton#primaryButton:pressed { background: #3654df; }
QFrame#sidePanel QPushButton#primaryButton:disabled { background: #1c2d46; color: #637795; }
QFrame#sidePanel QPushButton#cancelButton { color: #ffb7af; border-color: #5a363d; }
QFrame#sidePanel QPushButton#cancelButton:disabled { color: #695257; border-color: #3f3038; }
QFrame#sidePanel QProgressBar {
    min-height: 8px; max-height: 8px; border: none; border-radius: 4px;
    background: #22334c; text-align: center; color: transparent;
}
QFrame#sidePanel QProgressBar::chunk { border-radius: 4px; background: #2ed5bf; }
QFrame#sidePanel QTextEdit {
    background: #0b1526; border: 1px solid #223249; border-radius: 11px;
    color: #a9bbd2; padding: 7px; font-size: 11px;
}
QLabel#statusLabel { color: #e5edf8; font-weight: 600; font-size: 13px; }

QScrollBar:vertical { background: transparent; width: 8px; margin: 6px 0; }
QScrollBar::handle:vertical { background: #c7d2e5; min-height: 32px; border-radius: 4px; }
QScrollBar::handle:vertical:hover { background: #aabdd4; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }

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
