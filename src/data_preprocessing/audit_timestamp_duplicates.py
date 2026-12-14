from pathlib import Path
import pandas as pd

DATA_DIR = Path(
    "/scratch/network/ma3930/thesis/data/raw/kaiko"
)

OUTPUT_DIR = Path(
    "/scratch/network/ma3930/thesis/data/processed/audit"
)

TARGETS = {
    "btso": ["usdtars", "usdtbrl", "usdtmxn"],
    "merc": ["usdtbrl", "usdcbrl"],
}

results = []
unresolved = []

for exchange, pairs in TARGETS.items():

    for pair in pairs:

        folder = DATA_DIR / exchange / pair

        for path in sorted(folder.glob("????-??.parquet")):

            df = pd.read_parquet(path).reset_index()

            # Remove exact duplicates temporarily.
            df = df.drop_duplicates()

            # Identify remaining repeated trade IDs.
            repeated = df[
                df["id"].notna()
                & df["id"].duplicated(keep=False)
            ].copy()

            if repeated.empty:
                continue

            repeated["second"] = (
                repeated["timestamp"].dt.floor("s")
            )

            repeated["whole_second"] = (
                repeated["timestamp"]
                == repeated["second"]
            )

            groups = repeated.groupby("id")

            # Check whether execution attributes match.
            same_fields = (
                groups[
                    ["exchange", "symbol", "price",
                     "amount", "sell", "second"]
                ]
                .nunique(dropna=False)
                .eq(1)
                .all(axis=1)
            )

            group_sizes = groups.size()

            whole_second_counts = (
                groups["whole_second"].sum()
            )

            # Require exactly two distinct records:
            # one whole-second and one subsecond timestamp.
            precision_duplicates = (
                same_fields
                & group_sizes.eq(2)
                & whole_second_counts.eq(1)
            )

            valid_ids = precision_duplicates[
                precision_duplicates
            ].index

            unresolved_ids = precision_duplicates[
                ~precision_duplicates
            ].index

            results.append({
                "exchange": exchange,
                "pair": pair,
                "month": path.stem,
                "nonidentical_repeated_ids":
                    len(group_sizes),
                "timestamp_precision_duplicates":
                    len(valid_ids),
                "unresolved_ids":
                    len(unresolved_ids),
            })

            if len(unresolved_ids) > 0:

                sample = repeated[
                    repeated["id"].isin(unresolved_ids)
                ].copy()

                sample["audit_exchange"] = exchange
                sample["audit_pair"] = pair
                sample["audit_month"] = path.stem

                unresolved.append(sample)

            print(
                f"{exchange}/{pair}/{path.stem} | "
                f"Precision duplicates: {len(valid_ids):,} | "
                f"Unresolved: {len(unresolved_ids):,}",
                flush=True
            )

results = pd.DataFrame(results)

results.to_csv(
    OUTPUT_DIR / "timestamp_duplicate_monthly.csv",
    index=False
)

summary = (
    results.groupby(["exchange", "pair"])[
        [
            "nonidentical_repeated_ids",
            "timestamp_precision_duplicates",
            "unresolved_ids",
        ]
    ]
    .sum()
    .reset_index()
)

summary["explained_pct"] = (
    100
    * summary["timestamp_precision_duplicates"]
    / summary["nonidentical_repeated_ids"]
)

summary.to_csv(
    OUTPUT_DIR / "timestamp_duplicate_summary.csv",
    index=False
)

if unresolved:

    pd.concat(
        unresolved,
        ignore_index=True
    ).to_csv(
        OUTPUT_DIR / "unresolved_duplicate_ids.csv",
        index=False
    )

else:

    pd.DataFrame(
        columns=["id", "timestamp"]
    ).to_csv(
        OUTPUT_DIR / "unresolved_duplicate_ids.csv",
        index=False
    )

print("\nFINAL TIMESTAMP DUPLICATE SUMMARY")
print(summary.to_string(index=False))

print("\nTOTALS")
print(
    summary[
        [
            "nonidentical_repeated_ids",
            "timestamp_precision_duplicates",
            "unresolved_ids",
        ]
    ].sum()
)