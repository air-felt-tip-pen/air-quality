from pathlib import Path
from zoneinfo import ZoneInfo

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
FIGURE_DIR = DATA_DIR / "figure"
JSON_DATA_PATH = DATA_DIR / "data.json"
CSV_DATA_PATH = DATA_DIR / "data.csv"

DB_PATH = BASE_DIR / "bd_work" / "air_quality.db"
DB_URL = f"sqlite:///{DB_PATH}"

GIOS_BASE_URL = "https://api.gios.gov.pl/pjp-api/v1/rest"
WARSAW_TZ = ZoneInfo("Europe/Warsaw")

TARGET_POLLUTANTS = ("PM10", "PM2.5", "O3", "NO2", "SO2")

INDEX_MAP = {
    "Bardzo dobry": 1,
    "Dobry": 2,
    "Umiarkowany": 3,
    "Dostateczny": 4,
    "Zły": 5,
    "Bardzo zły": 6,
}

INDEX_COLORS = {
    "Bardzo dobry": "#2ecc71",
    "Dobry": "#82e0aa",
    "Umiarkowany": "#f1c40f",
    "Dostateczny": "#e67e22",
    "Zły": "#e74c3c",
    "Bardzo zły": "#8e44ad",
    "Brak indeksu": "#95a5a6",
}

MAX_DATA_AGE_HOURS = 3
MAX_INDEX_AGE_HOURS = 4
MAX_REQUEST_RETRIES = 3
RETRY_BASE_DELAY = 0.5
RETRY_MAX_DELAY = 8.0

POLAND_LAT_BOUNDS = (49.0, 55.0)
POLAND_LON_BOUNDS = (14.0, 24.5)

REQUEST_TIMEOUT = 8
MAX_CONCURRENT_REQUESTS = 25
STATIONS_PAGE_SIZE = 500
SENSORS_PAGE_SIZE = 500
