import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pandas as pd
import pytest

from app.analytics.analyzer import AirQualityAnalyzer
from app.analytics.csv_creator import CsvBuilder
from app.app import BackEnd
from app.config import STATIONS_PAGE_SIZE, WARSAW_TZ
from app.normalizers.data_normalizer import DataNormalizer
from app.parsers.api_parsers import StationsParser


def _ts(hours_ago: float) -> str:
    return (datetime.now(WARSAW_TZ) - timedelta(hours=hours_ago)).strftime("%Y-%m-%d %H:%M:%S")


def _raw_station(
    station_id: int = 1,
    overall_index: str = "Dobry",
    index_calc_date: str | None = None,
    sensors: dict | None = None,
) -> dict:
    return {
        "city_id": 10,
        "station_id": station_id,
        "station_name": "Test Station",
        "powiat": "lubelski",
        "wojewodztwo": "LUBELSKIE",
        "coords": {"lat": 51.25, "lon": 22.57},
        "overall_index": overall_index,
        "index_calc_date": index_calc_date,
        "sensors": sensors or {},
    }


def _raw_sensor(sensor_id: int, code: str, value: float, date: str) -> dict:
    return {
        "sensor_id": sensor_id,
        "code": code,
        "name": code,
        "value": value,
        "date": date,
        "index": "Dobry",
    }


def test_fresh_index_with_stale_sensors_keeps_station():
    normalizer = DataNormalizer(max_sensor_age_hours=3, max_index_age_hours=4)
    raw = {
        "LUBELSKIE": [
            _raw_station(
                overall_index="Dobry",
                index_calc_date=_ts(1),
                sensors={101: _raw_sensor(101, "PM10", 20.0, _ts(10))},
            )
        ]
    }
    cleaned = normalizer.clean(raw)
    assert "LUBELSKIE" in cleaned
    station = cleaned["LUBELSKIE"][0]
    assert station["index_is_fresh"] is True
    assert station["overall_index"] == "Dobry"
    assert station["sensors_count"] == 0


def test_stale_index_with_fresh_sensors_keeps_station_and_preserves_date():
    normalizer = DataNormalizer(max_sensor_age_hours=3, max_index_age_hours=4)
    stale_date = _ts(8)
    raw = {
        "LUBELSKIE": [
            _raw_station(
                overall_index="Zły",
                index_calc_date=stale_date,
                sensors={101: _raw_sensor(101, "PM10", 15.5, _ts(1))},
            )
        ]
    }
    cleaned = normalizer.clean(raw)
    station = cleaned["LUBELSKIE"][0]
    assert station["overall_index"] == "Brak indeksu"
    assert station["index_rank"] is None
    assert station["index_is_fresh"] is False
    assert station["index_calc_date"] == stale_date
    assert station["sensors_count"] == 1


def test_stale_index_with_stale_sensors_drops_station():
    normalizer = DataNormalizer(max_sensor_age_hours=3, max_index_age_hours=4)
    raw = {
        "LUBELSKIE": [
            _raw_station(
                overall_index="Dobry",
                index_calc_date=_ts(10),
                sensors={101: _raw_sensor(101, "PM10", 12.0, _ts(10))},
            )
        ]
    }
    assert normalizer.clean(raw) == {}


def test_fresh_index_with_no_sensors_keeps_station():
    normalizer = DataNormalizer(max_sensor_age_hours=3, max_index_age_hours=4)
    raw = {
        "LUBELSKIE": [
            _raw_station(
                overall_index="Bardzo dobry",
                index_calc_date=_ts(1),
                sensors={},
            )
        ]
    }
    cleaned = normalizer.clean(raw)
    station = cleaned["LUBELSKIE"][0]
    assert station["index_is_fresh"] is True
    assert station["sensors_count"] == 0


