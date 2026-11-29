import json
from pathlib import Path
from time import perf_counter
from parsers.gios_parser import GiosParser
from normalizers.data_normalizer import DataNormalizer
from analytics.analyzer import AirQualityAnalyzer
from pprint import pprint

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DATA_FILE = DATA_DIR / "data.json"


def save_json(data: dict):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as outfile:
        json.dump(
            data,
            outfile,
            indent=4,
            ensure_ascii=False
        )


def main():
    parser = GiosParser()

    print("Start parsing...")
    start = perf_counter()
    parser.fetch_all()
    data = parser.get_data()
    parse_time = perf_counter() - start
    print(f"Parsing finished in {parse_time:.2f}s.")

    print("\n\n")
    print("Start cleaning...")
    start = perf_counter()
    normalizer = DataNormalizer()
    clean_data = normalizer.clean(data)
    print("Cleaning finished in {:.2f}s.".format(perf_counter() - start))


    print("\n\n")
    print("Start dumping to JSON...")
    start = perf_counter()
    save_json(clean_data)
    print("Dumping finished in {:.2f}s.".format(perf_counter() - start))


    print("\n\n")
    print("Start analyzing...")
    start = perf_counter()
    analyzer = AirQualityAnalyzer(DATA_DIR)
    analyzer.analyze(clean_data)
    print("End analyzing in {:.2f}s.".format(perf_counter() - start))

    print("\n")
    print("Analyzer info:")
    pprint(analyzer.info)



if __name__ == "__main__":
    main()