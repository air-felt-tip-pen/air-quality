# `app/data`

## 1. Призначення (TL;DR)

`app/data` — це **шар файлових артефактів (виходів) конвеєра**, у якому немає власного Python-коду: директорія створюється динамічно під час запуску `app/app.py` і щоразу перезаписує актуальний знімок якості повітря по Польщі. Вона зберігає вкладені очищені дані (`data.json`), плоску таблицю для аналізу (`data.csv`) та PNG-графіки (`figure/*.png`), тоді як історія запусків і погодинні/добові часові ряди лежать окремо в `app/bd_work/air_quality.db`. У поточному репозиторії директорія виступає фінальною точкою запису пайплайна й точкою читання для зовнішніх споживачів (наприклад, майбутнього вебшару), яких у знімку коду ще немає.

---

## 2. Структура папки

У знімку репозиторію папка `app/data/` фізично відсутня — вона генерується автоматично викликами `mkdir(parents=True, exist_ok=True)` під час виконання `uv run python -m app.app`. Дерево нижче відповідає структурі, описаній у `README.md` та коді генераторів:

```text
app/data/
├── data.json                      # Очищений знімок усіх активних станцій, згрупованих за воєводством (UTF-8)
├── data.csv                       # Плоска таблиця вимірювань для аналітики та Excel (UTF-8 BOM)
└── figure/
    ├── index_distribution.png     # Кругова діаграма розподілу станцій за офіційним індексом GIOŚ
    ├── regions_PM10.png           # Порівняння найкращого/найгіршого воєводства й повіту для PM10
    ├── regions_PM2.5.png          # Те саме для PM2.5 (крапка в назві файлу зберігається)
    ├── regions_O3.png             # Те саме для O3
    ├── regions_NO2.png            # Те саме для NO2
    ├── regions_SO2.png            # Те саме для SO2
    └── daily_index_trend.png      # Інвертований лінійний графік середнього індексу за добу (00:00–23:00)

```



> **Розбіжність у `README.md`:** у розділі «Запуск проєкту» вказано «6 графіків якості повітря», але дерево файлів у тому ж `README.md` та актуальний код генерують **7 PNG-файлів** — 6 створює `AirQualityAnalyzer.analyze()`, а сьомий (`daily_index_trend.png`) окремо викликає `BackEnd.run()`.
> 
> 

---

## 3. Взаємодія з іншим кодом (Data Flow & Вплив змін)

```mermaid
flowchart LR
    CFG["app/config.py<br/>DATA_DIR, FIGURE_DIR<br/>TARGET_POLLUTANTS<br/>INDEX_COLORS"]
    NORM["DataNormalizer<br/>.clean()"]
    APP["app/app.py<br/>BackEnd.run()<br/>save_json()"]
    AZ["AirQualityAnalyzer<br/>.analyze()"]
    CSVB["CsvBuilder<br/>.to_csv()"]
    PLOT["AirQualityPlotter<br/>_save_figure()"]
    DB["AirQualityRepository<br/>get_hourly_history()"]

    subgraph DATA["app/data"]
        JSON[("data.json<br/>UTF-8, .tmp")]
        CSV[("data.csv<br/>UTF-8 BOM, .tmp")]
        subgraph FIG["app/data/figure"]
            PIE["index_distribution<br/>.png"]
            REG["regions_{CODE}.png<br/>(до 5 файлів)"]
            TREND["daily_index_trend<br/>.png"]
        end
    end

    EXT["Зовнішні споживачі<br/>(немає в репо)"]

    CFG -->|"константи"| APP
    CFG -->|"константи"| CSVB
    CFG -->|"кольори"| PLOT
    NORM -->|"clean_data"| APP
    APP -->|"атомарно"| JSON
    APP -->|"clean_data"| AZ
    AZ -->|"clean_data"| CSVB
    CSVB -->|"атомарно"| CSV
    CSVB -->|"DataFrame"| AZ
    AZ -->|"counts"| PLOT
    AZ -->|"stats"| PLOT
    DB -->|"hourly_rows"| APP
    APP -->|"hourly_rows"| PLOT
    PLOT -->|"збереження"| PIE
    PLOT -->|"збереження"| REG
    PLOT -->|"збереження"| TREND
    JSON -.->|"читання"| EXT
    CSV -.->|"читання"| EXT
    FIG -.->|"віддача"| EXT

```

### Що приймає (звідки записуються файли)

