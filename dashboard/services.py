from pathlib import Path

import pandas as pd
from django.conf import settings


DATA_FILE = (
    Path(settings.BASE_DIR)
    / "data"
    / "processed"
    / "scenario_results_by_region_year.csv"
)

SCENARIOS = [
    {
        "id": "no_removal",
        "name": "Без изъятия",
    },
    {
        "id": "low",
        "name": "Нижняя граница литературы",
    },
    {
        "id": "reference",
        "name": "Опорный литературный сценарий",
    },
    {
        "id": "upper",
        "name": "Верхняя граница литературы",
    },
]

COMPARISON_CROP_CODES = ("wheat", "sunflower", "rapeseed")


CROPS = [
    {
        "code": "wheat",
        "name": "Пшеница",
    },
    {
        "code": "sunflower",
        "name": "Подсолнечник",
    },
    {
        "code": "soy",
        "name": "Соя",
    },
    {
        "code": "rapeseed",
        "name": "Рапс",
    },
]

STATUS_NAMES = {
    "calculated": "Рассчитано",
    "coefficient_not_established": "Коэффициент не установлен",
    "source_and_coefficient_missing": "Нет оценки и коэффициента",
    "zero_removal_known_source_missing": (
        "Изъятие равно 0; исходная оценка отсутствует"
    ),
    "source_value_missing": "Исходная оценка отсутствует",
}


def load_scenario_data():
    """Загружает и проверяет подготовленные сценарные данные."""

    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Файл сценарных данных не найден: {DATA_FILE}"
        )

    df = pd.read_csv(DATA_FILE)

    required_columns = [
        "region",
        "year",
        "scenario_id",
        "scenario_name",
    ]

    for crop in CROPS:
        code = crop["code"]
        required_columns.extend([
            f"{code}_potential_th_t",
            f"{code}_removal_share",
            f"{code}_removed_th_t",
            f"{code}_retained_th_t",
            f"{code}_calculation_status",
        ])

    required_columns.extend([
        "n_crops_with_potential",
        "n_crops_with_removal_parameter",
        "n_crops_with_complete_result",
        "potential_known_subtotal_th_t",
        "removed_known_subtotal_th_t",
        "retained_known_subtotal_th_t",
        "total_potential_all_four_th_t",
        "total_removed_all_four_th_t",
        "total_retained_all_four_th_t",
    ])

    missing = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing:
        raise ValueError(
            f"В сценарном файле отсутствуют столбцы: {missing}"
        )

    if df.duplicated(["region", "year", "scenario_id"]).any():
        raise ValueError(
            "В сценарном файле обнаружены повторяющиеся записи."
        )

    df["year"] = pd.to_numeric(
        df["year"],
        errors="raise",
    ).astype(int)

    return df


def get_filter_options(df):
    """Формирует значения для фильтров интерфейса."""

    regions = sorted(
        df["region"].dropna().unique().tolist(),
        key=str.casefold,
    )

    years = sorted(
        df["year"].dropna().unique().tolist(),
        reverse=True,
    )

    available_ids = set(df["scenario_id"].unique())

    scenarios = [
        scenario
        for scenario in SCENARIOS
        if scenario["id"] in available_ids
    ]

    scenarios.append({
        "id": "custom",
        "name": "Пользовательский сценарий",
    })

    return {
        "regions": regions,
        "years": years,
        "scenarios": scenarios,
    }


def value_or_none(value):
    """Преобразует пропуск pandas в None, не превращая его в ноль."""

    if pd.isna(value):
        return None

    return float(value)


def integer_value(value):
    """Безопасно преобразует числовой показатель в целое число."""

    if pd.isna(value):
        return 0

    return int(value)


def get_crop_results(row):
    """Возвращает результаты расчёта отдельно по культурам."""

    results = []

    for crop in CROPS:
        code = crop["code"]

        status_code = str(
            row[f"{code}_calculation_status"]
        )

        share = value_or_none(
            row[f"{code}_removal_share"]
        )

        results.append({
            "code": code,
            "name": crop["name"],
            "potential": value_or_none(
                row[f"{code}_potential_th_t"]
            ),
            "removal_share": share,
            "removal_share_pct": (
                None if share is None else share * 100
            ),
            "removed": value_or_none(
                row[f"{code}_removed_th_t"]
            ),
            "retained": value_or_none(
                row[f"{code}_retained_th_t"]
            ),
            "status_code": status_code,
            "status_name": STATUS_NAMES.get(
                status_code,
                "Статус не определён",
            ),
            "source_id": (
                None
                if pd.isna(row.get(f"{code}_source_id"))
                else str(row.get(f"{code}_source_id"))
            ),
        })

    return results



