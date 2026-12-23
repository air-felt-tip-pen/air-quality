import pandas as pd

from app.analytics.analyzer import AirQualityAnalyzer


def test_find_best_and_worst_excludes_none_and_inne(tmp_path):
    analyzer = AirQualityAnalyzer(tmp_path)
    analyzer.data = pd.DataFrame(
        [
            {"wojewodztwo": "LUBELSKIE", "powiat": None, "PM10": 1.0},
            {"wojewodztwo": "LUBELSKIE", "powiat": "Inne", "PM10": 2.0},
            {"wojewodztwo": "INNE", "powiat": "Lublin", "PM10": 100.0},
            {"wojewodztwo": "LUBELSKIE", "powiat": "Puławy", "PM10": 10.0},
            {"wojewodztwo": "MAZOWIECKIE", "powiat": "Warszawa", "PM10": 30.0},
        ]
    )
    stats = analyzer.find_best_and_worst(["wojewodztwo", "powiat"], "PM10")
    assert stats == {
        "best_name": "LUBELSKIE — Puławy",
        "best_avg": 10.0,
        "worst_name": "MAZOWIECKIE — Warszawa",
        "worst_avg": 30.0,
    }


def test_find_best_and_worst_keeps_same_powiat_name_in_different_voivodeships(tmp_path):
    analyzer = AirQualityAnalyzer(tmp_path)
    analyzer.data = pd.DataFrame(
        [
            {"wojewodztwo": "MAZOWIECKIE", "powiat": "bielski", "PM10": 5.0},
            {"wojewodztwo": "ŚLĄSKIE", "powiat": "bielski", "PM10": 40.0},
        ]
    )
    stats = analyzer.find_best_and_worst(["wojewodztwo", "powiat"], "PM10")
    assert stats["best_name"] == "MAZOWIECKIE — bielski"
    assert stats["best_avg"] == 5.0
    assert stats["worst_name"] == "ŚLĄSKIE — bielski"
    assert stats["worst_avg"] == 40.0


def test_find_best_and_worst_by_voivodeship(tmp_path):
    analyzer = AirQualityAnalyzer(tmp_path)
    analyzer.data = pd.DataFrame(
        [
            {"wojewodztwo": "LUBELSKIE", "PM10": 10.0},
            {"wojewodztwo": "LUBELSKIE", "PM10": 20.0},
            {"wojewodztwo": "MAZOWIECKIE", "PM10": 50.0},
        ]
    )
    stats = analyzer.find_best_and_worst("wojewodztwo", "PM10")
    assert stats == {
        "best_name": "LUBELSKIE",
        "best_avg": 15.0,
        "worst_name": "MAZOWIECKIE",
        "worst_avg": 50.0,
    }


def test_build_summary_stats_empty_dataframe(tmp_path):
    analyzer = AirQualityAnalyzer(tmp_path)
    assert analyzer._build_summary_stats() == {}
    assert analyzer.analyze({}) == {}


def test_build_summary_stats_computes_expected_fields(tmp_path):
    analyzer = AirQualityAnalyzer(tmp_path)
    analyzer.data = pd.DataFrame(
        [
            {
                "wojewodztwo": "LUBELSKIE",
                "powiat": "lubelski",
                "PM10": 12.0,
                "index_rank": 1,
            },
            {
                "wojewodztwo": "MAZOWIECKIE",
                "powiat": "Warszawa",
                "PM10": 28.0,
                "index_rank": 3,
            },
        ]
    )
    summary = analyzer._build_summary_stats()
    assert summary["best_voivodeship"] == "LUBELSKIE"
    assert summary["best_voivodeship_pm10"] == 12.0
    assert summary["worst_voivodeship"] == "MAZOWIECKIE"
    assert summary["worst_voivodeship_pm10"] == 28.0
    assert summary["best_powiat"] == "LUBELSKIE — lubelski"
    assert summary["worst_powiat"] == "MAZOWIECKIE — Warszawa"
    assert summary["avg_poland_pm10"] == 20.0
    assert summary["avg_index_rank"] == 2.0
