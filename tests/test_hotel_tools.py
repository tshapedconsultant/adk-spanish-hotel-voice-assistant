# Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.

"""Hotel tool parsing (parallel function calls)."""

from unittest.mock import MagicMock

from adk_spanish_hotel_voice_assistant.hotel_tools import (
    HOTEL_SEARCH_FUNCTION_NAME,
    parse_function_call,
    parse_function_calls,
)


def _response_with_calls(calls: list) -> MagicMock:
    parts = []
    for name, args in calls:
        fc = MagicMock()
        fc.name = name
        fc.args = args
        part = MagicMock()
        part.function_call = fc
        parts.append(part)
    content = MagicMock()
    content.parts = parts
    candidate = MagicMock()
    candidate.content = content
    response = MagicMock()
    response.candidates = [candidate]
    return response


def test_parse_function_calls_collects_all_parallel_calls():
    response = _response_with_calls(
        [
            (HOTEL_SEARCH_FUNCTION_NAME, {"ciudad": "Madrid", "check_in": "2026-07-01", "check_out": "2026-07-03"}),
            (HOTEL_SEARCH_FUNCTION_NAME, {"ciudad": "Barcelona", "check_in": "2026-07-01", "check_out": "2026-07-03"}),
        ]
    )
    parsed = parse_function_calls(response)
    assert len(parsed) == 2
    assert parsed[0]["args"]["ciudad"] == "Madrid"
    assert parsed[1]["args"]["ciudad"] == "Barcelona"
    assert parse_function_call(response)["name"] == HOTEL_SEARCH_FUNCTION_NAME
