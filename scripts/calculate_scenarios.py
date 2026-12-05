from pathlib import Path

import numpy as np
import pandas as pd


BASE_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "residue_potential_by_region_year.csv"
)

PARAMETERS_FILE = (
    BASE_DIR
    / "data"
    / "parameters"
    / "scenario_removal_assumptions.csv"
)

OUTPUT_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "scenario_results_by_region_year.csv"
)

COVERAGE_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "scenario_calculation_coverage.csv"
)

CROPS = {
    "wheat": {
        "source_column": "wheat_dry_residue_base_th_t",
        "name": "Пшеница",
    },
    "sunflower": {
        "source_column": "sunflower_dry_residue_est_th_t",
        "name": "Подсолнечник",
    },
    "soy": {
        "source_column": "soy_dry_residue_est_th_t",
        "name": "Соя",
    },
    "rapeseed": {
        "source_column": "rapeseed_dry_residue_proxy_th_t",
        "name": "Рапс",
    },
}


def validate_inputs(source, parameters):
    """Проверяет структуру и корректность входных данных."""

    required_source = [
        "region",
        "year",
        *[item["source_column"] for item in CROPS.values()],
    ]

    missing_source = [
        column
        for column in required_source
        if column not in source.columns
    ]

    if missing_source:
        raise ValueError(
            f"В исходном файле отсутствуют столбцы: {missing_source}"
        )

    required_parameters = [
        "scenario_id",
        "scenario_name",
        "crop_code",
        "removal_share",
        "parameter_status",
    ]

    missing_parameters = [
        column
        for column in required_parameters
        if column not in parameters.columns
    ]

    if missing_parameters:
        raise ValueError(
            f"В файле параметров отсутствуют столбцы: {missing_parameters}"
        )

    if source.duplicated(["region", "year"]).any():
        raise ValueError("В исходных данных есть дубликаты region-year.")

    if parameters.duplicated(["scenario_id", "crop_code"]).any():
        raise ValueError("В параметрах есть дублирующиеся сценарии и культуры.")

    unknown_crops = set(parameters["crop_code"]) - set(CROPS)

    if unknown_crops:
        raise ValueError(
            f"В таблице параметров обнаружены неизвестные культуры: {unknown_crops}"
        )

    for crop, config in CROPS.items():
        crop_parameters = parameters[
            parameters["crop_code"] == crop
        ]

        scenario_ids = set(crop_parameters["scenario_id"])
        all_scenarios = set(parameters["scenario_id"])

        if scenario_ids != all_scenarios:
            raise ValueError(
                f"Для культуры {crop} заданы не все сценарии."
            )

    numeric_columns = [
        item["source_column"] for item in CROPS.values()
    ]

    for column in numeric_columns:
        source[column] = pd.to_numeric(
            source[column],
            errors="coerce",
        )

        if (source[column].dropna() < 0).any():
            raise ValueError(
                f"В столбце {column} найдены отрицательные значения."
            )

    parameters["removal_share"] = pd.to_numeric(
        parameters["removal_share"],
        errors="coerce",
    )

    shares = parameters["removal_share"].dropna()

    if ((shares < 0) | (shares > 1)).any():
        raise ValueError(
            "Коэффициенты изъятия должны находиться в диапазоне от 0 до 1."
        )


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    if not PARAMETERS_FILE.exists():
        raise FileNotFoundError(PARAMETERS_FILE)

    source = pd.read_csv(INPUT_FILE)
    parameters = pd.read_csv(PARAMETERS_FILE)

    validate_inputs(source, parameters)

    # Создаём копию исходных записей для каждого сценария.
    scenarios = (
        parameters[["scenario_id", "scenario_name"]]
        .drop_duplicates()
        .reset_index(drop=True)
    )

    source["_cross_key"] = 1
    scenarios["_cross_key"] = 1

    result = (
        source
        .merge(scenarios, on="_cross_key")
        .drop(columns="_cross_key")
    )

    # Добавляем коэффициенты и рассчитываем показатели по каждой культуре.
    potential_columns = []
    removed_columns = []
    retained_columns = []

    for crop_code, config in CROPS.items():
        source_column = config["source_column"]

        crop_parameters = parameters.loc[
            parameters["crop_code"] == crop_code,
            [
                "scenario_id",
                "removal_share",
                "parameter_status",
                "source_id",
            ],
        ].copy()

        crop_parameters = crop_parameters.rename(
            columns={
                "removal_share": f"{crop_code}_removal_share",
                "parameter_status": f"{crop_code}_parameter_status",
                "source_id": f"{crop_code}_source_id",
            }
        )

        result = result.merge(
            crop_parameters,
            on="scenario_id",
            how="left",
            validate="many_to_one",
        )

        potential_column = f"{crop_code}_potential_th_t"
        removed_column = f"{crop_code}_removed_th_t"
        retained_column = f"{crop_code}_retained_th_t"

        share_column = f"{crop_code}_removal_share"

        potential = pd.to_numeric(
            result[source_column],
            errors="coerce",
        )

        share = pd.to_numeric(
            result[share_column],
            errors="coerce",
        )

        # Масса, условно направляемая на использование.
        removed = potential * share

        # При нулевом изъятии масса сбора равна нулю,
        # даже если исходный объём остатков неизвестен.
        zero_removal = share.notna() & share.eq(0)
        removed.loc[zero_removal] = 0.0

        # Масса, остающаяся на поле.
        retained = potential - removed

        result[potential_column] = potential
        result[removed_column] = removed
        result[retained_column] = retained

        potential_columns.append(potential_column)
        removed_columns.append(removed_column)
        retained_columns.append(retained_column)

        # Статус расчёта для каждой культуры.
        status = pd.Series(
            "calculated",
            index=result.index,
            dtype="object",
        )

        status.loc[
            share.isna() & potential.notna()
        ] = "coefficient_not_established"

        status.loc[
            share.isna() & potential.isna()
        ] = "source_and_coefficient_missing"

        status.loc[
            share.notna() & potential.isna() & share.eq(0)
        ] = "zero_removal_known_source_missing"

        status.loc[
            share.notna() & potential.isna() & share.ne(0)
        ] = "source_value_missing"

        result[f"{crop_code}_calculation_status"] = status

    # Число культур, по которым доступны исходные оценки и расчёты.
    result["n_crops_with_potential"] = (
        result[potential_columns].notna().sum(axis=1)
    )

    result["n_crops_with_removal_parameter"] = (
        result[
            [f"{crop}_removal_share" for crop in CROPS]
        ].notna().sum(axis=1)
    )

    result["n_crops_with_complete_result"] = (
        result[retained_columns].notna().sum(axis=1)
    )

    # Проверяем полноту данных по всем четырём культурам.
    result["all_four_potentials_available"] = (
        result[potential_columns].notna().all(axis=1)
    )

    result["all_four_removal_values_available"] = (
        result[removed_columns].notna().all(axis=1)
    )

    result["all_four_retained_values_available"] = (
        result[retained_columns].notna().all(axis=1)
    )

    # Частичные суммы помечаем именно как частичные.
    # Их нельзя выдавать за полный региональный потенциал.
    result["potential_known_subtotal_th_t"] = (
        result[potential_columns].sum(axis=1, min_count=1)
    )

    result["removed_known_subtotal_th_t"] = (
        result[removed_columns].sum(axis=1, min_count=1)
    )

    result["retained_known_subtotal_th_t"] = (
        result[retained_columns].sum(axis=1, min_count=1)
    )

    # Полные итоги рассчитываются только при наличии всех четырёх культур.
    result["total_potential_all_four_th_t"] = (
        result[potential_columns].sum(
            axis=1,
            min_count=len(CROPS),
        )
    )

    result["total_removed_all_four_th_t"] = (
        result[removed_columns].sum(
            axis=1,
            min_count=len(CROPS),
        )
    )

    result["total_retained_all_four_th_t"] = (
        result[retained_columns].sum(
            axis=1,
            min_count=len(CROPS),
        )
    )

    # Контроль сохранения массы по культурам.
    for crop in CROPS:
        potential = result[f"{crop}_potential_th_t"]
        removed = result[f"{crop}_removed_th_t"]
        retained = result[f"{crop}_retained_th_t"]

        valid = (
            potential.notna()
            & removed.notna()
            & retained.notna()
        )

        difference = (
            potential[valid] - removed[valid] - retained[valid]
        ).abs()

        if not np.allclose(difference, 0, atol=1e-8):
            raise ValueError(
                f"Нарушен баланс массы для культуры {crop}."
            )

    # Итоговая проверка баланса там, где известны все культуры.
    valid_totals = result["all_four_retained_values_available"]

    total_difference = (
        result.loc[valid_totals, "total_potential_all_four_th_t"]
        - result.loc[valid_totals, "total_removed_all_four_th_t"]
        - result.loc[valid_totals, "total_retained_all_four_th_t"]
    ).abs()

    if not np.allclose(total_difference, 0, atol=1e-8):
        raise ValueError("Нарушен общий баланс массы.")

    # В контрольном сценарии изымаемая масса должна быть нулевой.
    baseline = result["scenario_id"] == "no_removal"

    for column in removed_columns:
        if not result.loc[baseline, column].eq(0).all():
            raise ValueError(
                "В сценарии no_removal обнаружено ненулевое изъятие."
            )

    # Формируем отчёт о полноте расчётов по сценариям и годам.
    result["has_missing_source"] = (
        result["n_crops_with_potential"] < len(CROPS)
    )

    result["has_missing_coefficient"] = (
        result["n_crops_with_removal_parameter"] < len(CROPS)
    )

    coverage = (
        result.groupby(["scenario_id", "scenario_name", "year"])
        .agg(
            regions=("region", "nunique"),
            rows=("region", "size"),
            regions_all_four_potentials=(
                "all_four_potentials_available",
                "sum",
            ),
            regions_all_four_scenario_results=(
                "all_four_retained_values_available",
                "sum",
            ),
            regions_with_missing_source=(
                "has_missing_source",
                "sum",
            ),
            regions_with_missing_coefficient=(
                "has_missing_coefficient",
                "sum",
            ),
        )
        .reset_index()
    )

    # Упорядочиваем данные для удобного просмотра.
    result = result.sort_values(
        ["year", "scenario_id", "region"]
    ).reset_index(drop=True)

    coverage = coverage.sort_values(
        ["year", "scenario_id"]
    ).reset_index(drop=True)

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    result.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    coverage.to_csv(
        COVERAGE_FILE,
        index=False,
        encoding="utf-8-sig",
    )

    print("=" * 65)
    print("AGROSCENARIO — РАСЧЁТ СЦЕНАРИЕВ")
    print("=" * 65)

    print(f"Исходных записей: {len(source)}")
    print(f"Сценариев: {len(scenarios)}")
    print(f"Итоговых записей: {len(result)}")
    print(f"Регионов: {result['region'].nunique()}")
    print(f"Годов: {result['year'].nunique()}")

    print("\nПОЛНОТА РАСЧЁТОВ ПО СЦЕНАРИЯМ И ГОДАМ")
    print(coverage.to_string(index=False))

    print("\nПРОВЕРКА БАЛАНСА МАССЫ")
    print("Баланс по каждой культуре: пройден")
    print("Общий баланс при полных данных: пройден")
    print("Контрольный сценарий без изъятия: пройден")

    print("\nСОХРАНЁННЫЕ ФАЙЛЫ")
    print(OUTPUT_FILE)
    print(COVERAGE_FILE)


if __name__ == "__main__":
    main()
