from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from app.bd_work.models import AirQualitySummary, DEFAULT_DB_URL, ParsingLog, get_engine, init_db


class AirQualityRepository:
    """
    Class for saving and reading run logs and air quality summaries.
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
        successful: bool,
        stations_count: int,
        timings: dict[str, float],
        summary_data: dict | None = None,
        error_message: str | None = None,
    ) -> ParsingLog:
        """
        Save one program run and its air quality summary to the database.
        :param successful: True if run finished without errors, False if error
        :param stations_count: number of active stations
        :param timings: dict with time for each step in seconds
        :param summary_data: dict with main air quality results (optional)
        :param error_message: error text if run failed (optional)
        :return: saved ParsingLog object
        """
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
        """
        Get the newest air quality summary from the database.
        :return: AirQualitySummary object or None if empty
        """
        stmt = select(AirQualitySummary).order_by(desc(AirQualitySummary.id)).limit(1)
        with Session(self.engine) as session:
            return session.scalar(stmt)

    def get_recent_logs(self, limit: int = 10) -> list[ParsingLog]:
        """
        Get a list of the newest run logs from the database.
        :param limit: max number of logs to return
        :return: list of ParsingLog objects
        """
        stmt = (
            select(ParsingLog)
            .options(joinedload(ParsingLog.summary))
            .order_by(desc(ParsingLog.id))
            .limit(limit)
        )
        with Session(self.engine) as session:
            return list(session.scalars(stmt).all())