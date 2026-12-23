from pathlib import Path

import pandas as pd

from app.config import DATA_DIR, TARGET_POLLUTANTS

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
                latest_sensors: dict[str, dict] = {}
                for sensor in st["sensors"].values():
                    code = sensor["code"]
                    previous = latest_sensors.get(code)
                    if previous is None or (sensor.get("date") or "") > (
                        previous.get("date") or ""
                    ):
                        latest_sensors[code] = sensor
                sensors = {code: s["value"] for code, s in latest_sensors.items()}
                dates = [s["date"] for s in st["sensors"].values() if s.get("date")]
                if st.get("index_is_fresh") and st.get("index_calc_date"):
                    dates.append(st["index_calc_date"])
                data_hour = max(dates) if dates else None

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
        tmp_file = self.path / ".data.tmp.csv"
        try:
            self.data.to_csv(tmp_file, index=False, encoding="utf-8-sig")
            tmp_file.replace(self.path / "data.csv")
        except Exception:
            tmp_file.unlink(missing_ok=True)
            raise
