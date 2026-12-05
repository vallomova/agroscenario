#!/usr/bin/env python3
"""Build regional screening rankings and figures for AgroScenario.

The input residue estimates are coefficient-based screening estimates, not
measurements of collected or sustainably removable biomass. Crop-specific
rankings use all regions with a published estimate for that crop. The combined
four-crop ranking uses complete cases only, so regions are compared on the same
set of four crop components.
"""
from __future__ import annotations

from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_FILE = BASE_DIR / "data" / "processed" / "residue_potential_by_region_year.csv"
OUTPUT_DIR = BASE_DIR / "data" / "processed"
FIGURE_DIR = BASE_DIR / "reports" / "figures"
REPORT_DIR = BASE_DIR / "docs" / "research"
TARGET_YEAR = 2024

CROP_COLUMNS = {
    "Пшеница": "wheat_dry_residue_base_th_t",
    "Подсолнечник": "sunflower_dry_residue_est_th_t",
    "Соя": "soy_dry_residue_est_th_t",
    "Рапс": "rapeseed_dry_residue_proxy_th_t",
}
TOTAL_COLUMNS = {
    "low": "total_dry_residue_low_th_t",
    "base": "total_dry_residue_base_th_t",
    "high": "total_dry_residue_high_th_t",
}


def require_columns(df: pd.DataFrame, required: list[str]) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"В исходном файле отсутствуют столбцы: {missing}")


