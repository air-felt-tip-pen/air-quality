import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.config import STATIONS_PAGE_SIZE
from app.parsers.api_parsers import IndexParser, SensorParser, StationsParser
from tests.conftest import make_mock_response


def test_make_request_retries_on_429_with_retry_after():
    parser = StationsParser()
    session = MagicMock()
    session.get.side_effect = [
        make_mock_response(429, headers={"Retry-After": "1"}),
        make_mock_response(200, payload={"ok": True}),
    ]

    with patch(
        "app.parsers.api_parsers.asyncio.sleep", new_callable=AsyncMock
    ) as mock_sleep:
        result = asyncio.run(parser._make_request(session, "/station/findAll"))

    assert result == {"ok": True}
    assert session.get.call_count == 2
    mock_sleep.assert_awaited_once_with(1.0)


def test_make_request_does_not_retry_on_400():
    parser = StationsParser()
    session = MagicMock()
    session.get.side_effect = [make_mock_response(400)]

    with patch(
        "app.parsers.api_parsers.asyncio.sleep", new_callable=AsyncMock
    ) as mock_sleep:
        result = asyncio.run(parser._make_request(session, "/station/findAll"))

    assert result is None
    assert session.get.call_count == 1
    mock_sleep.assert_not_awaited()


def test_stations_parser_raises_on_failed_second_page():
    parser = StationsParser()
    first_page = {
        "Lista stacji pomiarowych": [
            {"Identyfikator stacji": i, "Nazwa stacji": f"S{i}"}
            for i in range(STATIONS_PAGE_SIZE)
        ],
        "totalPages": 2,
    }
    parser._make_request = AsyncMock(side_effect=[first_page, None])

    with pytest.raises(ConnectionError, match="page 1"):
        asyncio.run(parser.fetch(MagicMock()))


def test_stations_parser_sets_missing_powiat_to_none():
    parser = StationsParser()
    page = {
        "Lista stacji pomiarowych": [
            {
                "Identyfikator miasta": 1,
                "Identyfikator stacji": 100,
                "Nazwa stacji": "No Powiat Station",
                "Powiat": None,
                "Województwo": "LUBELSKIE",
                "WGS84 φ N": "51.2",
                "WGS84 λ E": "22.5",
            }
        ],
        "totalPages": 1,
    }
    parser._make_request = AsyncMock(return_value=page)

    stations = asyncio.run(parser.fetch(MagicMock()))
    assert len(stations) == 1
    assert stations[0]["powiat"] is None
    assert stations[0]["wojewodztwo"] == "LUBELSKIE"


def test_sensor_parser_picks_latest_non_null_and_skips_missing_sensor_id(
    fresh_timestamp, stale_timestamp
):
    parser = SensorParser()
    sensors_payload = {
        "Lista stanowisk pomiarowych dla podanej stacji": [
            {
                "Identyfikator stanowiska": 101,
                "Wskaźnik": "Pył PM10",
                "Wskaźnik - kod": "PM10",
            },
            {
                "Identyfikator stanowiska": None,
                "Wskaźnik": "Pył PM10",
                "Wskaźnik - kod": "PM10",
            },
            {"Identyfikator stanowiska": 102, "Wskaźnik": "CO", "Wskaźnik - kod": "CO"},
        ]
    }
    sensor_data_payload = {
        "Lista danych pomiarowych": [
            {"Data": stale_timestamp, "Wartość": 10.0},
            {"Data": fresh_timestamp, "Wartość": 22.5},
        ]
    }
    parser._make_request = AsyncMock(side_effect=[sensors_payload, sensor_data_payload])

    result = asyncio.run(parser.fetch(MagicMock(), station_id=1))
    assert len(result) == 1
    assert result[0]["sensor_id"] == 101
    assert result[0]["value"] == 22.5
    assert result[0]["date"] == fresh_timestamp


def test_index_parser_handles_missing_data_and_both_key_spellings():
    parser = IndexParser()

    parser._make_request = AsyncMock(return_value=None)
    missing = asyncio.run(parser.fetch(MagicMock(), station_id=1))
    assert missing == {
        "overall_index": "Brak indeksu",
        "calc_date": None,
        "pollutants": {},
    }

    payload = {
        "AqIndex": {
            "Nazwa kategorii indeksu": "Dobry",
            "Data wykonania obliczeń indeksu": "2026-12-23 12:00:00",
            "Nazwa kategorii indeksu dla wskaźnika PM10": "Dobry",
            "Nazwa kategorii indeksu dla wskażnika O3": "Bardzo dobry",
        }
    }
    parser._make_request = AsyncMock(return_value=payload)
    parsed = asyncio.run(parser.fetch(MagicMock(), station_id=1))
    assert parsed["overall_index"] == "Dobry"
    assert parsed["pollutants"]["PM10"] == "Dobry"
    assert parsed["pollutants"]["O3"] == "Bardzo dobry"
    assert parsed["pollutants"]["NO2"] == "Brak indeksu"
