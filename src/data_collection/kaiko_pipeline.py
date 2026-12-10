from io import BytesIO
import re
from urllib.parse import urljoin
from pathlib import Path
from bs4 import BeautifulSoup
import pandas as pd
import time

import calendar
from datetime import datetime, date, timedelta, timezone
from vpn_test import BASE_URL, SESSION, load_browser_cookies

# Sandbox folder layout
# Kaiko/trades/btso/spot/ --> usdtbrl, usdtars, usdtmxn
# Kaiko/trades/merc/spot/ --> usdtbrl, usdcbrl
# Kaiko/trades/binc/spot/ --> usdtbrl, 

OUTPUT_DIR = Path("/scratch/network/ma3930/thesis/data/raw/kaiko")

TARGETS = [
    # Bitso (btso) spot pairs
    {'exchange': 'btso', 'pair': 'usdtars'},
    {'exchange': 'btso', 'pair': 'usdtbrl'},
    {'exchange': 'btso', 'pair': 'usdtmxn'},

    # Mercado Bitcoin (merc) spot pairs
    {'exchange': 'merc', 'pair': 'usdtbrl'},
    {'exchange': 'merc', 'pair': 'usdcbrl'},

    # Binance (binc) spot pairs
    {'exchange': 'binc', 'pair': 'usdtbrl'},
    {'exchange': 'binc', 'pair': 'usdtars'},
    {'exchange': 'binc', 'pair': 'usdcbrl'},
    {'exchange': 'binc', 'pair': 'usdtmxn'},
    {'exchange': 'binc', 'pair': 'usdcmxn'},
]

DTYPES = {
    "id": "string",
    "exchange": "string",
    "symbol": "string",
    "price": "float64",
    "amount": "float64",
    "sell": "boolean",
}


class AuthenticationError(RuntimeError):
    pass


def get_response(url, retries=3):

    for attempt in range(retries):

        try:
            response = SESSION.get(
                url,
                timeout=(15, 180),
            )

            if (
                response.status_code in (401, 403)
                or not response.url.startswith(BASE_URL)
            ):
                raise AuthenticationError(
                    "Authentication expired. "
                    "Log into Kaiko again using Firefox on Adroit."
                )

            response.raise_for_status()

            return response

        except AuthenticationError:
            raise

        except Exception as e:

            print(
                f"  Attempt {attempt + 1}/{retries}: {e}",
                flush=True,
            )

            if attempt < retries - 1:
                time.sleep(2 ** attempt)

    raise RuntimeError(f"Failed to download: {url}")


def get_monthly_partition_urls(pair_folder_url):
    """Find valid YYYY-MM monthly subdirectories."""

    response = get_response(pair_folder_url)
    soup = BeautifulSoup(response.text, "html.parser")

    partition_urls = set()

    for link in soup.find_all("a"):
        href = link.get("href", "")

        if re.fullmatch(r"\d{4}-\d{2}/", href):
            partition_urls.add(urljoin(pair_folder_url, href))

    return sorted(partition_urls)

# Documented missing source files.
# Confirmed via directory listing and HTTP 404 on 2026-12-10.
# Source files unavailable as of 2026-12-10.
KNOWN_MISSING_SOURCE_DATES = {
    ("binc", "usdtbrl"): {
        "2024-11-14",
        "2026-05-31",
    }
}

def get_files_in_partition(partition_url):

    # Deterministic discovery for Binance USDT/BRL
    if "/trades/binc/spot/usdtbrl/" in partition_url:

        month = partition_url.rstrip("/").split("/")[-1]
        year, month_num = map(int, month.split("-"))

        first_day = date(year, month_num, 1)

        last_day = date(
            year,
            month_num,
            calendar.monthrange(year, month_num)[1]
        )

        # Binance USDT/BRL listing date
        first_day = max(
            first_day,
            date(2020, 10, 13)
        )

        # Exclude the current unfinished UTC day
        last_day = min(
            last_day,
            datetime.now(timezone.utc).date()
            - timedelta(days=1)
        )

        file_urls = []

        current_day = first_day

        while current_day <= last_day:
            day_string = current_day.isoformat()

            if day_string not in KNOWN_MISSING_SOURCE_DATES.get(
                ("binc", "usdtbrl"), set()
            ):
                filename = (
                    "trades_binc_spot_usdtbrl_"
                    + f"{day_string}.csv.gz"
                )
                file_urls.append(urljoin(partition_url, filename))

            current_day += timedelta(days=1)

        return file_urls

    # Standard directory discovery for all other markets
    response = get_response(partition_url)

    soup = BeautifulSoup(
        response.text,
        "html.parser"
    )

    file_urls = set()

    for link in soup.find_all("a"):

        href = link.get("href", "")

        if href.endswith((".csv", ".gz")):
            file_urls.add(
                urljoin(partition_url, href)
            )

    return sorted(file_urls)


