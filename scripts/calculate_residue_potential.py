#!/usr/bin/env python3
"""Preliminary crop-residue screening estimates for AgroScenario.

Outputs are coefficient-based estimates of dry above-ground by-products.
They are not measured biomass, sustainable removal volumes, or confirmed
collectable resources. Regional sums are sums of published regional values
and must not be presented as official national totals.
"""

from __future__ import annotations

from pathlib import Path
import sys

import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
PANEL_FILE = BASE_DIR / "data" / "processed" / "regional_agriculture_panel.csv"
COEFFICIENT_FILE = BASE_DIR / "data" / "parameters" / "residue_coefficients.csv"
OUTPUT_DIR = BASE_DIR / "data" / "processed"
OUTPUT_FILE = OUTPUT_DIR / "residue_potential_by_region_year.csv"
SUMMARY_FILE = OUTPUT_DIR / "residue_potential_summary.csv"

# Rosstat reports total wheat harvest, not a split by winter/spring wheat.
# The midpoint is only a neutral scenario between two literature coefficients.
WHEAT_FACTOR_LOW = 0.672
WHEAT_FACTOR_BASE = 0.714
WHEAT_FACTOR_HIGH = 0.756

CROP_FACTORS = {
    "sunflower": {
        "production_column": "sunflower_production_th_t",
        "factor": 1.600,
        "output_column": "sunflower_dry_residue_est_th_t",
    },
    "soy": {
        "production_column": "soy_production_th_t",
        "factor": 1.008,
        "output_column": "soy_dry_residue_est_th_t",
    },
    "rapeseed": {
        "production_column": "rapeseed_production_th_t",
        "factor": 1.428,
        "output_column": "rapeseed_dry_residue_proxy_th_t",
    },
}

CROP_ESTIMATE_COLUMNS = [
    "wheat_dry_residue_base_th_t",
    CROP_FACTORS["sunflower"]["output_column"],
    CROP_FACTORS["soy"]["output_column"],
    CROP_FACTORS["rapeseed"]["output_column"],
]


def require_columns(frame: pd.DataFrame, required: list[str], label: str) -> None:
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise ValueError(f"В {label} отсутствуют обязательные столбцы: {missing}")


def load_inputs() -> tuple[pd.DataFrame, pd.DataFrame]:
    if not PANEL_FILE.exists():
        raise FileNotFoundError(f"Не найден исходный датасет: {PANEL_FILE}")
    if not COEFFICIENT_FILE.exists():
        raise FileNotFoundError(f"Не найден справочник коэффициентов: {COEFFICIENT_FILE}")

    panel = pd.read_csv(PANEL_FILE)
    coefficients = pd.read_csv(COEFFICIENT_FILE)

    require_columns(
        panel,
        [
            "region", "year", "wheat_production_th_t",
            "sunflower_production_th_t", "soy_production_th_t",
            "rapeseed_production_th_t",
        ],
        "региональном датасете",
    )
    require_columns(
        coefficients,
        ["crop_code", "kpp", "spp", "dry_residue_factor", "source_id", "applicability"],
        "справочнике коэффициентов",
    )
    return panel, coefficients


def validate_coefficient_reference(coefficients: pd.DataFrame) -> None:
    expected = {
        "wheat_winter": WHEAT_FACTOR_HIGH,
        "wheat_spring": WHEAT_FACTOR_LOW,
        "sunflower": CROP_FACTORS["sunflower"]["factor"],
        "soy": CROP_FACTORS["soy"]["factor"],
        "rapeseed_spring": CROP_FACTORS["rapeseed"]["factor"],
    }
    rows = coefficients.set_index("crop_code")
    for code, expected_factor in expected.items():
        if code not in rows.index:
            raise ValueError(f"В справочнике отсутствует коэффициент {code}")
        observed = pd.to_numeric(rows.loc[code, "dry_residue_factor"], errors="coerce")
        if pd.isna(observed) or abs(float(observed) - expected_factor) > 1e-9:
            raise ValueError(
                f"Коэффициент {code} в CSV ({observed}) не совпадает "
                f"с коэффициентом скрипта ({expected_factor}). Проверьте методику."
            )


