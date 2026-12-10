"""
Kaiko raw trade data quality audit.

Purpose
-------
Assess data integrity, temporal coverage, trading activity,
and suitability for high-frequency network analysis.

Does not modify raw data files. 
Generates CSV reports in the output directory.
"""

from pathlib import Path
import calendar

import numpy as np
import pandas as pd


# ============================================================
# CONFIGURATION
# ============================================================

DATA_DIR = Path(
    "/scratch/network/ma3930/thesis/data/raw/kaiko"
)

OUTPUT_DIR = Path(
    "/scratch/network/ma3930/thesis/data/processed/audit"
)

TARGETS = {
    "btso": ["usdtars", "usdtbrl", "usdtmxn"],
    "merc": ["usdtbrl", "usdcbrl"],
    "binc": [
        "usdtbrl",
        "usdtars",
        "usdcbrl",
        "usdtmxn",
        "usdcmxn",
    ],
}

FREQUENCIES = [1, 5, 15]

# Common window to check for file availability.
START_MONTH = "2024-04"
END_MONTH = "2026-12"


# ============================================================
# TIMESTAMP HANDLING
# ============================================================

def get_timestamps(df):
    """Extract timestamps from either a column or the index."""

    if "timestamp" in df.columns:
        values = df["timestamp"]

    elif isinstance(df.index, pd.DatetimeIndex):
        values = df.index

    elif "date" in df.columns:
        return pd.DatetimeIndex(
            pd.to_datetime(
                df["date"],
                unit="ms",
                utc=True,
                errors="coerce",
            )
        )

    else:
        raise ValueError("No recognized timestamp field")

    return pd.DatetimeIndex(
        pd.to_datetime(values, utc=True, errors="coerce")
    )


# ============================================================
# MONTHLY FILE AUDIT
# ============================================================

def audit_month(path, exchange, pair):

    month = path.stem

    year, month_num = map(int, month.split("-"))

    expected_days = calendar.monthrange(
        year, month_num
    )[1]

    month_start = pd.Timestamp(
        f"{month}-01", tz="UTC"
    )

    month_end = month_start + pd.offsets.MonthBegin(1)

    df = pd.read_parquet(path)

    ts = get_timestamps(df)

    valid_ts = ts[~ts.isna()]

    in_month = valid_ts[
        (valid_ts >= month_start)
        & (valid_ts < month_end)
    ].sort_values()

    active_dates = in_month.normalize().unique()

    expected_dates = pd.date_range(
        month_start,
        periods=expected_days,
        freq="D",
    )

    missing_dates = expected_dates.difference(
        active_dates
    )

    price = pd.to_numeric(
        df["price"], errors="coerce"
    )

    amount = pd.to_numeric(
        df["amount"], errors="coerce"
    )

    valid_price = np.isfinite(price) & (price > 0)
    valid_amount = np.isfinite(amount) & (amount > 0)

    valid_trade = valid_price & valid_amount

    result = {
        "exchange": exchange,
        "pair": pair,
        "month": month,
        "file_size_mb": path.stat().st_size / 1024**2,

        # Activity
        "n_trades": len(df),
        "expected_days": expected_days,
        "active_days": len(active_dates),
        "missing_days": len(missing_dates),
        "day_coverage_pct": (
            100 * len(active_dates) / expected_days
        ),
        "missing_dates": ",".join(
            missing_dates.strftime("%Y-%m-%d")
        ),

        # Timestamp integrity
        "first_trade": (
            valid_ts.min() if len(valid_ts) else pd.NaT
        ),
        "last_trade": (
            valid_ts.max() if len(valid_ts) else pd.NaT
        ),
        "invalid_timestamps": int(ts.isna().sum()),
        "out_of_month_trades": (
            len(valid_ts) - len(in_month)
        ),
        "timestamps_sorted": (
            valid_ts.is_monotonic_increasing
        ),

        # Trade integrity
        "missing_prices": int(price.isna().sum()),
        "missing_amounts": int(amount.isna().sum()),
        "invalid_prices": int((~valid_price).sum()),
        "invalid_amounts": int((~valid_amount).sum()),

        # Volume
        "base_volume": amount[valid_trade].sum(),
        "quote_turnover": (
            price[valid_trade] * amount[valid_trade]
        ).sum(),

        # Price distribution
        "min_price": price[valid_price].min(),
        "median_price": price[valid_price].median(),
        "max_price": price[valid_price].max(),
    }

    # Duplicate trade IDs within the monthly partition
    if "id" in df.columns:

        result["missing_trade_ids"] = int(
            df["id"].isna().sum()
        )

        result["duplicate_trade_ids"] = int(
            df["id"].dropna().duplicated().sum()
        )

    else:
        result["missing_trade_ids"] = np.nan
        result["duplicate_trade_ids"] = np.nan

    # High-frequency interval coverage
    for freq in FREQUENCIES:

        total_intervals = (
            expected_days * 24 * 60 // freq
        )

        active_intervals = in_month.floor(
            f"{freq}min"
        ).nunique()

        result[f"active_{freq}min_intervals"] = (
            active_intervals
        )

        result[f"coverage_{freq}min_pct"] = (
            100 * active_intervals / total_intervals
        )

    # Intertrade durations in seconds
    if len(in_month) > 1:

        gaps = (
            in_month[1:] - in_month[:-1]
        ).total_seconds().to_numpy()

        result["median_gap_seconds"] = np.median(gaps)

        result["p95_gap_seconds"] = np.percentile(
            gaps, 95
        )

        result["max_gap_seconds"] = np.max(gaps)

    else:

        result["median_gap_seconds"] = np.nan
        result["p95_gap_seconds"] = np.nan
        result["max_gap_seconds"] = np.nan

    return result


