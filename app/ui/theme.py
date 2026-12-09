"""Dark and light palettes shared by the window and the transcript."""

from __future__ import annotations

import sys
from dataclasses import dataclass

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from app.paths import asset_path


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str
    card: str
    border: str
    text: str
    muted: str
    faint: str
    accent: str
    accent_hover: str
    accent_pressed: str
    on_accent: str
    teal: str
    teal_dim: str
    mic: str
    mic_dim: str
    danger: str
    danger_bg: str
    warning: str
    warning_bg: str
    info_bg: str
    success: str
    success_bg: str
    input_bg: str
    chip: str
    meter: str
    scrollbar: str
    selection: str
    interim: str
    highlight: str


DARK = Palette(
    name="dark",
    bg="#0c0e14",
    card="#161a23",
    border="#2c3448",
    text="#f4f6fb",
    muted="#9aa3b5",
    faint="#727c90",
    accent="#7d8cff",
    accent_hover="#97a2ff",
    accent_pressed="#6270e6",
    on_accent="#10131f",
    teal="#3ecfb2",
    teal_dim="#14352f",
    mic="#aeb6ff",
    mic_dim="#262b45",
    danger="#ff7384",
    danger_bg="#3a1d26",
    warning="#f2c56a",
    warning_bg="#3a3018",
    info_bg="#1b2438",
    success="#86d4aa",
    success_bg="#143226",
    input_bg="#0e121a",
    chip="#222838",
    meter="#10141c",
    scrollbar="#343d52",
    selection="#2c3558",
    interim="#c9d0ff",
    highlight="#5a4a22",
)

LIGHT = Palette(
    name="light",
    bg="#e9edf5",
    card="#ffffff",
    border="#d5dced",
    text="#171b24",
    muted="#5c667a",
    faint="#8b93a6",
    accent="#3d52e0",
    accent_hover="#5468ea",
    accent_pressed="#2d40c4",
    on_accent="#ffffff",
    teal="#0c7d69",
    teal_dim="#d7f4ec",
    mic="#3d52e0",
    mic_dim="#e5e9ff",
    danger="#c6283c",
    danger_bg="#fde8ec",
    warning="#8a5a00",
    warning_bg="#fff3d4",
    info_bg="#e6ecff",
    success="#0d7a46",
    success_bg="#e4f7ec",
    input_bg="#f5f7fb",
    chip="#e7ebf4",
    meter="#f4f6fb",
    scrollbar="#c5cedf",
    selection="#dce3ff",
    interim="#3142b8",
    highlight="#ffe39a",
)

PALETTES = {"dark": DARK, "light": LIGHT}


def app_font() -> QFont:
    font = QFont()
    font.setFamilies(
        [
            "Segoe UI",
            "Segoe UI Variable",
            ".AppleSystemUIFont",
            "Ubuntu",
            "Noto Sans",
            "Noto Sans CJK SC",
            "Noto Sans CJK JP",
            "Noto Sans CJK KR",
            "Noto Naskh Arabic",
            "Noto Sans Arabic",
            "Noto Sans Devanagari",
            "Noto Sans Hebrew",
            "Arial",
            "sans-serif",
        ]
    )
    font.setPointSize(11)
    return font


def apply_theme(app: QApplication, name: str) -> Palette:
    palette = PALETTES.get(name, DARK)
    app.setFont(app_font())
    app.setStyleSheet(stylesheet(palette))
    qt_palette = app.palette()
    qt_palette.setColor(QPalette.ColorRole.Window, QColor(palette.bg))
    qt_palette.setColor(QPalette.ColorRole.WindowText, QColor(palette.text))
    qt_palette.setColor(QPalette.ColorRole.Base, QColor(palette.input_bg))
    qt_palette.setColor(QPalette.ColorRole.Text, QColor(palette.text))
    qt_palette.setColor(QPalette.ColorRole.Button, QColor(palette.card))
    qt_palette.setColor(QPalette.ColorRole.ButtonText, QColor(palette.text))
    qt_palette.setColor(QPalette.ColorRole.Highlight, QColor(palette.accent))
    qt_palette.setColor(QPalette.ColorRole.HighlightedText, QColor(palette.on_accent))
    qt_palette.setColor(QPalette.ColorRole.ToolTipBase, QColor(palette.card))
    qt_palette.setColor(QPalette.ColorRole.ToolTipText, QColor(palette.text))
    app.setPalette(qt_palette)
    return palette


