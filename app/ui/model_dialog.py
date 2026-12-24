"""Download, switch, and delete local speech models."""

from __future__ import annotations

import os
import subprocess
import sys

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.ui.widgets import Banner
from app.paths import models_root
from app.stt.models import (
    MMS_ID,
    WHISPER_MODELS,
    format_bytes,
    is_installed,
    storage_bytes,
)
from app.ui.model_controller import ModelController


class ModelDialog(QDialog):
    use_requested = Signal(str, str)

    def __init__(
        self,
        controller: ModelController,
        model_id: str,
        backend: str,
        parent=None,
    ):
        super().__init__(parent)
        self.controller = controller
        self.model_id = model_id
        self.backend = backend
        self.setWindowTitle("Speech models")
        self.resize(760, 680)
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(12)
        title = QLabel("Speech models")
        title.setObjectName("title")
        root.addWidget(title)
        self.engine = QLabel(controller.engine_line())
        self.engine.setObjectName("subtitle")
        self.engine.setWordWrap(True)
        root.addWidget(self.engine)
        self.message = Banner()
        root.addWidget(self.message)
        controller.notice.connect(self.message.set_message)
        self._body = QWidget()
        self._list = QVBoxLayout(self._body)
        self._list.setContentsMargins(0, 0, 0, 0)
        self._list.setSpacing(10)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        scroll.setWidget(self._body)
        root.addWidget(scroll, 1)
        footer = QHBoxLayout()
        self.storage = QLabel()
        self.storage.setObjectName("subtitle")
        footer.addWidget(self.storage, 1)
        folder = QPushButton("Show folder")
        folder.setProperty("role", "ghost")
        folder.clicked.connect(self._open_folder)
        footer.addWidget(folder)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        root.addLayout(footer)
        controller.changed.connect(self._rebuild)
        controller.progress.connect(self._on_progress)
        self._bars: dict[str, QProgressBar] = {}
        self._rebuild()

    def _rebuild(self) -> None:
        self.engine.setText(self.controller.engine_line())
        self.storage.setText(f"Stored on this computer: {format_bytes(storage_bytes())}")
        while self._list.count():
            item = self._list.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._bars.clear()
        kind = self.controller.kind_for("whisper")
        for spec in sorted(WHISPER_MODELS, key=lambda m: (m.id != self.model_id, not m.recommended)):
            self._list.addWidget(
                self._card(
                    spec.id,
                    spec.label,
                    spec.summary,
                    f"Multilingual · {spec.size_label}",
                    kind,
                    "whisper",
                    spec.recommended,
                )
            )
        self._list.addWidget(
            self._card(
                MMS_ID,
                "MMS-1B",
                "Optional backend for 1,100+ languages, including many Whisper does not cover. "
                "Install requirements-mms.txt first. Auto-detect is not available for MMS, and the download is several gigabytes.",
                "Optional · transformers",
                "mms",
                "mms",
                False,
            )
        )
        self._list.addStretch(1)

    def _card(
        self,
        model_id: str,
        label: str,
        summary: str,
        meta: str,
        kind: str,
        backend: str,
        recommended: bool,
    ) -> QFrame:
        installed = is_installed(model_id, kind)
        active = installed and self.model_id == model_id and self.backend == backend
        frame = QFrame()
        frame.setObjectName("card")
        frame.setProperty("active", active)
        outer = QVBoxLayout(frame)
        outer.setContentsMargins(16, 13, 16, 13)
        row = QHBoxLayout()
        outer.addLayout(row)
        layout = QVBoxLayout()
        layout.setSpacing(4)
        row.addLayout(layout, 1)
        header = QHBoxLayout()
        header.addWidget(QLabel(label, objectName="label"))
        if active or recommended or installed:
            status = "In use" if active else "Installed" if installed else "Recommended"
            header.addWidget(QLabel(status, objectName="badge"))
        header.addStretch()
        layout.addLayout(header)
        detail = QLabel(summary)
        detail.setWordWrap(True)
        detail.setObjectName("subtitle")
        layout.addWidget(detail)
        meta_label = QLabel(meta)
        meta_label.setObjectName("hint")
        layout.addWidget(meta_label)
        bar = QProgressBar()
        bar.setTextVisible(False)
        bar.setRange(0, 100)
        bar.setVisible(self.controller.active_download == model_id)
        bar.setValue(self.controller.percent if self.controller.active_download == model_id else 0)
        outer.addWidget(bar)
        self._bars[model_id] = bar
        actions = QHBoxLayout()
        actions.addStretch(1)
        if self.controller.active_download == model_id:
            cancel = QPushButton("Cancel")
            cancel.clicked.connect(self.controller.cancel_download)
            actions.addWidget(cancel)
        elif not installed:
            download = QPushButton("Download")
            download.setProperty("role", "primary" if self.model_id == model_id else "")
            download.setEnabled(
                not self.controller.active_download and (self.controller.compute_known or kind == "mms")
            )
            download.clicked.connect(
                lambda checked=False, mid=model_id, k=kind: self.controller.start_download(mid, k)
            )
            actions.addWidget(download)
        else:
            if not active:
                use = QPushButton("Use")
                use.setProperty("role", "primary")
                use.clicked.connect(lambda checked=False, mid=model_id, back=backend: self._use(mid, back))
                actions.addWidget(use)
            delete = QPushButton("Delete")
            delete.setEnabled(not active or getattr(self.parent(), "_state", "idle") == "idle")
            delete.setProperty("role", "danger")
            delete.clicked.connect(
                lambda checked=False, mid=model_id, k=kind, text=label: self._delete(mid, k, text)
            )
            actions.addWidget(delete)
        row.addLayout(actions)
        return frame

    def _use(self, model_id: str, backend: str) -> None:
        self.model_id = model_id
        self.backend = backend
        self.use_requested.emit(model_id, backend)
        self._rebuild()

    def _delete(self, model_id: str, kind: str, label: str) -> None:
        answer = QMessageBox.question(
            self,
            "Delete model",
            f"Delete {label} from this computer?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        if self.model_id == model_id and self.backend == ("mms" if kind == "mms" else "whisper"):
            self.model_id = "base"
            self.backend = "whisper"
            self.use_requested.emit("base", "whisper")
        self.controller.delete(model_id, kind)

    def _on_progress(self, model_id: str, percent: int, done: int, total: int) -> None:
        bar = self._bars.get(model_id)
        if bar is None:
            return
        bar.setVisible(True)
        bar.setValue(percent)
        bar.setToolTip(f"{format_bytes(done)} / {format_bytes(total)}")
        bar.setTextVisible(False)

    def _open_folder(self) -> None:
        path = models_root()
        path.mkdir(parents=True, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            QMessageBox.warning(self, "Models folder", str(exc))
