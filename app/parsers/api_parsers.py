from abc import ABC, abstractmethod
import asyncio
from contextlib import nullcontext
import logging
import aiohttp

from config import (
    GIOS_BASE_URL,
    REQUEST_TIMEOUT,
    SENSORS_PAGE_SIZE,
    STATIONS_PAGE_SIZE,
    TARGET_POLLUTANTS,
)

logger = logging.getLogger(__name__)


class BaseParser(ABC):
    """
    Base class for all API parsers.
    """

    def __init__(self, url: str = ""):
        """
        :param url: base API link
        """
        if not isinstance(url, str):
            raise TypeError("Url must be a string")
        if url and not url.startswith("https://"):
            raise ValueError("Url must start with 'https://'")

        self._URL = (url or GIOS_BASE_URL).rstrip("/")

    async def _make_request(
        self,
        session: aiohttp.ClientSession,
        endpoint: str,
        timeout: int = REQUEST_TIMEOUT,
        semaphore: asyncio.Semaphore | None = None,
        context: str | None = None,
    ) -> dict | None:
        """
        Send a GET request to the API and return JSON.
        :param session: active web session
        :param endpoint: API path
        :param timeout: max wait time in seconds
        :param semaphore: limit for parallel requests
        :param context: optional human-readable label for warning logs
        :return: JSON dict or None if error
        """
        url = f"{self._URL}/{endpoint.lstrip('/')}"
        label = context or endpoint
        limiter = semaphore if semaphore is not None else nullcontext()
        async with limiter:
            try:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=timeout)) as response:
                    if response.status == 400:
                        logger.debug("%s: HTTP 400", label)
                        return None
                    if response.status != 200:
                        logger.warning("%s: HTTP %s", label, response.status)
                        return None
                    return await response.json()
            except asyncio.TimeoutError:
                logger.warning("%s: TimeoutError after %ss", label, timeout)
                return None
            except (aiohttp.ClientError, ValueError) as exc:
                logger.warning("%s: request error (%s)", label, exc)
                return None

    @property
    def url(self) -> str:
        """
        Get base API link.
        """
        return self._URL

    @abstractmethod
    async def fetch(self, session: aiohttp.ClientSession, *args, **kwargs):
        """
        Abstract method to download data from API.
        """
        pass


class StationsParser(BaseParser):
    """
    Parser for getting the list of all stations.
    """

    @staticmethod
    def _parse_coords(lat_raw, lon_raw) -> dict[str, float] | None:
        """
        Convert raw coordinates to numbers.
        :param lat_raw: latitude as text or number
        :param lon_raw: longitude as text or number
        :return: dict with lat and lon or None
        """
        if lat_raw is None or lon_raw is None:
            return None
        try:
            return {"lat": float(lat_raw), "lon": float(lon_raw)}
        except (ValueError, TypeError):
            return None

    async def fetch(self, session: aiohttp.ClientSession, semaphore: asyncio.Semaphore | None = None, *args, **kwargs) -> list[dict]:
        """
        Download all stations from API page by page.
        :param session: active web session
        :param semaphore: limit for parallel requests
        :return: list of dicts with station info
        """
        all_raw_stations = []
        page = 0
        size = STATIONS_PAGE_SIZE
        while True:
            data = await self._make_request(
                session,
                f"/station/findAll?page={page}&size={size}",
                semaphore=semaphore,
                context=f"Stations page {page}",
            )
            if not data:
                if page == 0:
                    raise ConnectionError("Failed to fetch stations from GIOŚ API")
                break

            raw_stations = data.get("Lista stacji pomiarowych") or []
            if not raw_stations:
                break

            all_raw_stations.extend(raw_stations)

            total_pages: int | None = data.get("totalPages")
            if total_pages is not None and page + 1 >= total_pages:
                break
            if len(raw_stations) < size:
                break

            page += 1

        stations: list[dict] = []
        seen_ids: set = set()
        for item in all_raw_stations:
            station_id = item.get("Identyfikator stacji")
            if station_id is not None:
                if station_id in seen_ids:
                    continue
                seen_ids.add(station_id)
            stations.append(
                {
                    "city_id": item.get("Identyfikator miasta"),
                    "station_id": station_id,
                    "station_name": item.get("Nazwa stacji"),
                    "powiat": item.get("Powiat") or "Inne",
                    "wojewodztwo": item.get("Województwo") or "INNE",
                    "coords": self._parse_coords(item.get("WGS84 φ N"), item.get("WGS84 λ E")),
                }
            )
        return stations


