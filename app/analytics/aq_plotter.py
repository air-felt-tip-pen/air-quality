from pathlib import Path
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

DEFAULT_FIGURE_DIR = Path(__file__).resolve().parent.parent / "data" / "figure"


class AirQualityPlotter:
    INDEX_COLORS = {
        "Bardzo dobry": "#2ecc71",
        "Dobry": "#82e0aa",
        "Umiarkowany": "#f1c40f",
        "Dostateczny": "#e67e22",
        "Zły": "#e74c3c",
        "Bardzo zły": "#8e44ad",
        "Brak indeksu": "#95a5a6",
    }

    def __init__(self, figure_path: str | Path = DEFAULT_FIGURE_DIR):
        self.figure_path = Path(figure_path)

    def _save_figure(self, fig: plt.Figure, filename: str) -> None:
        self.figure_path.mkdir(parents=True, exist_ok=True)
        fig.tight_layout()
        fig.savefig(self.figure_path / filename, dpi=150)
        plt.close(fig)

    def plot_regions(self, woj: dict, powiat: dict, code: str, hour: str) -> None:
        fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))

        for ax, title, stats in [(axes[0], "Województwa", woj), (axes[1], "Powiaty", powiat)]:

            labels = [f"Najlepsze:\n{stats['best_name']}", f"Najgorsze:\n{stats['worst_name']}"]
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