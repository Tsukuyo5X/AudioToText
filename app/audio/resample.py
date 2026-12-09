"""Streaming linear resampler. Speech does not need a production SRC filter."""

from __future__ import annotations

import numpy as np


class StreamResampler:
    def __init__(self, src_rate: int, dst_rate: int = 16000):
        self.src_rate = int(src_rate)
        self.dst_rate = int(dst_rate)
        self._prev = np.zeros(0, dtype=np.float32)
        self._phase = 0.0

    def process(self, chunk: np.ndarray) -> np.ndarray:
        chunk = np.asarray(chunk, dtype=np.float32).reshape(-1)
        if chunk.size == 0:
            return chunk
        if self.src_rate == self.dst_rate or self.src_rate <= 0:
            return np.ascontiguousarray(chunk, dtype=np.float32)
        data = np.concatenate((self._prev, chunk)) if self._prev.size else chunk
        step = self.src_rate / self.dst_rate
        idx = self._phase
        limit = data.shape[0] - 1
        if limit <= 0:
            self._prev = data
            return np.zeros(0, dtype=np.float32)
        positions = []
        while idx < limit:
            positions.append(idx)
            idx += step
        if not positions:
            self._prev = data[-1:]
            self._phase = 0.0
            return np.zeros(0, dtype=np.float32)
        pos = np.asarray(positions, dtype=np.float64)
        left = pos.astype(np.int32)
        frac = (pos - left).astype(np.float32)
        out = data[left] * (1.0 - frac) + data[left + 1] * frac
        start = max(0, int(idx) - 1)
        if start >= data.shape[0]:
            self._prev = data[-1:]
            self._phase = 0.0
        else:
            self._prev = data[start:]
            self._phase = float(idx - start)
        return np.ascontiguousarray(out, dtype=np.float32)
