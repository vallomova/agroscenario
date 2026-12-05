"""Profile and validate the AgroScenario regional agriculture panel."""
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data" / "processed"
INPUT_FILE = DATA_DIR / "regional_agriculture_panel.csv"

YIELD_AREA_PAIRS = {
    "wheat_yield_winter_c_ha": "wheat_area_winter_th_ha",
    "wheat_yield_spring_c_ha": "wheat_area_spring_th_ha",
    "sunflower_yield_c_ha": "sunflower_area_th_ha",
    "soy_yield_c_ha": "soy_area_th_ha",
    "rapeseed_yield_c_ha": "rapeseed_area_th_ha",
}

CROP_AREA_PRODUCTION_PAIRS = {
    "wheat": ("wheat_area_total_th_ha", "wheat_production_th_t"),
    "sunflower": ("sunflower_area_th_ha", "sunflower_production_th_t"),
    "soy": ("soy_area_th_ha", "soy_production_th_t"),
    "rapeseed": ("rapeseed_area_th_ha", "rapeseed_production_th_t"),
}


def main() -> None:
    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Не найден датасет: {INPUT_FILE}")

    df = pd.read_csv(INPUT_FILE, encoding="utf-8-sig")
    required = {"region", "year", *YIELD_AREA_PAIRS.keys(), *YIELD_AREA_PAIRS.values()}
    missing_columns = sorted(required - set(df.columns))
    if missing_columns:
        raise ValueError(f"В датасете отсутствуют обязательные столбцы: {missing_columns}")

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    metric_columns = [c for c in df.columns if c not in {"region", "year"}]
    summary_rows = []
    for metric in metric_columns:
        values = pd.to_numeric(df[metric], errors="coerce")
        total = len(values)
        missing = int(values.isna().sum())
        zero = int(values.eq(0).sum())
        summary_rows.append({
            "metric": metric,
            "total_rows": total,
            "valid_values": int(values.notna().sum()),
            "missing_values": missing,
            "missing_percent": round(missing / total * 100, 2) if total else 0,
            "zero_values": zero,
            "zero_percent": round(zero / total * 100, 2) if total else 0,
            "negative_values": int(values.lt(0).sum()),
            "minimum": values.min(),
            "median": values.median(),
            "maximum": values.max(),
        })

    summary = pd.DataFrame(summary_rows)
    summary_path = DATA_DIR / "data_quality_summary.csv"
    summary.to_csv(summary_path, index=False, encoding="utf-8-sig")

    # Diagnose whether zero yield means the corresponding crop was not grown.
    yield_rows = []
    for yield_col, area_col in YIELD_AREA_PAIRS.items():
        area = pd.to_numeric(df[area_col], errors="coerce")
        yld = pd.to_numeric(df[yield_col], errors="coerce")
        yield_rows.append({
            "yield_metric": yield_col,
            "area_metric": area_col,
            "rows": len(df),
            "area_zero_yield_zero": int((area.eq(0) & yld.eq(0)).sum()),
            "area_zero_yield_positive": int((area.eq(0) & yld.gt(0)).sum()),
            "area_positive_yield_zero": int((area.gt(0) & yld.eq(0)).sum()),
            "area_positive_yield_missing": int((area.gt(0) & yld.isna()).sum()),
            "area_missing_yield_zero": int((area.isna() & yld.eq(0)).sum()),
            "area_missing_yield_positive": int((area.isna() & yld.gt(0)).sum()),
        })

    yield_report = pd.DataFrame(yield_rows)
    yield_report_path = DATA_DIR / "yield_applicability_report.csv"
    yield_report.to_csv(yield_report_path, index=False, encoding="utf-8-sig")

    # Create an analysis copy: preserve the source-faithful panel, but mark yield
    # as not applicable when the corresponding sown area is explicitly zero.
    analysis = df.copy()
    for yield_col, area_col in YIELD_AREA_PAIRS.items():
        area = pd.to_numeric(analysis[area_col], errors="coerce")
        yld = pd.to_numeric(analysis[yield_col], errors="coerce")
        analysis.loc[area.eq(0) & yld.eq(0), yield_col] = pd.NA
        crop_name = yield_col.replace("_yield_c_ha", "")
        analysis[f"{crop_name}_present"] = area.gt(0).where(area.notna(), pd.NA).astype("Int64")

    analysis_path = DATA_DIR / "regional_agriculture_panel_analysis.csv"
    analysis.to_csv(analysis_path, index=False, encoding="utf-8-sig")

    duplicate_pairs = int(df.duplicated(["region", "year"]).sum())
    years = sorted(pd.to_numeric(df["year"], errors="coerce").dropna().astype(int).unique().tolist())
    counts_by_year = df.groupby("year").size().to_dict()
    negative_total = int((df[metric_columns].apply(pd.to_numeric, errors="coerce") < 0).sum().sum())

    # Area/production consistency checks: these are flags for review, not automatic errors.
    consistency_rows = []
    for crop, (area_col, production_col) in CROP_AREA_PRODUCTION_PAIRS.items():
        area = pd.to_numeric(df[area_col], errors="coerce")
        production = pd.to_numeric(df[production_col], errors="coerce")
        consistency_rows.append({
            "crop": crop,
            "area_zero_production_positive": int((area.eq(0) & production.gt(0)).sum()),
            "area_positive_production_zero": int((area.gt(0) & production.eq(0)).sum()),
            "area_missing_production_positive": int((area.isna() & production.gt(0)).sum()),
            "production_missing_area_positive": int((production.isna() & area.gt(0)).sum()),
        })
    consistency_path = DATA_DIR / "area_production_consistency.csv"
    pd.DataFrame(consistency_rows).to_csv(consistency_path, index=False, encoding="utf-8-sig")

    print("=" * 68)
    print("АГРОСЦЕНАРИЙ — ПРОФИЛИРОВАНИЕ И КОНТРОЛЬ КАЧЕСТВА ДАННЫХ")
    print("=" * 68)
    print(f"Размер датасета: {df.shape}")
    print(f"Уникальные территориальные единицы: {df['region'].nunique()}")
    print(f"Годы: {years}")
    print(f"Дубликаты пар регион-год: {duplicate_pairs}")
    print(f"Наблюдений по годам: {counts_by_year}")
    print(f"Отрицательные значения среди числовых показателей: {negative_total}")
    print("\nКачество исходных числовых показателей:")
    print(summary[["metric", "missing_values", "missing_percent", "zero_values", "negative_values"]].to_string(index=False))
    print("\nПрименимость показателей урожайности:")
    print(yield_report.to_string(index=False))
    print("\nПроверки согласованности площади и валового сбора:")
    print(pd.DataFrame(consistency_rows).to_string(index=False))
    print("\nСозданы файлы:")
    print(summary_path)
    print(yield_report_path)
    print(consistency_path)
    print(analysis_path)
    print("\nИсходный regional_agriculture_panel.csv не изменён.")


if __name__ == "__main__":
    main()
