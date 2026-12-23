# `app/normalizers`

## 1. Призначення (TL;DR)

`app/normalizers` — це **шар валідації, очищення та контракту даних** між сирим парсингом API GIOŚ і рештою бекенду (`data.json`, аналітикою та CSV). Модуль приймає об'єкти `StationData` або вже серіалізовані словники, перевіряє координати в межах Польщі, відсікає застарілі чи некоректні вимірювання за часовим поясом `Europe/Warsaw`, прибирає порожні станції й дублікати та додає обчислені поля (`index_rank`, `index_is_fresh`, `sensors_count`). Жодних мережевих запитів, роботи з диском чи БД у цій папці немає — усе відбувається в пам'яті.

---

## 2. Структура папки

```text
app/normalizers/
├── __init__.py          # Порожній маркер пакета Python (без реекспортів)
└── data_normalizer.py   # Клас DataNormalizer: очищення, валідація свіжості та формування контракту даних

```

У `tests/` на момент аналізу **немає** директорії `tests/normalizers/` чи окремих юніт-тестів для `DataNormalizer` — у `tests/test_app.py` виклик `backend.normalizer.clean` замінено на `MagicMock`.

---

## 3. Взаємодія з іншим кодом (Data Flow & Вплив змін)

```mermaid
flowchart TD
    CFG["app/config.py<br/>(константи й межі)"]
    GP["GiosParser.fetch_all()<br/>dict[str,<br/>list[StationData]]"]
    APP["app/app.py<br/>BackEnd.run()"]

    subgraph NORM["app/normalizers"]
        CLN["DataNormalizer<br/>.clean()"]
        ST["_normalize_station()<br/>назва, coords, індекс"]
        SEN["_normalize_sensors()<br/>вік, типи, значення"]
    end

    JSON[("app/data/data.json<br/>(int → str ключі)")]
    AZ["AirQualityAnalyzer<br/>.analyze()"]
    CSV["CsvBuilder<br/>_build_dataframe()"]

    CFG -->|"константи"| CLN
    GP -->|"StationData"| APP
    APP -->|"clean(data)"| CLN
    CLN -->|"raw station"| ST
    ST -->|"raw sensors"| SEN
    SEN -->|"dict[int,dict]"| ST
    ST -->|"dict / None"| CLN
    CLN -->|"clean_data"| APP
    APP -->|"save_json()"| JSON
    APP -->|"analyze()"| AZ
    AZ -->|"to_csv()"| CSV

```

### Що приймає

* **Від `app/app.py` (`BackEnd.run()`):** `clean_data = self._timed("clean_time", self.normalizer.clean, data)`, де `data` — результат `GiosParser.fetch_all()` типу `dict[str, list[StationData]]` (`BackEnd.__init__()` створює `DataNormalizer()` із параметрами за замовчуванням).
* **Формат окремої станції (duck typing):** `DataNormalizer` не імпортує `StationData` напряму — підійде будь-який об'єкт із методом `.to_dict()` або готовий `dict` із ключами `city_id`, `station_id`, `station_name`, `powiat`, `wojewodztwo`, `coords`, `overall_index`, `index_calc_date`, `sensors`.
* **Формат датчиків у `raw["sensors"]`:** словник `{raw_key: sensor_dict}`. Підтримуються як актуальні ключі від `StationData.to_dict()` (`sensor_id`, `code`, `name`, `value`, `date`, `index`), так і старі польські фолбеки (`Kod`, `Value`, `Data`); для `name` фолбека немає.
* **Від `app/config.py`:** шість констант (перелічені в розділі 5).



### Що повертає і хто це споживає далі

`DataNormalizer.clean(data)` повертає `dict[str, list[dict]]`, де ключі — назви воєводств у верхньому регістрі (відсортовані), а списки станцій відсортовані за `station_name.casefold()`.

Структура однієї станції:

```python
{
    "city_id": int | None,
    "station_id": int,
    "station_name": str,
    "powiat": str | None,
    "wojewodztwo": str,                    # UPPERCASE (або fallback на ключ регіону)
    "coords": {"lat": float, "lon": float} | None,  # округлені до 6 знаків
    "overall_index": str,                  # мітка з INDEX_MAP або "Brak indeksu"
    "index_rank": int | None,              # 1..6 або None
    "index_calc_date": str | None,         # "%Y-%m-%d %H:%M:%S" або None
    "index_is_fresh": bool,
    "sensors_count": int,
    "sensors": {
        sensor_id: {                       # ключ — int
            "sensor_id": int,
            "code": str,
            "name": str,                   # або code, якщо name порожній
            "value": float,                # округлено до 3 знаків, >= 0.0, finite
            "date": str,                   # "%Y-%m-%d %H:%M:%S"
            "index": str,                  # мітка з INDEX_MAP або "Brak indeksu"
            "index_rank": int | None,      # 1..6 або None
        }
    },
}

```

Споживачі вихідного словника у наданому коді:

* **`app/app.py` (`BackEnd.run()`):** рахує `stations_count` та `sensors_loaded` (через `st.get("sensors_count", len(st.get("sensors", {})))`), атомарно записує `clean_data` у `app/data/data.json` (при `json.dump` числові ключі `sensor_id` автоматично стають рядками!) та передає його в `self.analyzer.analyze(clean_data)`.
* **`app/analytics/analyzer.py` → `app/analytics/csv_creator.py` (`CsvBuilder._build_dataframe()`):** формує плоский `pandas.DataFrame` і `data.csv`, використовуючи станції й датчики напряму.
* **`tests/conftest.py`:** фікстура `sample_clean_data` відтворює точно таку ж схему (12 ключів станції, 7 ключів датчика) для `tests/test_app.py`.
* **Зовнішній вебшар:** хоча в `README.md` згадано створення сайту, у наданому репозиторії жодного вебклієнта чи читача `data.json` немає — реальні зовнішні споживачі поза `BackEnd` не видно.



### На що вплине зміна типів або ключів

* **Жорсткі ключі станції (`wojewodztwo`, `powiat`, `station_id`, `sensors_count`, `overall_index`, `index_rank`, `sensors`):** `CsvBuilder._build_dataframe()` читає їх через індексацію `st[...]`, тому перейменування чи видалення будь-якого з них миттєво спричинить `KeyError`.
* **Жорсткі ключі датчика (`code`, `value`):** `CsvBuilder._build_dataframe()` звертається до `sensor["code"]` і `sensor["value"]` напряму — зміна зламає збірку DataFrame.
* **Тип `index_rank`:** у `CsvBuilder._build_dataframe()` виконується `self.data["index_rank"].astype("Int64")` — нечислові значення зламають конвертацію; далі `AirQualityAnalyzer._build_summary_stats()` і `BackEnd.run()` беруть `.mean()`.
* **Ключі `index_is_fresh` та `index_calc_date`:** читаються через `.get()` у `CsvBuilder._build_dataframe()`. Якщо прибрати або перейменувати їх, `index_calc_date` перестане братися до уваги при обчисленні `data_hour` (помилки не буде, але зміститься мітка години для графіків і `hourly_index_history`).
* **Ключ `date` у датчику:** читається через `.get("date")` для вибору найсвіжішого датчика при дублікатах `code` і для обчислення `data_hour`. Зміна зламає дедублікацію в `CsvBuilder` та визначення `timestamp_hour` у `BackEnd.run()`.
* **Внутрішні ключі `sensors` (`int`):** при серіалізації в `data.json` завжди стають `str`, тож код, який читає файл із диска, має враховувати рядкові ключі, а код у пам'яті — `int`.



---

## 4. Детальний розбір файлів

### `app/normalizers/__init__.py`

Порожній файл, який позначає `app/normalizers` як пакет Python. Клас `DataNormalizer` імпортується напряму: `from app.normalizers.data_normalizer import DataNormalizer`.

---

### `app/normalizers/data_normalizer.py`

**Роль:** єдина точка очищення сирих станцій та датчиків перед записом у JSON і передачею в аналітику.