def stylesheet(p: Palette) -> str:
    check = asset_path("check.svg").as_posix()
    return f"""
    QWidget {{
        color: {p.text};
        font-size: 14px;
    }}
    QMainWindow, QDialog {{
        background: {p.bg};
    }}
    QLabel {{
        background: transparent;
    }}
    QLabel#title {{
        font-size: 22px;
        font-weight: 600;
        letter-spacing: 0.2px;
    }}
    QLabel#subtitle {{
        color: {p.muted};
        font-size: 12px;
    }}
    QLabel#section {{
        color: {p.muted};
        font-size: 11px;
        font-weight: 600;
        letter-spacing: 0.8px;
    }}
    QFrame#card, QFrame#footer, QFrame#banner {{
        background: {p.card};
        border: 1px solid {p.border};
        border-radius: 16px;
    }}
    QFrame#banner {{
        border-radius: 12px;
    }}
    QFrame#banner[level="error"] {{
        background: {p.danger_bg};
        border-color: {p.danger};
    }}
    QFrame#banner[level="warning"] {{
        background: {p.warning_bg};
        border-color: {p.warning};
    }}
    QFrame#banner[level="info"] {{
        background: {p.info_bg};
        border-color: {p.accent};
    }}
    QFrame#banner[level="success"] {{
        background: {p.success_bg};
        border-color: {p.success};
    }}
    QPushButton {{
        background: {p.chip};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 10px;
        padding: 8px 14px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        border-color: {p.accent};
    }}
    QPushButton:pressed {{
        background: {p.selection};
    }}
    QPushButton:disabled {{
        color: {p.faint};
        background: {p.input_bg};
        border-color: {p.border};
    }}
    QPushButton[role="primary"] {{
        background: {p.accent};
        color: {p.on_accent};
        border-color: {p.accent};
        padding: 9px 18px;
    }}
    QPushButton[role="primary"]:hover {{
        background: {p.accent_hover};
    }}
    QPushButton[role="primary"]:pressed {{
        background: {p.accent_pressed};
    }}
    QPushButton[role="danger"] {{
        color: {p.danger};
        border-color: {p.danger};
        background: transparent;
    }}
    QPushButton[role="danger"]:hover {{
        background: {p.danger_bg};
    }}
    QPushButton[role="primary"]:disabled,
    QPushButton[role="danger"]:disabled {{
        color: {p.faint};
        background: {p.input_bg};
        border-color: {p.border};
    }}
    QPushButton[role="ghost"] {{
        background: transparent;
        border-color: transparent;
        color: {p.muted};
        font-weight: 600;
    }}
    QPushButton[role="ghost"]:hover {{
        color: {p.text};
        background: {p.chip};
    }}
    QWidget#segmentHost {{
        background: {p.input_bg};
        border: 1px solid {p.border};
        border-radius: 13px;
    }}
    QPushButton[segment="true"] {{
        background: transparent;
        color: {p.muted};
        border: none;
        border-radius: 9px;
        padding: 8px 16px;
    }}
    QPushButton[segment="true"]:hover {{
        color: {p.text};
        background: {p.chip};
    }}
    QPushButton[segment="true"]:checked {{
        background: {p.accent};
        color: {p.on_accent};
    }}
    QPushButton[segment="true"]:disabled {{
        background: transparent;
        color: {p.faint};
    }}
    QPushButton[chip="true"] {{
        background: {p.chip};
        border-radius: 999px;
        padding: 5px 12px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton[chip="true"][warn="true"] {{
        color: {p.warning};
        border-color: {p.warning};
    }}
    QComboBox, QLineEdit {{
        background: {p.input_bg};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 10px;
        padding: 8px 12px;
        selection-background-color: {p.selection};
    }}
    QComboBox:hover, QLineEdit:hover, QComboBox:focus, QLineEdit:focus {{
        border-color: {p.accent};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background: {p.card};
        color: {p.text};
        border: 1px solid {p.border};
        selection-background-color: {p.selection};
        outline: none;
        padding: 4px;
    }}
    QTextBrowser {{
        background: transparent;
        border: none;
        color: {p.text};
    }}
    QCheckBox {{
        color: {p.muted};
        spacing: 8px;
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1px solid {p.border};
        background: {p.input_bg};
    }}
    QCheckBox::indicator:checked {{
        background: {p.accent};
        border-color: {p.accent};
        image: url("{check}");
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 10px;
        margin: 4px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.scrollbar};
        border-radius: 5px;
        min-height: 28px;
    }}
    QScrollBar::add-line, QScrollBar::sub-line,
    QScrollBar::add-page, QScrollBar::sub-page {{
        background: transparent;
        height: 0px;
    }}
    QProgressBar {{
        background: {p.input_bg};
        border: none;
        border-radius: 6px;
        height: 8px;
        text-align: center;
        color: transparent;
    }}
    QProgressBar::chunk {{
        background: {p.accent};
        border-radius: 6px;
    }}
    QMenu {{
        background: {p.card};
        color: {p.text};
        border: 1px solid {p.border};
        border-radius: 10px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 8px 18px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background: {p.selection};
    }}
    QToolTip {{
        background: {p.card};
        color: {p.text};
        border: 1px solid {p.border};
        padding: 6px 8px;
    }}
    QMessageBox {{
        background: {p.bg};
    }}
    """


def set_windows_titlebar(widget, name: str) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        hwnd = int(widget.winId())
        value = ctypes.c_int(1 if name == "dark" else 0)
        for attribute in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                attribute,
                ctypes.byref(value),
                ctypes.sizeof(value),
            )
    except Exception:
        return
