from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data" / "processed"
FIGURES_DIR = BASE_DIR / "reports" / "figures"

ANNUAL_FILE = DATA_DIR / "scenario_balanced_summary_by_year.csv"
REGIONAL_FILE = DATA_DIR / "scenario_comparison_by_region_2024.csv"

SCENARIOS = ["low", "reference", "upper"]

SCENARIO_NAMES = {
    "low": "Нижняя граница",
    "reference": "Опорный сценарий",
    "upper": "Верхняя граница",
}

COLORS = {
    "low": "#77AADD",
    "reference": "#4477AA",
    "upper": "#CC6677",
}


def main():
    if not ANNUAL_FILE.exists():
        raise FileNotFoundError(ANNUAL_FILE)

    if not REGIONAL_FILE.exists():
        raise FileNotFoundError(REGIONAL_FILE)

    FIGURES_DIR.mkdir(parents=True, exist_ok=True)

    annual = pd.read_csv(ANNUAL_FILE)
    regional = pd.read_csv(REGIONAL_FILE)

    # --------------------------------------------------
    # График 16. Динамика сценариев по годам.
    # --------------------------------------------------

    plot_data = annual[
        annual["scenario_id"].isin(SCENARIOS)
    ].copy()

    pivot = plot_data.pivot(
        index="year",
        columns="scenario_id",
        values="removed_three_crops_th_t",
    ).sort_index()

    fig, ax = plt.subplots(figsize=(11, 6))

    for scenario in SCENARIOS:
        values = pivot[scenario] / 1000

        ax.plot(
            pivot.index,
            values,
            marker="o",
            linewidth=2.2,
            markersize=7,
            color=COLORS[scenario],
            label=SCENARIO_NAMES[scenario],
        )

        for year, value in values.items():
            ax.annotate(
                f"{value:.1f}",
                (year, value),
                textcoords="offset points",
                xytext=(0, 8),
                ha="center",
                fontsize=8,
            )

    ax.set_title(
        "Сценарная оценка условно изымаемой массы по годам",
        fontsize=13,
        pad=15,
    )
    ax.set_xlabel("Год наблюдения")
    ax.set_ylabel("Условно изымаемая масса, млн т")
    ax.set_xticks(pivot.index)
    ax.legend(title="Сценарий")
    ax.grid(axis="y", alpha=0.3)

    subtitle = (
        "57 регионов; пшеница, подсолнечник и рапс. "
        "Наблюдения: 2015 и 2020–2024 гг.; "
        "линии соединяют только имеющиеся точки"
    )
    fig.text(0.5, 0.015, subtitle, ha="center", fontsize=9)

    fig.tight_layout(rect=[0, 0.04, 1, 1])
    fig.savefig(
        FIGURES_DIR / "16_scenario_dynamics.png",
        dpi=300,
        bbox_inches="tight",
    )
    plt.close(fig)

    # --------------------------------------------------
    # График 17. Сравнение сценариев за 2024 год.
    # --------------------------------------------------

    columns = [
        f"removed_{scenario}_th_t"
        for scenario in SCENARIOS
    ]

    totals = regional[columns].sum() / 1000
    totals.index = [
        SCENARIO_NAMES[scenario]
        for scenario in SCENARIOS
    ]

    fig, ax = plt.subplots(figsize=(9, 5))

    bars = ax.bar(
        totals.index,
        totals.values,
        color=[
            COLORS[scenario]
            for scenario in SCENARIOS
        ],
        width=0.6,
    )

    for bar, value in zip(bars, totals.values):
        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height(),
            f"{value:.2f}",
            ha="center",
            va="bottom",
            fontsize=10,
        )

    ax.set_title(
        "Сравнение сценариев изъятия за 2024 год",
        fontsize=13,
        pad=15,
    )
    ax.set_ylabel("Условно изымаемая масса, млн т")
    ax.set_xlabel("Сценарий")
    ax.set_ylim(0, max(totals.values) * 1.2)
    ax.grid(axis="y", alpha=0.3)

    fig.text(
        0.5,
        0.015,
        "67 регионов; три культуры; одинаковая выборка для сценариев",
        ha="center",
        fontsize=9,
    )

    fig.tight_layout(rect=[0, 0.04, 1, 1])
    fig.savefig(
        FIGURES_DIR / "17_scenario_comparison_2024.png",
        dpi=300,
        bbox_inches="tight",
    )
    plt.close(fig)

    # --------------------------------------------------
    # График 18. Топ-10 регионов по опорному сценарию.
    # --------------------------------------------------

    top = regional.nlargest(
        10,
        "removed_reference_th_t",
    ).sort_values("removed_reference_th_t")

    fig, ax = plt.subplots(figsize=(11, 7))

    bars = ax.barh(
        top["region"],
        top["removed_reference_th_t"] / 1000,
        color=COLORS["reference"],
    )

    for bar, value in zip(
        bars,
        top["removed_reference_th_t"] / 1000,
    ):
        ax.text(
            bar.get_width() + 0.04,
            bar.get_y() + bar.get_height() / 2,
            f"{value:.2f}",
            va="center",
            fontsize=9,
        )

    ax.set_title(
        "Топ-10 регионов по опорному сценарию, 2024 год",
        fontsize=13,
        pad=15,
    )
    ax.set_xlabel("Условно изымаемая масса, млн т")
    ax.set_ylabel("Регион")
    ax.set_xlim(
        0,
        top["removed_reference_th_t"].max() / 1000 * 1.2,
    )
    ax.grid(axis="x", alpha=0.3)

    fig.text(
        0.5,
        0.015,
        "67 регионов с полными данными по пшенице, подсолнечнику и рапсу",
        ha="center",
        fontsize=9,
    )

    fig.tight_layout(rect=[0, 0.04, 1, 1])
    fig.savefig(
        FIGURES_DIR / "18_top_regions_reference_2024.png",
        dpi=300,
        bbox_inches="tight",
    )
    plt.close(fig)

    print("=" * 65)
    print("АГРОСЦЕНАРИЙ — ВИЗУАЛИЗАЦИЯ СЦЕНАРИЕВ")
    print("=" * 65)

    print("\nСозданы графики:")
    for name in [
        "16_scenario_dynamics.png",
        "17_scenario_comparison_2024.png",
        "18_top_regions_reference_2024.png",
    ]:
        print(FIGURES_DIR / name)

    print("\nИтоги 2024 года, млн тонн:")
    print(totals.round(3).to_string())

    print("\nВизуализация завершена.")


if __name__ == "__main__":
    main()
