# Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.

"""Gemini file deletion retries after transcription."""

from unittest.mock import MagicMock, patch

from adk_spanish_hotel_voice_assistant.transcribe import _delete_gemini_file_with_retry


@patch("adk_spanish_hotel_voice_assistant.transcribe.time.sleep")
@patch("adk_spanish_hotel_voice_assistant.transcribe.genai")
@patch("adk_spanish_hotel_voice_assistant.transcribe.HAS_GEMINI", True)
def test_delete_gemini_file_retries_then_succeeds(mock_genai, mock_sleep):
    mock_genai.delete_file.side_effect = [RuntimeError("429"), RuntimeError("timeout"), None]

    ok = _delete_gemini_file_with_retry("files/abc123", max_attempts=4, initial_delay_sec=0.01)

    assert ok is True
    assert mock_genai.delete_file.call_count == 3
    assert mock_sleep.call_count == 2


@patch("adk_spanish_hotel_voice_assistant.transcribe.time.sleep")
@patch("adk_spanish_hotel_voice_assistant.transcribe.genai")
@patch("adk_spanish_hotel_voice_assistant.transcribe.HAS_GEMINI", True)
def test_delete_gemini_file_returns_false_after_exhausted_retries(mock_genai, mock_sleep):
    mock_genai.delete_file.side_effect = RuntimeError("unavailable")

    ok = _delete_gemini_file_with_retry("files/abc123", max_attempts=3, initial_delay_sec=0.01)

    assert ok is False
    assert mock_genai.delete_file.call_count == 3
