# Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.

"""Sliding-window rate limiter."""

import threading
import time

from adk_spanish_hotel_voice_assistant.throttler import SlidingWindowLimiter


def test_limiter_blocks_after_limit():
    limiter = SlidingWindowLimiter(2, window_sec=60.0)
    assert limiter.allow("ip-a") is True
    assert limiter.allow("ip-a") is True
    assert limiter.allow("ip-a") is False


def test_limiter_is_thread_safe_under_contention():
    limiter = SlidingWindowLimiter(50, window_sec=60.0, max_keys=100)
    allowed = []

    def worker():
        for _ in range(20):
            if limiter.allow("shared"):
                allowed.append(1)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert len(allowed) == 50


def test_limiter_drops_empty_buckets_after_window():
    limiter = SlidingWindowLimiter(5, window_sec=0.05, max_keys=10)
    assert limiter.allow("ip-x")
    time.sleep(0.06)
    assert limiter.allow("ip-x")
    with limiter._lock:
        assert "ip-x" in limiter._hits


def test_limiter_gc_removes_stale_keys_below_max_keys():
    limiter = SlidingWindowLimiter(
        10,
        window_sec=0.05,
        max_keys=10_000,
        gc_interval_sec=0.01,
    )
    for i in range(50):
        limiter.allow(f"ip-{i}")
    with limiter._lock:
        assert len(limiter._hits) == 50

    time.sleep(0.08)
    limiter.allow("ip-trigger-gc")

    with limiter._lock:
        # Stale IPs purged by periodic GC; only the fresh key should remain.
        assert "ip-trigger-gc" in limiter._hits
        assert len(limiter._hits) == 1
