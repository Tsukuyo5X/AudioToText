"""Searchable language list with Auto-detect, pins, and recent choices."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.stt.languages import Language, get_language, search_languages


class LanguagePicker(QDialog):
    chosen = Signal(str)
    pins_changed = Signal(list)

    def __init__(self, current: str, pinned: list[str], recent: list[str], parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
        self.setFixedSize(440, 520)
        self._current = current or "auto"
        self._pinned = list(pinned)
        self._recent = [code for code in recent if code not in self._pinned and code != "auto"]
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search languages")
        self.search.textChanged.connect(self._rebuild)
        root.addWidget(self.search)
        self._host = QWidget()
        self._rows = QVBoxLayout(self._host)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(2)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(self._host)
        root.addWidget(scroll, 1)
        self._rebuild()
        self.search.setFocus()

    def _rebuild(self) -> None:
        while self._rows.count():
            item = self._rows.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        query = self.search.text().strip()
        if not query or _auto_matches(query):
            self._rows.addWidget(self._option_row("auto", "Auto-detect", "Detect each spoken phrase", False))
        if not query and self._pinned:
            self._rows.addWidget(self._header("Pinned"))
            for code in self._pinned:
                self._add_language(code, pinned=True)
        if not query and self._recent:
            self._rows.addWidget(self._header("Recent"))
            for code in self._recent:
                self._add_language(code, pinned=False)
        matches = search_languages(query)
        if matches:
            self._rows.addWidget(self._header("Languages" if not query else "Matches"))
            pinned = set(self._pinned)
            for lang in matches:
                if not query and lang.code in pinned:
                    continue
                self._add_language(lang.code, pinned=lang.code in pinned)
        elif query and not _auto_matches(query):
            note = QLabel("No language matches that search.")
            note.setObjectName("subtitle")
            self._rows.addWidget(note)
        if query and len(query) == 3 and query.isalpha() and get_language(query) is None:
            self._rows.addWidget(
                self._option_row(query.lower(), f"Use code {query.lower()}", "For the optional MMS backend", False)
            )
        self._rows.addStretch(1)

    def _add_language(self, code: str, pinned: bool) -> None:
        lang = get_language(code)
        if lang is None:
            return
        self._rows.addWidget(self._language_row(lang, pinned))

    def _header(self, text: str) -> QLabel:
        label = QLabel(text.upper())
        label.setObjectName("section")
        return label

    def _option_row(self, code: str, title: str, detail: str, pinned: bool) -> QWidget:
        del pinned
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(4, 4, 4, 4)
        button = QPushButton(f"{title}\n{detail}")
        button.setProperty("role", "ghost")
        button.setStyleSheet("text-align: left; font-weight: 500;")
        if code == self._current:
            button.setProperty("chip", True)
        button.clicked.connect(lambda checked=False, value=code: self._select(value))
        layout.addWidget(button, 1)
        return row

    def _language_row(self, lang: Language, pinned: bool) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        title = lang.english if lang.native == lang.english else f"{lang.english}  ·  {lang.native}"
        button = QPushButton(f"{lang.code.upper()}   {title}")
        button.setProperty("role", "ghost")
        button.setStyleSheet("text-align: left; font-weight: 500;")
        if lang.rtl:
            button.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        if lang.code == self._current:
            button.setProperty("chip", True)
        button.clicked.connect(lambda checked=False, value=lang.code: self._select(value))
        pin = QPushButton("Pinned" if pinned else "Pin")
        pin.setProperty("role", "ghost")
        pin.setFixedWidth(72)
        pin.clicked.connect(lambda checked=False, value=lang.code: self._toggle_pin(value))
        layout.addWidget(button, 1)
        layout.addWidget(pin)
        return row

    def _select(self, code: str) -> None:
        self.chosen.emit(code)
        self.close()

    def _toggle_pin(self, code: str) -> None:
        if code in self._pinned:
            self._pinned = [item for item in self._pinned if item != code]
        else:
            self._pinned = [code, *self._pinned][:12]
        self._recent = [item for item in self._recent if item not in self._pinned]
        self.pins_changed.emit(list(self._pinned))
        self._rebuild()


def _auto_matches(query: str) -> bool:
    needle = query.casefold()
    return needle in "auto" or needle in "auto-detect" or needle in "detect"
