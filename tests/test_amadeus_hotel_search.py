# Copyright (c) 2026 Andres Lage. GNU GPL v3.0 — see LICENSE.

"""Amadeus hotel search (mocked HTTP)."""

import pytest
from unittest.mock import MagicMock, patch

from datetime import datetime, timedelta

from adk_spanish_hotel_voice_assistant.hotel_search import (
    buscar_disponibilidad_hotel,
    resolve_city_iata,
    validate_stay_dates,
)


def test_validate_stay_dates_rejects_past_and_inverted_ranges():
    today = datetime.now().date()
    yesterday = (today - timedelta(days=1)).strftime("%Y-%m-%d")
    ok_in = (today + timedelta(days=5)).strftime("%Y-%m-%d")
    ok_out = (today + timedelta(days=10)).strftime("%Y-%m-%d")
    bad_out = (today + timedelta(days=3)).strftime("%Y-%m-%d")

    assert validate_stay_dates(yesterday, ok_out)[0] is False
    assert validate_stay_dates(ok_in, bad_out)[0] is False
    assert validate_stay_dates(ok_in, ok_out)[0] is True


@patch("adk_spanish_hotel_voice_assistant.hotel_search.amadeus_configured", return_value=True)
def test_buscar_skips_amadeus_on_invalid_date_range(_mock_cfg):
    today = datetime.now().date()
    cin = (today + timedelta(days=5)).strftime("%Y-%m-%d")
    cout = (today + timedelta(days=2)).strftime("%Y-%m-%d")
    out = buscar_disponibilidad_hotel("Madrid", cin, cout)
    assert out["ok"] is False
    assert out["error"] == "check_out_no_posterior"


def test_resolve_city_iata_las_palmas():
    assert resolve_city_iata("Las Palmas") == "LPA"


def test_resolve_city_iata_rejects_short_false_positives():
    assert resolve_city_iata("san") is None


def test_resolve_city_iata_madrid_name_before_iata_code():
    assert resolve_city_iata("Madrid") == "MAD"
    assert resolve_city_iata("madrid") == "MAD"
    assert resolve_city_iata("MAD") == "MAD"


@pytest.mark.parametrize(
    "label,expected",
    [
        ("mad", None),
        ("Mad", None),
        ("MADD", None),
        ("MAD", "MAD"),
        ("madrid", "MAD"),
        ("Madrid", "MAD"),
        ("xyz", None),
    ],
)
def test_resolve_city_iata_documented_edge_cases(label, expected):
    assert resolve_city_iata(label) == expected


@patch("adk_spanish_hotel_voice_assistant.hotel_search.amadeus_configured", return_value=False)
def test_buscar_sin_credenciales(_mock_cfg):
    out = buscar_disponibilidad_hotel("Las Palmas", "2026-06-10", "2026-06-12")
    assert out["ok"] is False
    assert out["error"] == "amadeus_not_configured"


@patch("adk_spanish_hotel_voice_assistant.hotel_search.amadeus_configured", return_value=True)
@patch("adk_spanish_hotel_voice_assistant.hotel_search.amadeus_get")
def test_buscar_devuelve_hoteles(mock_get, _mock_cfg):
    mock_get.return_value = {
        "data": [
            {
                "available": True,
                "hotel": {
                    "hotelId": "HOTEL1",
                    "name": "Hotel Urban Las Palmas",
                    "cityCode": "LPA",
                },
                "offers": [
                    {
                        "id": "OFFER1",
                        "checkInDate": "2026-06-10",
                        "checkOutDate": "2026-06-12",
                        "price": {"currency": "EUR", "total": "58.00"},
                        "room": {"description": {"text": "Doble"}},
                    }
                ],
            }
        ]
    }
    out = buscar_disponibilidad_hotel(
        "Las Palmas", "2026-06-10", "2026-06-12", huespedes=2
    )
    assert out["ok"] is True
    assert out["city_code"] == "LPA"
    assert len(out["hoteles"]) == 1
    assert out["hoteles"][0]["nombre"] == "Hotel Urban Las Palmas"
    assert out["hoteles"][0]["precio_total"] == "58.00"


@patch("adk_spanish_hotel_voice_assistant.amadeus_client.requests.post")
@patch("adk_spanish_hotel_voice_assistant.amadeus_client.AMADEUS_CLIENT_ID", "id")
@patch("adk_spanish_hotel_voice_assistant.amadeus_client.AMADEUS_CLIENT_SECRET", "secret")
def test_oauth_token_cached(mock_post):
    from adk_spanish_hotel_voice_assistant import amadeus_client as ac

    ac._TOKEN_CACHE["access_token"] = None
    ac._TOKEN_CACHE["expires_at"] = 0

    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {"access_token": "tok123", "expires_in": 3600}
    mock_post.return_value = resp

    assert ac.get_access_token() == "tok123"
    assert ac.get_access_token() == "tok123"
    mock_post.assert_called_once()
