"""Live transcript. Final lines stay in the document; the current phrase sits underneath."""

from __future__ import annotations

import html
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QTextBlockFormat, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QLabel, QTextBrowser, QVBoxLayout, QWidget

from app.ui.widgets import SoundArt
from app.stt.languages import badge_code, is_rtl
from app.types import Segment, format_clock
from app.ui.theme import Palette


class TranscriptView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._palette: Palette | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        self.empty = QWidget()
        stack = QVBoxLayout(self.empty)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(8)
        stack.addStretch()
        self.art = SoundArt()
        self.heading = QLabel("Ready to transcribe")
        self.heading.setObjectName("title")
        self.detail = QLabel("Start live capture or drop an audio or video file here.")
        self.detail.setObjectName("subtitle")
        self.detail.setAlignment(Qt.AlignCenter)
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(42)
        for item in (self.art, self.heading, self.detail):
            stack.addWidget(item, 0, Qt.Alignment() if item is self.detail else Qt.AlignCenter)
        stack.addStretch()
        layout.addWidget(self.empty, 1)
        self.limit_note = QLabel("Showing the latest 3,000 lines. Export includes all matches.", objectName="hint")
        self.limit_note.hide()
        layout.addWidget(self.limit_note)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(False)
        self.browser.setReadOnly(True)
        self.browser.setFrameShape(QTextBrowser.Shape.NoFrame)
        self.browser.document().setDocumentMargin(8)
        self.browser.setVisible(False)
        layout.addWidget(self.browser, 1)
        self.interim = QLabel()
        self.interim.setTextFormat(Qt.TextFormat.PlainText)
        self.interim.setWordWrap(True)
        self.interim.setVisible(False)
        layout.addWidget(self.interim)

    def set_palette(self, palette: Palette) -> None:
        self._palette = palette
        self.art.colors = palette
        self.art.update()
        self.interim.setStyleSheet(
            f"color: {palette.interim}; font-size: 15px; font-style: italic; padding: 4px 8px;"
        )

    def show_transcript(
        self,
        segments: list[Segment],
        *,
        interim: str,
        query: str,
        timestamps: bool,
        modes: bool,
        languages: bool,
        autoscroll: bool,
    ) -> None:
        palette = self._palette
        filtered = _filter(segments, query)
        self._matches = len(filtered)
        self.limit_note.setVisible(self._matches > 3000)
        blocks = 2 if timestamps or modes or languages else 1
        self.browser.document().setMaximumBlockCount(3000 * blocks)
        has_body = bool(filtered) or bool(query)
        self.empty.setVisible(not has_body)
        self.browser.setVisible(has_body)
        bar = self.browser.verticalScrollBar()
        follow = autoscroll and (bar.maximum() - bar.value() < 48 or self.browser.document().isEmpty())
        previous = bar.value()
        if has_body and palette is not None:
            if not filtered:
                body = f'<p style="color:{palette.muted};">No lines match that filter.</p>'
            else:
                visible = filtered[-3000:]
                parts = []
                for segment in visible:
                    parts.append(
                        _paragraph(
                            segment,
                            palette,
                            query=query,
                            timestamps=timestamps,
                            modes=modes,
                            languages=languages,
                        )
                    )
                body = "".join(parts)
            self.browser.setHtml(body)
            if follow:
                bar.setValue(bar.maximum())
            else:
                bar.setValue(min(previous, bar.maximum()))
        self.set_interim(interim, query)

    def append_line(self, segment, *, query="", timestamps, modes, languages, autoscroll):
        """Append without replacing the document or disrupting a text selection."""
        bar = self.browser.verticalScrollBar()
        previous = bar.value()
        follow = autoscroll and bar.maximum() - previous < 48
        self._matches += 1
        if self._matches == 3001:
            self.limit_note.show()
        cursor = QTextCursor(self.browser.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertBlock(QTextBlockFormat(), QTextCharFormat())
        cursor.insertHtml(_paragraph(segment, self._palette, query=query, timestamps=timestamps,
                                     modes=modes, languages=languages))
        bar.setValue(bar.maximum() if follow else previous)

    def set_interim(self, interim: str, query: str) -> None:
        show_interim = bool(interim.strip()) and (not query or query.casefold() in interim.casefold())
        self.interim.setVisible(show_interim)
        if show_interim:
            self.interim.setText("Live  " + interim.strip())


def displayed_text(segments: list[Segment], query: str) -> str:
    return "\n".join(segment.text.strip() for segment in _filter(segments, query) if segment.text.strip())


def _filter(segments: list[Segment], query: str) -> list[Segment]:
    needle = query.strip().casefold()
    if not needle:
        return list(segments)
    return [segment for segment in segments if needle in segment.text.casefold()]


def _paragraph(
    segment: Segment,
    palette: Palette,
    *,
    query: str,
    timestamps: bool,
    modes: bool,
    languages: bool,
) -> str:
    meta = []
    if timestamps:
        meta.append(f'<span style="color:{palette.faint};">{format_clock(segment.start)}</span>')
    if modes:
        if segment.mode == "file":
            meta.append(f'<span style="background-color:{palette.chip};color:{palette.accent};">&nbsp;File&nbsp;</span>')
        elif segment.mode == "pc":
            meta.append(
                f'<span style="background-color:{palette.teal_dim};color:{palette.teal};">&nbsp;PC&nbsp;</span>'
            )
        else:
            meta.append(
                f'<span style="background-color:{palette.mic_dim};color:{palette.mic};">&nbsp;Mic&nbsp;</span>'
            )
    if languages and segment.language:
        meta.append(
            f'<span style="background-color:{palette.chip};color:{palette.muted};">&nbsp;{html.escape(badge_code(segment.language))}&nbsp;</span>'
        )
    meta_html = " &nbsp; ".join(meta)
    text_html = _highlight(segment.text.strip(), query, palette)
    direction = "rtl" if is_rtl(segment.language) else "ltr"
    align = "right" if direction == "rtl" else "left"
    meta_block = f'<p style="margin:0 0 4px 0;">{meta_html}</p>' if meta_html else ""
    return (
        f"{meta_block}"
        f'<p dir="{direction}" align="{align}" style="margin:0 0 16px 0;font-size:16px;line-height:140%;">'
        f"{text_html}</p>"
    )


def _highlight(text: str, query: str, palette: Palette) -> str:
    if not query.strip():
        return html.escape(text).replace("\n", "<br/>")
    pattern = re.compile(re.escape(query.strip()), re.IGNORECASE)
    pieces = []
    last = 0
    for match in pattern.finditer(text):
        pieces.append(html.escape(text[last : match.start()]))
        pieces.append(
            f'<span style="background-color:{palette.highlight};">{html.escape(match.group())}</span>'
        )
        last = match.end()
    pieces.append(html.escape(text[last:]))
    return "".join(pieces).replace("\n", "<br/>")
