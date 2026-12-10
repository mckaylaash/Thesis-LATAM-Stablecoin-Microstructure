
from pathlib import Path
from datetime import datetime, timezone
import csv
import re
import os
import gc

import pandas as pd
import pyarrow.parquet as pq
import kaiko_pipeline as kp
import calendar
from datetime import date, timedelta


# --------------------------------------------------
# Configuration
# --------------------------------------------------

DATA_DIR = Path(
    "/scratch/network/ma3930/thesis/data/raw/kaiko"
)

LOG_DIR = Path(
    "/scratch/network/ma3930/thesis/data/processed/repair"
)

LOG_FILE = LOG_DIR / "repair_log.csv"

'''
TARGETS = {
    "binc": [
        "usdtbrl",
        "usdtars",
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
'''

# temp
TARGETS = {
    "binc": ["usdtbrl"]
}

# None means use all available source months.
START_MONTH = "2026-05"
END_MONTH = "2026-05"


LOG_FIELDS = [
    "timestamp",
    "exchange",
    "pair",
    "month",
    "status",
    "old_rows",
    "new_rows",
    "additional_rows",
    "source_days",
    "message",
]


# --------------------------------------------------
# Logging
# --------------------------------------------------

def log_result(exchange, pair, month, status,
               old_rows=0, new_rows=0,
               source_days=0, message=""):

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    new_file = not LOG_FILE.exists()

    with LOG_FILE.open("a", newline="") as f:

        writer = csv.DictWriter(
            f, fieldnames=LOG_FIELDS
        )

        if new_file:
            writer.writeheader()

        writer.writerow({
            "timestamp": datetime.now(
                timezone.utc
            ).isoformat(),
            "exchange": exchange,
            "pair": pair,
            "month": month,
            "status": status,
            "old_rows": old_rows,
            "new_rows": new_rows,
            "additional_rows": new_rows - old_rows,
            "source_days": source_days,
            "message": message,
        })


# --------------------------------------------------
# Source and local file validation
# --------------------------------------------------

def get_source_dates(partition_url):

    urls = kp.get_files_in_partition(partition_url)

    dates = set()

    for url in urls:
        match = re.search(
            r"\d{4}-\d{2}-\d{2}", url
        )

        if match:
            dates.add(match.group())

    if not dates:
        raise RuntimeError(
            "No source dates discovered."
        )

    return dates


def get_local_dates(path):

    df = pd.read_parquet(path, columns=[])

    if not isinstance(df.index, pd.DatetimeIndex):
        raise ValueError("Invalid timestamp index.")

    if df.index.hasnans:
        raise ValueError("Missing timestamps.")

    return set(
        df.index.strftime("%Y-%m-%d")
    )


def get_row_count(path):

    if not path.exists():
        return 0

    return pq.ParquetFile(path).metadata.num_rows


def validate_candidate(path, expected_dates,
                       month, old_rows):

    new_rows = get_row_count(path)

    if new_rows <= 0:
        raise ValueError("Empty candidate file.")

    if new_rows < old_rows:
        raise ValueError(
            "Candidate contains fewer trades "
            "than the original."
        )

    actual_dates = get_local_dates(path)

    missing_dates = expected_dates - actual_dates

    if missing_dates:
        raise ValueError(
            f"Missing source dates: "
            f"{sorted(missing_dates)}"
        )

    outside_month = {
        date for date in actual_dates
        if not date.startswith(month)
    }

    if outside_month:
        raise ValueError(
            f"Out-of-month dates: {outside_month}"
        )

    return new_rows


# --------------------------------------------------
# Repair a single monthly partition
# --------------------------------------------------

