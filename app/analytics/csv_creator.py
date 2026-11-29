from pathlib import Path
import pandas as pd

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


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

                rows.append({
                    "wojewodztwo": st["wojewodztwo"],
                    "powiat": st["powiat"],
                    "station_id": st["station_id"],
                    "sensors_count": st["sensors_count"],
                    "overall_index": st["overall_index"],
                    "index_rank": st["index_rank"],
                    "data_hour": data_hour,
                    "PM10": sensors.get("PM10"),
                    "PM2.5": sensors.get("PM2.5"),
                    "O3": sensors.get("O3"),
                    "NO2": sensors.get("NO2"),
                    "SO2": sensors.get("SO2"),
                })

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