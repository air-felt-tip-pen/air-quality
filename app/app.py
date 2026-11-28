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
    print(f"Start dumping to JSON...")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(DATA_FILE, "w", encoding="utf-8") as outfile:
        json.dump(
            data,
            outfile,
            indent=4,
            ensure_ascii=False
        )

    print("Dumping finished...")


def main():
    parser = GiosParser()

    print("Start parsing...")
    start = perf_counter()
    parser.fetch_all()
    data = parser.get_data()
    parse_time = perf_counter() - start
    print(f"Parsing finished in {parse_time:.2f}s.")

    print()
    print(len(data))
    pprint(data["LUBELSKIE"][1])
    print("\n\n")

    normalizer = DataNormalizer()
    clean_data = normalizer.clean(data)

    save_json(clean_data)

    print("\n\n")
    print("Start analyzing...")
    analyzer = AirQualityAnalyzer(DATA_DIR)
    analyzer.analyze(clean_data)
    print("End analyzing")



if __name__ == "__main__":
    main()