from __future__ import annotations

from itertools import combinations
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
K_VALUES = range(2, 7)
RANDOM_STATE = 42
N_INIT = 100
N_SUBSAMPLES = 50
SUBSAMPLE_FRACTION = 0.80

RESIDUE_COLUMNS = {
    "wheat": "wheat_dry_residue_base_th_t",
    "sunflower": "sunflower_dry_residue_est_th_t",
    "soy": "soy_dry_residue_est_th_t",
    "rapeseed": "rapeseed_dry_residue_proxy_th_t",
}
FEATURE_COLUMNS = ["wheat_share", "sunflower_share", "soy_share", "rapeseed_share"]
FEATURE_LABELS = {
    "wheat_share": "Пшеница",
    "sunflower_share": "Подсолнечник",
    "soy_share": "Соя",
    "rapeseed_share": "Рапс",
}


def main() -> None:
    print("=" * 70)
    print("АГРОСЦЕНАРИЙ — ВЫБОР ЧИСЛА КЛАСТЕРОВ В HELLINGER-ПРЕДСТАВЛЕНИИ")
    print("=" * 70)

    if not INPUT_FILE.exists():
        raise FileNotFoundError(f"Не найден исходный файл: {INPUT_FILE}")

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(INPUT_FILE)
    required = ["region", "year", *RESIDUE_COLUMNS.values()]
    missing_columns = [column for column in required if column not in df.columns]
    if missing_columns:
        raise ValueError("В исходном файле отсутствуют столбцы: " + ", ".join(missing_columns))

    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    year_df = df.loc[df["year"] == YEAR].copy()
    components = year_df[list(RESIDUE_COLUMNS.values())].apply(pd.to_numeric, errors="coerce")
    complete_mask = components.notna().all(axis=1)
    complete = year_df.loc[complete_mask].copy()
    components = components.loc[complete_mask]
    totals = components.sum(axis=1)
    positive_mask = totals > 0
    complete = complete.loc[positive_mask].copy()
    components = components.loc[positive_mask]

    if len(complete) < max(K_VALUES) + 1:
        raise ValueError(f"Недостаточно положительных полных композиций: {len(complete)}")

    shares = components.div(components.sum(axis=1), axis=0)
    shares.columns = FEATURE_COLUMNS
    x_hellinger = np.sqrt(shares.to_numpy(dtype=float))
    regions = complete["region"].astype(str).to_numpy()

    print(f"Год анализа: {YEAR}")
    print(f"Территорий в источнике: {len(year_df)}")
    print(f"Полных положительных композиций: {len(complete)}")
    print(f"Представление: квадратный корень из долей (Hellinger)")
    print(f"Перебираем k: {list(K_VALUES)}")
    print(f"Проверка устойчивости: {N_SUBSAMPLES} подвыборок по {SUBSAMPLE_FRACTION:.0%}")

    metric_rows: list[dict[str, object]] = []
    profile_rows: list[dict[str, object]] = []
    fitted_labels: dict[int, np.ndarray] = {}

    for k in K_VALUES:
        model = KMeans(n_clusters=k, random_state=RANDOM_STATE, n_init=N_INIT)
        labels = model.fit_predict(x_hellinger)
        fitted_labels[k] = labels
        sizes = pd.Series(labels).value_counts().sort_values(ascending=False).tolist()

        metric_rows.append({
            "representation": "Hellinger_sqrt_shares",
            "k": k,
            "silhouette": float(silhouette_score(x_hellinger, labels)),
            "davies_bouldin": float(davies_bouldin_score(x_hellinger, labels)),
            "calinski_harabasz": float(calinski_harabasz_score(x_hellinger, labels)),
            "inertia": float(model.inertia_),
            "cluster_sizes_desc": ";".join(str(value) for value in sizes),
            "smallest_cluster_size": int(min(sizes)),
        })

        profile_frame = shares.copy()
        profile_frame["region"] = regions
        profile_frame["cluster"] = labels + 1
        profile = profile_frame.groupby("cluster")[FEATURE_COLUMNS].mean().reset_index()
        counts = profile_frame.groupby("cluster").size().rename("region_count")
        profile = profile.merge(counts, on="cluster")
        for row in profile.to_dict(orient="records"):
            profile_rows.append({"k": k, **row})

    metrics = pd.DataFrame(metric_rows)
    metrics_path = PROCESSED_DIR / "hellinger_kmeans_selection_2024.csv"
    metrics.to_csv(metrics_path, index=False, encoding="utf-8-sig")

    profiles = pd.DataFrame(profile_rows)
    profiles_path = PROCESSED_DIR / "hellinger_cluster_profiles_by_k_2024.csv"
    profiles.to_csv(profiles_path, index=False, encoding="utf-8-sig")

    # Subsample stability: each model is fitted on 80% of territories, then
    # predicts all 50; ARI compares the resulting full-sample assignments.
    rng = np.random.default_rng(RANDOM_STATE)
    stability_rows: list[dict[str, object]] = []
    sample_size = max(max(K_VALUES) + 1, int(np.ceil(len(complete) * SUBSAMPLE_FRACTION)))

    for k in K_VALUES:
        predictions: list[np.ndarray] = []
        for run in range(N_SUBSAMPLES):
            selected = rng.choice(len(complete), size=sample_size, replace=False)
            model = KMeans(n_clusters=k, random_state=run, n_init=N_INIT)
            model.fit(x_hellinger[selected])
            predictions.append(model.predict(x_hellinger))

        pairwise_ari = [
            adjusted_rand_score(predictions[i], predictions[j])
            for i, j in combinations(range(len(predictions)), 2)
        ]
        stability_rows.append({
            "k": k,
            "subsample_fraction": SUBSAMPLE_FRACTION,
            "subsample_runs": N_SUBSAMPLES,
            "mean_pairwise_ari": float(np.mean(pairwise_ari)),
            "median_pairwise_ari": float(np.median(pairwise_ari)),
            "minimum_pairwise_ari": float(np.min(pairwise_ari)),
        })

    stability = pd.DataFrame(stability_rows)
    stability_path = PROCESSED_DIR / "hellinger_subsample_stability_2024.csv"
    stability.to_csv(stability_path, index=False, encoding="utf-8-sig")

    # Plot the separation metrics and subsample stability for transparent review.
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2))
    bars = axes[0].bar(metrics["k"].astype(str), metrics["silhouette"])
    axes[0].bar_label(bars, fmt="%.3f", padding=3)
    axes[0].set_title("Silhouette Score")
    axes[0].set_xlabel("Число кластеров (k)")
    axes[0].set_ylim(0, max(0.8, float(metrics["silhouette"].max()) + 0.12))
    axes[0].grid(axis="y", alpha=0.25)

    bars = axes[1].bar(metrics["k"].astype(str), metrics["davies_bouldin"])
    axes[1].bar_label(bars, fmt="%.3f", padding=3)
    axes[1].set_title("Davies–Bouldin Index")
    axes[1].set_xlabel("Число кластеров (k)")
    axes[1].grid(axis="y", alpha=0.25)

    bars = axes[2].bar(stability["k"].astype(str), stability["mean_pairwise_ari"])
    axes[2].bar_label(bars, fmt="%.3f", padding=3)
    axes[2].set_title("Устойчивость на подвыборках (ARI)")
    axes[2].set_xlabel("Число кластеров (k)")
    axes[2].set_ylim(0, 1.08)
    axes[2].grid(axis="y", alpha=0.25)

    fig.suptitle("Выбор числа кластеров: Hellinger + K-Means, 2024")
    fig.tight_layout()
    figure_path = FIGURES_DIR / "13_hellinger_k_selection_2024.png"
    fig.savefig(figure_path, dpi=180)
    plt.close(fig)

    # The report deliberately does not choose k automatically: metrics and
    # cluster-size balance must be interpreted together.
    best_silhouette_k = int(metrics.loc[metrics["silhouette"].idxmax(), "k"])
    best_db_k = int(metrics.loc[metrics["davies_bouldin"].idxmin(), "k"])
    best_stability_k = int(stability.loc[stability["mean_pairwise_ari"].idxmax(), "k"])

    report_lines = [
        "# Выбор числа кластеров в Hellinger-представлении (2024)",
        "",
        f"Число территорий: {len(year_df)}.",
        f"Полных положительных композиций: {len(complete)}.",
        f"Hellinger-преобразование: квадратный корень из четырёх долей.",
        "K-Means оценивался для k от 2 до 6.",
        "",
        "## Лучшие значения отдельных метрик",
        f"- Максимальный Silhouette Score: k={best_silhouette_k}.",
        f"- Минимальный Davies–Bouldin Index: k={best_db_k}.",
        f"- Максимальная средняя устойчивость на подвыборках: k={best_stability_k}.",
        "",
        "Автоматический выбор окончательного k не выполняется. Метрики рассматриваются вместе",
        "с размерами кластеров, их содержательной интерпретацией и устойчивостью к изменению выборки.",
        "Проверка устойчивости выполнена методом многократного обучения на 80% территорий",
        "с последующим прогнозированием меток для всей исходной выборки.",
        "",
        "## Ограничения",
        "- Выводы относятся к 50 территориям с полными положительными композициями за 2024 год.",
        "- Нулевые по всем четырём культурам и неполные наблюдения не входят в кластеризацию.",
        "- Кластеры описывают структуру расчётных остатков, а не качество хозяйств.",
        "- Hellinger-преобразование сохраняет нулевые доли без искусственной замены нулей.",
        "",
        "## Файлы результатов",
        f"- `{metrics_path.relative_to(BASE_DIR)}`",
        f"- `{profiles_path.relative_to(BASE_DIR)}`",
        f"- `{stability_path.relative_to(BASE_DIR)}`",
        f"- `{figure_path.relative_to(BASE_DIR)}`",
    ]
    report_path = DOCS_DIR / "hellinger_k_selection_2024.md"
    report_path.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("\nСравнение K-Means в Hellinger-пространстве:")
    print(metrics.to_string(index=False, float_format=lambda value: f"{value:.4f}"))
    print("\nУстойчивость на подвыборках:")
    print(stability.to_string(index=False, float_format=lambda value: f"{value:.4f}"))
    print("\nСозданы файлы:")
    print(metrics_path)
    print(profiles_path)
    print(stability_path)
    print(figure_path)
    print(report_path)
    print("\nВАЖНО: k не выбирается только по одной метрике; интерпретируйте метрики вместе с размерами и профилями кластеров.")


if __name__ == "__main__":
    main()
