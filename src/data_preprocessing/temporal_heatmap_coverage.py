from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt


# ============================================================
# Configuration
# ============================================================

DATA_DIR = Path(
    "/scratch/network/ma3930/thesis/data/raw/kaiko"
)

OUTPUT_DIR = Path(
    "/scratch/network/ma3930/thesis/data/processed/coverage"
)

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

TARGETS = {
    "binc": [
        "usdtars",
        "usdtbrl",
        "usdtmxn",
        "usdcbrl",
        "usdcmxn"
    ],
    "btso": [
        "usdtars",
        "usdtbrl",
        "usdtmxn"
    ],
    "merc": [
        "usdtbrl",
        "usdcbrl"
    ]
}

EXCHANGE_NAMES = {
    "binc": "Binance",
    "btso": "Bitso",
    "merc": "Mercado Bitcoin"
}

FREQUENCIES = {
    "1 min": 1,
    "5 min": 5,
    "10 min": 10,
    "15 min": 15,
    "30 min": 30,
    "1 hour": 60,
    "2 hours": 120,
    "4 hours": 240,
    "1 day": 1440
}

MARKET_ORDER = [
    "Binance USDT/ARS",
    "Bitso USDT/ARS",

    "Binance USDT/BRL",
    "Bitso USDT/BRL",
    "Mercado Bitcoin USDT/BRL",
    "Binance USDC/BRL",
    "Mercado Bitcoin USDC/BRL",

    "Binance USDT/MXN",
    "Bitso USDT/MXN",
    "Binance USDC/MXN"
]

# Exclude potentially incomplete boundary months.
EXCLUDE_FIRST_MONTH = True
EXCLUDE_CURRENT_MONTH = True

CURRENT_MONTH = pd.Timestamp.now(
    tz="UTC"
).strftime("%Y-%m")


# ============================================================
# Load timestamps
# ============================================================

def load_timestamps(path):

    # Read only the timestamp index where possible.
    df = pd.read_parquet(path, columns=[])

    if isinstance(df.index, pd.DatetimeIndex):

        timestamps = pd.to_datetime(
            df.index,
            utc=True,
            errors="coerce"
        )

    else:

        df = pd.read_parquet(path)

        if "timestamp" in df.columns:

            timestamps = pd.to_datetime(
                df["timestamp"],
                utc=True,
                errors="coerce"
            )

        elif "date" in df.columns:

            timestamps = pd.to_datetime(
                df["date"],
                unit="ms",
                utc=True,
                errors="coerce"
            )

        else:

            raise ValueError(
                f"No timestamp found: {path}"
            )

    return pd.DatetimeIndex(timestamps).dropna()


# ============================================================
# Calculate monthly temporal coverage
# ============================================================

def calculate_monthly_coverage(path, month):

    start = pd.Timestamp(
        f"{month}-01",
        tz="UTC"
    )

    end = start + pd.offsets.MonthBegin(1)

    # If including the current month, exclude unfinished days.
    if month == CURRENT_MONTH:
        end = min(
            end,
            pd.Timestamp.now(tz="UTC").normalize()
        )

    total_minutes = int(
        (end - start).total_seconds() / 60
    )

    if total_minutes <= 0:
        return []

    if path is None:

        # Entirely missing monthly file.
        occupied_minutes = pd.DatetimeIndex(
            [], tz="UTC"
        )

    else:

        timestamps = load_timestamps(path)

        # Restrict observations to the correct month.
        timestamps = timestamps[
            (timestamps >= start) &
            (timestamps < end)
        ]

        # Unique occupied one-minute intervals.
        # Larger frequencies can be derived from these.
        occupied_minutes = (
            timestamps.floor("min").unique()
        )

    results = []

    for label, minutes in FREQUENCIES.items():

        active_intervals = len(
            occupied_minutes.floor(
                f"{minutes}min"
            ).unique()
        )

        expected_intervals = total_minutes // minutes

        coverage = (
            100 * active_intervals / expected_intervals
            if expected_intervals > 0
            else np.nan
        )

        results.append({
            "month": month,
            "frequency": label,
            "frequency_minutes": minutes,
            "active_intervals": active_intervals,
            "expected_intervals": expected_intervals,
            "coverage_pct": coverage,
            "file_available": path is not None
        })

    return results