* **`app/app.py` (`BackEnd.save_json()`)** — отримує `clean_data: dict[str, list[dict]]` від `DataNormalizer.clean()` і пише `data.json`.
* **`app/analytics/csv_creator.py` (`CsvBuilder.to_csv()`)** — отримує той самий `clean_data` через `AirQualityAnalyzer.analyze()`, формує `pandas.DataFrame` і пише `data.csv`.
* **`app/analytics/aq_plotter.py` (`AirQualityPlotter`)** — отримує серію `value_counts()` (`pd.Series`) та словники `woj` / `powiat` (`{"best_name", "best_avg", "worst_name", "worst_avg"}`) від `AirQualityAnalyzer.analyze()` для `index_distribution.png` і `regions_{code}.png`, а також список `hourly_rows: list[HourlyIndexHistory]` (із `AirQualityRepository.get_hourly_history(hours=24)`) і `target_date: date` від `BackEnd.run()` для `daily_index_trend.png`.
* **`app/config.py`** — постачає `DATA_DIR`, `FIGURE_DIR`, `TARGET_POLLUTANTS`, `INDEX_COLORS`, `WARSAW_TZ`, а також опосередковано через `DataNormalizer` визначає вміст файлів (`INDEX_MAP`, `MAX_DATA_AGE_HOURS`, `MAX_INDEX_AGE_HOURS`, `POLAND_LAT_BOUNDS`, `POLAND_LON_BOUNDS`).



### Що повертає (контракт на диску) і хто це споживає далі

* **`app/data/data.json`** — JSON-об'єкт виду `{"WOJEWODZTWO": [station_dict, ...]}` у UTF-8 без екранування польських літер. Ключі вкладеного об'єкта `sensors` у файлі — **рядкові** (`"101"`), хоча в пам'яті Python це `int`.
* **`app/data/data.csv`** — таблиця на 12 колонок (`wojewodztwo`, `powiat`, `station_id`, `sensors_count`, `overall_index`, `index_rank`, `data_hour`, `PM10`, `PM2.5`, `O3`, `NO2`, `SO2`) у `utf-8-sig` (або порожній файл лише з BOM при 0 станцій).
* **`app/data/figure/*.png`** — до 7 растрових зображень (`dpi=150`).
* **Хто читає в цьому репозиторії:** жоден модуль у `app/` не читає файли з `app/data/` назад — `BackEnd.run()` бере метрики для БД із `self.analyzer.data` у пам'яті (`pandas.DataFrame`, спільного з `self.csv.data`). Папку тестують лише опосередковано через ізольований `tmp_path` (`tests/test_app.py`, `tests/analytics/test_csv_creator.py`, `tests/analytics/test_aq_plotter.py`). Зовнішній споживач (наприклад, вебсайт, згаданий у `README.md`) у наданому знімку коду відсутній.



### На що вплине зміна типів або ключів

* **Зміна ключів/структури `clean_data` (у `DataNormalizer`)** миттєво змінить схему `data.json` і зламає: `BackEnd.run()` (`sensors_count`, `sensors`), `CsvBuilder._build_dataframe()` (`wojewodztwo`, `powiat`, `station_id`, `sensors_count`, `overall_index`, `index_rank`, `index_is_fresh`, `index_calc_date`, `sensors[*].code/value/date`), а також фікстуру `sample_clean_data` в `tests/conftest.py` і тести в `tests/analytics/test_csv_creator.py`.
* **Зміна `TARGET_POLLUTANTS` у `app/config.py`** додасть/прибере колонки в `data.csv` та файли `regions_{code}.png`, але не оновить захардкоджені 5 речовин у виклику `repository.save_hourly(...)` в `app/app.py` і таблицях `hourly_index_history` / `daily_summaries`.
* **Зміна регістру або шаблону імен файлів** (`"data.json"`, `"data.csv"`, `f"regions_{code}.png"`, `"index_distribution.png"`, `"daily_index_trend.png"`) зламає відповідні асерти в `tests/test_app.py`, `tests/analytics/test_csv_creator.py`, `tests/analytics/test_aq_plotter.py` і будь-яких зовнішніх клієнтів, які посилаються на шляхи напряму.
* **Зміна констант `JSON_DATA_PATH` або `CSV_DATA_PATH` у `app/config.py`** зараз **не вплине** на реальні файли, бо `BackEnd.__init__()` і `CsvBuilder.to_csv()` будують імена `"data.json"` та `"data.csv"` вручну від переданого `data_dir` / `path`. Аналогічно `AirQualityAnalyzer.__init__()` передає `base_path / "figure"` напряму, оминаючи `FIGURE_DIR`.



