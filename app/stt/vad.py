"""Streaming Silero VAD via ONNX Runtime. Torch is not required.

The recognizer only sees audio that this model marks as speech, which is what
keeps silence from turning into invented captions.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np

from app.paths import vad_model_path

log = logging.getLogger(__name__)

VAD_URLS = (
    "https://github.com/snakers4/silero-vad/raw/v5.1.2/src/silero_vad/data/silero_vad.onnx",
    "https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx",
)
FRAME = 512
RATE = 16000


def ensure_vad_model() -> Path:
    path = vad_model_path()
    if path.is_file() and path.stat().st_size > 100_000:
        return path
    bundled = _bundled_vad()
    if bundled is not None:
        path.write_bytes(bundled.read_bytes())
        return path
    import requests

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".onnx.part")
    last_error: Exception | None = None
    for url in VAD_URLS:
        try:
            with requests.get(url, stream=True, timeout=(20, 120)) as response:
                response.raise_for_status()
                with tmp.open("wb") as handle:
                    for chunk in response.iter_content(chunk_size=1024 * 64):
                        if chunk:
                            handle.write(chunk)
            if tmp.stat().st_size < 100_000:
                raise RuntimeError("The voice-activity model download was incomplete.")
            tmp.replace(path)
            return path
        except Exception as exc:
            last_error = exc
            log.warning("VAD download failed from %s: %s", url, exc)
            tmp.unlink(missing_ok=True)
    raise RuntimeError(
        "Could not download the local voice-activity model. "
        "Connect once so Silero VAD can be saved for offline use."
    ) from last_error


def _bundled_vad() -> Path | None:
    try:
        import faster_whisper
    except Exception:
        return None
    assets = Path(faster_whisper.__file__).resolve().parent / "assets"
    if not assets.is_dir():
        return None
    candidates = sorted(assets.glob("silero_vad*.onnx"))
    return candidates[0] if candidates else None


class StreamingVAD:
    """Speech probability for successive 512-sample frames at 16 kHz."""

    def __init__(self, model_path: Path | None = None):
        import onnxruntime as ort

        path = model_path or ensure_vad_model()
        options = ort.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(path),
            sess_options=options,
            providers=["CPUExecutionProvider"],
        )
        self.input_names = {item.name for item in self.session.get_inputs()}
        self._context = np.zeros((1, 64), dtype=np.float32)
        if "state" in self.input_names:
            self._kind = "state"
            self._state = self._tensor("state", (2, 1, 128))
        elif "h" in self.input_names and "c" in self.input_names:
            self._kind = "hc"
            self._h = self._tensor("h", (1, 1, 128))
            self._c = self._tensor("c", (1, 1, 128))
        else:
            raise RuntimeError(
                "This Silero VAD file uses an unsupported input layout: "
                + ", ".join(sorted(self.input_names))
            )

    def _tensor(self, name: str, fallback: tuple[int, ...]) -> np.ndarray:
        for item in self.session.get_inputs():
            if item.name != name:
                continue
            dims: list[int] = []
            for dim in item.shape:
                if isinstance(dim, int) and dim > 0:
                    dims.append(dim)
                else:
                    dims = []
                    break
            if dims:
                return np.zeros(tuple(dims), dtype=np.float32)
        return np.zeros(fallback, dtype=np.float32)

    def reset(self) -> None:
        self._context.fill(0)
        if self._kind == "state":
            self._state.fill(0)
        else:
            self._h.fill(0)
            self._c.fill(0)

    def probability(self, frame: np.ndarray) -> float:
        audio = np.asarray(frame, dtype=np.float32).reshape(-1)
        if audio.size != FRAME:
            raise ValueError(f"VAD frames must be {FRAME} samples, got {audio.size}")
        chunk = audio.reshape(1, FRAME)
        features = np.concatenate((self._context, chunk), axis=1)
        feeds: dict[str, np.ndarray] = {"input": features}
        if self._kind == "state":
            feeds["state"] = self._state
        else:
            feeds["h"] = self._h
            feeds["c"] = self._c
        if "sr" in self.input_names:
            feeds["sr"] = np.array(RATE, dtype=np.int64)
        outputs = self.session.run(None, feeds)
        prob = float(np.asarray(outputs[0]).reshape(-1)[0])
        if self._kind == "state":
            self._state = np.asarray(outputs[1], dtype=np.float32)
        else:
            self._h = np.asarray(outputs[1], dtype=np.float32)
            self._c = np.asarray(outputs[2], dtype=np.float32)
        self._context = features[:, -64:]
        return prob
