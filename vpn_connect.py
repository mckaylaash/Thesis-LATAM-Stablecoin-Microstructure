import gzip
from io import BytesIO
import os
import sys
from bs4 import BeautifulSoup
import browser_cookie3
import pandas as pd
import requests
import urllib3


# Princeton DSS configuration for Adroit
DIRECT_BASE_URL = "https://dss2.princeton.edu/Kaiko/"
BASE_URL = DIRECT_BASE_URL
COOKIE_DOMAIN = "dss2.princeton.edu"

SESSION = requests.Session()

# Use Adroit's system SSL certificates
SESSION.verify = "/etc/pki/tls/certs/ca-bundle.crt"

SESSION.headers.update({
    "User-Agent": "Mozilla/5.0",
    "Accept": "*/*",
})


def load_browser_cookies(
    session: requests.Session,
    domain: str = COOKIE_DOMAIN,
    browser=None,
) -> int:
    """Load authenticated browser cookies on Adroit."""

    browser_name = (
        browser or os.environ.get("VPN_BROWSER", "firefox")
    ).strip().lower()

    loader = getattr(browser_cookie3, browser_name, None)

    if loader is None:
        raise ValueError(f"Unsupported browser: {browser_name}")

    session.cookies.clear()

    jar = loader(domain_name=domain)

    loaded = 0

    for cookie in jar:
        if cookie.is_expired():
            continue

        session.cookies.set_cookie(cookie)
        loaded += 1

    print(
        f"Loaded {loaded} active cookie(s) "
        f"for {domain} from {browser_name}"
    )

    if not loaded:
        raise RuntimeError(
            "No active cookies found. "
            "Log into Kaiko using Firefox on Adroit."
        )

    return loaded


def test_connection():
    """Verify authenticated access to the Kaiko directory."""

    try:
        load_browser_cookies(SESSION)

        test_url = (
            f"{BASE_URL}trades/binc/spot/usdtbrl/2021-01/"
        )

        res = SESSION.get(test_url, timeout=30)
        res.raise_for_status()

        print(f"Status: {res.status_code}")
        print(f"Final URL: {res.url}")
        print(f"Directory found: {'Index of' in res.text}")

        if (
            not res.url.startswith(BASE_URL)
            or "Index of" not in res.text
        ):
            print("Authentication failed. Refresh Firefox login.")
            return False

        print("Authentication successful!")
        return True

    except Exception as e:
        print(f"Connection failed: {e}")
        return False


def inspect_url(url: str) -> None:
    """Fetch a Kaiko URL and inspect its contents."""

    load_browser_cookies(SESSION)

    try:
        res = SESSION.get(url, timeout=30)
        res.raise_for_status()

    except requests.RequestException as e:
        print(f"Request failed: {e}")
        return

    ctype = res.headers.get("Content-Type", "")

    print(
        f"Status: {res.status_code} | "
        f"Content-Type: {ctype} | URL: {res.url}"
    )

    if not res.url.startswith(BASE_URL):
        print("Authentication failed.")
        return

    if "html" in ctype.lower():
        soup = BeautifulSoup(res.text, "html.parser")

        links = [
            a.get("href")
            for a in soup.find_all("a")
            if a.get("href")
        ]

        print(f"Found {len(links)} link(s):")

        for href in links[:30]:
            print(f"  {href}")

        return

    raw = res.content

    if url.endswith(".gz") or "gzip" in ctype.lower():
        raw = gzip.decompress(raw)

    if url.endswith(".parquet") or "parquet" in ctype.lower():
        df = pd.read_parquet(BytesIO(raw))
        print(f"Parquet shape: {df.shape}")
        print(f"Columns: {list(df.columns)}")
        print(df.head(5))

    else:
        lines = raw.decode(
            "utf-8", errors="replace"
        ).splitlines()

        for line in lines[:10]:
            print(line[:200])


if __name__ == "__main__":
    if len(sys.argv) > 1:
        inspect_url(sys.argv[1])

    elif test_connection():
        print("Ready to fetch trade data panels.")
