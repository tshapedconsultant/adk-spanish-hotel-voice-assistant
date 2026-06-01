"""Session storage: in-process (single node) or Redis (horizontal scale).

Bounded conversation history limits context poisoning (OWASP ASI06).

Author: Andres Lage. Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .config import (
    REDIS_KEY_PREFIX,
    REDIS_SESSION_LOCK_BLOCKING_TIMEOUT,
    REDIS_SESSION_LOCK_TIMEOUT,
    REDIS_URL,
    SESSION_TIMEOUT_MINUTES,
    logger,
)

try:
    from redis.exceptions import LockError as RedisLockError
except ImportError:  # pragma: no cover - optional dependency
    RedisLockError = Exception  # type: ignore[misc, assignment]

try:
    import redis as redis_lib

    HAS_REDIS = True
except ImportError:  # pragma: no cover - optional dependency
    redis_lib = None  # type: ignore
    HAS_REDIS = False

# Max user+assistant turns kept per session (ASI06 — context poisoning mitigation).
MAX_CONVERSATION_TURNS = 20


def trim_conversation_for_llm(
    messages: List[Dict[str, str]],
    *,
    max_turns: int,
    max_chars: int,
) -> List[Dict[str, str]]:
    """Sliding window for Gemini context: last ``max_turns`` pairs, then char budget."""
    if max_turns > 0:
        cap = max(2, max_turns * 2)
        messages = messages[-cap:]
    if max_chars <= 0:
        return messages
    while messages and sum(len(m.get("content") or "") for m in messages) > max_chars:
        if len(messages) <= 2:
            messages = messages[-1:]
            break
        messages = messages[2:]
    return messages


@dataclass
class UserSession:
    """Conversation context container stored per user."""

    session_id: str
    user_id: Optional[str] = None
    conversation_history: List[Dict[str, str]] = field(default_factory=list)
    current_reservation: Optional[Dict[str, Any]] = None
    created_at: float = field(default_factory=time.time)
    last_activity: float = field(default_factory=time.time)
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False, compare=False)

    def add_message(self, role: str, content: str) -> None:
        """Track a chat message and retain only the most recent turns.

        Thread-safe via ``RLock``; safe for concurrent ``SessionManager.mutate_session``
        calls (e.g. Waitress threads). Do not call on a session from ``get_session()``
        without going through ``mutate_session`` — that bypasses the store lock.
        """
        with self._lock:
            self.conversation_history.append({"role": role, "content": content})
            self.conversation_history = self.conversation_history[-MAX_CONVERSATION_TURNS:]
            self.last_activity = time.time()

    def merge_reservation_entities(self, entities: Dict[str, Any]) -> None:
        """Merge structured routing entities into ``current_reservation`` (thread-safe)."""
        if not entities:
            return
        with self._lock:
            base = dict(self.current_reservation or {})
            gn = (entities.get("guest_name") or "").strip()
            if gn:
                base["guest_name"] = gn
            for key in ("check_in", "check_out", "room_type", "ciudad"):
                v = (entities.get(key) or "").strip()
                if v:
                    base[key] = v
            g = entities.get("guests")
            if isinstance(g, int) and g > 0:
                base["guests"] = g
            self.current_reservation = base if base else None
            self.last_activity = time.time()

    def copy_conversation_history(self) -> List[Dict[str, str]]:
        """Return a snapshot of history for LLM context (consistent under concurrency)."""
        with self._lock:
            return list(self.conversation_history)

    def copy_current_reservation(self) -> Optional[Dict[str, Any]]:
        """Return a snapshot of in-progress reservation fields."""
        with self._lock:
            if self.current_reservation is None:
                return None
            return dict(self.current_reservation)


def user_session_to_dict(session: UserSession) -> Dict[str, Any]:
    return {
        "session_id": session.session_id,
        "user_id": session.user_id,
        "conversation_history": session.conversation_history,
        "current_reservation": session.current_reservation,
        "created_at": session.created_at,
        "last_activity": session.last_activity,
    }


def user_session_from_dict(data: Dict[str, Any]) -> UserSession:
    return UserSession(
        session_id=str(data["session_id"]),
        user_id=data.get("user_id"),
        conversation_history=list(data.get("conversation_history") or []),
        current_reservation=data.get("current_reservation"),
        created_at=float(data.get("created_at") or time.time()),
        last_activity=float(data.get("last_activity") or time.time()),
    )


class SessionManager:
    """In-memory session tracker with background cleanup (single process).

    Mutations must use ``mutate_session``; ``get_session`` returns a live reference for
    read-only inspection only (prefer ``UserSession.copy_*`` snapshot helpers).
    """

    def __init__(self, timeout_minutes: Optional[int] = None):
        tm = (
            timeout_minutes if timeout_minutes is not None else SESSION_TIMEOUT_MINUTES
        )
        self.sessions: Dict[str, UserSession] = {}
        self.timeout = tm * 60
        self._lock = threading.Lock()
        self._cleanup_thread = threading.Thread(
            target=self._cleanup_loop, daemon=True
        )
        self._cleanup_thread.start()

    def create_session(self, user_id: Optional[str] = None) -> UserSession:
        with self._lock:
            session = UserSession(session_id=str(uuid.uuid4()), user_id=user_id)
            self.sessions[session.session_id] = session
            return session

    def get_session(self, session_id: str) -> Optional[UserSession]:
        with self._lock:
            return self.sessions.get(session_id)

    def mutate_session(
        self,
        session_id: str,
        mutator: Callable[[UserSession], None],
    ) -> Optional[UserSession]:
        """Apply ``mutator`` under the store lock (safe for concurrent Waitress threads)."""
        with self._lock:
            session = self.sessions.get(session_id)
            if session is None:
                return None
            mutator(session)
            return session

    def put_session(self, session: UserSession) -> None:
        """Persist updates (no-op reference for in-memory; Redis store overwrites)."""
        with self._lock:
            self.sessions[session.session_id] = session

    def delete_session(self, session_id: str) -> None:
        with self._lock:
            self.sessions.pop(session_id, None)

    def count_sessions(self) -> int:
        with self._lock:
            return len(self.sessions)

    def cleanup_expired_sessions(self, now: Optional[float] = None) -> None:
        """Public helper mainly used by tests."""
        now = now or time.time()
        with self._lock:
            expired = [
                sid
                for sid, sess in self.sessions.items()
                if now - sess.last_activity > self.timeout
            ]
            for sid in expired:
                self.sessions.pop(sid, None)

    def _cleanup_loop(self) -> None:  # pragma: no cover - background loop
        while True:
            time.sleep(300)
            self.cleanup_expired_sessions()


class RedisSessionStore:
    """Distributed session storage with TTL (share state across Waitress workers / replicas)."""

    def __init__(
        self,
        url: str,
        *,
        key_prefix: str = REDIS_KEY_PREFIX,
        timeout_minutes: Optional[int] = None,
    ):
        if not HAS_REDIS or redis_lib is None:
            raise RuntimeError("redis package required; pip install redis")
        self._r = redis_lib.Redis.from_url(url, decode_responses=True)
        self._prefix = key_prefix
        tm = (
            timeout_minutes
            if timeout_minutes is not None
            else SESSION_TIMEOUT_MINUTES
        )
        self._ttl_seconds = max(60, tm * 60)

    def _key(self, session_id: str) -> str:
        return f"{self._prefix}{session_id}"

    def _lock_key(self, session_id: str) -> str:
        return f"{self._prefix}lock:{session_id}"

    def create_session(self, user_id: Optional[str] = None) -> UserSession:
        session = UserSession(session_id=str(uuid.uuid4()), user_id=user_id)
        raw = json.dumps(user_session_to_dict(session), ensure_ascii=False)
        self._r.setex(self._key(session.session_id), self._ttl_seconds, raw)
        return session

    def get_session(self, session_id: str) -> Optional[UserSession]:
        raw = self._r.get(self._key(session_id))
        if not raw:
            return None
        try:
            data = json.loads(raw)
            sess = user_session_from_dict(data)
            self._r.expire(self._key(session_id), self._ttl_seconds)
            return sess
        except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            logger.warning("Corrupt session %s: %s", session_id, exc)
            return None

    def _release_session_lock(self, lock: Any, session_id: str, acquired: bool) -> None:
        if not acquired:
            return
        try:
            lock.release()
        except RedisLockError:
            logger.warning(
                "Redis session lock for %s expired before release (lease too short or slow mutator)",
                session_id,
            )
        except Exception as exc:  # pragma: no cover
            logger.debug("Session lock release for %s: %s", session_id, exc)

    def mutate_session(
        self,
        session_id: str,
        mutator: Callable[[UserSession], None],
    ) -> Optional[UserSession]:
        """Read-modify-write under a Redis lock (avoids lost updates across workers)."""
        lock = self._r.lock(
            self._lock_key(session_id),
            timeout=REDIS_SESSION_LOCK_TIMEOUT,
            blocking_timeout=REDIS_SESSION_LOCK_BLOCKING_TIMEOUT,
        )
        acquired = lock.acquire(blocking=True)
        if not acquired:
            logger.warning("Could not acquire session lock for %s", session_id)
            return None
        try:
            session = self.get_session(session_id)
            if session is None:
                return None
            mutator(session)
            self.put_session(session)
            return session
        finally:
            self._release_session_lock(lock, session_id, acquired)

    def put_session(self, session: UserSession) -> None:
        session.last_activity = time.time()
        raw = json.dumps(user_session_to_dict(session), ensure_ascii=False)
        self._r.setex(self._key(session.session_id), self._ttl_seconds, raw)

    def delete_session(self, session_id: str) -> None:
        self._r.delete(self._key(session_id))

    def count_sessions(self) -> int:
        n = 0
        for _ in self._r.scan_iter(match=f"{self._prefix}*", count=100):
            n += 1
        return n

    def cleanup_expired_sessions(self, now: Optional[float] = None) -> None:
        """Redis TTL handles expiry; optional manual sweep of missing keys is unnecessary."""
        del now


def create_session_store() -> SessionManager | RedisSessionStore:
    """Memory by default; set REDIS_URL for multi-process / multi-instance deployments."""
    url = REDIS_URL.strip() if REDIS_URL else ""
    if url:
        if not HAS_REDIS:
            logger.error(
                "REDIS_URL is set but redis is not installed; falling back to in-memory sessions."
            )
            return SessionManager()
        try:
            store = RedisSessionStore(url)
            logger.info("Session store: Redis (%s)", url.split("@")[-1])
            return store
        except Exception as exc:
            logger.exception("Redis connection failed; using in-memory sessions: %s", exc)
            return SessionManager()
    return SessionManager()
