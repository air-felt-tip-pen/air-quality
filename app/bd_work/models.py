from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, create_engine, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

DEFAULT_DB_PATH = Path(__file__).resolve().parent / "air_quality.db"
DEFAULT_DB_URL = f"sqlite:///{DEFAULT_DB_PATH}"


class Base(DeclarativeBase):
    """
    Base class for all database tables.
    """
    pass


class ParsingLog(Base):
    """
    Table for run logs, station count, and time for each step.
    """

    __tablename__ = "parsing_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    successful: Mapped[bool] = mapped_column(Boolean, default=True)
    stations_count: Mapped[int] = mapped_column(Integer, default=0)

    parse_time: Mapped[float] = mapped_column(Float, default=0.0)
    clean_time: Mapped[float] = mapped_column(Float, default=0.0)
    json_time: Mapped[float] = mapped_column(Float, default=0.0)
    analyze_time: Mapped[float] = mapped_column(Float, default=0.0)
    total_time: Mapped[float] = mapped_column(Float, default=0.0)
    error_message: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    summary: Mapped[Optional["AirQualitySummary"]] = relationship(
        back_populates="log",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        """
        Return text representation of the log object.
        """
        return (
            f"ParsingLog(id={self.id!r}, successful={self.successful!r}, "
            f"stations={self.stations_count!r}, total_time={self.total_time!r}s)"
        )


class AirQualitySummary(Base):
    """
    Table for main air quality results from analyzer.
    """

    __tablename__ = "air_quality_summaries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    log_id: Mapped[int] = mapped_column(ForeignKey("parsing_logs.id"), unique=True)

    best_voivodeship: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    best_voivodeship_pm10: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    worst_voivodeship: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    worst_voivodeship_pm10: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    best_powiat: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    best_powiat_pm10: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    worst_powiat: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    worst_powiat_pm10: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    avg_poland_pm10: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    avg_index_rank: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    log: Mapped["ParsingLog"] = relationship(back_populates="summary")

    def __repr__(self) -> str:
        """
        Return text representation of the summary object.
        """
        return (
            f"AirQualitySummary(id={self.id!r}, best_woj={self.best_voivodeship!r}, "
            f"worst_woj={self.worst_voivodeship!r}, avg_pm10={self.avg_poland_pm10!r})"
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
    Create database tables if the database runs for the first time.
    :param engine: SQLAlchemy engine object (optional)
    """
    target_engine = engine or get_engine()
    Base.metadata.create_all(target_engine)