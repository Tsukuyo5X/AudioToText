"""Session clock that pauses with the user and ignores wall-clock gaps."""

from __future__ import annotations

import threading
import time


class SessionClock:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._elapsed = 0.0
        self._mark: float | None = None

    def start(self) -> None:
        with self._lock:
            if self._mark is None:
                self._mark = time.monotonic()

    def pause(self) -> None:
        with self._lock:
            if self._mark is not None:
                self._elapsed += time.monotonic() - self._mark
                self._mark = None

    def now(self) -> float:
        with self._lock:
            if self._mark is None:
                return self._elapsed
            return self._elapsed + (time.monotonic() - self._mark)

    def advance(self, seconds: float) -> None:
        with self._lock:
            self._elapsed += seconds

    def reset(self) -> None:
        with self._lock:
            running = self._mark is not None
            self._elapsed = 0.0
            self._mark = time.monotonic() if running else None
