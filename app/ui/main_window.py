"""The live transcription window."""

from __future__ import annotations

import logging
import threading
import time
import unicodedata
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QWidgetAction,
    QSizePolicy,
    QCheckBox,
    QScrollArea,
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
from app.stt.languages import language_label
from app.stt.models import WHISPER_MODELS, get_model, is_installed
from app.stt.pipeline import Pipeline
from app.types import Segment
from app.ui.icons import button, icon
from app.ui.language_picker import LanguagePicker
from app.ui.model_controller import ModelController
from app.ui.model_dialog import ModelDialog
from app.ui.theme import Palette, apply_theme, set_windows_titlebar
from app.ui.transcript_view import TranscriptView, displayed_text
from app.ui.widgets import Banner, LevelMeter, SegmentedControl, StatusDot

log = logging.getLogger(__name__)

BY_LABEL = {spec.id: spec.label for spec in WHISPER_MODELS}
BY_LABEL["mms-1b-all"] = "MMS-1B"


class DeviceBox(QComboBox):
    def paintEvent(self, event):
        from PySide6.QtWidgets import QStyle, QStyleOptionComboBox, QStylePainter

        painter = QStylePainter(self)
        option = QStyleOptionComboBox()
        self.initStyleOption(option)
        option.currentText = self.fontMetrics().elidedText(
            self.currentText(), Qt.ElideRight, self.width() - 58
        )
        painter.drawComplexControl(QStyle.CC_ComboBox, option)
        painter.drawControl(QStyle.CE_ComboBoxLabel, option)


