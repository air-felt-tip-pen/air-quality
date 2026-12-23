from datetime import date, datetime, timedelta

from sqlalchemy import delete, desc, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.bd_work.models import (
    DEFAULT_DB_URL,
    DailySummary,
    HourlyIndexHistory,
    PipelineRun,
    get_engine,
    init_db,
)
from app.config import WARSAW_TZ

# Upper concentration thresholds (µg/m³) for the GIOŚ "Bardzo dobry" (level 1) band.
# Used to normalize pollutant averages before selecting dominant_pollutant so high
# background gases like O3 do not dominate clean days over PM2.5/PM10.
POLLUTANT_THRESHOLDS: dict[str, float] = {
    "PM10": 20.0,
    "PM2.5": 13.0,
    "O3": 70.0,
    "NO2": 40.0,
    "SO2": 50.0,
}


def ensure_warsaw_tz(dt: datetime) -> datetime:
    """
    Ensure a datetime is timezone-aware in Europe/Warsaw.
    Naive datetimes (e.g. read back from SQLite) are treated as Warsaw local time.
    """
    if dt.tzinfo is None:
        return dt.replace(tzinfo=WARSAW_TZ)
    return dt.astimezone(WARSAW_TZ)


def _round_to_warsaw_hour(dt: datetime) -> datetime:
    """
    Convert datetime to Europe/Warsaw and round down to the start of the hour.
    """
    return ensure_warsaw_tz(dt).replace(minute=0, second=0, microsecond=0)


def _mean_non_null(values: list[float | None]) -> float | None:
    """
    Compute rounded mean over values that are not None (preserves 0.0).
    """
    valid = [v for v in values if v is not None]
    if not valid:
        return None
    return round(sum(valid) / len(valid), 2)


def compute_dominant_pollutant(avgs: dict[str, float | None]) -> str | None:
    """
    Select dominant pollutant by highest normalized ratio (avg / threshold).
    Returns None if all pollutant averages are None.
    """
    best_code: str | None = None
    best_ratio: float | None = None

    for code, threshold in POLLUTANT_THRESHOLDS.items():
        val = avgs.get(code)
        if val is None or threshold <= 0:
            continue
        ratio = val / threshold
        if best_ratio is None or ratio > best_ratio:
            best_ratio = ratio
            best_code = code

    return best_code


