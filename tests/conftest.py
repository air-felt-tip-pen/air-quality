from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.config import WARSAW_TZ


@pytest.fixture
def fresh_timestamp() -> str:
    return (datetime.now(WARSAW_TZ) - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")


@pytest.fixture
def stale_timestamp() -> str:
    return (datetime.now(WARSAW_TZ) - timedelta(hours=10)).strftime("%Y-%m-%d %H:%M:%S")


@pytest.fixture
def sample_station_meta() -> dict:
    return {
        "city_id": 10,
        "station_id": 1,
        "station_name": "Test Station",
        "powiat": "lubelski",
        "wojewodztwo": "LUBELSKIE",
        "coords": {"lat": 51.25, "lon": 22.57},
    }


@pytest.fixture
def sample_clean_data(fresh_timestamp: str) -> dict:
    return {
        "LUBELSKIE": [
            {
                "city_id": 10,
                "station_id": 1,
                "station_name": "Lublin Test",
                "powiat": "lubelski",
                "wojewodztwo": "LUBELSKIE",
                "coords": {"lat": 51.25, "lon": 22.57},
                "overall_index": "Dobry",
                "index_rank": 2,
                "index_calc_date": fresh_timestamp,
                "index_is_fresh": True,
                "sensors_count": 1,
                "sensors": {
                    101: {
                        "sensor_id": 101,
                        "code": "PM10",
                        "name": "Pył zawieszony PM10",
                        "value": 15.0,
                        "date": fresh_timestamp,
                        "index": "Dobry",
                        "index_rank": 2,
                    }
                },
            }
        ],
        "MAZOWIECKIE": [
            {
                "city_id": 20,
                "station_id": 2,
                "station_name": "Warszawa Test",
                "powiat": "Warszawa",
                "wojewodztwo": "MAZOWIECKIE",
                "coords": {"lat": 52.23, "lon": 21.01},
                "overall_index": "Umiarkowany",
                "index_rank": 3,
                "index_calc_date": fresh_timestamp,
                "index_is_fresh": True,
                "sensors_count": 1,
                "sensors": {
                    201: {
                        "sensor_id": 201,
                        "code": "PM10",
                        "name": "Pył zawieszony PM10",
                        "value": 35.0,
                        "date": fresh_timestamp,
                        "index": "Umiarkowany",
                        "index_rank": 3,
                    }
                },
            }
        ],
    }


def make_mock_response(
    status: int, payload: dict | None = None, headers: dict | None = None
):
    resp = MagicMock()
    resp.status = status
    resp.headers = headers or {}
    resp.json = AsyncMock(return_value=payload)
    cm = AsyncMock()
    cm.__aenter__.return_value = resp
    cm.__aexit__.return_value = False
    return cm