---

## 4. Детальний розбір файлів

У `app/data/` немає `.py`-файлів, тому нижче розібрано три групи генерованих артефактів, їхній фактичний контракт даних і логіку модулів, які ці файли створюють.

### `app/data/data.json`

**Роль:** найповніший машинний знімок поточного стану мережі станцій GIOŚ — єдиний файл у `app/data/`, де збережені назви станцій, `city_id`, координати `lat`/`lon` та всі окремі валідні датчики (не лише по одному на забруднювач). Пишеться методом `BackEnd.save_json()` в `app/app.py` із результату `DataNormalizer.clean()`.

| Поле / ключ JSON | Тип у JSON | Опис / формат | Особливості / обмеження |
| --- | --- | --- | --- |
| `<WOJEWODZTWO>` (корінь) | `array[object]` | Ключ у верхньому регістрі, відсортований за алфавітом | Порожні воєводства прибираються (`drop_empty_regions=True`) |
| `city_id` | `int | null` | Ідентифікатор міста GIOŚ | Конвертується через `_num(..., int)` |
| `station_id` | `int` | Унікальний ID станції | Обов'язковий; дублікати в межах регіону відкидаються |
| `station_name` | `str` | Назва станції (сортування за `casefold()`) | Обов'язкова; regex додає пробіл після `ul.`, `al.`, `os.`, `pl.` |
| `powiat` | `str | null` | Назва повіту | Нормалізовані пробіли або `null` |
| `wojewodztwo` | `str` | Назва воєводства у верхньому регістрі | Якщо порожнє — фолбек до ключа регіону |
| `coords` | `{"lat": float, "lon": float} | null` | Округлені до 6 знаків координати | Межі `49.0..55.0` / `14.0..24.5`; невалідні непорожні coords дропають станцію |
| `overall_index` | `str` | Назва категорії з `INDEX_MAP` або `"Brak indeksu"` | Скидається в `"Brak indeksu"`, якщо `index_is_fresh` є `false` |
| `index_rank` | `int | null` | Числовий ранг `1..6` | `null`, коли `overall_index == "Brak indeksu"` |
| `index_calc_date` | `str | null` | `"YYYY-MM-DD HH:MM:SS"` у `Europe/Warsaw` | **Залишається заповненим**, навіть якщо `index_is_fresh` є `false` |
| `index_is_fresh` | `bool` | Ознака актуальності офіційного індексу | `true`, лише якщо вік у межах `0..MAX_INDEX_AGE_HOURS` (`4` год) |
| `sensors_count` | `int` | Кількість валідних датчиків після фільтрації | Може бути `0`, якщо `index_is_fresh` є `true` |
| `sensors` | `object` (`dict[str, object]`) | Ключ — `sensor_id` як **рядок** (через JSON) | Відсортовано за `code`; у Python-пам'яті ключі — `int` |
| `sensors.<id>.*` | `object` | `sensor_id` (`int`), `code` (`str`), `name` (`str`), `value` (`float`), `date` (`str`), `index` (`str`), `index_rank` (`int | null`) | `value >= 0`, округлено до 3 знаків; вік у межах `0..MAX_DATA_AGE_HOURS` (`3` год) |



**Як працює під капотом:**

1. `DataNormalizer.clean()` формує вкладений словник із відсортованими регіонами та станціями, відкидаючи дублікати `station_id` і станції без жодного валідного сенсора й свіжого індексу.
2. `BackEnd.save_json()` створює `self.data_dir` за потреби, відкриває тимчасовий прихований файл `.data.json.tmp` у тій самій директорії з `encoding="utf-8"`.
3. `json.dump(data, outfile, indent=4, ensure_ascii=False)` записує файл із читабельними відступами та оригінальними польськими символами (`Ł`, `Ś`, `Ą` тощо).
4. `tmp_file.replace(self.data_file)` атомарно підміняє цільовий `data.json`; у разі будь-якого винятку тимчасовий файл видаляється через `tmp_file.unlink(missing_ok=True)`, а помилка прокидається далі.



**Чому використано певні конструкції:**

* **Тимчасовий файл `.data.json.tmp` у тій самій теці + `replace()`:** гарантує атомарну заміну в межах однієї файлової системи — зовнішній читач ніколи не зловить напівзаписаний або невалідний JSON.
* **`ensure_ascii=False`:** зменшує розмір файлу й залишає польські назви міст, вулиць та індексів (`"Zły"`, `"Łódź"`) читабельними без `\uXXXX`.



