"""PCM downmix helpers. Capture always hands the pipeline mono float32."""

from __future__ import annotations

import numpy as np


def float_interleaved_to_mono(data: np.ndarray, channels: int) -> np.ndarray:
    samples = np.asarray(data, dtype=np.float32).reshape(-1)
    channels = max(1, int(channels))
    if channels == 1:
        return np.nan_to_num(samples, nan=0.0, posinf=0.0, neginf=0.0)
    usable = samples.size - (samples.size % channels)
    frames = samples[:usable].reshape(-1, channels)
    if channels > 2:
        frames = frames[:, :2]
    mono = frames.mean(axis=1).astype(np.float32)
    return np.nan_to_num(mono, nan=0.0, posinf=0.0, neginf=0.0)


def pcm16_interleaved_to_mono(data: np.ndarray, channels: int) -> np.ndarray:
    samples = np.asarray(data, dtype=np.int16).reshape(-1)
    channels = max(1, int(channels))
    if channels == 1:
        mono = samples.astype(np.float32) / 32768.0
        return mono
    usable = samples.size - (samples.size % channels)
    frames = samples[:usable].reshape(-1, channels).astype(np.float32)
    if channels > 2:
        frames = frames[:, :2]
    mono = frames.mean(axis=1) / 32768.0
    return mono.astype(np.float32)


def frames_to_mono(data: np.ndarray) -> np.ndarray:
    """Downmix a soundcard/sounddevice array shaped (frames,) or (frames, channels)."""
    audio = np.asarray(data, dtype=np.float32)
    if audio.ndim == 1:
        mono = audio
    elif audio.ndim == 2:
        channels = audio.shape[1]
        used = audio[:, :2] if channels > 2 else audio
        mono = used.mean(axis=1)
    else:
        raise ValueError(f"Unexpected audio shape {audio.shape}")
    return np.nan_to_num(np.ascontiguousarray(mono, dtype=np.float32), nan=0.0, posinf=0.0, neginf=0.0)
