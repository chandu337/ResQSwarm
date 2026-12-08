"""Process-local sliding-window rate limiter for mutation endpoints.

NOTE: This implementation stores request timestamps in process memory and is
intended for single-instance protection. Multi-instance Cloud Run deployments
require a shared external store (e.g., Memorystore/Redis) or Cloud Armor for
distributed rate limiting.
"""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter keyed by client identity."""

    def __init__(
        self,
        *,
        max_requests: int = 30,
        window_seconds: int = 60,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max_requests = max_requests
        self._window_seconds = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> tuple[bool, int]:
        """Record a hit and return (allowed, retry_after_seconds)."""
        now = self._clock()
        cutoff = now - self._window_seconds
        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self._max_requests:
                retry_after = max(1, int(self._window_seconds - (now - bucket[0])) + 1)
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all recorded rate-limit buckets."""
        with self._lock:
            self._hits.clear()
