# Тема проекта створення сайта з якістю повітря в Польщі
\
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
- `app/data/figure/*.png` — 6 графіків якості повітря;
- `app/bd_work/air_quality.db` — база даних SQLite із логами замірів часу та підсумковою статистикою.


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

### Опис модулів та класів

#### Головний модуль (`app/app.py`)
- **`BackEnd`** — головний координатор програми. Послідовно запускає парсинг, нормалізацію, збереження `data.json` та аналітику, вимірює час виконання кожного етапу (`parse_time`, `clean_time`, `json_time`, `analyze_time`, `total_time`) через `perf_counter()` і записує результати в базу даних.

#### Парсери (`app/parsers/`)
- **`station_data.py` (`StationData`)** — модель даних однієї вимірювальної станції. Зберігає метадані станції (ID, назву, повіт, воєводство, координати), словник її датчиків за унікальним `sensor_id` та офіційний індекс якості повітря GIOŚ (`overall_index`, індекси окремих речовин). Має метод `to_dict()` для серіалізації у JSON.
- **`api_parsers.py` (`BaseParser`)** — базовий абстрактний клас для всіх парсерів. Валідує базовий URL (`https://api.gios.gov.pl/pjp-api/v1/rest`) та виконує асинхронні GET-запити через `aiohttp` з обмеженням одночасних з'єднань (`asyncio.Semaphore`).
- **`api_parsers.py` (`StationsParser`)** — наслідується від `BaseParser`. Завантажує список усіх станцій із урахуванням пагінації API (`/station/findAll`) та перетворює координати у числовий формат.
- **`api_parsers.py` (`SensorParser`)** — наслідується від `BaseParser`. Отримує список датчиків станції (`/station/sensors/{id}`), паралельно завантажує їхні найсвіжіші вимірювання (`/data/getData/{id}`) та перевіряє актуальність даних за часом у Польщі `Europe/Warsaw` (`is_stale`).
- **`api_parsers.py` (`IndexParser`)** — наслідується від `BaseParser`. Отримує офіційний загальний індекс якості повітря для станції (`/aqindex/getIndex/{id}`) та категорії індексу для окремих забруднювачів (`PM10`, `PM2.5`, `O3`, `NO2`, `SO2`).
- **`gios_parser.py` (`GiosParser`)** — оркестратор парсингу, який об'єднує `StationsParser`, `SensorParser` та `IndexParser`. Асинхронно завантажує дані по всій Польщі (`fetch_all()`) або по вибраному воєводству (`fetch_voivodeship()`) і групує об'єкти `StationData` за регіонами.

#### Нормалізація (`app/normalizers/`)
- **`data_normalizer.py` (`DataNormalizer`)** — очищує та валідує зібрані дані: перевіряє, чи координати потрапляють у географічні межі Польщі, форматує назви станцій і воєводств, відсіює застарілі (`is_stale`) або порожні показники, прибирає дублікати станцій та додає числовий ранг індексу (`index_rank`).

#### Аналітика та візуалізація (`app/analytics/`)
- **`csv_creator.py` (`CsvBuilder`)** — перетворює вкладений словник очищених станцій у плоску таблицю `pandas.DataFrame` та зберігає її у файл `app/data/data.csv` (у кодуванні `utf-8-sig`).
- **`aq_plotter.py` (`AirQualityPlotter`)** — відповідає за побудову та безпечне збереження PNG-графіків через `Matplotlib` у папку `app/data/figure/` (кругова діаграма розподілу індексів по станціях та стовпчасті діаграми порівняння найчистішого й найбруднішого воєводства та повіту для `PM10`, `PM2.5`, `O3`, `NO2`, `SO2`).
- **`analyzer.py` (`AirQualityAnalyzer`)** — об'єднує `CsvBuilder` та `AirQualityPlotter`, обчислює середні показники забруднення по регіонах і формує підсумкову статистику (`summary_stats`) для збереження в БД.

#### База даних (`app/bd_work/`)
- **`models.py` (`ParsingLog`, `AirQualitySummary`, `init_db`)** — ORM-моделі SQLAlchemy для SQLite (`air_quality.db`). `ParsingLog` зберігає історію запусків, статус, кількість станцій і час виконання кожного кроку; `AirQualitySummary` зберігає найкраще/найгірше воєводство та повіт за `PM10`, середній `PM10` по Польщі та середній ранг індексу, зв'язані з логом через `ForeignKey`.
- **`repository.py` (`AirQualityRepository`)** — шар роботи з базою даних: відповідає за транзакційне збереження результатів кожного запуску (`save_run()`) та отримання останніх підсумків і логів (`get_latest_summary()`, `get_recent_logs()`).




## Вимоги до проекта

![wymagania.png](docs/wymagania.png)


## Корисні посилання

Ось посилання на api gios:

https://powietrze.gios.gov.pl/pjp/content/api

А ось посилання на сам сайт:

https://powietrze.gios.gov.pl/pjp/current!


### Дошка завдань:

https://trello.com/b/C1yehgVn
