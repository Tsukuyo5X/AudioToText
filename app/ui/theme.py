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
    "dark", "#101317", "#181c21", "#30363e", "#f4f7fa", "#b1bbc7", "#929fab",
    "#63e5c3", "#86f3d5", "#40c8a5", "#082e27", "#63e5c3", "#183a35",
    "#b4baff", "#2d304a", "#ff9199", "#42262c", "#ffcc81", "#433323", "#243346",
    "#63e5c3", "#183a35", "#20252c", "#292f38", "#363f48", "#48515c",
    "#244840", "#a9cfc8", "#524625",
)

LIGHT = Palette(
    "light", "#f7f9fb", "#ffffff", "#d6dfe4", "#15232c", "#475766", "#586977",
    "#007763", "#006757", "#005646", "#ffffff", "#007763", "#dbf5ee",
    "#5250aa", "#ebebfc", "#ae253a", "#ffe8ed", "#8b5100", "#fff1dc", "#e3f1ff",
    "#007763", "#dbf5ee", "#f4f7f9", "#e9eef1", "#c1cdd3", "#9caeb7",
    "#c3eee4", "#425878", "#ffe39b",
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
    QWidget {{color:{p.text}; font-size:14px; selection-background-color:{p.selection}; selection-color:{p.text};}}
    QMainWindow, QDialog, QMessageBox, QMenu, QToolTip {{background:{p.bg};}}
    QLabel, QCheckBox, QScrollArea, QScrollArea > QWidget > QWidget, QTextBrowser {{background:transparent; border:none;}}
    QLabel#title {{font-size:21px; font-weight:700;}}
    QLabel#heading {{font-size:19px; font-weight:600;}}
    QLabel#subtitle, QLabel#hint {{color:{p.muted};}}
    QLabel#hint {{font-size:13px; color:{p.faint};}}
    QLabel#section {{font-size:12px; font-weight:600; letter-spacing:1px; color:{p.faint};}}
    QLabel#label {{font-weight:600;}}
    QLabel#time {{font-family:Consolas,monospace; font-size:21px; font-weight:600;}}
    QLabel#badge {{background:{p.teal_dim}; color:{p.teal}; padding:4px 9px; border-radius:6px; font-weight:600; font-size:13px;}}
    QFrame#top, QFrame#console, QFrame#side, QFrame#footer, QFrame#tools {{background:{p.card};border:none;}}
    QFrame#top, QFrame#tools {{border-bottom:1px solid {p.border};}}
    QScrollArea > QWidget > QFrame#side, QFrame#side {{background:{p.card};}}
    QFrame#side {{border-right:1px solid {p.border};}}
    QFrame#console, QFrame#footer {{border-top:1px solid {p.border};}}
    QFrame#tools, QFrame#footer {{background:transparent;}}
    QFrame#rule {{background:{p.border}; border:0;}}
    QFrame#card, QFrame#banner {{background:{p.card}; border:1px solid {p.border}; border-radius:12px;}}
    QFrame#card[active="true"] {{border-color:{p.teal};}}
    QFrame#banner[level="error"] {{background:{p.danger_bg};}}
    QFrame#banner[level="warning"] {{background:{p.warning_bg};}}
    QFrame#banner[level="success"] {{background:{p.success_bg};}}
    QPushButton, QComboBox, QLineEdit {{
        background:{p.input_bg};border:1px solid {p.border};border-radius:9px;
        min-height:42px; padding:0 12px;
    }}
    QPushButton {{font-weight:600;}}
    QPushButton[role="field"] {{text-align:left;padding-right:30px;font-weight:400;}}
    QPushButton[role="ghost"], QPushButton[role="danger"] {{background:transparent;border-color:transparent;}}
    QPushButton[role="danger"] {{color:{p.danger};}}
    QPushButton:hover, QComboBox:hover {{background:{p.chip};border-color:{p.scrollbar};}}
    QPushButton:pressed {{background:{p.selection};}}
    QPushButton[role="danger"]:hover {{background:{p.danger_bg};border-color:{p.danger_bg};}}
    QPushButton[role="primary"] {{background:{p.accent};color:{p.on_accent}; border-color:{p.accent};font-weight:700;}}
    QPushButton[role="primary"]:hover {{background:{p.accent_hover};}}
    QPushButton[role="primary"]:pressed {{background:{p.accent_pressed};}}
    QPushButton:disabled, QPushButton[role="primary"]:disabled, QComboBox:disabled {{
        background:{p.card};color:{p.faint};border-color:{p.border};}}
    QPushButton::menu-indicator {{width:0px;}}
    QWidget#segmentHost {{background:{p.bg};border:1px solid {p.border};border-radius:11px;}}
    QPushButton[segment="true"] {{border:1px solid transparent; padding:0 5px;background:transparent;color:{p.muted};border-radius:8px;}}
    QPushButton[segment="true"]:hover {{background:{p.chip};}}
    QPushButton[segment="true"]:checked {{background:{p.teal_dim};color:{p.teal};border-color:{p.teal};}}
    QPushButton:focus, QPushButton[segment="true"]:focus, QComboBox:focus, QLineEdit:focus,
    QListWidget:focus, QPushButton[role="field"]:focus, QPushButton[role="ghost"]:focus {{
        border:2px solid {p.teal};}}
    QPushButton[role="primary"]:focus {{border:2px solid {p.text};}}
    QComboBox::drop-down {{border:0;width:28px;}}
    QComboBox QAbstractItemView,QMenu,QToolTip,QListWidget {{
        background:{p.card};border:1px solid {p.border};padding:5px;border-radius:8px;outline:none;}}
    QMenu::item {{padding:10px 25px 10px 14px;}}
    QMenu::item:selected,QListWidget::item:selected {{background:{p.selection};color:{p.text};}}
    QListWidget::item:hover {{background:{p.chip};}}
    QListWidget::item {{padding:0 8px; border-radius:6px;}}
    QCheckBox {{spacing:9px; min-height:40px; padding:0 10px;}}
    QCheckBox::indicator {{width:17px; height:17px; border-radius:5px;border:1px solid {p.faint};}}
    QCheckBox::indicator:checked {{background:#007763;image:url("{check}");}}
    QCheckBox:focus {{background:{p.selection};}}
    QScrollBar:vertical {{background:transparent;width:10px;}}
    QScrollBar::handle:vertical {{background:{p.scrollbar};border-radius:5px;min-height:32px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical {{background:transparent;}}
    QProgressBar {{background:{p.chip};border:none;max-height:7px;border-radius:3px;}}
    QProgressBar::chunk {{background:{p.teal};border-radius:3px;}}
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
