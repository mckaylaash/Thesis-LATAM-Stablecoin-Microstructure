from pathlib import Path
import gc

import numpy as np
import pandas as pd


RAW_DIR = Path(
    "/scratch/network/ma3930/thesis/data/raw/kaiko"
)

CLEAN_DIR = Path(
    "/scratch/network/ma3930/thesis/data/processed/cleaned"
)

AUDIT_DIR = Path(
    "/scratch/network/ma3930/thesis/data/processed/audit"
)

AUDIT_DIR.mkdir(parents=True, exist_ok=True)

TARGETS = {
    "binc": [
        "usdtars",
        "usdtbrl",
        "usdtmxn",
        "usdcbrl",
        "usdcmxn",
    ],
    "btso": [
        "usdtars",
        "usdtbrl",
        "usdtmxn",
    ],
    "merc": [
        "usdtbrl",
        "usdcbrl",
    ],
}

EXECUTION_FIELDS = [
    "exchange",
    "symbol",
    "price",
    "amount",
    "sell",
]


def clean_file(path, exchange, pair):

    df = pd.read_parquet(path).reset_index()

    original_rows = len(df)

    # 1. Validate timestamps, prices and quantities.

    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        utc=True,
        errors="coerce"
    )

    df["price"] = pd.to_numeric(
        df["price"],
        errors="coerce"
    )

    df["amount"] = pd.to_numeric(
        df["amount"],
        errors="coerce"
    )

    invalid_timestamp = df["timestamp"].isna()

    invalid_price = (
        ~np.isfinite(df["price"])
        | (df["price"] <= 0)
    )

    invalid_amount = (
        ~np.isfinite(df["amount"])
        | (df["amount"] <= 0)
    )

    invalid = (
        invalid_timestamp
        | invalid_price
        | invalid_amount
    )

    n_invalid = int(invalid.sum())

    df = df.loc[~invalid].copy()

    # 2. Remove exact duplicate records.

    before = len(df)

    df = df.drop_duplicates()

    n_exact_removed = before - len(df)

    # 3. Identify nonidentical repeated trade IDs.

    repeated = df[
        df["id"].notna()
        & df["id"].duplicated(keep=False)
    ].copy()

    n_timestamp_removed = 0
    n_unresolved = 0

    unresolved = pd.DataFrame()

    if not repeated.empty:

        groups = repeated.groupby("id")

        # Verify identical execution attributes.

        same_fields = (
            groups[EXECUTION_FIELDS]
            .nunique(dropna=False)
            .eq(1)
            .all(axis=1)
        )

        complete_fields = (
            repeated[EXECUTION_FIELDS]
            .notna()
            .all(axis=1)
            .groupby(repeated["id"])
            .all()
        )

        # Measure maximum timestamp displacement.

        # Identify whole-second and subsecond timestamps.
        time_difference_ms = (
            groups["timestamp"].max() - groups["timestamp"].min()
        ).dt.total_seconds() * 1000

        eligible = same_fields & complete_fields & (time_difference_ms <= 2000)
        eligible_ids = eligible[eligible].index

        unresolved_ids = eligible[~eligible].index

        n_unresolved = len(unresolved_ids)

        # Preserve ambiguous records for inspection.

        unresolved = repeated[
            repeated["id"].isin(unresolved_ids)
        ].copy()

        if not unresolved.empty:

            unresolved["audit_exchange"] = exchange
            unresolved["audit_pair"] = pair
            unresolved["audit_month"] = path.stem

        # Select one observation per eligible ID.

        candidates = repeated[
            repeated["id"].isin(eligible_ids)
        ].copy()

        candidates["has_subsecond"] = (
            candidates["timestamp"]
            != candidates["timestamp"].dt.floor("s")
        )

        # Prioritize subsecond precision.
        # Among equally precise records, retain earliest.

        candidates = candidates.sort_values(
            ["has_subsecond", "timestamp"],
            ascending=[False, True],
            kind="stable"
        )

        remove_indices = candidates[
            candidates["id"].duplicated(keep="first")
        ].index

        n_timestamp_removed = len(remove_indices)

        df = df.drop(index=remove_indices)

    # 4. Restore chronological ordering.

    df = df.set_index("timestamp")

    df = df.sort_index(kind="stable")

    # 5. Verify accounting.

    expected_rows = (
        original_rows
        - n_invalid
        - n_exact_removed
        - n_timestamp_removed
    )

    assert len(df) == expected_rows

    assert df.index.is_monotonic_increasing

    assert not df.index.hasnans

    # 6. Save cleaned data separately from raw data.

    output_folder = CLEAN_DIR / exchange / pair

    output_folder.mkdir(
        parents=True,
        exist_ok=True
    )

    output_path = output_folder / path.name

    temp_path = output_path.with_suffix(".parquet.tmp")

    df.to_parquet(
        temp_path,
        compression="snappy"
    )

    temp_path.replace(output_path)

    result = {
        "exchange": exchange,
        "pair": pair,
        "month": path.stem,
        "original_rows": original_rows,
        "invalid_rows_removed": n_invalid,
        "exact_duplicates_removed": n_exact_removed,
        "timestamp_duplicates_removed":
            n_timestamp_removed,
        "unresolved_id_groups": n_unresolved,
        "cleaned_rows": len(df),
        "total_removed": original_rows - len(df),
    }

    return result, unresolved


