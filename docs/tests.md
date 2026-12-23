# `tests/` (`docs/tests.md`)

## 1. Призначення (TL;DR)

`tests/` — це офлайн-пакет юніт- та інтеграційних тестів на базі `pytest`, який ізольовано перевіряє конфігурацію, логування, парсери API GIOŚ, аналітику, генерацію PNG-графіків, шар SQLite і координацію `BackEnd`. Усі 45 тестів виконуються без реальних HTTP-запитів до GIOŚ, без `pytest-asyncio` і без змін у робочих файлах `app/data/` чи `app/bd_work/air_quality.db`.

---

## 2. Структура папки

```text
tests/
├── __init__.py                   # Порожній маркер пакета тестів
├── conftest.py                   # Спільні фікстури та хелпер make_mock_response()
├── test_app.py                   # BackEnd.save_json() і сценарії BackEnd.run()
├── test_config.py                # Типи, шляхи й числові обмеження констант app/config.py
├── test_logging_config.py        # PrettyColorFormatter і setup_logging()
├── analytics/
│   ├── __init__.py               # Порожній маркер підпакета
│   ├── test_analyzer.py          # find_best_and_worst() і _build_summary_stats()
│   ├── test_aq_plotter.py        # Генерація PNG і вісь 00:00–23:00 у plot_daily_index_line()
│   └── test_csv_creator.py       # Дедуплікація PM10, data_hour і атомарний запис data.csv
├── bd_work/
│   ├── __init__.py               # Порожній маркер підпакета
│   ├── test_models.py            # 3-таблична схема, міграція legacy-таблиць, WAL і timeout
│   └── test_repository.py        # UPSERT, 48-годинне вікно, добові агрегати й dominant_pollutant
└── parsers/
    ├── __init__.py               # Порожній маркер підпакета
    ├── test_api_parsers.py       # Ретраї 429/400, пагінація, SensorParser та IndexParser
    ├── test_gios_parser.py       # Групування за воєводствами і регістронезалежний фільтр
    └── test_station_data.py      # Властивості, __str__/__repr__, to_dict() та aq_index=None
```

Папка `tests/normalizers/` наразі відсутня — окремі юніт-тести для `app/normalizers/data_normalizer.py` ще не додані.

---

## 3. Взаємодія з іншим кодом (Data Flow & Вплив змін)

```mermaid
flowchart TD
    subgraph FIX["Ізоляція та фікстури"]
        CONF["tests/conftest.py<br/>фікстури, mock-відповіді"]
        TMP["tmp_path /<br/>sqlite:///:memory:"]
        MOCK["MagicMock /<br/>AsyncMock / patch"]
    end

    subgraph SUITE["tests/ (45 тестів)"]
        T_ROOT["test_app, test_config,<br/>test_logging_config"]
        T_PARS["tests/parsers/<br/>api, gios, station_data"]
        T_AN["tests/analytics/<br/>analyzer, plotter, csv"]
        T_BD["tests/bd_work/<br/>models, repository"]
    end

    subgraph APP["Перевірювані модулі app/"]
        CORE["app.py, config.py,<br/>logging_config.py"]
        PARS["app/parsers/"]
        AN["app/analytics/"]
        BD["app/bd_work/"]
    end

    CONF -->|"дані"| SUITE
    TMP -->|"ізольовані файли"| T_ROOT
    TMP -->|"PNG/CSV"| T_AN
    TMP -->|"тимчасова БД"| T_BD
    MOCK -->|"підміна I/O"| T_ROOT
    MOCK -->|"фейковий HTTP"| T_PARS
    T_ROOT -->|"перевіряє"| CORE
    T_PARS -->|"перевіряє"| PARS
    T_AN -->|"перевіряє"| AN
    T_BD -->|"перевіряє"| BD
```

* **Що використовують тести:** фікстури `fresh_timestamp`, `stale_timestamp`, `sample_station_meta`, `sample_clean_data`, хелпер `make_mock_response()` із `conftest.py`, вбудований `tmp_path`, `sqlite:///:memory:` та `unittest.mock` (`MagicMock`, `AsyncMock`, `patch`). Реальна мережа, `app/data/` та робоча `app/bd_work/air_quality.db` не зачіпаються.
* **На що впливають зміни в `app/`:**
  * зміна ключів `clean_data` зламає `sample_clean_data` та `test_csv_creator.py`;
  * зміна полів ORM-моделей чи `LEGACY_TABLES` у `models.py` зламає `test_models.py`;
  * зміна сигнатур `save_hourly`, `update_daily_summary`, `get_hourly_history`, `save_run` або `plot_daily_index_line` зламає мок-перевірки у `test_app.py`, `test_repository.py` та `test_aq_plotter.py`;
  * зміна ключів `GiosParser.timings` чи приватних атрибутів `_station_parser`/`_sensor_parser`/`_index_parser` зламає `test_gios_parser.py`.

---

## 4. Детальний розбір файлів

### `tests/conftest.py`

