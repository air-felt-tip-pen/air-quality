from unittest.mock import AsyncMock

from app.parsers.gios_parser import GiosParser


def test_fetch_all_groups_stations_by_voivodeship_and_survives_empty_station():
    parser = GiosParser(max_concurrent=5)
    stations = [
        {
            "city_id": 1,
            "station_id": 1,
            "station_name": "S1",
            "powiat": "p1",
            "wojewodztwo": "LUBELSKIE",
            "coords": None,
        },
        {
            "city_id": 2,
            "station_id": 2,
            "station_name": "S2",
            "powiat": "p2",
            "wojewodztwo": "MAZOWIECKIE",
            "coords": None,
        },
    ]

    async def fake_sensors(_session, station_id, semaphore=None):
        if station_id == 1:
            return [
                {
                    "sensor_id": 11,
                    "code": "PM10",
                    "name": "PM10",
                    "value": 15.0,
                    "date": "2026-12-23 12:00:00",
                }
            ]
        return []

    async def fake_index(_session, station_id, semaphore=None):
        if station_id == 1:
            return {
                "overall_index": "Dobry",
                "calc_date": "2026-12-23 12:00:00",
                "pollutants": {"PM10": "Dobry"},
            }
        return {"overall_index": "Brak indeksu", "calc_date": None, "pollutants": {}}

    parser._station_parser.fetch = AsyncMock(return_value=stations)
    parser._sensor_parser.fetch = AsyncMock(side_effect=fake_sensors)
    parser._index_parser.fetch = AsyncMock(side_effect=fake_index)

    data = parser.fetch_all()
    assert set(data.keys()) == {"LUBELSKIE", "MAZOWIECKIE"}
    assert data["LUBELSKIE"][0].station_index == "Dobry"
    assert len(data["LUBELSKIE"][0].sensors) == 1
    assert data["MAZOWIECKIE"][0].station_index == "Brak indeksu"
    assert data["MAZOWIECKIE"][0].sensors == {}


def test_fetch_voivodeship_filters_case_insensitively():
    parser = GiosParser(max_concurrent=5)
    stations = [
        {
            "city_id": 1,
            "station_id": 1,
            "station_name": "S1",
            "powiat": "p1",
            "wojewodztwo": "LUBELSKIE",
            "coords": None,
        },
        {
            "city_id": 2,
            "station_id": 2,
            "station_name": "S2",
            "powiat": "p2",
            "wojewodztwo": "MAZOWIECKIE",
            "coords": None,
        },
    ]
    parser._station_parser.fetch = AsyncMock(return_value=stations)
    parser._sensor_parser.fetch = AsyncMock(return_value=[])
    parser._index_parser.fetch = AsyncMock(
        return_value={
            "overall_index": "Brak indeksu",
            "calc_date": None,
            "pollutants": {},
        }
    )

    result = parser.fetch_voivodeship("lubelskie")
    assert len(result) == 1
    assert result[0].station_id == 1