# ============================================================
# Process all markets
# ============================================================

def run_analysis():

    records = []

    for exchange, pairs in TARGETS.items():

        for pair in pairs:

            folder = DATA_DIR / exchange / pair

            files = sorted(
                folder.glob("????-??.parquet")
            )

            if not files:

                print(
                    f"No files: {exchange}/{pair}",
                    flush=True
                )

                continue

            available_files = {
                path.stem: path
                for path in files
            }

            first_month = files[0].stem

            market = (
                f"{EXCHANGE_NAMES[exchange]} "
                f"{pair[:4].upper()}/{pair[4:].upper()}"
            )

            expected_months = pd.period_range(
                start=first_month,
                end=CURRENT_MONTH,
                freq="M"
            )

            print(
                f"\nProcessing {market}",
                flush=True
            )

            for period in expected_months:

                month = str(period)

                if (
                    EXCLUDE_FIRST_MONTH
                    and month == first_month
                ):
                    continue

                if (
                    EXCLUDE_CURRENT_MONTH
                    and month == CURRENT_MONTH
                ):
                    continue

                path = available_files.get(month)

                if path is None:

                    print(
                        f"  {month}: MISSING FILE",
                        flush=True
                    )

                else:

                    print(
                        f"  {month}",
                        flush=True
                    )

                monthly_results = (
                    calculate_monthly_coverage(
                        path,
                        month
                    )
                )

                for result in monthly_results:

                    result["exchange"] = exchange
                    result["pair"] = pair
                    result["market"] = market

                    records.append(result)

    if not records:

        raise RuntimeError(
            "No coverage observations generated."
        )

    monthly = pd.DataFrame(records)

    monthly.to_csv(
        OUTPUT_DIR / "monthly_temporal_coverage.csv",
        index=False
    )

    # Calculate market-level summary statistics.
    summary = (
        monthly.groupby(
            [
                "market",
                "frequency",
                "frequency_minutes"
            ],
            as_index=False
        )
        .agg(
            median_coverage=(
                "coverage_pct", "median"
            ),
            mean_coverage=(
                "coverage_pct", "mean"
            ),
            min_coverage=(
                "coverage_pct", "min"
            ),
            p10_coverage=(
                "coverage_pct",
                lambda x: x.quantile(0.10)
            ),
            active_intervals=(
                "active_intervals", "sum"
            ),
            expected_intervals=(
                "expected_intervals", "sum"
            ),
            n_months=(
                "month", "nunique"
            ),
            n_available_months=(
                "file_available", "sum"
            )
        )
    )

    # Aggregate coverage across all expected intervals.
    summary["aggregate_coverage"] = (
        100
        * summary["active_intervals"]
        / summary["expected_intervals"]
    )

    summary["n_missing_months"] = (
        summary["n_months"]
        - summary["n_available_months"]
    )

    summary.to_csv(
        OUTPUT_DIR / "temporal_coverage_summary.csv",
        index=False
    )

    return monthly, summary


# ============================================================
# Generate temporal coverage heatmap
# ============================================================

