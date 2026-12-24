"""Keyboard-accessible language chooser using lightweight list items."""

from PySide6.QtCore import Qt, QSize, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
)

from app.stt.languages import get_language, search_languages


class LanguagePicker(QDialog):
    chosen = Signal(str)
    pins_changed = Signal(list)

    def __init__(self, current, pinned, recent, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint)
        self.setFixedSize(430, 520)
        self._current = current or "auto"
        self._pinned = list(pinned)
        self._recent = list(recent)
        self._mms = getattr(parent, "settings", {}).get("backend") == "mms"
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)
        root.addWidget(QLabel("Spoken language", objectName="heading"))
        self.search = QLineEdit()
        self.setFocusProxy(self.search)
        self.search.setPlaceholderText("Search by language or code")
        self.search.setAccessibleName("Search languages")
        self.search.setClearButtonEnabled(True)
        root.addWidget(self.search)
        self.rows = QListWidget()
        self.rows.setAccessibleName("Languages")
        self.rows.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.rows.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        root.addWidget(self.rows, 1)
        footer = QHBoxLayout()
        self.pin = QPushButton("Pin")
        self.pin.clicked.connect(self._toggle_pin)
        footer.addWidget(self.pin)
        footer.addStretch()
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        footer.addWidget(cancel)
        self.choose = QPushButton("Select")
        self.choose.setProperty("role", "primary")
        footer.addWidget(self.choose)
        root.addLayout(footer)
        for b in (cancel, self.choose, self.pin):
            b.setAutoDefault(False)
        self.search.textChanged.connect(self._rebuild)
        self.rows.currentItemChanged.connect(self._update_actions)
        self.rows.itemDoubleClicked.connect(self._select)
        self.search.returnPressed.connect(self._select)
        self.choose.clicked.connect(self._select)
        for key, step in (("Down", 1), ("Up", -1)):
            shortcut = QShortcut(QKeySequence(key), self.search)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(lambda n=step: self._move(n))
        for key in ("Return", "Enter"):
            shortcut = QShortcut(QKeySequence(key), self.rows)
            shortcut.setContext(Qt.WidgetShortcut)
            shortcut.activated.connect(self._select)
        self._rebuild()
        self.search.setFocus()

    def _move(self, step):
        i = self.rows.currentRow() + step
        while 0 <= i < self.rows.count():
            if self.rows.item(i).data(Qt.UserRole):
                self.rows.setCurrentRow(i)
                break
            i += step

    def _rebuild(self):
        self.rows.clear()
        query = self.search.text().strip()
        matches = search_languages(query)
        seen = set()
        selected = None

        def add(label, code=None):
            nonlocal selected
            row = QListWidgetItem(label)
            row.setSizeHint(QSize(0, 44 if code else 30))
            if code:
                row.setData(Qt.UserRole, code)
                row.setToolTip(label)
                seen.add(code)
                if selected is None or (not query and code == self._current) or code == query.casefold():
                    selected = row
            else:
                row.setFlags(Qt.NoItemFlags)
            self.rows.addItem(row)

        def group(title, codes):
            first = True
            for code in codes:
                lang = get_language(code)
                if not lang or code in seen:
                    continue
                if first:
                    add(title)
                    first = False
                detail = "" if lang.english == lang.native else f"   ·   {lang.native}"
                add(f"{code.upper()}     {lang.english}{detail}", code)

        if not self._mms and query.casefold() in "auto-detect":
            add("Auto-detect    ·    Each spoken phrase", "auto")
        if not query:
            group("Pinned", self._pinned)
            group("Recent", self._recent)
        group("Matches" if query else "All languages", (lang.code for lang in matches))
        if self._mms and len(query) == 3 and query.isalpha() and query.isascii() and not get_language(query):
            add("Use MMS code " + query.lower(), query.lower())
        if selected:
            self.rows.setCurrentItem(selected)
            self.rows.scrollToItem(selected)
        else:
            add("No languages found")
        self._update_actions()

    def _code(self):
        row = self.rows.currentItem()
        return row.data(Qt.UserRole) if row else None

    def _update_actions(self):
        code = self._code()
        self.choose.setEnabled(bool(code))
        self.pin.setEnabled(bool(code and get_language(code)))
        self.pin.setText("Unpin" if code in self._pinned else "Pin language")

    def _toggle_pin(self):
        code = self._code()
        if code in self._pinned:
            self._pinned.remove(code)
        else:
            self._pinned = [code, *self._pinned][:12]
        self.pins_changed.emit(list(self._pinned))
        self._current = code
        self._rebuild()

    def _select(self):
        if code := self._code():
            self.chosen.emit(code)
            self.accept()
