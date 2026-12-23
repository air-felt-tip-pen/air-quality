from app.parsers.station_data import StationData


def test_station_data_properties_to_dict_and_str(sample_station_meta, stale_timestamp):
    sensors = [
        {
            "sensor_id": 101,
            "code": "PM10",
            "name": "PM10",
            "value": 18.0,
            "date": stale_timestamp,
        },
        {"sensor_id": 102, "code": "O3", "name": "O3", "value": None, "date": None},
        {
            "sensor_id": None,
            "code": "NO2",
            "name": "NO2",
            "value": 5.0,
            "date": stale_timestamp,
        },
    ]
    aq_index = {
        "overall_index": "Dobry",
        "calc_date": stale_timestamp,
        "pollutants": {"PM10": "Dobry", "O3": "Bardzo dobry"},
    }
    st = StationData(sample_station_meta, sensors, aq_index)

    assert st.city_id == 10
    assert st.station_id == 1
    assert st.station_name == "Test Station"
    assert st.powiat == "lubelski"
    assert st.wojewodztwo == "LUBELSKIE"
    assert st.coords == {"lat": 51.25, "lon": 22.57}
    assert st.station_index == "Dobry"
    assert str(st) == "LUBELSKIE lubelski 1 (Test Station): Dobry"
    assert repr(st) == str(st)

    data = st.to_dict()
    assert set(data["sensors"].keys()) == {101, 102}
    assert data["sensors"][101]["index"] == "Dobry"
    assert data["sensors"][102]["index"] == "Brak indeksu"
    assert data["index_calc_date"] == stale_timestamp


def test_station_data_with_none_aq_index(sample_station_meta):
    st = StationData(sample_station_meta, [], aq_index=None)
    assert st.station_index == "Brak indeksu"
    assert st.to_dict()["overall_index"] == "Brak indeksu"
    assert st.to_dict()["index_calc_date"] is None
