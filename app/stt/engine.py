"""Local recognizers. Whisper runs through faster-whisper, or MLX on Apple Metal."""

from __future__ import annotations

import logging
import os
import threading
import sys
from dataclasses import dataclass

import numpy as np

from app.stt.compute import ComputeInfo, detect_compute
from app.stt.models import get_model, is_installed, weights_dir

log = logging.getLogger(__name__)


@dataclass
class Recognition:
    text: str
    language: str | None
    language_probability: float | None = None
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    compression_ratio: float | None = None


class SpeechEngine:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._impl = None
        self.model_id: str | None = None
        self.backend = "whisper"
        self.compute = ComputeInfo(
            kind="cpu",
            device="cpu",
            compute_type="int8",
            label="Detecting…",
            engine="faster-whisper",
            weight_kind="ct2",
        )

    def load(self, model_id: str, backend: str) -> ComputeInfo:
        with self._lock:
            if (
                self._impl is not None
                and self.model_id == model_id
                and self.backend == backend
            ):
                return self.compute
            self._close_locked()
            if backend == "mms":
                from app.stt.mms import MmsRecognizer

                self._impl = MmsRecognizer()
                self.compute = detect_compute()
            else:
                self.compute = detect_compute()
                if self.compute.weight_kind == "mlx":
                    self._impl = MlxRecognizer(model_id)
                else:
                    if sys.platform == "win32" and self.compute.device == "cuda":
                        from app.stt.worker import IsolatedRecognizer
                        self._impl = IsolatedRecognizer(model_id, self.compute)
                    else:
                        self._impl = FasterWhisperRecognizer(model_id, self.compute)
                    self.compute = self._impl.compute
            self.model_id = model_id
            self.backend = backend
            return self.compute

    def transcribe(
        self,
        audio: np.ndarray,
        language: str | None,
        *,
        beam_size: int,
    ) -> Recognition | None:
        prepared = prepare_audio(audio)
        if prepared is None:
            return None
        with self._lock:
            impl = self._impl
        if impl is None:
            raise RuntimeError("The speech model is not loaded yet.")
        result = impl.transcribe(prepared, language, beam_size=beam_size)
        if hasattr(impl, "compute"):
            self.compute = impl.compute
        return result

    def close(self) -> None:
        with self._lock:
            self._close_locked()

    def _close_locked(self) -> None:
        impl = self._impl
        self._impl = None
        self.model_id = None
        if impl is not None:
            closer = getattr(impl, "close", None)
            if closer is not None:
                try:
                    closer()
                except Exception:
                    log.exception("Could not release the speech model")


def prepare_audio(audio: np.ndarray) -> np.ndarray | None:
    samples = np.nan_to_num(np.asarray(audio, dtype=np.float32).reshape(-1), nan=0.0)
    if samples.size < 1600:
        return None
    peak = float(np.max(np.abs(samples)))
    if peak < 1e-4:
        return None
    if peak > 1.0:
        samples = samples / peak
    return np.ascontiguousarray(samples, dtype=np.float32)


def explain_model_error(exc: BaseException) -> str:
    text = str(exc).strip() or exc.__class__.__name__
    lowered = text.lower()
    if "mms backend needs" in lowered or "requirements-mms" in lowered:
        return text
    if "not downloaded" in lowered or "not on this computer" in lowered:
        return text
    if any(token in lowered for token in ("hipblas", "amdhip", "rocblas", "rocm")):
        return (
            "The AMD GPU runtime could not start, so transcription needs the CPU. "
            f"Run scripts\\enable-amd.ps1 on Windows, then start the app again. ({text})"
        )
    if any(token in lowered for token in ("cublas", "cudnn", "cuda", "nvrtc")):
        return (
            "CUDA could not start, so the model needs the CPU instead. "
            f"A current NVIDIA driver with CUDA 12 support fixes GPU acceleration. ({text})"
        )
    return f"Could not load the speech model. {text}"


