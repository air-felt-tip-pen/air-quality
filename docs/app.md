# Кореневі модулі `app/` (`docs/app.md`)

## 1. Призначення (TL;DR)

Кореневі файли пакета `app/` утворюють **точку входу, шар оркестрації, єдину конфігурацію та консольне логування** всього ETL-конвеєра якості повітря GIOŚ. Вони не містять логіки HTTP-парсингу, валідації датчиків чи SQL-запитів — натомість `BackEnd` зв'язує підпакети `parsers`, `normalizers`, `analytics` і `bd_work` в єдиний запуск, заміряє таймінги кожного етапу, атомарно зберігає `data.json` і логує результат у SQLite. Саме ці файли визначають спільні константи (`config.py`), формат консольного виводу (`logging_config.py`) і спосіб запуску проєкту як Python-пакета (`__init__.py` + `python -m app.app`).

---

## 2. Структура папки

Нижче показано лише кореневі файли `app/` (підпакети `analytics/`, `bd_work/`, `normalizers/` і `parsers/` документуються окремо):

```text
app/
├── __init__.py        # Порожній маркер Python-пакета (без реекспортів та ініціалізації)
├── app.py             # Оркестратор BackEnd (повний конвеєр, таймінги, запис data.json) і точка входу __main__
├── config.py          # Централізовані константи шляхів, API GIOŚ, таймзони, шкали індексів і лімітів
└── logging_config.py  # PrettyColorFormatter (ANSI-кольори + pprint) і фабрика setup_logging()

```



У репозиторії кореневі файли покриті тестами `tests/test_app.py`, `tests/test_config.py` і `tests/test_logging_config.py`, а папка вихідних артефактів `app/data/` створюється динамічно під час виконання.

---

## 3. Взаємодія з іншим кодом (Data Flow & Вплив змін)

```mermaid
flowchart TD
    CFG["app/config.py<br/>Шляхи, URL, TZ,<br/>ліміти, індекси"]
    LOG["app/logging_config.py<br/>setup_logging()<br/>PrettyColorFormatter"]
    ENTRY["__main__ /<br/>зовнішній виклик"]
    APP["app/app.py<br/>BackEnd.run()"]
    GP["GiosParser<br/>.fetch_all()"]
    NORM["DataNormalizer<br/>.clean()"]
    JSON[("app/data/<br/>data.json")]
    AZ["AirQualityAnalyzer<br/>.analyze()"]
    REPO["AirQualityRepository<br/>SQLite WAL"]
    PLOT["AirQualityPlotter<br/>plot_daily_index_line()"]
    OUT["dict результату<br/>+ консольні логи"]

    ENTRY -->|"старт"| LOG
    ENTRY -->|"запуск"| APP
    CFG -->|"константи"| APP
    CFG -.->|"API, ліміти"| GP
    CFG -.->|"межі, вік"| NORM
    CFG -.->|"шляхи, коди"| AZ
    CFG -.->|"DB_URL, TZ"| REPO
    APP -->|"fetch"| GP
    GP -->|"StationData"| APP
    APP -->|"clean"| NORM
    NORM -->|"clean_data"| APP
    APP -->|"save_json"| JSON
    APP -->|"analyze"| AZ
    AZ -->|"summary, df"| APP
    APP -->|"save_hourly"| REPO
    APP -->|"daily update"| REPO
    REPO -->|"hourly_rows"| APP
    APP -->|"24h ряд"| PLOT
    APP -->|"save_run"| REPO
    APP -->|"повертає"| OUT

```



### Що приймає

Кореневий шар не приймає сирих HTTP-відповідей напряму — він отримує конфігурацію з `config.py` і проміжні структури від сусідніх підпакетів:

* **Виклик `BackEnd(data_dir=DATA_DIR)`** — `data_dir: str | Path` (за замовчуванням `DATA_DIR` з `app/config.py`).