def _sum_known(crops, key):
    """Суммирует известные значения, не заменяя пропуски нулями."""

    values = [
        crop[key]
        for crop in crops
        if crop[key] is not None
    ]

    return sum(values) if values else None


def _build_result(
    region,
    year,
    scenario_id,
    scenario_name,
    crops,
    full_potential=None,
    full_removed=None,
    full_retained=None,
    all_four_potentials_available=False,
    all_four_results_available=False,
    custom_shares=None,
):
    """Формирует единый формат результатов для интерфейса."""

    comparison_crops = [
        crop for crop in crops
        if crop["code"] in COMPARISON_CROP_CODES
    ]

    calculated = [
        crop for crop in comparison_crops
        if crop["status_code"] == "calculated"
    ]

    # Полнота считается по всем четырём исследуемым культурам.
    # Сценарные суммы при этом остаются сопоставимыми: только три культуры.
    all_calculated = [
        crop for crop in crops
        if crop["status_code"] == "calculated"
    ]

    potential_count = sum(
        crop["potential"] is not None
        for crop in crops
    )
    parameter_count = sum(
        crop["removal_share"] is not None
        for crop in crops
    )
    complete_count = len(all_calculated)

    soy = next(crop for crop in crops if crop["code"] == "soy")

    return {
        "region": region,
        "year": int(year),
        "scenario_id": scenario_id,
        "scenario_name": scenario_name,
        "crops": crops,

        "potential_subtotal": _sum_known(calculated, "potential"),
        "removed_subtotal": _sum_known(calculated, "removed"),
        "retained_subtotal": _sum_known(calculated, "retained"),

        "potential_all_known": _sum_known(crops, "potential"),
        "potential_excluded_from_comparable": soy["potential"],
        "excluded_crops": (
            [soy["name"]]
            if soy["potential"] is not None
            else []
        ),
        "soy_status_code": soy["status_code"],
        "soy_removal_share": soy["removal_share"],

        "full_potential": full_potential,
        "full_removed": full_removed,
        "full_retained": full_retained,

        "potential_count": potential_count,
        "parameter_count": parameter_count,
        "complete_count": complete_count,
        "culture_count": len(CROPS),
        "comparison_crop_count": len(COMPARISON_CROP_CODES),
        "comparison_complete_count": len(calculated),
        "complete_pct": complete_count / len(CROPS) * 100,
        "potential_pct": potential_count / len(CROPS) * 100,

        "all_four_potentials_available": potential_count == len(CROPS),
        "all_four_results_available": complete_count == len(CROPS),
        "custom_shares": custom_shares,
    }


def get_region_scenario_result(df, region, year, scenario_id):
    """Формирует результаты стандартного сценария."""

    selected = df[
        (df["region"] == region)
        & (df["year"] == int(year))
        & (df["scenario_id"] == scenario_id)
    ]

    if selected.empty:
        raise ValueError("Для выбранных параметров запись не найдена.")

    row = selected.iloc[0]
    crops = get_crop_results(row)

    return _build_result(
        region=region,
        year=year,
        scenario_id=scenario_id,
        scenario_name=str(row["scenario_name"]),
        crops=crops,
        full_potential=value_or_none(
            row["total_potential_all_four_th_t"]
        ),
        full_removed=value_or_none(
            row["total_removed_all_four_th_t"]
        ),
        full_retained=value_or_none(
            row["total_retained_all_four_th_t"]
        ),
        all_four_potentials_available=(
            integer_value(row["n_crops_with_potential"]) == len(CROPS)
        ),
        all_four_results_available=(
            integer_value(row["n_crops_with_complete_result"]) == len(CROPS)
        ),
    )


