"""Create reproducible descriptive statistics and plots for AgroScenario."""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data" / "processed"
INPUT_FILE = DATA_DIR / "regional_agriculture_panel.csv"
FIGURE_DIR = BASE_DIR / "reports" / "figures"

YEARS = [2015, 2020, 2021, 2022, 2023, 2024]

CROPS = {
    "Пшеница": {
        "area": "wheat_area_total_th_ha",
        "production": "wheat_production_th_t",
        "yield_winter": "wheat_yield_winter_c_ha",
        "yield_spring": "wheat_yield_spring_c_ha",
    },
    "Подсолнечник": {
        "area": "sunflower_area_th_ha",
        "production": "sunflower_production_th_t",
        "yield": "sunflower_yield_c_ha",
    },
    "Соя": {
        "area": "soy_area_th_ha",
        "production": "soy_production_th_t",
        "yield": "soy_yield_c_ha",
    },
    "Рапс": {
        "area": "rapeseed_area_th_ha",
        "production": "rapeseed_production_th_t",
        "yield": "rapeseed_yield_c_ha",
    },
}


def require_columns(df: pd.DataFrame) -> None:
    required = {"region", "year"}
    for spec in CROPS.values():
        required.update(spec.values())
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"В датасете отсутствуют столбцы: {missing}")


