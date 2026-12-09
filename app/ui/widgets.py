"""Small painted controls: mode switch, level meter, and the status banner."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from app.ui.theme import Palette


class SegmentedControl(QWidget):
    changed = Signal(str)

    def __init__(self, options: list[tuple[str, str]], parent=None):
        super().__init__(parent)
        self._ids = [item[0] for item in options]
        self.setObjectName("segmentHost")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        for key, label in options:
            button = QPushButton(label)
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
    def __init__(self, parent=None):
        super().__init__(parent)
        self._level = 0.0
        self._shown = 0.0
        self._bars = [0.0] * 36
        self._palette = None
        self.setMinimumHeight(48)
        self.setMinimumWidth(220)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.update()

    def set_level(self, value: float) -> None:
        self._level = max(0.0, min(1.0, float(value)))

    def tick(self) -> None:
        self._shown = self._shown * 0.62 + self._level * 0.38
        self._level *= 0.92
        self._bars.pop(0)
        self._bars.append(self._shown)
        self.update()

    def paintEvent(self, event) -> None:
        del event
        palette = self._palette
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)
        painter.fillPath(path, QColor(palette.meter if palette else "#10141c"))
        if palette is not None:
            painter.setPen(QColor(palette.border))
            painter.drawRoundedRect(rect, 12, 12)
        left = 10
        right = self.width() - 10
        top = 8
        bottom = self.height() - 8
        count = len(self._bars)
        gap = 3
        bar_width = max(2, int((right - left - gap * (count - 1)) / count))
        for index, value in enumerate(self._bars):
            if value < 0.02:
                continue
            height = max(3, int((bottom - top) * value))
            x = left + index * (bar_width + gap)
            y = bottom - height
            color = QColor(palette.teal if palette else "#3ecfb2")
            if value > 0.72:
                color = QColor(palette.accent if palette else "#7d8cff")
            painter.fillRect(x, y, bar_width, height, color)


class Banner(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("banner")
        self.setVisible(False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 10, 10)
        self._label = QLabel()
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
