from datetime import UTC, date, datetime, timedelta

import pytest

from app.bd_work.models import get_engine
from app.bd_work.repository import (
    AirQualityRepository,
    compute_dominant_pollutant,
    ensure_warsaw_tz,
)
from app.config import WARSAW_TZ


@pytest.fixture
def repo(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'test_air_quality.db'}")
    try:
        yield AirQualityRepository(engine=engine)
    finally:
        engine.dispose()


def test_ensure_warsaw_tz_handles_naive_and_aware():
    naive = datetime(2026, 12, 23, 12, 0)
    aware_warsaw = ensure_warsaw_tz(naive)
    assert aware_warsaw.tzinfo == WARSAW_TZ
    assert aware_warsaw.hour == 12

    utc_dt = datetime(2026, 12, 23, 11, 0, tzinfo=UTC)
    converted = ensure_warsaw_tz(utc_dt)
    assert converted.tzinfo == WARSAW_TZ
    assert converted.hour == 12


def test_save_run_success_and_failed_and_get_recent_logs(repo):
    started = datetime(2026, 12, 23, 12, 0, tzinfo=WARSAW_TZ)
    ok_run = repo.save_run(
        started_at=started,
        duration_sec=2.5,
        parse_sec=1.2,
        db_sec=0.3,
        charts_sec=0.4,
        stations_total=120,
        sensors_loaded=450,
        status="SUCCESS",
    )
    failed_run = repo.save_run(
        started_at=started + timedelta(hours=1),
        duration_sec=0.5,
        status="FAILED",
        error_message="API timeout",
    )
    assert ok_run.id is not None
    assert failed_run.id is not None

    logs = repo.get_recent_logs(limit=5)
    assert len(logs) == 2
    assert logs[0].status == "FAILED"
    assert logs[0].error_message == "API timeout"
    assert logs[1].status == "SUCCESS"
    assert logs[1].stations_total == 120
    assert logs[1].sensors_loaded == 450


def test_save_hourly_upsert_and_48h_retention(repo):
    base = datetime(2026, 12, 23, 14, 37, 15, tzinfo=WARSAW_TZ)
    old_ts = base - timedelta(hours=49)

    repo.save_hourly(old_ts, avg_index=3.0, stations_count=100, pm10_avg=30.0)
    repo.save_hourly(
        base, avg_index=2.1, stations_count=110, pm10_avg=20.0, pm25_avg=10.0
    )
    repo.save_hourly(
        base.replace(minute=55, second=0),
        avg_index=2.4,
        stations_count=115,
        pm10_avg=22.0,
        pm25_avg=11.5,
        o3_avg=45.0,
        no2_avg=18.0,
        so2_avg=0.0,
    )

    rows = repo.get_hourly_history(hours=24)
    assert len(rows) == 1
    assert rows[0].timestamp_hour.tzinfo == WARSAW_TZ
    assert rows[0].avg_index == 2.4
    assert rows[0].stations_count == 115
    assert rows[0].pm10_avg == 22.0
    assert rows[0].pm25_avg == 11.5
    assert rows[0].o3_avg == 45.0
    assert rows[0].no2_avg == 18.0
    assert rows[0].so2_avg == 0.0


def test_get_hourly_history_sorted_ascending(repo):
    t1 = datetime(2026, 12, 23, 10, 0, tzinfo=WARSAW_TZ)
    t2 = datetime(2026, 12, 23, 11, 0, tzinfo=WARSAW_TZ)
    t3 = datetime(2026, 12, 23, 12, 0, tzinfo=WARSAW_TZ)

    repo.save_hourly(t3, avg_index=3.0, stations_count=10)
    repo.save_hourly(t1, avg_index=1.5, stations_count=10)
    repo.save_hourly(t2, avg_index=2.0, stations_count=10)

    rows = repo.get_hourly_history(hours=24)
    assert [r.avg_index for r in rows] == [1.5, 2.0, 3.0]


def test_update_daily_summary_asymmetric_averages_from_hourly(repo):
    day = date(2026, 12, 23)
    repo.save_hourly(
        datetime(2026, 12, 23, 10, 0, tzinfo=WARSAW_TZ), avg_index=2.0, pm10_avg=10.0
    )
    repo.save_hourly(
        datetime(2026, 12, 23, 11, 0, tzinfo=WARSAW_TZ), avg_index=2.0, pm10_avg=20.0
    )
    repo.save_hourly(
        datetime(2026, 12, 23, 12, 0, tzinfo=WARSAW_TZ), avg_index=5.0, pm10_avg=30.0
    )
    repo.update_daily_summary(day)

    latest = repo.get_latest_summary()
    assert latest is not None
    assert latest.date == day
    assert latest.avg_index == 3.0
    assert latest.min_index == 2.0
    assert latest.max_index == 5.0
    assert latest.pm10_avg == 20.0
    assert latest.samples_count == 3


def test_update_daily_summary_idempotent_for_same_hour(repo):
    day = date(2026, 12, 23)
    repo.save_hourly(
        datetime(2026, 12, 23, 18, 10, tzinfo=WARSAW_TZ), avg_index=2.0, pm10_avg=15.0
    )
    repo.update_daily_summary(day)
    repo.save_hourly(
        datetime(2026, 12, 23, 18, 40, tzinfo=WARSAW_TZ), avg_index=3.0, pm10_avg=25.0
    )
    repo.update_daily_summary(day)

    latest = repo.get_latest_summary()
    assert latest is not None
    assert latest.samples_count == 1
    assert latest.avg_index == 3.0
    assert latest.min_index == 3.0
    assert latest.max_index == 3.0
    assert latest.pm10_avg == 25.0


def test_update_daily_summary_preserves_zero_values(repo):
    day = date(2026, 12, 23)
    repo.save_hourly(
        datetime(2026, 12, 23, 8, 0, tzinfo=WARSAW_TZ), avg_index=1.0, so2_avg=0.0
    )
    repo.save_hourly(
        datetime(2026, 12, 23, 9, 0, tzinfo=WARSAW_TZ), avg_index=1.0, so2_avg=10.0
    )
    repo.update_daily_summary(day)

    latest = repo.get_latest_summary()
    assert latest is not None
    assert latest.so2_avg == 5.0


def test_compute_dominant_pollutant_uses_normalized_thresholds():
    # O3 = 50 µg/m³ (Bardzo dobry, 50/70 ≈ 0.71) vs PM2.5 = 25 µg/m³ (Dobry, 25/13 ≈ 1.92)
    dominant = compute_dominant_pollutant(
        {"PM10": None, "PM2.5": 25.0, "O3": 50.0, "NO2": None, "SO2": None}
    )
    assert dominant == "PM2.5"
    assert compute_dominant_pollutant({"PM10": None, "PM2.5": None, "O3": None}) is None