def build_annual_summary(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for crop_name, spec in CROPS.items():
        for year, frame in df.groupby("year", sort=True):
            area = pd.to_numeric(frame[spec["area"]], errors="coerce")
            production = pd.to_numeric(frame[spec["production"]], errors="coerce")

            row = {
                "crop": crop_name,
                "year": int(year),
                "area_sum_reported_th_ha": area.sum(min_count=1),
                "area_reported_regions": int(area.notna().sum()),
                "area_missing_regions": int(area.isna().sum()),
                "production_sum_reported_th_t": production.sum(min_count=1),
                "production_reported_regions": int(production.notna().sum()),
                "production_missing_regions": int(production.isna().sum()),
            }

            if crop_name == "Пшеница":
                for season in ("winter", "spring"):
                    values = pd.to_numeric(frame[spec[f"yield_{season}"]], errors="coerce")
                    row[f"{season}_yield_mean_unweighted_c_ha"] = values.mean()
                    row[f"{season}_yield_median_c_ha"] = values.median()
                    row[f"{season}_yield_reported_regions"] = int(values.notna().sum())
            else:
                values = pd.to_numeric(frame[spec["yield"]], errors="coerce")
                row["yield_mean_unweighted_c_ha"] = values.mean()
                row["yield_median_c_ha"] = values.median()
                row["yield_reported_regions"] = int(values.notna().sum())

            rows.append(row)

    return pd.DataFrame(rows)


def build_missingness_by_year(df: pd.DataFrame) -> pd.DataFrame:
    metric_columns = [column for column in df.columns if column not in {"region", "year"}]
    rows = []
    for year, frame in df.groupby("year", sort=True):
        for metric in metric_columns:
            values = pd.to_numeric(frame[metric], errors="coerce")
            total = len(values)
            missing = int(values.isna().sum())
            rows.append({
                "metric": metric,
                "year": int(year),
                "total_regions": total,
                "missing_values": missing,
                "missing_percent": round(missing / total * 100, 2) if total else 0,
                "zero_values": int(values.eq(0).sum()),
                "reported_values": int(values.notna().sum()),
            })
    return pd.DataFrame(rows)


def metric_label(metric: str) -> str:
    """Возвращает понятное русское название показателя для графиков."""
    labels = {
        "wheat_area_winter_th_ha": "Пшеница: площадь озимая, тыс. га",
        "wheat_area_spring_th_ha": "Пшеница: площадь яровая, тыс. га",
        "wheat_area_total_th_ha": "Пшеница: общая площадь, тыс. га",
        "wheat_production_th_t": "Пшеница: валовой сбор, тыс. т",
        "wheat_yield_winter_c_ha": "Пшеница: урожайность озимая, ц/га",
        "wheat_yield_spring_c_ha": "Пшеница: урожайность яровая, ц/га",
        "sunflower_area_th_ha": "Подсолнечник: площадь, тыс. га",
        "sunflower_production_th_t": "Подсолнечник: валовой сбор, тыс. т",
        "sunflower_yield_c_ha": "Подсолнечник: урожайность, ц/га",
        "soy_area_th_ha": "Соя: площадь, тыс. га",
        "soy_production_th_t": "Соя: валовой сбор, тыс. т",
        "soy_yield_c_ha": "Соя: урожайность, ц/га",
        "rapeseed_area_th_ha": "Рапс: площадь, тыс. га",
        "rapeseed_production_th_t": "Рапс: валовой сбор, тыс. т",
        "rapeseed_yield_c_ha": "Рапс: урожайность, ц/га",
    }
    return labels.get(metric, metric)


def plot_missingness(missingness: pd.DataFrame, output: Path) -> None:
    """Строит тепловую карту пропусков с числовыми подписями в ячейках."""
    pivot = missingness.pivot(index="metric", columns="year", values="missing_percent")
    pivot = pivot.sort_index()
    fig_height = max(7, 0.48 * len(pivot))
    fig, ax = plt.subplots(figsize=(12, fig_height))
    values = pivot.to_numpy(dtype=float)
    vmax = max(10.0, float(np.nanmax(values)))
    image = ax.imshow(values, aspect="auto", cmap="YlOrRd", vmin=0, vmax=vmax)

    ax.set_xticks(range(len(pivot.columns)), [str(int(y)) for y in pivot.columns])
    ax.set_yticks(range(len(pivot.index)), [metric_label(name) for name in pivot.index])
    ax.set_title("Доля пропусков по показателям и годам, %")
    ax.set_xlabel("Год")
    ax.set_ylabel("Показатель")

    # Значения в ячейках позволяют читать точный процент без обращения к CSV.
    for row in range(values.shape[0]):
        for col in range(values.shape[1]):
            value = values[row, col]
            if np.isfinite(value):
                text_color = "white" if value >= vmax * 0.52 else "#222222"
                ax.text(col, row, f"{value:.1f}", ha="center", va="center",
                        color=text_color, fontsize=8)

    ax.tick_params(axis="y", labelsize=8)
    fig.colorbar(image, ax=ax, label="Пропуски, %")
    fig.tight_layout()
    fig.savefig(output, dpi=200, bbox_inches="tight")
    plt.close(fig)

def plot_production_dynamics(summary: pd.DataFrame, output: Path) -> None:
    fig, ax = plt.subplots(figsize=(11, 6))
    for crop_name, group in summary.groupby("crop", sort=False):
        group = group.sort_values("year")
        ax.plot(
            group["year"],
            group["production_sum_reported_th_t"],
            marker="o",
            linewidth=2,
            label=crop_name,
        )
    ax.set_title("Сумма опубликованных региональных значений валового сбора")
    ax.set_xlabel("Год")
    ax.set_ylabel("тыс. тонн")
    ax.set_xticks(YEARS)
    ax.grid(True, alpha=0.25)
    ax.legend(title="Культура")
    fig.text(
        0.01,
        0.01,
        "Внимание: суммы рассчитаны по опубликованным региональным значениям; покрытие различается из-за пропусков и конфиденциальности.",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(output, dpi=180, bbox_inches="tight")
    plt.close(fig)


def plot_top_regions_2024(df: pd.DataFrame, output: Path) -> None:
    """Показывает 10 регионов с наибольшим валовым сбором каждой культуры.

    Используются исходные значения в тыс. тонн без логарифмирования.
    У каждой культуры собственная шкала, поскольку объёмы существенно различаются.
    """
    frame = df.loc[df["year"].eq(2024)].copy()
    fig, axes = plt.subplots(2, 2, figsize=(15, 10))
    axes = axes.ravel()

    for ax, (crop_name, spec) in zip(axes, CROPS.items()):
        production_col = spec["production"]
        values = frame[["region", production_col]].copy()
        values[production_col] = pd.to_numeric(values[production_col], errors="coerce")
        values = values.dropna(subset=[production_col])
        values = values.loc[values[production_col] > 0]
        top = values.nlargest(10, production_col).sort_values(production_col, ascending=True)

        if top.empty:
            ax.text(0.5, 0.5, "Нет опубликованных положительных значений",
                    ha="center", va="center", transform=ax.transAxes)
            ax.set_title(crop_name)
            continue

        bars = ax.barh(top["region"], top[production_col])
        ax.bar_label(bars, fmt="%.1f", padding=3, fontsize=8)
        ax.set_title(crop_name)
        ax.set_xlabel("Валовой сбор, тыс. тонн")
        ax.set_ylabel("Регион")
        ax.grid(True, axis="x", alpha=0.25)
        ax.set_axisbelow(True)
        ax.tick_params(axis="y", labelsize=8)
        ax.margins(x=0.18)

    fig.suptitle(
        "10 регионов с наибольшим опубликованным валовым сбором по культурам, 2024 год",
        fontsize=14,
    )
    fig.text(
        0.01,
        0.01,
        "Показаны 10 наибольших положительных опубликованных значений для каждой культуры; "
        "пропуски и нули не включены. У каждого подграфика своя шкала в тыс. тонн.",
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.04, 1, 0.95))
    fig.savefig(output, dpi=200, bbox_inches="tight")
    plt.close(fig)

def plot_correlation_2024(df: pd.DataFrame, output: Path) -> pd.DataFrame:
    frame = df.loc[df["year"].eq(2024)].copy()
    feature_columns = [
        "wheat_area_total_th_ha",
        "wheat_production_th_t",
        "wheat_yield_winter_c_ha",
        "wheat_yield_spring_c_ha",
        "sunflower_area_th_ha",
        "sunflower_production_th_t",
        "sunflower_yield_c_ha",
        "soy_area_th_ha",
        "soy_production_th_t",
        "soy_yield_c_ha",
        "rapeseed_area_th_ha",
        "rapeseed_production_th_t",
        "rapeseed_yield_c_ha",
    ]
    numeric = frame[feature_columns].apply(pd.to_numeric, errors="coerce")
    correlation = numeric.corr(method="spearman", min_periods=10)
    pairwise_n = numeric.notna().astype(int).T.dot(numeric.notna().astype(int))
    pairwise_n.to_csv(DATA_DIR / "correlation_pairwise_sample_size_2024.csv", encoding="utf-8-sig")

    fig_size = max(12, 0.9 * len(correlation.columns))
    fig, ax = plt.subplots(figsize=(fig_size, fig_size - 1))
    matrix = correlation.to_numpy(dtype=float)
    image = ax.imshow(matrix, cmap="coolwarm", vmin=-1, vmax=1)
    labels = [column.replace("wheat_area_total", "Пшеница\nплощадь")
                      .replace("wheat_production", "Пшеница\nсбор")
                      .replace("wheat_yield_winter", "Пшеница\nурожайность озимая")
                      .replace("wheat_yield_spring", "Пшеница\nурожайность яровая")
                      .replace("sunflower_area", "Подсолнечник\nплощадь")
                      .replace("sunflower_production", "Подсолнечник\nсбор")
                      .replace("sunflower_yield", "Подсолнечник\nурожайность")
                      .replace("soy_area", "Соя\nплощадь")
                      .replace("soy_production", "Соя\nсбор")
                      .replace("soy_yield", "Соя\nурожайность")
                      .replace("rapeseed_area", "Рапс\nплощадь")
                      .replace("rapeseed_production", "Рапс\nсбор")
                      .replace("rapeseed_yield", "Рапс\nурожайность")
                      .replace("_th_ha", ", тыс. га")
                      .replace("_th_t", ", тыс. т")
                      .replace("_c_ha", ", ц/га")
              for column in correlation.columns]
    ax.set_xticks(range(len(labels)), labels, rotation=65, ha="right", fontsize=7)
    ax.set_yticks(range(len(labels)), labels, fontsize=7)
    ax.set_title("Корреляции Спирмена между показателями регионов, 2024")

    # Подписываем каждый коэффициент; NA означает, что парных данных недостаточно.
    for row in range(matrix.shape[0]):
        for col in range(matrix.shape[1]):
            value = matrix[row, col]
            if np.isfinite(value):
                text_color = "white" if abs(value) >= 0.55 else "#222222"
                ax.text(col, row, f"{value:.2f}", ha="center", va="center",
                        color=text_color, fontsize=7)
            else:
                ax.text(col, row, "—", ha="center", va="center",
                        color="#555555", fontsize=7)

    fig.colorbar(image, ax=ax, label="Коэффициент Спирмена (от −1 до +1)")
    fig.tight_layout()
    fig.savefig(output, dpi=180, bbox_inches="tight")
    plt.close(fig)
    return correlation


def main() -> int:
    if not INPUT_FILE.exists():
        print(f"Не найден исходный датасет: {INPUT_FILE}", file=sys.stderr)
        return 1

    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    df = pd.read_csv(INPUT_FILE, encoding="utf-8-sig")
    require_columns(df)
    df["year"] = pd.to_numeric(df["year"], errors="raise").astype(int)

    annual_summary = build_annual_summary(df)
    missingness = build_missingness_by_year(df)

    annual_path = DATA_DIR / "annual_indicators_summary.csv"
    missingness_path = DATA_DIR / "missingness_by_year.csv"
    region_2024_path = DATA_DIR / "regional_indicators_2024.csv"
    correlation_path = DATA_DIR / "correlation_spearman_2024.csv"
    pairwise_n_path = DATA_DIR / "correlation_pairwise_sample_size_2024.csv"

    annual_summary.to_csv(annual_path, index=False, encoding="utf-8-sig")
    missingness.to_csv(missingness_path, index=False, encoding="utf-8-sig")
    df.loc[df["year"].eq(2024)].sort_values("region").to_csv(
        region_2024_path, index=False, encoding="utf-8-sig"
    )

    plot_missingness(missingness, FIGURE_DIR / "01_missingness_by_year.png")
    plot_production_dynamics(annual_summary, FIGURE_DIR / "02_production_dynamics.png")
    old_third_figure = FIGURE_DIR / "03_production_distribution_2024.png"
    if old_third_figure.exists():
        old_third_figure.unlink()
    plot_top_regions_2024(df, FIGURE_DIR / "03_top_regions_by_production_2024.png")
    correlation = plot_correlation_2024(df, FIGURE_DIR / "04_correlation_spearman_2024.png")
    correlation.to_csv(correlation_path, encoding="utf-8-sig")

    print("=" * 68)
    print("АГРОСЦЕНАРИЙ — ОПИСАТЕЛЬНЫЙ АНАЛИЗ")
    print("=" * 68)
    print(f"Размер исходного датасета: {df.shape}")
    print("\nСводные показатели по годам и культурам:")
    print(annual_summary.round(3).to_string(index=False))
    print("\nСформированы таблицы:")
    for path in (annual_path, missingness_path, region_2024_path, correlation_path, pairwise_n_path):
        print(path)
    print("\nСформированы графики:")
    for path in sorted(FIGURE_DIR.glob("*.png")):
        print(path)
    print("\nАнализ завершён. Исходный датасет не изменён.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