* **Від `GiosParser.fetch_all()`** — `dict[str, list[StationData]]`, а також `self.parser.timings: dict[str, float]` із ключами `"stations_time"` і `"sensors_time"`.


* **Від `DataNormalizer.clean(data)`** — `clean_data: dict[str, list[dict]]`; у `BackEnd.run()` читаються ключі `"sensors_count"` (з фолбеком на `len(st.get("sensors", {}))`).


* **Від `AirQualityAnalyzer.analyze(clean_data)` та `self.analyzer.data`** — словник `summary_stats: dict` і плоский `pandas.DataFrame`, із якого напряму беруться колонки `"data_hour"`, `"index_rank"` та всі коди з `TARGET_POLLUTANTS`.


* **Від `AirQualityRepository.get_hourly_history(hours=24)`** — `list[HourlyIndexHistory]`, який транзитивно передається в `plot_daily_index_line(...)`.


* **Від `logging` (для `PrettyColorFormatter.format()`)** — екземпляри `logging.LogRecord` із будь-яким повідомленням та опціональним `dict`/`list` в `record.args`.



### Що повертає і хто це споживає далі

* **`BackEnd.run() -> dict`** — повертає словник із точними ключами `"successful"` (`True`), `"stations_count"` (`int`), `"timings"` (`dict[str, float]` із 7 базовими ключами: `"parse_time"`, `"clean_time"`, `"json_time"`, `"analyze_time"`, `"db_time"`, `"charts_sec"`, `"total_time"`, плюс `"stations_time"` і `"sensors_time"`, якщо `self.parser.timings` непорожній) та `"summary"` (`summary_stats` з `AirQualityAnalyzer.analyze()`). У наданому репозиторії це значення перевіряється лише в `tests/test_app.py`; зовнішнього вебспоживача (на кшталт Flask із `README.md`) у коді ще немає.


* **Файловий артефакт `<data_dir>/data.json`** — UTF-8 JSON (`indent=4`, `ensure_ascii=False`) із копією `clean_data` (цілочисельні ключі `sensors` під час серіалізації в JSON автоматично стають рядками). Споживається потенційними зовнішніми клієнтами, яких у знімку репозиторію немає.


* **Записи в SQLite (побічний ефект через `AirQualityRepository`)** — `save_hourly(...)`, `update_daily_summary(timestamp_hour.date())` та `save_run(...)` зі статусом `"SUCCESS"` або `"FAILED"`. При цьому `summary_stats` у БД **не** записується — лише потрапляє в лог і в ключ `"summary"` результату `run()`.


* **`app/config.py`** — віддає типізовані константи всім 4 підпакетам (`parsers`, `normalizers`, `analytics`, `bd_work`) та `app/app.py` (повна матриця нижче в розділі 4).


* **`setup_logging(...) -> None`** — налаштовує кореневий `logging.getLogger()` через `StreamHandler` із `PrettyColorFormatter`; викликається лише в блоці `if __name__ == "__main__":` у `app/app.py` та в `tests/test_logging_config.py`.



### На що вплине зміна типів або ключів

* **Додавання/перейменування коду в `TARGET_POLLUTANTS` (`config.py`)** — автоматично підхопиться в `SensorParser`, `IndexParser`, `CsvBuilder`, циклі графіків `AirQualityAnalyzer` і циклі `pollutant_avgs` у `BackEnd.run()`, **але не потрапить у SQLite**, доки вручну не оновити іменовані аргументи `pm10_avg`…`so2_avg` у `app/app.py`, колонки в `app/bd_work/models.py` та `POLLUTANT_THRESHOLDS` / `update_daily_summary()` у `app/bd_work/repository.py`.


* **Зміна ключів `INDEX_MAP` або `INDEX_COLORS` (`config.py`)** — розсинхронізує ранжування в `DataNormalizer`, а при незбігу з назвами категорій у `IndexParser` або локальним списком `labels` у `AirQualityPlotter.plot_daily_index_line()` графіки тихо перейдуть на резервний сірий `"#bdc3c7"`.