---

### `app/data/data.csv`

**Роль:** компактний табличний зріз — один рядок на станцію — оптимізований для Pandas, Excel та швидкої регіональної агрегації. Пишеться методом `CsvBuilder.to_csv()` у `app/analytics/csv_creator.py` (викликається з `AirQualityAnalyzer.analyze()`).

| Колонка CSV | Тип у DataFrame | Значення / формула | Особливості / пропуски |
| --- | --- | --- | --- |
| `wojewodztwo` | `object` (`str`) | Верхній регістр назви воєводства | Використовується для групування графіків |
| `powiat` | `object` (`str | None`) | Назва повіту | `None` / порожній рядок при відсутності |
| `station_id` | `int64` | ID станції | — |
| `sensors_count` | `int64` | Кількість усіх валідних датчиків станції | **Рахується до** дедуплікації однакових `code` |
| `overall_index` | `object` (`str`) | Офіційний індекс або `"Brak indeksu"` | Залежить від `index_is_fresh` у `DataNormalizer` |
| `index_rank` | `Int64` (nullable) | `1..6` або `<NA>` (порожня клітинка CSV) | Без конвертації в `float` (`2.0`) |
| `data_hour` | `object` (`str | None`) | `max(dates)` за датчикaми + свіжим індексом | Застарілий `index_calc_date` ігнорується |
| `PM10`, `PM2.5`, `O3`, `NO2`, `SO2` | `float64` / `NaN` | Останнє за датою значення для кожного коду | Колонки генеруються з `TARGET_POLLUTANTS` |



**Як працює під капотом:**

1. `CsvBuilder._build_dataframe()` обходить усі станції; якщо на станції є кілька датчиків з однаковим `code` (наприклад, два `PM10`), залишається той, чий рядок `date` більший лексикографічно (`(sensor.get("date") or "") > (previous.get("date") or "")`). Це працює коректно, бо всі дати приведені до `"YYYY-MM-DD HH:MM:SS"` в одному часовому поясі `Europe/Warsaw`.
2. Для `data_hour` збираються всі непорожні `sensor["date"]`, і **лише за умови** `st.get("index_is_fresh") and st.get("index_calc_date")` туди додається `index_calc_date`; береться `max(dates)`.
3. Із рядків створюється `pd.DataFrame(rows)`, а колонка `index_rank` приводиться до nullable типу `"Int64"`.
4. `to_csv()` записує таблицю в `.data.tmp.csv` з `index=False` та `encoding="utf-8-sig"`, потім виконує `tmp_file.replace(self.path / "data.csv")` із прибиранням `.data.tmp.csv` у блоці `except`.



**Що свідомо не потрапляє в CSV:** `city_id`, `station_name`, `coords`, `index_calc_date`, `index_is_fresh`, а також метадані окремих датчиків (`sensor_id`, `name`, `date`, `index`, `index_rank`) — за ними потрібно звертатися до `data.json`.

**Чому використано певні конструкції:**

* **`encoding="utf-8-sig"`:** додає UTF-8 BOM, щоб Microsoft Excel коректно відкривав польські символи без ручного вибору кодування.
* **Pandas `"Int64"` замість звичайного `int64`:** дозволяє зберігати пропуски (`<NA>`) разом із цілими числами `1..6`, не перетворюючи ранги на `float` (`1.0`, `2.0`).



---

### `app/data/figure/*.png`

**Роль:** готові статичні графіки (DPI `150`, без потреби у GUI-дисплеї завдяки `matplotlib.use("Agg")`), які генерує `AirQualityPlotter` в `app/analytics/aq_plotter.py`.

