import pytest
from sqlalchemy import inspect, text

from app.bd_work.models import get_engine, init_db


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
    assert inspector.get_pk_constraint("hourly_index_history")["constrained_columns"] == ["timestamp_hour"]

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
    assert inspector.get_pk_constraint("daily_summaries")["constrained_columns"] == ["date"]


def test_init_db_recreates_old_two_table_schema(memory_engine):
    with memory_engine.begin() as conn:
        conn.execute(text("CREATE TABLE parsing_logs (id INTEGER PRIMARY KEY)"))
        conn.execute(text("CREATE TABLE air_quality_summaries (id INTEGER PRIMARY KEY)"))

    init_db(memory_engine)
    inspector = inspect(memory_engine)
    tables = {name for name in inspector.get_table_names() if not name.startswith("sqlite_")}
    assert tables == {"pipeline_runs", "hourly_index_history", "daily_summaries"}