* **Зміна колонок `DataFrame` (`"data_hour"`, `"index_rank"`) або формату дати в `data_hour`** — зламає `datetime.fromisoformat(...)`, розрахунок `avg_index` і `timestamp_hour` у `BackEnd.run()`.


* **Зміна ключів у поверненому словнику `BackEnd.run()` або `self.timings`** — зламає перевірки в `tests/test_app.py` та будь-які зовнішні скрипти/вебмаршрути, які на них покладатимуться.


* **Зміна `DB_URL` або `DB_PATH` (`config.py`)** — перемкне `AirQualityRepository` і `get_engine()` на інший файл чи СУБД (увага: `save_hourly()` і `update_daily_summary()` у `repository.py` використовують SQLite-специфічний `sqlalchemy.dialects.sqlite.insert`, тому заміна на інший діалект без рефакторингу репозиторію впаде).


* **Зміна поведінки `PrettyColorFormatter.format()` щодо `record.args`** — зламає контракт відновлення `orig_levelname` / `orig_args`, який явно тестується в `tests/test_logging_config.py`.



---

## 4. Детальний розбір файлів

### `app/__init__.py`

Порожній файл-маркер пакета Python. Не містить реекспортів, змінних чи побічних ефектів під час імпорту, тому всі споживачі імпортують сутності явно з підмодулів (`from app.app import BackEnd`, `from app.config import ...`, `from app.logging_config import setup_logging`), а `tests/test_config.py` звертається через `from app import config`.

**Чому порожній:** відсутність коду в `__init__.py` запобігає небажаним побічним ефектам (наприклад, налаштуванню логування чи створенню SQLite-рушія), коли хтось імпортує лише легкий модуль `app.config` або `app.normalizers.data_normalizer`.

---

### `app/app.py`

**Роль:** головний оркестратор конвеєра (`BackEnd`) та CLI-точка входу (`__main__`).

| Назва | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `BackEnd.__init__` | `data_dir: str | Path = DATA_DIR` | `None` | Створює `GiosParser`, `DataNormalizer`, `AirQualityAnalyzer(self.data_dir)` і `AirQualityRepository()` (ініціалізує SQLite-схему одразу при створенні екземпляра)

 |
| `BackEnd.save_json` | `data: dict` | `None` | Створює директорію `data_dir`, пише у `.data.json.tmp` і атомарно замінює `data.json`; при помилці видаляє тимчасовий файл і прокидає виняток далі

 |
| `BackEnd._timed` | `stage: str, func, *args, **kwargs` | Результат `func(...)` | Записує тривалість у секундах (округлену до 4 знаків) у `self.timings[stage]`

 |
| `BackEnd.run` | — | `dict` (`successful`, `stations_count`, `timings`, `summary`) | Запускає весь конвеєр, пише `data.json`, `data.csv`, PNG-графіки, оновлює 3 таблиці БД і логує результат; при збої пробує записати `status="FAILED"` і **прокидає початковий виняток**

 |

**Як працює під капотом (`BackEnd.run()`):**

1. Скидає `self.timings` до 7 ключів зі значенням `0.0`, фіксує `started_at = datetime.now(WARSAW_TZ)` і `total_start = perf_counter()`.


2. Послідовно виконує `parser.fetch_all()`, підмішує `parser.timings` (`stations_time`, `sensors_time`) у `self.timings`, запускає `normalizer.clean(data)` та підраховує `stations_count` і `sensors_loaded` (бере `"sensors_count"`, якщо поле є, інакше довжину словника `"sensors"`).


3. Атомарно зберігає `clean_data` у `data.json` через тимчасовий файл `.data.json.tmp` → `replace()` і викликає `analyzer.analyze(clean_data)`, який одразу пише `data.csv` та генерує кругову діаграму й до 5 регіональних графіків.