| Файл | Хто викликає | Розмір (`figsize`) | Вміст / палітра | Умова пропуску / перезапису |
| --- | --- | --- | --- | --- |
| `index_distribution.png` | `AirQualityAnalyzer.analyze()` → `plot_index_pie()` | `(8, 5)` | Кругова діаграма станцій за `overall_index`; кольори з `INDEX_COLORS` (фолбек `"#bdc3c7"`), легенда праворуч | Пропускається, якщо `counts.empty` (старий файл лишається!) |
| `regions_PM10.png` | `AirQualityAnalyzer.analyze()` → `plot_regions()` | `(10, 4.5)` | 2 стовпчасті графіки: `Województwa` і `Powiaty`; кольори `#1ed66c` / `#fa4e28`, підписи `"%.2f µg/m³"` | Пропускається, якщо `code` відсутній або порожні `woj` / `powiat` |
| `regions_PM2.5.png` | Те саме для `"PM2.5"` | `(10, 4.5)` | Те саме (крапка в імені файлу збережена) | Те саме |
| `regions_O3.png` | Те саме для `"O3"` | `(10, 4.5)` | Те саме | Те саме |
| `regions_NO2.png` | Те саме для `"NO2"` | `(10, 4.5)` | Те саме | Те саме |
| `regions_SO2.png` | Те саме для `"SO2"` | `(10, 4.5)` | Те саме | Те саме |
| `daily_index_trend.png` | `BackEnd.run()` → `plot_daily_index_line()` | `(11, 5.0)` | Інвертована вісь Y (`6.2 → 0.8`), вісь X `00:00–23:00`, зони `INDEX_COLORS` (`alpha=0.15`), лінія `#2c3e50` | **Завжди перезаписується** — навіть при 0 точках малює порожню сітку |



**Як працює під капотом:**

1. Для `index_distribution.png` і `regions_*.png` мітка години `hour` береться з `str(dates.max())[11:16]` (або `"--:--"`, якщо валідних дат немає).
2. У `AirQualityAnalyzer.find_best_and_worst()` відкидаються `None`/`NaN` та значення `"inne"` (без урахування регістру); для повітів групування йде за парою `["wojewodztwo", "powiat"]` із підписом `"WOJEWODZTWO — powiat"`, щоб однойменні повіти різних воєводств не змішувались.
3. У `plot_regions()` верхня межа осі Y ставиться як `max_val * 1.25` (або `10`, якщо `max_val <= 0`), щоб підписи над стовпцями не впиралися в край графіка.
4. У `plot_daily_index_line()` кожен `row.timestamp_hour` проганяється через `ensure_warsaw_tz()` з `app/bd_work/repository.py`, відсіюються `avg_index is None` і чужі дати (використовується `target_date` від `BackEnd.run()`, який походить від `timestamp_hour.date()`). При кількох записах на ту саму годину перемагає найпізніший за часом. Одна точка малюється як маркер без лінії (`markersize=8`), дві й більше — лінією з маркерами (`markersize=6`, `linewidth=2`).
5. Усі графіки проходять через `_save_figure()`: `fig.tight_layout()` → `fig.savefig(tmp_path, dpi=150)` у `.tmp_{filename}` → `plt.close(fig)` → `tmp_path.replace(final_path)`.



**Чому використано певні конструкції:**

* **`matplotlib.use("Agg")`:** дозволяє рендерити PNG у фоновому процесі, Docker чи CI без X-сервера або вікна браузера.
* **Інвертована вісь Y `(6.2, 0.8)`:** оскільки `1` = `"Bardzo dobry"`, а `6` = `"Bardzo zły"`, підйом лінії вгору інтуїтивно означає покращення повітря, а падіння вниз — погіршення.
* **`plt.close(fig)` до `replace()`:** гарантовано звільняє буфери Matplotlib у пам'яті та закриває фігуру при регулярних запусках.



---

## 5. Залежності, конфігурація та крайові випадки

### Конфігурація та залежності

* **З `app/config.py` (файли `.env` у поточному коді не читаються):**
* напряму використовуються під час запису: `DATA_DIR`, `FIGURE_DIR`, `TARGET_POLLUTANTS`, `INDEX_COLORS`, `WARSAW_TZ`;
* впливають на вміст через `DataNormalizer`: `INDEX_MAP`, `MAX_DATA_AGE_HOURS` (`3`), `MAX_INDEX_AGE_HOURS` (`4`), `POLAND_LAT_BOUNDS` (`(49.0, 55.0)`), `POLAND_LON_BOUNDS` (`(14.0, 24.5)`);
* **визначені в `config.py`, але не імпортуються в генераторах:** `JSON_DATA_PATH`, `CSV_DATA_PATH` (перевіряються лише в `tests/test_config.py`; зміна їхніх імен у конфізі не змінить реальний шлях збереження).


* **Залежності з `pyproject.toml`:** Python `>=3.14`, `pandas>=3.1.2` (CSV/DataFrame), `matplotlib>=3.11.2` (PNG-графіки) і стандартна бібліотека (`json`, `pathlib`, `zoneinfo`).



### Обробка помилок і крайові випадки

