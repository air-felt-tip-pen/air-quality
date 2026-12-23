from datetime import date, datetime
from pathlib import Path

import matplotlib
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from app.bd_work.repository import ensure_warsaw_tz
from app.config import FIGURE_DIR, INDEX_COLORS, WARSAW_TZ

DEFAULT_FIGURE_DIR = FIGURE_DIR


class AirQualityPlotter:
    """
    Class for drawing and saving air quality charts.
    """

    INDEX_COLORS = dict(INDEX_COLORS)

    def __init__(self, figure_path: str | Path = DEFAULT_FIGURE_DIR):
        """
        :param figure_path: folder path for saving chart images
        """
        self.figure_path = Path(figure_path)

    def _save_figure(self, fig: plt.Figure, filename: str) -> None:
        """
        Save a chart image safely and close it to free memory.
        :param fig: matplotlib figure object
        :param filename: output image file name
        """
        self.figure_path.mkdir(parents=True, exist_ok=True)
        final_path = self.figure_path / filename
        tmp_path = self.figure_path / f".tmp_{filename}"

        fig.tight_layout()
        fig.savefig(tmp_path, dpi=150)
        plt.close(fig)
        tmp_path.replace(final_path)

    def plot_regions(self, woj: dict, powiat: dict, code: str, hour: str) -> None:
        """
        Draw bar charts comparing the best and worst regions for one pollutant.
        :param woj: dict with best and worst voivodeship stats
        :param powiat: dict with best and worst powiat stats
        :param code: pollutant code (like 'PM10' or 'O3')
        :param hour: measurement time as string (HH:MM)
        """
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))

        for ax, title, stats in [
            (axes[0], "Województwa", woj),
            (axes[1], "Powiaty", powiat),
        ]:
            labels = [
                f"Najlepsze:\n{stats['best_name']}",
                f"Najgorsze:\n{stats['worst_name']}",
            ]
            values = [stats["best_avg"], stats["worst_avg"]]

            bars = ax.bar(labels, values, color=["#1ed66c", "#fa4e28"])
            ax.set_title(title)
            ax.set_ylabel(f"Średnia {code} [µg/m³]")

            max_val = max(values)
            top_limit = max_val * 1.25 if max_val > 0 else 10
            ax.set_ylim(0, top_limit)

            ax.grid(axis="y", alpha=0.4)
            ax.bar_label(bars, fmt="%.2f µg/m³")

        fig.suptitle(f"Najlepsze i najgorsze regiony – {code} (godz. {hour})")
        self._save_figure(fig, f"regions_{code}.png")

    def plot_index_pie(self, counts: pd.Series, hour: str) -> None:
        """
        Draw a pie chart showing how many stations have each air quality index.
        :param counts: pandas Series with station counts for each index
        :param hour: measurement time as string (HH:MM)
        """
        if counts.empty:
            return

        fig, ax = plt.subplots(figsize=(8, 5))
        colors = [self.INDEX_COLORS.get(label, "#bdc3c7") for label in counts.index]

        wedges, _, _ = ax.pie(counts.values, autopct="%1.1f%%", colors=colors)

        legend_labels = [f"{label} ({count})" for label, count in counts.items()]
        ax.legend(
            wedges,
            legend_labels,
            title="Indeks jakości",
            loc="center left",
            bbox_to_anchor=(1, 0.5),
        )
        ax.set_title(f"Rozkład stacji według indeksu GIOŚ (godz. {hour})")
        self._save_figure(fig, "index_distribution.png")

    def plot_daily_index_line(
        self,
        hourly_rows,
        filename: str = "daily_index_trend.png",
        target_date: date | None = None,
    ) -> None:
        """
        Draw an inverted line chart of average hourly air quality index (1 on top, 6 at bottom)
        on a fixed 24-hour axis (00:00–23:00) for a single calendar date.
        """
        labels = [
            "Bardzo dobry",
            "Dobry",
            "Umiarkowany",
            "Dostateczny",
            "Zły",
            "Bardzo zły",
        ]
        spans = [
            (0.8, 1.5, labels[0]),
            (1.5, 2.5, labels[1]),
            (2.5, 3.5, labels[2]),
            (3.5, 4.5, labels[3]),
            (4.5, 5.5, labels[4]),
            (5.5, 6.2, labels[5]),
        ]

        normalized_rows = [
            (ensure_warsaw_tz(row.timestamp_hour), row.avg_index)
            for row in hourly_rows
            if row.avg_index is not None
        ]

        if target_date is not None:
            chart_date = target_date
        elif normalized_rows:
            chart_date = max(ts for ts, _ in normalized_rows).date()
        else:
            chart_date = datetime.now(WARSAW_TZ).date()

        day_points: dict[int, float] = {}
        for ts, val in sorted(normalized_rows, key=lambda item: item[0]):
            if ts.date() == chart_date:
                day_points[ts.hour] = val

        fig, ax = plt.subplots(figsize=(11, 5.0))
        for low, high, label in spans:
            ax.axhspan(
                low, high, color=self.INDEX_COLORS.get(label, "#bdc3c7"), alpha=0.15
            )

        hours = list(range(24))
        ax.set_xlim(-0.5, 23.5)
        ax.set_xticks(hours)
        ax.set_xticklabels(
            [f"{h:02d}:00" for h in hours], rotation=45, ha="right", fontsize=8
        )
        ax.set_ylim(6.2, 0.8)
        ax.set_yticks([1, 2, 3, 4, 5, 6])
        ax.set_yticklabels(labels)
        ax.grid(axis="x", alpha=0.35)
        ax.set_xlabel("Godzina")
        ax.set_title(
            f"Trend średniego indeksu jakości powietrza ({chart_date.isoformat()})"
        )

        if day_points:
            x_vals = sorted(day_points.keys())
            y_vals = [day_points[h] for h in x_vals]
            if len(x_vals) == 1:
                ax.plot(
                    x_vals,
                    y_vals,
                    marker="o",
                    markersize=8,
                    linestyle="None",
                    color="#2c3e50",
                    zorder=4,
                )
            else:
                ax.plot(
                    x_vals,
                    y_vals,
                    marker="o",
                    markersize=6,
                    linewidth=2,
                    color="#2c3e50",
                    zorder=4,
                )

        self._save_figure(fig, filename)