class SensorParser(BaseParser):
    """
    Parser for getting sensors and their values for a station.
    """

    async def _fetch_single_sensor(self, session: aiohttp.ClientSession, sensor_meta: dict, semaphore: asyncio.Semaphore | None = None) -> dict:
        """
        Download the latest value for one sensor.
        :param session: active web session
        :param sensor_meta: dict with basic sensor info
        :param semaphore: limit for parallel requests
        :return: dict with sensor info and latest value
        """
        sensor_id = sensor_meta.get("Identyfikator stanowiska")
        data = await self._make_request(
            session,
            f"/data/getData/{sensor_id}",
            semaphore=semaphore,
            context=f"Sensor {sensor_id}",
        )

        latest = None
        if data:
            history = data.get("Lista danych pomiarowych") or []
            valid_data = [m for m in history if m.get("Wartość") is not None]
            latest = max(valid_data, key=lambda m: m.get("Data") or "", default=None)

        return {
            "sensor_id": sensor_id,
            "name": sensor_meta.get("Wskaźnik"),
            "code": (sensor_meta.get("Wskaźnik - kod") or "").strip(),
            "value": latest.get("Wartość") if latest else None,
            "date": latest.get("Data") if latest else None,
        }

    async def fetch(self, session: aiohttp.ClientSession, station_id: str | int | None = None, semaphore: asyncio.Semaphore | None = None, *args, **kwargs) -> list[dict]:
        """
        Download target sensors and their values for one station.
        :param session: active web session
        :param station_id: ID of the station
        :param semaphore: limit for parallel requests
        :return: list of dicts with sensor data
        """
        if station_id is None:
            raise ValueError("station_id is required")

        data = await self._make_request(
            session,
            f"/station/sensors/{station_id}?size={SENSORS_PAGE_SIZE}",
            semaphore=semaphore,
            context=f"Station {station_id}",
        )
        if not data:
            if data is not None:
                logger.warning("Station %s: empty sensors payload", station_id)
            return []

        sensors = data.get("Lista stanowisk pomiarowych dla podanej stacji") or []
        tasks = [
            self._fetch_single_sensor(session, s, semaphore=semaphore)
            for s in sensors
            if (s.get("Wskaźnik - kod") or "").strip() in TARGET_POLLUTANTS
            and s.get("Identyfikator stanowiska") is not None
        ]
        if not tasks:
            return []
        return list(await asyncio.gather(*tasks))


class IndexParser(BaseParser):
    """
    Parser for getting air quality index for a station.
    """

    @staticmethod
    def _get_pollutant_index(raw_index: dict[str, str], code: str) -> str:
        """
        Find index name for one pollutant in API data.
        :param raw_index: dict from API with index info
        :param code: pollutant code (like 'PM10' or 'O3')
        :return: index name or 'Brak indeksu'
        """
        keys = (
            f"Nazwa kategorii indeksu dla wskaźnika {code}",
            f"Nazwa kategorii indeksu dla wskażnika {code}",
        )
        for key in keys:
            value = raw_index.get(key)
            if value:
                return value
        return "Brak indeksu"

    async def fetch(self, session: aiohttp.ClientSession, station_id: str | int | None = None, semaphore: asyncio.Semaphore | None = None, *args, **kwargs) -> dict:
        """
        Download air quality index for one station.
        :param session: active web session
        :param station_id: ID of the station
        :param semaphore: limit for parallel requests
        :return: dict with overall index, date, and pollutant indices
        """
        if station_id is None:
            raise ValueError("station_id is required")

        data = await self._make_request(
            session,
            f"/aqindex/getIndex/{station_id}",
            semaphore=semaphore,
            context=f"Station {station_id} index",
        )
        if not isinstance(data, dict):
            return {"overall_index": "Brak indeksu", "calc_date": None, "pollutants": {}}

        raw_index = data.get("AqIndex") or data

        pollutants = {
            code: self._get_pollutant_index(raw_index, code)
            for code in TARGET_POLLUTANTS
        }

        return {
            "overall_index": raw_index.get("Nazwa kategorii indeksu") or "Brak indeksu",
            "calc_date": raw_index.get("Data wykonania obliczeń indeksu"),
            "pollutants": pollutants,
        }