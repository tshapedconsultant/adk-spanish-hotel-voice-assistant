# Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.

"""Redis session lock release edge cases."""

from unittest.mock import MagicMock

import pytest

from adk_spanish_hotel_voice_assistant.sessions import HAS_REDIS, RedisSessionStore

pytestmark = pytest.mark.skipif(not HAS_REDIS, reason="redis package not installed")


def test_release_session_lock_swallows_lock_error():
    from redis.exceptions import LockError

    store = RedisSessionStore.__new__(RedisSessionStore)
    lock = MagicMock()
    lock.release.side_effect = LockError("lock no longer owned")

    store._release_session_lock(lock, "session-uuid", acquired=True)
    lock.release.assert_called_once()


def test_release_session_lock_skips_when_not_acquired():
    store = RedisSessionStore.__new__(RedisSessionStore)
    lock = MagicMock()

    store._release_session_lock(lock, "session-uuid", acquired=False)
    lock.release.assert_not_called()
