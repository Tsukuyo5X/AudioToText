"""Draw the application icon used by the Windows exe and installer."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication


def main() -> int:
    out = Path(__file__).resolve().parent / "AudioToText.ico"
    app = QApplication.instance() or QApplication(sys.argv)
    del app
    image = QImage(256, 256, QImage.Format.Format_ARGB32)
    image.fill(QColor("#161a23"))
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#7d8cff"), 10))
    painter.drawRoundedRect(QRectF(12, 12, 232, 232), 48, 48)
    painter.setPen(QPen(QColor("#9aa6ff"), 14, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.drawLine(40, 136, 62, 136)
    painter.drawLine(62, 136, 78, 88)
    painter.drawLine(78, 88, 104, 176)
    painter.drawLine(104, 176, 128, 112)
    painter.drawLine(128, 112, 148, 148)
    painter.drawLine(148, 148, 176, 148)
    painter.drawLine(176, 148, 192, 120)
    painter.drawLine(192, 120, 216, 148)
    painter.end()
    if not image.save(str(out), "ICO"):
        png = out.with_suffix(".png")
        image.save(str(png), "PNG")
        raise SystemExit(f"Could not write {out}. A PNG was saved instead.")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