* **Відсутнє прибирання `.tmp_` у `_save_figure()`:** на відміну від `BackEnd.save_json()` та `CsvBuilder.to_csv()`, метод `AirQualityPlotter._save_figure()` не має блоку `try/except`. Якщо `tight_layout()`, `savefig()` або `replace()` кинуть виняток, тимчасовий `.tmp_{filename}` може лишитися на диску, а `fig` не закриється.
* **Порожній набір даних (`clean_data == {}`):**
* `data.json` перезапишеться на `{}`;
* `data.csv` перезапишеться на порожній файл **без рядка заголовків** (лише BOM `utf-8-sig`);
* `index_distribution.png` і `regions_*.png` не перемальовуються — **старі PNG із попереднього запуску залишаються лежати на диску**;
* `daily_index_trend.png` перемалюється з порожньою 24-годинною сіткою.


* **Відсутній окремий забруднювач:** якщо, наприклад, у поточному зрізі немає жодного валідного `SO2`, новий `regions_SO2.png` не створиться, а старий (якщо існував) не видалиться — графіки можуть показувати дані з різних годин.
* **Перевірка свіжості й `coords`:** непорожній словник `coords` із невалідними значеннями або поза межами Польщі відкидає станцію, навіть якщо `require_coords=False`. А `index_calc_date` зберігається в `data.json`, навіть коли `index_is_fresh` є `false` — зовнішньому клієнту потрібно дивитися на прапорець `index_is_fresh`, а не лише на непорожню дату.
* **Паралельні запуски та відсутність історії файлів:** тимчасові імена фіксовані (`.data.json.tmp`, `.data.tmp.csv`, `.tmp_{filename}`), тому два одночасні запуски `BackEnd.run()` конфліктуватимуть. Ретраїв запису й версіонування файлів немає — кожен запуск перезаписує попередній знімок.



---

## 6. Приклад використання

Приклад читання всіх трьох типів артефактів із `app/data/` (запускається з кореня репозиторію через `uv run python ...` після виконання `uv run python -m app.app`):

```python
import json
import pandas as pd
from app.config import CSV_DATA_PATH, FIGURE_DIR, JSON_DATA_PATH

payload = json.loads(JSON_DATA_PATH.read_text(encoding="utf-8"))
stations = payload.get("LUBELSKIE", [])
print(f"Станцій у LUBELSKIE: {len(stations)}")
if stations:
    st = stations[0]
    pm10 = next((s["value"] for s in st["sensors"].values() if s["code"] == "PM10"), None)
    print(st["station_name"], st["overall_index"], "PM10:", pm10)

df = pd.read_csv(CSV_DATA_PATH, dtype={"index_rank": "Int64"})
print("Колонки CSV:", list(df.columns), "| рядків:", len(df))
print("Графіки:", [p.name for p in sorted(FIGURE_DIR.glob("*.png"))])

```



---

## 7. Як розширювати

1. **Додати новий забруднювач (наприклад, `CO` або `C6H6`):** внесіть код у `TARGET_POLLUTANTS` в `app/config.py` — `SensorParser`, `IndexParser`, `CsvBuilder` і цикл `regions_{code}.png` в `AirQualityAnalyzer` підхоплять його автоматично. Проте для збереження середнього в SQLite додатково знадобляться зміни в `app/app.py`, `app/bd_work/models.py` та `app/bd_work/repository.py` (там 5 речовин прописані явно).
2. **Централізувати шляхи артефактів:** якщо плануєте перейменовувати файли через `app/config.py`, прив'яжіть `BackEnd.__init__()`, `CsvBuilder.to_csv()` і `AirQualityAnalyzer` до `JSON_DATA_PATH`, `CSV_DATA_PATH` та `FIGURE_DIR` (зберігши перевизначення через `data_dir` для `tmp_path` у тестах).
3. **Захистити `_save_figure()` і застарілі PNG:** обгорніть запис у `AirQualityPlotter._save_figure()` у `try/except/finally` (за зразком `save_json()` і `to_csv()`), щоб гарантовано закривати фігуру й видаляти `.tmp_*.png`, а перед циклом побудови графіків очищайте старі `regions_*.png` та `index_distribution.png`, якщо даних для них немає.
4. **Додати новий артефакт (наприклад, `stations.geojson` для карти):** пишіть окремий експортер із тим самим атомарним патерном `.tmp` → `replace()` і викликайте його з `BackEnd.run()`, не змінюючи наявні ключі `data.json` чи колонки `data.csv` — так зовнішні читачі залишаться сумісними, а нові тести легко ізолюються через `tmp_path`.