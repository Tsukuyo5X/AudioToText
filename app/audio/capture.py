"""Open one microphone or one native loopback stream and push mono float32 audio."""

from __future__ import annotations

import logging
import queue
import subprocess
import sys
import threading

import numpy as np

from app.audio.convert import float_interleaved_to_mono, frames_to_mono, pcm16_interleaved_to_mono
from app.audio.devices import AudioDevice

log = logging.getLogger(__name__)


class CaptureSession:
    """Starts and stops the concrete backend behind a device description."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._impl = None

    def start(self, device: AudioDevice, on_audio, on_error) -> None:
        with self._lock:
            self._stop_locked()
            self._impl = _open(device, on_audio, on_error)
            self._impl.start()

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()

    def _stop_locked(self) -> None:
        impl = self._impl
        self._impl = None
        if impl is not None:
            try:
                impl.stop()
            except Exception:
                log.exception("Stopping audio capture failed")


def _open(device: AudioDevice, on_audio, on_error):
    if device.backend == "wasapi":
        return WasapiLoopbackCapture(device, on_audio, on_error)
    if device.backend == "sounddevice":
        return SoundDeviceCapture(device, on_audio, on_error)
    if device.backend == "pulse":
        return PulseCapture(device, on_audio, on_error)
    if device.backend == "screencapturekit":
        return ScreenCaptureKitCapture(device, on_audio, on_error)
    raise RuntimeError(f"Unsupported audio backend '{device.backend}'.")


class WasapiLoopbackCapture:
    def __init__(self, device: AudioDevice, on_audio, on_error):
        self.device = device
        self._on_audio = on_audio
        self._on_error = on_error
        self._pa = None
        self._stream = None
        self._queue: queue.Queue[bytes] = queue.Queue(maxsize=256)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._channels = 2
        self._rate = 48000
        self._float = True

    def start(self) -> None:
        import pyaudiowpatch as pyaudio

        self._pa = pyaudio.PyAudio()
        index = self._resolve_index(pyaudio)
        info = self._pa.get_device_info_by_index(index)
        self._channels = max(1, int(info.get("maxInputChannels") or 2))
        self._rate = int(round(float(info.get("defaultSampleRate") or 48000)))
        opened = False
        last: Exception | None = None
        for sample_format, is_float in ((pyaudio.paFloat32, True), (pyaudio.paInt16, False)):
            try:
                self._stream = self._pa.open(
                    format=sample_format,
                    channels=self._channels,
                    rate=self._rate,
                    frames_per_buffer=2048,
                    input=True,
                    input_device_index=index,
                    stream_callback=self._callback,
                )
                self._float = is_float
                opened = True
                break
            except Exception as exc:
                last = exc
                log.info("WASAPI open failed for float=%s: %s", is_float, exc)
        if not opened:
            self._pa.terminate()
            self._pa = None
            raise RuntimeError(f"Could not open system audio. {last}")
        self._stream.start_stream()
        self._thread = threading.Thread(target=self._drain, name="wasapi-drain", daemon=True)
        self._thread.start()

    def _resolve_index(self, pyaudio) -> int:
        wanted = int(self.device.extra.get("index", -1))
        match = str(self.device.extra.get("match_name") or self.device.name)
        try:
            info = self._pa.get_device_info_by_index(wanted)
            if match.casefold() in str(info.get("name") or "").casefold() or str(info.get("name") or "").casefold() in match.casefold():
                return wanted
        except Exception:
            pass
        for info in self._pa.get_loopback_device_info_generator():
            name = str(info.get("name") or "")
            if match.casefold() in name.casefold() or self.device.name.casefold() in name.casefold():
                return int(info["index"])
        if wanted >= 0:
            return wanted
        raise RuntimeError("That playback device is no longer available. Click Refresh.")

    def _callback(self, in_data, frame_count, time_info, status):
        import pyaudiowpatch as pyaudio

        del frame_count, time_info, status
        if self._stop.is_set() or not in_data:
            return (None, pyaudio.paComplete)
        try:
            self._queue.put_nowait(bytes(in_data))
        except queue.Full:
            pass
        return (None, pyaudio.paContinue)

    def _drain(self) -> None:
        while not self._stop.is_set():
            try:
                raw = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                if self._float:
                    samples = np.frombuffer(raw, dtype=np.float32).copy()
                    mono = float_interleaved_to_mono(samples, self._channels)
                else:
                    samples = np.frombuffer(raw, dtype=np.int16).copy()
                    mono = pcm16_interleaved_to_mono(samples, self._channels)
                self._on_audio(mono, self._rate)
            except Exception as exc:
                self._on_error(str(exc))
                return

    def stop(self) -> None:
        self._stop.set()
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop_stream()
                stream.close()
            except Exception:
                log.debug("WASAPI stream close", exc_info=True)
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        if self._pa is not None:
            try:
                self._pa.terminate()
            except Exception:
                log.debug("WASAPI terminate", exc_info=True)
            self._pa = None


class SoundDeviceCapture:
    def __init__(self, device: AudioDevice, on_audio, on_error):
        self.device = device
        self._on_audio = on_audio
        self._on_error = on_error
        self._stream = None
        self._queue: queue.Queue[np.ndarray] = queue.Queue(maxsize=256)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._rate = device.sample_rate or 48000

    def start(self) -> None:
        import sounddevice as sd

        index = self._resolve_index(sd)
        info = sd.query_devices(index)
        max_channels = max(1, int(info["max_input_channels"]))
        rate = int(round(float(info["default_samplerate"] or self.device.sample_rate or 48000)))
        self._rate = rate
        channel_options = []
        for channels in (1, min(2, max_channels), max_channels):
            if channels >= 1 and channels not in channel_options:
                channel_options.append(channels)
        last: Exception | None = None
        for channels in channel_options:
            try:
                self._stream = sd.InputStream(
                    device=index,
                    channels=channels,
                    samplerate=rate,
                    dtype="float32",
                    blocksize=2048,
                    latency="high",
                    callback=self._callback,
                )
                self._stream.start()
                last = None
                break
            except Exception as exc:
                last = exc
                if self._stream is not None:
                    self._stream.close()
                self._stream = None
        if self._stream is None:
            raise RuntimeError(f"Could not open the audio device. {last}")
        self._thread = threading.Thread(target=self._drain, name="sounddevice-drain", daemon=True)
        self._thread.start()

    def _resolve_index(self, sd) -> int:
        wanted = int(self.device.extra.get("index", -1))
        name = str(self.device.extra.get("match_name") or self.device.name)
        try:
            info = sd.query_devices(wanted)
            if name.casefold() in str(info["name"]).casefold():
                return wanted
        except Exception:
            pass
        for index, info in enumerate(sd.query_devices()):
            if name.casefold() in str(info["name"]).casefold() and int(info["max_input_channels"]) > 0:
                return index
        if wanted >= 0:
            return wanted
        raise RuntimeError("That audio device is no longer available. Click Refresh.")

    def _callback(self, indata, frames, time_info, status):
        del frames, time_info
        if status:
            log.debug("sounddevice status: %s", status)
        if self._stop.is_set():
            return
        try:
            self._queue.put_nowait(np.array(indata, dtype=np.float32, copy=True))
        except queue.Full:
            pass

    def _drain(self) -> None:
        while not self._stop.is_set():
            try:
                block = self._queue.get(timeout=0.1)
            except queue.Empty:
                continue
            try:
                self._on_audio(frames_to_mono(block), self._rate)
            except Exception as exc:
                self._on_error(str(exc))
                return

    def stop(self) -> None:
        self._stop.set()
        stream = self._stream
        self._stream = None
        if stream is not None:
            try:
                stream.stop()
                stream.close()
            except Exception:
                log.debug("sounddevice close", exc_info=True)
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None


class PulseCapture:
    def __init__(self, device: AudioDevice, on_audio, on_error):
        self.device = device
        self._on_audio = on_audio
        self._on_error = on_error
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="pulse-capture", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            import soundcard as sc

            include_loopback = bool(self.device.extra.get("loopback"))
            mic = sc.get_microphone(self.device.extra.get("pulse_id") or self.device.name, include_loopback=include_loopback)
            channels = 1 if self.device.channels <= 1 else min(2, self.device.channels)
            rates = [self.device.sample_rate or 48000, 48000, 44100, 16000]
            last: Exception | None = None
            for rate in dict.fromkeys(rates):
                try:
                    with mic.recorder(samplerate=rate, channels=channels, blocksize=2048) as recorder:
                        last = None
                        while not self._stop.is_set():
                            block = recorder.record(numframes=2048)
                            self._on_audio(frames_to_mono(block), rate)
                    break
                except Exception as exc:
                    if self._stop.is_set():
                        return
                    last = exc
            if last is not None and not self._stop.is_set():
                self._on_error(f"Could not record from {self.device.name}. {last}")
        except Exception as exc:
            if not self._stop.is_set():
                self._on_error(f"Could not record from {self.device.name}. {exc}")

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None


class ScreenCaptureKitCapture:
    def __init__(self, device: AudioDevice, on_audio, on_error):
        self.device = device
        self._on_audio = on_audio
        self._on_error = on_error
        self._stop = threading.Event()
        self._process: subprocess.Popen | None = None
        self._threads: list[threading.Thread] = []
        self._rate = 48000
        self._buffer = bytearray()
        self._lock = threading.Lock()

    def start(self) -> None:
        if sys.platform != "darwin":
            raise RuntimeError("ScreenCaptureKit system audio is only available on macOS.")
        from app.audio.macos_helper import ensure_binary

        binary = ensure_binary()
        display = int(self.device.extra.get("display_index") or 0)
        self._process = subprocess.Popen(
            [str(binary), "--display", str(display)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
        )
        self._threads = [
            threading.Thread(target=self._read_stderr, name="sck-status", daemon=True),
            threading.Thread(target=self._read_stdout, name="sck-audio", daemon=True),
        ]
        for thread in self._threads:
            thread.start()

    def _read_stderr(self) -> None:
        process = self._process
        if process is None or process.stderr is None:
            return
        for raw in iter(process.stderr.readline, b""):
            line = raw.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            log.info("system audio: %s", line)
            if line.startswith("READY"):
                for part in line.split():
                    if part.startswith("rate="):
                        try:
                            with self._lock:
                                self._rate = int(part.split("=", 1)[1])
                        except ValueError:
                            pass
            elif line.startswith("ERROR"):
                self._on_error(line[6:].strip())
                self._stop.set()
                return
        if not self._stop.is_set() and process.poll() not in (None, 0):
            self._on_error("System audio capture stopped. Check Screen & System Audio Recording permission.")

    def _read_stdout(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            return
        while not self._stop.is_set():
            chunk = process.stdout.read(8192)
            if not chunk:
                break
            with self._lock:
                self._buffer.extend(chunk)
                rate = self._rate
                usable = len(self._buffer) - (len(self._buffer) % 4)
                if usable <= 0:
                    continue
                raw = bytes(self._buffer[:usable])
                del self._buffer[:usable]
            audio = np.frombuffer(raw, dtype="<f4").copy()
            try:
                self._on_audio(audio, rate)
            except Exception as exc:
                self._on_error(str(exc))
                return

    def stop(self) -> None:
        self._stop.set()
        process = self._process
        self._process = None
        if process is not None:
            try:
                process.terminate()
                process.wait(timeout=1.5)
            except Exception:
                try:
                    process.kill()
                except Exception:
                    pass
        for thread in self._threads:
            thread.join(timeout=1.0)
        self._threads = []
