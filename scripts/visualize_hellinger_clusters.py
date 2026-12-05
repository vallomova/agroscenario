from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


BASE_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "hellinger_region_membership_k3_2024.csv"
)

OUTPUT_DIR = BASE_DIR / "reports" / "figures"

SHARE_COLUMNS = [
    "wheat_share",
    "sunflower_share",
    "soy_share",
    "rapeseed_share",
]

CROP_NAMES = {
    "wheat_share": "Пшеница",
    "sunflower_share": "Подсолнечник",
    "soy_share": "Соя",
    "rapeseed_share": "Рапс",
}

CLUSTER_NAMES = {
    1: "Кластер 1",
    2: "Кластер 2",
    3: "Кластер 3",
}


def region_word(count):
    if count % 10 == 1 and count % 100 != 11:
        return "регион"
    if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        return "региона"
    return "регионов"


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"Не найден файл с результатами: {INPUT_FILE}"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(INPUT_FILE)

    required_columns = [
        "region",
        "cluster",
        *SHARE_COLUMNS,
    ]

    missing_columns = [
        column
        for column in required_columns
        if column not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"В файле отсутствуют столбцы: {missing_columns}"
        )

    if df["region"].duplicated().any():
        raise ValueError("В файле обнаружены повторяющиеся регионы")

    if not set(df["cluster"].unique()).issubset({1, 2, 3}):
        raise ValueError("В файле обнаружены неожиданные номера кластеров")

    shares_sum = df[SHARE_COLUMNS].sum(axis=1)

    if not (shares_sum.sub(1).abs() < 1e-8).all():
        raise ValueError(
            "Сумма долей культур для некоторых регионов не равна 1"
        )

    if (df[SHARE_COLUMNS] < 0).any().any():
        raise ValueError("Обнаружены отрицательные доли")

    sns.set_theme(style="whitegrid", font_scale=1.0)

    print("=" * 65)
    print("АГРОСЦЕНАРИЙ — ВИЗУАЛИЗАЦИЯ КЛАСТЕРОВ k=3")
    print("=" * 65)
    print(f"Регионов: {len(df)}")

    # ---------------------------------------------------------
    # График 13. Размеры кластеров
    # ---------------------------------------------------------

    cluster_sizes = (
        df["cluster"]
        .value_counts()
        .sort_index()
    )

    fig, ax = plt.subplots(figsize=(9, 5))

    bars = ax.bar(
        [CLUSTER_NAMES[i] for i in cluster_sizes.index],
        cluster_sizes.values,
        color=sns.color_palette("colorblind", 3),
        width=0.6,
    )

    for bar, count in zip(bars, cluster_sizes.values):
        percentage = count / len(df) * 100

        ax.text(
            bar.get_x() + bar.get_width() / 2,
            bar.get_height() + 0.4,
            f"{count} {region_word(count)} ({percentage:.1f}%)",
            ha="center",
            va="bottom",
            fontsize=10,
        )

    ax.set_title(
        "Распределение регионов по кластерам, 2024 год",
        fontsize=13,
        pad=15,
    )
    ax.set_ylabel("Количество регионов")
    ax.set_xlabel("Кластер")
    ax.set_ylim(0, max(cluster_sizes.values) * 1.2)

    fig.tight_layout()
    fig.savefig(
        OUTPUT_DIR / "13_cluster_sizes_k3_2024.png",
        dpi=300,
        bbox_inches="tight",
    )
    plt.close(fig)

    # ---------------------------------------------------------
    # График 14. Средние профили кластеров
    # ---------------------------------------------------------

    profiles = (
        df.groupby("cluster")[SHARE_COLUMNS]
        .mean()
        .reindex([1, 2, 3])
        * 100
    )

    profiles.index = [
        CLUSTER_NAMES[i] for i in profiles.index
    ]
    profiles.columns = [
        CROP_NAMES[column] for column in SHARE_COLUMNS
    ]

    fig, ax = plt.subplots(figsize=(10, 4.5))

    sns.heatmap(
        profiles,
        annot=True,
        fmt=".2f",
        cmap="YlGnBu",
        linewidths=0.7,
        vmin=0,
        vmax=100,
        cbar_kws={"label": "Средняя доля культуры, %"},
        ax=ax,
    )

    ax.set_title(
        "Средняя структура растительных остатков по кластерам",
        fontsize=13,
        pad=15,
    )
    ax.set_xlabel("Культура")
    ax.set_ylabel("Кластер")

    fig.tight_layout()
    fig.savefig(
        OUTPUT_DIR / "14_cluster_profiles_k3_2024.png",
        dpi=300,
        bbox_inches="tight",
    )
    plt.close(fig)

    # ---------------------------------------------------------
    # График 15. Структура остатков по каждому региону
    # ---------------------------------------------------------

    region_data = (
        df.sort_values(["cluster", "region"])
        .set_index("region")
    )

    region_matrix = region_data[SHARE_COLUMNS] * 100

    region_matrix.columns = [
        CROP_NAMES[column] for column in SHARE_COLUMNS
    ]

    region_cluster_sizes = (
        region_data["cluster"]
        .value_counts()
        .sort_index()
    )

    fig_height = max(13, len(region_matrix) * 0.32)

    fig, ax = plt.subplots(figsize=(11, fig_height))

    sns.heatmap(
        region_matrix,
        annot=True,
        fmt=".2f",
        cmap="YlGnBu",
        linewidths=0.25,
        vmin=0,
        vmax=100,
        cbar_kws={"label": "Доля культуры, %"},
        annot_kws={"size": 7},
        ax=ax,
    )

    # Разделяем регионы по кластерам.
    separator_position = 0

    for cluster in sorted(region_cluster_sizes.index):
        separator_position += region_cluster_sizes[cluster]

        if separator_position < len(region_matrix):
            ax.axhline(
                separator_position,
                color="red",
                linewidth=1.5,
            )

    ax.set_title(
        "Структура расчётных растительных остатков по регионам, 2024 год",
        fontsize=13,
        pad=15,
    )
    ax.set_xlabel("Культура")
    ax.set_ylabel("Регион")
    ax.tick_params(axis="y", labelsize=8)

    fig.tight_layout()
    fig.savefig(
        OUTPUT_DIR / "15_region_composition_k3_2024.png",
        dpi=300,
        bbox_inches="tight",
    )
    plt.close(fig)

    print("\nСозданы графики:")

    for filename in [
        "13_cluster_sizes_k3_2024.png",
        "14_cluster_profiles_k3_2024.png",
        "15_region_composition_k3_2024.png",
    ]:
        print(OUTPUT_DIR / filename)

    print("\nСредние профили кластеров, %:")
    print(profiles.round(2))

    print("\nРазмеры кластеров:")
    print(cluster_sizes)

    print("\nВизуализация успешно завершена.")


if __name__ == "__main__":
    main()
