# `app/bd_work`

## 1. Призначення (TL;DR)

Пакет `app/bd_work` — це шар персистентності проєкту на базі SQLAlchemy 2.x і SQLite (режим WAL). Він відповідає за ініціалізацію та схему БД (`pipeline_runs`, `hourly_index_history`, `daily_summaries`), ідемпотентний запис погодинних зрізів і добових агрегатів, логування запусків пайплайна та віддачу від'єднаних (`expunged`) ORM-об'єктів для графіків і потенційного зовнішнього споживача.

> **Розбіжність у документації репозиторію:** у `README.md` досі описана стара двотаблична схема (`ParsingLog`, `AirQualitySummary` зі зв'язком `ForeignKey`), тоді як актуальний код працює з трьома незалежними таблицями без зовнішніх ключів.
> 
> 

## 2. Структура папки

```text
app/bd_work/
├── __init__.py      # Порожній файл пакета
├── models.py        # ORM-моделі (Base, PipelineRun, HourlyIndexHistory, DailySummary), get_engine() та init_db()
└── repository.py    # AirQualityRepository, helper-функції часових поясів, агрегації та вибору dominant_pollutant

```

Файл `air_quality.db`, який згадується в `README.md` і формується через `DB_PATH` у `app/config.py`, створюється під час виконання і відсутній у знімку коду.

## 3. Взаємодія з іншим кодом (Data Flow & Вплив змін)

```mermaid
flowchart LR
    CFG["app/config.py<br/>DB_PATH, DB_URL<br/>WARSAW_TZ"]
    APP["app/app.py<br/>BackEnd.run()"]

    subgraph BD["app/bd_work"]
        REPO["repository.py<br/>AirQualityRepository<br/>ensure_warsaw_tz<br/>compute_dominant_pollutant"]
        MOD["models.py<br/>get_engine / init_db<br/>ORM-моделі"]
        DB[("SQLite WAL<br/>pipeline_runs<br/>hourly_index_history<br/>daily_summaries")]
    end

    PLOT["aq_plotter.py<br/>plot_daily_index_line"]
    EXT["Зовнішній шар<br/>(немає в репо)"]

    CFG -->|"конфіг"| MOD
    CFG -->|"WARSAW_TZ"| REPO
    APP -->|"метрики"| REPO
    REPO -->|"ORM/init"| MOD
    MOD -->|"DDL/WAL"| DB
    REPO -->|"UPSERT/SELECT"| DB
    REPO -->|"hourly_rows"| APP
    APP -->|"hourly_rows"| PLOT
    REPO -.->|"ensure_warsaw_tz"| PLOT
    REPO -.->|"summary/logs"| EXT

```

### Що приймає

* **`app/config.py`:** константи `DB_PATH: Path`, `DB_URL: str` (в `models.py`) і `WARSAW_TZ: ZoneInfo` (в `repository.py`).
* **`app/app.py` (`BackEnd.run()`):**
* для `save_hourly(...)` — агреговані з `self.analyzer.data` (`pandas.DataFrame`) скаляри `timestamp_hour: datetime`, `avg_index: float | None`, `stations_count: int`, `pm10_avg`, `pm25_avg`, `o3_avg`, `no2_avg`, `so2_avg` (`float | None`);
* для `update_daily_summary(...)` — `timestamp_hour.date()` (`datetime.date`);
* для `get_hourly_history(hours=24)` — цілочисельний ліміт рядків `hours: int`;
* для `save_run(...)` — іменовані аргументи `started_at: datetime`, `duration_sec`, `parse_sec`, `db_sec`, `charts_sec` (`float`), `stations_total`, `sensors_loaded` (`int`), `status: str` (`"SUCCESS"` або `"FAILED"`), `error_message: str | None`.


* **`app/analytics/aq_plotter.py`:** передає сирий `row.timestamp_hour: datetime` у `ensure_warsaw_tz(dt)`.
* **Тести (`tests/bd_work/`):** можуть напряму передавати `engine` (наприклад, `sqlite:///:memory:` або файл у `tmp_path`) у `AirQualityRepository(engine=...)` та `init_db(engine)`.



Примітка: `BackEnd.run()` **не** записує у БД словник `summary_stats` із `AirQualityAnalyzer.analyze()` — той лише логується і повертається з `run()`. У БД ідуть середні, перераховані напряму з `self.analyzer.data`.

### Що повертає і хто це споживає далі

* **`save_run(...) -> PipelineRun`:** від'єднаний (`expunged`) екземпляр `PipelineRun` із заповненим `id` та полями `started_at`, `duration_sec`, `parse_sec`, `db_sec`, `charts_sec`, `stations_total`, `sensors_loaded`, `status`, `error_message`. Поточний `BackEnd.run()` результат виклику не використовує (він перевіряється тестами).
* **`save_hourly(...) -> None` та `update_daily_summary(...) -> None`:** виконують запис як побічний ефект у SQLite.
* **`get_hourly_history(hours=24) -> list[HourlyIndexHistory]`:** список від'єднаних об'єктів, відсортованих за зростанням `timestamp_hour` (у `WARSAW_TZ`), із полями `timestamp_hour`, `avg_index`, `stations_count`, `pm10_avg`, `pm25_avg`, `o3_avg`, `no2_avg`, `so2_avg`. Споживає `BackEnd.run()` і транзитивно передає в `AirQualityPlotter.plot_daily_index_line()`.
* **`get_latest_summary() -> DailySummary | None`:** найновіший запис за `DailySummary.date` (поля `date`, `avg_index`, `min_index`, `max_index`, `pm10_avg`, `pm25_avg`, `o3_avg`, `no2_avg`, `so2_avg`, `dominant_pollutant`, `samples_count`) або `None`. У `app/` викликів немає — наразі використовується лише в `tests/bd_work/test_repository.py`; ймовірний вебшар у наданому репозиторії відсутній.
* **`get_recent_logs(limit=10) -> list[PipelineRun]`:** список від'єднаних `PipelineRun`, відсортованих за спаданням `id`, із нормалізованим `started_at` у `WARSAW_TZ`. Аналогічно, у `app/` не викликається і покривається лише тестами.
* **`ensure_warsaw_tz(dt) -> datetime`:** timezone-aware `datetime` у `Europe/Warsaw`; споживається `app/analytics/aq_plotter.py` і внутрішньо `repository.py`.
* **`compute_dominant_pollutant(avgs) -> str | None`:** код домінантного забруднювача (`"PM10"`, `"PM2.5"`, `"O3"`, `"NO2"`, `"SO2"`) або `None`; викликається в `update_daily_summary()` та тестується напряму.



### На що вплине зміна типів або ключів

* **Перейменування `HourlyIndexHistory.timestamp_hour` або `avg_index`:** зламає `AirQualityPlotter.plot_daily_index_line()` (`row.timestamp_hour`, `row.avg_index`), `repository.py` та тести `test_aq_plotter.py`, `test_models.py`, `test_repository.py`.
* **Зміна сигнатур `save_hourly`, `update_daily_summary`, `get_hourly_history`, `save_run`:** зламає `BackEnd.run()` в `app/app.py` і мок-асерти у `tests/test_app.py`.
* **Перейменування ключів у `POLLUTANT_THRESHOLDS` (`"PM10"`, `"PM2.5"`, `"O3"`, `"NO2"`, `"SO2"`):** мовчки виключить відповідний забруднювач із вибору `dominant_pollutant`, бо словник, який передає `update_daily_summary()`, захардкоджено з тими самими ключами.
* **Перейменування або видалення таблиць / колонок у `models.py`:** `init_db()` **не** оновлює існуючі таблиці автоматично — на вже створеній БД з'явиться `logger.warning(...)` про відсутні колонки, а SQL-запити репозиторію впадуть із помилкою схеми.
* **Зміна `get_engine()` (наприклад, відмова від `timeout=15` або WAL):** зламає `test_get_engine_enables_wal_and_busy_timeout_for_file_sqlite` у `tests/bd_work/test_models.py`.



## 4. Детальний розбір файлів

### `app/bd_work/__init__.py`

Порожній маркер пакета Python.

### `app/bd_work/models.py`

**Роль:** описує декларативну схему SQLAlchemy 2.x для трьох таблиць, конфігурує SQLite engine (WAL і timeout) та виконує безпечну ініціалізацію таблиць.

| Назва | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `Base` | — | `DeclarativeBase` | Спільний реєстр `metadata` для всіх моделей |
| `PipelineRun` | Колонки ORM (`started_at`, `status`, таймінги, лічильники, `error_message`) | Таблиця `pipeline_runs` | `id` PK autoincrement; `status` — `String(10)`, `nullable=False` |
| `HourlyIndexHistory` | Колонки ORM (`timestamp_hour`, `avg_index`, `stations_count`, 5 середніх) | Таблиця `hourly_index_history` | `timestamp_hour` — природний PK (`DateTime(timezone=True)`) |
| `DailySummary` | Колонки ORM (`date`, `avg/min/max_index`, 5 середніх, `dominant_pollutant`, `samples_count`) | Таблиця `daily_summaries` | `date` — природний PK (`Date`); `dominant_pollutant` — `String(20)` |
| `get_engine(db_url)` | `db_url: str = DEFAULT_DB_URL` | SQLAlchemy `Engine` | Для SQLite задає `timeout=15` і реєструє слухач `connect` із `PRAGMA journal_mode=WAL;` |
| `init_db(engine)` | `engine = None` | `None` | Видаляє лише таблиці з `LEGACY_TABLES`, створює відсутні, логує `WARNING` про нестачу колонок |

*(Константи модуля: `DEFAULT_DB_PATH`, `DEFAULT_DB_URL`, `LEGACY_TABLES = {"parsing_logs", "air_quality_summaries"}`.)*

**Як працює під капотом:**

1. **`get_engine()`:** перевіряє `db_url.startswith("sqlite")`. Для SQLite передає `connect_args={"timeout": 15}` (це дає `busy_timeout = 15000` мс у драйвері `sqlite3`, без окремого `PRAGMA busy_timeout`) і через `@event.listens_for(engine, "connect")` виконує `PRAGMA journal_mode=WAL;` із гарантованим `cursor.close()` у `finally`.
2. **`init_db()`:** через `sqlalchemy.inspect` читає всі не-`sqlite_*` таблиці (щоб не чіпати службові на кшталт `sqlite_sequence`). Перетин `existing & LEGACY_TABLES` дропається запитом `DROP TABLE IF EXISTS "{table}"` у транзакції `target_engine.begin()`.
3. Далі виконується `Base.metadata.create_all(target_engine)` — створюються лише ті таблиці, яких іще немає.
4. Повторний `inspect` порівнює `expected_cols - existing_cols` для кожної таблиці в `Base.metadata.tables`. Якщо якихось колонок бракує — пише `logger.warning(...)` із вимогою виконати міграцію вручну. Сторонні таблиці (наприклад, майбутні таблиці вебшару) та зайві колонки не видаляються й не модифікуються.



**Чому використано певні конструкції:**

* **Білий список `LEGACY_TABLES` замість авто-дропу при будь-якій різниці схеми:** дозволяє безболісно перейти зі старої двотабличної версії, але не зітре накопичену історію чи таблиці сусідніх модулів при еволюції схеми.
* **WAL + `timeout=15` на `connect`:** у SQLite кожне нове з'єднання наслідує WAL файлу, але `event.listens_for` гарантує його увімкнення одразу при підключенні, щоб майбутні читачі не блокували писача й навпаки (`database is locked`).
* **Природні ключі (`timestamp_hour`, `date`) замість сурогатних `id`:** напряму забезпечують унікальність погодинного слоту та дня на рівні БД і спрощують UPSERT (`on_conflict_do_update`).



### `app/bd_work/repository.py`

**Роль:** інкапсулює всі SQL-операції, транзакції, політику зберігання (`keep_hours`), нормалізацію часового поясу `Europe/Warsaw` і розрахунок домінантного забруднювача.

| Назва | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `ensure_warsaw_tz(dt)` | `dt: datetime` | `datetime` у `WARSAW_TZ` | Наївний `datetime` трактується як локальний варшавський час |
| `_round_to_warsaw_hour(dt)` | `dt: datetime` | `datetime` у `WARSAW_TZ` (`:00:00`) | Обрізає хвилини, секунди, мікросекунди |
| `_mean_non_null(values)` | `list[float | None]` | `float | None` | Відкидає `None`, зберігає `0.0`, округлює до 2 знаків |
| `compute_dominant_pollutant(avgs)` | `dict[str, float | None]` | `str | None` | Ділить на `POLLUTANT_THRESHOLDS`; при нічиїй перемагає перший ключ |
| `AirQualityRepository.__init__` | `db_url: str = DEFAULT_DB_URL, engine = None` | — | Викликає `get_engine()` (якщо `engine` не передано) та `init_db()` |
| `save_run(...)` | keyword-only: `started_at`, `duration_sec`, `parse_sec`, `db_sec`, `charts_sec`, `stations_total`, `sensors_loaded`, `status="SUCCESS"`, `error_message=None` | `PipelineRun` (detached) | `INSERT` у `pipeline_runs`; `started_at` переводиться в `WARSAW_TZ` |
| `save_hourly(...)` | `timestamp_hour`, `avg_index`, `stations_count=0`, `pm10_avg..so2_avg=None`, `keep_hours=48` | `None` | UPSERT за `timestamp_hour` + `DELETE` рядків `< rounded_hour - keep_hours` |
| `update_daily_summary(target_date)` | `target_date: date` | `None` | Читає всі `hourly_index_history`, фільтрує за датою в Python, UPSERT у `daily_summaries` |
| `get_hourly_history(hours=24)` | `hours: int = 24` | `list[HourlyIndexHistory]` | Бере `hours` останніх рядків, expunge, повертає за зростанням часу |
| `get_latest_summary()` | — | `DailySummary | None` | Останній рядок за `desc(DailySummary.date)`, expunged |
| `get_recent_logs(limit=10)` | `limit: int = 10` | `list[PipelineRun]` | Новіші першими (`desc(id)`), expunged, `started_at` у `WARSAW_TZ` |

*(Константа модуля: `POLLUTANT_THRESHOLDS = {"PM10": 20.0, "PM2.5": 13.0, "O3": 70.0, "NO2": 40.0, "SO2": 50.0}` — верхня межа діапазону GIOŚ `"Bardzo dobry"`, мкг/м³.)*

**Як працює під капотом:**

1. **`save_hourly()`:** округлює `timestamp_hour` вниз до початку години у `WARSAW_TZ` і рахує `cutoff = rounded_hour - timedelta(hours=keep_hours)`. У одній транзакції (`with Session(self.engine) as session, session.begin():`) виконує `sqlite_insert(HourlyIndexHistory).on_conflict_do_update(...)` по первинному ключу `timestamp_hour` (перезаписуючи всі 7 не-PK полів), а потім видаляє записи, де `timestamp_hour < cutoff`.
2. **`update_daily_summary(target_date)`:** завантажує **всю** таблицю `hourly_index_history` через `select(HourlyIndexHistory)` і фільтрує записи в Python за `ensure_warsaw_tz(row.timestamp_hour).date() == target_date`. Якщо рядків за дату немає — мовчки виходить (порожній рядок у `daily_summaries` не створюється).
3. Із відфільтрованих годин обчислює `avg_index`, `min_index`, `max_index` (лише по не-`None` `avg_index`), середні для 5 забруднювачів через `_mean_non_null()` (нульові заміри враховуються), `dominant_pollutant` через `compute_dominant_pollutant()` і `samples_count = len(day_rows)`. Результат записує UPSERT-ом за `DailySummary.date`.
4. **Чому `POLLUTANT_THRESHOLDS` нормує середні:** фоновий озон (`O3`) часто дає більші абсолютні значення у мкг/м³, ніж дрібнодисперсний пил `PM2.5` чи `PM10`. Ділення `avg / threshold` не дає `O3` хибно домінувати в чисті дні.
5. **Від'єднання об'єктів (`expunge` / `expunge_all`):** усі read-методи і `save_run()` від'єднують ORM-сутності перед закриттям контекст-менеджера `Session`, щоб звернення до полів за межами сесії не викликали `DetachedInstanceError`.



**Чому використано певні конструкції:**

* **`with Session(self.engine) as session, session.begin():`:** автоматичний `COMMIT` при успішному виході й `ROLLBACK` при винятку — без дублювання `try / except / rollback`.
* **`sqlalchemy.dialects.sqlite.insert(...).on_conflict_do_update(...)`:** справжній атомарний SQLite UPSERT замість небезпечного `DELETE + INSERT` (захищає від дублікатів і стану гонитви при повторних запусках у межах тієї ж години).
* **Keyword-only аргументи (`*`) у `save_run()`:** 9 числових/статусних параметрів легко переплутати позиційно, тому виклик вимагає явних імен.
* **`ensure_warsaw_tz()` при читанні:** SQLite фізично не зберігає часовий пояс, повертаючи наївний `datetime`; обгортка відновлює `ZoneInfo("Europe/Warsaw")` перед порівняннями та побудовою графіків.



## 5. Залежності, конфігурація та крайові випадки

### Залежності та конфігурація

* **Зовнішні залежності (`pyproject.toml`):** Python `>=3.14`, `sqlalchemy>=2.1.10`. Усе інше — стандартна бібліотека (`datetime`, `logging`, `typing`).
* **З `app/config.py`:** `DB_PATH` (`BASE_DIR / "bd_work" / "air_quality.db"`), `DB_URL` (`f"sqlite:///{DB_PATH}"`), `WARSAW_TZ` (`ZoneInfo("Europe/Warsaw")`).
* **`.env` і змінні середовища:** у поточному коді **не використовуються** — `DB_PATH` і `DB_URL` жорстко зібрані в `app/config.py`, а `POLLUTANT_THRESHOLDS` продубльовано локально в `repository.py` (замість прив'язки до `TARGET_POLLUTANTS` із `config.py`).



### Обробка помилок, таймаути та крайові випадки

* **Блокування SQLite:** `connect_args={"timeout": 15}` (15 с / `15000` мс `busy_timeout`) + `PRAGMA journal_mode=WAL;`. У `AirQualityRepository` немає ретраїв або власних `try/except` — при критичному збої БД виняток SQLAlchemy прокидається вгору. У `BackEnd.run()` виклик `save_run(..., status="FAILED")` у блоці `except` додатково обгорнутий у `try/except Exception`, щоб збій БД не замаскував первинну помилку пайплайна.
* **Різниця в `tzinfo` після `save_run()` vs `get_recent_logs()`:** `get_recent_logs()` повторно викликає `ensure_warsaw_tz(row.started_at)`, а `save_run()` робить `session.refresh(run)` і повертає `run` без повторного `ensure_warsaw_tz`. На SQLite `started_at` у поверненому з `save_run()` об'єкті може виявитися наївним.
* **Межа зберігання `keep_hours=48`:** умова `timestamp_hour < cutoff` (строге `<`) залишає включно і `rounded_hour - 48h`, і `rounded_hour` — тобто до **49** погодинних рядків.
* **`get_hourly_history(hours=24)` обмежує кількість рядків, а не інтервал часу:** якщо пайплайн не запускався кілька годин, запит `.limit(hours)` поверне старіші доступні записи (аж до межі `keep_hours`).
* **`samples_count` у `daily_summaries`:** дорівнює `len(day_rows)`, тобто враховує навіть години, де `avg_index` є `None`, хоча самі `avg_index`/`min_index`/`max_index` рахуються лише по непорожніх індексах.
* **Переведення годинника (DST) восени:** оскільки SQLite відкидає offset у `DateTime(timezone=True)`, повторна година `02:00` при переході з літнього часу на зимовий зіткнеться на одному первинному ключі `timestamp_hour`, і другий запис перезапише перший.
* **Пов'язаність із діалектом SQLite та `set`-порядок у `init_db()`:** `sqlite_insert` не спрацює на PostgreSQL/MySQL; у `init_db()` таблиці з `LEGACY_TABLES` видаляються в довільному порядку `set` (безпечно поки вимкнено `PRAGMA foreign_keys`).
* **Таймінг `db_sec`:** у `BackEnd.run()` замір `db_time` охоплює `save_hourly()`, `update_daily_summary()` і `get_hourly_history()`, але **не** включає тривалість самого `save_run()`.
* **Обмеження `PipelineRun.status`:** колонка має тип `String(10)` без `CHECK`-обмеження; `"SUCCESS"` і `"FAILED"` вміщуються, довші статуси ризикують не пройти на суворих СУБД.
* **Нічия в `compute_dominant_pollutant()`:** через строге порівняння `ratio > best_ratio` при однаковому відношенні обирається перший забруднювач у порядку ключів `POLLUTANT_THRESHOLDS` (`PM10 → PM2.5 → O3 → NO2 → SO2`).



## 6. Приклад використання

Мінімальний автономний сценарій на in-memory SQLite (15 рядків, працює без зовнішнього API):

```python
from datetime import datetime
from app.bd_work.models import get_engine
from app.bd_work.repository import AirQualityRepository
from app.config import WARSAW_TZ

engine = get_engine("sqlite:///:memory:")
repo = AirQualityRepository(engine=engine)
now = datetime(2026, 12, 23, 14, 25, tzinfo=WARSAW_TZ)

repo.save_hourly(now, avg_index=2.3, stations_count=120, pm10_avg=24.0, pm25_avg=14.5, so2_avg=0.0)
repo.update_daily_summary(now.date())
repo.save_run(started_at=now, duration_sec=1.8, parse_sec=1.2, db_sec=0.1, charts_sec=0.5, stations_total=120, sensors_loaded=410)

history = repo.get_hourly_history(hours=24)
summary = repo.get_latest_summary()
print(len(history), summary.date, summary.dominant_pollutant)

```

## 7. Як розширювати

1. **Нова таблиця або колонка:** описуйте нову модель від `Base` у `models.py` — `init_db()` створить нову таблицю автоматично й не зачепить наявні. Для додавання колонок в **існуючі** таблиці не покладайтеся на `create_all()` (він лише залогує `WARNING`), а підключайте Alembic або виконуйте явний `ALTER TABLE` — і **не** додавайте робочі таблиці в `LEGACY_TABLES`.
2. **Новий забруднювач:** додайте колонку в `HourlyIndexHistory` і `DailySummary`, оновіть набір полів у `save_hourly()` та `update_daily_summary()`, внесіть поріг у `POLLUTANT_THRESHOLDS` (краще винести його в `app/config.py` поруч із `TARGET_POLLUTANTS`) і передайте значення з `BackEnd.run()`. Якщо забруднювачів побільшає — варто подумати про «довгу» таблицю `(timestamp_hour, code, avg_value)` замість окремих колонок.
3. **Перехід на PostgreSQL або іншу СУБД:** замініть `DB_URL` у `app/config.py` (або передайте його через `db_url` / env), та замініть `sqlalchemy.dialects.sqlite.insert` у `repository.py` на діалектно-специфічний upsert (наприклад, `sqlalchemy.dialects.postgresql.insert`) або `session.merge()`. Також додайте `ensure_warsaw_tz()` на виході `save_run()` та розгляньте зберігання `timestamp_hour` у UTC, щоб усунути колізію під час переходу на зимовий час.
4. **Оптимізація при збільшенні `keep_hours` і підключення вебшару:** якщо історію доведеться тримати довше 48 годин, замініть повний `select(HourlyIndexHistory)` у `update_daily_summary()` на SQL-фільтр `WHERE` за діапазоном доби. Для вебшару вже готові read-методи `get_latest_summary()`, `get_hourly_history()` і `get_recent_logs()`; за потреби повертати JSON без прив'язки до ORM-класів додайте тонкі методи серіалізації в словники або dataclass.