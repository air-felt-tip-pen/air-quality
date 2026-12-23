# Тема проекта створення сайта з якістю повітря в Польщі

Щоб все працювало введи
```bash
uv sync
```

## Запуск проєкту

```bash
uv run python -m app.app
```

Запуск тестів:
```bash
uv run pytest -q
```
Інший спосіб запустити тести:
```bash
uv run pytest -v
```

Скільки % покрито тестами:
```bash
uv run pytest --cov=app --cov-report=term-missing
```

Після завершення роботи будуть автоматично створені або оновлені:
- `app/data/data.json` — очищені дані по всіх активних станціях;
- `app/data/data.csv` — таблиця вимірювань для аналізу;
- `app/data/figure/*.png` — 7 графіків якості повітря (6 будує `AirQualityAnalyzer.analyze()`, сьомий `daily_index_trend.png` — `BackEnd.run()` через `AirQualityPlotter.plot_daily_index_line()`);
- `app/bd_work/air_quality.db` — база даних SQLite (режим WAL) із 3 таблицями (`pipeline_runs`, `hourly_index_history`, `daily_summaries`): логи запусків і таймінги, погодинна історія індексу та середніх концентрацій (48 год), добові підсумки.


## Про проект
Бекенд-частина проєкту написана на Python та реалізує повний конвеєр обробки даних про якість повітря в Польщі з офіційного REST API GIOŚ (v1):
1. **Асинхронний збір даних** по всіх вимірювальних станціях Польщі та їхніх датчиках.
2. **Очищення та валідація** координат, дат і застарілих показників.
3. **Експорт та аналітика** (збереження у JSON і CSV, розрахунок статистики по воєводствах і повітах, генерація графіків).
4. **Логування та збереження підсумків** у базу даних SQLite через SQLAlchemy разом із замірами часу виконання кожного етапу.


## Файли

### Структура проєкту

```text
├── app
│   ├── analytics
│   │   ├── __init__.py
│   │   ├── analyzer.py
│   │   ├── aq_plotter.py
│   │   └── csv_creator.py
│   ├── bd_work
│   │   ├── __init__.py
│   │   ├── air_quality.db
│   │   ├── models.py
│   │   └── repository.py
│   ├── data
│   │   ├── figure
│   │   │   ├── daily_index_trend.png
│   │   │   ├── index_distribution.png
│   │   │   ├── regions_NO2.png
│   │   │   ├── regions_O3.png
│   │   │   ├── regions_PM10.png
│   │   │   ├── regions_PM2.5.png
│   │   │   └── regions_SO2.png
│   │   ├── data.csv
│   │   └── data.json
│   ├── normalizers
│   │   ├── __init__.py
│   │   └── data_normalizer.py
│   ├── parsers
│   │   ├── __init__.py
│   │   ├── api_parsers.py
│   │   ├── gios_parser.py
│   │   └── station_data.py
│   ├── __init__.py
│   ├── app.py
│   ├── config.py
│   └── logging_config.py
├── docs
│   ├── analytics.md
│   ├── app.md
│   ├── bd_work.md
│   ├── data.md
│   ├── normalizers.md
│   ├── parsers.md
│   ├── tests.md
│   └── wymagania.png
├── tests
│   ├── analytics
│   │   ├── __init__.py
│   │   ├── test_analyzer.py
│   │   ├── test_aq_plotter.py
│   │   └── test_csv_creator.py
│   ├── bd_work
│   │   ├── __init__.py
│   │   ├── test_models.py
│   │   └── test_repository.py
│   ├── parsers
│   │   ├── __init__.py
│   │   ├── test_api_parsers.py
│   │   ├── test_gios_parser.py
│   │   └── test_station_data.py
│   ├── __init__.py
│   ├── conftest.py
│   ├── test_app.py
│   ├── test_config.py
│   └── test_logging_config.py
├── .gitignore
├── gio.md
├── pyproject.toml
├── README.md
└── uv.lock
```
Щоб отримати структуру проекта:
```bash
$exclude = @('.venv', '.idea', '.pytest_cache', '__pycache__', '.git', '.coverage', 'node_modules')
function Show-Tree($path = '.', $indent = '') {
    $items = Get-ChildItem -LiteralPath $path -Force | Where-Object { $exclude -notcontains $_.Name } | Sort-Object { -not $_.PSIsContainer }, Name
    for ($i = 0; $i -lt $items.Count; $i++) {
        $item = $items[$i]
        $isLast = ($i -eq $items.Count - 1)
        $prefix = if ($isLast) { '└── ' } else { '├── ' }
        $nextIndent = if ($isLast) { '    ' } else { '│   ' }
        Write-Output "$indent$prefix$($item.Name)"
        if ($item.PSIsContainer) {
            Show-Tree $item.FullName "$indent$nextIndent"
        }
    }
}
Show-Tree
```

