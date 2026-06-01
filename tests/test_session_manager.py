# Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.

import threading
import time

from adk_spanish_hotel_voice_assistant import SessionManager


def test_session_cleanup_removes_expired_sessions():
    manager = SessionManager(timeout_minutes=0)  # immediate expiration
    session = manager.create_session()

    # Force last activity in the past
    session.last_activity = time.time() - 100

    manager.cleanup_expired_sessions(now=time.time())

    assert manager.get_session(session.session_id) is None


def test_conversation_history_is_bounded():
    from adk_spanish_hotel_voice_assistant.sessions import MAX_CONVERSATION_TURNS

    manager = SessionManager(timeout_minutes=60)
    session = manager.create_session()
    sid = session.session_id
    for i in range(MAX_CONVERSATION_TURNS + 5):
        manager.mutate_session(sid, lambda s, n=i: s.add_message("user", f"turn-{n}"))
    session = manager.get_session(sid)
    assert session is not None
    assert len(session.conversation_history) == MAX_CONVERSATION_TURNS
    assert session.conversation_history[0]["content"] == f"turn-5"


def test_mutate_session_is_thread_safe():
    manager = SessionManager(timeout_minutes=60)
    session = manager.create_session()
    sid = session.session_id

    def worker(i: int) -> None:
        manager.mutate_session(
            sid,
            lambda s: s.add_message("user", f"msg-{i}"),
        )

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    final = manager.get_session(sid)
    assert final is not None
    assert len(final.conversation_history) == 20


def test_trim_conversation_for_llm_limits_turns_and_chars():
    from adk_spanish_hotel_voice_assistant.sessions import trim_conversation_for_llm

    msgs = [{"role": "user", "content": "x" * 500} for _ in range(30)]
    trimmed = trim_conversation_for_llm(msgs, max_turns=3, max_chars=2000)
    assert len(trimmed) <= 6
    assert sum(len(m["content"]) for m in trimmed) <= 2000


