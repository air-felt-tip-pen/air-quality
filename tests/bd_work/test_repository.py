import pytest

from app.bd_work.models import get_engine
from app.bd_work.repository import AirQualityRepository


@pytest.fixture
def repo(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'test_air_quality.db'}")
    try:
        yield AirQualityRepository(engine=engine)
    finally:
        engine.dispose()


def test_save_run_and_read_latest_summary_and_logs(repo):
    timings = {
        "parse_time": 1.0,
        "clean_time": 0.2,
        "json_time": 0.1,
        "analyze_time": 0.5,
        "total_time": 1.8,
    }
    summary = {
        "best_voivodeship": "LUBELSKIE",
        "best_voivodeship_pm10": 10.5,
        "worst_voivodeship": "ŚLĄSKIE",
        "worst_voivodeship_pm10": 42.0,
        "best_powiat": "LUBELSKIE — lubelski",
        "best_powiat_pm10": 9.0,
        "worst_powiat": "ŚLĄSKIE — Katowice",
        "worst_powiat_pm10": 55.0,
        "avg_poland_pm10": 22.3,
        "avg_index_rank": 2.1,
    }

    saved = repo.save_run(
        successful=True,
        stations_count=120,
        timings=timings,
        summary_data=summary,
    )
    assert saved.id is not None
    assert saved.successful is True

    latest = repo.get_latest_summary()
    assert latest is not None
    assert latest.best_voivodeship == "LUBELSKIE"
    assert latest.avg_poland_pm10 == 22.3

    logs = repo.get_recent_logs(limit=5)
    assert len(logs) == 1
    assert logs[0].summary is not None
    assert logs[0].stations_count == 120


def test_save_failed_run_truncates_error_message_and_skips_summary(repo):
    long_error = "x" * 300
    saved = repo.save_run(
        successful=False,
        stations_count=0,
        timings={"total_time": 0.4},
        summary_data={"best_voivodeship": "IGNORED"},
        error_message=long_error,
    )
    assert saved.successful is False
    assert len(saved.error_message) == 255
    assert repo.get_latest_summary() is None
    logs = repo.get_recent_logs()
    assert len(logs) == 1
    assert logs[0].summary is None
