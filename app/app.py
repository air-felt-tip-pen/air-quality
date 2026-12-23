import json
import logging
from pathlib import Path
from pprint import pformat
from time import perf_counter

from app.config import DATA_DIR
from app.parsers.gios_parser import GiosParser
from app.normalizers.data_normalizer import DataNormalizer
from app.analytics.analyzer import AirQualityAnalyzer
from app.bd_work.repository import AirQualityRepository
from app.logging_config import setup_logging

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
            "total_time": 0.0,
        }
        total_start = perf_counter()
        stations_count = 0

        try:
            logger.info("Start parsing...")
            data = self._timed("parse_time", self.parser.fetch_all)
            if self.parser.timings:
                self.timings.update(self.parser.timings)
            logger.info("Parsing finished in %.2fs", self.timings["parse_time"])

            logger.info("Start cleaning...")
            clean_data = self._timed("clean_time", self.normalizer.clean, data)
            stations_count = sum(len(stations) for stations in clean_data.values())
            logger.info("Cleaning finished in %.2fs", self.timings["clean_time"])

            logger.info("Start dumping to JSON...")
            self._timed("json_time", self.save_json, clean_data)
            logger.info("Dumping finished in %.2fs", self.timings["json_time"])

            logger.info("Start analyzing...")
            summary_stats = self._timed("analyze_time", self.analyzer.analyze, clean_data)
            logger.info("Analyzing finished in %.2fs", self.timings["analyze_time"])

            self.timings["total_time"] = round(perf_counter() - total_start, 4)

            db_start = perf_counter()
            self.repository.save_run(
                successful=True,
                stations_count=stations_count,
                timings=self.timings,
                summary_data=summary_stats,
            )
            self.timings["db_time"] = round(perf_counter() - db_start, 4)
            self.timings["total_time"] = round(perf_counter() - total_start, 4)
            logger.info("Database save finished in %.2fs", self.timings["db_time"])

            logger.info("Timings summary:\n%s", pformat(self.timings))
            if summary_stats:
                logger.info("Summary stats saved to DB:\n%s", pformat(summary_stats))
            else:
                logger.info("Summary stats saved to DB: empty")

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
                    successful=False,
                    stations_count=stations_count,
                    timings=self.timings,
                    error_message=str(exc),
                )
            except Exception:
                logger.exception("Failed to save error run to DB")
            raise


if __name__ == "__main__":
    setup_logging()
    app = BackEnd()
    app.run()