Спільні фікстури (`fresh_timestamp`, `stale_timestamp`, `sample_station_meta`, `sample_clean_data`) і фабрика `make_mock_response(status, payload=None, headers=None)` для емуляції async-контекст-менеджера `session.get(...)` без `pytest-asyncio`.

### Кореневі тести (`tests/`)

| Файл | Тести (функції) | Що перевіряють |
| --- | --- | --- |
| `test_config.py` | `test_paths_and_url_constants`, `test_pollutants_and_index_maps`, `test_numeric_and_retry_constraints` | Типи шляхів, `sqlite:///`, `https://`, `WARSAW_TZ`, наявність `PM10`/`"Brak indeksu"`, додатні ліміти й `RETRY_BASE_DELAY <= RETRY_MAX_DELAY` |
| `test_logging_config.py` | `test_pretty_color_formatter_formats_dict_payload`, `test_pretty_color_formatter_formats_percent_messages_normally`, `test_setup_logging_configures_pretty_formatter` | Форматування `dict` через `pformat` і відновлення `record.levelname`/`record.args`, стандартне `%`-форматування, встановлення `PrettyColorFormatter` |
| `test_app.py` | `test_save_json_writes_valid_json_atomically`, `test_backend_run_success_with_mocked_dependencies`, `test_backend_run_preserves_original_exception_when_save_run_fails` | Атомарний `save_json()` без `.tmp`, повний успішний цикл `BackEnd.run()` із моками та збереження початкового `ValueError("parse boom")`, якщо всередині `except` падає `save_run()` |

### `tests/analytics/`

| Файл | Тести (функції) | Що перевіряють |
| --- | --- | --- |
| `test_csv_creator.py` | `test_csv_builder_picks_latest_pm10_and_ignores_stale_index_date`, `test_csv_builder_handles_empty_data` | Вибір найсвіжішого `PM10`, ігнорування застарілого `index_calc_date` при `index_is_fresh=False`, відсутність `.data.tmp.csv`, порожній `{}` |
| `test_analyzer.py` | `test_find_best_and_worst_excludes_none_and_inne`, `test_find_best_and_worst_keeps_same_powiat_name_in_different_voivodeships`, `test_find_best_and_worst_by_voivodeship`, `test_build_summary_stats_empty_dataframe`, `test_build_summary_stats_computes_expected_fields` | Відсіювання `None`/`"INNE"`, роздільне групування однакових повітів за парою `["wojewodztwo", "powiat"]`, порожній `DataFrame`, розрахунок усіх ключових полів `summary_stats` |
| `test_aq_plotter.py` | `test_plot_regions_creates_non_empty_png`, `test_plot_index_pie_creates_non_empty_png`, `test_plot_index_pie_skips_empty_series`, `test_plot_daily_index_line_creates_inverted_png_with_24h_axis`, `test_plot_daily_index_line_with_single_point`, `test_plot_daily_index_line_with_zero_points` | Створення непустих PNG у `tmp_path`, відсутність `.tmp_*`, інвертована вісь Y, 24 підписи `00:00`–`23:00`, відсутність напису `"Brak wystarczających danych"` для 0, 1 і 3 точок (через хелпер `_capture_plot()`, який підміняє `_save_figure` для перевірки осей і текстів) |

### `tests/bd_work/`

| Файл | Тести (функції) | Що перевіряють |
| --- | --- | --- |
| `test_models.py` | `test_init_db_creates_three_tables_columns_and_pks`, `test_init_db_recreates_old_two_table_schema`, `test_init_db_preserves_existing_data_on_repeated_call`, `test_init_db_preserves_foreign_tables_and_extra_columns`, `test_get_engine_enables_wal_and_busy_timeout_for_file_sqlite` | Колонки й PK трьох таблиць, дроп legacy `parsing_logs`/`air_quality_summaries`, збереження даних при повторному `init_db()` і наявності `flask_users`/зайвої колонки, `PRAGMA journal_mode == "wal"` і `busy_timeout == 15000` на файловій БД у `tmp_path` (із `engine.dispose()` у `finally`) |
| `test_repository.py` | `test_ensure_warsaw_tz_handles_naive_and_aware`, `test_save_run_success_and_failed_and_get_recent_logs`, `test_save_hourly_upsert_and_48h_retention`, `test_get_hourly_history_sorted_ascending`, `test_update_daily_summary_asymmetric_averages_from_hourly`, `test_update_daily_summary_idempotent_for_same_hour`, `test_update_daily_summary_preserves_zero_values`, `test_compute_dominant_pollutant_uses_normalized_thresholds` | Нормалізація `WARSAW_TZ`, `SUCCESS`/`FAILED` логи, UPSERT і видалення записів старших за 48 год, хронологічне сортування, асиметричні значення `(2.0, 2.0, 5.0 → avg=3.0, min=2.0, max=5.0)`, ідемпотентність двох викликів за одну годину (`18:10` і `18:40 → samples_count=1`), збереження `so2_avg=0.0`, нормування `dominant_pollutant` (`O3=50` vs `PM2.5=25 → "PM2.5"`) |

