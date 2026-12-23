from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import patch

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from app.analytics.aq_plotter import AirQualityPlotter
from app.config import WARSAW_TZ


def test_plot_regions_creates_non_empty_png(tmp_path):
    plotter = AirQualityPlotter(tmp_path)
    woj = {
        "best_name": "LUBELSKIE",
        "best_avg": 10.0,
        "worst_name": "ŚLĄSKIE",
        "worst_avg": 45.0,
    }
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


def _capture_plot(plotter, tmp_path, rows, target_date):
    captured = {}

    def capture_and_save(fig, filename):
        ax = fig.axes[0]
        captured["ylim"] = ax.get_ylim()
        captured["yticks"] = list(ax.get_yticks())
        captured["xticks"] = list(ax.get_xticks())
        captured["xticklabels"] = [lbl.get_text() for lbl in ax.get_xticklabels()]
        captured["title"] = ax.get_title()
        captured["texts"] = [t.get_text() for t in ax.texts]
        captured["lines"] = len(ax.lines)
        final_path = tmp_path / filename
        fig.savefig(final_path, dpi=150)
        plt.close(fig)

    with patch.object(plotter, "_save_figure", side_effect=capture_and_save):
        plotter.plot_daily_index_line(rows, target_date=target_date)

    return captured


def test_plot_daily_index_line_creates_inverted_png_with_24h_axis(tmp_path):
    plotter = AirQualityPlotter(tmp_path)
    day = date(2026, 12, 23)
    rows = [
        SimpleNamespace(
            timestamp_hour=datetime(2026, 12, 23, 10, 0, tzinfo=WARSAW_TZ),
            avg_index=1.8,
        ),
        SimpleNamespace(
            timestamp_hour=datetime(2026, 12, 23, 11, 0, tzinfo=WARSAW_TZ),
            avg_index=2.6,
        ),
        SimpleNamespace(
            timestamp_hour=datetime(2026, 12, 23, 12, 0, tzinfo=WARSAW_TZ),
            avg_index=3.2,
        ),
    ]

    captured = _capture_plot(plotter, tmp_path, rows, day)
    output = tmp_path / "daily_index_trend.png"
    assert output.exists()
    assert output.stat().st_size > 0
    assert captured["ylim"][0] > captured["ylim"][1]
    assert captured["yticks"] == [1, 2, 3, 4, 5, 6]
    assert len(captured["xticks"]) == 24
    assert captured["xticklabels"][0] == "00:00"
    assert captured["xticklabels"][-1] == "23:00"
    assert "2026-12-23" in captured["title"]
    assert captured["lines"] == 1
    assert not any("Brak wystarczających danych" in t for t in captured["texts"])


def test_plot_daily_index_line_with_single_point(tmp_path):
    plotter = AirQualityPlotter(tmp_path)
    day = date(2026, 12, 23)
    rows = [
        SimpleNamespace(
            timestamp_hour=datetime(2026, 12, 23, 14, 0, tzinfo=WARSAW_TZ),
            avg_index=2.0,
        ),
    ]

    captured = _capture_plot(plotter, tmp_path, rows, day)
    output = tmp_path / "daily_index_trend.png"
    assert output.exists()
    assert output.stat().st_size > 0
    assert captured["lines"] == 1
    assert not any("Brak wystarczających danych" in t for t in captured["texts"])


def test_plot_daily_index_line_with_zero_points(tmp_path):
    plotter = AirQualityPlotter(tmp_path)
    day = date(2026, 12, 23)

    captured = _capture_plot(plotter, tmp_path, [], day)
    output = tmp_path / "daily_index_trend.png"
    assert output.exists()
    assert output.stat().st_size > 0
    assert len(captured["xticks"]) == 24
    assert captured["lines"] == 0
    assert not any("Brak wystarczających danych" in t for t in captured["texts"])
