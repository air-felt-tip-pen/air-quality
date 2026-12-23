import asyncio
import logging
from copy import deepcopy
from time import perf_counter

import aiohttp

from app.config import MAX_CONCURRENT_REQUESTS
from app.parsers.api_parsers import IndexParser, SensorParser, StationsParser
from app.parsers.station_data import StationData

logger = logging.getLogger(__name__)


class GiosParser:
    """
    Main parser class to get air quality data from GIOS API.
    """

    def __init__(self, url: str = "", max_concurrent: int = MAX_CONCURRENT_REQUESTS):
        """
        :param url: base API link
        :param max_concurrent: max number of requests at the same time
        """
        self.max_concurrent = max_concurrent
        self._station_parser = StationsParser(url)
        self._sensor_parser = SensorParser(url)
        self._index_parser = IndexParser(url)
        self._data: dict[str, list[StationData]] = {}
        self.timings: dict[str, float] = {}
        self.last_diagnostics: dict = {}

    async def _fetch_station_data(
        self,
        session: aiohttp.ClientSession,
        station: dict,
        semaphore: asyncio.Semaphore,
    ) -> StationData:
        """
        Get sensors and index for one station.
        :param session: active web session
        :param station: dict with station info
        :param semaphore: limit for parallel requests
        :return: Data object for this station
        """
        sensors, aq_index = await asyncio.gather(
            self._sensor_parser.fetch(
                session, station["station_id"], semaphore=semaphore
            ),
            self._index_parser.fetch(
                session, station["station_id"], semaphore=semaphore
            ),
        )
        return StationData(station, sensors, aq_index)

    async def _fetch_async(
        self, wojewodztwo: str | None = None
    ) -> dict[str, list[StationData]]:
        """
        Download data for all stations or one region.
        :param wojewodztwo: region name to filter (optional)
        :return: dict with region names and lists of Data objects
        """
        semaphore = asyncio.Semaphore(self.max_concurrent)

        async with aiohttp.ClientSession() as session:
            t0 = perf_counter()
            all_stations = await self._station_parser.fetch(
                session, semaphore=semaphore
            )
            stations_time = round(perf_counter() - t0, 2)
            logger.info(
                "Fetched %d stations in %.2fs", len(all_stations), stations_time
            )

            if wojewodztwo:
                target = wojewodztwo.strip().casefold()
                all_stations = [
                    st for st in all_stations if st["wojewodztwo"].casefold() == target
                ]

            grouped: dict[str, list[dict]] = {}
            for st in all_stations:
                woj = st["wojewodztwo"]
                if woj not in grouped:
                    grouped[woj] = []
                grouped[woj].append(st)

            t0 = perf_counter()
            result: dict[str, list[StationData]] = {}
            for woj, stations_in_woj in grouped.items():
                tasks = [
                    self._fetch_station_data(session, st, semaphore=semaphore)
                    for st in stations_in_woj
                ]
                result[woj] = list(await asyncio.gather(*tasks))
            sensors_time = round(perf_counter() - t0, 2)
            logger.info(
                "Fetched sensors and indices for %d stations in %.2fs",
                len(all_stations),
                sensors_time,
            )

        self.timings = {
            "stations_time": stations_time,
            "sensors_time": sensors_time,
        }

        if wojewodztwo is None:
            self._data = result
        else:
            self._data.update(result)

        self._log_diagnostics(result)
        return self.get_data()

    def _log_diagnostics(self, result: dict[str, list[StationData]]) -> dict:
        """
        Count and log summary numbers for parsed stations and sensors.
        :param result: dict with region names and lists of StationData
        :return: dict with diagnostic counts and station IDs
        """
        all_stations = [st for stations in result.values() for st in stations]
        total_stations = len(all_stations)
        valid_index_count = sum(
            1 for st in all_stations if st.station_index != "Brak indeksu"
        )
        zero_sensors_count = sum(1 for st in all_stations if len(st.sensors) == 0)
        missing_sensors_with_index = [
            st.station_id
            for st in all_stations
            if st.station_index != "Brak indeksu" and len(st.sensors) == 0
        ]

        self.last_diagnostics = {
            "total_stations": total_stations,
            "valid_index_count": valid_index_count,
            "zero_sensors_count": zero_sensors_count,
            "missing_sensors_with_index": missing_sensors_with_index,
        }

        logger.info(
            "Parsing diagnostics: total_stations = %d, valid_index = %d, zero_sensors = %d, active_index_without_sensors = %d",
            total_stations,
            valid_index_count,
            zero_sensors_count,
            len(missing_sensors_with_index),
        )
        if missing_sensors_with_index:
            logger.warning(
                "Stations with active overall_index but 0 sensors (%d): %s",
                len(missing_sensors_with_index),
                missing_sensors_with_index,
            )

        return self.last_diagnostics

    def fetch_voivodeship(self, wojewodztwo: str) -> list[StationData]:
        """
        Get data for all stations in one region.
        :param wojewodztwo: region name
        :return: list of Data objects
        """
        data = asyncio.run(self._fetch_async(wojewodztwo=wojewodztwo))
        target = wojewodztwo.strip().casefold()
        for woj, stations in data.items():
            if woj.casefold() == target:
                return stations
        return []

    def fetch_all(self) -> dict[str, list[StationData]]:
        """
        Get data for all stations in Poland.
        :return: dict with regions and lists of Data objects
        """
        return asyncio.run(self._fetch_async())

    def get_data(self) -> dict[str, list[StationData]]:
        """
        Get a safe copy of saved data.
        :return: dict with regions and lists of Data objects
        """
        return deepcopy(self._data)
