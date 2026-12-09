"""List microphones and native speaker-loopback endpoints for the active system."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass, field

log = logging.getLogger(__name__)


@dataclass
class AudioDevice:
    id: str
    name: str
    kind: str
    backend: str
    sample_rate: int
    channels: int
    is_default: bool = False
    extra: dict = field(default_factory=dict)


def list_devices(mode: str) -> tuple[list[AudioDevice], str | None]:
    try:
        if mode == "pc":
            return _list_loopback()
        return _list_microphones()
    except Exception as exc:
        log.exception("Device listing failed")
        return [], str(exc)


def _list_loopback() -> tuple[list[AudioDevice], str | None]:
    if sys.platform == "win32":
        return _windows_loopback()
    if sys.platform == "darwin":
        return _macos_loopback()
    return _linux_loopback()


def _list_microphones() -> tuple[list[AudioDevice], str | None]:
    devices, error = _sounddevice_inputs(skip_monitors=True)
    if devices or sys.platform != "linux":
        return devices, error
    pulse_devices, pulse_error = _pulse_mics()
    return pulse_devices or devices, pulse_error or error


def _windows_loopback() -> tuple[list[AudioDevice], str | None]:
    try:
        import pyaudiowpatch as pyaudio
    except Exception as exc:
        return [], (
            "WASAPI loopback is unavailable "
            f"({exc}). Re-run the Windows setup script so PyAudioWPatch is installed."
        )
    pa = pyaudio.PyAudio()
    try:
        default_index = None
        try:
            default_index = int(pa.get_default_wasapi_loopback()["index"])
        except Exception:
            default_index = None
        devices: list[AudioDevice] = []
        seen: set[str] = set()
        for info in pa.get_loopback_device_info_generator():
            channels = int(info.get("maxInputChannels") or 0)
            if channels < 1:
                continue
            raw_name = str(info.get("name") or "Output")
            name = raw_name.replace(" [Loopback]", "").strip() or raw_name
            if name in seen:
                continue
            seen.add(name)
            index = int(info["index"])
            rate = int(round(float(info.get("defaultSampleRate") or 48000)))
            devices.append(
                AudioDevice(
                    id=f"wasapi:{index}",
                    name=name,
                    kind="loopback",
                    backend="wasapi",
                    sample_rate=rate,
                    channels=channels,
                    is_default=index == default_index,
                    extra={"index": index, "match_name": raw_name},
                )
            )
        if not devices:
            return [], (
                "No WASAPI playback device was found. Enable a speaker or headphone "
                "in Windows sound settings, then click Refresh."
            )
        devices.sort(key=lambda item: (not item.is_default, item.name.casefold()))
        return devices, None
    finally:
        pa.terminate()


def _macos_loopback() -> tuple[list[AudioDevice], str | None]:
    from app.audio.macos_helper import list_displays

    displays, error = list_displays()
    if not displays:
        return [
            AudioDevice(
                id="sck:0",
                name="System audio",
                kind="loopback",
                backend="screencapturekit",
                sample_rate=48000,
                channels=2,
                is_default=True,
                extra={"display_index": 0},
            )
        ], error
    devices = []
    for display in displays:
        index = int(display["index"])
        devices.append(
            AudioDevice(
                id=f"sck:{index}",
                name=display["name"],
                kind="loopback",
                backend="screencapturekit",
                sample_rate=48000,
                channels=2,
                is_default=index == 0,
                extra={"display_index": index},
            )
        )
    return devices, error


def _linux_loopback() -> tuple[list[AudioDevice], str | None]:
    devices, error = _pulse_loopback()
    if devices:
        return devices, None
    monitors, sd_error = _sounddevice_inputs(monitors_only=True)
    if monitors:
        return monitors, None
    return [], error or sd_error or (
        "No PipeWire or PulseAudio monitor source was found. "
        "Install pipewire-pulse and libpulse0, then click Refresh."
    )


def _pulse_loopback() -> tuple[list[AudioDevice], str | None]:
    try:
        import soundcard as sc
    except Exception as exc:
        return [], f"The soundcard package is required for Linux system audio ({exc})."
    try:
        mics = sc.all_microphones(include_loopback=True)
    except Exception as exc:
        return [], f"PulseAudio or PipeWire did not answer ({exc})."
    default_name = ""
    try:
        default_name = sc.default_speaker().name or ""
    except Exception:
        default_name = ""
    devices: list[AudioDevice] = []
    for mic in mics:
        if not getattr(mic, "isloopback", False):
            continue
        name = str(getattr(mic, "name", "") or "Output monitor")
        pulse_id = str(getattr(mic, "id", "") or name)
        channels = _channel_count(getattr(mic, "channels", 2))
        devices.append(
            AudioDevice(
                id=f"pulse:{pulse_id}",
                name=name,
                kind="loopback",
                backend="pulse",
                sample_rate=48000,
                channels=max(1, channels),
                is_default=bool(default_name) and default_name in name,
                extra={"pulse_id": pulse_id, "loopback": True},
            )
        )
    devices.sort(key=lambda item: (not item.is_default, item.name.casefold()))
    return devices, None


def _pulse_mics() -> tuple[list[AudioDevice], str | None]:
    try:
        import soundcard as sc
    except Exception as exc:
        return [], str(exc)
    try:
        mics = sc.all_microphones(include_loopback=False)
    except Exception as exc:
        return [], str(exc)
    devices = []
    for index, mic in enumerate(mics):
        if getattr(mic, "isloopback", False):
            continue
        name = str(getattr(mic, "name", "") or f"Microphone {index + 1}")
        pulse_id = str(getattr(mic, "id", "") or name)
        devices.append(
            AudioDevice(
                id=f"pulse-mic:{pulse_id}",
                name=name,
                kind="mic",
                backend="pulse",
                sample_rate=48000,
                channels=max(1, _channel_count(getattr(mic, "channels", 1))),
                is_default=index == 0,
                extra={"pulse_id": pulse_id, "loopback": False},
            )
        )
    return devices, None


def _sounddevice_inputs(
    *,
    skip_monitors: bool = False,
    monitors_only: bool = False,
) -> tuple[list[AudioDevice], str | None]:
    try:
        import sounddevice as sd
    except Exception as exc:
        return [], f"sounddevice is unavailable ({exc})."
    try:
        records = list(sd.query_devices())
        hostapis = list(sd.query_hostapis())
    except Exception as exc:
        return [], f"Could not query audio devices ({exc})."
    preferred = _preferred_hostapi(hostapis)
    default_input = _default_input_index(sd)
    devices = _collect_inputs(
        records,
        preferred=preferred,
        default_input=default_input,
        skip_monitors=skip_monitors,
        monitors_only=monitors_only,
    )
    if not devices and preferred is not None:
        devices = _collect_inputs(
            records,
            preferred=None,
            default_input=default_input,
            skip_monitors=skip_monitors,
            monitors_only=monitors_only,
        )
    if not devices:
        return [], None
    devices.sort(key=lambda item: (not item.is_default, item.name.casefold()))
    return devices, None


def _collect_inputs(
    records,
    *,
    preferred: int | None,
    default_input: int | None,
    skip_monitors: bool,
    monitors_only: bool,
) -> list[AudioDevice]:
    devices: list[AudioDevice] = []
    seen: set[str] = set()
    for index, info in enumerate(records):
        if int(info.get("max_input_channels") or 0) < 1:
            continue
        if preferred is not None and int(info.get("hostapi") or -1) != preferred:
            continue
        name = str(info.get("name") or f"Input {index}")
        monitor = _looks_like_monitor(name)
        if skip_monitors and monitor:
            continue
        if monitors_only and not monitor:
            continue
        key = name.casefold()
        if key in seen:
            continue
        seen.add(key)
        rate = int(round(float(info.get("default_samplerate") or 48000)))
        channels = int(info.get("max_input_channels") or 1)
        devices.append(
            AudioDevice(
                id=f"sd:{index}",
                name=name,
                kind="loopback" if monitors_only else "mic",
                backend="sounddevice",
                sample_rate=rate or 48000,
                channels=channels,
                is_default=index == default_input,
                extra={"index": index, "match_name": name},
            )
        )
    return devices


def _looks_like_monitor(name: str) -> bool:
    lowered = name.casefold()
    return "monitor" in lowered or lowered.endswith("[loopback]")


def _preferred_hostapi(hostapis) -> int | None:
    wanted = ()
    if sys.platform == "win32":
        wanted = ("WASAPI",)
    elif sys.platform == "darwin":
        wanted = ("CORE AUDIO",)
    else:
        wanted = ("PULSE", "PIPEWIRE", "JACK", "ALSA")
    for needle in wanted:
        for index, api in enumerate(hostapis):
            if needle in str(api.get("name") or "").upper():
                return index
    return None


def _default_input_index(sd) -> int | None:
    try:
        device = sd.default.device
        if isinstance(device, (list, tuple)):
            value = device[0]
        else:
            value = device
        if value is None or int(value) < 0:
            return None
        return int(value)
    except Exception:
        return None


def _channel_count(value) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, (list, tuple)):
        return len(value)
    return 1
