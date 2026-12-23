from app.analytics.csv_creator import CsvBuilder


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
    assert not (tmp_path / ".data.tmp.csv").exists()


def test_csv_builder_handles_empty_data(tmp_path):
    builder = CsvBuilder(tmp_path)
    builder.to_csv({})
    assert builder.data.empty
    assert (tmp_path / "data.csv").exists()
    assert not (tmp_path / ".data.tmp.csv").exists()