class MainWindow(QMainWindow):
    hardware_found = Signal(object)
    devices_found = Signal(str, object, str)

    def __init__(self):
        super().__init__()
        from app import __version__
        self.setWindowTitle(f"AudioToText {__version__}")
        self.setMinimumSize(810, 590)
        icon = asset_path("logo.svg")
        if icon.is_file():
            self.setWindowIcon(QIcon(str(icon)))
        self.settings = load_settings()
        self.palette: Palette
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
        self._update_model_badge()
        threading.Thread(target=self._detect_compute, name="compute-detect", daemon=True).start()

    def _app(self):
        from PySide6.QtWidgets import QApplication

        return QApplication.instance()

    def _build(self):
        self.setAcceptDrops(True)
        root = QVBoxLayout()
        root.setSpacing(0)
        root.setContentsMargins(0, 0, 0, 0)
        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)
        top = self._panel(root, "top", 22, 10)
        self.logo = QLabel()
        top.addWidget(self.logo)
        top.addWidget(QLabel("AudioToText", objectName="title"))
        top.addStretch()
        self.lock = QLabel()
        top.addWidget(self.lock)
        top.addWidget(QLabel("On-device processing", objectName="subtitle"))
        top.addSpacing(12)
        models = button("layers", " Models")
        models.clicked.connect(self._open_models)
        top.addWidget(models)
        self.theme_button = button("sun", "", "Light mode", "ghost")
        self.theme_button.clicked.connect(self._toggle_theme)
        top.addWidget(self.theme_button)
        self.banner = Banner()
        root.addWidget(self.banner)

        workspace = QHBoxLayout()
        workspace.setSpacing(0)
        root.addLayout(workspace, 1)
        rail = QFrame(objectName="side")
        sidebar = QScrollArea()
        sidebar.setWidgetResizable(True)
        sidebar.setWidget(rail)
        sidebar.setFixedWidth(318)
        sidebar.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        workspace.addWidget(sidebar)
        side = QVBoxLayout(rail)
        side.setContentsMargins(21, 18, 21, 14)
        side.setSpacing(8)
        side.addWidget(QLabel("Audio source", objectName="heading"))
        self.mode_switch = SegmentedControl([("pc", " PC audio"), ("mic", " Microphone")])
        self.mode_switch.set_value(self.settings["mode"])
        side.addWidget(self.mode_switch)
        device_row = QHBoxLayout()
        self.device_box = DeviceBox()
        self.device_box.setAccessibleName("Audio device")
        self.device_box.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.device_box.currentIndexChanged.connect(
            lambda i: self.device_box.setToolTip(self.device_box.itemData(i, Qt.ToolTipRole) or "")
        )
        device_row.addWidget(self.device_box, 1)
        self.refresh_button = button("refresh", "", "Refresh devices")
        self.refresh_button.clicked.connect(self.refresh_devices)
        device_row.addWidget(self.refresh_button)
        side.addLayout(device_row)
        self.vocals = QCheckBox("Music / vocals")
        self.vocals.setChecked(bool(self.settings.get("vocals", False)))
        self.vocals.setToolTip("Include singing that speech detection can miss. Instrumental sections may produce incorrect words.")
        self.vocals.toggled.connect(self._set_vocals)
        side.addWidget(self.vocals)

        side.addSpacing(9)
        rule = QFrame(objectName="rule")
        rule.setFixedHeight(1)
        side.addWidget(rule)
        side.addSpacing(9)
        side.addWidget(QLabel("Transcription", objectName="heading"))
        self.language_button = button("globe", " " + language_label(self.settings["language"]), role="field")
        self.language_button.clicked.connect(self._open_languages)
        self.model_badge = button("layers", " Model", role="field")
        self.model_badge.clicked.connect(self._open_models)
        self.arrows = []
        for name, field in (("Language", self.language_button), ("Speech model", self.model_badge)):
            field.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            label = QLabel(name, objectName="subtitle")
            label.setBuddy(field)
            side.addWidget(label)
            side.addWidget(field)
            self._arrow(field)
        self._arrow(self.device_box)
        side.addWidget(QLabel("Transcription speed", objectName="subtitle"))
        self.speed = SegmentedControl([("balanced", "Balanced"), ("fast", " Fast")])
        self.speed.set_value("fast" if self.settings.get("fast") else "balanced")
        self.speed.setToolTip(
            "Balanced checks more possible phrases. Fast uses one and may be less accurate."
        )
        self.speed.changed.connect(self._set_speed)
        side.addWidget(self.speed)
        self.speed_hint = QLabel(objectName="hint")
        self.speed_hint.setWordWrap(True)
        side.addWidget(self.speed_hint)
        side.addStretch()
        hardware = QHBoxLayout()
        self.cpu_icon = QLabel()
        hardware.addWidget(self.cpu_icon)
        self.compute_chip = QLabel("Detecting hardware…", objectName="hint")
        self.compute_chip.setWordWrap(True)
        hardware.addWidget(self.compute_chip, 1)
        side.addLayout(hardware)

        page = QVBoxLayout()
        page.setSpacing(0)
        workspace.addLayout(page, 1)
        tools = self._panel(page, "tools", 24, 14)
        tools.addWidget(QLabel("Transcript", objectName="title"))
        tools.addStretch()
        self.search = QLineEdit()
        self.search.setAccessibleName("Search transcript")
        self.search.setPlaceholderText("Search transcript")
        self.search.setClearButtonEnabled(True)
        self.search.setMaximumWidth(220)
        self.search.setMinimumWidth(96)
        self.search_action = self.search.addAction(QIcon(), QLineEdit.LeadingPosition)
        tools.addWidget(self.search)
        display = button("filter", "", "Transcript display options")
        menu = QMenu(display)
        self.time_check = QCheckBox("Timestamps")
        self.mode_check = QCheckBox("Audio source")
        self.lang_check = QCheckBox("Language")
        self.scroll_check = QCheckBox("Auto-scroll")
        self._sync_option_checks()
        for box in (self.time_check, self.mode_check, self.lang_check, self.scroll_check):
            item = QWidgetAction(menu)
            item.setDefaultWidget(box)
            menu.addAction(item)
            box.toggled.connect(self._options_changed)
        display.setMenu(menu)
        tools.addWidget(display)
        self.transcript = TranscriptView()
        self.transcript.browser.setAccessibleName("Transcript")
        self.transcript.browser.setAcceptDrops(False)
        self.transcript.setContentsMargins(10, 0, 10, 0)
        page.addWidget(self.transcript, 1)
        self.import_button = button("upload", " Transcribe file", "Open audio or video (Ctrl+O)")
        self.import_button.clicked.connect(self._choose_file)
        self.transcript.empty.layout().insertSpacing(4, 10)
        self.transcript.empty.layout().insertWidget(5, self.import_button, 0, Qt.AlignCenter)

        footer = self._panel(page, "footer", 20, 12)
        self.count_label = QLabel(objectName="hint")
        self.count_label.setWordWrap(True)
        footer.addWidget(self.count_label, 1)
        self.more_file = button("upload", "", "Append recording (Ctrl+O)", "ghost")
        self.more_file.clicked.connect(self._choose_file)
        self.clear_button = button("trash", "", "Clear transcript", "ghost")
        self.clear_button.clicked.connect(self._clear)
        self.copy_button = button("copy", " Copy all")
        self.copy_button.clicked.connect(self._copy_all)
        self.save_button = button("save", " Export")
        self.save_menu = QMenu(self)
        for name, ext in (
            ("Text", "txt"),
            ("Markdown", "md"),
            ("SubRip", "srt"),
            ("WebVTT", "vtt"),
            ("JSON", "json"),
        ):
            self.save_menu.addAction(f"{name}  (.{ext})").triggered.connect(
                lambda checked=False, kind=ext: self._export(kind)
            )
        self.save_button.setMenu(self.save_menu)
        for b in (self.more_file, self.clear_button, self.copy_button, self.save_button):
            footer.addWidget(b)

        console = self._panel(root, "console", 24, 18)
        self.dot = StatusDot()
        console.addWidget(self.dot)
        self.status_label = QLabel("Ready", objectName="label")
        console.addWidget(self.status_label)
        console.addSpacing(12)
        self.elapsed = QLabel("00:00:00", objectName="time")
        console.addWidget(self.elapsed)
        console.addSpacing(16)
        self.meter = LevelMeter()
        console.addWidget(self.meter, 1)
        console.addSpacing(16)
        self.start_button = button(
            "play", " Start capture", "Start or resume capture (Ctrl+Enter)", "primary"
        )
        self.start_button.setMinimumWidth(152)
        self.pause_button = button("pause", "", "Pause capture (Ctrl+Enter)")
        self.stop_button = button("stop", "", "Stop (Ctrl+Shift+Enter)")
        self.start_button.clicked.connect(self._start_or_resume)
        self.pause_button.clicked.connect(self._pause)
        self.stop_button.clicked.connect(self._stop)
        for b in (self.start_button, self.pause_button, self.stop_button):
            console.addWidget(b)

    @staticmethod
    def _panel(parent, name, x, y):
        panel = QFrame(objectName=name)
        parent.addWidget(panel)
        row = QHBoxLayout(panel)
        row.setSpacing(10)
        row.setContentsMargins(x, y, x, y)
        return row

    def _arrow(self, widget):
        arrow = QLabel(widget)
        arrow.setAttribute(Qt.WA_TransparentForMouseEvents)
        layout = QHBoxLayout(widget)
        layout.setContentsMargins(0, 0, 10, 0)
        layout.addStretch()
        layout.addWidget(arrow)
        self.arrows.append(arrow)

    def _set_speed(self, value):
        self.settings["fast"] = value == "fast"
        self._update_speed()
        self._save()

    def _update_speed(self):
        supported = self.settings["backend"] == "whisper" and self.models.kind_for("whisper") == "ct2"
        self.speed.set_enabled(supported and self._state == "idle")
        if not supported:
            hint = "This engine controls its own speed."
        elif self.speed.value() == "fast":
            hint = "Faster results with a potential loss of accuracy."
        else:
            hint = "Checks more alternatives for accuracy."
        self.speed_hint.setText(hint)

    def _set_vocals(self, checked):
        self.settings["vocals"] = checked
        self._save()

    def _elapsed(self):
        if self._state == "listening" and self.settings["mode"] == "pc":
            now = time.monotonic()
            if now - self.pipeline.last_signal > 2:
                hint = "No audio detected. Check the playback device."
            elif now - self.pipeline.last_speech > 2:
                hint = ("Audio detected. Waiting for louder audio." if self.vocals.isChecked()
                        else "Audio detected. For singing, stop and enable Music / vocals.")
            else:
                hint = "Listening for words…"
            self.transcript.detail.setText(hint)
        t = int(self.pipeline.clock.now())
        self.elapsed.setText(f"{t // 3600:02d}:{t // 60 % 60:02d}:{t % 60:02d}")

    def _actions(self):
        have = bool(self.segments)
        idle = self._state == "idle"
        self.import_button.setEnabled(idle)
        self.more_file.setVisible(have)
        self.more_file.setEnabled(idle)
        self.clear_button.setEnabled(have and idle)
        self.copy_button.setEnabled(have)
        self.save_button.setEnabled(have)

    def _drop_path(self, event):
        urls = event.mimeData().urls()
        if self._state == "idle" and len(urls) == 1 and urls[0].isLocalFile():
            return urls[0].toLocalFile()

    def dragEnterEvent(self, event):
        if self._drop_path(event):
            event.acceptProposedAction()

    def dropEvent(self, event):
        path = self._drop_path(event)
        if path:
            event.acceptProposedAction()
            self._open_recording(path)

    def _bind(self) -> None:
        self.hardware_found.connect(self.models.set_compute)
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
        self.meter_timer = QTimer(self, interval=50)
        self.meter_timer.timeout.connect(self.meter.tick)
        self.elapsed_timer = QTimer(self, interval=250)
        self.elapsed_timer.timeout.connect(self._elapsed)
        self.filter_timer = QTimer(self, interval=100, singleShot=True)
        self.filter_timer.timeout.connect(self._on_search)
        self.search.textChanged.connect(lambda _: self.filter_timer.start())
        QShortcut(QKeySequence("Ctrl+Return"), self).activated.connect(
            lambda: self._pause() if self._state == "listening" else self.start_button.click()
        )
        QShortcut(QKeySequence("Ctrl+Shift+Return"), self).activated.connect(self.stop_button.click)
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
        p = self.palette
        light = p.name == "light"
        self.theme_button.setProperty("glyph", "moon" if light else "sun")
        self.theme_button.setToolTip("Dark mode" if light else "Light mode")
        self.theme_button.setAccessibleName(self.theme_button.toolTip())
        self.logo.setPixmap(icon("wave", p.teal).pixmap(31, 31))
        self.cpu_icon.setPixmap(icon("chip", p.teal).pixmap(18, 18))
        self.lock.setPixmap(icon("lock", p.teal).pixmap(16, 16))
        self.search_action.setIcon(icon("search", p.faint))
        for arrow in self.arrows:
            arrow.setPixmap(icon("down", p.muted).pixmap(16, 16))
        for b in self.findChildren(QPushButton):
            if glyph := b.property("glyph"):
                ic = icon(glyph, p.on_accent if b is self.start_button else p.muted)
                if b.isCheckable():
                    ic.addPixmap(icon(glyph, p.teal).pixmap(36, 36), QIcon.Normal, QIcon.On)
                b.setIcon(ic)
        self._display_language(self.settings["language"])
        self._set_controls()
        self._render()

    def _toggle_theme(self) -> None:
        self.settings["theme"] = "light" if self.settings["theme"] == "dark" else "dark"
        self._apply_chrome()
        self._save()

    def _detect_compute(self) -> None:
        info = detect_compute()
        self.hardware_found.emit(info)
        self.pipeline.compute_changed.emit(info.label)

    def _set_compute_label(self, label: str) -> None:
        self.compute_chip.setText(label)
        self._update_speed()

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
                self.device_box.setItemData(index, device.name, Qt.ToolTipRole)
                if device.is_default:
                    default_index = index
                if saved and device.id == saved:
                    saved_index = index
            self.device_box.setCurrentIndex(default_index if saved_index is None else saved_index)
        self.device_box.blockSignals(False)
        self.device_box.setToolTip(self.device_box.currentData(Qt.ToolTipRole) or "")

    def _mode_changed(self, mode: str) -> None:
        if mode == self.settings["mode"]:
            return
        self.settings["mode"] = mode
        self.vocals.setVisible(mode == "pc")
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
            self,
            "Transcribe recording",
            "",
            "Recordings (*.wav *.mp3 *.m4a *.ogg *.opus *.aac *.flac *.mp4 *.mkv *.webm *.mov *.avi);;All files (*)",
        )
        self._open_recording(path)

    def _open_recording(self, path):
        if not path:
            return
        if (
            self.segments
            and QMessageBox.question(
                self,
                "Append recording?",
                "Append this file after the current transcript? For subtitles starting at zero, cancel and clear the transcript first.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            != QMessageBox.StandardButton.Yes
        ):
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
        self.pipeline.vocals = self.vocals.isChecked()
        self.pipeline.fast = self.speed.value() == "fast" and self.settings["backend"] == "whisper"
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
            if self._state == "file":
                self.status_label.setText(text)
                return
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
        if self.status_label.text() in {
            "Stopping…",
            "Listening",
            "Paused",
            "Loading speech model…",
            "Preparing voice detection…",
        }:
            self.status_label.setText("Ready")
        self._set_controls()
        self.transcript.set_interim("", "")

    def _on_interim(self, text: str) -> None:
        self.interim = text
        self.transcript.set_interim(text, self.search.text())

    def _on_segment(self, segment: Segment) -> None:
        self.segments.append(segment)
        if len(self.segments) == 1:
            self._actions()
        self.interim = ""
        if self.filter_timer.isActive() or len(self.segments) == 1:
            self._render()
            return
        query = self.search.text().strip()
        if query.casefold() not in segment.text.casefold():
            self.transcript.set_interim("", "")
            self._count_label()
            return
        if self._shown == 0:
            self._render()
            return
        self.transcript.set_interim("", "")
        self.transcript.append_line(
            segment,
            query=query,
            timestamps=self.time_check.isChecked(),
            modes=self.mode_check.isChecked(),
            languages=self.lang_check.isChecked(),
            autoscroll=self.scroll_check.isChecked(),
        )
        line = segment.text.strip()
        self._words += _word_count(line)
        self._chars += len(line) + 1
        self._shown += 1
        self._count_label()

    def _set_controls(self) -> None:
        idle = self._state == "idle"
        listening = self._state == "listening"
        paused = self._state == "paused"
        loading = self._state == "loading"
        self._actions()
        self._update_speed()
        self.elapsed.setVisible(self._state != "file")
        if listening:
            self.meter_timer.start()
            self.elapsed_timer.start()
        else:
            self.meter_timer.stop()
            self.elapsed_timer.stop()
            self.meter.reset()
        self._elapsed()
        state_copy = {
            "idle": ("Ready to transcribe", "Start live capture or drop an audio or video file here."),
            "listening": ("Listening…", "Your transcript will appear as you speak or play audio."),
            "paused": ("Capture paused", "Resume to continue the session."),
            "file": ("Transcribing recording…", "Completed phrases will appear here."),
            "stopping": ("Finishing up…", "Processing the last phrase."),
            "loading": ("Preparing transcription…", "Loading your local speech model."),
        }
        heading, detail = state_copy[self._state]
        self.transcript.heading.setText(heading)
        self.transcript.detail.setText(detail)
        self.import_button.setVisible(idle)
        self.transcript.art.setVisible(idle or self._state == "listening")
        self.vocals.setVisible(self.settings["mode"] == "pc")
        self.vocals.setEnabled(idle)
        self.mode_switch.set_enabled(idle)
        self.device_box.setEnabled(idle)
        self.refresh_button.setEnabled(idle)
        self.start_button.setEnabled(idle or paused)
        self.start_button.setText(" Resume" if paused else " Loading…" if loading else " Start capture")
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
        screen = self.screen().availableGeometry()
        point.setY(min(max(screen.top(), point.y()), screen.bottom() - picker.height()))
        point.setX(min(max(screen.left(), point.x()), screen.right() - picker.width()))
        picker.move(point)
        picker.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self._language_picker = picker
        picker.show()

    def _display_language(self, code):
        title = language_label(code)
        self.language_button.setToolTip(title)
        self.language_button.setText(
            " " + self.language_button.fontMetrics().elidedText(title, Qt.ElideRight, 193)
        )

    def _set_language(self, code: str) -> None:
        self.settings["language"] = code
        if code != "auto":
            recent = [code, *[item for item in self.settings["recent_languages"] if item != code]]
            self.settings["recent_languages"] = [
                item for item in recent if item not in self.settings["pinned_languages"]
            ][:6]
        self._display_language(code)
        self.pipeline.set_language(code)
        self._save()

    def _set_pins(self, codes: list[str]) -> None:
        self.settings["pinned_languages"] = list(codes)
        self._save()

    def _open_models(self) -> None:
        dialog = ModelDialog(self.models, self.settings["model_id"], self.settings["backend"], self)
        dialog.use_requested.connect(self._set_model)
        dialog.exec()
        dialog.deleteLater()
        self._set_controls()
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
        self.model_badge.setText(" " + label if ready else f" {label} · download")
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
        self.filter_timer.stop()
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
        self.copy_button.setText(" Copy matches" if self.search.text().strip() else " Copy all")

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
        self.status_label.setText("Ready")
        self.search.clear()
        self._elapsed()
        self._actions()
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
        body = {"txt": to_txt, "md": to_markdown, "srt": to_srt, "vtt": to_vtt, "json": to_json}[kind](
            segments
        )
        try:
            Path(path).write_text(body, encoding="utf-8")
        except OSError as exc:
            self.banner.set_message("error", f"Could not save transcript. {exc}")
            return
        self.banner.set_message("success", f"Saved {Path(path).name}")

    def _update_counts(self) -> None:
        visible = self._visible_segments()
        text = displayed_text(visible, "")
        self._shown = len(visible)
        self._words = _word_count(text)
        self._chars = len(text)
        self._count_label()

    def _count_label(self):
        summary = f"{self._words} words · {self._chars} characters"
        if self.search.text().strip():
            summary += f" · {self._shown} of {len(self.segments)} lines"
        self.count_label.setText(summary)
        if not self._copied_timer.isActive():
            self._reset_copy_label()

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
