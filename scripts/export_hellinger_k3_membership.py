
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans


BASE_DIR = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "residue_potential_by_region_year.csv"
)

OUTPUT_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "hellinger_region_membership_k3_2024.csv"
)

YEAR = 2024
N_CLUSTERS = 3
RANDOM_STATE = 42
N_INIT = 100

RESIDUE_COLUMNS = [
    "wheat_dry_residue_base_th_t",
    "sunflower_dry_residue_est_th_t",
    "soy_dry_residue_est_th_t",
    "rapeseed_dry_residue_proxy_th_t",
]

SHARE_COLUMNS = [
    "wheat_share",
    "sunflower_share",
    "soy_share",
    "rapeseed_share",
]


def main():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(INPUT_FILE)

    df = pd.read_csv(INPUT_FILE)
    year_df = df.loc[df["year"] == YEAR].copy()

    components = year_df[RESIDUE_COLUMNS].apply(
        pd.to_numeric,
        errors="coerce"
    )

    # Берём только полные положительные композиции.
    valid = components.notna().all(axis=1)
    valid &= components.sum(axis=1) > 0

    selected = year_df.loc[valid].copy()
    components = components.loc[valid]

    # Рассчитываем доли культур.
    shares = components.div(
        components.sum(axis=1),
        axis=0
    )

    shares.columns = SHARE_COLUMNS

    # Hellinger-преобразование.
    x_hellinger = np.sqrt(
        shares.to_numpy(dtype=float)
    )

    # Повторяем параметры исходного эксперимента.
    model = KMeans(
        n_clusters=N_CLUSTERS,
        random_state=RANDOM_STATE,
        n_init=N_INIT
    )

    labels = model.fit_predict(x_hellinger) + 1

    selected["cluster"] = labels

    for column in SHARE_COLUMNS:
        selected[column] = shares[column].to_numpy()

    selected["dominant_crop"] = (
        shares.idxmax(axis=1)
        .map(dict(zip(
            SHARE_COLUMNS,
            ["Пшеница", "Подсолнечник", "Соя", "Рапс"]
        )))
    )

    columns = [
        "region",
        "year",
        "cluster",
        "dominant_crop",
        "wheat_share",
        "sunflower_share",
        "soy_share",
        "rapeseed_share",
        "total_dry_residue_base_th_t",
    ]

    result = selected[columns].sort_values(
        ["cluster", "region"]
    )

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    result.to_csv(
        OUTPUT_FILE,
        index=False,
        encoding="utf-8-sig"
    )

    print("=" * 65)
    print("АГРОСЦЕНАРИЙ — СОСТАВ КЛАСТЕРОВ k=3")
    print("=" * 65)

    for cluster in sorted(result["cluster"].unique()):
        group = result[result["cluster"] == cluster]

        print(f"\nКЛАСТЕР {cluster}: {len(group)} регионов")

        print(
            group[
                ["region", "dominant_crop"]
            ].to_string(index=False)
        )

    print(f"\nФайл сохранён: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