def load_data() -> pd.DataFrame:
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Не найден файл расчётов: {INPUT_FILE}")
    df = pd.read_csv(INPUT_FILE)
    required = ["region", "year", *CROP_COLUMNS.values(), *TOTAL_COLUMNS.values()]
    require_columns(df, required)
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    for col in [*CROP_COLUMNS.values(), *TOTAL_COLUMNS.values()]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def build_outputs(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    year_df = df.loc[df["year"] == TARGET_YEAR].copy()
    if year_df.empty:
        raise ValueError(f"В расчётном файле нет наблюдений за {TARGET_YEAR} год")

    # Per-crop rankings: each crop uses all regions with a published estimate.
    crop_rows: list[pd.DataFrame] = []
    coverage_rows: list[dict[str, object]] = []
    for crop_name, column in CROP_COLUMNS.items():
        values = year_df[["region", column]].dropna().copy()
        values = values.sort_values(column, ascending=False).reset_index(drop=True)
        values.insert(0, "rank", np.arange(1, len(values) + 1))
        values.insert(1, "crop", crop_name)
        values = values.rename(columns={column: "estimated_dry_residue_th_t"})
        crop_rows.append(values)
        coverage_rows.append({
            "indicator": crop_name,
            "available_regions": int(year_df[column].notna().sum()),
            "missing_regions": int(year_df[column].isna().sum()),
            "zero_regions": int((year_df[column] == 0).sum()),
            "rank_basis": "All regions with a published value for this crop",
        })

    crop_ranking = pd.concat(crop_rows, ignore_index=True)

    # Combined ranking is restricted to territories with all four crop estimates.
    complete_mask = year_df[list(CROP_COLUMNS.values())].notna().all(axis=1)
    complete = year_df.loc[complete_mask].copy()
    if complete.empty:
        raise ValueError("Нет территорий с полными данными по всем четырём культурам")

    complete = complete[["region", *CROP_COLUMNS.values(), *TOTAL_COLUMNS.values()]].copy()
    complete["rank_base"] = complete[TOTAL_COLUMNS["base"]].rank(method="min", ascending=False).astype(int)
    complete["rank_low"] = complete[TOTAL_COLUMNS["low"]].rank(method="min", ascending=False).astype(int)
    complete["rank_high"] = complete[TOTAL_COLUMNS["high"]].rank(method="min", ascending=False).astype(int)
    complete["rank_range_min"] = complete[["rank_low", "rank_base", "rank_high"]].min(axis=1)
    complete["rank_range_max"] = complete[["rank_low", "rank_base", "rank_high"]].max(axis=1)
    complete = complete.sort_values(TOTAL_COLUMNS["base"], ascending=False).reset_index(drop=True)

    coverage_rows.append({
        "indicator": "Общий итог по четырём культурам",
        "available_regions": int(complete_mask.sum()),
        "missing_regions": int((~complete_mask).sum()),
        "zero_regions": np.nan,
        "rank_basis": "Only regions with non-missing values for all four crops",
    })
    coverage = pd.DataFrame(coverage_rows)
    return complete, crop_ranking, coverage


def make_figures(complete: pd.DataFrame, crop_ranking: pd.DataFrame) -> None:
    FIGURE_DIR.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", font_scale=0.9)

    # 05: Combined ranking for common complete-case sample.
    top = complete.head(15).sort_values(TOTAL_COLUMNS["base"], ascending=True)
    fig, ax = plt.subplots(figsize=(12, 8))
    bars = ax.barh(top["region"], top[TOTAL_COLUMNS["base"]], color="#367DA8")
    ax.bar_label(bars, labels=[f"{v:,.1f}".replace(",", " ") for v in top[TOTAL_COLUMNS["base"]]], padding=3, fontsize=8)
    ax.set_title(f"15 территорий с наибольшей расчётной массой остатков, {TARGET_YEAR}\n(только территории с данными по всем четырём культурам)")
    ax.set_xlabel("Расчётная сухая масса, тыс. тонн")
    ax.set_ylabel("Территория")
    ax.margins(x=0.16)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "05_total_residue_top_regions_2024.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # 06: Crop-specific top ten; sample can differ between crops.
    fig, axes = plt.subplots(2, 2, figsize=(16, 11))
    for ax, (crop_name, col) in zip(axes.flat, CROP_COLUMNS.items()):
        crop_top = crop_ranking.loc[crop_ranking["crop"] == crop_name].head(10).sort_values(
            "estimated_dry_residue_th_t", ascending=True
        )
        bars = ax.barh(crop_top["region"], crop_top["estimated_dry_residue_th_t"], color="#4E9674")
        ax.bar_label(bars, labels=[f"{v:,.1f}".replace(",", " ") for v in crop_top["estimated_dry_residue_th_t"]], padding=3, fontsize=8)
        ax.set_title(crop_name)
        ax.set_xlabel("Тысяч тонн сухих остатков")
        ax.set_ylabel("")
        ax.margins(x=0.18)
    fig.suptitle(f"10 территорий с наибольшими оценками по каждой культуре, {TARGET_YEAR}\n(по всем территориям с опубликованным значением соответствующей культуры)", y=1.02, fontsize=14)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "06_crop_residue_top_regions_2024.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # 07: Composition of estimated residues among top 15 complete-case territories.
    top_comp = complete.head(15).copy()
    component_cols = list(CROP_COLUMNS.values())
    comp = top_comp.set_index("region")[component_cols]
    comp.columns = list(CROP_COLUMNS.keys())
    shares = comp.div(comp.sum(axis=1), axis=0).mul(100).fillna(0)
    shares = shares.loc[top_comp.sort_values(TOTAL_COLUMNS["base"], ascending=True)["region"]]
    fig, ax = plt.subplots(figsize=(13, 8))
    shares.plot(kind="barh", stacked=True, ax=ax, width=0.78)
    ax.set_title(f"Структура расчётной массы растительных остатков в 15 ведущих территориях, {TARGET_YEAR}")
    ax.set_xlabel("Доля в общей расчётной массе, %")
    ax.set_ylabel("Территория")
    ax.legend(title="Культура", bbox_to_anchor=(1.02, 1), loc="upper left")
    ax.set_xlim(0, 100)
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "07_residue_composition_top_regions_2024.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    # 08: Sensitivity of the combined total to the wheat coefficient range.
    sens = complete.head(15).sort_values(TOTAL_COLUMNS["base"], ascending=True)
    fig, ax = plt.subplots(figsize=(12, 8))
    y = np.arange(len(sens))
    low = sens[TOTAL_COLUMNS["low"]].to_numpy()
    base = sens[TOTAL_COLUMNS["base"]].to_numpy()
    high = sens[TOTAL_COLUMNS["high"]].to_numpy()
    ax.hlines(y, low, high, color="#8AA6B8", linewidth=3, label="Диапазон коэффициента пшеницы")
    ax.scatter(base, y, color="#C65D36", s=45, zorder=3, label="Базовый сценарий")
    ax.set_yticks(y, sens["region"])
    ax.set_title(f"Чувствительность общей оценки к коэффициенту пшеницы, {TARGET_YEAR}")
    ax.set_xlabel("Расчётная сухая масса, тыс. тонн")
    ax.set_ylabel("Территория")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIGURE_DIR / "08_wheat_factor_sensitivity_2024.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def write_report(complete: pd.DataFrame, crop_ranking: pd.DataFrame, coverage: pd.DataFrame) -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    top5 = complete.head(5)
    lines = [
        "# Региональная аналитика расчётного потенциала растительных остатков",
        "",
        f"## Срез за {TARGET_YEAR} год",
        "",
        f"В исходном расчётном файле представлено {int((pd.read_csv(INPUT_FILE)['year'] == TARGET_YEAR).sum())} территориальных наблюдений за {TARGET_YEAR} год.",
        f"Общий рейтинг по четырём культурам сформирован по {len(complete)} территориям с полными данными по всем четырём компонентам.",
        "Отдельные рейтинги по культурам используют все территории с опубликованным значением соответствующей культуры; поэтому охват между культурами различается.",
        "",
        "## Пять первых территорий общего рейтинга",
        "",
        "| Место | Территория | Базовая оценка, тыс. тонн | Ранг при низком коэффициенте пшеницы | Ранг при высоком коэффициенте пшеницы |",
        "|---:|---|---:|---:|---:|",
    ]
    for _, row in top5.iterrows():
        lines.append(
            f"| {int(row['rank_base'])} | {row['region']} | {row[TOTAL_COLUMNS['base']]:,.1f} | {int(row['rank_low'])} | {int(row['rank_high'])} |".replace(",", " ")
        )
    lines += [
        "",
        "## Покрытие данных",
        "",
        "| Показатель | Доступно территорий | Пропущено территорий |",
        "|---|---:|---:|",
    ]
    for _, row in coverage.iterrows():
        lines.append(f"| {row['indicator']} | {int(row['available_regions'])} | {int(row['missing_regions'])} |")
    lines += [
        "",
        "## Методологические ограничения",
        "",
        "1. Все значения являются предварительными коэффициентными оценками сухой массы побочной продукции, а не измеренной или подтверждённо собираемой биомассой.",
        "2. Общий рейтинг рассчитан только по территориям с непустыми оценками для всех четырёх культур. Это обеспечивает сопоставимую компонентную базу между территориями, но сокращает выборку.",
        "3. Рейтинги отдельных культур используют разный набор территорий и не должны напрямую суммироваться для получения общего рейтинга.",
        "4. Коэффициенты взяты из исследования, адаптированного к условиям Республики Татарстан; перенос на все регионы РФ является ограничением модели.",
        "5. Росстат публикует валовой сбор зерновых и масличных культур в весе после доработки. Сопоставимость этой массовой базы с базой коэффициентов требует отдельной проверки.",
        "6. Для общей пшеницы используется условный диапазон коэффициентов, поскольку валовой сбор не разделён на озимую и яровую пшеницу.",
        "7. Для рапса используется коэффициент ярового рапса как предварительное приближение.",
        "8. Оценка не учитывает ограничения на изъятие остатков, существующее использование, почвенные и логистические ограничения.",
        "",
        "## Созданные визуализации",
        "",
        "- `05_total_residue_top_regions_2024.png` — общий рейтинг на общей полной выборке.",
        "- `06_crop_residue_top_regions_2024.png` — отдельные рейтинги по культурам.",
        "- `07_residue_composition_top_regions_2024.png` — структура расчётных остатков по культурам.",
        "- `08_wheat_factor_sensitivity_2024.png` — чувствительность рейтинга к диапазону коэффициента пшеницы.",
        "",
        "Все результаты являются аналитическими оценками для исследовательского прототипа AgroScenario и не предназначены для принятия производственных решений без дополнительной агрономической проверки.",
    ]
    (REPORT_DIR / "regional_biomass_analysis_2024.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    print("=" * 68)
    print("АГРОСЦЕНАРИЙ — РЕГИОНАЛЬНЫЙ АНАЛИЗ РАСЧЁТНОГО ПОТЕНЦИАЛА")
    print("=" * 68)
    df = load_data()
    complete, crop_ranking, coverage = build_outputs(df)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    complete.to_csv(OUTPUT_DIR / "regional_biomass_ranking_2024.csv", index=False, encoding="utf-8-sig")
    crop_ranking.to_csv(OUTPUT_DIR / "regional_biomass_by_crop_ranking_2024.csv", index=False, encoding="utf-8-sig")
    coverage.to_csv(OUTPUT_DIR / "regional_biomass_coverage_2024.csv", index=False, encoding="utf-8-sig")
    make_figures(complete, crop_ranking)
    write_report(complete, crop_ranking, coverage)

    print(f"Территорий за {TARGET_YEAR}: {int((df['year'] == TARGET_YEAR).sum())}")
    print(f"Территорий с полными данными по четырём культурам: {len(complete)}")
    print("\nПервые 10 территорий общего рейтинга (базовый сценарий):")
    print(complete[["rank_base", "region", TOTAL_COLUMNS["base"], "rank_low", "rank_high"]].head(10).to_string(index=False))
    print("\nПокрытие по культурам:")
    print(coverage.to_string(index=False))
    print("\nСозданы CSV:")
    print(OUTPUT_DIR / "regional_biomass_ranking_2024.csv")
    print(OUTPUT_DIR / "regional_biomass_by_crop_ranking_2024.csv")
    print(OUTPUT_DIR / "regional_biomass_coverage_2024.csv")
    print("\nСозданы графики: reports/figures/05–08_*.png")
    print("Документация: docs/research/regional_biomass_analysis_2024.md")
    print("\nВАЖНО: оценки предварительные, не являются фактически собираемой биомассой.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, ValueError, KeyError) as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        raise SystemExit(1)
