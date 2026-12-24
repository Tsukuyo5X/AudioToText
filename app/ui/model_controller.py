"""Background downloads for the in-app model manager."""

from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QObject, Signal

from app.stt.compute import ComputeInfo
from app.stt.models import DownloadCancelled, delete_model, download_model

log = logging.getLogger(__name__)


class ModelController(QObject):
    changed = Signal()
    progress = Signal(str, int, object, object)
    notice = Signal(str, str)

    def __init__(self) -> None:
        super().__init__()
        self.compute: ComputeInfo | None = None
        self.compute_known = False
        self.active_download: str | None = None
        self.percent = 0
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None

    def set_compute(self, info: ComputeInfo) -> None:
        self.compute = info
        self.compute_known = info.label != "Detecting…"
        self.changed.emit()

    def kind_for(self, backend: str) -> str:
        if backend == "mms":
            return "mms"
        if self.compute is not None and self.compute.weight_kind == "mlx":
            return "mlx"
        return "ct2"

    def engine_line(self) -> str:
        if not self.compute_known or self.compute is None:
            return "Checking this computer for a GPU…"
        return f"{self.compute.label} · {self.compute.engine}"

    def start_download(self, model_id: str, kind: str) -> None:
        if self._thread is not None and self._thread.is_alive():
            self.notice.emit("warning", "A download is already running.")
            return
        if not self.compute_known and kind != "mms":
            self.notice.emit("warning", "Wait a moment while the app checks the GPU, then download.")
            return
        self._cancel.clear()
        self.active_download = model_id
        self.percent = 0
        self.changed.emit()
        self._thread = threading.Thread(
            target=self._download,
            args=(model_id, kind),
            name="model-download",
            daemon=True,
        )
        self._thread.start()

    def cancel_download(self) -> None:
        self._cancel.set()
        self.notice.emit("info", "Stopping the download after the current block.")

    def delete(self, model_id: str, kind: str) -> None:
        if self.active_download == model_id:
            self.notice.emit("warning", "Cancel the download before deleting this model.")
            return
        threading.Thread(target=self._delete, args=(model_id, kind), daemon=True).start()

    def _download(self, model_id: str, kind: str) -> None:
        last_emit = 0.0

        def progress(done: int, total: int) -> None:
            nonlocal last_emit
            import time

            now = time.monotonic()
            percent = 0 if total <= 0 else int(min(99, done * 100 / total))
            if now - last_emit < 0.12 and percent < 99:
                return
            last_emit = now
            self.percent = percent
            self.progress.emit(model_id, percent, done, total)

        try:
            download_model(model_id, kind, progress, self._cancel)
            self.percent = 100
            self.notice.emit("success", "Model download finished. It is stored only on this computer.")
        except DownloadCancelled:
            self.notice.emit("info", "Download cancelled. Partial files were removed.")
        except Exception as exc:
            log.exception("Model download failed")
            self.notice.emit("error", f"Download failed. {exc}")
        finally:
            self.active_download = None
            self.percent = 0
            self.changed.emit()

    def _delete(self, model_id: str, kind: str) -> None:
        try:
            delete_model(model_id, kind)
            self.notice.emit("success", "Model deleted from this computer.")
        except Exception as exc:
            log.exception("Model delete failed")
            self.notice.emit("error", f"Could not delete the model. {exc}")
        finally:
            self.changed.emit()
