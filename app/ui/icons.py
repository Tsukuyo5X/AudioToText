"""Small scalable line icons, tinted with the current palette."""

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import QPushButton

PATHS = {
    "wave": "M2 10v4 M6 6v12 M10 2v20 M14 8v8 M18 5v14 M22 10v4",
    "pc": "M4 4h16q2 0 2 2v9q0 2-2 2H4q-2 0-2-2V6q0-2 2-2 M12 17v4 M8 21h8",
    "mic": "M9 5a3 3 0 0 1 6 0v7a3 3 0 0 1-6 0Z M5 11a7 7 0 0 0 14 0 M12 18v4 M9 22h6",
    "sun": "M16 12a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M12 2v2 M12 20v2 M2 12h2 M20 12h2 M5 5l1.5 1.5 M17.5 17.5L19 19 M5 19l1.5-1.5 M17.5 6.5L19 5",
    "moon": "M21 13A9 9 0 1 1 11 3a7 7 0 0 0 10 10Z",
    "layers": "M2 7l10-5 10 5-10 5Z M2 12l10 5 10-5 M2 17l10 5 10-5",
    "chip": "M5 5h14v14H5Z M9 9h6v6H9Z M9 2v3 M15 2v3 M9 19v3 M15 19v3 M2 9h3 M2 15h3 M19 9h3 M19 15h3",
    "lock": "M5 10h14v11H5Z M8 10V7a4 4 0 1 1 8 0v3 M12 15v2",
    "globe": "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M2 12h20 M12 2c-6 5-6 15 0 20 6-5 6-15 0-20",
    "refresh": "M21 4v6h-6 M3 20v-6h6 M21 10a9 9 0 0 0-17-2 M3 14a9 9 0 0 0 17 2",
    "down": "M6 9l6 6 6-6",
    "filter": "M3 7h4m4 0h10M3 17h10m4 0h4 M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0 M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0",
    "search": "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6",
    "play": "M6 4v16l13-8Z",
    "pause": "M8 5v14 M16 5v14",
    "stop": "M5 5h14v14H5Z",
    "upload": "M4 15v5h16v-5 M12 15V3 M7 8l5-5 5 5",
    "save": "M4 15v5h16v-5 M12 3v12 M7 10l5 5 5-5",
    "copy": "M9 9h12v12H9Z M15 5V3H3v12h2",
    "trash": "M3 6h18 M9 6V3h6v3 M6 6l1 15h10l1-15M10 10v7 M14 10v7",
    "pin": "M8 3h8 M9 3v7l-4 5h14l-4-5V3 M12 15v7",
    "bolt": "M14 2L4 14h7l-1 8 10-13h-7Z",
    "check": "M4 12l5 5 11-11",
}


def icon(name, color):
    path = PATHS[name]
    fill = color if name in {"play", "stop"} else "none"
    width = 3 if name in {"wave", "pause"} else 1.8
    data = f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 24 24"><path d="{path}" stroke="{color}" fill="{fill}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    pix = QPixmap()
    pix.loadFromData(data.encode(), "SVG")
    return QIcon(pix)


def button(name, label, title="", role=""):
    b = QPushButton(label)
    b.setProperty("glyph", name)
    b.setProperty("role", role)
    b.setIconSize(QSize(18, 18))
    if title:
        b.setAccessibleName(title)
        b.setToolTip(title)
    if not label:
        b.setFixedSize(44, 44)
    return b
