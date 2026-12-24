"""Turn VAD decisions into speech clips at natural pauses.

Silence never reaches the recognizer. A long utterance is cut so live text
does not wait for the end of a meeting, and a short interim clip is offered
while someone is still talking.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Callable

import numpy as np


@dataclass
class SpeechJob:
    kind: str
    audio: np.ndarray
    started_at: float
    ended_at: float


@dataclass
class SegmenterConfig:
    sample_rate: int = 16000
    pre_roll_s: float = 0.30
    end_silence_s: float = 0.60
    min_speech_s: float = 0.40
    max_speech_s: float = 20.0
    interim_s: float = 2.5
    tail_pad_s: float = 0.12


class Segmenter:
    def __init__(self, now: Callable[[], float], config: SegmenterConfig | None = None):
        self.now = now
        self.cfg = config or SegmenterConfig()
        rate = self.cfg.sample_rate
        self.pre_roll_max = int(self.cfg.pre_roll_s * rate)
        self.end_silence = int(self.cfg.end_silence_s * rate)
        self.min_speech = int(self.cfg.min_speech_s * rate)
        self.max_speech = int(self.cfg.max_speech_s * rate)
        self.interim_every = int(self.cfg.interim_s * rate)
        self.tail_pad = int(self.cfg.tail_pad_s * rate)
        self.reset()

    def reset(self) -> None:
        self.pre_roll: deque[np.ndarray] = deque()
        self.pre_roll_samples = 0
        self.active = False
        self.buffer: list[np.ndarray] = []
        self.buffer_samples = 0
        self.silence_samples = 0
        self.speech_samples = 0
        self.since_interim = 0
        self.started_at = 0.0

    def push(self, frame: np.ndarray, is_speech: bool) -> list[SpeechJob]:
        frame = np.asarray(frame, dtype=np.float32).reshape(-1)
        if frame.size == 0:
            return []
        if not self.active:
            self._push_preroll(frame)
            if not is_speech:
                return []
            self.active = True
            self.buffer = list(self.pre_roll)
            self.buffer_samples = self.pre_roll_samples
            self.silence_samples = 0
            self.speech_samples = int(frame.size)
            self.since_interim = 0
            self.started_at = self.now()
            return []

        self.buffer.append(frame)
        self.buffer_samples += int(frame.size)
        self.since_interim += int(frame.size)
        if is_speech:
            self.silence_samples = 0
            self.speech_samples += int(frame.size)
        else:
            self.silence_samples += int(frame.size)

        if self.silence_samples >= self.end_silence or self.buffer_samples >= self.max_speech:
            job = self._finalize(trim_silence=self.silence_samples >= self.end_silence)
            return [job] if job is not None else []

        if self.interim_every and self.since_interim >= self.interim_every and self.speech_samples >= self.min_speech:
            audio = self._copy_audio(trim_silence=False)
            self.since_interim = 0
            if audio.size:
                return [SpeechJob("interim", audio, self.started_at, self.now())]
        return []

    def flush(self) -> SpeechJob | None:
        if not self.active:
            return None
        return self._finalize(trim_silence=True)

    def _finalize(self, trim_silence: bool) -> SpeechJob | None:
        started = self.started_at
        speech = self.speech_samples
        audio = self._copy_audio(trim_silence=trim_silence)
        ended = self.now()
        self._clear_active()
        if speech < self.min_speech or audio.size == 0:
            return None
        return SpeechJob("final", audio, started, ended)

    def _clear_active(self) -> None:
        self.active = False
        self.buffer = []
        self.buffer_samples = 0
        self.silence_samples = 0
        self.speech_samples = 0
        self.since_interim = 0
        self.pre_roll.clear()
        self.pre_roll_samples = 0

    def _push_preroll(self, frame: np.ndarray) -> None:
        self.pre_roll.append(frame)
        self.pre_roll_samples += int(frame.size)
        while self.pre_roll_samples > self.pre_roll_max and self.pre_roll:
            dropped = self.pre_roll.popleft()
            self.pre_roll_samples -= int(dropped.size)

    def _copy_audio(self, trim_silence: bool) -> np.ndarray:
        if not self.buffer:
            return np.zeros(0, dtype=np.float32)
        audio = np.concatenate(self.buffer)
        if trim_silence and self.silence_samples > 0:
            keep = audio.size - self.silence_samples + self.tail_pad
            keep = max(0, min(int(audio.size), int(keep)))
            audio = audio[:keep]
        return np.ascontiguousarray(audio, dtype=np.float32)
