import pytest
from sqlalchemy import inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.bd_work.models import AirQualitySummary, ParsingLog, get_engine, init_db


@pytest.fixture
def memory_engine():
    engine = get_engine("sqlite:///:memory:")
    init_db(engine)
    try:
        yield engine
    finally:
        engine.dispose()


def test_init_db_creates_expected_tables_and_columns(memory_engine):
    inspector = inspect(memory_engine)
    tables = set(inspector.get_table_names())
    assert {"parsing_logs", "air_quality_summaries"}.issubset(tables)

    log_cols = {c["name"] for c in inspector.get_columns("parsing_logs")}
    assert {
        "id",
        "created_at",
        "successful",
        "stations_count",
        "parse_time",
        "clean_time",
        "json_time",
        "analyze_time",
        "total_time",
        "error_message",
    }.issubset(log_cols)

    summary_cols = {c["name"] for c in inspector.get_columns("air_quality_summaries")}
    assert {
        "id",
        "log_id",
        "best_voivodeship",
        "best_voivodeship_pm10",
        "worst_voivodeship",
        "worst_voivodeship_pm10",
        "best_powiat",
        "best_powiat_pm10",
        "worst_powiat",
        "worst_powiat_pm10",
        "avg_poland_pm10",
        "avg_index_rank",
    }.issubset(summary_cols)


def test_parsing_log_summary_relationship_and_unique_constraint(memory_engine):
    with Session(memory_engine) as session:
        log = ParsingLog(successful=True, stations_count=5, total_time=1.2)
        log.summary = AirQualitySummary(best_voivodeship="LUBELSKIE", avg_poland_pm10=18.5)
        session.add(log)
        session.commit()
        log_id = log.id

    with Session(memory_engine) as session:
        duplicate = AirQualitySummary(log_id=log_id, best_voivodeship="MAZOWIECKIE")
        session.add(duplicate)
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()
