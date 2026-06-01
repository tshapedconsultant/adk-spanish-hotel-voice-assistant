# Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.

import os

from adk_spanish_hotel_voice_assistant import config as cfg


def test_booking_simulation_blocked_in_production(monkeypatch):
    monkeypatch.setenv("BOOKING_ALLOW_SIMULATION", "true")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setattr(cfg, "BOOKING_ALLOW_SIMULATION", True, raising=False)
    assert cfg.booking_simulation_allowed() is False


def test_booking_simulation_allowed_only_when_explicit(monkeypatch):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("FLASK_ENV", raising=False)
    monkeypatch.delenv("KUBERNETES_SERVICE_HOST", raising=False)
    monkeypatch.setattr(cfg, "BOOKING_ALLOW_SIMULATION", False, raising=False)
    assert cfg.booking_simulation_allowed() is False
    monkeypatch.setattr(cfg, "BOOKING_ALLOW_SIMULATION", True, raising=False)
    assert cfg.booking_simulation_allowed() is True