| Назва | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `DataNormalizer.__init__()` | 6 опціональних прапорців/лімітів (`drop_empty_stations=True`, `require_sensors=False`, `require_coords=False`, `drop_empty_regions=True`, `max_sensor_age_hours=MAX_DATA_AGE_HOURS`, `max_index_age_hours=MAX_INDEX_AGE_HOURS`) | — | Зберігає налаштування в атрибутах екземпляра |
| `clean()` | `data: dict[str, list[Any]]` | `dict[str, list[dict]]` | Не кидає виняток на не-`dict` (повертає `{}`); сортує регіони та станції |
| `_normalize_station()` | `station: Any`, `fallback_region: str` | `dict | None` | Викликає `station.to_dict()`, якщо атрибут існує; читає `datetime.now(self._WARSAW_TIMEZONE)` |
| `_normalize_sensors()` | `raw_sensors: Any` | `dict[int, dict]` | Може кинути `AttributeError`, якщо значення в `raw_sensors` — не-`dict` (див. розділ 5); читає поточний час |
| `_normalize_coords()` | `coords: Any` | `dict[str, float] | None` | Чистий метод перевірки меж Польщі й округлення до 6 знаків |
| `_index_label()` | `label: Any` | `str` | Зведення мітки без урахування регістру через `_INDEX_LOOKUP`, інакше `"Brak indeksu"` |
| `_text()` *(static)* | `val: Any` | `str` | `""` для `None`, інакше обрізання та схлопування пробілів через `re.sub` |
| `_num()` *(static)* | `val: Any`, `cast: type[int] | type[float]` | `int | float | None` | Відсіює `bool`, `None`, `NaN`, `inf`, `-inf`; не перехоплює `OverflowError` для гігантських `int` |
| `_parse_dt()` *(classmethod)* | `val: Any` | `datetime | None` | Повертає timezone-aware `datetime` у `Europe/Warsaw` або `None` |



#### Як працює під капотом

1. **Нормалізація назви станції (`_normalize_station`):** після схлопування пробілів регулярний вираз `r"\b(ul|al|os|pl)\.(?=[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż])"` додає відсутній пробіл після скорочень `ul.`, `al.`, `os.`, `pl.` (наприклад, `ul.Szkolna` → `ul. Szkolna`), не зачіпаючи вже відформатовані рядки й підтримуючи польські діакритики.
2. **Неочевидна логіка координат:** якщо `raw_coords is None` і `require_coords=False`, станція **залишається** з `"coords": None`. Але якщо `raw_coords` передано (не `None`), а `_normalize_coords()` повернув `None` (наприклад, координати за межами Польщі, `NaN` або битий тип), станція **відкидається навіть при `require_coords=False`**.
3. **Роздільна перевірка свіжості індексу й датчиків:**
* `index_calc_date` парситься **завжди**, навіть коли `overall_index == "Brak indeksu"` або індекс застарілий — тож дата останнього розрахунку зберігається для діагностики чи інтерфейсу.
* `index_is_fresh` стає `True` лише коли мітка не `"Brak indeksu"`, дата розпарсилась, `index_age >= 0` (не в майбутньому) і (якщо `max_index_age_hours` не `None`) `index_age <= max_index_age_hours * 3600`.
* Якщо `index_is_fresh` дорівнює `False`, `overall_index` скидається в `"Brak indeksu"` (і `index_rank` → `None`).
* За дефолтних налаштувань (`drop_empty_stations=True`, `require_sensors=False`) станція виживає, якщо є хоча б один свіжий датчик **або** свіжий `overall_index`; відкидається тільки коли немає ні того, ні іншого.


4. **Обробка датчиків (`_normalize_sensors`):**
* Відкидає запис, якщо `val is None`, `val < 0`, порожній `code`, невалідна/відсутня дата, майбутня дата (`age < 0`), перевищення `max_sensor_age_hours` або невалідний `sensor_id`. Значення `0.0` зберігається коректно.
* **Важливе розмежування відповідальностей:** `DataNormalizer` **не** дедуплікує кілька датчиків з однаковим `code` (усі валідні датчики лишаються під своїми `sensor_id`). Вибір найсвіжішого датчика для кожної речовини відбувається пізніше в `CsvBuilder._build_dataframe()`.





