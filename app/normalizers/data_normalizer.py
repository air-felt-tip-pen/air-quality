import math
import re
from datetime import datetime
from typing import Any

from app.config import (
    INDEX_MAP,
    MAX_DATA_AGE_HOURS,
    MAX_INDEX_AGE_HOURS,
    POLAND_LAT_BOUNDS,
    POLAND_LON_BOUNDS,
    WARSAW_TZ,
)


class DataNormalizer:
    """
    Normalizes, validates, and filters air quality data parsed from GIOS API.
    """

    INDEX_RANK: dict[str, int] = dict(INDEX_MAP)
    _INDEX_LOOKUP = {k.casefold(): k for k in INDEX_RANK}
    _WARSAW_TIMEZONE = WARSAW_TZ
    _PL_LAT = POLAND_LAT_BOUNDS
    _PL_LON = POLAND_LON_BOUNDS

    def __init__(
        self,
        drop_empty_stations: bool = True,
        require_sensors: bool = False,
        require_coords: bool = False,
        drop_empty_regions: bool = True,
        max_sensor_age_hours: int | None = MAX_DATA_AGE_HOURS,
        max_index_age_hours: int | None = MAX_INDEX_AGE_HOURS,
    ):
        """
        :param drop_empty_stations: remove stations with no valid sensors AND 'Brak indeksu'
        :param require_sensors: remove stations that have 0 valid sensors (even if overall_index exists)
        :param require_coords: remove stations without valid Polish coordinates
        :param drop_empty_regions: remove voivodeships that have 0 stations after filtering
        :param max_sensor_age_hours: max age in hours for sensor readings (defaults to MAX_DATA_AGE_HOURS)
        :param max_index_age_hours: max age in hours for overall index (defaults to MAX_INDEX_AGE_HOURS)
        """
        self.drop_empty_stations = drop_empty_stations
        self.require_sensors = require_sensors
        self.require_coords = require_coords
        self.drop_empty_regions = drop_empty_regions
        self.max_sensor_age_hours = max_sensor_age_hours
        self.max_index_age_hours = max_index_age_hours

    def clean(self, data: dict[str, list[Any]]) -> dict[str, list[dict]]:
        """
        Clean and normalize all voivodeships and their stations.
        Accepts dicts containing Data objects or already serialized station dicts.
        """
        if not isinstance(data, dict):
            return {}

        result: dict[str, list[dict]] = {}
        for raw_region in sorted(data):
            region = self._text(raw_region).upper()
            if not region:
                continue

            seen_ids: set[int] = set()
            stations: list[dict] = []

            for raw_st in data.get(raw_region) or []:
                st = self._normalize_station(raw_st, region)
                if st and st["station_id"] not in seen_ids:
                    seen_ids.add(st["station_id"])
                    stations.append(st)

            stations.sort(key=lambda s: s["station_name"].casefold())
            if stations or not self.drop_empty_regions:
                result[region] = stations

        return result

    def _normalize_station(self, station: Any, fallback_region: str) -> dict | None:
        """
        Clean and validate data for one station.
        :param station: station object or dict
        :param fallback_region: region name to use if station region is empty
        :return: cleaned station dict or None if skipped
        """
        raw = station.to_dict() if hasattr(station, "to_dict") else station
        if not isinstance(raw, dict):
            return None

        station_id = self._num(raw.get("station_id"), int)
        name = re.sub(
            r"\b(ul|al|os|pl)\.(?=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż])",
            r"\1. ",
            self._text(raw.get("station_name")),
            flags=re.IGNORECASE,
        )
        if station_id is None or not name:
            return None

        raw_coords = raw.get("coords")
        coords = self._normalize_coords(raw_coords)
        if (raw_coords is not None and coords is None) or (
            self.require_coords and not coords
        ):
            return None

        overall_index = self._index_label(raw.get("overall_index"))
        calc_dt = self._parse_dt(raw.get("index_calc_date"))
        now = datetime.now(self._WARSAW_TIMEZONE)
        index_age = (now - calc_dt).total_seconds() if calc_dt is not None else None
        index_is_fresh = (
            overall_index != "Brak indeksu"
            and index_age is not None
            and index_age >= 0
            and (
                self.max_index_age_hours is None
                or index_age <= self.max_index_age_hours * 3600
            )
        )
        if not index_is_fresh:
            overall_index = "Brak indeksu"

        sensors = self._normalize_sensors(raw.get("sensors"))

        if (self.require_sensors and not sensors) or (
            self.drop_empty_stations and not sensors and not index_is_fresh
        ):
            return None

        return {
            "city_id": self._num(raw.get("city_id"), int),
            "station_id": station_id,
            "station_name": name,
            "powiat": self._text(raw.get("powiat")) or None,
            "wojewodztwo": self._text(raw.get("wojewodztwo")).upper()
            or fallback_region,
            "coords": coords,
            "overall_index": overall_index,
            "index_rank": self.INDEX_RANK.get(overall_index),
            "index_calc_date": calc_dt.strftime("%Y-%m-%d %H:%M:%S")
            if calc_dt is not None
            else None,
            "index_is_fresh": index_is_fresh,
            "sensors_count": len(sensors),
            "sensors": sensors,
        }

    def _normalize_sensors(self, raw_sensors: Any) -> dict[int, dict]:
        """
        Clean and filter sensors for one station.
        :param raw_sensors: dict with raw sensor data
        :return: dict with valid sensors keyed by sensor ID as int
        """
        if not isinstance(raw_sensors, dict):
            return {}

        clean: dict[int, dict] = {}
        now = datetime.now(self._WARSAW_TIMEZONE)
        items = sorted(
            raw_sensors.items(),
            key=lambda x: str(
                (x[1] or {}).get("code") or (x[1] or {}).get("Kod") or ""
            ),
        )

        for raw_key, s in items:
            if not isinstance(s, dict):
                continue

            val = self._num(s.get("value") if "value" in s else s.get("Value"), float)
            code = self._text(s.get("code") or s.get("Kod"))
            dt = self._parse_dt(s.get("date") if "date" in s else s.get("Data"))
            sensor_id = self._num(s.get("sensor_id") or raw_key, int)

            if val is None or val < 0 or not code or not dt or sensor_id is None:
                continue
            age = (now - dt).total_seconds()
            if age < 0:
                continue
            if (
                self.max_sensor_age_hours is not None
                and age > self.max_sensor_age_hours * 3600
            ):
                continue

            idx = self._index_label(s.get("index"))
            clean[sensor_id] = {
                "sensor_id": sensor_id,
                "code": code,
                "name": self._text(s.get("name")) or code,
                "value": round(val, 3),
                "date": dt.strftime("%Y-%m-%d %H:%M:%S"),
                "index": idx,
                "index_rank": self.INDEX_RANK.get(idx),
            }

        return clean

    def _normalize_coords(self, coords: Any) -> dict[str, float] | None:
        """
        Check if coordinates are valid numbers inside Poland.
        :param coords: dict with 'lat' and 'lon'
        :return: rounded coords dict or None
        """
        if not isinstance(coords, dict):
            return None
        lat = self._num(coords.get("lat"), float)
        lon = self._num(coords.get("lon"), float)
        if (
            lat is not None
            and lon is not None
            and self._PL_LAT[0] <= lat <= self._PL_LAT[1]
            and self._PL_LON[0] <= lon <= self._PL_LON[1]
        ):
            return {"lat": round(lat, 6), "lon": round(lon, 6)}
        return None

    def _index_label(self, label: Any) -> str:
        """
        Normalize air quality index name.
        :param label: raw index text
        :return: standard index name or 'Brak indeksu'
        """
        return self._INDEX_LOOKUP.get(self._text(label).casefold(), "Brak indeksu")

    @staticmethod
    def _text(val: Any) -> str:
        """
        Clean text and remove extra spaces.
        :param val: value to convert to text
        :return: clean string
        """
        return re.sub(r"\s+", " ", str(val).strip()) if val is not None else ""

    @staticmethod
    def _num(val: Any, cast: type[int | float]) -> Any:
        """
        Convert a value to int or float safely.
        :param val: raw number value
        :param cast: int or float type
        :return: number or None if invalid
        """
        if val is None or isinstance(val, bool):
            return None
        try:
            res = cast(val)
            return res if math.isfinite(res) else None
        except TypeError, ValueError:
            return None

    @classmethod
    def _parse_dt(cls, val: Any) -> datetime | None:
        """
        Parse date string and set Warsaw time zone.
        :param val: date and time as string
        :return: datetime object in Europe/Warsaw or None
        """
        if not isinstance(val, str) or len(val.strip()) < 16:
            return None
        try:
            dt = datetime.fromisoformat(val.strip())
            if dt.tzinfo is None:
                return dt.replace(tzinfo=cls._WARSAW_TIMEZONE)
            return dt.astimezone(cls._WARSAW_TIMEZONE)
        except ValueError:
            return None
