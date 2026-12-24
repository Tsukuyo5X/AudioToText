"""Small painted controls: mode switch, level meter, and the status banner."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)


class SegmentedControl(QWidget):
    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self._ids = [item[0] for item in options]
        self.setObjectName("segmentHost")
        self.setAttribute(Qt.WA_StyledBackground)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        for key, label in options:
            button = QPushButton(label)
            button.setProperty("glyph", key if key in ("pc", "mic") else "bolt" if key == "fast" else "")
            button.setCheckable(True)
            button.setProperty("segment", True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._group.addButton(button)
            self._buttons[key] = button
            layout.addWidget(button)
            button.clicked.connect(lambda checked, value=key: self._clicked(checked, value))

    def _clicked(self, checked: bool, value: str) -> None:
        if checked:
            self.changed.emit(value)

    def set_value(self, value: str) -> None:
        button = self._buttons.get(value)
        if button is not None:
            button.setChecked(True)

    def value(self) -> str:
        for key, button in self._buttons.items():
            if button.isChecked():
                return key
        return self._ids[0]

    def set_enabled(self, enabled: bool) -> None:
        for button in self._buttons.values():
            button.setEnabled(enabled)


class StatusDot(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QColor("#727c90")
        self.setFixedSize(12, 12)

    def set_color(self, color: str) -> None:
        self._color = QColor(color)
        self.update()

    def paintEvent(self, event) -> None:
        del event
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(self._color)
        painter.drawEllipse(1, 1, 10, 10)


class LevelMeter(QWidget):
    def __init__(self):
        super().__init__()
        self._bars = [0.0] * 128
        self._level = 0.0
        self._palette = None
        self.setFixedHeight(50)
        self.setMinimumWidth(60)
        self.setAccessibleName("Audio level")

    def set_palette(self, palette):
        self._palette = palette
        self.update()

    def set_level(self, value):
        self._level = max(self._level, value)

    def tick(self):
        if self._level or any(self._bars):
            self._bars = self._bars[1:] + [self._level]
            self._level = 0.0
            self.update()

    def reset(self):
        self._bars = [0.0] * 128
        self._level = 0.0
        self.update()

    def paintEvent(self, event):
        if not self._palette:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        n = min(128, self.width() // 6)
        for i, v in enumerate(self._bars[-n:]):
            x = int((i + 0.5) * self.width() / n)
            half = int(22 * v**0.6)
            painter.setPen(
                QPen(
                    QColor(self._palette.teal if half else self._palette.meter), 3, Qt.SolidLine, Qt.RoundCap
                )
            )
            painter.drawLine(x, 24 - half, x, 25 + half)


class SoundArt(QWidget):
    """Static empty-state artwork. No animation or fake meter readings."""

    def __init__(self):
        super().__init__()
        self.setFixedSize(324, 112)
        self.colors = None

    def paintEvent(self, event):
        if not self.colors:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        for i in range(-16, 17):
            for j in range(-5, 6):
                ink = QColor(self.colors.faint)
                ink.setAlphaF(max(0, 0.32 * (1 - (i / 16) ** 2 - (j / 6) ** 2)))
                painter.setPen(QPen(ink, 1.6))
                painter.drawPoint(162 + i * 10, 56 + j * 10)
        heights = [
            0,
            1,
            3,
            6,
            12,
            7,
            4,
            11,
            18,
            30,
            21,
            11,
            6,
            17,
            34,
            44,
            26,
            14,
            10,
            20,
            28,
            15,
            9,
            4,
            13,
            18,
            8,
            4,
            1,
            0,
            0,
        ]
        for i, h in enumerate(heights):
            ink = QColor(self.colors.teal)
            ink.setAlphaF(1 - 0.84 * abs(i - 15) / 15)
            painter.setPen(QPen(ink, 5, Qt.SolidLine, Qt.RoundCap))
            painter.drawLine(42 + i * 8, 56 - h, 42 + i * 8, 56 + h)


class Banner(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("banner")
        self.setVisible(False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 10, 10)
        self._label = QLabel()
        self._label.setTextFormat(Qt.PlainText)
        self._label.setWordWrap(True)
        self._label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self._label, 1)
        self._dismiss = QPushButton("Dismiss")
        self._dismiss.setProperty("role", "ghost")
        self._dismiss.clicked.connect(self.clear_message)
        layout.addWidget(self._dismiss, 0, Qt.AlignmentFlag.AlignTop)

    def set_message(self, level: str, text: str) -> None:
        self._label.setText(text)
        self.setProperty("level", level)
        self.style().unpolish(self)
        self.style().polish(self)
        self.setVisible(True)

    def clear_message(self) -> None:
        self.setVisible(False)
        self._label.clear()
