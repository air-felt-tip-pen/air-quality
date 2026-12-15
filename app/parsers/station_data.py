class StationData:
    """
    Class for station data, its sensors, and air quality index.
    """

    def __init__(self, station: dict, sensors: list[dict], aq_index: dict | None = None):
        """
        :param station: dict with station info
        :param sensors: list of dicts with sensor info
        :param aq_index: dict with air quality index
        """
        self._city_id = station.get("city_id")
        self._station_id = station.get("station_id")
        self._station_name = station.get("station_name")
        self._powiat = station.get("powiat")
        self._wojewodztwo = station.get("wojewodztwo")
        self._coords = station.get("coords")

        self._aq_index = aq_index or {}
        self.sensors: dict[int, dict] = {
            s["sensor_id"]: s
            for s in sensors
            if s.get("sensor_id") is not None
        }

    @property
    def station_index(self) -> str:
        """
        Get the main air quality index for the station.
        :return: index name as string
        """
        return self._aq_index.get("overall_index") or "Brak indeksu"

    def to_dict(self) -> dict:
        """
        Convert all station and sensor data to a dictionary.
        :return: dict with all data
        """
        pollutant_indices = self._aq_index.get("pollutants", {})
        individual = {}

        for sensor_id, data in self.sensors.items():
            code = data.get("code")
            value = data.get("value")

            if value is not None:
                sensor_index = pollutant_indices.get(code, "Brak indeksu")
            else:
                sensor_index = "Brak indeksu"

            individual[sensor_id] = {
                "sensor_id": sensor_id,
                "code": code,
                "name": data.get("name"),
                "value": value,
                "date": data.get("date"),
                "index": sensor_index,
            }

        return {
            "city_id": self._city_id,
            "station_id": self._station_id,
            "station_name": self._station_name,
            "powiat": self._powiat,
            "wojewodztwo": self._wojewodztwo,
            "coords": self._coords,
            "overall_index": self.station_index,
            "index_calc_date": self._aq_index.get("calc_date"),
            "sensors": individual,
        }

    @property
    def city_id(self):
        return self._city_id

    @property
    def station_id(self):
        return self._station_id

    @property
    def station_name(self):
        return self._station_name

    @property
    def powiat(self):
        return self._powiat

    @property
    def wojewodztwo(self):
        return self._wojewodztwo

    @property
    def coords(self) -> dict[str, float] | None:
        return self._coords

    def __str__(self) -> str:
        return f"{self._wojewodztwo} {self._powiat} {self._station_id} ({self._station_name}): {self.station_index}"

    def __repr__(self) -> str:
        return self.__str__()