def download_partition(partition_url, output_path):
    """Download and save a single monthly partition."""

    file_urls = get_files_in_partition(partition_url)

    if not file_urls:
        raise RuntimeError("No trade files found.")

    chunk_dfs = []

    for i, file_url in enumerate(file_urls, start=1):

        print(f"    Downloading chunk {i}/{len(file_urls)}")

        response = get_response(file_url)

        compression = (
            "gzip" if file_url.endswith(".gz") else None
        )

        df = pd.read_csv(
            BytesIO(response.content),
            compression=compression,
            dtype=DTYPES,
        )

        chunk_dfs.append(df)

        del response

    # Combine only one month's data
    master_df = pd.concat(chunk_dfs, ignore_index=True)
    chunk_dfs.clear()

    # Convert timestamps to UTC
    master_df["timestamp"] = pd.to_datetime(
        master_df["date"],
        unit="ms",
        utc=True,
    )

    master_df.set_index("timestamp", inplace=True)
    master_df.sort_index(inplace=True)

    # Save to a temporary file first.
    # Prevent incomplete downloads from appearing complete.
    temp_path = output_path.with_suffix(".parquet.tmp")

    master_df.to_parquet(
        temp_path,
        compression="snappy",
    )

    temp_path.replace(output_path)

    n_rows = len(master_df)

    del master_df

    return n_rows

def is_partition_complete(partition_url, output_path):
    """Check whether saved data covers the available source dates."""

    if not output_path.exists():
        return False

    try:
        file_urls = get_files_in_partition(partition_url)

        expected_dates = set()

        for url in file_urls:
            match = re.search(
                r"\d{4}-\d{2}-\d{2}",
                url
            )

            if match:
                expected_dates.add(match.group())

        if not expected_dates:
            return False

        df = pd.read_parquet(output_path, columns=[])

        actual_dates = set(
            df.index.strftime("%Y-%m-%d")
        )

        missing_dates = expected_dates - actual_dates

        if missing_dates:
            print(
                f"  Incomplete: {len(actual_dates)}/"
                f"{len(expected_dates)} source days covered."
            )
            return False

        return True

    except Exception as e:
        print(f"  Validation failed: {e}")
        return False

def load_kaiko_panel(targets, start_month=None, end_month=None):
    """Download monthly Kaiko partitions to local storage."""

    load_browser_cookies(SESSION)

    panel_data = {}
    failed_partitions = []

    for target in targets:

        exch = target["exchange"]
        pair = target["pair"]

        print(f"\nProcessing: {exch.upper()} | {pair}")

        market = target.get("market", "spot")

        if market:
            pair_folder_url = (
                f"{BASE_URL}trades/{exch}/{market}/{pair}/"
            )
        else:
            pair_folder_url = (
                f"{BASE_URL}trades/{exch}/{pair}/"
            )

        print(f"  Source: {pair_folder_url}")

        output_folder = OUTPUT_DIR / exch / pair
        output_folder.mkdir(parents=True, exist_ok=True)

        panel_data[(exch, pair)] = []

        try:
            partition_urls = get_monthly_partition_urls(
                pair_folder_url
            )
        except Exception as e:
            print(f"  Failed to list partitions: {e}")
            failed_partitions.append((exch, pair, "listing"))
            continue

        print(f"  Found {len(partition_urls)} monthly folders.")

        for partition_url in partition_urls:

            month = partition_url.rstrip("/").split("/")[-1]

            # Optional date filters
            if start_month and month < start_month:
                continue

            if end_month and month > end_month:
                continue

            output_path = output_folder / f"{month}.parquet"

            # Resume without redownloading completed months
            # Resume only if the existing partition is complete
            if is_partition_complete(partition_url, output_path):
                print(f"  Skipping {month}: verified date coverage.")
                panel_data[(exch, pair)].append(output_path)
                continue

            if output_path.exists():
                print(f"  Redownloading incomplete month: {month}")

            print(f"  Processing {month}...")

            try:
                n_rows = download_partition(
                    partition_url,
                    output_path,
                )

                panel_data[(exch, pair)].append(output_path)

                size_mb = output_path.stat().st_size / 1024**2

                print(
                    f"  Saved {n_rows:,} rows | "
                    f"{size_mb:.2f} MB"
                )

            except Exception as e:
                print(f"  Failed {month}: {e}")
                failed_partitions.append((exch, pair, month))

    print("\nDownload summary")

    for (exch, pair), paths in panel_data.items():
        print(f"  {exch}/{pair}: {len(paths)} monthly files")

    if failed_partitions:
        print("\nFailed partitions:")

        for partition in failed_partitions:
            print(f"  {partition}")

    print(f"\nData directory: {OUTPUT_DIR}")

    return panel_data


if __name__ == "__main__":

    dataset_panel = load_kaiko_panel(TARGETS)
