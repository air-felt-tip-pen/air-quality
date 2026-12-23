from datetime import datetime

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.orm import Session

from app.bd_work.models import PipelineRun, get_engine, init_db
from app.config import WARSAW_TZ


@pytest.fixture
def memory_engine():
    engine = get_engine("sqlite:///:memory:")
    try:
        yield engine
    finally:
        engine.dispose()


def test_init_db_creates_three_tables_columns_and_pks(memory_engine):
    init_db(memory_engine)
    inspector = inspect(memory_engine)
    tables = set(inspector.get_table_names())
    assert {"pipeline_runs", "hourly_index_history", "daily_summaries"}.issubset(tables)

    run_cols = {c["name"] for c in inspector.get_columns("pipeline_runs")}
    assert {
        "id",
        "started_at",
        "duration_sec",
        "parse_sec",
        "db_sec",
        "charts_sec",
        "stations_total",
        "sensors_loaded",
        "status",
        "error_message",
    }.issubset(run_cols)
    assert inspector.get_pk_constraint("pipeline_runs")["constrained_columns"] == ["id"]

    hourly_cols = {c["name"] for c in inspector.get_columns("hourly_index_history")}
    assert {
        "timestamp_hour",
        "avg_index",
        "stations_count",
        "pm10_avg",
        "pm25_avg",
        "o3_avg",
        "no2_avg",
        "so2_avg",
    }.issubset(hourly_cols)
    assert inspector.get_pk_constraint("hourly_index_history")[
        "constrained_columns"
    ] == ["timestamp_hour"]

    daily_cols = {c["name"] for c in inspector.get_columns("daily_summaries")}
    assert {
        "date",
        "avg_index",
        "min_index",
        "max_index",
        "pm10_avg",
        "pm25_avg",
        "o3_avg",
        "no2_avg",
        "so2_avg",
        "dominant_pollutant",
        "samples_count",
    }.issubset(daily_cols)
    assert inspector.get_pk_constraint("daily_summaries")["constrained_columns"] == [
        "date"
    ]


def test_init_db_recreates_old_two_table_schema(memory_engine):
    with memory_engine.begin() as conn:
        conn.execute(text("CREATE TABLE parsing_logs (id INTEGER PRIMARY KEY)"))
        conn.execute(
            text("CREATE TABLE air_quality_summaries (id INTEGER PRIMARY KEY)")
        )

    init_db(memory_engine)
    inspector = inspect(memory_engine)
    tables = {
        name for name in inspector.get_table_names() if not name.startswith("sqlite_")
    }
    assert tables == {"pipeline_runs", "hourly_index_history", "daily_summaries"}


def test_init_db_preserves_existing_data_on_repeated_call(memory_engine):
    init_db(memory_engine)
    with Session(memory_engine) as session, session.begin():
        session.add(
            PipelineRun(
                started_at=datetime(2026, 12, 23, 12, 0, tzinfo=WARSAW_TZ),
                status="SUCCESS",
                stations_total=42,
            )
        )

    init_db(memory_engine)
    with Session(memory_engine) as session:
        runs = list(session.query(PipelineRun).all())
        assert len(runs) == 1
        assert runs[0].stations_total == 42


def test_init_db_preserves_foreign_tables_and_extra_columns(memory_engine):
    init_db(memory_engine)
    with memory_engine.begin() as conn:
        conn.execute(
            text("CREATE TABLE flask_users (id INTEGER PRIMARY KEY, username TEXT)")
        )
        conn.execute(text("INSERT INTO flask_users (username) VALUES ('alice')"))
        conn.execute(text("ALTER TABLE daily_summaries ADD COLUMN extra_note TEXT"))

    init_db(memory_engine)
    inspector = inspect(memory_engine)
    assert "flask_users" in inspector.get_table_names()
    daily_cols = {c["name"] for c in inspector.get_columns("daily_summaries")}
    assert "extra_note" in daily_cols

    with memory_engine.connect() as conn:
        username = conn.execute(text("SELECT username FROM flask_users")).scalar_one()
        assert username == "alice"


def test_get_engine_enables_wal_and_busy_timeout_for_file_sqlite(tmp_path):
    engine = get_engine(f"sqlite:///{tmp_path / 'wal_test.db'}")
    try:
        with engine.connect() as conn:
            journal_mode = conn.execute(text("PRAGMA journal_mode;")).scalar_one()
            busy_timeout = conn.execute(text("PRAGMA busy_timeout;")).scalar_one()
        assert journal_mode.lower() == "wal"
        assert busy_timeout == 15000
    finally:
        engine.dispose()
