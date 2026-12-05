from django.shortcuts import render

from .services import (
    get_custom_region_scenario_result,
    get_filter_options,
    get_region_scenario_result,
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


def index(request):
    """Главная аналитическая страница AgroScenario."""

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

    context = {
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
    }

    return render(request, "dashboard/index.html", context)