def run_cleaning():

    results = []
    unresolved_records = []

    for exchange, pairs in TARGETS.items():

        for pair in pairs:

            folder = RAW_DIR / exchange / pair

            paths = sorted(
                folder.glob("????-??.parquet")
            )

            if not paths:
                raise RuntimeError(
                    f"No raw files found: {folder}"
                )

            print("\n" + "=" * 65)
            print(f"CLEANING: {exchange}/{pair}")
            print("=" * 65)

            for path in paths:

                result, unresolved = clean_file(
                    path,
                    exchange,
                    pair
                )

                results.append(result)

                if not unresolved.empty:
                    unresolved_records.append(unresolved)

                print(
                    f"{path.stem} | "
                    f"{result['original_rows']:,} -> "
                    f"{result['cleaned_rows']:,} | "
                    f"Removed: "
                    f"{result['total_removed']:,} | "
                    f"Unresolved IDs: "
                    f"{result['unresolved_id_groups']:,}",
                    flush=True
                )

                gc.collect()

    monthly = pd.DataFrame(results)

    monthly.to_csv(
        AUDIT_DIR / "cleaning_monthly_summary.csv",
        index=False
    )

    metrics = [
        "original_rows",
        "invalid_rows_removed",
        "exact_duplicates_removed",
        "timestamp_duplicates_removed",
        "unresolved_id_groups",
        "cleaned_rows",
        "total_removed",
    ]

    summary = (
        monthly
        .groupby(["exchange", "pair"])[metrics]
        .sum()
        .reset_index()
    )

    summary["removed_pct"] = (
        100
        * summary["total_removed"]
        / summary["original_rows"]
    )

    summary.to_csv(
        AUDIT_DIR / "cleaning_market_summary.csv",
        index=False
    )

    if unresolved_records:

        unresolved = pd.concat(
            unresolved_records,
            ignore_index=True
        )

    else:

        unresolved = pd.DataFrame(
            columns=["id", "timestamp"]
        )

    unresolved.to_csv(
        AUDIT_DIR / "cleaning_unresolved_records.csv",
        index=False
    )

    print("\n" + "=" * 65)
    print("FINAL CLEANING SUMMARY")
    print("=" * 65)

    print(summary.to_string(index=False))

    print("\nTOTALS")
    print(summary[metrics].sum())

    print(f"\nFiles cleaned: {len(monthly)}")
    print(f"Cleaned data: {CLEAN_DIR}")
    print(f"Audit reports: {AUDIT_DIR}")


if __name__ == "__main__":
    run_cleaning()