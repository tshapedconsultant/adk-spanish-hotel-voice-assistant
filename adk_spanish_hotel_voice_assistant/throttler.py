"""Sliding-window rate limiter for webhook endpoints (abuse mitigation).

Per-process only: with multiple Waitress workers or replicas the effective limit
scales roughly with instance count unless a shared store (e.g. Redis) is added.

Author: Andres Lage. Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import DefaultDict, List


class SlidingWindowLimiter:
    """Allow up to ``limit`` events per ``window_sec`` per key (e.g. client IP)."""

    def __init__(
        self,
        limit: int,
        window_sec: float = 60.0,
        *,
        max_keys: int = 10_000,
        gc_interval_sec: float = 60.0,
    ) -> None:
        self.limit = limit
        self.window_sec = window_sec
        self.max_keys = max(1, max_keys)
        self._gc_interval_sec = max(0.0, gc_interval_sec)
        self._hits: DefaultDict[str, List[float]] = defaultdict(list)
        self._lock = threading.Lock()
        self._last_gc_at = 0.0

    def _compact_and_purge(self, cutoff: float) -> None:
        """Remove keys with no hits inside the sliding window."""
        stale: List[str] = []
        for key, bucket in list(self._hits.items()):
            fresh = [t for t in bucket if t > cutoff]
            if fresh:
                self._hits[key] = fresh
            else:
                stale.append(key)
        for key in stale:
            del self._hits[key]

    def _maybe_gc(self, cutoff: float) -> None:
        """Full-table sweep on a timer so idle keys release memory below ``max_keys``."""
        now = time.time()
        if self._gc_interval_sec > 0 and now - self._last_gc_at < self._gc_interval_sec:
            return
        self._compact_and_purge(cutoff)
        self._last_gc_at = now

    def allow(self, key: str) -> bool:
        if self.limit <= 0:
            return True
        now = time.time()
        cutoff = now - self.window_sec
        with self._lock:
            self._maybe_gc(cutoff)
            if len(self._hits) > self.max_keys:
                self._compact_and_purge(cutoff)
            bucket = self._hits[key]
            bucket[:] = [t for t in bucket if t > cutoff]
            if not bucket:
                del self._hits[key]
                bucket = self._hits[key]
            if len(bucket) >= self.limit:
                return False
            bucket.append(now)
            return True