4. Бере `df = self.analyzer.data` і готує агрегати для SQLite:
* `timestamp_hour` — за замовчуванням `started_at`; якщо в `df["data_hour"]` є непорожні значення, парсить `str(valid_hours.max()).strip()` через `datetime.fromisoformat(...)`, приводить naive-дату до `WARSAW_TZ` (або конвертує aware у `WARSAW_TZ`), при `ValueError` відкочується на `started_at` і завжди обрізає до початку години (`minute=0, second=0, microsecond=0`);
* `avg_index` — незважене середнє по `df["index_rank"].dropna()`, округлене до 2 знаків (або `None`);
* `pollutant_avgs` — словник незважених середніх по кожному коду з `TARGET_POLLUTANTS` (або `None`).




5. Виконує блок БД (заміряється в `db_time`): `save_hourly(...)` → `update_daily_summary(timestamp_hour.date())` → `get_hourly_history(hours=24)`.


6. Будує сьомий графік `analyzer.plotter.plot_daily_index_line(hourly_rows, target_date=timestamp_hour.date())` (заміряється в `charts_sec`).


7. Рахує `total_time`, зберігає рядок запуску через `repository.save_run(..., status="SUCCESS")` і друкує `self.timings` та `summary_stats` через `pformat(...)`.


8. У `except Exception as exc:` логує трейсбек, оновлює `total_time`, намагається записати `status="FAILED"` у **вкладеному `try...except`** і виконує голий `raise`.



**Чому використано певні конструкції:**

* **Патерн `.data.json.tmp` → `tmp_file.replace(self.data_file)`:** захищає зовнішніх читачів від напівзаписаного або битого JSON при збої посеред запису чи одночасному читанні.


* **Вкладений `try...except` навколо аварійного `save_run()`:** якщо причина падіння — сама база даних (брудний стан, блокування SQLite, права доступу), вторинна помилка не перекриє справжній виняток `exc`.


* **`setup_logging()` усередині `if __name__ == "__main__":`:** гарантує, що імпорт `BackEnd` із майбутнього вебсервера чи `pytest` не перехопить і не переналаштує кореневе логування застосунку.


* **Явне `"...\n%s", pformat(...)` замість передачі сирого `dict` у `logger.info`:** прибирає залежність від особливої поведінки `PrettyColorFormatter`, тож словники коректно потрапляють і в стандартні хендлери (`FileHandler`, `pytest caplog`), хоча через наявність `"%"` вимикається блакитне ANSI-підсвічування `CYAN`.


* **`perf_counter()` замість `time.time()`:** монотонний годинник високої точності, нечутливий до переведення системного часу чи NTP-корекцій.



---

### `app/config.py`

**Роль:** єдине джерело статичної конфігурації проєкту (без класів і функцій, лише модульні константи).

| Група / константа | Значення / тип | Де імпортується в `app/` |
| --- | --- | --- |
| `BASE_DIR` | `Path(__file__).resolve().parent` | Лише всередині `config.py`

 |
| `DATA_DIR` | `BASE_DIR / "data"` (`Path`) | `app/app.py`, `analytics/analyzer.py`, `analytics/csv_creator.py`

 |
| `FIGURE_DIR` | `DATA_DIR / "figure"` (`Path`) | `analytics/aq_plotter.py`

 |
| `JSON_DATA_PATH`, `CSV_DATA_PATH` | `DATA_DIR / "data.json"`, `DATA_DIR / "data.csv"` | **Не імпортуються** в `app/` (перевіряються лише в `tests/test_config.py`)

 |
| `DB_PATH`, `DB_URL` | `BASE_DIR / "bd_work" / "air_quality.db"`, `f"sqlite:///{DB_PATH}"` | `bd_work/models.py`

 |
| `GIOS_BASE_URL` | `"[https://api.gios.gov.pl/pjp-api/v1/rest](https://api.gios.gov.pl/pjp-api/v1/rest)"` | `parsers/api_parsers.py`

 |
