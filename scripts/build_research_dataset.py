"""Build the AgroScenario regional panel from the Rosstat Excel workbook."""

from collections import Counter
from pathlib import Path
import re

import pandas as pd
from openpyxl import load_workbook


BASE_DIR = Path(__file__).resolve().parents[1]
SOURCE_FILE = BASE_DIR / "data" / "raw" / "pril_selhoz_2025.xlsx"
OUTPUT_DIR = BASE_DIR / "data" / "processed"

YEARS = [2015, 2020, 2021, 2022, 2023, 2024]

# Sheet and crop-section configuration based on the workbook structure.
AREA_CROP_SECTIONS = {
    "Пшеница озимая": ("2.7", "wheat_area_winter_th_ha"),
    "Пшеница яровая": ("2.7", "wheat_area_spring_th_ha"),
    "Подсолнечник": ("2.8", "sunflower_area_th_ha"),
    "Соя": ("2.8", "soy_area_th_ha"),
    "Рапс": ("2.8", "rapeseed_area_th_ha"),
}

PRODUCTION_SHEETS = {
    "2.16": "wheat_production_th_t",
    "2.21": "sunflower_production_th_t",
    "2.23": "soy_production_th_t",
    "2.25": "rapeseed_production_th_t",
}

YIELD_SHEETS = {
    "2.17": "wheat_yield_winter_c_ha",
    "2.18": "wheat_yield_spring_c_ha",
    "2.22": "sunflower_yield_c_ha",
    "2.24": "soy_yield_c_ha",
    "2.26": "rapeseed_yield_c_ha",
}


def clean_text(value):
    """Normalize whitespace in source labels and marker cells."""
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_region(value):
    """Normalize labels but preserve territorial qualifiers from Rosstat."""
    name = clean_text(value)
    name = re.sub(r"\s*\d+\)\s*$", "", name)
    # Important: do not remove 'без автономного округа/округов'.
    # These are distinct, non-overlapping statistical territories.
    return name.strip()


def is_aggregate_or_note(name):
    """Exclude national totals, federal districts, explanatory rows and notes."""
    lowered = name.casefold()
    return (
        not name
        or lowered == "российская федерация"
        or "федеральный округ" in lowered
        or lowered.startswith("в том числе")
        or lowered.startswith("1)")
        or lowered.startswith("2)")
        or lowered.startswith("данные не публикуются")
        or lowered == "к содержанию"
        # These rows include autonomous okrugs; the workbook also publishes
        # disaggregated rows for the oblast without the okrug(s) plus the okrug(s)
        # themselves. Keep the disaggregated rows to avoid overlapping territories.
        or lowered in {"архангельская область", "тюменская область"}
    )


def normalize_marker(marker):
    """Normalize whitespace and common dash variants for marker classification."""
    marker = clean_text(marker)
    marker = re.sub(r"\s+", "", marker)
    return marker.replace("–", "-").replace("—", "-")


def marker_interpretation(marker):
    """Describe Rosstat marker meanings used in the source workbook."""
    normalized = normalize_marker(marker)
    if normalized == "-":
        return "Явление отсутствует; в числовом наборе представлено как 0"
    if normalized in {"…", "..."}:
        return "Данных не имеется; значение оставлено пропущенным"
    if normalized in {"…1)", "...1)"}:
        return "Данные не опубликованы по причине конфиденциальности; значение пропущено"
    return "Неизвестное обозначение; требуется ручная проверка"


def parse_source_value(value, marker_counter, sheet_name, metric_name):
    """Parse numeric values and preserve the meaning of Rosstat markers.

    Rosstat convention: '-' means the phenomenon is absent and can be coded
    as zero. An ellipsis means data are unavailable. The workbook's footnote
    1) states that values marked with 1) are withheld for confidentiality.
    Those latter cases remain NaN, never zero.
    """
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)

    marker = clean_text(value)
    if not marker:
        return float("nan")

    marker_counter[(sheet_name, metric_name, marker)] += 1
    normalized = normalize_marker(marker)

    if normalized == "-":
        return 0.0

    # Ellipsis / confidential values and unknown textual markers stay missing.
    return float("nan")


