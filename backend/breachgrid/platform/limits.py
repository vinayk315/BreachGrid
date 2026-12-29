"""Limits on how often something may happen."""

import threading
import time
from collections import defaultdict
from collections.abc import Callable


class AttemptLimiter:
    """Allows a number of attempts per key within a sliding window."""

    def __init__(self, limit: int, window: float, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = limit
        self._window = window
        self._clock = clock
        self._attempts: defaultdict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def take(self, key: str) -> int:
        """Count one attempt. Returns 0 when allowed, otherwise the seconds to wait."""
        with self._lock:
            now = self._clock()
            if len(self._attempts) > 10_000:
                self._forget_expired(now)
            recent = [at for at in self._attempts[key] if now - at < self._window]
            self._attempts[key] = recent
            if len(recent) >= self._limit:
                return max(1, int(recent[0] + self._window - now) + 1)
            recent.append(now)
            return 0

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)

    def _forget_expired(self, now: float) -> None:
        for key in [k for k, times in self._attempts.items() if not times or now - times[-1] >= self._window]:
            del self._attempts[key]
