from pathlib import Path
import gc

import pandas as pd


DATA_DIR = Path(
    "/scratch/network/ma3930/thesis/data/raw/kaiko"
)

OUTPUT_DIR = Path(
    "/scratch/network/ma3930/thesis/data/processed/audit"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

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

ID_CANDIDATES = [
    "trade_id",
    "id",
    "tradeId",
    "tid",
]

MAX_EXAMPLES = 20


def identify_id_column(df):

    for col in ID_CANDIDATES:
        if col in df.columns:
            return col

    return None


def audit_file(path, exchange, pair):

    df = pd.read_parquet(path)

    if isinstance(df.index, pd.DatetimeIndex):
        df = df.reset_index()

    id_col = identify_id_column(df)

    if id_col is None:
        raise ValueError(
            f"No trade ID column found. "
            f"Columns: {df.columns.tolist()}"
        )

    valid_ids = df[id_col].notna()

    repeated_id_mask = (
        df[id_col].duplicated(keep=False)
        & valid_ids
    )

    repeated = df.loc[repeated_id_mask].copy()

    # Count redundant rows that match on every field.
    exact_duplicate_mask = df.duplicated(keep="first")

    n_exact_duplicates = int(
        exact_duplicate_mask.sum()
    )

    n_repeated_id_rows = len(repeated)

    n_duplicate_id_occurrences = int(
        (
            df[id_col].duplicated(keep="first")
            & valid_ids
        ).sum()
    )

    # Remove identical copies temporarily for diagnosis.
    # This does NOT modify the original file.
    distinct_records = repeated.drop_duplicates()

    group_sizes = (
        distinct_records
        .groupby(id_col)
        .size()
    )

    conflicting_ids = group_sizes[
        group_sizes > 1
    ].index

    conflicts = distinct_records[
        distinct_records[id_col].isin(conflicting_ids)
    ]

    repeated_ids = repeated[id_col].nunique()

    result = {
        "exchange": exchange,
        "pair": pair,
        "month": path.stem,
        "total_trades": len(df),
        "id_column": id_col,
        "missing_ids": int((~valid_ids).sum()),
        "repeated_id_rows": n_repeated_id_rows,
        "repeated_unique_ids": repeated_ids,
        "duplicate_id_occurrences":
            n_duplicate_id_occurrences,
        "exact_duplicate_rows": n_exact_duplicates,
        "nonidentical_repeated_ids":
            len(conflicting_ids),
        "nonidentical_repeated_id_rows":
            len(conflicts),
    }

    # Save representative examples for inspection.
    examples = []

    if n_exact_duplicates > 0:

        sample = df.loc[
            df.duplicated(keep=False)
        ].head(MAX_EXAMPLES).copy()

        sample["duplicate_type"] = "EXACT"
        examples.append(sample)

    if not conflicts.empty:

        sample = conflicts.head(
            MAX_EXAMPLES
        ).copy()

        sample["duplicate_type"] = "NONIDENTICAL_ID"
        examples.append(sample)

    if examples:

        examples = pd.concat(
            examples,
            ignore_index=True
        )

        examples["audit_exchange"] = exchange
        examples["audit_pair"] = pair
        examples["audit_month"] = path.stem

    else:

        examples = pd.DataFrame()

    return result, examples


def run_audit():

    results = []
    examples = []
    errors = []

    for exchange, pairs in TARGETS.items():

        for pair in pairs:

            folder = DATA_DIR / exchange / pair

            print("\n" + "=" * 65)
            print(f"MARKET: {exchange}/{pair}")
            print("=" * 65)

            for path in sorted(
                folder.glob("????-??.parquet")
            ):

                try:

                    result, sample = audit_file(
                        path,
                        exchange,
                        pair
                    )

                    results.append(result)

                    if not sample.empty:
                        examples.append(sample)

                    print(
                        f"{path.stem} | "
                        f"Trades: "
                        f"{result['total_trades']:,} | "
                        f"Exact duplicates: "
                        f"{result['exact_duplicate_rows']:,} | "
                        f"Nonidentical repeated IDs: "
                        f"{result['nonidentical_repeated_ids']:,}",
                        flush=True
                    )

                except Exception as e:

                    errors.append({
                        "exchange": exchange,
                        "pair": pair,
                        "month": path.stem,
                        "error": str(e)
                    })

                    print(
                        f"ERROR: {path.stem}: {e}",
                        flush=True
                    )

                finally:
                    gc.collect()

    if not results:
        raise RuntimeError(
            "No files were successfully audited."
        )

    monthly = pd.DataFrame(results)

    monthly.to_csv(
        OUTPUT_DIR / "duplicate_monthly_audit.csv",
        index=False
    )

    metrics = [
        "total_trades",
        "missing_ids",
        "repeated_id_rows",
        "repeated_unique_ids",
        "duplicate_id_occurrences",
        "exact_duplicate_rows",
        "nonidentical_repeated_ids",
        "nonidentical_repeated_id_rows",
    ]

    summary = (
        monthly
        .groupby(["exchange", "pair"])[metrics]
        .sum()
        .reset_index()
    )

    summary["exact_duplicate_pct"] = (
        100
        * summary["exact_duplicate_rows"]
        / summary["total_trades"]
    )

    summary.to_csv(
        OUTPUT_DIR / "duplicate_market_summary.csv",
        index=False
    )

    if examples:

        pd.concat(
            examples,
            ignore_index=True
        ).to_csv(
            OUTPUT_DIR / "duplicate_examples.csv",
            index=False
        )

    else:

        pd.DataFrame(
            columns=["duplicate_type"]
        ).to_csv(
            OUTPUT_DIR / "duplicate_examples.csv",
            index=False
        )

    pd.DataFrame(
        errors,
        columns=[
            "exchange",
            "pair",
            "month",
            "error"
        ]
    ).to_csv(
        OUTPUT_DIR / "duplicate_audit_errors.csv",
        index=False
    )

    print("\n" + "=" * 65)
    print("FINAL DUPLICATE AUDIT SUMMARY")
    print("=" * 65)

    print(summary.to_string(index=False))

    print(f"\nFiles audited: {len(monthly)}")
    print(f"Errors: {len(errors)}")
    print(f"Reports saved to: {OUTPUT_DIR}")


if __name__ == "__main__":
    run_audit()