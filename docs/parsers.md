# `app/parsers`

## 1. Призначення (TL;DR)

`app/parsers` — це **мережевий шар збору сирих даних** про якість повітря в Польщі з офіційного REST API GIOŚ (v1). Модулі папки асинхронно витягують список станцій, вимірювання датчиків цільових забруднювачів та офіційний індекс якості повітря, керують обмеженням паралельності й ретраями, і віддають структуровані об'єкти `StationData` вище по конвеєру. Валідація свіжості даних, координат Польщі та бізнес-очищення сюди **не входять** — це зона відповідальності `app/normalizers/data_normalizer.py`.

---

## 2. Структура папки

```text
app/parsers/
├── __init__.py       # Порожній маркер пакета Python (без реекспортів)
├── api_parsers.py    # get_retry_delay(), BaseParser і 3 HTTP-парсери GIOŚ API (StationsParser, SensorParser, IndexParser)
├── gios_parser.py    # Фасад-оркестратор GiosParser: спільна сесія, семафор, групування за воєводством, таймінги й діагностика
└── station_data.py   # Контейнер-модель StationData для однієї станції з методом серіалізації to_dict()

```

Оскільки `__init__.py` порожній, споживачі імпортують класи напряму з конкретних модулів (наприклад, `from app.parsers.gios_parser import GiosParser`).

---

## 3. Взаємодія з іншим кодом (Data Flow & Вплив змін)

```mermaid
flowchart TD
    CFG["app/config.py<br/>(константи)"]
    APP["app/app.py<br/>(BackEnd.run)"]
    GP["GiosParser<br/>fetch_all / voivodeship"]
    ASYNC["_fetch_async()<br/>ClientSession + Semaphore"]
    ST["StationsParser<br/>/station/findAll"]
    GRP["Фільтр і групування<br/>за wojewodztwo"]
    SEN["SensorParser<br/>/sensors + /getData"]
    IDX["IndexParser<br/>/aqindex/getIndex"]
    SD["StationData"]
    OUT["dict[str,<br/>list[StationData]]"]
    NORM["DataNormalizer<br/>.clean()"]
    JSON["app/data/data.json"]
    CSV["CsvBuilder<br/>(data.csv)"]

    CFG --> GP
    CFG --> ST
    CFG --> SEN
    CFG --> IDX
    APP -->|"fetch_all()"| GP
    GP --> ASYNC
    ASYNC --> ST
    ST -->|"list[dict]"| GRP
    GRP -->|"по регіонах"| SEN
    GRP -->|"по регіонах"| IDX
    SEN -->|"list[dict]"| SD
    IDX -->|"dict"| SD
    SD --> OUT
    OUT -->|"data"| NORM
    NORM -->|"clean_data"| JSON
    NORM -->|"clean_data"| CSV

```

### Що приймає