def get_year_columns(worksheet):
    """Map annual numeric year headers in row 4 to Excel column positions."""
    columns = {}
    for column in range(2, 10):
        value = worksheet.cell(4, column).value
        if isinstance(value, (int, float)) and int(value) in YEARS:
            columns[int(value)] = column
    return columns


def extract_region_rows(
    worksheet,
    metric_name,
    marker_counter,
    start_row=5,
    end_row=None,
):
    """Extract region/year values from a one-indicator worksheet."""
    if end_row is None:
        end_row = worksheet.max_row

    year_columns = get_year_columns(worksheet)
    extracted = {}

    for row_number in range(start_row, end_row + 1):
        region = normalize_region(worksheet.cell(row_number, 1).value)
        if is_aggregate_or_note(region):
            continue

        for year in YEARS:
            source_column = year_columns.get(year)
            if source_column is None:
                value = float("nan")
            else:
                value = parse_source_value(
                    worksheet.cell(row_number, source_column).value,
                    marker_counter,
                    worksheet.title,
                    metric_name,
                )
            extracted[(region, year)] = value

    return extracted


def find_section_bounds(worksheet, section_name):
    """Find a crop block whose heading is in column B and data starts below."""
    section_headers = []

    for row_number in range(5, worksheet.max_row + 1):
        column_a = worksheet.cell(row_number, 1).value
        column_b = worksheet.cell(row_number, 2).value
        columns_c_to_g_empty = all(
            worksheet.cell(row_number, column).value is None
            for column in range(3, 8)
        )

        if (
            column_a is None
            and isinstance(column_b, str)
            and clean_text(column_b)
            and columns_c_to_g_empty
        ):
            section_headers.append((row_number, clean_text(column_b)))

    target_index = next(
        (
            index
            for index, (_, title) in enumerate(section_headers)
            if title.casefold() == section_name.casefold()
        ),
        None,
    )

    if target_index is None:
        raise ValueError(
            f"Раздел '{section_name}' не найден на листе {worksheet.title}"
        )

    start_row = section_headers[target_index][0] + 1
    if target_index + 1 < len(section_headers):
        end_row = section_headers[target_index + 1][0] - 1
    else:
        end_row = worksheet.max_row

    return start_row, end_row


def extract_crop_section(worksheet, section_name, metric_name, marker_counter):
    """Extract one crop block from a multi-section area worksheet."""
    start_row, end_row = find_section_bounds(worksheet, section_name)
    return extract_region_rows(
        worksheet,
        metric_name,
        marker_counter,
        start_row=start_row,
        end_row=end_row,
    )


def add_metric(panel, metric_values, column_name):
    """Merge an extracted metric into the regional/year panel."""
    for (region, year), value in metric_values.items():
        key = (region, year)
        panel.setdefault(key, {"region": region, "year": year})[column_name] = value


def build_quality_report(dataframe, metric_columns, output_path):
    """Write valid, zero and missing counts by metric and year."""
    rows = []
    for metric in metric_columns:
        for year, year_frame in dataframe.groupby("year"):
            values = year_frame[metric]
            total = len(values)
            missing = int(values.isna().sum())
            zero = int(values.eq(0).sum())
            valid = int(values.notna().sum())
            rows.append(
                {
                    "metric": metric,
                    "year": int(year),
                    "total_regions": total,
                    "valid_values": valid,
                    "zero_values": zero,
                    "missing_values": missing,
                    "missing_percent": round(missing / total * 100, 2) if total else 0,
                }
            )

    pd.DataFrame(rows).to_csv(output_path, index=False, encoding="utf-8-sig")


