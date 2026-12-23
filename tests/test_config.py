from pathlib import Path
from zoneinfo import ZoneInfo

from app import config


def test_paths_and_url_constants():
    assert isinstance(config.BASE_DIR, Path)
    assert isinstance(config.DATA_DIR, Path)
    assert isinstance(config.FIGURE_DIR, Path)
    assert isinstance(config.JSON_DATA_PATH, Path)
    assert isinstance(config.CSV_DATA_PATH, Path)
    assert isinstance(config.DB_PATH, Path)
    assert config.DB_URL.startswith("sqlite:///")
    assert config.GIOS_BASE_URL.startswith("https://")
    assert isinstance(config.WARSAW_TZ, ZoneInfo)


def test_pollutants_and_index_maps():
    assert isinstance(config.TARGET_POLLUTANTS, tuple)
    assert "PM10" in config.TARGET_POLLUTANTS
    assert len(config.INDEX_MAP) > 0
    assert all(isinstance(v, int) for v in config.INDEX_MAP.values())
    assert "Brak indeksu" in config.INDEX_COLORS


def test_numeric_and_retry_constraints():
    assert config.MAX_DATA_AGE_HOURS > 0
    assert config.MAX_INDEX_AGE_HOURS > 0
    assert config.REQUEST_TIMEOUT > 0
    assert config.MAX_CONCURRENT_REQUESTS > 0
    assert config.STATIONS_PAGE_SIZE > 0
    assert config.SENSORS_PAGE_SIZE > 0
    assert config.MAX_REQUEST_RETRIES >= 0
    assert config.RETRY_BASE_DELAY > 0
    assert config.RETRY_BASE_DELAY <= config.RETRY_MAX_DELAY
    assert config.POLAND_LAT_BOUNDS[0] < config.POLAND_LAT_BOUNDS[1]
    assert config.POLAND_LON_BOUNDS[0] < config.POLAND_LON_BOUNDS[1]