#### Чому використано певні конструкції

* **Duck typing (`hasattr(station, "to_dict")`) замість імпорту `StationData`:** `app/normalizers` залишається повністю незалежним від `app/parsers` — той самий `clean()` працює і з живими об'єктами парсера, і зі словниками, прочитаними з JSON чи створеними в тестах.
* **Явна перевірка `"value" in s` замість `s.get("value") or s.get("Value")`:** виключає класичний Python-баг, коли нульове вимірювання `0.0` сприймається як `False` і перезаписується фолбеком.
* **Відсікання `isinstance(val, bool)` у `_num()`:** у Python `bool` є підкласом `int`, тому без цієї перевірки `True`/`False` перетворювались би на `1`/`0`.
* **`_INDEX_LOOKUP` на рівні класу з `casefold()`:** обчислюється один раз при імпорті класу й забезпечує O(1) регістронезалежну нормалізацію польських міток (із коректною обробкою діакритиків на кшталт `Ł`/`ł`).
* **`INDEX_RANK = dict(INDEX_MAP)`:** створює окрему копію константи з `app/config.py`, щоб потенційна мутація в класі не зачепила інші модулі.
* **Timezone-aware парсинг у `_parse_dt()`:** naive-рядки з API GIOŚ одразу локалізуються в `Europe/Warsaw`, а рядки зі зміщенням переводяться в нього ж — це запобігає `TypeError` при відніманні від `datetime.now(self._WARSAW_TIMEZONE)`.



---

## 5. Залежності, конфігурація та крайові випадки

### Залежності та конфігурація

* **Зовнішні бібліотеки:** немає — модуль використовує лише стандартну бібліотеку Python (`datetime`, `math`, `re`, `typing`) під вимогою `requires-python = ">=3.14"` із `pyproject.toml`.
* **Змінні середовища (`.env`):** не використовуються (ні в `data_normalizer.py`, ні в `app/config.py`).
* **Константи з `app/config.py`:**
* `INDEX_MAP` — словник рангів (`"Bardzo dobry": 1` … `"Bardzo zły": 6`).
* `MAX_DATA_AGE_HOURS` (`3`) — дефолтне значення `max_sensor_age_hours`.
* `MAX_INDEX_AGE_HOURS` (`4`) — дефолтне значення `max_index_age_hours`.
* `POLAND_LAT_BOUNDS` (`(49.0, 55.0)`) та `POLAND_LON_BOUNDS` (`(14.0, 24.5)`) — включні межі для `_normalize_coords()`.
* `WARSAW_TZ` (`ZoneInfo("Europe/Warsaw")`) — часовий пояс для перевірок свіжості.
* *(Константа `TARGET_POLLUTANTS` тут **не** імпортується — фільтрація за переліком забруднювачів відбувається в `SensorParser.fetch()` та при формуванні колонок у `CsvBuilder`.)*





### Обробка помилок, свіжість і відомі крайові випадки

Мережевої логіки, таймаутів і ретраїв у цьому шарі немає (вони живуть у `app/parsers/api_parsers.py`). Натомість варто знати про такі нюанси реальної поведінки коду:

