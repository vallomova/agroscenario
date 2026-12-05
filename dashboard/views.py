import csv
import io

from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render

from .services import (
    get_comparison_regions,
    get_custom_region_scenario_result,
    get_filter_options,
    get_region_comparison,
    get_region_scenario_result,
    get_regional_profile,
    load_scenario_data,
)


CUSTOM_DEFAULTS = {
    "wheat": 40.0,
    "sunflower": 50.0,
    "rapeseed": 50.0,
}

CUSTOM_RANGES = {
    "wheat": {"min": 15, "max": 60, "label": "Пшеница"},
    "sunflower": {"min": 30, "max": 60, "label": "Подсолнечник"},
    "rapeseed": {"min": 30, "max": 50, "label": "Рапс"},
}


def get_dashboard_data(request):
    """Получает выбранные параметры и рассчитывает результаты."""

    df = load_scenario_data()
    options = get_filter_options(df)

    regions = options["regions"]
    years = options["years"]
    scenarios = options["scenarios"]

    default_region = (
        "Ростовская область"
        if "Ростовская область" in regions
        else regions[0]
    )

    selected_region = request.GET.get("region", default_region)
    if selected_region not in regions:
        selected_region = default_region

    try:
        selected_year = int(request.GET.get("year", years[0]))
    except (TypeError, ValueError):
        selected_year = years[0]

    if selected_year not in years:
        selected_year = years[0]

    available_scenarios = {item["id"] for item in scenarios}
    selected_scenario = request.GET.get("scenario", "reference")

    if selected_scenario not in available_scenarios:
        selected_scenario = "reference"

    custom_shares = CUSTOM_DEFAULTS.copy()
    parameter_error = None

    for code, limits in CUSTOM_RANGES.items():
        raw_value = request.GET.get(f"{code}_share")

        if raw_value is None:
            continue

        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            parameter_error = "Проверь введённые значения коэффициентов."
            continue

        if not limits["min"] <= value <= limits["max"]:
            parameter_error = (
                f"Для культуры «{limits['label']}» допустимо значение "
                f"от {limits['min']} до {limits['max']}%."
            )
            continue

        custom_shares[code] = value

    if selected_scenario == "custom":
        result = get_custom_region_scenario_result(
            df=df,
            region=selected_region,
            year=selected_year,
            custom_shares=custom_shares,
        )
    else:
        result = get_region_scenario_result(
            df=df,
            region=selected_region,
            year=selected_year,
            scenario_id=selected_scenario,
        )

    return {
        "regions": regions,
        "years": years,
        "scenarios": scenarios,
        "selected_region": selected_region,
        "selected_year": selected_year,
        "selected_scenario": selected_scenario,
        "custom_shares": custom_shares,
        "custom_ranges": CUSTOM_RANGES,
        "parameter_error": parameter_error,
        "result": result,
        "regional_profile": get_regional_profile(
            selected_region,
            selected_year,
        ),
    }


def index(request):
    """Главная аналитическая страница AgroScenario."""

    context = get_dashboard_data(request)

    comparison_regions = get_comparison_regions()

    default_a = (
        "Ростовская область"
        if "Ростовская область" in comparison_regions
        else comparison_regions[0]
    )
    default_b = (
        "Краснодарский край"
        if "Краснодарский край" in comparison_regions
        else comparison_regions[1]
    )

    selected_compare_a = request.GET.get("compare_a", default_a)
    selected_compare_b = request.GET.get("compare_b", default_b)

    region_comparison = None
    comparison_error = None

    if request.GET.get("compare") == "1":
        if selected_compare_a not in comparison_regions:
            comparison_error = "Первый регион отсутствует в рейтинге 2024 года."
        elif selected_compare_b not in comparison_regions:
            comparison_error = "Второй регион отсутствует в рейтинге 2024 года."
        elif selected_compare_a == selected_compare_b:
            comparison_error = "Выбери два разных региона."
        else:
            region_comparison = get_region_comparison(
                selected_compare_a,
                selected_compare_b,
            )

    context.update({
        "comparison_regions": comparison_regions,
        "selected_compare_a": selected_compare_a,
        "selected_compare_b": selected_compare_b,
        "region_comparison": region_comparison,
        "comparison_error": comparison_error,
    })

    return render(
        request,
        "dashboard/index.html",
        context,
    )


def export_csv(request):
    """Выгружает результаты выбранного сценария в CSV."""

    context = get_dashboard_data(request)

    if (
        context["selected_scenario"] == "custom"
        and context["parameter_error"]
    ):
        return HttpResponseBadRequest(context["parameter_error"])

    result = context["result"]

    output = io.StringIO()
    writer = csv.writer(output, delimiter=";", lineterminator="\n")

    writer.writerow([
        "Регион",
        "Год",
        "Сценарий",
        "Культура",
        "Теоретический потенциал, тыс. тонн",
        "Доля изъятия, %",
        "Условно изымаемая масса, тыс. тонн",
        "Остаётся на поле, тыс. тонн",
        "Статус расчёта",
        "Источник коэффициента",
    ])

    for crop in result["crops"]:
        writer.writerow([
            result["region"],
            result["year"],
            result["scenario_name"],
            crop["name"],
            (
                ""
                if crop["potential"] is None
                else f'{crop["potential"]:.2f}'
            ),
            (
                ""
                if crop["removal_share_pct"] is None
                else f'{crop["removal_share_pct"]:.1f}'
            ),
            (
                ""
                if crop["removed"] is None
                else f'{crop["removed"]:.2f}'
            ),
            (
                ""
                if crop["retained"] is None
                else f'{crop["retained"]:.2f}'
            ),
            crop["status_name"],
            crop["source_id"] or "",
        ])

    response = HttpResponse(
        "\ufeff" + output.getvalue(),
        content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = (
        f'attachment; filename="agroscenario_{result["year"]}_'
        f'{result["scenario_id"]}.csv"'
    )

    return response
