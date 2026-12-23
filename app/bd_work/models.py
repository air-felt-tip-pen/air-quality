from datetime import date, datetime
from typing import Optional

from sqlalchemy import Date, DateTime, Float, Integer, String, Text, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.config import DB_PATH, DB_URL

DEFAULT_DB_PATH = DB_PATH
DEFAULT_DB_URL = DB_URL


class Base(DeclarativeBase):
    """
    Base class for all database tables.
    """
    pass


class PipelineRun(Base):
    """
    Execution log table for each pipeline run.
    """

    __tablename__ = "pipeline_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_sec: Mapped[float] = mapped_column(Float, default=0.0)
    parse_sec: Mapped[float] = mapped_column(Float, default=0.0)
    db_sec: Mapped[float] = mapped_column(Float, default=0.0)
    charts_sec: Mapped[float] = mapped_column(Float, default=0.0)
    stations_total: Mapped[int] = mapped_column(Integer, default=0)
    sensors_loaded: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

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

    timestamp_hour: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    avg_index: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    stations_count: Mapped[int] = mapped_column(Integer, default=0)
    pm10_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pm25_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    o3_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    no2_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    so2_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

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
    avg_index: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    min_index: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    max_index: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pm10_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    pm25_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    o3_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    no2_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    so2_avg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    dominant_pollutant: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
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
    return create_engine(db_url)


def init_db(engine=None) -> None:
    """
    Create database tables, recreating them if an older schema is detected.
    :param engine: SQLAlchemy engine object (optional)
    """
    target_engine = engine or get_engine()
    expected = set(Base.metadata.tables.keys())
    inspector = inspect(target_engine)
    existing = {name for name in inspector.get_table_names() if not name.startswith("sqlite_")}

    needs_recreate = False
    if existing:
        if existing != expected:
            needs_recreate = True
        else:
            for table_name, table_obj in Base.metadata.tables.items():
                existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
                expected_cols = {col.name for col in table_obj.columns}
                if existing_cols != expected_cols:
                    needs_recreate = True
                    break

    if needs_recreate:
        with target_engine.begin() as conn:
            for table in existing:
                conn.execute(text(f'DROP TABLE IF EXISTS "{table}"'))

    Base.metadata.create_all(target_engine)
