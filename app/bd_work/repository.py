from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from bd_work.models import AirQualitySummary, DEFAULT_DB_URL, ParsingLog, get_engine, init_db


class AirQualityRepository:
    """Клас для збереження та читання логів парсингу і підсумків аналітики."""

    def __init__(self, db_url: str = DEFAULT_DB_URL, engine=None):
        self.engine = engine or get_engine(db_url)
        init_db(self.engine)

    def save_run(
        self,
        successful: bool,
        stations_count: int,
        timings: dict[str, float],
        summary_data: dict | None = None,
        error_message: str | None = None,
    ) -> ParsingLog:
        log = ParsingLog(
            successful=successful,
            stations_count=stations_count,
            parse_time=timings.get("parse_time", 0.0),
            clean_time=timings.get("clean_time", 0.0),
            json_time=timings.get("json_time", 0.0),
            analyze_time=timings.get("analyze_time", 0.0),
            total_time=timings.get("total_time", 0.0),
            error_message=error_message[:255] if error_message else None,
        )

        if successful and summary_data:
            log.summary = AirQualitySummary(**summary_data)

        with Session(self.engine) as session:
            try:
                session.add(log)
                session.commit()
                session.refresh(log)
                return log
            except SQLAlchemyError:
                session.rollback()
                raise

    def get_latest_summary(self) -> AirQualitySummary | None:
        stmt = select(AirQualitySummary).order_by(desc(AirQualitySummary.id)).limit(1)
        with Session(self.engine) as session:
            return session.scalar(stmt)

    def get_recent_logs(self, limit: int = 10) -> list[ParsingLog]:
        stmt = (
            select(ParsingLog)
            .options(joinedload(ParsingLog.summary))
            .order_by(desc(ParsingLog.id))
            .limit(limit)
        )
        with Session(self.engine) as session:
            return list(session.scalars(stmt).all())