def calculate(panel: pd.DataFrame) -> pd.DataFrame:
    result = panel[["region", "year"]].copy()
    result["year"] = pd.to_numeric(panel["year"], errors="coerce").astype("Int64")

    wheat = pd.to_numeric(panel["wheat_production_th_t"], errors="coerce")
    result["wheat_production_th_t"] = wheat
    result["wheat_dry_residue_low_th_t"] = wheat * WHEAT_FACTOR_LOW
    result["wheat_dry_residue_base_th_t"] = wheat * WHEAT_FACTOR_BASE
    result["wheat_dry_residue_high_th_t"] = wheat * WHEAT_FACTOR_HIGH

    for spec in CROP_FACTORS.values():
        production = pd.to_numeric(panel[spec["production_column"]], errors="coerce")
        result[spec["output_column"]] = production * spec["factor"]

    low_columns = [
        "wheat_dry_residue_low_th_t",
        CROP_FACTORS["sunflower"]["output_column"],
        CROP_FACTORS["soy"]["output_column"],
        CROP_FACTORS["rapeseed"]["output_column"],
    ]
    high_columns = [
        "wheat_dry_residue_high_th_t",
        CROP_FACTORS["sunflower"]["output_column"],
        CROP_FACTORS["soy"]["output_column"],
        CROP_FACTORS["rapeseed"]["output_column"],
    ]

    # Complete-case total: don't silently treat missing crop estimates as zero.
    result["all_four_crops_available"] = result[CROP_ESTIMATE_COLUMNS].notna().all(axis=1)
    result["total_dry_residue_low_th_t"] = result[low_columns].sum(axis=1, min_count=4)
    result["total_dry_residue_base_th_t"] = result[CROP_ESTIMATE_COLUMNS].sum(axis=1, min_count=4)
    result["total_dry_residue_high_th_t"] = result[high_columns].sum(axis=1, min_count=4)

    result["estimate_status"] = "screening_estimate_not_collectable_potential"
    result["mass_basis_note"] = (
        "Preliminary application of literature coefficients to Rosstat harvest after cleaning; "
        "mass-basis equivalence requires validation."
    )
    return result


def build_annual_summary(result: pd.DataFrame) -> pd.DataFrame:
    """Summarize each estimate separately for each year.

    This prevents an across-years sum from being mistaken for an annual total.
    Even per-year regional sums are not official Rosstat national totals because
    some regional values are missing or confidential.
    """
    metrics = [
        "wheat_dry_residue_low_th_t",
        "wheat_dry_residue_base_th_t",
        "wheat_dry_residue_high_th_t",
        CROP_FACTORS["sunflower"]["output_column"],
        CROP_FACTORS["soy"]["output_column"],
        CROP_FACTORS["rapeseed"]["output_column"],
        "total_dry_residue_low_th_t",
        "total_dry_residue_base_th_t",
        "total_dry_residue_high_th_t",
    ]
    rows: list[dict[str, object]] = []
    for year, year_frame in result.groupby("year", dropna=True):
        for metric in metrics:
            values = pd.to_numeric(year_frame[metric], errors="coerce")
            rows.append(
                {
                    "year": int(year),
                    "metric": metric,
                    "available_regions": int(values.notna().sum()),
                    "missing_regions": int(values.isna().sum()),
                    "sum_published_region_values_th_t": values.sum(min_count=1),
                    "median_region_estimate_th_t": values.median(),
                    "maximum_region_estimate_th_t": values.max(),
                    "interpretation": (
                        "Sum of available regional estimates for this year; not an official "
                        "national total and not confirmed collectable biomass."
                    ),
                }
            )
    return pd.DataFrame(rows)


def main() -> int:
    print("=" * 68)
    print("АГРОСЦЕНАРИЙ — ПРЕДВАРИТЕЛЬНАЯ ОЦЕНКА РАСТИТЕЛЬНЫХ ОСТАТКОВ")
    print("=" * 68)

    panel, coefficients = load_inputs()
    validate_coefficient_reference(coefficients)
    result = calculate(panel)
    summary = build_annual_summary(result)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    result.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")
    summary.to_csv(SUMMARY_FILE, index=False, encoding="utf-8-sig")

    print(f"Исходных наблюдений: {len(panel)}")
    print(f"Территориальных единиц: {panel['region'].nunique()}")
    print(f"Годы: {sorted(pd.to_numeric(panel['year']).dropna().unique().tolist())}")
    print(
        "Строк с полными данными по всем 4 культурам: "
        f"{int(result['all_four_crops_available'].sum())}"
    )
    print("\nЧисло полных строк по годам:")
    print(result.groupby("year")["all_four_crops_available"].sum().to_string())
    print("\nСводка сохранена в разрезе каждого года:")
    print(summary.to_string(index=False))
    print(f"\nРезультаты по территориям: {OUTPUT_FILE}")
    print(f"Годовая сводка: {SUMMARY_FILE}")
    print("\nВАЖНО:")
    print("- оценки рассчитаны по литературным коэффициентам;")
    print("- суммы региональных значений не являются официальными итогами России;")
    print("- доступный для изъятия объём не рассчитывается;")
    print("- корневые и пожнивные остатки этим скриптом не рассчитываются.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (FileNotFoundError, ValueError, KeyError) as error:
        print(f"Ошибка: {error}", file=sys.stderr)
        raise SystemExit(1)