# ============================================================
# AUDIT ALL MARKETS
# ============================================================

def run_audit():

    monthly_results = []
    availability_results = []
    errors = []

    expected_months = pd.period_range(
        START_MONTH,
        END_MONTH,
        freq="M",
    ).astype(str)

    for exchange, pairs in TARGETS.items():

        for pair in pairs:

            folder = DATA_DIR / exchange / pair

            print(f"\nAuditing {exchange}/{pair}", flush=True)

            files = sorted(folder.glob("*.parquet"))

            available_months = {
                path.stem for path in files
            }

            # Record availability in common comparison window
            for month in expected_months:

                availability_results.append({
                    "exchange": exchange,
                    "pair": pair,
                    "month": month,
                    "file_exists": month in available_months,
                })

            if not files:

                print("  No parquet files found")

                continue

            # Process one monthly partition at a time
            for path in files:

                try:

                    result = audit_month(
                        path, exchange, pair
                    )

                    monthly_results.append(result)

                    print(
                        f"  {path.stem}: "
                        f"{result['n_trades']:,} trades | "
                        f"{result['active_days']} active days | "
                        f"5-min coverage: "
                        f"{result['coverage_5min_pct']:.1f}%",
                        flush=True,
                    )

                except Exception as exc:

                    print(f"  ERROR {path.name}: {exc}")

                    errors.append({
                        "exchange": exchange,
                        "pair": pair,
                        "file": str(path),
                        "error": str(exc),
                    })

    monthly = pd.DataFrame(monthly_results)

    availability = pd.DataFrame(availability_results)

    error_df = pd.DataFrame(
        errors,
        columns=["exchange", "pair", "file", "error"],
    )

    return monthly, availability, error_df


# ============================================================
# SUMMARY AND DIAGNOSTIC FLAGS
# ============================================================

def create_summary(monthly):

    monthly = monthly.sort_values(
        ["exchange", "pair", "month"]
    ).copy()

    grouped = monthly.groupby(["exchange", "pair"])

    previous_trades = grouped["n_trades"].shift(1)

    current_month = pd.PeriodIndex(
        monthly["month"], freq="M"
    )

    month_number = pd.Series(
        current_month.asi8, index=monthly.index
    )

    previous_month = month_number.groupby(
        [monthly["exchange"], monthly["pair"]]
    ).shift(1)

    consecutive = (
        month_number - previous_month == 1
    )

    monthly["trade_count_change_pct"] = (
        100 * (
            monthly["n_trades"]
            / previous_trades.replace(0, np.nan)
            - 1
        )
    ).where(consecutive)

    # Diagnostic flags, not automatic exclusion rules
    monthly["flag_missing_days"] = (
        monthly["missing_days"] > 0
    )

    monthly["flag_low_5min_coverage"] = (
        monthly["coverage_5min_pct"] < 50
    )

    monthly["flag_activity_drop"] = (
        monthly["trade_count_change_pct"] < -50
    )

    monthly["flag_integrity_issue"] = (
        (monthly["invalid_prices"] > 0)
        | (monthly["invalid_amounts"] > 0)
        | (monthly["invalid_timestamps"] > 0)
        | (monthly["out_of_month_trades"] > 0)
        | (monthly["duplicate_trade_ids"] > 0)
        | (monthly["missing_trade_ids"] > 0)
    )

    summary = monthly.groupby(
        ["exchange", "pair"]
    ).agg(
        first_month=("month", "min"),
        last_month=("month", "max"),
        n_months=("month", "count"),
        total_trades=("n_trades", "sum"),
        total_active_days=("active_days", "sum"),
        median_monthly_trades=("n_trades", "median"),
        median_1min_coverage=("coverage_1min_pct", "median"),
        median_5min_coverage=("coverage_5min_pct", "median"),
        median_15min_coverage=("coverage_15min_pct", "median"),
        duplicate_ids=("duplicate_trade_ids", "sum"),
        months_missing_days=("flag_missing_days", "sum"),
        low_coverage_months=("flag_low_5min_coverage", "sum"),
        activity_drop_months=("flag_activity_drop", "sum"),
        integrity_issue_months=("flag_integrity_issue", "sum"),
    ).reset_index()

    return monthly, summary


# ============================================================
# MAIN
# ============================================================

if __name__ == "__main__":

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    monthly, availability, errors = run_audit()

    availability.to_csv(
        OUTPUT_DIR / "file_availability.csv",
        index=False,
    )

    errors.to_csv(
        OUTPUT_DIR / "audit_errors.csv",
        index=False,
    )

    if monthly.empty:
        raise RuntimeError("No monthly files successfully audited")

    monthly, summary = create_summary(monthly)

    monthly.to_csv(
        OUTPUT_DIR / "monthly_audit.csv",
        index=False,
    )

    summary.to_csv(
        OUTPUT_DIR / "market_summary.csv",
        index=False,
    )

    flagged = monthly[
        monthly["flag_missing_days"]
        | monthly["flag_low_5min_coverage"]
        | monthly["flag_activity_drop"]
        | monthly["flag_integrity_issue"]
    ]

    flagged.to_csv(
        OUTPUT_DIR / "flagged_months.csv",
        index=False,
    )

    print("\n" + "=" * 70)
    print("MARKET SUMMARY")
    print("=" * 70)

    print(summary.to_string(index=False))

    print(f"\nMonthly files audited: {len(monthly)}")
    print(f"Flagged months: {len(flagged)}")
    print(f"Audit errors: {len(errors)}")

    print(f"\nReports saved to: {OUTPUT_DIR}")