| `WARSAW_TZ` | `ZoneInfo("Europe/Warsaw")` | `app/app.py`, `analytics/aq_plotter.py`, `bd_work/repository.py`, `normalizers/data_normalizer.py`

 |
| `TARGET_POLLUTANTS` | `("PM10", "PM2.5", "O3", "NO2", "SO2")` | `app/app.py`, `analytics/analyzer.py`, `analytics/csv_creator.py`, `parsers/api_parsers.py`

 |
| `INDEX_MAP` | `dict[str, int]` (6 категорій: `1`…`6`) | `normalizers/data_normalizer.py`

 |
| `INDEX_COLORS` | `dict[str, str]` (6 hex-кольорів + `"Brak indeksu": "#95a5a6"`) | `analytics/aq_plotter.py`

 |
| `MAX_DATA_AGE_HOURS`, `MAX_INDEX_AGE_HOURS` | `3`, `4` (`int`) | `normalizers/data_normalizer.py`

 |
| `MAX_REQUEST_RETRIES`, `RETRY_BASE_DELAY`, `RETRY_MAX_DELAY` | `3`, `0.5`, `8.0` | `parsers/api_parsers.py`

 |
| `REQUEST_TIMEOUT`, `STATIONS_PAGE_SIZE`, `SENSORS_PAGE_SIZE` | `8`, `500`, `500` | `parsers/api_parsers.py`

 |
| `MAX_CONCURRENT_REQUESTS` | `25` (`int`) | `parsers/gios_parser.py`

 |
| `POLAND_LAT_BOUNDS`, `POLAND_LON_BOUNDS` | `(49.0, 55.0)`, `(14.0, 24.5)` | `normalizers/data_normalizer.py`

 |

**Чому використано певні конструкції:**

* **`Path(__file__).resolve().parent`:** абсолютні шляхи не залежать від поточної робочої директорії (`cwd`), з якої викликається `python -m app.app` або `pytest`.


* **`tuple` замість `list` для `TARGET_POLLUTANTS` та географічних меж:** захищає константи від випадкової мутації на етапі виконання.


* **`ZoneInfo("Europe/Warsaw")`:** стандартний IANA-об'єкт замість фіксованого зсуву `+01:00`, тому автоматично враховує перехід Польщі на літній/зимовий час.



---

### `app/logging_config.py`

**Роль:** форматування консольних логів із ANSI-підсвічуванням рівнів та акуратним багаторядковим виводом `dict`/`list`.

| Назва | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `PrettyColorFormatter.format` | `record: logging.LogRecord` | `str` | Тимчасово підміняє `record.levelname` і `record.args`, але гарантовано відновлює їх у `finally`

 |
| `setup_logging` | `level: int = logging.INFO, force: bool = False` | `None` | Викликає `logging.basicConfig(...)` із `StreamHandler` (виводить у `stderr`) і форматом часу `%H:%M:%S`

 |

**Як працює під капотом (`PrettyColorFormatter.format()`):**

1. Вибирає колір за `record.levelno` (`DEBUG` — сірий, `INFO` — зелений, `WARNING` — жовтий, `ERROR`/`CRITICAL` — червоний).


2. Перевіряє умову `isinstance(record.msg, str) and "%" not in record.msg`. Якщо повідомлення не містить `%`-плейсхолдерів, перехоплює payload в `extra_data` у двох випадках: `isinstance(record.args, dict)` або 1-елементний кортеж із `dict`/`list`.


3. Очищає `record.args = ()`, щоб базовий `logging.Formatter.format()` не намагався підставити `extra_data` у текст, формує базовий рядок у `try...finally` (відновлюючи оригінальні атрибути `record`).


4. Якщо `extra_data is not None`, дописує `\n` і виводить `pformat(extra_data, indent=2, sort_dicts=False)` блакитним кольором `CYAN`.



