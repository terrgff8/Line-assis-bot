"""網址抓 title。失敗回 ''。"""
import re
import html as html_lib
import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE)


def extract_urls(text):
    """從訊息抽出所有 URL，去重保序"""
    seen = set()
    out = []
    for u in URL_RE.findall(text):
        u = u.rstrip(".,;:)】」")
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def fetch_title(url, timeout=8):
    try:
        r = requests.get(url, timeout=timeout, verify=False, allow_redirects=True,
                         headers={
                             "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                           "AppleWebKit/537.36 (KHTML, like Gecko) "
                                           "Chrome/120.0.0.0 Safari/537.36"
                         })
    except Exception:
        return ""

    # 嘗試從 header 取編碼，否則用 utf-8
    if not r.encoding or r.encoding.lower() == "iso-8859-1":
        r.encoding = r.apparent_encoding or "utf-8"

    html = r.text[:200_000]

    # 1) og:title 優先
    m = re.search(
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
        html, re.IGNORECASE)
    if m:
        return html_lib.unescape(m.group(1)).strip()[:200]

    # 2) twitter:title
    m = re.search(
        r'<meta[^>]+name=["\']twitter:title["\'][^>]+content=["\']([^"\']+)["\']',
        html, re.IGNORECASE)
    if m:
        return html_lib.unescape(m.group(1)).strip()[:200]

    # 3) <title>
    m = re.search(r"<title[^>]*>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    if m:
        title = re.sub(r"\s+", " ", html_lib.unescape(m.group(1))).strip()
        return title[:200]

    return ""


if __name__ == "__main__":
    import sys
    for u in sys.argv[1:]:
        print(f"{u} -> {fetch_title(u)}")
