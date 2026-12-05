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

SUMMARY_FILE = OUTPUT_DIR / "scenario_balanced_summary_by_year.csv"
REGIONS_FILE = OUTPUT_DIR / "scenario_balanced_regions.csv"

CROPS = ["wheat", "sunflower", "rapeseed"]

POTENTIAL_COLUMNS = [
    f"{crop}_potential_th_t" for crop in CROPS
]
REMOVED_COLUMNS = [
    f"{crop}_removed_th_t" for crop in CROPS
]
RETAINED_COLUMNS = [
    f"{crop}_retained_th_t" for crop in CROPS
]


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    df = pd.read_csv(INPUT_FILE)

    required = [
        "region",
        "year",
        "scenario_id",
        *POTENTIAL_COLUMNS,
        *REMOVED_COLUMNS,
        *RETAINED_COLUMNS,
    ]

    missing = [column for column in required if column not in df.columns]

    if missing:
        raise ValueError(f"Отсутствуют столбцы: {missing}")

    # Проверяем уникальность наблюдений.
    if df.duplicated(["region", "year", "scenario_id"]).any():
        raise ValueError("Обнаружены дубликаты регион-год-сценарий.")

    years = sorted(df["year"].dropna().unique())

    # Используем контрольный сценарий для определения полноты
    # исходных данных, поскольку в нём нет неизвестных коэффициентов.
    baseline = df[df["scenario_id"] == "no_removal"].copy()

    baseline["complete_three_crops"] = (
        baseline[POTENTIAL_COLUMNS].notna().all(axis=1)
    )

    region_quality = (
        baseline.groupby("region")
        .agg(
            years_available=("year", "nunique"),
            rows_available=("year", "size"),
            complete_years=("complete_three_crops", "sum"),
        )
    )

    common_regions = region_quality[
        (region_quality["years_available"] == len(years))
        & (region_quality["rows_available"] == len(years))
        & (region_quality["complete_years"] == len(years))
    ].index

    common_regions = sorted(common_regions)

    if not common_regions:
        raise ValueError("Не удалось сформировать постоянную выборку.")

    # Сохраняем состав постоянной выборки.
    region_list = (
        region_quality.loc[common_regions]
        .reset_index()
        .sort_values("region")
    )

    region_list.to_csv(
        REGIONS_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    # Берём все сценарии, но только постоянные регионы.
    balanced = df[df["region"].isin(common_regions)].copy()

    expected_scenarios = set(df["scenario_id"].unique())
    expected_rows = (
        len(common_regions) * len(years) * len(expected_scenarios)
    )

    if len(balanced) != expected_rows:
        raise ValueError(
            f"Неверное количество записей: {len(balanced)}, "
            f"ожидалось {expected_rows}."
        )

    # Все три культуры должны быть доступны в каждом сценарии.
    for columns in [
        POTENTIAL_COLUMNS,
        REMOVED_COLUMNS,
        RETAINED_COLUMNS,
    ]:
        if balanced[columns].isna().any().any():
            raise ValueError(
                "В постоянной выборке обнаружены пропуски "
                "по трём культурам."
            )

    # Считаем суммы отдельно для каждой записи регион-год-сценарий.
    balanced["potential_three_crops_th_t"] = (
        balanced[POTENTIAL_COLUMNS].sum(axis=1)
    )

    balanced["removed_three_crops_th_t"] = (
        balanced[REMOVED_COLUMNS].sum(axis=1)
    )

    balanced["retained_three_crops_th_t"] = (
        balanced[RETAINED_COLUMNS].sum(axis=1)
    )

    # Проверяем баланс массы.
    difference = (
        balanced["potential_three_crops_th_t"]
        - balanced["removed_three_crops_th_t"]
        - balanced["retained_three_crops_th_t"]
    ).abs()

    if not np.allclose(difference, 0, atol=1e-8):
        raise ValueError("Нарушен баланс массы.")

    # Итоговая таблица по сценариям и годам.
    summary = (
        balanced.groupby(["scenario_id", "scenario_name", "year"])
        .agg(
            regions=("region", "nunique"),
            potential_three_crops_th_t=(
                "potential_three_crops_th_t", "sum"
            ),
            removed_three_crops_th_t=(
                "removed_three_crops_th_t", "sum"
            ),
            retained_three_crops_th_t=(
                "retained_three_crops_th_t", "sum"
            ),
        )
        .reset_index()
    )

    # Убеждаемся, что в каждой комбинации одинаковое количество регионов.
    if not summary["regions"].eq(len(common_regions)).all():
        raise ValueError(
            "Количество регионов различается между сценариями или годами."
        )

    # Добавляем постоянный уровень покрытия.
    total_regions = baseline["region"].nunique()

    summary["coverage_of_all_regions_pct"] = (
        len(common_regions) / total_regions * 100
    )

    summary = summary.sort_values(
        ["year", "scenario_id"]
    )

    summary.to_csv(
        SUMMARY_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    print("=" * 65)
    print("AGROSCENARIO — ПОСТОЯННАЯ ВЫБОРКА ДЛЯ ДИНАМИКИ")
    print("=" * 65)

    print(f"Годы: {years}")
    print(f"Всего регионов: {total_regions}")
    print(f"Регионов в постоянной выборке: {len(common_regions)}")
    print(
        f"Покрытие исходной совокупности: "
        f"{len(common_regions) / total_regions * 100:.2f}%"
    )
    print(f"Сценариев: {len(expected_scenarios)}")
    print(f"Расчётных записей: {len(balanced)}")

    print("\nСРАВНЕНИЕ СЦЕНАРИЕВ, МЛН Т")
    display = summary.copy()

    for column in [
        "potential_three_crops_th_t",
        "removed_three_crops_th_t",
        "retained_three_crops_th_t",
    ]:
        display[column] = display[column] / 1000

    print(
        display[
            [
                "scenario_id",
                "year",
                "regions",
                "removed_three_crops_th_t",
                "retained_three_crops_th_t",
            ]
        ].round(3).to_string(index=False)
    )

    print("\nСОХРАНЕНЫ ФАЙЛЫ:")
    print(SUMMARY_FILE)
    print(REGIONS_FILE)

    print("\nБаланс массы и постоянство выборки проверены.")


if __name__ == "__main__":
    main()