**Чому використано певні конструкції:**

* **Подвійна перевірка `dict` і `(dict, list)` у `record.args`:** конструктор `logging.LogRecord` у Python автоматично розпаковує непорожній `dict` з 1-елементного кортежу прямо в `record.args`, але залишає **порожній** `{}` або `list` усередині кортежу — обидві гілки потрібні, щоб однаково перехоплювати всі структури.


* **`try...finally` із відновленням `record.levelname` і `record.args`:** запобігає «бруду» (ANSI-кодам або стертим аргументам), якщо той самий `LogRecord` далі читає інший хендлер або тест.


* **`sort_dicts=False` у `pformat()`:** зберігає логічний порядок ключів (наприклад, хронологічний або порядок етапів у `self.timings`), а не переставляє їх за алфавітом.


* **`force: bool = False` за замовчуванням:** безпечна поведінка при інтеграції в середовища, де логування вже налаштоване (тести, вебфреймворк), із можливістю примусового переналаштування через `force=True`.



---

## 5. Залежності, конфігурація та крайові випадки

### Залежності та конфігурація середовища

* **Прямі імпорти кореневих файлів:** `app/__init__.py`, `app/config.py` і `app/logging_config.py` використовують виключно стандартну бібліотеку Python (`datetime`, `json`, `logging`, `pathlib`, `pprint`, `time`, `zoneinfo`). `app/app.py` транзитивно тягне всі залежності з `pyproject.toml` під вимогою `requires-python = ">=3.14"`: `aiohttp>=3.14.5`, `matplotlib>=3.11.2`, `pandas>=3.1.2`, `sqlalchemy>=2.1.10`.


* **Змінні середовища (`.env`):** у `app/config.py` та решті файлів не використовуються — усі шляхи, ліміти й URL жорстко задані в коді.


* **Нюанс із `tzdata`:** пакет `tzdata` відсутній у `pyproject.toml`, тому в середовищах без системної бази часових поясів IANA (зокрема на частині Windows-конфігурацій) `ZoneInfo("Europe/Warsaw")` в `app/config.py` викличе помилку при імпорті.


* **Нецентралізовані значення:** попри наявність `app/config.py`, пороги `POLLUTANT_THRESHOLDS` живуть окремо в `app/bd_work/repository.py`, а літерал `"Brak indeksu"` повторюється в кількох модулях (`config.py`, `api_parsers.py`, `station_data.py`, `data_normalizer.py`).



### Обробка помилок, таймінги та реальні крайові випадки

* **Мережеві таймаути, ретраї та свіжість даних:** у кореневих файлах їх немає — `REQUEST_TIMEOUT`, `MAX_REQUEST_RETRIES`, `RETRY_BASE_DELAY`, `RETRY_MAX_DELAY` реалізовані в `app/parsers/api_parsers.py`, а перевірки `MAX_DATA_AGE_HOURS` і `MAX_INDEX_AGE_HOURS` — у `app/normalizers/data_normalizer.py`.


* **Фіксоване ім'я тимчасового файлу в `save_json()`:** `.data.json.tmp` не містить PID/UUID, тому два паралельних запуски `BackEnd.run()` у ту саму `data_dir` можуть перезаписати або видалити тимчасовий файл одне одного.


* **Зашита прив'язка залежностей у `BackEnd.__init__()`:** немає параметрів для ін'єкції моків або окремого `db_url`/`engine`, тому навіть при передачі тимчасового `data_dir=tmp_path` створюється реальний `AirQualityRepository()` на `app/bd_work/air_quality.db` (у `tests/test_app.py` доводиться підміняти `app.app.AirQualityRepository` через `patch`).


