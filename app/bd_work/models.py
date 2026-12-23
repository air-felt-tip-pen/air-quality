import logging
from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    create_engine,
    event,
    inspect,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import DB_PATH, DB_URL

DEFAULT_DB_PATH = DB_PATH
DEFAULT_DB_URL = DB_URL
LEGACY_TABLES = {"parsing_logs", "air_quality_summaries"}

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """
    Base class for all database tables.
    """


class PipelineRun(Base):
    """
    Execution log table for each pipeline run.
    """

    __tablename__ = "pipeline_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    parse_sec: Mapped[float] = mapped_column(Float, default=0.0)
    db_sec: Mapped[float] = mapped_column(Float, default=0.0)
    charts_sec: Mapped[float] = mapped_column(Float, default=0.0)
    stations_total: Mapped[int] = mapped_column(Integer, default=0)
    sensors_loaded: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return (
            f"PipelineRun(id={self.id!r}, status={self.status!r}, "
            f"stations={self.stations_total!r}, duration_sec={self.duration_sec!r})"
        )


class HourlyIndexHistory(Base):
    """
    Rolling hourly history of average air quality index and key pollutants.
    """

    __tablename__ = "hourly_index_history"

    timestamp_hour: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    avg_index: Mapped[float | None] = mapped_column(Float, nullable=True)
    stations_count: Mapped[int] = mapped_column(Integer, default=0)
    pm10_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    pm25_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    o3_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    no2_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    so2_avg: Mapped[float | None] = mapped_column(Float, nullable=True)

    def __repr__(self) -> str:
        return (
            f"HourlyIndexHistory(timestamp_hour={self.timestamp_hour!r}, "
            f"avg_index={self.avg_index!r}, stations_count={self.stations_count!r})"
        )


class DailySummary(Base):
    """
    Aggregated daily air quality summary.
    """

    __tablename__ = "daily_summaries"

    date: Mapped[date] = mapped_column(Date, primary_key=True)
    avg_index: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_index: Mapped[float | None] = mapped_column(Float, nullable=True)
    max_index: Mapped[float | None] = mapped_column(Float, nullable=True)
    pm10_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    pm25_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    o3_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    no2_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    so2_avg: Mapped[float | None] = mapped_column(Float, nullable=True)
    dominant_pollutant: Mapped[str | None] = mapped_column(String(20), nullable=True)
    samples_count: Mapped[int] = mapped_column(Integer, default=0)

    def __repr__(self) -> str:
        return (
            f"DailySummary(date={self.date!r}, avg_index={self.avg_index!r}, "
            f"dominant_pollutant={self.dominant_pollutant!r})"
        )


def get_engine(db_url: str = DEFAULT_DB_URL):
    """
    Create a database engine.
    :param db_url: link to the database
    :return: SQLAlchemy engine object
    """
    is_sqlite = db_url.startswith("sqlite")
    kwargs = {"connect_args": {"timeout": 15}} if is_sqlite else {}
    engine = create_engine(db_url, **kwargs)

    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA journal_mode=WAL;")
            finally:
                cursor.close()

    return engine


def init_db(engine=None) -> None:
    """
    Create database tables, dropping only known legacy tables and warning on missing columns.
    :param engine: SQLAlchemy engine object (optional)
    """
    target_engine = engine or get_engine()
    inspector = inspect(target_engine)
    existing = {
        name for name in inspector.get_table_names() if not name.startswith("sqlite_")
    }

    legacy_to_drop = existing & LEGACY_TABLES
    if legacy_to_drop:
        with target_engine.begin() as conn:
            for table in legacy_to_drop:
                conn.execute(text(f'DROP TABLE IF EXISTS "{table}"'))

    Base.metadata.create_all(target_engine)

    refreshed_inspector = inspect(target_engine)
    for table_name, table_obj in Base.metadata.tables.items():
        existing_cols = {
            col["name"] for col in refreshed_inspector.get_columns(table_name)
        }
        expected_cols = {col.name for col in table_obj.columns}
        missing_cols = sorted(expected_cols - existing_cols)
        if missing_cols:
            logger.warning(
                "Table '%s' is missing columns %s; apply a database migration manually.",
                table_name,
                missing_cols,
            )
