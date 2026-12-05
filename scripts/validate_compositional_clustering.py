from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import (
    adjusted_rand_score,
    calinski_harabasz_score,
    davies_bouldin_score,
    silhouette_score,
)


BASE_DIR = Path(__file__).resolve().parents[1]
INPUT_FILE = BASE_DIR / "data" / "processed" / "residue_potential_by_region_year.csv"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
FIGURES_DIR = BASE_DIR / "reports" / "figures"
DOCS_DIR = BASE_DIR / "docs" / "research"

YEAR = 2024
K = 2
RANDOM_STATE = 42
N_INIT = 100
ZERO_REPLACEMENT_DELTAS = (0.0001, 0.001, 0.005)

RESIDUE_COLUMNS = {
    "Пшеница": "wheat_dry_residue_base_th_t",
    "Подсолнечник": "sunflower_dry_residue_est_th_t",
    "Соя": "soy_dry_residue_est_th_t",
    "Рапс": "rapeseed_dry_residue_proxy_th_t",
}
FEATURE_COLUMNS = [
    "wheat_share",
    "sunflower_share",
    "soy_share",
    "rapeseed_share",
]
FEATURE_LABELS = {
    "wheat_share": "Пшеница",
    "sunflower_share": "Подсолнечник",
    "soy_share": "Соя",
    "rapeseed_share": "Рапс",
}


def require_columns(df: pd.DataFrame, columns: list[str]) -> None:
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError("В исходном CSV отсутствуют столбцы: " + ", ".join(missing))


