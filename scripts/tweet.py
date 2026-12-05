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


def fetch_vxtwitter(handle: str, tweet_id: str) -> dict:
    r = requests.get(f"https://api.vxtwitter.com/{handle}/status/{tweet_id}", headers=UA, timeout=20)
    if r.status_code != 200:
        raise FetchError(f"vxtwitter HTTP {r.status_code}")
    t = r.json()
    text = htmllib.unescape(t.get("text") or "")
    text = TCO_TRAIL_RE.sub("", text).strip()
    if not text:
        raise FetchError("vxtwitter 沒有回傳文字")
    date = None
    if t.get("date_epoch"):
        date = zh_date(datetime.fromtimestamp(t["date_epoch"], tz=timezone.utc))
    return {
        "name": t.get("user_name") or handle,
        "text": text,
        "date": date,
        "has_media": bool(t.get("mediaURLs") or t.get("media_extended")),
    }


def looks_truncated(text: str) -> bool:
    """X's embed cuts long posts at ~280 characters and ends them with an ellipsis."""
    t = text.rstrip()
    return t.endswith("…") or t.endswith("...") or len(t) >= 270


def fetch(handle: str, tweet_id: str) -> dict:
    errors = []
    first = None
    try:
        first = fetch_oembed(handle, tweet_id)
    except Exception as e:  # noqa: BLE001
        errors.append(f"fetch_oembed: {e}")
    if first and first["text"] and not looks_truncated(first["text"]):
        first.update(handle=handle, url=canonical_url(handle, tweet_id), source="fetch_oembed")
        return first
    # Long post (or embed failed): ask the full-text readers, keep the longest text.
    best = first if first and first["text"] else None
    for fn in (fetch_fxtwitter, fetch_vxtwitter):
        try:
            info = fn(handle, tweet_id)
            if info["text"] and (best is None or len(info["text"]) > len(best["text"])):
                info["source"] = fn.__name__
                if best and best.get("date") and not info.get("date"):
                    info["date"] = best["date"]
                best = info
        except Exception as e:  # noqa: BLE001
            errors.append(f"{fn.__name__}: {e}")
    if best and best["text"]:
        best.update(handle=handle, url=canonical_url(handle, tweet_id))
        best.setdefault("source", "fetch_oembed")
        if looks_truncated(best["text"]) and best["text"].rstrip().endswith(("…", "...")):
            best["truncated"] = True
        return best
    raise FetchError("；".join(errors) or "沒有文字（可能是純圖片/影片推文）")


def _old_fetch(handle: str, tweet_id: str) -> dict:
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
