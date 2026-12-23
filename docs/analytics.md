# `app/analytics`

## 1. Призначення (TL;DR)

Пакет `app/analytics` — це шар експорту, табличної аналітики та візуалізації проєкту. Він перетворює очищену ієрархію станцій із `DataNormalizer` у плоский `pandas.DataFrame` та `data.csv`, рахує регіональні екстремуми (найчистіше/найбрудніше воєводство і повіт) й підсумкову статистику `summary_stats`, а також рендерить PNG-графіки через `Matplotlib` (у headless-режимі `Agg`).

---

## 2. Структура папки

```text
app/analytics/
├── __init__.py      # Порожній файл пакета (класи імпортуються напряму з підмодулів)
├── analyzer.py      # AirQualityAnalyzer: фасад аналітики, регіональні рейтинги та summary_stats
├── aq_plotter.py    # AirQualityPlotter: генерація та збереження PNG-графіків через Matplotlib
└── csv_creator.py   # CsvBuilder: перетворення clean_data у DataFrame та атомарний експорт data.csv

```

У `README.md` згадано «6 графіків якості повітря», але в дереві того ж README наведено 7 PNG-файлів: до 6 графіків будує `AirQualityAnalyzer.analyze()`, а сьомий (`daily_index_trend.png`) викликається окремо в `BackEnd.run()`.

---

## 3. Взаємодія з іншим кодом (Data Flow & Вплив змін)

```mermaid
flowchart LR
    CFG["app/config.py<br/>DATA_DIR, FIGURE_DIR<br/>TARGET_POLLUTANTS<br/>INDEX_COLORS, WARSAW_TZ"]
    NORM["DataNormalizer<br/>.clean()"]
    APP["app/app.py<br/>BackEnd.run()"]
    REPO["app/bd_work/<br/>repository.py"]

    subgraph AN["app/analytics"]
        AZ["analyzer.py<br/>AirQualityAnalyzer"]
        CSV["csv_creator.py<br/>CsvBuilder"]
        PL["aq_plotter.py<br/>AirQualityPlotter"]
    end

    OUT_CSV[("data.csv<br/>(UTF-8 BOM)")]
    OUT_PNG[("figure/*.png<br/>pie, regions,<br/>daily_index_trend")]
    LOG["Логи та return<br/>BackEnd.run()"]

    CFG -->|"константи"| AZ
    CFG -->|"константи"| CSV
    CFG -->|"константи"| PL
    NORM -->|"clean_data"| APP
    APP -->|"clean_data"| AZ
    AZ -->|"clean_data"| CSV
    CSV -->|"запис"| OUT_CSV
    CSV -->|"DataFrame"| AZ
    AZ -->|"counts, stats"| PL
    REPO -->|"ensure_warsaw_tz"| PL
    REPO -->|"hourly_rows"| APP
    APP -->|"hourly_rows"| PL
    PL -->|"збереження"| OUT_PNG
    AZ -->|"summary_stats"| APP
    AZ -->|"self.data"| APP
    APP -->|"метрики"| REPO
    APP -->|"summary"| LOG

```

### Що приймає

* **`app/config.py`:** константи `DATA_DIR: Path`, `FIGURE_DIR: Path`, `TARGET_POLLUTANTS: tuple[str, ...]`, `INDEX_COLORS: dict[str, str]`, `WARSAW_TZ: ZoneInfo`.
* **`app/app.py` (`BackEnd.run()`):**
* у `AirQualityAnalyzer(self.data_dir)` — базовий шлях `str | Path` (за замовчуванням `DATA_DIR`);
* у `analyzer.analyze(clean_data)` — `dict[str, list[dict]]` із `DataNormalizer.clean()`, де кожен словник станції містить `wojewodztwo`, `powiat`, `station_id`, `sensors_count`, `overall_index`, `index_rank`, `index_calc_date`, `index_is_fresh` і `sensors: dict[int, dict]` (у кожному сенсорі потрібні `code`, `value`, `date`);
* у `analyzer.plotter.plot_daily_index_line(hourly_rows, target_date=timestamp_hour.date())` — `list[HourlyIndexHistory]` із `AirQualityRepository.get_hourly_history(hours=24)` та `target_date: date` (у тестах `hourly_rows` передаються як `SimpleNamespace` з полями `timestamp_hour` і `avg_index`).