def build_compositions(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return positive, complete four-part compositions and exclusion counts."""
    columns = list(RESIDUE_COLUMNS.values())
    complete = df.dropna(subset=columns).copy()
    complete = complete.drop_duplicates(subset=["region", "year"])

    parts = complete[columns].apply(pd.to_numeric, errors="coerce")
    if parts.isna().any().any():
        raise ValueError("После преобразования к числам обнаружены пропуски в компонентах.")
    if (parts < 0).any().any():
        raise ValueError("В компонентах обнаружены отрицательные значения.")

    total = parts.sum(axis=1)
    zero_mask = total <= 0
    positive_parts = parts.loc[~zero_mask].copy()
    positive_df = complete.loc[~zero_mask].copy()
    shares = positive_parts.div(positive_parts.sum(axis=1), axis=0)
    shares.columns = FEATURE_COLUMNS
    shares.index = positive_df.index

    exclusions = pd.DataFrame(
        {
            "category": [
                "territories_in_source",
                "complete_four_crop_rows",
                "zero_total_rows",
                "incomplete_rows",
                "positive_compositions_for_comparison",
            ],
            "count": [
                len(df),
                len(complete),
                int(zero_mask.sum()),
                int(df[columns].isna().any(axis=1).sum()),
                len(shares),
            ],
        }
    )
    return positive_df, shares, exclusions


def multiplicative_zero_replacement(row: np.ndarray, delta: float) -> np.ndarray:
    """Replace zeros by delta and proportionally rescale positive parts.

    This is a sensitivity-analysis device, not proof that structural zeros are
    small positive values. Delta is therefore varied and reported explicitly.
    """
    row = np.asarray(row, dtype=float)
    zero_mask = row == 0
    zero_count = int(zero_mask.sum())
    if zero_count == 0:
        return row.copy()
    if delta <= 0 or zero_count * delta >= 1:
        raise ValueError(f"Недопустимый delta={delta} для {zero_count} нулей.")

    result = row.copy()
    positive_mask = ~zero_mask
    positive_sum = float(result[positive_mask].sum())
    if positive_sum <= 0:
        raise ValueError("Невозможно заменить нули в композиции без положительных частей.")

    result[zero_mask] = delta
    result[positive_mask] *= (1.0 - zero_count * delta) / positive_sum
    return result


def clr_transform(matrix: np.ndarray) -> np.ndarray:
    """Centered log-ratio transform; input must contain positive values only."""
    if np.any(matrix <= 0):
        raise ValueError("CLR требует строго положительных компонентов.")
    logged = np.log(matrix)
    return logged - logged.mean(axis=1, keepdims=True)


def fit_and_score(x: np.ndarray, regions: list[str], representation: str,
                  baseline_labels: np.ndarray | None = None,
                  delta: float | None = None) -> tuple[dict, np.ndarray]:
    model = KMeans(n_clusters=K, random_state=RANDOM_STATE, n_init=N_INIT)
    labels = model.fit_predict(x)
    sizes = pd.Series(labels).value_counts().sort_values(ascending=False).tolist()
    soy_idx = FEATURE_COLUMNS.index("soy_share")
    # Cluster labels are arbitrary; identify the soy-dominant group by its mean soy share.
    soy_means = pd.DataFrame({"label": labels, "soy": shares_global[:, soy_idx]}).groupby("label")["soy"].mean()
    soy_dominant_label = int(soy_means.idxmax())
    soy_group_size = int((labels == soy_dominant_label).sum())

    row = {
        "representation": representation,
        "zero_replacement_delta": delta,
        "silhouette": float(silhouette_score(x, labels)),
        "davies_bouldin": float(davies_bouldin_score(x, labels)),
        "calinski_harabasz": float(calinski_harabasz_score(x, labels)),
        "ari_vs_raw_share_kmeans": (
            float(adjusted_rand_score(baseline_labels, labels))
            if baseline_labels is not None else 1.0
        ),
        "cluster_sizes_desc": ";".join(str(value) for value in sizes),
        "soy_dominant_cluster_size": soy_group_size,
    }
    return row, labels


def main() -> None:
    print("=" * 70)
    print("АГРОСЦЕНАРИЙ — ПРОВЕРКА КОМПОЗИЦИОННОЙ КЛАСТЕРИЗАЦИИ")
    print("=" * 70)

    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Не найден файл: {INPUT_FILE}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(INPUT_FILE)
    required = ["region", "year", *RESIDUE_COLUMNS.values()]
    require_columns(df, required)
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    year_df = df.loc[df["year"] == YEAR].copy()

    positive_df, shares, exclusions = build_compositions(year_df)
    if len(shares) < 10:
        raise ValueError(f"Недостаточно положительных композиций: {len(shares)}")

    global shares_global
    shares_global = shares.to_numpy(dtype=float)
    regions = positive_df["region"].astype(str).tolist()
    raw_x = shares.to_numpy(dtype=float)

    comparison_rows: list[dict] = []
    membership = positive_df[["region", "year"]].copy()
    membership = membership.reset_index(drop=True)

    # Baseline: reproduce the original K-Means on the four shares.
    baseline_row, baseline_labels = fit_and_score(
        raw_x, regions, "Raw shares (baseline)", baseline_labels=None
    )
    comparison_rows.append(baseline_row)
    membership["cluster_raw_shares"] = baseline_labels + 1

    # Hellinger representation: square-root shares; it supports true zeros
    # without inventing small positive values.
    hellinger_x = np.sqrt(raw_x)
    hellinger_row, hellinger_labels = fit_and_score(
        hellinger_x, regions, "Hellinger sqrt(shares)", baseline_labels
    )
    comparison_rows.append(hellinger_row)
    membership["cluster_hellinger"] = hellinger_labels + 1

    # CLR sensitivity analysis. Zeros are replaced by small positive values;
    # this assumption is questionable for structural non-cultivation zeros.
    clr_labels_by_delta: dict[float, np.ndarray] = {}
    for delta in ZERO_REPLACEMENT_DELTAS:
        replaced = np.vstack([
            multiplicative_zero_replacement(row, delta) for row in raw_x
        ])
        clr_x = clr_transform(replaced)
        clr_row, clr_labels = fit_and_score(
            clr_x, regions, f"CLR delta={delta:g}", baseline_labels, delta
        )
        comparison_rows.append(clr_row)
        clr_labels_by_delta[delta] = clr_labels
        membership[f"cluster_clr_delta_{delta:g}"] = clr_labels + 1

    comparison = pd.DataFrame(comparison_rows)
    comparison_path = PROCESSED_DIR / "clustering_geometry_comparison_2024.csv"
    comparison.to_csv(comparison_path, index=False, encoding="utf-8-sig")

    membership_path = PROCESSED_DIR / "clustering_geometry_membership_2024.csv"
    membership.to_csv(membership_path, index=False, encoding="utf-8-sig")

    exclusion_path = PROCESSED_DIR / "clustering_geometry_coverage_2024.csv"
    exclusions.to_csv(exclusion_path, index=False, encoding="utf-8-sig")

    # Build a compact chart for ARI relative to the original share-based result.
    plot_df = comparison.copy()
    plot_df["label"] = plot_df["representation"].str.replace("CLR delta=", "CLR, δ=", regex=False)
    fig, ax = plt.subplots(figsize=(11, 5.5))
    bars = ax.bar(plot_df["label"], plot_df["ari_vs_raw_share_kmeans"])
    ax.bar_label(bars, fmt="%.3f", padding=3)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Adjusted Rand Index (ARI)")
    ax.set_title("Сходство кластеризации с исходным K-Means, 2024")
    ax.tick_params(axis="x", rotation=18)
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    figure_path = FIGURES_DIR / "12_clustering_geometry_validation_2024.png"
    fig.savefig(figure_path, dpi=180)
    plt.close(fig)

    # Report regions in the soy-dominant group for each representation.
    soy_idx = FEATURE_COLUMNS.index("soy_share")
    region_output = positive_df[["region"]].copy().reset_index(drop=True)
    region_output["soy_share"] = raw_x[:, soy_idx]
    group_cols = {
        "raw_shares": baseline_labels,
        "hellinger": hellinger_labels,
        **{f"clr_delta_{delta:g}": labels for delta, labels in clr_labels_by_delta.items()},
    }
    soy_group_rows = []
    for method, labels in group_cols.items():
        tmp = pd.DataFrame({"region": regions, "soy_share": raw_x[:, soy_idx], "cluster": labels})
        means = tmp.groupby("cluster")["soy_share"].mean()
        selected_label = int(means.idxmax())
        for _, record in tmp.loc[tmp["cluster"] == selected_label].sort_values(
            "soy_share", ascending=False
        ).iterrows():
            soy_group_rows.append({
                "representation": method,
                "region": record["region"],
                "soy_share": record["soy_share"],
            })
    soy_group_path = PROCESSED_DIR / "soy_dominant_group_membership_2024.csv"
    pd.DataFrame(soy_group_rows).to_csv(soy_group_path, index=False, encoding="utf-8-sig")

    note = f"""# Проверка геометрии композиционных данных, {YEAR}

## Цель

Проверить, сохраняется ли найденное разделение регионов при разных способах
представления долей четырёх культур.

## Выборка

В анализ включены {len(positive_df)} территорий с полными данными и положительной
суммой четырёх оценок. Территории с нулевой суммой исключены из расчёта долей;
территории с пропусками не импутировались.

## Сравниваемые представления

1. Исходные доли четырёх культур (базовый эксперимент).
2. Hellinger: квадратные корни долей. Преобразование допускает нулевые доли
   и меняет геометрию расстояний без замены нулей.
3. CLR: центрированные логарифмические отношения после мультипликативной
   замены нулей значениями delta = {', '.join(map(str, ZERO_REPLACEMENT_DELTAS))}.

Для всех вариантов фиксировано k={K}, random_state={RANDOM_STATE}, n_init={N_INIT}.

## Ограничения CLR

CLR использует логарифмы компонентов и не определён для нулей. В этом наборе
часть нулей может быть структурной (культура не выращивалась), поэтому замена
нуля малым положительным числом является допущением. Результаты CLR приведены
только как анализ чувствительности к выбранному delta, а не как безусловно
предпочтительная модель.

## Результаты

{comparison.to_string(index=False)}

ARI сравнивает разбиение каждого метода с базовым K-Means. Значение 1 означает
одинаковое разбиение с точностью до перестановки номеров кластеров. Silhouette,
Davies–Bouldin и Calinski–Harabasz рассчитаны в соответствующем преобразованном
пространстве; их абсолютные значения между разными геометриями следует
интерпретировать осторожно.

Состав группы с наибольшей средней долей сои сохранён в
`data/processed/soy_dominant_group_membership_2024.csv`.

## Ограничение интерпретации

Все кластеры описывают сходство структуры предварительно рассчитанных
растительных остатков, а не фактическую доступность биомассы или качество
сельскохозяйственных предприятий. Надёжность выводов также зависит от
сопоставимости массовой базы литературных коэффициентов и статистики Росстата.
"""
    note_path = DOCS_DIR / "clustering_geometry_validation_2024.md"
    note_path.write_text(note, encoding="utf-8")

    print(f"Год анализа: {YEAR}")
    print(f"Территорий в источнике: {len(year_df)}")
    print(f"Положительных полных композиций: {len(shares)}")
    print("\nСравнение представлений (k=2):")
    print(comparison.round(4).to_string(index=False))
    print("\nГруппа с наибольшей средней долей сои:")
    soy_members = pd.DataFrame(soy_group_rows)
    print(soy_members.groupby("representation")["region"].apply(lambda s: ", ".join(s)).to_string())
    print("\nСозданы файлы:")
    for path in [comparison_path, membership_path, exclusion_path, soy_group_path, figure_path, note_path]:
        print(path)
    print("\nВАЖНО: CLR-результаты зависят от замены нулей; Hellinger не требует замены нулей.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"Ошибка анализа: {exc}") from exc