def build_dataset():
    if not SOURCE_FILE.exists():
        raise FileNotFoundError(f"Не найден исходный файл Росстата: {SOURCE_FILE}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    workbook = load_workbook(SOURCE_FILE, read_only=False, data_only=True)

    required_sheets = {sheet for sheet, _ in AREA_CROP_SECTIONS.values()}
    required_sheets.update(PRODUCTION_SHEETS)
    required_sheets.update(YIELD_SHEETS)
    missing_sheets = sorted(required_sheets - set(workbook.sheetnames))
    if missing_sheets:
        workbook.close()
        raise ValueError(f"В книге отсутствуют необходимые листы: {missing_sheets}")

    marker_counter = Counter()
    panel = {}

    # Sown area for each crop section.
    for section_name, (sheet_name, column_name) in AREA_CROP_SECTIONS.items():
        values = extract_crop_section(
            workbook[sheet_name], section_name, column_name, marker_counter
        )
        add_metric(panel, values, column_name)

    # Gross harvest. The 2016-2020 average is a text header and is excluded.
    for sheet_name, column_name in PRODUCTION_SHEETS.items():
        values = extract_region_rows(
            workbook[sheet_name], column_name, marker_counter
        )
        add_metric(panel, values, column_name)

    # Wheat yield is kept separately for winter and spring wheat.
    for sheet_name, column_name in YIELD_SHEETS.items():
        values = extract_region_rows(
            workbook[sheet_name], column_name, marker_counter
        )
        add_metric(panel, values, column_name)

    workbook.close()

    dataframe = pd.DataFrame(panel.values())
    dataframe = dataframe.sort_values(["region", "year"]).reset_index(drop=True)

    # Total wheat area is known only if both winter and spring areas are known.
    dataframe["wheat_area_total_th_ha"] = dataframe[
        ["wheat_area_winter_th_ha", "wheat_area_spring_th_ha"]
    ].sum(axis=1, min_count=2)

    ordered_columns = ["region", "year"] + [
        column for column in dataframe.columns if column not in {"region", "year"}
    ]
    dataframe = dataframe[ordered_columns]

    panel_path = OUTPUT_DIR / "regional_agriculture_panel.csv"
    dataframe.to_csv(panel_path, index=False, encoding="utf-8-sig")

    marker_rows = [
        {
            "source_sheet": sheet,
            "metric": metric,
            "source_marker": marker,
            "interpretation": marker_interpretation(marker),
            "count": count,
        }
        for (sheet, metric, marker), count in sorted(marker_counter.items())
    ]
    marker_report_path = OUTPUT_DIR / "source_markers_report.csv"
    pd.DataFrame(
        marker_rows,
        columns=["source_sheet", "metric", "source_marker", "interpretation", "count"],
    ).to_csv(marker_report_path, index=False, encoding="utf-8-sig")

    metric_columns = [column for column in dataframe.columns if column not in {"region", "year"}]
    quality_report_path = OUTPUT_DIR / "data_quality_by_year.csv"
    build_quality_report(dataframe, metric_columns, quality_report_path)

    print("=" * 68)
    print("АГРОСЦЕНАРИЙ — ФОРМИРОВАНИЕ ИССЛЕДОВАТЕЛЬСКОГО ДАТАСЕТА")
    print("=" * 68)
    print(f"Строк: {len(dataframe)}")
    print(f"Уникальных регионов: {dataframe['region'].nunique()}")
    print(f"Годы: {sorted(dataframe['year'].unique().tolist())}")
    print(f"Количество столбцов: {len(dataframe.columns)}")
    print(f"Датасет: {panel_path}")
    print(f"Отчёт по маркерам: {marker_report_path}")
    print(f"Отчёт качества: {quality_report_path}")
    print("\nКоличество региональных наблюдений по годам:")
    print(dataframe.groupby("year").size().to_string())
    print("\nКоличество пропусков по показателям:")
    print(dataframe.isna().sum().to_string())
    print("\nКоличество нулевых значений по показателям:")
    print(dataframe[metric_columns].eq(0).sum().to_string())
    print("\nПервые пять строк:")
    print(dataframe.head().to_string(index=False))
    print("\nФормирование датасета завершено.")


if __name__ == "__main__":
    build_dataset()
