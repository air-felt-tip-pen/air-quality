import json
import logging
from datetime import datetime
from pathlib import Path
from pprint import pformat
from time import perf_counter

from app.analytics.analyzer import AirQualityAnalyzer
from app.bd_work.repository import AirQualityRepository
from app.config import DATA_DIR, TARGET_POLLUTANTS, WARSAW_TZ
from app.logging_config import setup_logging
from app.normalizers.data_normalizer import DataNormalizer
from app.parsers.gios_parser import GiosParser

logger = logging.getLogger(__name__)


class BackEnd:
    """
    Coordinates data fetching, cleaning, JSON export, analysis, and DB logging.
    """

    def __init__(self, data_dir: str | Path = DATA_DIR):
        """
        Set up folders, parser, normalizer, analyzer, and database repository.
        :param data_dir: folder path for saving output files
        """
        self.data_dir = Path(data_dir)
        self.data_file = self.data_dir / "data.json"

        self.parser = GiosParser()
        self.normalizer = DataNormalizer()
        self.analyzer = AirQualityAnalyzer(self.data_dir)
        self.repository = AirQualityRepository()

        self.timings: dict[str, float] = {}

    def save_json(self, data: dict) -> None:
        """
        Save cleaned data to the JSON file.
        :param data: dict with cleaned station data
        """
        self.data_dir.mkdir(parents=True, exist_ok=True)
        tmp_file = self.data_file.with_name(f".{self.data_file.name}.tmp")
        try:
            with open(tmp_file, "w", encoding="utf-8") as outfile:
                json.dump(data, outfile, indent=4, ensure_ascii=False)
            tmp_file.replace(self.data_file)
        except Exception:
            tmp_file.unlink(missing_ok=True)
            raise

    def _timed(self, stage: str, func, *args, **kwargs):
        """
        Run one step and save how many seconds it took.
        :param stage: step name in timings dict
        :param func: function to call
        :return: result from the function
        """
        start = perf_counter()
        result = func(*args, **kwargs)
        self.timings[stage] = round(perf_counter() - start, 4)
        return result

    def run(self) -> dict:
        """
        Run the full pipeline: parse, clean, save JSON, analyze, and save to database.
        :return: dict with run status, station count, timings, and summary
        """
        self.timings = {
            "parse_time": 0.0,
            "clean_time": 0.0,
            "json_time": 0.0,
            "analyze_time": 0.0,
            "db_time": 0.0,
            "charts_sec": 0.0,
            "total_time": 0.0,
        }
        started_at = datetime.now(WARSAW_TZ)
        total_start = perf_counter()
        stations_count = 0
        sensors_loaded = 0

        try:
            logger.info("Start parsing...")
            data = self._timed("parse_time", self.parser.fetch_all)
            if self.parser.timings:
                self.timings.update(self.parser.timings)
            logger.info("Parsing finished in %.2fs", self.timings["parse_time"])

            logger.info("Start cleaning...")
            clean_data = self._timed("clean_time", self.normalizer.clean, data)
            stations_count = sum(len(stations) for stations in clean_data.values())
            sensors_loaded = sum(
                st.get("sensors_count", len(st.get("sensors", {})))
                for stations in clean_data.values()
                for st in stations
            )
            logger.info("Cleaning finished in %.2fs", self.timings["clean_time"])

            logger.info("Start dumping to JSON...")
            self._timed("json_time", self.save_json, clean_data)
            logger.info("Dumping finished in %.2fs", self.timings["json_time"])

            logger.info("Start analyzing...")
            summary_stats = self._timed(
                "analyze_time", self.analyzer.analyze, clean_data
            )
            logger.info("Analyzing finished in %.2fs", self.timings["analyze_time"])

            df = self.analyzer.data
            timestamp_hour = started_at
            if not df.empty and "data_hour" in df:
                valid_hours = df["data_hour"].dropna()
                if not valid_hours.empty:
                    try:
                        parsed_dt = datetime.fromisoformat(
                            str(valid_hours.max()).strip()
                        )
                        if parsed_dt.tzinfo is None:
                            timestamp_hour = parsed_dt.replace(tzinfo=WARSAW_TZ)
                        else:
                            timestamp_hour = parsed_dt.astimezone(WARSAW_TZ)
                    except ValueError:
                        timestamp_hour = started_at
            timestamp_hour = timestamp_hour.replace(minute=0, second=0, microsecond=0)

            avg_index = None
            if not df.empty and "index_rank" in df:
                rank_series = df["index_rank"].dropna()
                if not rank_series.empty:
                    avg_index = round(float(rank_series.mean()), 2)

            pollutant_avgs: dict[str, float | None] = {}
            for code in TARGET_POLLUTANTS:
                if not df.empty and code in df:
                    series = df[code].dropna()
                    pollutant_avgs[code] = (
                        round(float(series.mean()), 2) if not series.empty else None
                    )
                else:
                    pollutant_avgs[code] = None

            db_start = perf_counter()
            self.repository.save_hourly(
                timestamp_hour=timestamp_hour,
                avg_index=avg_index,
                stations_count=stations_count,
                pm10_avg=pollutant_avgs.get("PM10"),
                pm25_avg=pollutant_avgs.get("PM2.5"),
                o3_avg=pollutant_avgs.get("O3"),
                no2_avg=pollutant_avgs.get("NO2"),
                so2_avg=pollutant_avgs.get("SO2"),
            )
            self.repository.update_daily_summary(timestamp_hour.date())
            logger.info(
                "Daily summary updated in daily_summaries for %s", timestamp_hour.date()
            )
            hourly_rows = self.repository.get_hourly_history(hours=24)
            self.timings["db_time"] = round(perf_counter() - db_start, 4)

            charts_start = perf_counter()
            self.analyzer.plotter.plot_daily_index_line(
                hourly_rows, target_date=timestamp_hour.date()
            )
            self.timings["charts_sec"] = round(perf_counter() - charts_start, 4)

            self.timings["total_time"] = round(perf_counter() - total_start, 4)
            self.repository.save_run(
                started_at=started_at,
                duration_sec=self.timings["total_time"],
                parse_sec=self.timings["parse_time"],
                db_sec=self.timings["db_time"],
                charts_sec=self.timings["charts_sec"],
                stations_total=stations_count,
                sensors_loaded=sensors_loaded,
                status="SUCCESS",
            )
            logger.info("Database save finished in %.2fs", self.timings["db_time"])

            logger.info("Timings summary:\n%s", pformat(self.timings))
            if summary_stats:
                logger.info(
                    "Summary stats calculated (logged only):\n%s",
                    pformat(summary_stats),
                )
            else:
                logger.info("Summary stats calculated (logged only): empty")

            return {
                "successful": True,
                "stations_count": stations_count,
                "timings": self.timings,
                "summary": summary_stats,
            }

        except Exception as exc:
            logger.exception("Pipeline failed: %s", exc)
            self.timings["total_time"] = round(perf_counter() - total_start, 4)
            try:
                self.repository.save_run(
                    started_at=started_at,
                    duration_sec=self.timings["total_time"],
                    parse_sec=self.timings["parse_time"],
                    db_sec=self.timings["db_time"],
                    charts_sec=self.timings["charts_sec"],
                    stations_total=stations_count,
                    sensors_loaded=sensors_loaded,
                    status="FAILED",
                    error_message=str(exc),
                )
            except Exception:
                logger.exception("Failed to save error run to DB")
            raise


if __name__ == "__main__":
    setup_logging()
    app = BackEnd()
    app.run()