* **Особливості підрахунку метрик у `BackEnd.run()`:**
* `db_time` не включає час фінального `save_run()`, оскільки сам `save_run()` приймає `db_sec` як аргумент;
* `charts_sec` вимірює лише побудову `daily_index_trend.png`, тоді як інші 6 графіків рахуються всередині `analyze_time`;
* `valid_hours.max()` порівнює `data_hour` як рядки ще до `datetime.fromisoformat(...)` (коректно працює лише для сортованого формату `"YYYY-MM-DD HH:MM:SS"`);
* `stations_count` передається в `save_hourly()` як загальна кількість очищених станцій, навіть якщо частина з них не має `index_rank` або показника конкретної речовини.




* **ANSI-коди в `PrettyColorFormatter`:** перевірка `isatty()` відсутня, тому при перенаправленні stdout/stderr у файл у лог потраплять сирі escape-послідовності `\033[...m`. Також при прямому виклику `logger.info("Stats:", some_dict)` без `%` у форматі стандартні хендлери (без `PrettyColorFormatter`) мовчки проігнорують непорожній словник або впадуть із `TypeError` на порожньому `{}` чи `list`.


* **Розбіжності з `README.md`:** у `README.md` вказано, що `BackEnd` записує в БД `clean_time`, `json_time`, `analyze_time` і підсумкову статистику (`summary_stats`) через `ParsingLog`/`AirQualitySummary`, та згадано «6 графіків». У поточному коді в `pipeline_runs` зберігаються лише `duration_sec`, `parse_sec`, `db_sec`, `charts_sec`, `summary_stats` лише логується, а генерується до **7** PNG-файлів.


* **Обмеження способу запуску:** через пакетні імпорти (`from app.config import ...`) команда `python app/app.py` не працює — запускати потрібно з кореня репозиторію як модуль: `uv run python -m app.app`.



---

## 6. Приклад використання

Мінімальний запуск конвеєра з кореня репозиторію (`uv run python ...`):

```python
import logging
from pathlib import Path

from app.app import BackEnd
from app.config import DATA_DIR, TARGET_POLLUTANTS
from app.logging_config import setup_logging

setup_logging(level=logging.INFO)
backend = BackEnd(data_dir=Path(DATA_DIR))
result = backend.run()

print("Успіх:", result["successful"], "| станцій:", result["stations_count"])
print("Час (с):", result["timings"]["total_time"], "| речовини:", TARGET_POLLUTANTS)

```



Увага: цей фрагмент виконує реальні HTTP-запити до API GIOŚ і записує результати в `app/data/` та `app/bd_work/air_quality.db`.

---

## 7. Як розширювати

1. **Перевести конфігурацію на змінні середовища (`.env` / CI):** додайте читання через `os.getenv(...)` у `app/config.py` зі збереженням поточних значень як дефолтів (наприклад, для `DB_URL`, `DATA_DIR`, `MAX_CONCURRENT_REQUESTS`) — решта модулів уже тягнуть ці константи напряму й не потребуватимуть правок.


2. **Підтримати ін'єкцію залежностей у `BackEnd.__init__()`:** додайте опціональні аргументи `parser`, `normalizer`, `analyzer`, `repository` (зі створенням стандартних екземплярів при `None`) — це спростить ізоляцію тестів без `unittest.mock.patch` і дозволить безпечно підключати тестову БД у пам'яті.


3. **Централізувати решту констант і прибрати мертвий код:** або почніть використовувати `JSON_DATA_PATH` і `CSV_DATA_PATH` у `app/app.py` та `app/analytics/csv_creator.py`, або видаліть їх, щоб не плутати, а `POLLUTANT_THRESHOLDS` із `repository.py` та `"Brak indeksu"` винесіть у `app/config.py`.


4. **Додати унікальні імена тимчасових файлів та `isatty()`-захист у логері:** у `BackEnd.save_json()` додайте суфікс `os.getpid()`/`uuid4().hex` до `.data.json.tmp` для безпечних паралельних запусків, а в `PrettyColorFormatter` за потреби вимикайте ANSI-коди, коли `sys.stderr.isatty()` повертає `False`.