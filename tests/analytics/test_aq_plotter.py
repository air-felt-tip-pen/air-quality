import matplotlib
matplotlib.use("Agg")
import pandas as pd

from app.analytics.aq_plotter import AirQualityPlotter


def test_plot_regions_creates_non_empty_png(tmp_path):
    plotter = AirQualityPlotter(tmp_path)
    woj = {"best_name": "LUBELSKIE", "best_avg": 10.0, "worst_name": "ŚLĄSKIE", "worst_avg": 45.0}
    powiat = {
        "best_name": "LUBELSKIE — lubelski",
        "best_avg": 8.0,
        "worst_name": "ŚLĄSKIE — Katowice",
        "worst_avg": 50.0,
    }
    plotter.plot_regions(woj, powiat, "PM10", "12:00")

    output = tmp_path / "regions_PM10.png"
    assert output.exists()
    assert output.stat().st_size > 0
    assert not (tmp_path / ".tmp_regions_PM10.png").exists()


def test_plot_index_pie_creates_non_empty_png(tmp_path):
    plotter = AirQualityPlotter(tmp_path)
    counts = pd.Series({"Dobry": 5, "Umiarkowany": 2, "Brak indeksu": 1})
    plotter.plot_index_pie(counts, "12:00")

    output = tmp_path / "index_distribution.png"
    assert output.exists()
    assert output.stat().st_size > 0
    assert not (tmp_path / ".tmp_index_distribution.png").exists()


def test_plot_index_pie_skips_empty_series(tmp_path):
    plotter = AirQualityPlotter(tmp_path)
    plotter.plot_index_pie(pd.Series(dtype=int), "12:00")
    assert not (tmp_path / "index_distribution.png").exists()
