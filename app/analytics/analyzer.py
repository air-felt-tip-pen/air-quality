from pathlib import Path

import pandas as pd

from app.analytics.aq_plotter import AirQualityPlotter
from app.analytics.csv_creator import CsvBuilder
from app.config import DATA_DIR, TARGET_POLLUTANTS

DEFAULT_DATA_DIR = DATA_DIR


class AirQualityAnalyzer:
    """
    Main class to analyze air quality data and create charts.
    """

    POLLUTANTS = list(TARGET_POLLUTANTS)

    def __init__(self, path: str | Path = DEFAULT_DATA_DIR):
        """
        :param path: folder path for saving CSV and charts
        """
        base_path = Path(path)
        self.csv = CsvBuilder(base_path)
        self.plotter = AirQualityPlotter(base_path / "figure")
        self.data = pd.DataFrame()

        self.info: dict = {}
        self.summary_stats: dict = {}

    def find_best_and_worst(
        self, group_col: str | list[str], code: str
    ) -> dict[str, float | str]:
        """
        Find regions with the lowest and highest average pollution.
        :param group_col: column name or list of column names to group by
        :param code: pollutant code (like 'PM10' or 'O3')
        :return: dict with best and worst region names and averages
        """
        group_cols = [group_col] if isinstance(group_col, str) else group_col
        data = self.data.dropna(subset=[*group_cols, code]).copy()
        for col in group_cols:
            data = data[data[col].astype(str).str.casefold() != "inne"]
        means = data.groupby(group_cols)[code].mean()
        if means.empty:
            return {}

        def _format_key(key) -> str:
            parts = key if isinstance(key, tuple) else (key,)
            return " — ".join(map(str, parts))

        return {
            "best_name": _format_key(means.idxmin()),
            "best_avg": float(means.min()),
            "worst_name": _format_key(means.idxmax()),
            "worst_avg": float(means.max()),
        }

    def _build_summary_stats(self) -> dict[str, float | str | None]:
        """
        Calculate key summary metrics from the analyzed DataFrame for database storage.
        """
        if self.data.empty:
            return {}

        woj_pm10 = self.find_best_and_worst("wojewodztwo", "PM10")
        powiat_pm10 = self.find_best_and_worst(["wojewodztwo", "powiat"], "PM10")

        pm10_series = (
            self.data["PM10"].dropna()
            if "PM10" in self.data
            else pd.Series(dtype=float)
        )
        rank_series = (
            self.data["index_rank"].dropna()
            if "index_rank" in self.data
            else pd.Series(dtype=float)
        )

        return {
            "best_voivodeship": woj_pm10.get("best_name"),
            "best_voivodeship_pm10": round(woj_pm10["best_avg"], 2)
            if "best_avg" in woj_pm10
            else None,
            "worst_voivodeship": woj_pm10.get("worst_name"),
            "worst_voivodeship_pm10": round(woj_pm10["worst_avg"], 2)
            if "worst_avg" in woj_pm10
            else None,
            "best_powiat": powiat_pm10.get("best_name"),
            "best_powiat_pm10": round(powiat_pm10["best_avg"], 2)
            if "best_avg" in powiat_pm10
            else None,
            "worst_powiat": powiat_pm10.get("worst_name"),
            "worst_powiat_pm10": round(powiat_pm10["worst_avg"], 2)
            if "worst_avg" in powiat_pm10
            else None,
            "avg_poland_pm10": round(float(pm10_series.mean()), 2)
            if not pm10_series.empty
            else None,
            "avg_index_rank": round(float(rank_series.mean()), 2)
            if not rank_series.empty
            else None,
        }

    def analyze(self, clean_data: dict) -> dict:
        """
        Save data to CSV, generate all air quality charts, and compute summary stats.
        :param clean_data: dict with cleaned station data
        """
        self.csv.to_csv(clean_data)
        self.data = self.csv.data

        if self.data.empty:
            self.info = {}
            self.summary_stats = {}
            return self.summary_stats

        dates = self.data["data_hour"].dropna()
        hour = str(dates.max())[11:16] if not dates.empty else "--:--"

        self.plotter.plot_index_pie(self.data["overall_index"].value_counts(), hour)

        for code in self.POLLUTANTS:
            if code not in self.data:
                continue

            woj = self.find_best_and_worst("wojewodztwo", code)
            powiat = self.find_best_and_worst(["wojewodztwo", "powiat"], code)

            if woj and powiat:
                self.plotter.plot_regions(woj, powiat, code, hour)

        self.info = {
            "wojewodztwo": self.data["wojewodztwo"].value_counts().to_dict(),
            "powiat": self.data["powiat"].value_counts().to_dict(),
            "sensors_count": self.data["sensors_count"].value_counts().to_dict(),
            "index_rank": self.data["index_rank"].value_counts().to_dict(),
            "data_hour": self.data["data_hour"].value_counts().to_dict(),
        }
        self.summary_stats = self._build_summary_stats()
        return self.summary_stats