def test_csv_builder_picks_latest_pm10_and_ignores_stale_index_date(tmp_path):
    older_date = "2026-12-23 10:00:00"
    newer_date = "2026-12-23 12:00:00"
    stale_future_like_index_date = "2026-12-23 14:00:00"
    clean_data = {
        "LUBELSKIE": [
            {
                "wojewodztwo": "LUBELSKIE",
                "powiat": "lubelski",
                "station_id": 1,
                "sensors_count": 2,
                "overall_index": "Brak indeksu",
                "index_rank": None,
                "index_calc_date": stale_future_like_index_date,
                "index_is_fresh": False,
                "sensors": {
                    1: {"code": "PM10", "value": 10.0, "date": older_date},
                    2: {"code": "PM10", "value": 25.0, "date": newer_date},
                },
            }
        ]
    }
    builder = CsvBuilder(tmp_path)
    builder.to_csv(clean_data)
    assert builder.data.loc[0, "PM10"] == 25.0
    assert builder.data.loc[0, "data_hour"] == newer_date
    assert (tmp_path / "data.csv").exists()


def test_find_best_and_worst_excludes_none_and_inne(tmp_path):
    analyzer = AirQualityAnalyzer(tmp_path)
    analyzer.data = pd.DataFrame(
        [
            {"wojewodztwo": "LUBELSKIE", "powiat": None, "PM10": 1.0},
            {"wojewodztwo": "LUBELSKIE", "powiat": "Inne", "PM10": 2.0},
            {"wojewodztwo": "INNE", "powiat": "Lublin", "PM10": 100.0},
            {"wojewodztwo": "LUBELSKIE", "powiat": "Puławy", "PM10": 10.0},
            {"wojewodztwo": "MAZOWIECKIE", "powiat": "Warszawa", "PM10": 30.0},
        ]
    )
    stats = analyzer.find_best_and_worst(["wojewodztwo", "powiat"], "PM10")
    assert stats == {
        "best_name": "LUBELSKIE — Puławy",
        "best_avg": 10.0,
        "worst_name": "MAZOWIECKIE — Warszawa",
        "worst_avg": 30.0,
    }


def test_find_best_and_worst_keeps_same_powiat_name_in_different_voivodeships(tmp_path):
    analyzer = AirQualityAnalyzer(tmp_path)
    analyzer.data = pd.DataFrame(
        [
            {"wojewodztwo": "MAZOWIECKIE", "powiat": "bielski", "PM10": 5.0},
            {"wojewodztwo": "ŚLĄSKIE", "powiat": "bielski", "PM10": 40.0},
        ]
    )
    stats = analyzer.find_best_and_worst(["wojewodztwo", "powiat"], "PM10")
    assert stats["best_name"] == "MAZOWIECKIE — bielski"
    assert stats["best_avg"] == 5.0
    assert stats["worst_name"] == "ŚLĄSKIE — bielski"
    assert stats["worst_avg"] == 40.0


def _make_response(status: int, payload: dict | None = None, headers: dict | None = None):
    resp = MagicMock()
    resp.status = status
    resp.headers = headers or {}
    resp.json = AsyncMock(return_value=payload)
    cm = AsyncMock()
    cm.__aenter__.return_value = resp
    cm.__aexit__.return_value = False
    return cm


def test_make_request_retries_on_429_with_retry_after():
    parser = StationsParser()
    session = MagicMock()
    session.get.side_effect = [
        _make_response(429, headers={"Retry-After": "1"}),
        _make_response(200, payload={"ok": True}),
    ]

    with patch("app.parsers.api_parsers.asyncio.sleep", new_callable=AsyncMock) as mock_sleep:
        result = asyncio.run(parser._make_request(session, "/station/findAll"))

    assert result == {"ok": True}
    assert session.get.call_count == 2
    mock_sleep.assert_awaited_once_with(1.0)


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


def test_backend_run_preserves_original_exception_when_save_run_fails(tmp_path):
    with patch("app.app.AirQualityRepository") as mock_repo_cls:
        repo = MagicMock()
        repo.save_run.side_effect = RuntimeError("db write failed")
        mock_repo_cls.return_value = repo

        backend = BackEnd(data_dir=tmp_path)
        backend.parser.fetch_all = MagicMock(side_effect=ValueError("parse boom"))

        with pytest.raises(ValueError, match="parse boom"):
            backend.run()

        repo.save_run.assert_called_once()
