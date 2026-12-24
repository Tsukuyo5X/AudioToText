"""Streaming linear resampler. Speech does not need a production SRC filter."""

from __future__ import annotations

import numpy as np


class StreamResampler:
    def __init__(self, src_rate: int, dst_rate: int = 16000):
        self.src_rate = int(src_rate)
        self.dst_rate = int(dst_rate)
        self._prev = np.zeros(0, dtype=np.float32)
        self._phase = 0

    def process(self, chunk: np.ndarray) -> np.ndarray:
        chunk = np.asarray(chunk, dtype=np.float32).reshape(-1)
        if chunk.size == 0:
            return chunk
        if self.src_rate == self.dst_rate or self.src_rate <= 0:
            return np.ascontiguousarray(chunk, dtype=np.float32)
        # At common capture rates (48/32 kHz), every output sample lands
        # exactly on an input sample. Keep the stride across callback boundaries.
        if self.src_rate % self.dst_rate == 0:
            stride = self.src_rate // self.dst_rate
            start = self._phase
            self._phase = (start - chunk.size) % stride
            return chunk[start::stride].copy()
        data = np.concatenate((self._prev, chunk)) if self._prev.size else chunk
        # Phase is in integer ticks of 1/dst_rate input samples. Retain the
        # last point for interpolation across arbitrary callback boundaries.
        limit = (data.size - 1) * self.dst_rate
        ticks = np.arange(self._phase, limit, self.src_rate, dtype=np.int64)
        self._phase += ticks.size * self.src_rate - limit
        self._prev = data[-1:].copy()
        left, remainder = np.divmod(ticks, self.dst_rate)
        frac = remainder.astype(np.float32) / self.dst_rate
        return (data[left] + (data[left + 1] - data[left]) * frac).astype(np.float32, copy=False)
