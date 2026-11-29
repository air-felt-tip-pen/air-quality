from pathlib import Path
import pandas as pd

from analytics.csv_creator import CsvBuilder
from analytics.aq_plotter import AirQualityPlotter

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class AirQualityAnalyzer:
    """
    Main class to analyze air quality data and create charts.
    """
    POLLUTANTS = ["PM10", "PM2.5", "O3", "NO2", "SO2"]

    def __init__(self, path: str | Path = DEFAULT_DATA_DIR):
        """
        :param path: folder path for saving CSV and charts
        """
        base_path = Path(path)
        self.csv = CsvBuilder(base_path)
        self.plotter = AirQualityPlotter(base_path / "figure")
        self.data = pd.DataFrame()

        self.info = {}

    def find_best_and_worst(self, group_col: str, code: str) -> dict[str, float | str]:
        """
        Find regions with the lowest and highest average pollution.
        :param group_col: column name to group by (like 'wojewodztwo' or 'powiat')
        :param code: pollutant code (like 'PM10' or 'O3')
        :return: dict with best and worst region names and averages
        """
        means = self.data.dropna(subset=[group_col, code]).groupby(group_col)[code].mean()
        if means.empty:
            return {}
        return {
            "best_name": means.idxmin(),
            "best_avg": float(means.min()),
            "worst_name": means.idxmax(),
            "worst_avg": float(means.max()),
        }

    def analyze(self, clean_data: dict) -> dict:
        """
        Save data to CSV and generate all air quality charts.
        :param clean_data: dict with cleaned station data
        """
        self.csv.to_csv(clean_data)
        self.data = self.csv.data

        dates = self.data["data_hour"].dropna()
        hour = str(dates.max())[11:16] if not dates.empty else "--:--"

        self.plotter.plot_index_pie(self.data["overall_index"].value_counts(), hour)

        for code in self.POLLUTANTS:
            if code not in self.data:
                continue

            woj = self.find_best_and_worst("wojewodztwo", code)
            powiat = self.find_best_and_worst("powiat", code)

            if woj and powiat:
                self.plotter.plot_regions(woj, powiat, code, hour)

        self.info = {
            "wojewodztwo": self.data["wojewodztwo"].value_counts().to_dict(),
            "powiat": self.data["powiat"].value_counts().to_dict(),
            "sensors_count": self.data["sensors_count"].value_counts().to_dict(),
            "index_rank": self.data["index_rank"].value_counts().to_dict(),
            "data_hour": self.data["data_hour"].value_counts().to_dict(),

        }
        return self.info