### Документація модулів
- [docs/app.md](docs/app.md) — кореневі модулі (`app.py`, `config.py`, `logging_config.py`)
- [docs/parsers.md](docs/parsers.md) — мережеві парсери API GIOŚ (`app/parsers/`)
- [docs/normalizers.md](docs/normalizers.md) — валідація та очищення даних (`app/normalizers/`)
- [docs/analytics.md](docs/analytics.md) — CSV, статистика та графіки (`app/analytics/`)
- [docs/bd_work.md](docs/bd_work.md) — схема SQLite WAL та репозиторій (`app/bd_work/`)
- [docs/data.md](docs/data.md) — формат вихідних артефактів (`app/data/`)
- [docs/tests.md](docs/tests.md) — офлайн-набір тестів і покриття (`tests/`)

### Опис модулів та класів

#### Кореневі модулі (`app/`)
- **`app.py` (`BackEnd`)** — головний координатор конвеєра. Послідовно виконує парсинг (`GiosParser`), нормалізацію (`DataNormalizer`), атомарне збереження `data.json` (`.data.json.tmp` → `replace`), аналітику (`AirQualityAnalyzer`), запис погодинного знімка (`save_hourly`), перерахунок добової статистики (`update_daily_summary`), читання 24-годинної історії (`get_hourly_history`), побудову `daily_index_trend.png` та логування запуску (`save_run` зі статусом `SUCCESS`/`FAILED` і вкладеним `try/except`). Реальні ключі `timings`: `parse_time`, `clean_time`, `json_time`, `analyze_time`, `db_time`, `charts_sec`, `total_time` (плюс `stations_time` і `sensors_time` із `GiosParser`).
- **`config.py`** — централізовані константи: шляхи (`BASE_DIR`, `DATA_DIR`, `FIGURE_DIR`, `JSON_DATA_PATH`, `CSV_DATA_PATH`, `DB_PATH`, `DB_URL`), `GIOS_BASE_URL`, `WARSAW_TZ`, `TARGET_POLLUTANTS`, `INDEX_MAP`, `INDEX_COLORS`, ліміти свіжості (`MAX_DATA_AGE_HOURS = 3`, `MAX_INDEX_AGE_HOURS = 4`), параметри ретраїв (`MAX_REQUEST_RETRIES = 3`, `RETRY_BASE_DELAY = 0.5`, `RETRY_MAX_DELAY = 8.0`), географічні межі Польщі та HTTP/пагінація (`REQUEST_TIMEOUT = 8`, `MAX_CONCURRENT_REQUESTS = 25`, `STATIONS_PAGE_SIZE = 500`, `SENSORS_PAGE_SIZE = 500`).
- **`logging_config.py`** — `PrettyColorFormatter` (кольорові рівні логів і форматування `dict`/`list` через `pformat`) та фабрика `setup_logging()` (викликається під `if __name__ == "__main__":` у `app/app.py`).

#### Парсери (`app/parsers/`)
- **`station_data.py` (`StationData`)** — модель однієї станції: метадані (ID, назва, повіт, воєводство, координати), словник датчиків за унікальним `sensor_id`, офіційний індекс GIOŚ (`station_index`) та серіалізація через `to_dict()`.
- **`api_parsers.py` (`get_retry_delay`, `BaseParser`, `StationsParser`, `SensorParser`, `IndexParser`)**:
  - `get_retry_delay()` — пауза з заголовка `Retry-After` (стеля 30 с) або експоненціальний backoff із jitter (`0..0.25` с).
  - `BaseParser` — абстрактний базовий клас із валідацією HTTPS URL і `_make_request()` через `aiohttp` + `asyncio.Semaphore` (без ретраю на HTTP `400`, із ретраями на HTTP `429`/`5xx`, таймаути та мережеві/JSON-помилки).
  - `StationsParser` — пагінація `/station/findAll` (`STATIONS_PAGE_SIZE`), дедуплікація `station_id`, винятки при збої сторінки, `powiat = None` якщо порожній, `wojewodztwo = "INNE"`, парсинг координат.
  - `SensorParser` — `/station/sensors/{id}` (`SENSORS_PAGE_SIZE`), попередня фільтрація за `TARGET_POLLUTANTS` до запиту `/data/getData/{id}`, вибір найсвіжішого непорожнього виміру (`Wartość is not None`).
  - `IndexParser` — `/aqindex/getIndex/{id}`, підтримка обгортки `AqIndex` і обох написань ключа API (`wskaźnika` / `wskażnika`).
