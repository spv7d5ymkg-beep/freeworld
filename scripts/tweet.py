"""Fetch a tweet's author, text and date from a link, without the X API."""
import html as htmllib
import re
from datetime import datetime, timezone

import requests
from bs4 import BeautifulSoup

URL_RE = re.compile(
    r"https?://(?:www\.|mobile\.|m\.)?(?:twitter|x|fxtwitter|vxtwitter|fixupx|fixvx)\.com/"
    r"([A-Za-z0-9_]{1,15})/status(?:es)?/(\d+)",
    re.IGNORECASE,
)
MEDIA_RE = re.compile(r"\s*(?:https?://)?pic\.(?:twitter|x)\.com/\S+")
TCO_TRAIL_RE = re.compile(r"\s*https://t\.co/\w+\s*$")
UA = {"User-Agent": "Mozilla/5.0 (freeworld-tw translation bot)"}


class FetchError(Exception):
    pass


def find_tweet(text: str):
    """Return (handle, tweet_id) for the first tweet link in text, or None."""
    m = URL_RE.search(text or "")
    return (m.group(1), m.group(2)) if m else None


def canonical_url(handle: str, tweet_id: str) -> str:
    return f"https://x.com/{handle}/status/{tweet_id}"


def zh_date(d: datetime) -> str:
    return f"{d.year}年{d.month}月{d.day}日"


def parse_oembed_html(blockquote_html: str) -> dict:
    soup = BeautifulSoup(blockquote_html, "html.parser")
    p = soup.find("p")
    if p is None:
        raise FetchError("oEmbed 回傳內容沒有推文文字")
    for br in p.find_all("br"):
        br.replace_with("\n")
    has_media = False
    for a in p.find_all("a"):
        label = a.get_text()
        if re.match(r"^(?:https?://)?pic\.(?:twitter|x)\.com/", label):
            has_media = True
            a.replace_with("")
        else:
            a.replace_with(label)
    text = p.get_text()
    text = MEDIA_RE.sub("", text)
    text = TCO_TRAIL_RE.sub("", text).strip()

    # Text after the <p>: "&mdash; Display Name (@handle) <a>Month D, YYYY</a>"
    bq = soup.find("blockquote")
    tail = bq.get_text(" ", strip=True) if bq else ""
    after = tail.split("—")[-1] if "—" in tail else tail
    name = None
    m = re.search(r"^\s*(.*?)\s*\(@([A-Za-z0-9_]+)\)", after)
    if m:
        name = m.group(1).strip()
    date = None
    links = bq.find_all("a") if bq else []
    if links:
        raw = links[-1].get_text(strip=True)
        try:
            date = zh_date(datetime.strptime(raw, "%B %d, %Y"))
        except ValueError:
            date = None
    return {"name": name, "text": text, "date": date, "has_media": has_media}


def fetch_oembed(handle: str, tweet_id: str) -> dict:
    r = requests.get(
        "https://publish.twitter.com/oembed",
        params={
            "url": f"https://twitter.com/{handle}/status/{tweet_id}",
            "omit_script": "true",
            "dnt": "true",
            "lang": "en",
        },
        headers=UA,
        timeout=20,
    )
    if r.status_code != 200:
        raise FetchError(f"oEmbed HTTP {r.status_code}")
    data = r.json()
    info = parse_oembed_html(data.get("html", ""))
    if not info["name"]:
        info["name"] = data.get("author_name") or handle
    return info


def fetch_fxtwitter(handle: str, tweet_id: str) -> dict:
    r = requests.get(f"https://api.fxtwitter.com/{handle}/status/{tweet_id}", headers=UA, timeout=20)
    if r.status_code != 200:
        raise FetchError(f"fxtwitter HTTP {r.status_code}")
    t = r.json().get("tweet") or {}
    if not t.get("text") and not t.get("media"):
        raise FetchError("fxtwitter 沒有回傳推文")
    date = None
    if t.get("created_timestamp"):
        date = zh_date(datetime.fromtimestamp(t["created_timestamp"], tz=timezone.utc))
    author = t.get("author") or {}
    text = htmllib.unescape(t.get("text") or "")
    text = TCO_TRAIL_RE.sub("", text).strip()
    return {
        "name": author.get("name") or handle,
        "text": text,
        "date": date,
        "has_media": bool(t.get("media")),
    }


def fetch(handle: str, tweet_id: str) -> dict:
    errors = []
    for fn in (fetch_oembed, fetch_fxtwitter):
        try:
            info = fn(handle, tweet_id)
            if info["text"]:
                info["handle"] = handle
                info["url"] = canonical_url(handle, tweet_id)
                info["source"] = fn.__name__
                return info
            errors.append(f"{fn.__name__}: 沒有文字（可能是純圖片/影片推文）")
        except Exception as e:  # noqa: BLE001
            errors.append(f"{fn.__name__}: {e}")
    raise FetchError("；".join(errors))