class FasterWhisperRecognizer:
    def __init__(self, model_id: str, compute: ComputeInfo):
        if not is_installed(model_id, "ct2"):
            spec = get_model(model_id)
            raise RuntimeError(
                f"{spec.label} is not on this computer yet. Download it from Models."
            )
        from app.stt.whisper import PhraseModel

        path = str(weights_dir(model_id, "ct2"))
        attempts = []
        if compute.device == "cuda":
            attempts.extend([("cuda", "float16"), ("cuda", "int8_float16"), ("cpu", "int8")])
        else:
            attempts.append(("cpu", compute.compute_type or "int8"))
        last: Exception | None = None
        # One phrase at a time. Too many OpenMP workers can make decoding
        # slower on high-core-count machines and starve capture and the UI.
        threads = min(6, max(1, (os.cpu_count() or 4) - 1))
        for device, compute_type in attempts:
            try:
                self.model = PhraseModel(
                    path,
                    device=device,
                    compute_type=compute_type,
                    cpu_threads=threads if device == "cpu" else 0,
                    local_files_only=True,
                )
                if device == "cpu" and compute.device == "cuda":
                    label = "CPU (GPU unavailable)"
                    kind = "cpu"
                else:
                    label = compute.label
                    kind = compute.kind if device == compute.device else "cpu"
                self.compute = ComputeInfo(
                    kind=kind,
                    device=device,
                    compute_type=compute_type,
                    label=label,
                    engine="faster-whisper",
                    weight_kind="ct2",
                )
                log.info("Loaded %s on %s (%s)", model_id, device, compute_type)
                return
            except Exception as exc:
                last = exc
                log.warning("Could not load %s on %s/%s: %s", model_id, device, compute_type, exc)
        if last is None:
            raise RuntimeError("The speech model could not be loaded.")
        raise last

    def transcribe(self, audio: np.ndarray, language: str | None, *, beam_size: int) -> Recognition | None:
        # Scope reuse to this phrase, including lazy segment iteration.
        self.model.single_pass = language is None and beam_size == 1
        try:
            return self._decode(audio, language, beam_size)
        finally:
            self.model.cached = None
            self.model.single_pass = False

    def _decode(self, audio, language, beam_size):
        segments, info = self.model.transcribe(
            audio,
            language=language or None,
            task="transcribe",
            beam_size=max(1, beam_size),
            best_of=1,
            temperature=0.0,
            condition_on_previous_text=False,
            vad_filter=False,
            without_timestamps=True,
            no_speech_threshold=0.6,
            log_prob_threshold=-1.0,
            compression_ratio_threshold=2.4,
        )
        parts: list[str] = []
        logprobs: list[float] = []
        nospeech: list[float] = []
        compression: list[float] = []
        for segment in segments:
            text = (segment.text or "").strip()
            if text:
                parts.append(text)
            if segment.avg_logprob is not None:
                logprobs.append(float(segment.avg_logprob))
            if segment.no_speech_prob is not None:
                nospeech.append(float(segment.no_speech_prob))
            if segment.compression_ratio is not None:
                compression.append(float(segment.compression_ratio))
        text = " ".join(parts).strip()
        detected = getattr(info, "language", None)
        probability = getattr(info, "language_probability", None)
        return Recognition(
            text=text,
            language=(language or detected),
            language_probability=None if probability is None else float(probability),
            avg_logprob=_mean(logprobs),
            no_speech_prob=max(nospeech) if nospeech else None,
            compression_ratio=max(compression) if compression else None,
        )

    def close(self) -> None:
        self.model = None


class MlxRecognizer:
    def __init__(self, model_id: str):
        if not is_installed(model_id, "mlx"):
            spec = get_model(model_id)
            raise RuntimeError(
                f"{spec.label} is not on this computer yet. Download the Metal weights from Models."
            )
        try:
            import mlx_whisper
        except Exception as exc:
            raise RuntimeError(
                "Apple Metal transcription needs the mlx-whisper package. "
                "Re-run the macOS setup script."
            ) from exc
        self._mlx = mlx_whisper
        self.path = str(weights_dir(model_id, "mlx"))

    def transcribe(self, audio: np.ndarray, language: str | None, *, beam_size: int) -> Recognition | None:
        options = {
            "path_or_hf_repo": self.path,
            "verbose": None,
            "temperature": 0.0,
            "condition_on_previous_text": False,
            "no_speech_threshold": 0.6,
            "compression_ratio_threshold": 2.4,
            "logprob_threshold": -1.0,
            "fp16": True,
        }
        if language:
            options["language"] = language
        result = self._mlx.transcribe(audio, **options)
        text = (result.get("text") or "").strip()
        detected = result.get("language") or language
        logprobs = []
        nospeech = []
        compression = []
        for segment in result.get("segments") or []:
            if segment.get("avg_logprob") is not None:
                logprobs.append(float(segment["avg_logprob"]))
            if segment.get("no_speech_prob") is not None:
                nospeech.append(float(segment["no_speech_prob"]))
            if segment.get("compression_ratio") is not None:
                compression.append(float(segment["compression_ratio"]))
        return Recognition(
            text=text,
            language=detected,
            avg_logprob=_mean(logprobs),
            no_speech_prob=max(nospeech) if nospeech else None,
            compression_ratio=max(compression) if compression else None,
        )


def _mean(values: list[float]) -> float | None:
    if not values:
        return None
    return float(sum(values) / len(values))