* **Зовнішнє джерело:** REST API GIOŚ v1 (`GIOS_BASE_URL` = [https://api.gios.gov.pl/pjp-api/v1/rest](https://api.gios.gov.pl/pjp-api/v1/rest)) — чотири `GET`-ендпоінти з польськомовними ключами JSON:
* `/station/findAll?page={page}&size={size}` — очікує словник із ключем `"Lista stacji pomiarowych"` (`list[dict]`) та опціональним `"totalPages"` (`int`).
* `/station/sensors/{station_id}?size={SENSORS_PAGE_SIZE}` — очікує `"Lista stanowisk pomiarowych dla podanej stacji"` (`list[dict]`).
* `/data/getData/{sensor_id}` — очікує `"Lista danych pomiarowych"` (`list[dict]` із полями `"Wartość"` та `"Data"`).
* `/aqindex/getIndex/{station_id}` — очікує `dict` (із вкладеним `"AqIndex"` або плаский об'єкт) з полями `"Nazwa kategorii indeksu"`, `"Data wykonania obliczeń indeksu"` та категоріями по окремих речовинах.


* **Внутрішній виклик:**
* `app/app.py` (`BackEnd`) створює `GiosParser()` без аргументів і викликає `fetch_all()` (синхронно).
* Конструктори `BaseParser` / `GiosParser` опціонально приймають `url: str = ""` (повинен починатися з `"https://"` або бути порожнім), а `GiosParser` — ще й `max_concurrent: int = MAX_CONCURRENT_REQUESTS`.
* `GiosParser.fetch_voivodeship(wojewodztwo: str)` приймає назву регіону (у наданому коді застосунку не викликається — використовується в тестах і доступний для зовнішніх скриптів).


* **Конфігурація:** константи з `app/config.py` (детально в розділі 5).



### Що повертає і хто це споживає

1. **`GiosParser.fetch_all() -> dict[str, list[StationData]]`** (ключ — назва воєводства в оригінальному регістрі API або `"INNE"`):
* Передається з `BackEnd.run()` у `DataNormalizer.clean(data)`.
* **`GiosParser.fetch_voivodeship(wojewodztwo) -> list[StationData]`** — повертає список станцій одного регіону або `[]`.
* **`GiosParser.timings -> dict[str, float]`** — ключі `"stations_time"` і `"sensors_time"` (округлені до 2 знаків); `BackEnd.run()` зливає цей словник у власний `self.timings`.
* **`GiosParser.last_diagnostics -> dict`** — ключі `"total_stations"`, `"valid_index_count"`, `"zero_sensors_count"`, `"missing_sensors_with_index"`; використовується лише для логування всередині `GiosParser` (у наданих модулях застосунку не читається).


2. **`StationData.to_dict() -> dict`** (викликається всередині `DataNormalizer._normalize_station()`):

```python
{
    "city_id": Any,                  # з API "Identyfikator miasta"
    "station_id": Any,               # з API "Identyfikator stacji"
    "station_name": Any,             # з API "Nazwa stacji"
    "powiat": str | None,            # з API "Powiat" або None
    "wojewodztwo": str,              # з API "Województwo" або "INNE"
    "coords": {"lat": float, "lon": float} | None,
    "overall_index": str,            # назва категорії або "Brak indeksu"
    "index_calc_date": str | None,   # сирий рядок дати з API ("Data wykonania obliczeń indeksu")
    "sensors": {
        sensor_id: {
            "sensor_id": Any,        # з API "Identyfikator stanowiska" (очікується int)
            "code": str,             # очищений код речовини з TARGET_POLLUTANTS
            "name": Any,             # з API "Wskaźnik"
            "value": float | int | None,
            "date": str | None,      # рядок дати найсвіжішого non-null вимірювання
            "index": str,            # індекс речовини або "Brak indeksu" (якщо value is None)
        }
    },
}

```

Далі `DataNormalizer.clean()` додає `"index_rank"`, `"index_is_fresh"`, `"sensors_count"`, нормалізує типи, дати та регістр `"wojewodztwo"`, і передає результат у `BackEnd.save_json()` та `AirQualityAnalyzer.analyze()` → `CsvBuilder._build_dataframe()`. Чи існує зовнішній веб-шар (наприклад, Flask), який споживає `app/parsers` напряму або читає `data.json`, із наданого репозиторію не видно — у коді присутній лише бекенд-конвеєр `BackEnd`.

### На що вплине зміна типів або ключів

* **Формат повернення `GiosParser.fetch_all()` або відсутність `.to_dict()` у `StationData`:** зламає `DataNormalizer.clean()` / `_normalize_station()` (`app/normalizers/data_normalizer.py`) і `tests/parsers/test_gios_parser.py`.
* **Ключі `StationsParser.fetch()` (`"station_id"`, `"wojewodztwo"`):** зламають фільтрацію та групування в `GiosParser._fetch_async()`, виклики `fetch()` у `_fetch_station_data()`, поля `StationData` і `tests/parsers/test_api_parsers.py` / `test_gios_parser.py`.
* **Ключі `SensorParser.fetch()` (`"sensor_id"`, `"code"`, `"name"`, `"value"`, `"date"`):** зламають фільтрацію `s.get("sensor_id") is not None` у `StationData.__init__()`, прив'язку індексу за `code` і перевірку `value is not None` у `StationData.to_dict()`. У `DataNormalizer._normalize_sensors()` є запасний фолбек для старих ключів (`"Kod"`, `"Value"`, `"Data"`), але для `"name"` фолбека немає, а `"sensor_id"` при відсутності береться з ключа словника.
* **Ключі `IndexParser.fetch()` (`"overall_index"`, `"calc_date"`, `"pollutants"`):** зламають властивість `StationData.station_index` і `StationData.to_dict()` (перейменовує `"calc_date"` → `"index_calc_date"`), через що в `DataNormalizer` усі станції стануть `"Brak indeksu"` з `index_is_fresh = False`.
* **Ключі `StationData.to_dict()` (`"wojewodztwo"`, `"powiat"`, `"station_id"`, `"station_name"`, `"coords"`, `"overall_index"`, `"index_calc_date"`, `"sensors"`):** напряму зламають `DataNormalizer._normalize_station()`, а транзитивно — `CsvBuilder._build_dataframe()` (`app/analytics/csv_creator.py`), `BackEnd.run()` (`sensors_count` / `sensors` у `app/app.py`) і `AirQualityAnalyzer` (`app/analytics/analyzer.py`).
* **Приватні атрибути `GiosParser` (`_station_parser`, `_sensor_parser`, `_index_parser`) і `BaseParser._make_request()`:** напряму мокаються в `tests/parsers/test_gios_parser.py` та `tests/parsers/test_api_parsers.py`.
* **Ключі `GiosParser.timings` (`"stations_time"`, `"sensors_time"`):** не зламають `BackEnd.run()` (там `self.timings.update(...)`), але змінять структуру залогованого словника таймінгів; ці ж ключі зафіксовані в `tests/test_app.py`.



---

## 4. Детальний розбір файлів

### `app/parsers/__init__.py`

Порожній файл, який робить `app/parsers` пакетом Python і дозволяє абсолютні імпорти виду `from app.parsers.gios_parser import GiosParser`.

---

### `app/parsers/api_parsers.py`

**Роль:** інкапсулює всю HTTP-роботу з GIOŚ API — політику ретраїв, таймаутів, семафора, а також перетворення «сирих» польськомовних відповідей трьох груп ендпоінтів у внутрішні словники.

| Назва | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `get_retry_delay()` | `retry_after: str | None`, `attempt: int` | `float` (пауза в секундах) | Читає поточний UTC-час (для HTTP-date) і `random.uniform()` |
| `BaseParser.__init__()` | `url: str = ""` | — | `TypeError` (не `str`), `ValueError` (непорожній URL не з `https://`) |
| `BaseParser._make_request()` | `session`, `endpoint: str`, `timeout=REQUEST_TIMEOUT`, `semaphore=None`, `context=None` | `dict | None` (фактично результат `await response.json()`) | Не кидає мережеві/HTTP-винятки — логує (`DEBUG`/`WARNING`/`ERROR`) і повертає `None`; спить через `asyncio.sleep()` |
| `BaseParser.fetch()` *(abstract)* | `session: aiohttp.ClientSession`, `*args`, `**kwargs` | залежить від підкласу | Контракт `@abstractmethod` |
| `StationsParser.fetch()` | `session`, `semaphore=None` | `list[dict]` (станції з `city_id`, `station_id`, `station_name`, `powiat`, `wojewodztwo`, `coords`) | Кидає `ConnectionError`, `ValueError`, `TypeError` при збої або невалідній схемі будь-якої сторінки |
| `SensorParser._fetch_single_sensor()` | `session`, `sensor_meta: dict`, `semaphore=None` | `dict` (`sensor_id`, `name`, `code`, `value`, `date`) | HTTP-запит `/data/getData/{sensor_id}`; при збої повертає `value=None, date=None` |
| `SensorParser.fetch()` | `session`, `station_id: str | int | None = None`, `semaphore=None` | `list[dict]` | `ValueError("station_id is required")`; логує `WARNING` на порожній `{}`-відповіді |
| `IndexParser._get_pollutant_index()` | `raw_index: dict[str, str]`, `code: str` | `str` (категорія або `"Brak indeksu"`) | Чистий `@staticmethod` |
| `IndexParser.fetch()` | `session`, `station_id: str | int | None = None`, `semaphore=None` | `dict` (`overall_index`, `calc_date`, `pollutants`) | `ValueError("station_id is required")`; при не-`dict` відповіді повертає fallback з порожнім `pollutants: {}` |

#### Як працює під капотом

* **Розрахунок затримки (`get_retry_delay`):** якщо заголовок `Retry-After` присутній, спочатку парситься як число секунд (`float`), а якщо `ValueError` — як HTTP-date через `email.utils.parsedate_to_datetime()` (наївну дату вважає UTC). Значення обрізається в діапазоні `[0.0, 30.0]` секунд. Якщо заголовок відсутній або невалідний — експоненційний backoff: `min(RETRY_BASE_DELAY * (2 ** attempt), RETRY_MAX_DELAY) + random.uniform(0.0, 0.25)` (тобто базово `0.5 → 1.0 → 2.0` с із розкидом до `+0.25` с, максимум `8.25` с).
* **Цикл ретраїв (`BaseParser._make_request`):** виконує до `MAX_REQUEST_RETRIES + 1` спроб (зараз 4). На `200` одразу повертає JSON. На `400` пише в `DEBUG` і не повторює запит. На `429` і `5xx` зчитує `Retry-After` і йде на повтор; на решті кодів (наприклад `403`, `404`) пише `WARNING` і зупиняється. Перехоплює `(asyncio.TimeoutError, aiohttp.ClientError, ValueError)` — зокрема й битий JSON — і повторює спробу.
* **Пагінація та дедуплікація (`StationsParser.fetch`):** іде циклом `page = 0, 1, ...` із `size = STATIONS_PAGE_SIZE` (`500`). Зупиняється лише за однією з трьох умов: прийшов порожній список, `totalPages is not None and page + 1 >= totalPages`, або `len(raw_stations) < size`. Дублікати за `"Identyfikator stacji"` відкидаються через `seen_ids` (залишається перше входження; записи з `station_id is None` не дедуплікуються тут і проходять далі).
* **Фільтрація до запиту і вибір «останнього» значення (`SensorParser`):** у `fetch()` список датчиків одразу фільтрується за `(s.get("Wskaźnik - kod") or "").strip() in TARGET_POLLUTANTS` і `s.get("Identyfikator stanowiska") is not None` — це не дає спамити API запитами для CO, NO, C6H6 та інших нецільових сенсорів. У `_fetch_single_sensor()` відсіюються записи з `Wartość is None` (але `0` / `0.0` зберігаються!), після чого останній замір обирається через `max(valid_data, key=lambda m: m.get("Data") or "", default=None)` — тобто звичайним лексикографічним порівнянням рядків.
* **Обробка описки API (`IndexParser`):** `_get_pollutant_index()` перевіряє два варіанти ключа — правильний польський `"Nazwa kategorii indeksu dla wskaźnika {code}"` (`ź`) і реальний варіант з опискою GIOŚ `"Nazwa kategorii indeksu dla wskażnika {code}"` (`ż`), а `raw_index = data.get("AqIndex") or data` підтримує як загорнуту, так і пласку структуру відповіді.



#### Чому використано певні конструкції

* **Вихід із `async with limiter:` перед `await asyncio.sleep(delay)`:** ключова оптимізація. Під час очікування ретраю слот `asyncio.Semaphore` повертається іншим корутинам, тож одна «пригальмована» станція з `429` не блокує пул паралельних запитів.
* **`contextlib.nullcontext()`:** дозволяє використовувати єдиний `async with limiter:` незалежно від того, передали семафор чи викликають парсер поодинці в тестах.
* **Асиметрія обробки помилок:** `StationsParser` кидає винятки, бо без повного списку станцій запуск безглуздий і не можна мовчки віддати обрізаний зріз країни; `SensorParser` і `IndexParser` деградують локально, щоб збій одного датчика не зірвав збір по решті ~280+ станцій.
* **`powiat=None` проти `wojewodztwo="INNE"`:** для відсутнього повіту ставиться `None`, щоб станції без повіту не зливалися в одну фейкову групу `"Inne"` в аналітиці, а `"INNE"` для воєводства лишається рядковим ключем групування в `GiosParser` (`AirQualityAnalyzer` відсіює `"inne"` окремо).
* **`ABC` + `@abstractmethod`:** задає єдиний контракт `fetch()` для всіх ендпоінт-парсерів і прибирає дублювання валідації URL та HTTP-логіки.



---

### `app/parsers/gios_parser.py`

**Роль:** фасад і координатор усього парсингу — об'єднує `StationsParser`, `SensorParser` та `IndexParser`, керує життєвим циклом `aiohttp.ClientSession` і `asyncio.Semaphore`, групує результати за воєводством і збирає метрики часу й діагностику.

| Назва | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `GiosParser.__init__()` | `url: str = ""`, `max_concurrent: int = MAX_CONCURRENT_REQUESTS` | — | Ініціалізує 3 підпарсери (`TypeError`/`ValueError` для кривого `url`), `self._data`, `self.timings`, `self.last_diagnostics` |
| `_fetch_station_data()` | `session`, `station: dict`, `semaphore` | `StationData` | Паралельно запускає `SensorParser.fetch` і `IndexParser.fetch` через `asyncio.gather()` |
| `_fetch_async()` | `wojewodztwo: str | None = None` | `dict[str, list[StationData]]` | Відкриває `ClientSession`, оновлює `self.timings`, `self._data` і `self.last_diagnostics`, логує діагностику |
| `_log_diagnostics()` | `result: dict[str, list[StationData]]` | `dict` | Записує `self.last_diagnostics`, логує `INFO` та (за потреби) `WARNING` |
| `fetch_all()` | — | `dict[str, list[StationData]]` | Запускає `asyncio.run(self._fetch_async())`; перезаписує `self._data` |
| `fetch_voivodeship()` | `wojewodztwo: str` | `list[StationData]` | Запускає `asyncio.run(self._fetch_async(wojewodztwo=...))`; **доповнює** `self._data` через `.update()` |
| `get_data()` | — | `dict[str, list[StationData]]` | Повертає `deepcopy(self._data)` |

#### Як працює під капотом

1. У `_fetch_async()` створюється `asyncio.Semaphore(self.max_concurrent)` і одна спільна `aiohttp.ClientSession()` на весь прогін.
2. Першим етапом завантажуються всі станції (`stations_time`). Якщо передано `wojewodztwo`, список фільтрується **точним регістронезалежним збігом** (`st["wojewodztwo"].casefold() == wojewodztwo.strip().casefold()`), що виключає помилкові збіги за підрядком (наприклад, `"lub"` не зачепить одночасно `LUBELSKIE` та `LUBUSKIE`).
3. Станції групуються в `grouped` за сирим значенням `st["wojewodztwo"]`. Далі цикл `for woj, stations_in_woj in grouped.items():` виконує `await asyncio.gather(*tasks)` **по черзі для кожного воєводства** (у межах регіону станції, датчики та індекси тягнуться паралельно з лімітом семафора). Час цього етапу зберігається в `sensors_time`.
4. Оновлення кешу залежить від режиму: `wojewodztwo is None` повністю замінює `self._data`, а точковий запит викликає `self._data.update(result)` (старі воєводства зберігаються). Водночас `_log_diagnostics(result)` рахує статистику саме по поточному `result`, а не по всьому `self._data`.
5. `fetch_voivodeship()` додатково пробігає повернутий словник через `.casefold()`, щоб віддати список саме запитаного регіону незалежно від попереднього стану `self._data`.
6. `_log_diagnostics()` фіксує `missing_sensors_with_index` — ID станцій, у яких є активний `overall_index != "Brak indeksu"`, але `len(st.sensors) == 0`, і виводить їх у `WARNING`.



#### Чому використано певні конструкції

* **`asyncio.Semaphore` створюється всередині `_fetch_async()`, а не в `__init__()`:** кожен виклик `asyncio.run()` створює новий event loop; семафор, створений у конструкторі або в іншому циклі, прив'язався б до неактивного лупа.
* **Єдина `aiohttp.ClientSession` на прогін:** перевикористання HTTP-з'єднань (keep-alive) замість відкриття сотень окремих сесій.
* **`deepcopy(self._data)` у `get_data()`:** гарантує, що зовнішній код не зіпсує внутрішній кеш, модифікуючи вкладені списки, `StationData.sensors` чи словник `coords`.
* **Патерн «Фасад» + синхронні обгортки `fetch_all()` / `fetch_voivodeship()`:** приховує `asyncio` і три підпарсери від `BackEnd`, дозволяючи викликати весь конвеєр як звичайний синхронний метод (але обмежує використання всередині вже запущеного event loop — див. розділ 5).



---

### `app/parsers/station_data.py`

**Роль:** легка модель даних однієї станції, яка зводить докупи метадані станції, список датчиків і офіційний індекс GIOŚ та формує єдиний словник для подальшої нормалізації.

| Назва | Вхідні дані | Вихідні дані | Винятки / побічні ефекти |
| --- | --- | --- | --- |
| `StationData.__init__()` | `station: dict`, `sensors: list[dict]`, `aq_index: dict | None = None` | — | Відкидає датчики з `sensor_id is None`; зберігає `self.sensors: dict[int, dict]` |
| `station_index` *(property)* | — | `str` (`overall_index` або `"Brak indeksu"`) | Немає |
| `to_dict()` | — | `dict` (див. схему в розділі 3) | Не мутує `self.sensors` — збирає новий словник `individual` |

*(Також клас надає read-only `@property` для `city_id`, `station_id`, `station_name`, `powiat`, `wojewodztwo`, `coords` і прості `__str__`/`__repr__`.)*

#### Як працює під капотом

* У `__init__()` список `sensors` індексується за `s["sensor_id"]` — це захищає від втрати даних, якщо на одній станції стоять два датчики з однаковим `code` (наприклад, два `PM10`). Пізніше `CsvBuilder._build_dataframe()` обирає з них найсвіжіший за `date`.
* У `to_dict()` поле `"index"` для кожного датчика береться з `self._aq_index.get("pollutants", {}).get(code, "Brak indeksu")`, але **лише якщо `value is not None`**. Датчики без значення гарантовано отримують `"Brak indeksu"`, а нульове вимірювання (`0.0`) залишається зі своїм індексом.
* Поле `"calc_date"` із `IndexParser` тут перейменовується на `"index_calc_date"` для контракту `DataNormalizer`.
* Тип ключів `sensor_id` зберігається таким, яким прийшов із `SensorParser` (примусове приведення до `int` відбувається лише в `DataNormalizer._normalize_sensors()`).



#### Чому використано певні конструкції

* **Read-only `@property` для метаданих станції** (замість публічних полів): захищає ідентифікатори й назви від випадкового перезапису на наступних кроках; при цьому `self.sensors` відкритий для читання (наприклад, у `GiosParser._log_diagnostics()`).
* **Відсутність дублювання нормалізації:** клас навмисно не містить рангів індексів (`index_rank`), перевірок свіжості (`index_is_fresh`) чи меж Польщі — ці правила зосереджені в одному місці (`DataNormalizer`).



---

## 5. Залежності, конфігурація та крайові випадки

### Залежності та конфігурація

Зовнішні залежності (з `pyproject.toml`): `Python >=3.14`, `aiohttp >=3.14.5`; решта імпортів — стандартна бібліотека (`abc`, `asyncio`, `contextlib`, `copy`, `datetime`, `email.utils`, `logging`, `random`, `time`).

**Файл `.env` у цій папці та в `app/config.py` не використовується** — усі параметри задані константами в `app/config.py`:

| Константа (`app/config.py`) | Значення | Де використовується |
| --- | --- | --- |
| `GIOS_BASE_URL` | `"[https://api.gios.gov.pl/pjp-api/v1/rest](https://api.gios.gov.pl/pjp-api/v1/rest)"` | Дефолтний URL у `BaseParser.__init__()` |
| `TARGET_POLLUTANTS` | `("PM10", "PM2.5", "O3", "NO2", "SO2")` | Фільтр датчиків у `SensorParser.fetch()` і набір ключів у `IndexParser.fetch()` |
| `REQUEST_TIMEOUT` | `8` (с) | `aiohttp.ClientTimeout(total=timeout)` у `BaseParser._make_request()` |
| `MAX_REQUEST_RETRIES` | `3` | Кількість повторів після першої невдалої спроби (разом до 4 спроб) |
| `RETRY_BASE_DELAY` | `0.5` (с) | База експоненційного backoff у `get_retry_delay()` |
| `RETRY_MAX_DELAY` | `8.0` (с) | Верхня межа backoff без урахування джитеру `+0..0.25` с |
| `MAX_CONCURRENT_REQUESTS` | `25` | Ліміт `asyncio.Semaphore` у `GiosParser` |
| `STATIONS_PAGE_SIZE` | `500` | Параметр `size` для `/station/findAll` |
| `SENSORS_PAGE_SIZE` | `500` | Параметр `size` для `/station/sensors/{station_id}` |

`WARSAW_TZ`, `MAX_DATA_AGE_HOURS`, `MAX_INDEX_AGE_HOURS`, `INDEX_MAP`, `INDEX_COLORS`, `POLAND_LAT_BOUNDS`, `POLAND_LON_BOUNDS` у `app/parsers/` **не імпортуються**.

### Таймаути, ретраї, перевірки свіжості та реальні крайові випадки

* **Розбіжність із `README.md`:** у `README.md` досі згадана перевірка актуальності `is_stale` за `Europe/Warsaw` у `SensorParser`, але в реальному коді `app/parsers/` поля `is_stale` і перевірки віку даних **відсутні**. Уся перевірка свіжості (`MAX_DATA_AGE_HOURS`, `MAX_INDEX_AGE_HOURS`, відкидання майбутніх дат) виконується пізніше в `DataNormalizer`.
* **Різниця стель затримки:** `RETRY_MAX_DELAY = 8.0` обмежує лише експоненційний backoff (разом із джитером — до `8.25` с). Заголовок `Retry-After` обмежується захардкодженою стелею `30.0` с у `get_retry_delay()`.
* **Таймаут на одну спробу:** `REQUEST_TIMEOUT = 8` застосовується до кожної окремої спроби, тому один «завислий» запит із 3 ретраями та паузами може сумарно тривати значно довше за 8 секунд.
* **Порівняння дат як рядків:** `SensorParser._fetch_single_sensor()` знаходить останнє вимірювання через `max(..., key=lambda m: m.get("Data") or "")`. Це працює лише поки API повертає дати в лексикографічно сортованому форматі (як `"YYYY-MM-DD HH:MM:SS"`) в одному часовому поясі.
* **Відсутність пагінації для датчиків станції:** на відміну від `StationsParser`, `SensorParser.fetch()` робить один запит із `?size=500`. Якщо на станції колись з'явиться >500 датчиків, хвіст списку не довантажиться.
* **Послідовний обхід воєводств:** цикл `for woj, stations_in_woj in grouped.items():` у `GiosParser._fetch_async()` чекає завершення всіх станцій одного воєводства перед стартом наступного, що трохи збільшує час очікування наприкінці малих батчів (хоча і стримує пікову кількість корутин).
* **Виклик з async-контексту:** `fetch_all()` і `fetch_voivodeship()` використовують `asyncio.run()`, тому виклик із середини вже активного event loop (наприклад, async-ендпоінта вебфреймворку) кине `RuntimeError`.
* **Координати та `station_id=None`:** `StationsParser._parse_coords()` перевіряє лише конвертацію в `float` (без `math.isfinite()` і меж Польщі — це перевіряє `DataNormalizer`), а `StationsParser.fetch()` не відкидає записи з `station_id is None`.
* **Регістр ключів воєводства:** `GiosParser` групує за сирим рядком `st["wojewodztwo"]` (нормалізація до `.upper()` і `.strip()` відбувається в `DataNormalizer`). Якщо API поверне `"LUBELSKIE"` і `"Lubelskie"`, у `GiosParser` вони стануть двома різними ключами, а `fetch_voivodeship()` поверне лише перший збіг.
* **Кастомний `TCPConnector` не задається:** `aiohttp.ClientSession()` використовує дефолтні налаштування конектора; реальний троттлінг у коді тримається лише на `asyncio.Semaphore(self.max_concurrent)`.



---

## 6. Приклад використання

```python
from app.parsers.gios_parser import GiosParser

parser = GiosParser(max_concurrent=15)

# Уся Польща: dict[str, list[StationData]]
all_data = parser.fetch_all()
print(parser.timings, parser.last_diagnostics["total_stations"])

# Одне воєводство (точний регістронезалежний збіг): list[StationData]
lubelskie = parser.fetch_voivodeship("lubelskie")
if lubelskie:
    first_station = lubelskie[0].to_dict()
    print(first_station["station_name"], first_station["overall_index"])

```

---

## 7. Як розширювати

1. **Додати новий ендпоінт GIOŚ (наприклад, метадані міста чи архівні заміри):** успадкуйте клас від `BaseParser` в `api_parsers.py`, реалізуйте `async def fetch(self, session, ..., semaphore=None)` через `self._make_request(..., context=...)` і підключіть його в `GiosParser.__init__()` та `_fetch_station_data()` — логіка URL, таймаутів, семафора і ретраїв підхопиться автоматично.
2. **Додати новий забруднювач (наприклад, `"CO"`):** оновіть `TARGET_POLLUTANTS` в `app/config.py` — `SensorParser` і `IndexParser` підхоплять його без правок у `app/parsers/`. Обов'язково перевірте споживачів далі по конвеєру (`CsvBuilder`, `AirQualityAnalyzer`, `app/bd_work/models.py` і `POLLUTANT_THRESHOLDS` у `app/bd_work/repository.py`), оскільки частина колонок БД зараз прив'язана до фіксованого списку з 5 речовин.
3. **Інтегрувати парсер в async-код (вебсервер або планувальник):** замість того щоб ламати синхронні `fetch_all()` / `fetch_voivodeship()` (від яких залежить `BackEnd.run()` і тести), додайте публічні обгортки `fetch_all_async()` та `fetch_voivodeship_async()`, які делегуватимуть у вже наявний `_fetch_async()`.
4. **Посилити стійкість пагінації та вимірювань:** якщо API почне повертати >500 датчиків на станцію або нестандартний формат дат, додайте цикл пагінації в `SensorParser.fetch()` за аналогією з `StationsParser.fetch()` і замініть рядкове порівняння `m.get("Data")` у `_fetch_single_sensor()` на парсинг через `datetime.fromisoformat()`, не змінюючи вихідний формат словника `StationData.to_dict()`.