* **Розбіжність із `README.md` щодо `is_stale`:** `README.md` стверджує, ніби `DataNormalizer` відсіює прапорець `is_stale`. Насправді ні `SensorParser`, ні `DataNormalizer` такого ключа не створюють і не читають — свіжість рахується «на льоту» за різницею `now - dt`.
* **Старий індекс всередині `sensors`:** коли `index_is_fresh` стає `False`, скидаються лише поля станції (`overall_index` → `"Brak indeksu"`, `index_rank` → `None`). Вкладені `sensor["index"]` та `sensor["index_rank"]` зберігають значення, отримані з `StationData.to_dict()`.
* **Порядок перевірки типу в `_normalize_sensors()`:** виклик `sorted(raw_sensors.items(), key=lambda x: str((x[1] or {}).get(...)))` спрацьовує *до* `if not isinstance(s, dict): continue` у циклі. Якщо замість `dict` потрапить truthy-не-словник (наприклад, рядок чи число), впаде `AttributeError`.
* **Дедублікація `station_id` та колізія ключів регіонів у `clean()`:** множина `seen_ids` створюється окремо для кожного сирого ключа `raw_region`. Якщо на вхід прийдуть два ключі, що нормалізуються однаково (наприклад, `"lubelskie"` і `"LUBELSKIE"`), друга ітерація перезапише `result["LUBELSKIE"]` замість об'єднання списків, а однакова станція під різними регіонами не буде дедуплікована. Крім того, станція лишається в групі `result[region]` навіть якщо її власне поле `st["wojewodztwo"]` відрізняється від `raw_region`.
* **Немає верхньої фізичної межі концентрації:** `_normalize_sensors()` відсікає лише від'ємні значення (`val < 0`) та нескінченні/невалідні (`NaN`, `inf`). Помилковий сплеск на зразок `99999.0` пройде далі без змін.
* **Дрібниці з типами й часом:**
* Вираз `s.get("sensor_id") or raw_key` трактує `sensor_id == 0` як falsy і бере `raw_key`.
* При осінньому переводі годинника в Польщі naive-рядок дати локалізується через `.replace(tzinfo=WARSAW_TZ)` (за замовчуванням `fold=0`), що впродовж однієї години переходу може зміщувати `age` на 1 год; при серіалізації зміщення UTC знову відкидається (`"%Y-%m-%d %H:%M:%S"`).
* `math.isfinite(res)` у `_num()` для надвеликих `int` (понад межу `float`) може кинути `OverflowError`.
* Якщо `max_sensor_age_hours=None` або `max_index_age_hours=None`, вимикається лише верхня межа віку — дати з майбутнього (`age < 0`) відсікаються завжди.





---

## 6. Приклад використання

```python
from app.normalizers.data_normalizer import DataNormalizer
from app.parsers.gios_parser import GiosParser

raw_data = GiosParser().fetch_all()
normalizer = DataNormalizer(
    require_coords=True,       # відкинути станції без координат у межах Польщі
    max_sensor_age_hours=2,    # суворіший ліміт свіжості датчиків замість 3 год
)
clean_data = normalizer.clean(raw_data)

for region, stations in clean_data.items():
    print(f"{region}: {len(stations)} станцій")

```



---

## 7. Як розширювати

1. **Додати фізичні ліміти викидів для речовин:** оголоси словник верхніх порогів за кодом (окремо для кожного газу/пилу) у `app/config.py` і перевіряй їх у `_normalize_sensors()` поряд із `val < 0`. Старі споживачі продовжать отримувати той самий контракт без змін.
2. **Синхронізувати скидання індексів датчиків при застарілому `overall_index`:** якщо фронтенду знадобиться гарантовано не бачити застарілі мітки всередині `sensors`, передавай `index_is_fresh` у `_normalize_sensors()` і при `False` виставляй `"index": "Brak indeksu"` та `"index_rank": None`. Обов'язково додай тести, бо `CsvBuilder` і `BackEnd` цю зміну не зламають, а зовнішній UI змінить поведінку.
3. **Винести нові поля або прапорці через конструктор зі значенням за замовчуванням:** будь-яке нове правило фільтрації додавай у `DataNormalizer.__init__()` так, щоб виклик `DataNormalizer()` у `app/app.py` зберігав поточну поведінку. Нові ключі в словнику станції/датчика додавай адитивно (не перейменовуй ключі, які напряму індексує `CsvBuilder._build_dataframe()`).
4. **Закрити прогалину з тестами та безпечною обробкою регіонів:** створи `tests/normalizers/test_data_normalizer.py` (за прикладом інших підпапок у `tests/`), щоб зафіксувати сценарії свіжості індексу/датчиків, `raw_coords is not None` за межами Польщі, `value=0.0`, не-`dict` елементів у `raw_sensors` та злиття ключів регіонів із різним регістром у `clean()` (усі через `DataNormalizer().clean(...)` без мережі й диска).