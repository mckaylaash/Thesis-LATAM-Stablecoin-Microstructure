import gzip
from io import BytesIO
import os
import sys
from bs4 import BeautifulSoup
import browser_cookie3
import pandas as pd
import requests
import urllib3

# Base configuration for Princeton DSS
DIRECT_BASE_URL = "https://dss2.princeton.edu/Kaiko/"
PROXY_BASE_URL = "https://vpn.princeton.edu/https-443/dss2.princeton.edu/Kaiko/"
BASE_URL = PROXY_BASE_URL
COOKIE_DOMAIN = "vpn.princeton.edu"
SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
})


def load_browser_cookies(
    session: requests.Session,
    domain: str = COOKIE_DOMAIN,
    browser: str | None = "chrome",
) -> int:
  """Autopull session cookies for `domain` from local browsers into `session`.

  Set `browser` (or env var `VPN_BROWSER`, e.g. 'chrome', 'firefox', 'safari')
  to target a specific browser, or leave None to try all supported browsers.
  """
  browser_name = (browser or os.environ.get("VPN_BROWSER", "")).strip().lower()
  if browser_name:
    loader = getattr(browser_cookie3, browser_name, None)
    if loader is None:
      raise ValueError(f"Unsupported browser: {browser_name}")
    loaders = [loader]
  else:
    loaders = list(browser_cookie3.all_browsers)

  session.cookies.clear()
  loaded = 0
  sources = []
  for loader in loaders:
    try:
      jar = loader(domain_name=domain)
    except (browser_cookie3.BrowserCookieError, PermissionError, OSError):
      continue

    count = 0
    for cookie in jar:
      if cookie.is_expired():
        continue
      session.cookies.set_cookie(cookie)
      count += 1
    if count:
      loaded += count
      sources.append(loader.__name__)

  if loaded:
    found_summary = ", ".join(
        f"{c.name}(len={len(c.value or '')})" for c in session.cookies
    )
    print(
        f"Loaded {loaded} active cookie(s) for {domain} from {', '.join(sources)}: "
        f"{found_summary}"
    )
  else:
    print(
        f"  ⚠️ No active cookies found for {domain} in local browsers. "
        "Make sure you are signed into vpn.princeton.edu in your browser."
    )
  return loaded

TARGETS = [
    {"exchange": "btso", "pair": "usdtars"},
    {"exchange": "btso", "pair": "usdtbrl"},
    {"exchange": "btso", "pair": "usdtmxn"},
    {"exchange": "merc", "pair": "usdtbrl"},
    {"exchange": "merc", "pair": "usdcbrl"},
    {"exchange": "bnce", "pair": "usdtbrl"},
]


def _get_with_ssl_fallback(url: str, timeout: int = 15) -> requests.Response:
  """GET `url`, retrying with verify=False if an internal cert is untrusted."""
  try:
    return SESSION.get(url, timeout=timeout)
  except requests.exceptions.SSLError:
    print("  ⚠️ SSL cert not in certifi bundle; retrying with verify=False...")
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
    SESSION.verify = False
    return SESSION.get(url, timeout=timeout)


def test_connection():
  """Verifies connectivity to dss2.princeton.edu/Kaiko/ using browser cookies."""
  global BASE_URL
  load_browser_cookies(SESSION)

  # 1. Try direct access first (works on campus eduroam or GlobalProtect VPN app)
  test_path = "trades/"
  try:
    res = _get_with_ssl_fallback(f"{DIRECT_BASE_URL}{test_path}", timeout=10)
    print(f"Direct Connection Test Status: {res.status_code} (URL: {res.url})")
    if res.status_code < 400 and "login.esp" not in res.url:
      BASE_URL = DIRECT_BASE_URL
      print("  ✅ Direct connection successful!")
      return True
  except requests.RequestException as e:
    print(f"Direct connection unavailable ({e}); trying vpn.princeton.edu proxy...")

  # 2. Fall back to GlobalProtect Clientless Web VPN
  try:
    res = _get_with_ssl_fallback(f"{PROXY_BASE_URL}{test_path}", timeout=15)
  except requests.RequestException as e:
    print(
        f"  ❌ Connection error: {e}\n"
        "  Check your internet/VPN connection, or refresh your session in Chrome."
    )
    return False
  print(f"Proxy Connection Test Status: {res.status_code} (URL: {res.url})")
  if res.status_code == 403 or "login.esp" in res.url:
    print(
        "  ❌ ERROR: Authentication failed (HTTP 403 or redirect). Your session"
        " cookies need to be refreshed from your browser."
    )
    return False
  BASE_URL = PROXY_BASE_URL
  print("  ✅ Authentication successful!")
  return True


def inspect_url(url: str) -> None:
  """Fetch an internal/VPN URL and print its content type, links, or data preview."""
  load_browser_cookies(SESSION)
  try:
    res = _get_with_ssl_fallback(url, timeout=20)
  except requests.RequestException as e:
    print(f"  ❌ Request failed: {e}")
    return

  ctype = res.headers.get("Content-Type", "")
  print(f"Status: {res.status_code} | Content-Type: {ctype} | URL: {res.url}")
  if res.status_code >= 400 or "login.esp" in res.url:
    print(res.text[:500])
    return

  if "html" in ctype.lower():
    soup = BeautifulSoup(res.text, "html.parser")
    links = [a.get("href") for a in soup.find_all("a") if a.get("href")]
    print(f"Found {len(links)} link(s) (showing up to 30):")
    for href in links[:30]:
      print(f"  {href}")
    return

  raw = res.content
  if url.endswith(".gz") or "gzip" in ctype.lower():
    raw = gzip.decompress(raw)

  if url.endswith(".parquet") or "parquet" in ctype.lower():
    df = pd.read_parquet(BytesIO(raw))
    print(f"Parquet shape: {df.shape}\nColumns: {list(df.columns)}")
    print(df.head(5))
  else:
    lines = raw.decode("utf-8", errors="replace").splitlines()
    print(f"Preview (first {min(len(lines), 10)} of {len(lines)} lines):")
    for line in lines[:10]:
      print(f"  {line[:200]}")


if __name__ == "__main__":
  if len(sys.argv) > 1:
    inspect_url(sys.argv[1])
  elif test_connection():
    # Proceed with downloading / processing target files
    print("Ready to fetch trade data panels.")