def plot_coverage_heatmap(summary):

    pivot = summary.pivot(
        index="market",
        columns="frequency",
        values="aggregate_coverage"
    )

    pivot = pivot.reindex(
        index=MARKET_ORDER,
        columns=list(FREQUENCIES.keys())
    )

    fig, ax = plt.subplots(
        figsize=(14, 7)
    )

    # Red = low coverage; green = high coverage.
    cmap = plt.get_cmap("RdYlGn").copy()
    cmap.set_bad("#dddddd")

    image = ax.imshow(
        pivot.values,
        cmap=cmap,
        vmin=0,
        vmax=100,
        aspect="auto"
    )

    # --------------------------------------------------------
    # Axis labels
    # --------------------------------------------------------

    ax.set_xticks(
        np.arange(len(pivot.columns))
    )

    ax.set_xticklabels(
        pivot.columns,
        fontsize=10
    )

    ax.set_yticks(
        np.arange(len(pivot.index))
    )

    ax.set_yticklabels(
        pivot.index,
        fontsize=10
    )

    ax.tick_params(
        axis="both",
        which="major",
        length=0,
        pad=8
    )

    # --------------------------------------------------------
    # Annotate each heatmap cell
    # --------------------------------------------------------

    for i in range(len(pivot.index)):

        for j in range(len(pivot.columns)):

            value = pivot.iloc[i, j]

            if pd.isna(value):

                label = "N/A"
                text_color = "black"

            else:

                label = f"{value:.1f}%"

                # Select text color using cell luminance.
                r, g, b, _ = cmap(value / 100)

                luminance = (
                    0.299 * r
                    + 0.587 * g
                    + 0.114 * b
                )

                text_color = (
                    "white"
                    if luminance < 0.5
                    else "black"
                )

            ax.text(
                j,
                i,
                label,
                ha="center",
                va="center",
                fontsize=9,
                color=text_color
            )

    # --------------------------------------------------------
    # Cell borders
    # --------------------------------------------------------

    ax.set_xticks(
        np.arange(
            -0.5,
            len(pivot.columns),
            1
        ),
        minor=True
    )

    ax.set_yticks(
        np.arange(
            -0.5,
            len(pivot.index),
            1
        ),
        minor=True
    )

    ax.grid(
        which="minor",
        color="white",
        linewidth=1
    )

    ax.tick_params(
        which="minor",
        bottom=False,
        left=False
    )

    # Separate Argentina, Brazil and Mexico.
    for boundary in [1.5, 6.5]:

        ax.axhline(
            boundary,
            color="black",
            linewidth=1.5
        )

    # --------------------------------------------------------
    # Colorbar
    # --------------------------------------------------------

    colorbar = fig.colorbar(
        image,
        ax=ax,
        fraction=0.035,
        pad=0.025
    )

    colorbar.set_label(
        "Temporal coverage (%)",
        fontsize=11
    )

    colorbar.set_ticks(
        [0, 20, 40, 60, 80, 100]
    )

    # --------------------------------------------------------
    # Title and labels
    # --------------------------------------------------------

    ax.set_xlabel(
        "Aggregation interval",
        fontsize=11,
        labelpad=12
    )

    ax.set_ylabel(
        "Market",
        fontsize=11,
        labelpad=12
    )

    ax.set_title(
        "Temporal Coverage Across LATAM Stablecoin Markets",
        fontsize=15,
        fontweight="bold",
        pad=18
    )

    for spine in ax.spines.values():
        spine.set_visible(False)

    fig.text(
        0.5,
        0.015,
        "Percentage of expected UTC intervals containing "
        "at least one recorded trade.",
        ha="center",
        fontsize=9,
        color="gray"
    )

    fig.tight_layout(
        rect=[0, 0.04, 1, 1]
    )

    # Save PNG and publication-quality PDF.
    for extension in ["png", "pdf"]:

        output_path = (
            OUTPUT_DIR
            / f"temporal_coverage_heatmap.{extension}"
        )

        fig.savefig(
            output_path,
            dpi=300,
            bbox_inches="tight"
        )

        print(f"Saved: {output_path}")

    plt.close(fig)


# ============================================================
# Main
# ============================================================

if __name__ == "__main__":

    monthly, summary = run_analysis()

    plot_coverage_heatmap(summary)

    table = summary.pivot(
        index="market",
        columns="frequency",
        values="aggregate_coverage"
    )

    table = table.reindex(
        index=MARKET_ORDER,
        columns=list(FREQUENCIES.keys())
    )

    table.to_csv(
        OUTPUT_DIR / "temporal_coverage_matrix.csv"
    )

    print("\n" + "=" * 80)
    print("AGGREGATE TEMPORAL COVERAGE (%)")
    print("=" * 80)

    print(
        table.round(2).to_string()
    )

    print(
        f"\nResults saved to: {OUTPUT_DIR}"
    )