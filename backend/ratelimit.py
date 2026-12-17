"""One budget for every broker request. Never blocks: when it is spent, callers get a wait time to show."""
from __future__ import annotations

import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, max_per_min: int = 60, clock=time.monotonic):
        self.max = max_per_min
        self._clock = clock
        self._sent: deque[float] = deque()
        self._pause_until = 0.0
        self.total = 0                   # requests ever granted; callers diff it to count their own
        self._lock = threading.Lock()

    def try_acquire(self) -> float:
        """0.0 and the request is counted, or the seconds to wait (nothing counted)."""
        with self._lock:
            now = self._clock()
            if now < self._pause_until:
                return self._pause_until - now
            while self._sent and now - self._sent[0] >= 60.0:
                self._sent.popleft()
            if len(self._sent) >= self.max:
                return 60.0 - (now - self._sent[0]) if self._sent else 60.0     # max 0: nothing is ever allowed
            self._sent.append(now)
            self.total += 1
            return 0.0

    def pause(self, seconds: float) -> None:
        """A 429 came back: stop everything for `seconds`. A shorter pause never shortens a longer one."""
        with self._lock:
            self._pause_until = max(self._pause_until, self._clock() + max(1.0, seconds))
