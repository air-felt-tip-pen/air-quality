from pathlib import Path
import pandas as pd

from config import DATA_DIR, TARGET_POLLUTANTS

DEFAULT_DATA_DIR = DATA_DIR


class CsvBuilder:
    """
    Class for converting cleaned air quality data into a DataFrame and CSV file.
    """
    def __init__(self, path: str | Path = DEFAULT_DATA_DIR):
        """
        :param path: folder path for saving the CSV file
        """
        self.path = Path(path)
        self.data = pd.DataFrame()

    def _build_dataframe(self, clean_data: dict):
        """
        Convert cleaned station dict into a flat pandas DataFrame.
        :param clean_data: dict with cleaned station data
        """
        rows = []
        for stations in clean_data.values():
            for st in stations:
                sensors = {s["code"]: s["value"] for s in st["sensors"].values()}
                dates = [s["date"] for s in st["sensors"].values()]
                data_hour = st["index_calc_date"] or (max(dates) if dates else None)

                row = {
                    "wojewodztwo": st["wojewodztwo"],
                    "powiat": st["powiat"],
                    "station_id": st["station_id"],
                    "sensors_count": st["sensors_count"],
                    "overall_index": st["overall_index"],
                    "index_rank": st["index_rank"],
                    "data_hour": data_hour,
                }
                for code in TARGET_POLLUTANTS:
                    row[code] = sensors.get(code)
                rows.append(row)

        self.data = pd.DataFrame(rows)
        if not rows:
            self.data = pd.DataFrame()
            return
        self.data["index_rank"] = self.data["index_rank"].astype("Int64")

    def info(self) -> None:
        """
        Print the first rows and summary info of the DataFrame.
        """
        print(self.data.head())
        print(self.data.info())

    def to_csv(self, clean_data: dict) -> None:
        """
        Build the DataFrame and save it to data.csv.
        :param clean_data: dict with cleaned station data
        """
        self._build_dataframe(clean_data)
        self.path.mkdir(parents=True, exist_ok=True)
        self.data.to_csv(self.path / "data.csv", index=False, encoding="utf-8-sig")