* **`app/bd_work/repository.py`:** функцію `ensure_warsaw_tz(dt)` (імпортується напряму в `aq_plotter.py`, що створює прямий зв'язок між шарами `analytics` і `bd_work`).
* **Тести (`tests/analytics/`):** `tmp_path` як директорію виводу, синтетичні `clean_data`, `pd.DataFrame` та `pd.Series`.



### Що повертає і хто це споживає далі

* **`AirQualityAnalyzer.analyze(clean_data) -> dict`:**
* при порожньому `DataFrame` — `{}`;
* інакше — `summary_stats` із 10 ключами:
`best_voivodeship` (`str | None`), `best_voivodeship_pm10` (`float | None`), `worst_voivodeship` (`str | None`), `worst_voivodeship_pm10` (`float | None`), `best_powiat` (`str | None`), `best_powiat_pm10` (`float | None`), `worst_powiat` (`str | None`), `worst_powiat_pm10` (`float | None`), `avg_poland_pm10` (`float | None`), `avg_index_rank` (`float | None`).
* **Важлива розбіжність:** у `README.md` та docstring `_build_summary_stats()` зазначено, що `summary_stats` готується для збереження в БД, але в актуальному `BackEnd.run()` цей словник **лише логується** через `pformat(summary_stats)` і повертається під ключем `"summary"` у результаті `run()`.


* **`AirQualityAnalyzer.data` (`pd.DataFrame`, спільний із `self.csv.data`):** напряму читається в `BackEnd.run()` — із колонок `data_hour`, `index_rank` та кодів із `TARGET_POLLUTANTS` там рахуються `timestamp_hour`, `avg_index` і `pollutant_avgs` для `repository.save_hourly(...)`.
* **`AirQualityAnalyzer.info` (`dict`):** словник лічильників `value_counts().to_dict()` по колонках `wojewodztwo`, `powiat`, `sensors_count`, `index_rank`, `data_hour`. У поточному коді `app/` і `tests/` не читається.
* **`AirQualityAnalyzer.find_best_and_worst(...) -> dict[str, float | str]`:** повертає `{}` або словник `{ "best_name", "best_avg", "worst_name", "worst_avg" }`; споживається самим `AirQualityAnalyzer` і `AirQualityPlotter.plot_regions()`.
* **Файлові артефакти (побічний ефект):** `<data_dir>/data.csv`, `<data_dir>/figure/index_distribution.png`, `<data_dir>/figure/regions_{code}.png` (для кожного коду з `TARGET_POLLUTANTS`, якщо є дані по воєводствах і повітах) та `<data_dir>/figure/daily_index_trend.png`.
* **Зовнішні споживачі:** у наданому репозиторії вебшар (наприклад, Flask), який міг би читати `data.csv`, PNG-файли або `BackEnd.run()["summary"]`, відсутній.



### На що вплине зміна типів або ключів

* **Ключі в `clean_data`** (`wojewodztwo`, `powiat`, `station_id`, `sensors_count`, `overall_index`, `index_rank`, `sensors`, а всередині сенсора — `code`, `value`): жорстке індексування в `CsvBuilder._build_dataframe()` одразу впаде з `KeyError`. Зміна назви `index_is_fresh` або `index_calc_date` тихо вимкне врахування часу розрахунку індексу в `data_hour`.
* **Формат рядка `data_hour`** (очікується `"YYYY-MM-DD HH:MM:SS"`): зламає лексикографічний `max(dates)` у `csv_creator.py`, зріз `str(dates.max())[11:16]` у `analyzer.py` та `datetime.fromisoformat(...)` у `app/app.py`.
* **Назви колонок `DataFrame`:** зламають `analyzer.py` (`analyze()`, `_build_summary_stats()`), `BackEnd.run()` (прямий доступ до `data_hour`, `index_rank` і `TARGET_POLLUTANTS`) та `tests/analytics/test_analyzer.py`.
* **Ключі `find_best_and_worst()`** (`best_name`, `best_avg`, `worst_name`, `worst_avg`): зламають `AirQualityPlotter.plot_regions()`, `AirQualityAnalyzer._build_summary_stats()` та тести в `tests/analytics/`.
* **Атрибути об'єктів `hourly_rows`** (`timestamp_hour`, `avg_index`) або сигнатура `ensure_warsaw_tz()`: зламають `AirQualityPlotter.plot_daily_index_line()`.
* **Список `TARGET_POLLUTANTS` у `app/config.py`:** змінить колонки `data.csv` і набір файлів `regions_{code}.png`, але `BackEnd.run()` передає речовини у `repository.save_hourly()` явними іменованими аргументами (`pm10_avg`…`so2_avg`), тож новий забруднювач не потрапить у БД без змін у `app/bd_work/` та `app/app.py`.
* **Ключі `INDEX_COLORS` у `app/config.py`:** при розбіжності з `overall_index` або локальним списком `labels` у `plot_daily_index_line()` графіки тихо перейдуть на резервний сірий `"#bdc3c7"`.



---

## 4. Детальний розбір файлів

### `app/analytics/__init__.py`

Порожній файл-маркер пакета. Нічого не експортує, тому всі імпорти виконуються напряму з `analyzer.py`, `aq_plotter.py` і `csv_creator.py`.

---

### `app/analytics/csv_creator.py`

**Роль:** перетворює вкладений словник `clean_data` у плоску таблицю `pandas.DataFrame` та атомарно зберігає її в `data.csv`.

| Клас / метод | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `CsvBuilder.__init__` | `path: str | Path = DEFAULT_DATA_DIR` | — | Зберігає `self.path = Path(path)` та ініціалізує порожній `self.data = pd.DataFrame()` |
| `CsvBuilder._build_dataframe` | `clean_data: dict` | `None` (оновлює `self.data`) | `KeyError` при відсутніх обов'язкових ключах станції або `sensor["code"]`/`s["value"]` |
| `CsvBuilder.info` | — | `None` | Друкує `self.data.head()` і `self.data.info()` у stdout (у `app/` і `tests/` не викликається) |
| `CsvBuilder.to_csv` | `clean_data: dict` | `None` | Створює директорію `self.path`, пише `.data.tmp.csv` і замінює `data.csv`; при збої видаляє `.data.tmp.csv` і прокидає виняток |

**Як працює під капотом:**

1. Проходить усі списки станцій (`for stations in clean_data.values(): for st in stations:`) і формує по одному рядку на станцію.
2. **Дедуплікує датчики з однаковим `code`:** якщо на станції є кілька сенсорів, скажімо `PM10`, у `latest_sensors[code]` залишається той, чий `(sensor.get("date") or "")` лексикографічно більший.
3. **Рахує `data_hour`:** збирає всі непорожні `s["date"]` із `st["sensors"].values()`, додає `st["index_calc_date"]` **лише якщо `st.get("index_is_fresh")` істинне**, та бере `max(dates)` (або `None`, якщо дат немає). Це не дає застарілій даті індексу перебити свіжіший час вимірювання сенсора.
4. Додає фіксований набір колонок (`wojewodztwo`, `powiat`, `station_id`, `sensors_count`, `overall_index`, `index_rank`, `data_hour`) і по одній колонці для кожного `code` із `TARGET_POLLUTANTS` (`sensors.get(code)`). Поля `city_id`, `station_name`, `coords`, `index_is_fresh`, `index_calc_date` та індекси окремих сенсорів у CSV не потрапляють.
5. Якщо рядків немає (`not rows`), залишає `self.data` порожнім без колонок і завершує метод; інакше приводить `index_rank` до типу `"Int64"`.
6. У `to_csv()` записує CSV у тимчасовий файл `.data.tmp.csv` з `index=False, encoding="utf-8-sig"`, потім виконує атомарний `tmp_file.replace(self.path / "data.csv")`.

**Чому використано певні конструкції:**

* **Nullable integer `"Int64"`** замість стандартного `int`/`float`: дозволяє зберігати пропуски (`None` для `"Brak indeksu"`) як `<NA>` без перетворення рангів `1..6` у числа з плаваючою точкою (`1.0..6.0`).
* **Кодування `utf-8-sig` (UTF-8 з BOM):** гарантує коректне відкриття польських діакритиків (`Ś`, `Ł`, `Ą`, `Ż`) в Excel без ручного вибору кодування.
* **Тимчасовий файл + `Path.replace()`:** читач (наприклад, майбутній вебсервер) ніколи не побачить частково записаний або обірваний `data.csv`.
* **Порівняння `(sensor.get("date") or "")`:** страховка від `TypeError`, якщо у частини записів дата дорівнює `None`.



---

### `app/analytics/aq_plotter.py`

**Роль:** будує й зберігає PNG-графіки якості повітря без запуску GUI-бекенда.

| Клас / метод | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `AirQualityPlotter.__init__` | `figure_path: str | Path = DEFAULT_FIGURE_DIR` | — | Зберігає `self.figure_path = Path(figure_path)` |
| `AirQualityPlotter._save_figure` | `fig: plt.Figure, filename: str` | `None` | Створює `figure_path`, пише `.tmp_{filename}` (`dpi=150`), викликає `plt.close(fig)` і замінює `final_path` |
| `AirQualityPlotter.plot_regions` | `woj: dict, powiat: dict, code: str, hour: str` | `None` | Зберігає `regions_{code}.png`; `KeyError`, якщо бракує ключів `best_name`, `worst_name`, `best_avg`, `worst_avg` |
| `AirQualityPlotter.plot_index_pie` | `counts: pd.Series, hour: str` | `None` | Зберігає `index_distribution.png`; якщо `counts.empty`, нічого не малює й не перезаписує файл |
| `AirQualityPlotter.plot_daily_index_line` | `hourly_rows, filename: str = "daily_index_trend.png", target_date: date | None = None` | `None` | Зберігає `filename` (навіть якщо точок 0); читає `.timestamp_hour` і `.avg_index` у елементів `hourly_rows` |

**Як працює під капотом:**

1. На рівні модуля **до імпорту `pyplot`** виконується `matplotlib.use("Agg")`, щоб рендер працював без дисплея та X-сервера.
2. `plot_regions()` створює два підграфіки поруч (`1x2`, `figsize=(10, 4.5)`): `"Województwa"` і `"Powiaty"`. Підіймає верхню межу осі Y до `max_val * 1.25` (або `10`, якщо максимум `<= 0`), щоб підписи `bar_label` (`%.2f µg/m³`) не впиралися в край графіка. Кольори стовпців зафіксовані окремо від `INDEX_COLORS`: `["#1ed66c", "#fa4e28"]`.
3. `plot_index_pie()` підбирає кольори через `self.INDEX_COLORS.get(label, "#bdc3c7")`, підписує сектори відсотками (`%1.1f%%`), а легенду з кількістю станцій (`f"{label} ({count})"`) виносить праворуч за межі кола (`bbox_to_anchor=(1, 0.5)`).
4. `plot_daily_index_line()`:
* відбирає рядки з `row.avg_index is not None` і нормалізує кожен `timestamp_hour` через `ensure_warsaw_tz()`;
* обирає `chart_date` за пріоритетом: явний `target_date` → найпізніша дата в `normalized_rows` → поточна дата в `WARSAW_TZ`;
* сортує точки за часом і кладе у словник `day_points[ts.hour] = val` (лише для `chart_date`);
* малює 6 напівпрозорих фонових смуг (`axhspan`, `alpha=0.15`) на **інвертованій осі Y** (`set_ylim(6.2, 0.8)` — `"Bardzo dobry"` зверху, `"Bardzo zły"` знизу) і фіксованій 24-годинній осі X (`-0.5..23.5`, мітки `00:00`–`23:00`);
* окремо обробляє кількість точок: `0` — лише сітка й смуги без ліній; `1` — одиночний маркер (`markersize=8, linestyle="None"`); `≥2` — ламана лінія з маркерами (`linewidth=2, markersize=6`).



**Чому використано певні конструкції:**

* **Копія `INDEX_COLORS = dict(INDEX_COLORS)` на рівні класу:** ізолює словник від випадкових мутацій глобальної константи з `app.config`.
* **Інвертована шкала `ylim(6.2, 0.8)`:** візуально відповідає інтуїції «вище = краще повітря», хоча числовий ранг `1` — найкращий, а `6` — найгірший.
* **Префікс `.tmp_` зі збереженням розширення (`.tmp_{filename}`):** зберігає `.png` у кінці імені файлу, тож Matplotlib сам розпізнає формат зображення, а `replace()` забезпечує атомарну підміну.
* **Агностичність `hourly_rows` (duck typing):** метод не імпортує модель `HourlyIndexHistory`, тому легко тестується через `SimpleNamespace`.



---

### `app/analytics/analyzer.py`

**Роль:** координатор шару аналітики — запускає `CsvBuilder`, рахує екстремуми по воєводствах і повітах, ініціює побудову графіків і формує `summary_stats`.

| Клас / метод | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `AirQualityAnalyzer.__init__` | `path: str | Path = DEFAULT_DATA_DIR` | — | Створює `self.csv = CsvBuilder(base_path)`, `self.plotter = AirQualityPlotter(base_path / "figure")`, порожні `self.data`, `self.info`, `self.summary_stats` |
| `AirQualityAnalyzer.find_best_and_worst` | `group_col: str | list[str], code: str` | `dict[str, float | str]` | `KeyError`, якщо `code` або якась колонка з `group_col` відсутня в `self.data` |
| `AirQualityAnalyzer._build_summary_stats` | — | `dict[str, float | str | None]` | `KeyError`, якщо `self.data` не порожній, але не містить `PM10`, `wojewodztwo` або `powiat` |
| `AirQualityAnalyzer.analyze` | `clean_data: dict` | `dict` (`self.summary_stats`) | Записує `data.csv`, створює/оновлює PNG-графіки (крім `daily_index_trend.png`), оновлює `self.data`, `self.info`, `self.summary_stats` |

**Як працює під капотом:**

1. `analyze(clean_data)` викликає `self.csv.to_csv(clean_data)` і присвоює `self.data = self.csv.data`. Якщо `self.data.empty`, обнуляє `self.info` і `self.summary_stats` та повертає `{}` (при цьому порожній `data.csv` уже записано, а графіки не чіпаються).
2. Визначає мітку години для заголовків графіків: бере `dates = self.data["data_hour"].dropna()`, і якщо серія не порожня — робить зріз `str(dates.max())[11:16]` (інакше `"--:--"`).
3. Будує кругову діаграму `self.plotter.plot_index_pie(self.data["overall_index"].value_counts(), hour)`.
4. Для кожного `code` у `self.POLLUTANTS` (пропускаючи відсутні колонки) викликає `find_best_and_worst("wojewodztwo", code)` і `find_best_and_worst(["wojewodztwo", "powiat"], code)`. Графік `regions_{code}.png` рендериться **тільки коли обидва словники непорожні**.
5. У `find_best_and_worst()` відкидає `NaN` по `[*group_cols, code]`, відфільтровує службове `"inne"` без урахування регістру (`.astype(str).str.casefold() != "inne"`) для кожної колонки групування, рахує `groupby(group_cols)[code].mean()` і склеює складені ключі через `" — "` (наприклад, `"MAZOWIECKIE — bielski"`). Значення `best_avg` і `worst_avg` повертаються як неокруглені `float`.
6. Заповнює `self.info` розподілами `value_counts().to_dict()` по 5 колонках і рахує `self.summary_stats` через `_build_summary_stats()`, округлюючи всі числові показники до 2 знаків.

**Чому використано певні конструкції:**

* **Групування повітів за `["wojewodztwo", "powiat"]`:** у Польщі існують однойменні повіти в різних воєводствах (наприклад, `bielski` у `MAZOWIECKIE` та `ŚLĄSKIE` — саме це перевіряється в `test_analyzer.py`), тож групування лише за `"powiat"` зливало б різні регіони в одне середнє.
* **Фільтр `"inne"` через `casefold()`:** прибирає заглушки на кшталт `"INNE"`/`"Inne"` (з `StationsParser`, коли API не повертає воєводство), щоб вони не потрапляли в рейтинги найчистіших чи найбрудніших регіонів.
* **Композиція (`self.csv`, `self.plotter`):** тримає трансформацію таблиці та рендеринг окремо, але дає `BackEnd` єдину точку входу `analyzer.analyze(clean_data)` і доступ до `analyzer.plotter` для окремого графіка тренду.



---

## 5. Залежності, конфігурація та крайові випадки

### Залежності та константи

* **Зовнішні пакети (`pyproject.toml`, Python `>=3.14`):** `pandas>=3.1.2`, `matplotlib>=3.11.2`.
* **Внутрішній імпорт поза `app/analytics`:** `ensure_warsaw_tz` із `app/bd_work/repository.py`.
* **Константи з `app/config.py`:** `DATA_DIR` (`analyzer.py`, `csv_creator.py`), `FIGURE_DIR`, `INDEX_COLORS`, `WARSAW_TZ` (`aq_plotter.py`), `TARGET_POLLUTANTS` (`analyzer.py`, `csv_creator.py`). Файл `.env` не використовується.
* **Що НЕ тягнеться з `app/config.py`:** `CSV_DATA_PATH` ігнорується (ім'я `"data.csv"` зашите в `CsvBuilder.to_csv()`), а `INDEX_MAP` дублюється локальним списком `labels` у `plot_daily_index_line()`.

### Крайові випадки, помилки та особливості

* **Немає мережевої логіки:** таймаутів і ретраїв тут немає — пакет працює повністю локально з переданими даними в пам'яті.
* **Витік фігури та `.tmp_*.png` у `_save_figure()`:** на відміну від `CsvBuilder.to_csv()` і `BackEnd.save_json()`, у `AirQualityPlotter._save_figure()` виклик `plt.close(fig)` не обгорнуто в `try ... finally`, а при помилці `savefig()` тимчасовий файл `.tmp_{filename}` не видаляється.
* **Асиметрична перевірка `"PM10"` у `_build_summary_stats()`:** для `pm10_series` є перевірка `if "PM10" in self.data`, але вище `find_best_and_worst(..., "PM10")` викликається без неї — при прямому виклику на кастомному `DataFrame` без колонки `"PM10"` буде `KeyError`.
* **Асиметрія поведінки при порожніх даних:** `analyze({})` перезаписує `data.csv` порожнім файлом, не чіпаючи старі графіки; `plot_index_pie()` пропускає порожній `Series`; а `plot_daily_index_line()` при 0 точках усе одно генерує порожню 24-годинну сітку з кольоровими смугами.
* **Переведення годинника (DST) у `plot_daily_index_line()`:** ключем у `day_points` є ціле число години `ts.hour` (`0..23`), тому восени при переході CEST→CET дві різні години `02:00` на одну дату зіллються — лишиться пізніше значення.
* **Вимірювання часу в `BackEnd.run()`:** `self.timings["charts_sec"]` фіксує лише час побудови `daily_index_trend.png`; рендер кругової діаграми й до 5 регіональних графіків ховається всередині `self.timings["analyze_time"]`.
* **Узгодженість із `powiat`:** якщо для певної речовини всі станції мають `powiat=None` або `"Inne"`, `find_best_and_worst(["wojewodztwo", "powiat"], code)` поверне `{}`, і `regions_{code}.png` не оновиться (хоча статистика по воєводствах існує).



---

## 6. Приклад використання

```python
from datetime import date, datetime
from types import SimpleNamespace
from app.analytics.analyzer import AirQualityAnalyzer
from app.config import WARSAW_TZ
from app.normalizers.data_normalizer import DataNormalizer
from app.parsers.gios_parser import GiosParser

clean_data = DataNormalizer().clean(GiosParser().fetch_all())
analyzer = AirQualityAnalyzer(path="app/data")
summary = analyzer.analyze(clean_data)  # пише data.csv і до 6 PNG-графіків

rows = [SimpleNamespace(
    timestamp_hour=datetime(2026, 12, 23, 12, 0, tzinfo=WARSAW_TZ),
    avg_index=summary.get("avg_index_rank"),
)]
analyzer.plotter.plot_daily_index_line(rows, target_date=date(2026, 12, 23))

```



---

## 7. Як розширювати

* **Додати новий графік (наприклад, тренд `PM10` або рейтинг топ-10 повітів):** реалізуйте метод в `AirQualityPlotter` і обов'язково зберігайте файл через `self._save_figure(fig, filename)`. Щоб не ламати `summary_stats` і `BackEnd.run()`, викликайте новий метод або в кінці `AirQualityAnalyzer.analyze()`, або окремо з `BackEnd.run()`, якщо графік залежить від історії з БД.
* **Додати нову колонку в `data.csv` (наприклад, `station_name` або `coords`):** додайте ключ у словник `row` всередині `CsvBuilder._build_dataframe()`, беручи значення через `.get()`, якщо ключ опційний. Поточні модулі `analyzer.py` та `app/app.py` звертаються до колонок за іменами, тож існуюча логіка залишиться сумісною.
* **Додати новий забруднювач:** спершу внесіть код у `TARGET_POLLUTANTS` в `app/config.py` — `CsvBuilder`, `AirQualityAnalyzer` і `plot_regions()` підхоплять його автоматично. Якщо його треба ще й зберігати в SQLite, окремо оновіть схему `HourlyIndexHistory`/`DailySummary` у `app/bd_work/models.py`, методи `repository.py` та виклик `save_hourly()` у `app/app.py`.
* **Розширити метрики в `summary_stats` або закрити крайові випадки:** нові ключі в `_build_summary_stats()` безпечно додавати без зміни існуючих 10 назв (їх перевіряють тести). Для безпечнішої роботи `_save_figure()` варто загорнути `tight_layout()`/`savefig()` у `try ... except` (з `tmp_path.unlink(missing_ok=True)`) і `finally: plt.close(fig)`, а в `find_best_and_worst()` / `_build_summary_stats()` додати перевірку наявності потрібних колонок у `self.data`.