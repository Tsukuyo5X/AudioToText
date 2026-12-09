"""Optional Meta MMS backend for languages beyond the Whisper set.

This module imports torch and transformers only when the user selects MMS.
The default install stays on faster-whisper and does not download those packages.
"""

from __future__ import annotations

import logging

import numpy as np

from app.stt.compute import detect_compute
from app.stt.engine import Recognition
from app.stt.languages import mms_code
from app.stt.models import MMS_ID, is_installed, weights_dir

log = logging.getLogger(__name__)


class MmsRecognizer:
    def __init__(self) -> None:
        if not is_installed(MMS_ID, "mms"):
            raise RuntimeError(
                "MMS-1B is not on this computer yet. Download it from Models after installing requirements-mms.txt."
            )
        try:
            import torch
            from transformers import AutoProcessor, Wav2Vec2ForCTC
        except Exception as exc:
            raise RuntimeError(
                "The MMS backend needs extra packages. From the project folder run: "
                "pip install -r requirements-mms.txt"
            ) from exc
        self.torch = torch
        compute = detect_compute()
        if compute.device == "cuda" and torch.cuda.is_available():
            self.device = "cuda"
        elif getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available():
            self.device = "mps"
        else:
            self.device = "cpu"
        path = str(weights_dir(MMS_ID, "mms"))
        self.processor = AutoProcessor.from_pretrained(path)
        self.model = Wav2Vec2ForCTC.from_pretrained(path)
        self.model.to(self.device)
        self.model.eval()
        self._language: str | None = None
        log.info("Loaded MMS on %s", self.device)

    def transcribe(self, audio: np.ndarray, language: str | None, *, beam_size: int) -> Recognition | None:
        del beam_size
        iso = mms_code(language)
        if not iso:
            raise RuntimeError(
                "MMS needs a specific language. Auto-detect stays available on the Whisper models."
            )
        self._activate(iso)
        inputs = self.processor(audio, sampling_rate=16000, return_tensors="pt")
        inputs = {key: value.to(self.device) for key, value in inputs.items()}
        with self.torch.inference_mode():
            logits = self.model(**inputs).logits
        token_ids = self.torch.argmax(logits, dim=-1)
        if hasattr(self.processor, "batch_decode"):
            text = self.processor.batch_decode(token_ids)[0]
        else:
            text = self.processor.decode(token_ids[0])
        return Recognition(text=(text or "").strip(), language=language)

    def _activate(self, iso: str) -> None:
        if iso == self._language:
            return
        self.processor.tokenizer.set_target_lang(iso)
        self.model.load_adapter(iso)
        self._language = iso

    def close(self) -> None:
        self.model = None
        self.processor = None