def repair_partition(exchange, pair, partition_url):

    month = partition_url.rstrip("/").split("/")[-1]

    folder = DATA_DIR / exchange / pair
    folder.mkdir(parents=True, exist_ok=True)

    target = folder / f"{month}.parquet"

    # Temporary filename excluded from *.parquet audits.
    candidate = folder / f"{month}.repairing"

    old_rows = 0
    source_dates = set()

    print(f"\n  {exchange}/{pair}/{month}", flush=True)

    try:

        source_dates = get_source_dates(partition_url)

        # Independent calendar validation for Binance USDT/BRL
        if exchange == "binc" and pair == "usdtbrl":
            year, month_num = map(int, month.split("-"))

            first_day = date(year, month_num, 1)
            last_day = date(
                year,
                month_num,
                calendar.monthrange(year, month_num)[1]
            )

            # Market listing date
            first_day = max(first_day, date(2020, 10, 13))

            # Exclude today because its daily file may not be ready
            last_day = min(
                last_day,
                datetime.now(timezone.utc).date() - timedelta(days=1)
            )

            expected_calendar_dates = {
                (first_day + timedelta(days=i)).isoformat()
                for i in range((last_day - first_day).days + 1)
            }

            known_missing = kp.KNOWN_MISSING_SOURCE_DATES.get(
                (exchange, pair), set()
            )

            expected_calendar_dates -= known_missing

            missing_source_dates = expected_calendar_dates - source_dates

            if missing_source_dates:
                raise RuntimeError(
                    f"Incomplete source listing: "
                    f"{len(source_dates)} days discovered; "
                    f"{len(missing_source_dates)} expected days missing. "
                    f"Missing: {sorted(missing_source_dates)}"
                )
        if target.exists():

            old_rows = get_row_count(target)

            try:
                local_dates = get_local_dates(target)

                missing_dates = source_dates - local_dates

                outside_month = {
                    date for date in local_dates
                    if not date.startswith(month)
                }

                if (
                    not missing_dates
                    and not outside_month
                    and old_rows > 0
                ):

                    print(
                        f"    SKIP: {old_rows:,} trades | "
                        f"{len(local_dates)} days",
                        flush=True,
                    )

                    log_result(
                        exchange, pair, month,
                        "SKIPPED",
                        old_rows, old_rows,
                        len(source_dates),
                    )

                    return "SKIPPED"

                print(
                    f"    Incomplete: "
                    f"{len(missing_dates)} missing source days",
                    flush=True,
                )

            except Exception as e:

                print(
                    f"    Existing file validation failed: {e}"
                )

        else:
            print("    Missing monthly file.")

        # Remove stale temporary files from previous attempts.
        candidate.unlink(missing_ok=True)

        # Download without touching the canonical file.
        kp.download_partition(
            partition_url,
            candidate,
        )

        # Validate the recovered file.
        new_rows = validate_candidate(
            candidate,
            source_dates,
            month,
            old_rows,
        )

        # Atomically replace the canonical file.
        os.replace(candidate, target)

        status = (
            "REPAIRED" if old_rows > 0
            else "DOWNLOADED"
        )

        print(
            f"    {status}: "
            f"{old_rows:,} -> {new_rows:,} trades",
            flush=True,
        )

        log_result(
            exchange, pair, month,
            status,
            old_rows, new_rows,
            len(source_dates),
        )

        return status

    except Exception as e:

        print(f"    FAILED: {e}", flush=True)

        # Remove failed candidate, preserve canonical file.
        candidate.unlink(missing_ok=True)

        log_result(
            exchange, pair, month,
            "FAILED",
            old_rows, old_rows,
            len(source_dates),
            str(e),
        )

        # Stop if authentication has expired.
        if "authentication expired" in str(e).lower():
            raise

        return "FAILED"

    finally:
        gc.collect()


# --------------------------------------------------
# Main repair loop
# --------------------------------------------------

def run_repair():

    kp.load_browser_cookies(kp.SESSION)

    counts = {
        "SKIPPED": 0,
        "REPAIRED": 0,
        "DOWNLOADED": 0,
        "FAILED": 0,
    }

    for exchange, pairs in TARGETS.items():

        for pair in pairs:

            print("\n" + "=" * 65)
            print(f"MARKET: {exchange}/{pair}")
            print("=" * 65)

            pair_url = (
                kp.BASE_URL
                + f"trades/{exchange}/spot/{pair}/"
            )

            if START_MONTH and START_MONTH == END_MONTH:
                partitions = [f"{pair_url}{START_MONTH}/"]
            else:
                partitions = kp.get_monthly_partition_urls(pair_url)

            if not partitions:
                raise RuntimeError(f"No monthly partitions found: {pair_url}")

            for partition_url in partitions:

                month = (
                    partition_url.rstrip("/")
                    .split("/")[-1]
                )

                if START_MONTH and month < START_MONTH:
                    continue

                if END_MONTH and month > END_MONTH:
                    continue

                status = repair_partition(
                    exchange,
                    pair,
                    partition_url,
                )

                counts[status] += 1

    print("\n" + "=" * 65)
    print("FINAL REPAIR SUMMARY")
    print("=" * 65)

    for status, count in counts.items():
        print(f"{status}: {count}")

    print(f"\nRepair log: {LOG_FILE}")


if __name__ == "__main__":
    run_repair()
