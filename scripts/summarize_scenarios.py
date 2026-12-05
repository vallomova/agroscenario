from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "scenario_results_by_region_year.csv"
)

OUTPUT_DIR = BASE_DIR / "data" / "processed"

MAIN_CROPS = ["wheat", "sunflower", "rapeseed"]

EXPECTED_SCENARIOS = {
    "no_removal",
    "low",
    "reference",
    "upper",
}


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    df = pd.read_csv(INPUT_FILE)

    # Проверяем сценарии.
    actual_scenarios = set(df["scenario_id"].unique())

    if actual_scenarios != EXPECTED_SCENARIOS:
        raise ValueError(
            f"Неожиданный набор сценариев: {actual_scenarios}"
        )

    # Названия столбцов для трёх культур.
    potential_columns = [
        f"{crop}_potential_th_t"
        for crop in MAIN_CROPS
    ]

    removed_columns = [
        f"{crop}_removed_th_t"
        for crop in MAIN_CROPS
    ]

    retained_columns = [
        f"{crop}_retained_th_t"
        for crop in MAIN_CROPS
    ]

    # Полные данные по трём культурам.
    complete_mask = (
        df[potential_columns].notna().all(axis=1)
        & df[removed_columns].notna().all(axis=1)
        & df[retained_columns].notna().all(axis=1)
    )

    complete = df.loc[complete_mask].copy()

    if complete.empty:
        raise ValueError(
            "Нет регионов с полными данными по трём культурам."
        )

    # Считаем суммы только по трём культурам.
    complete["potential_three_crops_th_t"] = (
        complete[potential_columns].sum(axis=1)
    )

    complete["removed_three_crops_th_t"] = (
        complete[removed_columns].sum(axis=1)
    )

    complete["retained_three_crops_th_t"] = (
        complete[retained_columns].sum(axis=1)
    )

    # Проверяем сохранение массы.
    difference = (
        complete["potential_three_crops_th_t"]
        - complete["removed_three_crops_th_t"]
        - complete["retained_three_crops_th_t"]
    ).abs()

    if not np.allclose(difference, 0, atol=1e-8):
        raise ValueError("Нарушен баланс массы по трём культурам.")

    # Общее число территорий для каждого года.
    total_regions = (
        df.groupby("year")["region"]
        .nunique()
        .to_dict()
    )

    # -----------------------------------------------------
    # 1. Сводка сценариев по годам.
    # -----------------------------------------------------

    annual = (
        complete.groupby(
            ["scenario_id", "scenario_name", "year"]
        )
        .agg(
            regions_complete=("region", "nunique"),
            potential_three_crops_th_t=(
                "potential_three_crops_th_t",
                "sum",
            ),
            removed_three_crops_th_t=(
                "removed_three_crops_th_t",
                "sum",
            ),
            retained_three_crops_th_t=(
                "retained_three_crops_th_t",
                "sum",
            ),
        )
        .reset_index()
    )

    annual["regions_total"] = annual["year"].map(total_regions)

    annual["coverage_pct"] = (
        annual["regions_complete"]
        / annual["regions_total"]
        * 100
    )

    # Сравниваем, чтобы во всех сценариях одного года
    # использовался одинаковый набор регионов.
    coverage_check = (
        annual.groupby("year")["regions_complete"]
        .nunique()
    )

    if (coverage_check != 1).any():
        raise ValueError(
            "В одном году сценарии используют разное число регионов."
        )

    annual = annual.sort_values(
        ["year", "scenario_id"]
    )

    annual_file = (
        OUTPUT_DIR / "scenario_summary_by_year.csv"
    )

    annual.to_csv(
        annual_file,
        index=False,
        encoding="utf-8-sig",
    )

    # -----------------------------------------------------
    # 2. Сводка по отдельным культурам и годам.
    # -----------------------------------------------------

    crop_rows = []

    for crop in MAIN_CROPS:
        potential_col = f"{crop}_potential_th_t"
        removed_col = f"{crop}_removed_th_t"
        retained_col = f"{crop}_retained_th_t"

        valid = df[
            df[potential_col].notna()
            & df[removed_col].notna()
            & df[retained_col].notna()
        ]

        crop_summary = (
            valid.groupby(
                ["scenario_id", "scenario_name", "year"]
            )
            .agg(
                regions_with_data=("region", "nunique"),
                potential_th_t=(potential_col, "sum"),
                removed_th_t=(removed_col, "sum"),
                retained_th_t=(retained_col, "sum"),
            )
            .reset_index()
        )

        crop_summary["crop_code"] = crop
        crop_summary["regions_total"] = (
            crop_summary["year"].map(total_regions)
        )

        crop_summary["coverage_pct"] = (
            crop_summary["regions_with_data"]
            / crop_summary["regions_total"]
            * 100
        )

        crop_rows.append(crop_summary)

    crop_annual = pd.concat(
        crop_rows,
        ignore_index=True,
    )

    crop_annual_file = (
        OUTPUT_DIR / "scenario_crop_summary_by_year.csv"
    )

    crop_annual.to_csv(
        crop_annual_file,
        index=False,
        encoding="utf-8-sig",
    )

    # -----------------------------------------------------
    # 3. Сравнение регионов за 2024 год.
    # -----------------------------------------------------

    regional_2024 = complete[
        complete["year"] == 2024
    ].copy()

    regional_base = (
        regional_2024[
            [
                "region",
                "potential_three_crops_th_t",
            ]
        ]
        .drop_duplicates("region")
        .set_index("region")
    )

    removed_wide = regional_2024.pivot(
        index="region",
        columns="scenario_id",
        values="removed_three_crops_th_t",
    )

    retained_wide = regional_2024.pivot(
        index="region",
        columns="scenario_id",
        values="retained_three_crops_th_t",
    )

    removed_wide.columns = [
        f"removed_{column}_th_t"
        for column in removed_wide.columns
    ]

    retained_wide.columns = [
        f"retained_{column}_th_t"
        for column in retained_wide.columns
    ]

    regional = (
        regional_base
        .join(removed_wide)
        .join(retained_wide)
        .reset_index()
    )

    regional = regional.sort_values(
        "removed_reference_th_t",
        ascending=False,
    )

    regional_file = (
        OUTPUT_DIR / "scenario_comparison_by_region_2024.csv"
    )

    regional.to_csv(
        regional_file,
        index=False,
        encoding="utf-8-sig",
    )

    # -----------------------------------------------------
    # 4. Теоретический потенциал сои отдельно.
    # -----------------------------------------------------

    soy_col = "soy_potential_th_t"

    soy = df[
        ["region", "year", soy_col]
    ].drop_duplicates(["region", "year"])

    soy_summary = (
        soy.groupby("year")
        .agg(
            regions_total=("region", "nunique"),
            regions_with_soy_data=(soy_col, "count"),
            soy_potential_sum_available_th_t=(
                soy_col,
                "sum",
            ),
        )
        .reset_index()
    )

    soy_summary["coverage_pct"] = (
        soy_summary["regions_with_soy_data"]
        / soy_summary["regions_total"]
        * 100
    )

    soy_file = (
        OUTPUT_DIR / "soy_theoretical_potential_by_year.csv"
    )

    soy_summary.to_csv(
        soy_file,
        index=False,
        encoding="utf-8-sig",
    )

    # -----------------------------------------------------
    # 5. Покрытие регионов в 2024 году.
    # -----------------------------------------------------

    coverage_2024 = df[
        df["year"] == 2024
    ][
        ["region", *potential_columns]
    ].drop_duplicates("region").copy()

    coverage_2024["complete_three_crops"] = (
        coverage_2024[potential_columns]
        .notna()
        .all(axis=1)
    )

    coverage_2024["missing_crops"] = coverage_2024.apply(
        lambda row: ", ".join(
            crop
            for crop, column in zip(
                MAIN_CROPS,
                potential_columns,
            )
            if pd.isna(row[column])
        ),
        axis=1,
    )

    coverage_file = (
        OUTPUT_DIR / "scenario_regional_coverage_2024.csv"
    )

    coverage_2024.to_csv(
        coverage_file,
        index=False,
        encoding="utf-8-sig",
    )

    # -----------------------------------------------------
    # Итоговая информация.
    # -----------------------------------------------------

    print("=" * 65)
    print("AGROSCENARIO — СВОДКА СЦЕНАРНОГО МОДЕЛИРОВАНИЯ")
    print("=" * 65)

    print("\nСРАВНЕНИЕ СЦЕНАРИЕВ ПО ГОДАМ")
    print(
        annual[
            [
                "scenario_id",
                "year",
                "regions_complete",
                "coverage_pct",
                "removed_three_crops_th_t",
                "retained_three_crops_th_t",
            ]
        ].to_string(index=False)
    )

    print("\nРЕГИОНАЛЬНОЕ ПОКРЫТИЕ В 2024 ГОДУ")
    print(
        coverage_2024["complete_three_crops"]
        .value_counts()
        .to_string()
    )

    print("\nТОП-5 РЕГИОНОВ ПО ОПОРНОМУ СЦЕНАРИЮ, 2024")
    print(
        regional[
            [
                "region",
                "removed_reference_th_t",
            ]
        ]
        .head(5)
        .to_string(index=False)
    )

    print("\nПОТЕНЦИАЛ СОИ ОТДЕЛЬНО")
    print(soy_summary.to_string(index=False))

    print("\nСОЗДАНЫ ФАЙЛЫ:")
    for file in [
        annual_file,
        crop_annual_file,
        regional_file,
        soy_file,
        coverage_file,
    ]:
        print(file)

    print("\nСводный анализ успешно завершён.")


if __name__ == "__main__":
    main()