class AirQualityRepository:
    """
    Repository for pipeline runs, hourly index history, and daily summaries.
    """

    def __init__(self, db_url: str = DEFAULT_DB_URL, engine=None):
        """
        :param db_url: link to the database
        :param engine: SQLAlchemy engine object (optional)
        """
        self.engine = engine or get_engine(db_url)
        init_db(self.engine)

    def save_run(
        self,
        *,
        started_at: datetime,
        duration_sec: float = 0.0,
        parse_sec: float = 0.0,
        db_sec: float = 0.0,
        charts_sec: float = 0.0,
        stations_total: int = 0,
        sensors_loaded: int = 0,
        status: str = "SUCCESS",
        error_message: str | None = None,
    ) -> PipelineRun:
        """
        Save one pipeline run entry into pipeline_runs.
        """
        run = PipelineRun(
            started_at=ensure_warsaw_tz(started_at),
            duration_sec=duration_sec,
            parse_sec=parse_sec,
            db_sec=db_sec,
            charts_sec=charts_sec,
            stations_total=stations_total,
            sensors_loaded=sensors_loaded,
            status=status,
            error_message=error_message,
        )
        with Session(self.engine) as session, session.begin():
            session.add(run)
            session.flush()
            session.refresh(run)
            session.expunge(run)
            return run

    def save_hourly(
        self,
        timestamp_hour: datetime,
        avg_index: float | None,
        stations_count: int = 0,
        pm10_avg: float | None = None,
        pm25_avg: float | None = None,
        o3_avg: float | None = None,
        no2_avg: float | None = None,
        so2_avg: float | None = None,
        keep_hours: int = 48,
    ) -> None:
        """
        UPSERT an hourly air quality snapshot and prune entries older than keep_hours.
        """
        rounded_hour = _round_to_warsaw_hour(timestamp_hour)
        cutoff = rounded_hour - timedelta(hours=keep_hours)

        stmt = sqlite_insert(HourlyIndexHistory).values(
            timestamp_hour=rounded_hour,
            avg_index=avg_index,
            stations_count=stations_count,
            pm10_avg=pm10_avg,
            pm25_avg=pm25_avg,
            o3_avg=o3_avg,
            no2_avg=no2_avg,
            so2_avg=so2_avg,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[HourlyIndexHistory.timestamp_hour],
            set_={
                "avg_index": stmt.excluded.avg_index,
                "stations_count": stmt.excluded.stations_count,
                "pm10_avg": stmt.excluded.pm10_avg,
                "pm25_avg": stmt.excluded.pm25_avg,
                "o3_avg": stmt.excluded.o3_avg,
                "no2_avg": stmt.excluded.no2_avg,
                "so2_avg": stmt.excluded.so2_avg,
            },
        )

        with Session(self.engine) as session, session.begin():
            session.execute(stmt)
            session.execute(
                delete(HourlyIndexHistory).where(
                    HourlyIndexHistory.timestamp_hour < cutoff
                )
            )

    def update_daily_summary(self, target_date: date) -> None:
        """
        Recalculate and UPSERT all daily_summaries aggregates for target_date
        directly from unique hourly rows in hourly_index_history.
        """
        with Session(self.engine) as session, session.begin():
            all_rows = list(session.scalars(select(HourlyIndexHistory)).all())
            day_rows = [
                row
                for row in all_rows
                if ensure_warsaw_tz(row.timestamp_hour).date() == target_date
            ]
            if not day_rows:
                return

            indices = [row.avg_index for row in day_rows if row.avg_index is not None]
            avg_index = _mean_non_null(indices)
            min_index = min(indices) if indices else None
            max_index = max(indices) if indices else None

            pm10_avg = _mean_non_null([row.pm10_avg for row in day_rows])
            pm25_avg = _mean_non_null([row.pm25_avg for row in day_rows])
            o3_avg = _mean_non_null([row.o3_avg for row in day_rows])
            no2_avg = _mean_non_null([row.no2_avg for row in day_rows])
            so2_avg = _mean_non_null([row.so2_avg for row in day_rows])

            dominant_pollutant = compute_dominant_pollutant(
                {
                    "PM10": pm10_avg,
                    "PM2.5": pm25_avg,
                    "O3": o3_avg,
                    "NO2": no2_avg,
                    "SO2": so2_avg,
                }
            )

            stmt = sqlite_insert(DailySummary).values(
                date=target_date,
                avg_index=avg_index,
                min_index=min_index,
                max_index=max_index,
                pm10_avg=pm10_avg,
                pm25_avg=pm25_avg,
                o3_avg=o3_avg,
                no2_avg=no2_avg,
                so2_avg=so2_avg,
                dominant_pollutant=dominant_pollutant,
                samples_count=len(day_rows),
            )
            stmt = stmt.on_conflict_do_update(
                index_elements=[DailySummary.date],
                set_={
                    "avg_index": stmt.excluded.avg_index,
                    "min_index": stmt.excluded.min_index,
                    "max_index": stmt.excluded.max_index,
                    "pm10_avg": stmt.excluded.pm10_avg,
                    "pm25_avg": stmt.excluded.pm25_avg,
                    "o3_avg": stmt.excluded.o3_avg,
                    "no2_avg": stmt.excluded.no2_avg,
                    "so2_avg": stmt.excluded.so2_avg,
                    "dominant_pollutant": stmt.excluded.dominant_pollutant,
                    "samples_count": stmt.excluded.samples_count,
                },
            )
            session.execute(stmt)

    def get_hourly_history(self, hours: int = 24) -> list[HourlyIndexHistory]:
        """
        Return recent hourly snapshots sorted chronologically (ascending) with Warsaw TZ.
        """
        stmt = (
            select(HourlyIndexHistory)
            .order_by(desc(HourlyIndexHistory.timestamp_hour))
            .limit(hours)
        )
        with Session(self.engine) as session:
            rows = list(session.scalars(stmt).all())
            session.expunge_all()
        for row in rows:
            row.timestamp_hour = ensure_warsaw_tz(row.timestamp_hour)
        rows.sort(key=lambda row: row.timestamp_hour)
        return rows

    def get_latest_summary(self) -> DailySummary | None:
        """
        Return the most recent DailySummary record, or None if empty.
        """
        stmt = select(DailySummary).order_by(desc(DailySummary.date)).limit(1)
        with Session(self.engine) as session:
            summary = session.scalar(stmt)
            if summary is not None:
                session.expunge(summary)
            return summary

    def get_recent_logs(self, limit: int = 10) -> list[PipelineRun]:
        """
        Return the newest PipelineRun records.
        """
        stmt = select(PipelineRun).order_by(desc(PipelineRun.id)).limit(limit)
        with Session(self.engine) as session:
            rows = list(session.scalars(stmt).all())
            session.expunge_all()
        for row in rows:
            row.started_at = ensure_warsaw_tz(row.started_at)
        return rows