- **`gios_parser.py` (`GiosParser`)** — оркестратор парсингу (`fetch_all()`, регістронезалежний `fetch_voivodeship()`, `get_data()` із `deepcopy`), заміри `timings` (`stations_time`, `sensors_time`) і діагностика `last_diagnostics` (лічильники станцій, активних індексів, порожніх сенсорів, аномалій).

#### Нормалізація (`app/normalizers/`)
- **`data_normalizer.py` (`DataNormalizer`)** — валідація координат у межах Польщі, нормалізація назв (`ul.`, `al.`, `os.`, `pl.`), дедуплікація `station_id`, фільтрація сенсорів за `max_sensor_age_hours` (`MAX_DATA_AGE_HOURS = 3`) та індексу за `max_index_age_hours` (`MAX_INDEX_AGE_HOURS = 4`, поле `index_is_fresh`; застарілий `overall_index` скидається в `"Brak indeksu"`, `index_rank = None`), параметри `drop_empty_stations`, `require_sensors`, `require_coords`, `drop_empty_regions`, підрахунок `sensors_count`.

#### Аналітика та візуалізація (`app/analytics/`)
- **`csv_creator.py` (`CsvBuilder`)** — конвертація у `pandas.DataFrame` (12 колонок), вибір найсвіжішого сенсора при дублікатах одного коду, ігнорування `index_calc_date` при `index_is_fresh = False`, атомарне збереження `app/data/data.csv` (`.data.tmp.csv` → `replace`) у `utf-8-sig`.
- **`aq_plotter.py` (`AirQualityPlotter`)** — атомарне збереження PNG (`.tmp_*` → `replace`, `dpi=150`, `Agg`): `plot_index_pie()` (`index_distribution.png`), `plot_regions()` (5 файлів `regions_{code}.png`, включно з `regions_PM2.5.png`) та `plot_daily_index_line()` (`daily_index_trend.png` — інвертована вісь Y `1..6`, фіксована вісь X `00:00–23:00`, кольорові смуги `axhspan`, коректна робота для 0, 1 або 2+ точок).
- **`analyzer.py` (`AirQualityAnalyzer`)** — об'єднує `CsvBuilder` і `AirQualityPlotter`, `find_best_and_worst()` (групування за `"wojewodztwo"` або `["wojewodztwo", "powiat"]`, виключення `None` і `"inne"` без урахування регістру), `_build_summary_stats()` (`summary_stats` — лише логується і повертається з `BackEnd.run()`, у БД не зберігається).

#### База даних (`app/bd_work/`)
- **`models.py` (`Base`, `PipelineRun`, `HourlyIndexHistory`, `DailySummary`, `get_engine`, `init_db`)** — 3 незалежні ORM-моделі SQLAlchemy 2.x для таблиць `pipeline_runs`, `hourly_index_history` і `daily_summaries`; `get_engine()` вмикає SQLite WAL і `timeout=15`, `init_db()` видаляє лише застарілі таблиці `parsing_logs` та `air_quality_summaries`, створює нові таблиці та логує попередження при відсутніх колонках.
- **`repository.py` (`POLLUTANT_THRESHOLDS`, `ensure_warsaw_tz`, `compute_dominant_pollutant`, `AirQualityRepository`)** — нормування середніх за порогами «Bardzo dobry» для `dominant_pollutant`, захист від naive `datetime`, методи `save_run()`, `save_hourly()` (UPSERT + очищення старших за 48 год), `update_daily_summary()` (перерахунок усіх агрегатів напряму з `hourly_index_history` зі збереженням `0.0`), `get_hourly_history(hours=24)`, `get_latest_summary()`, `get_recent_logs(limit=10)`.




## Вимоги до проекта

![wymagania.png](docs/wymagania.png)


## Корисні посилання

Ось посилання на api gios:

https://powietrze.gios.gov.pl/pjp/content/api

А ось посилання на сам сайт:

https://powietrze.gios.gov.pl/pjp/current!


### Дошка завдань:

https://trello.com/b/C1yehgVn
