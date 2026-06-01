# Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.

"""TTS interrupt behaviour (no real pyttsx3)."""

import queue
from unittest.mock import MagicMock, patch

from adk_spanish_hotel_voice_assistant import voice as voice_mod


@patch.object(voice_mod, "HAS_TTS", True)
@patch.object(voice_mod, "HAS_SR", True)
@patch.object(voice_mod, "sr", MagicMock(), create=True)
@patch.object(voice_mod, "pyttsx3", MagicMock(), create=True)
def test_interrupt_uses_cooperative_cancel_not_engine_stop():
    engine = MagicMock()
    voice_mod.pyttsx3.init.return_value = engine

    vio = voice_mod.VoiceIO()
    vio._tts_queue.put("frase pendiente uno")
    vio._tts_queue.put("frase pendiente dos")

    vio.interrupt()

    engine.stop.assert_not_called()
    assert vio._cancel_speech.is_set()
    assert vio._tts_queue.empty()

    vio.shutdown()


@patch.object(voice_mod, "HAS_TTS", True)
@patch.object(voice_mod, "HAS_SR", True)
@patch.object(voice_mod, "sr", MagicMock(), create=True)
@patch.object(voice_mod, "pyttsx3", MagicMock(), create=True)
def test_speak_text_aborts_mid_utterance_when_cancelled():
    engine = MagicMock()
    voice_mod.pyttsx3.init.return_value = engine

    vio = voice_mod.VoiceIO()
    vio._cancel_speech.set()
    vio._speak_text(engine, "Primera frase. Segunda frase.")

    engine.say.assert_not_called()
    engine.runAndWait.assert_not_called()
