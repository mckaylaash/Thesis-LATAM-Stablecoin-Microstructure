import requests
import browser_cookie3

BASE_URL = "https://dss2.princeton.edu/Kaiko/"
COOKIE_DOMAIN = "dss2.princeton.edu"

SESSION = requests.Session()
SESSION.verify = "/etc/pki/tls/certs/ca-bundle.crt"


def load_browser_cookies(session):
    cookies = browser_cookie3.firefox(
        domain_name=COOKIE_DOMAIN
    )
    session.cookies.update(cookies)
    return session


if __name__ == "__main__":
    load_browser_cookies(SESSION)

    url = BASE_URL + "trades/btso/spot/usdtbrl/2024-05/"

    response = SESSION.get(url, timeout=30)

    print("Status:", response.status_code)
    print("Final URL:", response.url)
    print("Directory found:", "Index of" in response.text)
