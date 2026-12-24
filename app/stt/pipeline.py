"""Capture, detect speech, and transcribe without blocking the window."""

from __future__ import annotations

import logging
from pathlib import Path
import queue
import sys
import threading
import time
from collections import deque

import numpy as np
from PySide6.QtCore import QObject, Signal

from app.audio.capture import CaptureSession
from app.audio.devices import AudioDevice
from app.audio.errors import hint_for_capture_error
from app.audio.media import media_frames
from app.audio.resample import StreamResampler
from app.stt.clock import SessionClock
from app.stt.engine import SpeechEngine, explain_model_error
from app.stt.hallucination import acceptable_transcript
from app.stt.languages import get_language
from app.stt.segmenter import Segmenter, SegmenterConfig, SpeechJob
from app.stt.vad import FRAME, RATE, StreamingVAD
from app.types import Segment, format_clock

log = logging.getLogger(__name__)


class _AudioState:
    def __init__(self) -> None:
        self.resampler: StreamResampler | None = None
        self.rate: int | None = None
        self.pending = np.zeros(0, dtype=np.float32)


class Pipeline(QObject):
    level_changed = Signal(float)
    interim_text = Signal(str)
    segment_ready = Signal(object)
    status_changed = Signal(str)
    error_occurred = Signal(str)
    notice = Signal(str)
    session_ended = Signal()
    compute_changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.engine = SpeechEngine()
        self.fast = False
        self.clock = SessionClock()
        self._capture = CaptureSession()
        self._audio: queue.Queue[tuple[np.ndarray, int]] = queue.Queue(maxsize=4000)
        self._commands: queue.Queue[tuple] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._cancel = threading.Event()
        self._language: str | None = None
        self._mode = "pc"
        self._model_id = "large-v3-turbo"
        self._backend = "whisper"
        self._device: AudioDevice | None = None
        self._paused = False
        self._overrun_warned = False
        self._skip_warned = False
        self._finals: deque[SpeechJob] = deque()
        self._interim: SpeechJob | None = None
        self._vad_speaking = False
        self._last_level = 0.0

    def set_language(self, code: str | None) -> None:
        self._language = None if not code or code == "auto" else code

    def start(self, device: AudioDevice | None, mode: str, model_id: str, backend: str, language: str | None, *, recording: Path | None = None) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._recording = recording
        self._device = device
        self._mode = mode
        self._model_id = model_id
        self._backend = backend
        self.set_language(language)
        self._paused = False
        self._overrun_warned = False
        self._skip_warned = False
        self._finals.clear()
        self._interim = None
        self._vad_speaking = False
        self._cancel.clear()
        self._discard_queue(self._commands)
        self._discard_queue(self._audio)
        self._thread = threading.Thread(target=self._run, name="stt-session", daemon=True)
        self._thread.start()

    def pause(self) -> None:
        self._capture.stop()
        self.level_changed.emit(0.0)
        self._commands.put(("pause",))

    def resume(self) -> None:
        self._commands.put(("resume",))

    def stop(self) -> None:
        self._cancel.set()
        self._capture.stop()
        self.level_changed.emit(0.0)
        self._commands.put(("stop",))
        self.status_changed.emit("Stopping…")

    def reset_clock(self) -> None:
        self.clock.reset()

    def shutdown(self) -> None:
        self._cancel.set()
        self._capture.stop()
        self._commands.put(("stop",))
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=8)
        if thread is None or not thread.is_alive():
            self.engine.close()

    def _run(self) -> None:
        try:
            self.status_changed.emit("Loading speech model…")
            compute = self.engine.load(self._model_id, self._backend)
            self.compute_changed.emit(compute.label)
            if self._cancel.is_set():
                return
            self.status_changed.emit("Preparing voice detection…")
            vad = StreamingVAD()
            if self._cancel.is_set():
                return
            if self._recording is not None:
                self._import_file(self._recording, vad)
                return
            segmenter = Segmenter(self.clock.now)
            state = _AudioState()
            self._vad_speaking = False
            self._start_capture()
            self.clock.start()
            self.status_changed.emit("Listening")
            self._loop(segmenter, vad, state)
        except Exception as exc:
            log.exception("Transcription session failed")
            self.error_occurred.emit(self._explain(exc))
        finally:
            self._capture.stop()
            self.clock.pause()
            self.level_changed.emit(0.0)
            self.interim_text.emit("")
            self.session_ended.emit()

    def _import_file(self, path: Path, vad: StreamingVAD) -> None:
        offset = self.clock.now()
        samples = 0
        last = -1
        segmenter = Segmenter(lambda: offset + samples / RATE, SegmenterConfig(interim_s=0))
        self.status_changed.emit("Transcribing file…")
        try:
            for frame, valid, duration in media_frames(path, self._cancel.is_set):
                samples += valid
                elapsed = samples / RATE
                if int(elapsed) != last:
                    last = int(elapsed)
                    progress = f" / {format_clock(duration)}" if duration > 0 else ""
                    self.status_changed.emit(f"Transcribing file · {format_clock(elapsed)}{progress}")
                for job in segmenter.push(frame, self._mark_speech(vad.probability(frame))):
                    self._transcribe(job)
            if not self._cancel.is_set():
                final = segmenter.flush()
                if final:
                    self._transcribe(final)
                self.status_changed.emit("File complete")
        except Exception as exc:
            log.exception("File transcription failed")
            self.error_occurred.emit(f"Could not transcribe the recording. {exc}")
            self.status_changed.emit("File incomplete")
        finally:
            self.clock.advance(samples / RATE)

    def _loop(self, segmenter: Segmenter, vad: StreamingVAD, state: _AudioState) -> None:
        pause_requested = False
        stop_requested = False
        while True:
            if self._cancel.is_set():
                stop_requested = True
            while True:
                try:
                    command = self._commands.get_nowait()
                except queue.Empty:
                    break
                kind = command[0]
                if kind == "pause":
                    pause_requested = True
                elif kind == "resume":
                    pause_requested = False
                    self._paused = False
                    self._start_capture()
                    self.clock.start()
                    self.status_changed.emit("Listening")
                elif kind == "stop":
                    stop_requested = True
                elif kind == "error":
                    self.error_occurred.emit(self._explain(RuntimeError(command[1])))
                    stop_requested = True
            self._drain_audio(segmenter, vad, state)
            if pause_requested:
                pause_requested = False
                self._paused = True
                flushed = segmenter.flush()
                if flushed is not None:
                    self._finals.append(flushed)
                self._interim = None
                self._vad_speaking = False
                self.clock.pause()
                self.interim_text.emit("")
                self.level_changed.emit(0.0)
                self.status_changed.emit("Paused")
            if stop_requested:
                flushed = segmenter.flush()
                if flushed is not None:
                    self._finals.append(flushed)
                self._interim = None
                while self._finals:
                    self._transcribe(self._finals.popleft())
                self.clock.pause()
                self.interim_text.emit("")
                return
            job = None
            if self._finals:
                job = self._finals.popleft()
                self._interim = None
            elif self._interim is not None and not self._paused:
                job = self._interim
                self._interim = None
            if job is not None:
                self._transcribe(job)
                continue
            try:
                item = self._audio.get(timeout=0.05)
            except queue.Empty:
                continue
            self._feed(item, segmenter, vad, state)

    def _drain_audio(self, segmenter: Segmenter, vad: StreamingVAD, state: _AudioState) -> None:
        for _ in range(8000):
            try:
                item = self._audio.get_nowait()
            except queue.Empty:
                return
            self._feed(item, segmenter, vad, state)

    def _feed(self, item, segmenter: Segmenter, vad: StreamingVAD, state: _AudioState) -> None:
        if self._paused:
            return
        mono, rate = item
        if state.resampler is None or state.rate != rate:
            state.resampler = StreamResampler(int(rate), 16000)
            state.rate = int(rate)
            state.pending = np.zeros(0, dtype=np.float32)
        resampled = state.resampler.process(mono)
        if resampled.size == 0:
            return
        state.pending = np.concatenate((state.pending, resampled))
        while state.pending.size >= FRAME:
            frame = state.pending[:FRAME]
            state.pending = state.pending[FRAME:]
            probability = vad.probability(frame)
            for job in segmenter.push(frame, self._mark_speech(probability)):
                if job.kind == "final":
                    self._interim = None
                    self._finals.append(job)
                else:
                    self._interim = job

    def _mark_speech(self, probability: float) -> bool:
        if self._vad_speaking:
            self._vad_speaking = probability >= 0.35
        else:
            self._vad_speaking = probability >= 0.50
        return self._vad_speaking

    def _transcribe(self, job: SpeechJob) -> None:
        try:
            language = self._language
            recognition = self.engine.transcribe(
                job.audio,
                language,
                beam_size=1 if job.kind == "interim" else self._final_beam(),
            )
        except Exception as exc:
            if self._mode == "file":
                raise
            log.exception("A phrase failed")
            if not self._skip_warned:
                self._skip_warned = True
                self.notice.emit(f"A phrase could not be transcribed. {exc}")
            self.interim_text.emit("")
            return
        if recognition is None or not acceptable_transcript(
            recognition.text,
            no_speech_prob=recognition.no_speech_prob,
            avg_logprob=recognition.avg_logprob,
            compression_ratio=recognition.compression_ratio,
        ):
            self.interim_text.emit("")
            return
        if job.kind == "interim":
            self.interim_text.emit(recognition.text.strip())
            return
        self.segment_ready.emit(
            Segment(
                start=job.started_at,
                end=max(job.ended_at, job.started_at + 0.2),
                text=recognition.text.strip(),
                language=self._resolved_language(language, recognition.language),
                mode=self._mode,
            )
        )
        self.interim_text.emit("")

    def _final_beam(self) -> int:
        if self.fast:
            return 1
        heavy_cpu = self.engine.compute.device == "cpu" and self._model_id in {"medium", "large-v3"}
        return 3 if heavy_cpu else 5

    def _resolved_language(self, locked: str | None, detected: str | None) -> str | None:
        if locked:
            return locked
        if not detected:
            return None
        lang = get_language(str(detected))
        if lang is not None:
            return lang.code
        cleaned = str(detected).strip().lower()
        return cleaned or None

    def _start_capture(self) -> None:
        if self._device is None:
            raise RuntimeError("Choose an audio device first.")
        self._capture.start(self._device, self._on_pcm, self._on_capture_error)

    def _on_pcm(self, mono: np.ndarray, rate: int) -> None:
        if mono.size:
            now = time.monotonic()
            if now - self._last_level >= 0.05:
                self._last_level = now
                peak = float(np.max(np.abs(mono)))
                self.level_changed.emit(max(0.0, min(1.0, peak * 1.6)))
        try:
            self._audio.put_nowait((mono, int(rate)))
            return
        except queue.Full:
            pass
        try:
            self._audio.get_nowait()
        except queue.Empty:
            pass
        try:
            self._audio.put_nowait((mono, int(rate)))
        except queue.Full:
            pass
        if not self._overrun_warned:
            self._overrun_warned = True
            self.notice.emit("Transcription is behind the audio, so a short stretch was skipped.")

    def _on_capture_error(self, message: str) -> None:
        self._commands.put(("error", message))

    def _discard_queue(self, channel: queue.Queue) -> None:
        while True:
            try:
                channel.get_nowait()
            except queue.Empty:
                return

    def _explain(self, exc: BaseException) -> str:
        text = str(exc).strip() or exc.__class__.__name__
        lowered = text.lower()
        if any(
            token in lowered
            for token in (
                "audio",
                "microphone",
                "wasapi",
                "permission",
                "screen",
                "pulse",
                "device",
                "swift",
                "pipewire",
                "loopback",
            )
        ):
            return hint_for_capture_error(text, self._mode, sys.platform)
        if "voice-activity" in lowered or "silero" in lowered:
            return text
        return explain_model_error(exc)
