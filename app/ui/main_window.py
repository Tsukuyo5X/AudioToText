"""The live transcription window."""

from __future__ import annotations

import logging
import threading
import unicodedata
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.audio.devices import AudioDevice, list_devices
from app.audio.errors import empty_device_hint
from app.export.writers import copy_text, to_json, to_markdown, to_srt, to_txt, to_vtt
from app.paths import asset_path
from app.settings_store import load_settings, save_settings
from app.stt.compute import detect_compute
from app.stt.languages import get_language, language_label
from app.stt.models import DEFAULT_MODEL_ID, WHISPER_MODELS, get_model, is_installed
from app.stt.pipeline import Pipeline
from app.types import Segment
from app.ui.language_picker import LanguagePicker
from app.ui.model_controller import ModelController
from app.ui.model_dialog import ModelDialog
from app.ui.theme import Palette, apply_theme, set_windows_titlebar
from app.ui.transcript_view import TranscriptView, displayed_text
from app.ui.widgets import Banner, LevelMeter, SegmentedControl, StatusDot

log = logging.getLogger(__name__)

BY_LABEL = {spec.id: spec.label for spec in WHISPER_MODELS}
BY_LABEL["mms-1b-all"] = "MMS-1B"


class MainWindow(QMainWindow):
    devices_found = Signal(str, object, str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("AudioToText")
        self.setMinimumSize(980, 700)
        icon = asset_path("logo.svg")
        if icon.is_file():
            self.setWindowIcon(QIcon(str(icon)))
        self.settings = load_settings()
        self.palette: Palette = apply_theme(self._app(), self.settings["theme"])
        self.pipeline = Pipeline()
        self.models = ModelController()
        self.segments: list[Segment] = []
        self.interim = ""
        self._devices: list[AudioDevice] = []
        self._state = "idle"
        self._device_token = 0
        self._copied_timer = QTimer(self)
        self._copied_timer.setSingleShot(True)
        self._copied_timer.timeout.connect(self._reset_copy_label)
        self._build()
        self._bind()
        self._restore_geometry()
        self._apply_chrome()
        self.refresh_devices()
        self.meter.set_palette(self.palette)
        self.transcript.set_palette(self.palette)
        self._update_model_badge()
        self._set_controls()
        self._render()
        threading.Thread(target=self._detect_compute, name="compute-detect", daemon=True).start()

    def _app(self):
        from PySide6.QtWidgets import QApplication

        return QApplication.instance()

    def _build(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)
        root.addLayout(self._header())
        self.banner = Banner()
        root.addWidget(self.banner)
        root.addWidget(self._controls())
        root.addLayout(self._tools())
        self.transcript = TranscriptView()
        card = QFrame()
        card.setObjectName("card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(6, 6, 6, 6)
        card_layout.addWidget(self.transcript)
        root.addWidget(card, 1)
        root.addWidget(self._footer())
        self._sync_option_checks()

    def _header(self) -> QHBoxLayout:
        row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        title = QLabel("AudioToText")
        title.setObjectName("title")
        subtitle = QLabel("On-device speech to text. No account, no cloud.")
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        row.addLayout(title_box)
        row.addStretch(1)
        self.compute_chip = QPushButton("Detecting hardware…")
        self.compute_chip.setProperty("chip", True)
        self.compute_chip.setEnabled(False)
        row.addWidget(self.compute_chip)
        self.theme_button = QPushButton("Light mode" if self.settings["theme"] == "dark" else "Dark mode")
        self.theme_button.setProperty("role", "ghost")
        self.theme_button.clicked.connect(self._toggle_theme)
        row.addWidget(self.theme_button)
        models = QPushButton("Models")
        models.clicked.connect(self._open_models)
        row.addWidget(models)
        return row

    def _controls(self) -> QFrame:
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)

        top = QHBoxLayout()
        self.mode_switch = SegmentedControl([("pc", "PC Audio"), ("mic", "Microphone")])
        self.mode_switch.set_value(self.settings["mode"])
        top.addWidget(self.mode_switch, 0)
        top.addStretch(1)
        self.model_badge = QPushButton()
        self.model_badge.setProperty("chip", True)
        self.model_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_badge.clicked.connect(self._open_models)
        top.addWidget(self.model_badge)
        layout.addLayout(top)

        device_row = QHBoxLayout()
        self.device_box = QComboBox()
        self.device_box.setMinimumWidth(280)
        self.device_box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        device_row.addWidget(self.device_box, 1)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.clicked.connect(self.refresh_devices)
        device_row.addWidget(self.refresh_button)
        self.language_button = QPushButton(language_label(self.settings["language"]))
        self.language_button.setMinimumWidth(220)
        self.language_button.clicked.connect(self._open_languages)
        device_row.addWidget(self.language_button)
        layout.addLayout(device_row)

        action_row = QHBoxLayout()
        self.dot = StatusDot()
        action_row.addWidget(self.dot)
        self.start_button = QPushButton("Start")
        self.start_button.setProperty("role", "primary")
        self.start_button.clicked.connect(self._start_or_resume)
        self.pause_button = QPushButton("Pause")
        self.pause_button.clicked.connect(self._pause)
        self.stop_button = QPushButton("Stop")
        self.stop_button.setProperty("role", "danger")
        self.stop_button.clicked.connect(self._stop)
        action_row.addWidget(self.start_button)
        action_row.addWidget(self.pause_button)
        action_row.addWidget(self.stop_button)
        self.import_button = QPushButton("Transcribe file…")
        self.import_button.setToolTip("Open a local audio or video recording (Ctrl+O)")
        self.import_button.clicked.connect(self._choose_file)
        action_row.addWidget(self.import_button)
        self.meter = LevelMeter()
        action_row.addWidget(self.meter, 1)
        layout.addLayout(action_row)

        status_row = QHBoxLayout()
        self.status_label = QLabel("Ready")
        self.status_label.setObjectName("subtitle")
        status_row.addWidget(self.status_label)
        status_row.addStretch(1)
        layout.addLayout(status_row)
        return card

    def _tools(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.time_check = QCheckBox("Timestamps")
        self.mode_check = QCheckBox("Mode")
        self.lang_check = QCheckBox("Language")
        self.scroll_check = QCheckBox("Auto-scroll")
        for box in (self.time_check, self.mode_check, self.lang_check, self.scroll_check):
            box.toggled.connect(self._options_changed)
            row.addWidget(box)
        row.addStretch(1)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Filter transcript")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(260)
        self.search.textChanged.connect(lambda _text: self._on_search())
        row.addWidget(self.search)
        return row

    def _footer(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("footer")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 8, 12, 8)
        self.copy_button = QPushButton("Copy all")
        self.copy_button.clicked.connect(self._copy_all)
        self.clear_button = QPushButton("Clear")
        self.clear_button.clicked.connect(self._clear)
        self.save_button = QPushButton("Save")
        self.save_menu = QMenu(self)
        for label, kind in (("Text (.txt)", "txt"), ("Markdown (.md)", "md"), ("SubRip (.srt)", "srt"),
                            ("WebVTT (.vtt)", "vtt"), ("JSON (.json)", "json")):
            action = QAction(label, self)
            action.triggered.connect(lambda checked=False, value=kind: self._export(value))
            self.save_menu.addAction(action)
        self.save_button.setMenu(self.save_menu)
        row.addWidget(self.copy_button)
        row.addWidget(self.clear_button)
        row.addWidget(self.save_button)
        row.addStretch(1)
        self.count_label = QLabel()
        self.count_label.setObjectName("subtitle")
        row.addWidget(self.count_label)
        return bar

    def _bind(self) -> None:
        self.devices_found.connect(self._show_devices)
        self.mode_switch.changed.connect(self._mode_changed)
        self.pipeline.level_changed.connect(self.meter.set_level)
        self.pipeline.interim_text.connect(self._on_interim)
        self.pipeline.segment_ready.connect(self._on_segment)
        self.pipeline.status_changed.connect(self._on_status)
        self.pipeline.error_occurred.connect(lambda text: self.banner.set_message("error", text))
        self.pipeline.notice.connect(lambda text: self.banner.set_message("warning", text))
        self.pipeline.session_ended.connect(self._on_session_ended)
        self.pipeline.compute_changed.connect(self._set_compute_label)
        self.models.notice.connect(self.banner.set_message)
        self.models.changed.connect(self._update_model_badge)
        meter_timer = QTimer(self)
        meter_timer.timeout.connect(self.meter.tick)
        meter_timer.start(33)
        open_shortcut = QShortcut(QKeySequence.StandardKey.Open, self)
        open_shortcut.activated.connect(self.import_button.click)
        find_shortcut = QShortcut(QKeySequence("Ctrl+F"), self)
        find_shortcut.activated.connect(self.search.setFocus)
        copy_shortcut = QShortcut(QKeySequence("Ctrl+Shift+C"), self)
        copy_shortcut.activated.connect(self._copy_all)

    def _sync_option_checks(self) -> None:
        boxes = (self.time_check, self.mode_check, self.lang_check, self.scroll_check)
        for box in boxes:
            box.blockSignals(True)
        self.time_check.setChecked(bool(self.settings["show_timestamps"]))
        self.mode_check.setChecked(bool(self.settings["show_mode"]))
        self.lang_check.setChecked(bool(self.settings["show_language"]))
        self.scroll_check.setChecked(bool(self.settings["autoscroll"]))
        for box in boxes:
            box.blockSignals(False)

    def _apply_chrome(self) -> None:
        self.palette = apply_theme(self._app(), self.settings["theme"])
        set_windows_titlebar(self, self.settings["theme"])
        self.meter.set_palette(self.palette)
        self.transcript.set_palette(self.palette)
        self.theme_button.setText("Light mode" if self.settings["theme"] == "dark" else "Dark mode")
        self._render()

    def _toggle_theme(self) -> None:
        self.settings["theme"] = "light" if self.settings["theme"] == "dark" else "dark"
        self._apply_chrome()
        self._save()

    def _detect_compute(self) -> None:
        info = detect_compute()
        self.models.set_compute(info)
        self.pipeline.compute_changed.emit(info.label)

    def _set_compute_label(self, label: str) -> None:
        self.compute_chip.setText(label)

    def refresh_devices(self) -> None:
        if self._state not in {"idle"}:
            return
        mode = self.settings["mode"]
        self._device_token += 1
        token = self._device_token
        self._devices = []
        self.device_box.clear()
        self.device_box.addItem("Looking for devices…", None)
        self.refresh_button.setEnabled(False)

        def work() -> None:
            devices, error = list_devices(mode)
            if token != self._device_token:
                return
            self.devices_found.emit(mode, devices, error or "")

        threading.Thread(target=work, daemon=True).start()

    def _show_devices(self, mode: str, devices: list[AudioDevice], error: str) -> None:
        self.refresh_button.setEnabled(self._state == "idle")
        if mode != self.settings["mode"]:
            return
        self._devices = list(devices)
        self.device_box.blockSignals(True)
        self.device_box.clear()
        if not self._devices and self._state != "idle":
            self.device_box.addItem("No devices found", None)
        elif not self._devices:
            self.device_box.addItem("No devices found", None)
            hint = error or empty_device_hint(mode, _platform())
            self.banner.set_message("warning", hint)
        else:
            if error:
                self.banner.set_message("info", error)
            saved = self.settings["device_pc" if mode == "pc" else "device_mic"]
            saved_index = None
            default_index = 0
            for index, device in enumerate(self._devices):
                self.device_box.addItem(device.name, device.id)
                if device.is_default:
                    default_index = index
                if saved and device.id == saved:
                    saved_index = index
            self.device_box.setCurrentIndex(default_index if saved_index is None else saved_index)
        self.device_box.blockSignals(False)

    def _mode_changed(self, mode: str) -> None:
        if mode == self.settings["mode"]:
            return
        self.settings["mode"] = mode
        self._save()
        self.refresh_devices()

    def _current_device(self) -> AudioDevice | None:
        device_id = self.device_box.currentData()
        for device in self._devices:
            if device.id == device_id:
                return device
        return self._devices[0] if self._devices else None

    def _choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Transcribe recording", "",
            "Recordings (*.wav *.mp3 *.m4a *.ogg *.opus *.aac *.flac *.mp4 *.mkv *.webm *.mov *.avi);;All files (*)",
        )
        if not path:
            return
        if self.segments and QMessageBox.question(
            self, "Append recording?",
            "Append this file after the current transcript? For subtitles starting at zero, cancel and clear the transcript first.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        ) != QMessageBox.StandardButton.Yes:
            return
        self._start_or_resume(recording=Path(path))

    def _start_or_resume(self, *, recording: Path | None = None) -> None:
        if self._state == "paused":
            self._state = "listening"
            self._set_controls()
            self.pipeline.resume()
            return
        if self._state != "idle":
            return
        device = self._current_device()
        if device is None and recording is None:
            self.banner.set_message("error", empty_device_hint(self.settings["mode"], _platform()))
            return
        if self.settings["backend"] == "mms" and self.settings["language"] == "auto":
            self.banner.set_message(
                "warning",
                "MMS needs a language. Choose one from the language list, or switch back to a Whisper model for auto-detect.",
            )
            return
        kind = self.models.kind_for(self.settings["backend"])
        model_id = self.settings["model_id"]
        if not is_installed(model_id, kind):
            label = BY_LABEL.get(model_id, model_id)
            self.banner.set_message(
                "info",
                f"{label} is not on this computer yet. Download it in Models, or choose a smaller one. "
                "Large v3 Turbo is the recommended balance of speed and accuracy.",
            )
            self._open_models()
            return
        if recording is None:
            key = "device_pc" if self.settings["mode"] == "pc" else "device_mic"
            self.settings[key] = device.id
            self._save()
        elif not self.segments:
            self.pipeline.reset_clock()
        self.banner.clear_message()
        self._state = "loading"
        self._set_controls()
        self.status_label.setText("Loading speech model…")
        self.pipeline.set_language(self.settings["language"])
        self.pipeline.start(
            None if recording else device,
            "file" if recording else self.settings["mode"],
            model_id,
            self.settings["backend"],
            self.settings["language"],
            recording=recording,
        )

    def _pause(self) -> None:
        if self._state != "listening":
            return
        self._state = "paused"
        self._set_controls()
        self.status_label.setText("Paused")
        self.pipeline.pause()

    def _stop(self) -> None:
        if self._state not in {"listening", "paused", "loading", "file"}:
            return
        self._state = "stopping"
        self._set_controls()
        self.status_label.setText("Stopping…")
        self.pipeline.stop()

    def _on_status(self, text: str) -> None:
        if self._state == "stopping":
            return
        if text.startswith("Transcribing file"):
            self._state = "file"
        self.status_label.setText(text)
        if text.startswith("Loading") or text.startswith("Preparing"):
            self._state = "loading"
        elif text == "Listening":
            self._state = "listening"
        elif text == "Paused":
            self._state = "paused"
        elif text.startswith("Stopping"):
            self._state = "stopping"
        self._set_controls()

    def _on_session_ended(self) -> None:
        self._state = "idle"
        self.interim = ""
        if self.status_label.text() in {"Stopping…", "Listening", "Paused", "Loading speech model…", "Preparing voice detection…"}:
            self.status_label.setText("Ready")
        self._set_controls()
        self._render()

    def _on_interim(self, text: str) -> None:
        self.interim = text
        self.transcript.set_interim(text, self.search.text())

    def _on_segment(self, segment: Segment) -> None:
        self.segments.append(segment)
        self.interim = ""
        if self.search.text().strip() or not 1 < len(self.segments) <= 3000:
            self._render()
            return
        self.transcript.set_interim("", "")
        self.transcript.append_line(
            segment, timestamps=self.time_check.isChecked(), modes=self.mode_check.isChecked(),
            languages=self.lang_check.isChecked(), autoscroll=self.scroll_check.isChecked(),
        )
        line = segment.text.strip()
        self._words += _word_count(line)
        self._chars += len(line) + 1
        self.count_label.setText(f"{self._words} words · {self._chars} characters")

    def _set_controls(self) -> None:
        idle = self._state == "idle"
        listening = self._state == "listening"
        paused = self._state == "paused"
        loading = self._state == "loading"
        self.import_button.setEnabled(idle)
        self.clear_button.setEnabled(idle)
        self.mode_switch.set_enabled(idle)
        self.device_box.setEnabled(idle)
        self.refresh_button.setEnabled(idle)
        self.start_button.setEnabled(idle or paused)
        self.start_button.setText("Resume" if paused else "Loading…" if loading else "Start")
        self.pause_button.setEnabled(listening)
        self.stop_button.setEnabled(listening or paused or loading or self._state == "file")
        if listening:
            self.dot.set_color(self.palette.teal)
        elif paused:
            self.dot.set_color(self.palette.warning)
        elif loading or self._state == "file":
            self.dot.set_color(self.palette.accent)
        else:
            self.dot.set_color(self.palette.faint)

    def _open_languages(self) -> None:
        picker = LanguagePicker(
            self.settings["language"],
            list(self.settings["pinned_languages"]),
            list(self.settings["recent_languages"]),
            self,
        )
        picker.chosen.connect(self._set_language)
        picker.pins_changed.connect(self._set_pins)
        point = self.language_button.mapToGlobal(self.language_button.rect().bottomLeft())
        picker.move(point)
        picker.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._language_picker = picker
        picker.show()

    def _set_language(self, code: str) -> None:
        self.settings["language"] = code
        if code != "auto":
            recent = [code, *[item for item in self.settings["recent_languages"] if item != code]]
            self.settings["recent_languages"] = [
                item for item in recent if item not in self.settings["pinned_languages"]
            ][:6]
        self.language_button.setText(language_label(code))
        self.pipeline.set_language(code)
        self._save()

    def _set_pins(self, codes: list[str]) -> None:
        self.settings["pinned_languages"] = list(codes)
        self._save()

    def _open_models(self) -> None:
        dialog = ModelDialog(self.models, self.settings["model_id"], self.settings["backend"], self)
        dialog.use_requested.connect(self._set_model)
        dialog.exec()
        self._update_model_badge()

    def _set_model(self, model_id: str, backend: str) -> None:
        self.settings["model_id"] = model_id
        self.settings["backend"] = backend
        self._save()
        self._update_model_badge()
        if self._state != "idle":
            self.banner.set_message("info", "The new model will load the next time you press Start.")

    def _update_model_badge(self) -> None:
        model_id = self.settings["model_id"]
        try:
            label = get_model(model_id).label if self.settings["backend"] == "whisper" else "MMS-1B"
        except KeyError:
            label = model_id
        kind = self.models.kind_for(self.settings["backend"])
        ready = is_installed(model_id, kind)
        self.model_badge.setText(label if ready else f"{label} · download")
        self.model_badge.setProperty("warn", not ready)
        self.model_badge.style().unpolish(self.model_badge)
        self.model_badge.style().polish(self.model_badge)

    def _options_changed(self) -> None:
        self.settings["show_timestamps"] = self.time_check.isChecked()
        self.settings["show_mode"] = self.mode_check.isChecked()
        self.settings["show_language"] = self.lang_check.isChecked()
        self.settings["autoscroll"] = self.scroll_check.isChecked()
        self._save()
        self._render()

    def _render(self) -> None:
        self.transcript.show_transcript(
            self.segments,
            interim=self.interim,
            query=self.search.text(),
            timestamps=self.time_check.isChecked(),
            modes=self.mode_check.isChecked(),
            languages=self.lang_check.isChecked(),
            autoscroll=self.scroll_check.isChecked(),
        )
        self._update_counts()

    def _on_search(self) -> None:
        self._render()

    def _visible_segments(self) -> list[Segment]:
        query = self.search.text().strip().casefold()
        if not query:
            return list(self.segments)
        return [segment for segment in self.segments if query in segment.text.casefold()]

    def _copy_all(self) -> None:
        segments = self._visible_segments()
        if not segments:
            return
        text = copy_text(
            segments,
            timestamps=self.time_check.isChecked(),
            modes=self.mode_check.isChecked(),
            languages=self.lang_check.isChecked(),
        )
        self._app().clipboard().setText(text)
        self.copy_button.setText("Copied!")
        self._copied_timer.start(1600)

    def _reset_copy_label(self) -> None:
        self.copy_button.setText("Copy all")

    def _clear(self) -> None:
        if not self.segments and not self.interim:
            return
        answer = QMessageBox.question(
            self,
            "Clear transcript",
            "Clear the entire transcript? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.segments.clear()
        self.interim = ""
        self.pipeline.reset_clock()
        self._render()

    def _export(self, kind: str) -> None:
        segments = self._visible_segments()
        if not segments:
            self.banner.set_message("info", "There is nothing to export yet.")
            return
        filters = {
            "txt": "Text (*.txt)",
            "md": "Markdown (*.md)",
            "srt": "SubRip (*.srt)",
            "vtt": "WebVTT (*.vtt)",
            "json": "JSON (*.json)",
        }
        stamp = _stamp()
        path, _selected = QFileDialog.getSaveFileName(
            self,
            "Export transcript",
            str(Path.home() / f"transcript-{stamp}.{kind}"),
            filters[kind],
        )
        if not path:
            return
        if not path.lower().endswith(f".{kind}"):
            path += f".{kind}"
        body = {"txt": to_txt, "md": to_markdown, "srt": to_srt, "vtt": to_vtt, "json": to_json}[kind](segments)
        try:
            Path(path).write_text(body, encoding="utf-8")
        except OSError as exc:
            self.banner.set_message("error", f"Could not save transcript. {exc}")
            return
        self.banner.set_message("success", f"Saved {Path(path).name}")

    def _update_counts(self) -> None:
        text = displayed_text(self._visible_segments(), "")
        self._words = words = _word_count(text)
        self._chars = chars = len(text)
        shown = len(self._visible_segments())
        total = len(self.segments)
        if self.search.text().strip() and total != shown:
            self.count_label.setText(f"{words} words · {chars} characters · {shown} of {total} lines")
        else:
            self.count_label.setText(f"{words} words · {chars} characters")

    def _save(self) -> None:
        save_settings(self.settings)

    def _restore_geometry(self) -> None:
        geometry = self.settings.get("geometry")
        if isinstance(geometry, list) and len(geometry) == 4:
            x, y, width, height = geometry
            if width >= 900 and height >= 640:
                self.setGeometry(int(x), int(y), int(width), int(height))
                return
        self.resize(1140, 800)

    def closeEvent(self, event) -> None:
        self.hide()
        geometry = self.geometry()
        self.settings["geometry"] = [geometry.x(), geometry.y(), geometry.width(), geometry.height()]
        self._save()
        self.pipeline.shutdown()
        event.accept()


def _platform() -> str:
    import sys

    return sys.platform


def _stamp() -> str:
    import time

    return time.strftime("%Y%m%d-%H%M%S")


def _word_count(text: str) -> int:
    if not text.strip():
        return 0
    count = 0
    token: list[str] = []

    def flush() -> None:
        nonlocal count
        if any(unicodedata.category(char).startswith(("L", "N")) for char in token):
            count += 1
        token.clear()

    for char in text:
        if _is_unspaced(char):
            flush()
            count += 1
        elif char.isspace():
            flush()
        else:
            token.append(char)
    flush()
    return count


def _is_unspaced(char: str) -> bool:
    code = ord(char)
    return (
        0x3400 <= code <= 0x4DBF
        or 0x4E00 <= code <= 0x9FFF
        or 0x3040 <= code <= 0x30FF
        or 0xAC00 <= code <= 0xD7AF
        or 0x0E00 <= code <= 0x0E7F
    )