### `tests/parsers/`

| Файл | Тести (функції) | Що перевіряють |
| --- | --- | --- |
| `test_api_parsers.py` | `test_make_request_retries_on_429_with_retry_after`, `test_make_request_does_not_retry_on_400`, `test_stations_parser_raises_on_failed_second_page`, `test_stations_parser_sets_missing_powiat_to_none`, `test_sensor_parser_picks_latest_non_null_and_skips_missing_sensor_id`, `test_index_parser_handles_missing_data_and_both_key_spellings` | Async-виклики через `asyncio.run(...)` і `make_mock_response()`: retry на `429` з `Retry-After`, відсутність retry на `400`, `ConnectionError` на другій сторінці, `powiat=None`, найсвіжіший non-null сенсор, обидва написання ключа (`wskaźnika` / `wskażnika`) |
| `test_gios_parser.py` | `test_fetch_all_groups_stations_by_voivodeship_and_survives_empty_station`, `test_fetch_voivodeship_filters_case_insensitively` | Групування станцій за воєводствами при порожній відповіді для однієї зі станцій та регістронезалежний `fetch_voivodeship()` |
| `test_station_data.py` | `test_station_data_properties_to_dict_and_str`, `test_station_data_with_none_aq_index` | Read-only властивості, `__str__`/`__repr__`, фільтрація `sensor_id=None`, `"Brak indeksu"` для `value=None` та `aq_index=None` |

---

## 5. Залежності, конфігурація та відомі прогалини

### Залежності та команди запуску

Dev-залежності з `pyproject.toml`: `pytest>=9.2.0`, `pytest-cov>=7.1.0`.

```bash
uv run pytest -q
uv run pytest -v
uv run pytest --cov=app --cov-report=term-missing
```

### Актуальне покриття (`uv run pytest --cov=app --cov-report=term-missing -q`)

Запуск виконано офлайн (`45 passed in 5.17s`, Python `3.14.8`):

| Модуль | Stmts | Miss | Cover |
| --- | ---: | ---: | ---: |
| `app/config.py` | 25 | 0 | 100% |
| `app/parsers/station_data.py` | 46 | 0 | 100% |
| `app/bd_work/repository.py` | 93 | 1 | 99% |
| `app/parsers/gios_parser.py` | 72 | 2 | 97% |
| `app/analytics/aq_plotter.py` | 79 | 3 | 96% |
| `app/bd_work/models.py` | 82 | 4 | 95% |
| `app/app.py` | 113 | 10 | 91% |
| `app/logging_config.py` | 35 | 3 | 91% |
| `app/analytics/csv_creator.py` | 45 | 6 | 87% |
| `app/analytics/analyzer.py` | 55 | 14 | 75% |
| `app/parsers/api_parsers.py` | 158 | 39 | 75% |
| `app/normalizers/data_normalizer.py` | 116 | 87 | 25% |
| **TOTAL** | **919** | **169** | **82%** |

### Відомі прогалини

* Відсутній `tests/normalizers/test_data_normalizer.py` — `DataNormalizer` зараз не має окремих юніт-тестів (покриття 25% виникає лише від імпорту й опосередкованих згадок).
* У `tests/test_app.py` виклик `repo.save_hourly` перевіряється лише на факт виклику (`assert_called_once()`), а не на точні значення `avg_index` і середніх по забруднювачах.
* `test_setup_logging_configures_pretty_formatter` викликає `setup_logging(level=logging.DEBUG, force=True)` напряму на глобальному root-логері без подальшого відновлення попередніх хендлерів.

---

## 6. Приклад використання

```bash
# Запустити лише тести БД
uv run pytest tests/bd_work/ -v

# Запустити один тест за назвою
uv run pytest -k "dominant_pollutant" -v

# Покриття лише для аналітики
uv run pytest tests/analytics/ --cov=app.analytics --cov-report=term-missing
```

---

## 7. Як розширювати

1. **Додати тести для нормалізатора:** створіть `tests/normalizers/__init__.py` та `tests/normalizers/test_data_normalizer.py` і покрийте свіжість індексу/сенсорів, майбутні дати (`age < 0`), `value=0.0`, координати за межами Польщі та `drop_empty_stations`.
2. **Посилити перевірку в `tests/test_app.py`:** замість простого `repo.save_hourly.assert_called_once()` перевіряйте `repo.save_hourly.call_args.kwargs` (зокрема `avg_index`, `pm10_avg`, `pm25_avg`, `o3_avg`, `no2_avg`, `so2_avg`).
3. **Триматися правил ізоляції:** не робіть мережевих запитів (мокайте `session.get` через `make_mock_response()` або `AsyncMock`), використовуйте `tmp_path` для файлів/файлових БД, `sqlite:///:memory:` для швидких тестів схеми та `engine.dispose()` у `finally`.
4. **Фіксувати таймзону:** усі тестові `datetime` створюйте з `tzinfo=WARSAW_TZ`, щоб тести не залежали від часового поясу машини чи CI.