def get_custom_region_scenario_result(
    df,
    region,
    year,
    custom_shares,
):
    """Пересчитывает результаты по введённым пользователем долям."""

    selected = df[
        (df["region"] == region)
        & (df["year"] == int(year))
        & (df["scenario_id"] == "no_removal")
    ]

    if selected.empty:
        raise ValueError("Нет исходных данных для выбранного региона и года.")

    row = selected.iloc[0]
    crops = []

    for crop in CROPS:
        code = crop["code"]
        potential = value_or_none(row[f"{code}_potential_th_t"])

        if code in COMPARISON_CROP_CODES:
            share_pct = float(custom_shares[code])
            share = share_pct / 100

            if potential is None:
                removed = None
                retained = None
                status_code = "source_value_missing"
            else:
                removed = potential * share
                retained = potential - removed
                status_code = "calculated"

            source_id = "USER_ASSUMPTION"
        else:
            share = None
            removed = None
            retained = None

            status_code = (
                "coefficient_not_established"
                if potential is not None
                else "source_and_coefficient_missing"
            )

            source_id = None

        crops.append({
            "code": code,
            "name": crop["name"],
            "potential": potential,
            "removal_share": share,
            "removal_share_pct": (
                None if share is None else share * 100
            ),
            "removed": removed,
            "retained": retained,
            "status_code": status_code,
            "status_name": STATUS_NAMES.get(
                status_code,
                "Статус не определён",
            ),
            "source_id": source_id,
        })

    all_potentials = [
        crop["potential"]
        for crop in crops
        if crop["potential"] is not None
    ]

    return _build_result(
        region=region,
        year=year,
        scenario_id="custom",
        scenario_name="Пользовательский сценарий",
        crops=crops,
        full_potential=(
            sum(all_potentials)
            if len(all_potentials) == len(CROPS)
            else None
        ),
        full_removed=None,
        full_retained=None,
        all_four_potentials_available=(
            len(all_potentials) == len(CROPS)
        ),
        all_four_results_available=False,
        custom_shares=custom_shares,
    )


def get_regional_profile(region, year):
    """Формирует региональный профиль по итогам исследования за 2024 год."""

    if int(year) != 2024:
        return {
            "available": False,
            "message": (
                "Региональная кластеризация и рейтинг подготовлены "
                "для 2024 года."
            ),
        }

    ranking_file = (
        Path(settings.BASE_DIR)
        / "data" / "processed"
        / "regional_biomass_ranking_2024.csv"
    )
    membership_file = (
        Path(settings.BASE_DIR)
        / "data" / "processed"
        / "hellinger_region_membership_k3_2024.csv"
    )

    ranking = pd.read_csv(ranking_file)
    membership = pd.read_csv(membership_file)

    crop_names = {
        "wheat_share": "Пшеница",
        "sunflower_share": "Подсолнечник",
        "soy_share": "Соя",
        "rapeseed_share": "Рапс",
    }

    rank_rows = ranking[ranking["region"] == region]
    member_rows = membership[membership["region"] == region]

    if rank_rows.empty and member_rows.empty:
        return {
            "available": False,
            "message": "Для региона нет данных в рейтинге и кластеризации.",
        }

    profile = {
        "available": True,
        "ranking_available": False,
        "cluster_available": False,
    }

    if not rank_rows.empty:
        rank_row = rank_rows.iloc[0]
        rank = int(rank_row["rank_base"])
        tied_count = int((ranking["rank_base"] == rank).sum())

        profile.update({
            "ranking_available": True,
            "rank": rank,
            "rank_population": len(ranking),
            "rank_tie_count": tied_count,
            "total_potential": float(
                rank_row["total_dry_residue_base_th_t"]
            ),
        })

    if member_rows.empty:
        profile["message"] = (
            "Регион присутствует в рейтинге потенциала, "
            "но отсутствует в выборке кластеризации 2024 года."
        )
        return profile

    member = member_rows.iloc[0]
    cluster_id = int(member["cluster"])
    cluster_members = membership[
        membership["cluster"] == cluster_id
    ]

    comparisons = []

    for column, name in crop_names.items():
        region_share = float(member[column]) * 100
        cluster_share = (
            float(cluster_members[column].mean()) * 100
        )

        comparisons.append({
            "name": name,
            "region_share": region_share,
            "cluster_share": cluster_share,
            "difference": region_share - cluster_share,
        })

    dominant = max(
        comparisons,
        key=lambda item: item["region_share"],
    )

    cluster_dominant = max(
        comparisons,
        key=lambda item: item["cluster_share"],
    )

    difference = dominant["difference"]

    if difference > 0:
        interpretation = (
            f'Доля культуры «{dominant["name"]}» выше среднего '
            f'по кластеру на {difference:.2f} процентного пункта.'
        )
    elif difference < 0:
        interpretation = (
            f'Доля культуры «{dominant["name"]}» ниже среднего '
            f'по кластеру на {abs(difference):.2f} процентного пункта.'
        )
    else:
        interpretation = (
            f'Доля культуры «{dominant["name"]}» совпадает '
            f'со средним значением по кластеру.'
        )

    profile.update({
        "cluster_available": True,
        "cluster": cluster_id,
        "cluster_size": len(cluster_members),
        "dominant_crop": dominant["name"],
        "dominant_share": dominant["region_share"],
        "cluster_dominant_crop": cluster_dominant["name"],
        "comparisons": comparisons,
        "interpretation": interpretation,
    })

    return profile


