from __future__ import annotations

from itertools import combinations
from pathlib import Path
import warnings

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.cluster import AgglomerativeClustering, KMeans
from sklearn.decomposition import PCA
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
MODELS_DIR = BASE_DIR / "models"
DOCS_DIR = BASE_DIR / "docs" / "research"

YEAR = 2024
RANDOM_STATE = 42
K_VALUES = range(2, 7)
N_INIT = 50
FEATURES = [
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
RESIDUE_COLUMNS = {
    "wheat_low": "wheat_dry_residue_low_th_t",
    "wheat_base": "wheat_dry_residue_base_th_t",
    "wheat_high": "wheat_dry_residue_high_th_t",
    "sunflower": "sunflower_dry_residue_est_th_t",
    "soy": "soy_dry_residue_est_th_t",
    "rapeseed": "rapeseed_dry_residue_proxy_th_t",
}


def require_columns(df: pd.DataFrame, columns: list[str]) -> None:
    missing = [column for column in columns if column not in df.columns]
    if missing:
        raise ValueError(
            "В исходном CSV отсутствуют обязательные столбцы: "
            + ", ".join(missing)
        )


def build_features(df: pd.DataFrame, wheat_column: str) -> pd.DataFrame:
    """Build crop-composition shares; total scale is deliberately excluded."""
    components = pd.DataFrame(
        {
            "wheat_share_source": pd.to_numeric(df[wheat_column], errors="coerce"),
            "sunflower_share_source": pd.to_numeric(
                df[RESIDUE_COLUMNS["sunflower"]], errors="coerce"
            ),
            "soy_share_source": pd.to_numeric(df[RESIDUE_COLUMNS["soy"]], errors="coerce"),
            "rapeseed_share_source": pd.to_numeric(
                df[RESIDUE_COLUMNS["rapeseed"]], errors="coerce"
            ),
        },
        index=df.index,
    )

    if components.isna().any().any():
        raise ValueError("Для кластеризации обнаружены пропуски в компонентах биомассы.")
    if (components < 0).any().any():
        raise ValueError("Обнаружены отрицательные расчётные объёмы биомассы.")

    totals = components.sum(axis=1)
    if (totals <= 0).any():
        bad_regions = df.loc[totals <= 0, "region"].astype(str).tolist()
        raise ValueError(
            "Нулевой суммарный потенциал не позволяет рассчитать доли. Территории: "
            + ", ".join(bad_regions)
        )

    shares = components.div(totals, axis=0)
    shares.columns = FEATURES
    return shares


def evaluate_clustering(x: pd.DataFrame, labels: np.ndarray) -> dict[str, float]:
    unique_labels = np.unique(labels)
    if len(unique_labels) < 2 or len(unique_labels) >= len(x):
        return {
            "silhouette": np.nan,
            "davies_bouldin": np.nan,
            "calinski_harabasz": np.nan,
        }
    return {
        "silhouette": float(silhouette_score(x, labels)),
        "davies_bouldin": float(davies_bouldin_score(x, labels)),
        "calinski_harabasz": float(calinski_harabasz_score(x, labels)),
    }


def main() -> None:
    print("=" * 68)
    print("АГРОСЦЕНАРИЙ — КЛАСТЕРИЗАЦИЯ РЕГИОНОВ ПО СТРУКТУРЕ БИОМАССЫ")
    print("=" * 68)

    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Не найден исходный файл: {INPUT_FILE}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(INPUT_FILE)
    required = ["region", "year", "all_four_crops_available", *RESIDUE_COLUMNS.values()]
    require_columns(df, required)

    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    year_df = df.loc[df["year"] == YEAR].copy()

    # Keep only rows where all four crop estimates can be derived.
    data_columns = [
        RESIDUE_COLUMNS["wheat_base"],
        RESIDUE_COLUMNS["sunflower"],
        RESIDUE_COLUMNS["soy"],
        RESIDUE_COLUMNS["rapeseed"],
    ]
    complete_data = year_df.dropna(subset=data_columns).copy()
    complete_data = complete_data.drop_duplicates(subset=["region", "year"])

    # Calculate the sum before constructing shares. A zero sum is a valid
    # observation for the selected four crops, but its composition is undefined.
    complete_data["total_dry_residue_base_th_t"] = complete_data[data_columns].sum(axis=1)
    zero_total_mask = complete_data["total_dry_residue_base_th_t"] <= 0
    zero_potential = complete_data.loc[zero_total_mask].copy()
    complete = complete_data.loc[~zero_total_mask].copy()

    # Preserve all exclusions with explicit reasons instead of failing or silently
    # assigning an arbitrary composition to zero-total territories.
    incomplete = year_df.loc[~year_df.index.isin(complete_data.index), ["region", "year"]].copy()
    if not incomplete.empty:
        incomplete["exclusion_reason"] = "missing_one_or_more_crop_estimates"

    if not zero_potential.empty:
        zero_excluded = zero_potential[["region", "year"]].copy()
        zero_excluded["exclusion_reason"] = "zero_total_for_selected_four_crops"
    else:
        zero_excluded = pd.DataFrame(columns=["region", "year", "exclusion_reason"])

    excluded = pd.concat([incomplete, zero_excluded], ignore_index=True)
    excluded_path = PROCESSED_DIR / "regions_excluded_from_clustering_2024.csv"
    excluded.to_csv(excluded_path, index=False, encoding="utf-8-sig")

    coverage = pd.DataFrame([
        {"category": "territories_in_source", "count": len(year_df)},
        {"category": "complete_four_crop_estimates", "count": len(complete_data)},
        {"category": "zero_total_for_selected_crops", "count": len(zero_potential)},
        {"category": "missing_one_or_more_estimates", "count": len(incomplete)},
        {"category": "eligible_for_clustering", "count": len(complete)},
    ])
    coverage_path = PROCESSED_DIR / "clustering_coverage_2024.csv"
    coverage.to_csv(coverage_path, index=False, encoding="utf-8-sig")

    if len(complete) < 12:
        raise ValueError(
            "Для кластеризации недостаточно положительных полных наблюдений: "
            f"{len(complete)}. Нулевые и неполные строки сохранены отдельно."
        )

    # Features are composition shares. They all use the same 0..1 scale and sum to 1.
    # Absolute total biomass is retained only for interpretation, not as a feature.
    x_base = build_features(complete, RESIDUE_COLUMNS["wheat_base"])

    print(f"Год анализа: {YEAR}")
    print(f"Территорий в источнике: {len(year_df)}")
    print(f"Полные данные по четырём культурам: {len(complete_data)}")
    print(f"Нулевой потенциал по четырём выбранным культурам: {len(zero_potential)}")
    print(f"Неполные данные хотя бы по одной культуре: {len(incomplete)}")
    print(f"Территорий, включённых в кластеризацию: {len(complete)}")
    print("Признаки: доли четырёх культур в расчётной массе сухих остатков")
    print("Абсолютный масштаб ресурсов не включён в признаки кластеризации.")

    # Compare K-Means and Ward hierarchical clustering for k=2..6.
    metric_rows: list[dict[str, object]] = []
    fitted_models: dict[int, KMeans] = {}
    labels_by_k: dict[int, np.ndarray] = {}

    max_k = min(max(K_VALUES), len(complete) - 1)
    for k in range(2, max_k + 1):
        km = KMeans(n_clusters=k, random_state=RANDOM_STATE, n_init=N_INIT)
        km_labels = km.fit_predict(x_base)
        fitted_models[k] = km
        labels_by_k[k] = km_labels
        km_metrics = evaluate_clustering(x_base, km_labels)
        metric_rows.append(
            {"algorithm": "KMeans", "k": k, **km_metrics, "inertia": float(km.inertia_)}
        )

        agg = AgglomerativeClustering(n_clusters=k, linkage="ward")
        agg_labels = agg.fit_predict(x_base)
        agg_metrics = evaluate_clustering(x_base, agg_labels)
        metric_rows.append(
            {"algorithm": "Agglomerative_Ward", "k": k, **agg_metrics, "inertia": np.nan}
        )

    metrics_df = pd.DataFrame(metric_rows)
    metrics_path = PROCESSED_DIR / "clustering_model_comparison_2024.csv"
    metrics_df.to_csv(metrics_path, index=False, encoding="utf-8-sig")

    km_metrics_df = metrics_df.loc[metrics_df["algorithm"] == "KMeans"].copy()
    # Silhouette is the primary exploratory selection metric; DB and CH are retained for review.
    best_row = km_metrics_df.sort_values(
        ["silhouette", "davies_bouldin"], ascending=[False, True]
    ).iloc[0]
    best_k = int(best_row["k"])
    best_model = fitted_models[best_k]
    best_labels = labels_by_k[best_k]

    # Stability check across random seeds at the selected k.
    seed_labels = []
    for seed in range(20):
        model = KMeans(n_clusters=best_k, random_state=seed, n_init=N_INIT)
        seed_labels.append(model.fit_predict(x_base))
    ari_values = [
        adjusted_rand_score(seed_labels[i], seed_labels[j])
        for i, j in combinations(range(len(seed_labels)), 2)
    ]
    stability_mean = float(np.mean(ari_values)) if ari_values else np.nan
    stability_min = float(np.min(ari_values)) if ari_values else np.nan

    # Sensitivity to the low/base/high wheat coefficient scenario, holding k constant.
    sensitivity_rows: list[dict[str, object]] = []
    for scenario, wheat_column in [
        ("low", RESIDUE_COLUMNS["wheat_low"]),
        ("base", RESIDUE_COLUMNS["wheat_base"]),
        ("high", RESIDUE_COLUMNS["wheat_high"]),
    ]:
        scenario_features = build_features(complete, wheat_column)
        scenario_model = KMeans(
            n_clusters=best_k, random_state=RANDOM_STATE, n_init=N_INIT
        )
        scenario_labels = scenario_model.fit_predict(scenario_features)
        sensitivity_rows.append(
            {
                "wheat_scenario": scenario,
                "k": best_k,
                "adjusted_rand_vs_base": float(
                    adjusted_rand_score(best_labels, scenario_labels)
                ),
                "silhouette": float(silhouette_score(scenario_features, scenario_labels)),
            }
        )

    sensitivity_df = pd.DataFrame(sensitivity_rows)
    sensitivity_path = PROCESSED_DIR / "clustering_wheat_sensitivity_2024.csv"
    sensitivity_df.to_csv(sensitivity_path, index=False, encoding="utf-8-sig")

    # Save region-level assignments and interpretation variables.
    result = complete[["region", "year", "total_dry_residue_base_th_t"]].copy()
    result["cluster"] = best_labels + 1
    for feature in FEATURES:
        result[feature] = x_base[feature].to_numpy()
    result["dominant_residue"] = x_base[FEATURES].idxmax(axis=1).map(FEATURE_LABELS)
    result = result.sort_values(["cluster", "total_dry_residue_base_th_t"], ascending=[True, False])
    assignments_path = PROCESSED_DIR / "region_clusters_2024.csv"
    result.to_csv(assignments_path, index=False, encoding="utf-8-sig")

    profile = result.groupby("cluster").agg(
        region_count=("region", "count"),
        median_total_residue_th_t=("total_dry_residue_base_th_t", "median"),
        mean_total_residue_th_t=("total_dry_residue_base_th_t", "mean"),
    )
    feature_means = result.groupby("cluster")[FEATURES].mean()
    profile = profile.join(feature_means)
    profile_path = PROCESSED_DIR / "cluster_profiles_2024.csv"
    profile.to_csv(profile_path, encoding="utf-8-sig")

    model_path = MODELS_DIR / "kmeans_residue_composition_2024.joblib"
    joblib.dump(
        {
            "model": best_model,
            "features": FEATURES,
            "feature_labels": FEATURE_LABELS,
            "year": YEAR,
            "selected_k": best_k,
            "selection_metric": "silhouette_score",
            "training_regions": result["region"].tolist(),
            "method_note": (
                "Exploratory clustering of crop shares in preliminary dry-residue estimates; "
                "not a supervised prediction model."
            ),
        },
        model_path,
    )

    # PCA is used only to display the four-dimensional clusters in two dimensions.
    pca = PCA(n_components=2)
    coordinates = pca.fit_transform(x_base)
    plot_df = pd.DataFrame(
        {
            "PC1": coordinates[:, 0],
            "PC2": coordinates[:, 1],
            "cluster": (best_labels + 1).astype(str),
            "region": complete["region"].to_numpy(),
        }
    )
    fig, ax = plt.subplots(figsize=(12, 8))
    sns.scatterplot(
        data=plot_df, x="PC1", y="PC2", hue="cluster", palette="Set2",
        s=90, edgecolor="black", linewidth=0.4, ax=ax
    )
    for _, row in plot_df.iterrows():
        ax.annotate(row["region"], (row["PC1"], row["PC2"]), xytext=(4, 3),
                    textcoords="offset points", fontsize=6, alpha=0.8)
    explained = pca.explained_variance_ratio_.sum() * 100
    ax.set_title(f"Кластеры регионов по структуре растительных остатков, {YEAR}\nPCA: первые две компоненты объясняют {explained:.1f}% дисперсии")
    ax.set_xlabel("Первая главная компонента")
    ax.set_ylabel("Вторая главная компонента")
    ax.legend(title="Кластер")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "09_region_clusters_pca_2024.png", dpi=180)
    plt.close(fig)

    # Cluster mean composition, annotated as percentages.
    heatmap_data = feature_means.rename(columns=FEATURE_LABELS) * 100
    fig, ax = plt.subplots(figsize=(10, max(4, 1.1 * len(heatmap_data))))
    sns.heatmap(
        heatmap_data, annot=True, fmt=".1f", cmap="YlGnBu",
        vmin=0, vmax=100, linewidths=0.5,
        cbar_kws={"label": "Средняя доля в структуре остатков, %"}, ax=ax
    )
    ax.set_title(f"Средняя структура расчётных растительных остатков по кластерам, {YEAR}")
    ax.set_xlabel("Культура")
    ax.set_ylabel("Кластер")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "10_cluster_composition_2024.png", dpi=180)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 5))
    cluster_sizes = result.groupby("cluster").size().sort_index()
    bars = ax.bar(cluster_sizes.index.astype(str), cluster_sizes.values)
    ax.bar_label(bars, padding=3)
    ax.set_title(f"Количество территорий в каждом кластере, {YEAR}")
    ax.set_xlabel("Кластер")
    ax.set_ylabel("Количество территорий")
    fig.tight_layout()
    fig.savefig(FIGURES_DIR / "11_cluster_sizes_2024.png", dpi=180)
    plt.close(fig)

    # Persist a concise research note with actual run results.
    selected_metrics = best_row.to_dict()
    note = f"""# Кластеризация регионов по структуре растительных остатков, {YEAR}

## Цель

Выявить группы территорий со схожей структурой предварительно оценённых сухих растительных остатков четырёх культур.

## Выборка

- Территорий в исходном срезе: {len(year_df)}.
- Территорий с полными данными по четырём культурам: {len(complete_data)}.
- Территорий с нулевой суммой по четырём выбранным культурам: {len(zero_potential)}.
- Территорий с неполными данными хотя бы по одной культуре: {len(incomplete)}.
- Территорий, включённых в кластеризацию: {len(complete)}.
- Год: {YEAR}.

Нулевые территории не являются ошибочными строками. Для них невозможно вычислить доли, поскольку сумма четырёх компонентов равна нулю. Они сохраняются отдельно и не получают искусственный кластер.

## Признаки модели

Используются четыре доли: пшеница, подсолнечник, соя и рапс. Каждая доля рассчитывается как объём остатков соответствующей культуры, делённый на сумму четырёх культур для данной территории.

Абсолютный объём биомассы не включён в признаки: это позволяет группировать территории по структуре ресурсного профиля, а не только по масштабу производства. Четыре доли имеют одинаковую шкалу 0–1 и в сумме равны 1; дополнительная стандартизация не применяется.

## Алгоритмы и оценка

Сравниваются K-Means и иерархическая кластеризация Ward для числа кластеров от 2 до {max_k}. Рассчитываются Silhouette Score, Davies–Bouldin Index и Calinski–Harabasz Index.

Выбранный для K-Means вариант: k = {best_k}.
- Silhouette Score: {selected_metrics.get('silhouette', float('nan')):.4f}.
- Davies–Bouldin Index: {selected_metrics.get('davies_bouldin', float('nan')):.4f}.
- Calinski–Harabasz Index: {selected_metrics.get('calinski_harabasz', float('nan')):.4f}.

Устойчивость K-Means при 20 начальных значениях random_state (сравнение попарных разбиений по ARI): среднее {stability_mean:.4f}, минимум {stability_min:.4f}.

## Чувствительность к коэффициенту пшеницы

Сравниваются низкий, базовый и высокий варианты коэффициента пшеницы при фиксированном выбранном k. Результаты представлены в `data/processed/clustering_wheat_sensitivity_2024.csv`.

## Результаты

Назначения кластеров: `data/processed/region_clusters_2024.csv`.
Профили кластеров: `data/processed/cluster_profiles_2024.csv`.
Сравнение моделей: `data/processed/clustering_model_comparison_2024.csv`.
Модель: `models/kmeans_residue_composition_2024.joblib`.

Графики: `reports/figures/09_region_clusters_pca_2024.png`, `10_cluster_composition_2024.png`, `11_cluster_sizes_2024.png`.

## Ограничения

Это кластеризация без учителя, а не прогнозирование и не классификация с известной правильной меткой. Номер кластера не является рейтингом.

Результаты зависят от предварительных коэффициентов образования остатков, полноты исходной статистики и выбранной выборки из {len(complete)} территорий. {len(zero_potential)} территории с нулевой суммой по четырём культурам и {len(incomplete)} территории с неполными данными сохранены в `regions_excluded_from_clustering_2024.csv` с причинами исключения. Нулевая сумма означает отсутствие расчётного потенциала именно по четырём выбранным культурам, а не отсутствие сельского хозяйства в целом. Оценка сухой массы не равна фактически собираемому или экологически допустимому объёму биомассы. PCA применяется только для двумерной визуализации и не используется для обучения K-Means.
"""
    (DOCS_DIR / "clustering_methodology_2024.md").write_text(note, encoding="utf-8")

    print("\nСравнение алгоритмов сохранено:", metrics_path)
    print(metrics_df.round(4).to_string(index=False))
    print(f"\nВыбранный K-Means: k={best_k}")
    print(f"Silhouette: {best_row['silhouette']:.4f}")
    print(f"Средний ARI устойчивости по 20 seed: {stability_mean:.4f}")
    print("\nЧувствительность к коэффициенту пшеницы:")
    print(sensitivity_df.round(4).to_string(index=False))
    print("\nРазмеры кластеров:")
    print(cluster_sizes.to_string())
    print("\nСозданы файлы:")
    for path in [assignments_path, profile_path, metrics_path, sensitivity_path, model_path,
                 coverage_path, excluded_path, DOCS_DIR / "clustering_methodology_2024.md"]:
        print(path)
    print("\nСозданы графики: 09_region_clusters_pca_2024.png, 10_cluster_composition_2024.png, 11_cluster_sizes_2024.png")
    print("\nВАЖНО: кластеры описывают сходство структуры расчётных остатков, а не качество хозяйств.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        raise SystemExit(f"Ошибка анализа: {exc}") from exc