def get_region_comparison(region_a, region_b):
    """Сравнивает два региона по данным рейтинга и кластеризации за 2024 год."""

    if region_a == region_b:
        raise ValueError("Для сравнения необходимо выбрать два разных региона.")

    base_dir = Path(settings.BASE_DIR) / "data" / "processed"

    ranking = pd.read_csv(
        base_dir / "regional_biomass_ranking_2024.csv"
    )
    membership = pd.read_csv(
        base_dir / "hellinger_region_membership_k3_2024.csv"
    )

    crop_columns = [
        ("Пшеница", "wheat_dry_residue_base_th_t"),
        ("Подсолнечник", "sunflower_dry_residue_est_th_t"),
        ("Соя", "soy_dry_residue_est_th_t"),
        ("Рапс", "rapeseed_dry_residue_proxy_th_t"),
    ]

    def get_region_data(name):
        rows = ranking[ranking["region"] == name]

        if rows.empty:
            raise ValueError(
                f"Регион «{name}» отсутствует в рейтинге 2024 года."
            )

        row = rows.iloc[0]
        total = float(row["total_dry_residue_base_th_t"])

        crops = []

        for crop_name, column in crop_columns:
            potential = float(row[column])

            crops.append({
                "name": crop_name,
                "potential": potential,
                "share": potential / total * 100 if total else 0,
            })

        dominant = max(crops, key=lambda crop: crop["share"])

        cluster_rows = membership[membership["region"] == name]
        cluster = (
            int(cluster_rows.iloc[0]["cluster"])
            if not cluster_rows.empty
            else None
        )

        return {
            "name": name,
            "rank": int(row["rank_base"]),
            "potential": total,
            "cluster": cluster,
            "dominant_crop": dominant["name"],
            "crops": crops,
        }

    first = get_region_data(region_a)
    second = get_region_data(region_b)

    crop_comparisons = []

    for crop_a, crop_b in zip(first["crops"], second["crops"]):
        crop_comparisons.append({
            "name": crop_a["name"],
            "potential_a": crop_a["potential"],
            "potential_b": crop_b["potential"],
            "share_a": crop_a["share"],
            "share_b": crop_b["share"],
            "share_difference": crop_b["share"] - crop_a["share"],
        })

    potential_difference = (
        first["potential"] - second["potential"]
    )

    higher = first if potential_difference >= 0 else second
    lower = second if potential_difference >= 0 else first

    potential_difference_pct = (
        abs(potential_difference) / lower["potential"] * 100
        if lower["potential"]
        else None
    )

    strongest_difference = max(
        crop_comparisons,
        key=lambda item: abs(item["share_difference"]),
    )

    if first["cluster"] is None or second["cluster"] is None:
        cluster_message = (
            "Для одного или обоих регионов отсутствует принадлежность "
            "к итоговой кластеризационной выборке."
        )
    elif first["cluster"] == second["cluster"]:
        cluster_message = (
            f'Оба региона относятся к кластеру {first["cluster"]}. '
            "При этом их доли отдельных культур могут различаться."
        )
    else:
        cluster_message = (
            f'Регионы относятся к разным кластерам: '
            f'{first["cluster"]} и {second["cluster"]}.'
        )

    direction = (
        "выше"
        if strongest_difference["share_difference"] > 0
        else "ниже"
    )

    structure_message = (
        f'Наибольшее различие наблюдается по культуре '
        f'«{strongest_difference["name"]}»: её доля в регионе '
        f'«{second["name"]}» {direction} на '
        f'{abs(strongest_difference["share_difference"]):.2f} '
        "процентного пункта относительно первого региона."
    )

    return {
        "year": 2024,
        "region_a": first,
        "region_b": second,
        "crop_comparisons": crop_comparisons,
        "potential_difference": potential_difference,
        "potential_difference_pct": potential_difference_pct,
        "potential_leader": higher["name"],
        "cluster_message": cluster_message,
        "structure_message": structure_message,
    }



def get_comparison_regions():
    """Возвращает регионы с готовыми оценками за 2024 год."""

    path = (
        Path(settings.BASE_DIR)
        / "data" / "processed"
        / "regional_biomass_ranking_2024.csv"
    )

    if not path.exists():
        raise FileNotFoundError(
            f"Файл рейтинга не найден: {path}"
        )

    df = pd.read_csv(path)

    if "region" not in df.columns:
        raise ValueError("В таблице рейтинга отсутствует столбец region.")

    return sorted(
        df["region"].dropna().unique().tolist(),
        key=str.casefold,
    )
