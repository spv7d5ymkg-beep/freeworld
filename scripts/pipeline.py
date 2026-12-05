"""自由世界 pipeline: prepare / command / publish / refresh.

Usage (run from repo root inside GitHub Actions):
  python scripts/pipeline.py prepare <issue_number>
  python scripts/pipeline.py command <issue_number>      # comment body in env COMMENT_BODY
  python scripts/pipeline.py publish
  python scripts/pipeline.py refresh
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render as render_mod  # noqa: E402
import translate as tr  # noqa: E402
import tweet as tw  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "posts"
IMAGES = ROOT / "images"
STATE = ROOT / "state.json"
CFG = yaml.safe_load((ROOT / "config.yml").read_text(encoding="utf-8"))
TZ = ZoneInfo(CFG.get("timezone", "Asia/Taipei"))

REPO = os.environ.get("GITHUB_REPOSITORY", "owner/repo")
API = "https://api.github.com"

L_PENDING, L_APPROVED, L_POSTED, L_FAILED = "待審核", "已核准", "已發布", "發布失敗"

HELP = (
    "**指令**（在留言輸入）\n"
    "- `/approve` 核准，排入下一個發文時段\n"
    "- `/now` 核准並立刻發布（略過時段）\n"
    "- `/edit 新譯文` 用你的譯文重新產生圖片（之後要再 `/approve`）\n"
    "- `/caption 說明文字` 自訂 Instagram 說明欄（原文連結會自動加在最後；只打 `/caption` 清除）\n"
    "- `/retranslate` 重新翻譯一次\n"
    "- `/reject` 不發，關閉這則\n"
    "- `/retry` 從頭再跑一次（抓推文＋翻譯＋產生圖片）"
)


# ---------- GitHub helpers ----------

def gh(method: str, path: str, **kw):
    r = requests.request(
        method,
        f"{API}{path}",
        headers={
            "Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}",
            "Accept": "application/vnd.github+json",
        },
        timeout=30,
        **kw,
    )
    r.raise_for_status()
    return r.json() if r.content else None


def comment(issue: int, body: str):
    gh("POST", f"/repos/{REPO}/issues/{issue}/comments", json={"body": body})


def set_label(issue: int, label: str):
    gh("PUT", f"/repos/{REPO}/issues/{issue}/labels", json={"labels": [label]})


def close_issue(issue: int, reason: str = "completed"):
    gh("PATCH", f"/repos/{REPO}/issues/{issue}", json={"state": "closed", "state_reason": reason})


def git(*args) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def commit_and_push(paths: list, message: str) -> str:
    git("add", *[str(p) for p in paths])
    if not git("status", "--porcelain"):
        return git("rev-parse", "HEAD")
    git("commit", "-m", message)
    for attempt in range(5):
        try:
            git("push")
            break
        except subprocess.CalledProcessError:
            time.sleep(2 + attempt * 3)
            try:
                git("pull", "--rebase", "-X", "theirs")
            except subprocess.CalledProcessError:
                subprocess.run(["git", "rebase", "--abort"], cwd=ROOT, capture_output=True)
                git("fetch", "origin", "main")
                git("reset", "--soft", "FETCH_HEAD")
                git("add", *[str(p) for p in paths])
                git("commit", "-m", message)
    else:
        raise RuntimeError("git push 失敗")
    return git("rev-parse", "HEAD")


def raw_url(sha: str, rel_path: str) -> str:
    return f"https://raw.githubusercontent.com/{REPO}/{sha}/{rel_path}"


# ---------- post records ----------

def post_path(n: int) -> Path:
    return POSTS / f"{n}.json"


def load_post(n: int) -> dict:
    return json.loads(post_path(n).read_text(encoding="utf-8"))


def save_post(n: int, post: dict):
    POSTS.mkdir(exist_ok=True)
    post_path(n).write_text(json.dumps(post, ensure_ascii=False, indent=2), encoding="utf-8")


def now() -> datetime:
    return datetime.now(TZ)


IG_CAPTION_LIMIT = 2200


def build_caption(post: dict) -> str:
    """Instagram caption: the owner's text (if any), then the original tweet link."""
    custom = (post.get("caption") or "").strip()
    return f"{custom}\n\n原文：{post['url']}" if custom else post["url"]


# ---------- steps ----------

def render_and_show(n: int, post: dict, heading: str):
    IMAGES.mkdir(exist_ok=True)
    img_rel = f"images/{n}.jpg"
    try:
        render_mod.render(post["name"], post["handle"], post["translation"], post.get("date") or "", str(ROOT / img_rel))
    except render_mod.TextTooLong as e:
        save_post(n, post)
        commit_and_push([post_path(n)], f"#{n} 譯文過長")
        comment(n, f"⚠️ {e}\n\n目前譯文：\n\n{quote(post['translation'])}\n\n{HELP}")
        set_label(n, L_PENDING)
        return
    post["image"] = img_rel
    save_post(n, post)
    sha = commit_and_push([post_path(n), ROOT / img_rel], f"#{n} {heading}")
    post["image_sha"] = sha
    save_post(n, post)
    commit_and_push([post_path(n)], f"#{n} 記錄圖片版本")

    notes = []
    if post.get("truncated"):
        notes.append("✂️ 抓到的原文看起來被截斷了（結尾是「…」），三個來源都拿不到全文。請用 `/edit` 補完整譯文。")
    if post.get("has_media"):
        notes.append("📎 這則推文附有圖片或影片，圖卡上不會出現。請確認只看文字是否還看得懂。")
    if post.get("model"):
        notes.append(f"翻譯模型：`{post['model']}`")
    body = (
        f"### {heading}\n\n"
        f"![預覽]({raw_url(sha, img_rel)})\n\n"
        f"**原文**（{post['name']} @{post['handle']}）\n\n{quote(post['original'])}\n\n"
        f"**譯文**\n\n{quote(post['translation'])}\n\n"
        + ("\n".join(notes) + "\n\n" if notes else "")
        + f"**說明欄**\n\n{quote(build_caption(post))}\n\n{HELP}"
    )
    comment(n, body)
    set_label(n, L_PENDING)


def quote(text: str) -> str:
    return "\n".join("> " + line if line else ">" for line in text.splitlines())


AUTO_RE = __import__("re").compile(r"(?<![\w/])/(now|approve)\b", __import__("re").IGNORECASE)


CAPTION_RE = __import__("re").compile(r"^[ \t]*/caption\b[ \t]*", __import__("re").IGNORECASE | __import__("re").MULTILINE)


def split_caption(text: str):
    """Split an issue body at a line starting with '/caption'. Returns (rest, caption or None).

    Everything after '/caption' is the caption, so words like '/now' inside it
    are never treated as commands.
    """
    m = CAPTION_RE.search(text or "")
    if not m:
        return text or "", None
    return text[: m.start()], text[m.end():].strip()


def caption_too_long(post: dict) -> bool:
    return len(build_caption(post)) > IG_CAPTION_LIMIT


def auto_command(text: str):
    """'/now' or '/approve' typed in the new issue itself (outside the tweet link)."""
    cleaned = __import__("re").sub(r"https?://\S+", " ", text or "")
    m = AUTO_RE.search(cleaned)
    return f"/{m.group(1).lower()}" if m else None


def cmd_prepare(n: int):
    issue = gh("GET", f"/repos/{REPO}/issues/{n}")
    body, caption = split_caption(issue.get("body") or "")
    issue_text = f"{issue.get('title') or ''}\n{body}"
    auto = auto_command(issue_text)
    if caption is None and post_path(n).exists():  # /retry keeps a caption set with /caption
        caption = load_post(n).get("caption")
    found = tw.find_tweet(issue_text)
    if not found:
        comment(n, "❌ 找不到推文連結（需要 x.com 或 twitter.com 的 /status/ 連結）。")
        close_issue(n, "not_planned")
        return
    handle, tid = found
    try:
        info = tw.fetch(handle, tid)
    except tw.FetchError as e:
        comment(n, f"❌ 抓不到推文內容：{e}\n\n可能是推文已刪除、帳號鎖定，或是純圖片／影片推文。")
        close_issue(n, "not_planned")
        return
    post = {
        "url": info["url"],
        "name": info["name"],
        "handle": info["handle"],
        "date": info["date"],
        "original": info["text"],
        "has_media": info["has_media"],
        "truncated": info.get("truncated", False),
        "source": info.get("source"),
        "status": "pending",
        "created_at": now().isoformat(),
    }
    if caption:
        post["caption"] = caption
    try:
        post["translation"], post["model"] = tr.translate(post["name"], post["handle"], post["original"], CFG)
    except tr.TranslateError as e:
        post["translation"] = ""
        save_post(n, post)
        commit_and_push([post_path(n)], f"#{n} 翻譯失敗")
        comment(
            n,
            f"⚠️ 自動翻譯失敗：\n```\n{e}\n```\n**原文**\n\n{quote(post['original'])}\n\n"
            f"請用 `/edit 你的譯文` 手動提供翻譯。\n\n{HELP}",
        )
        set_label(n, L_PENDING)
        return
    render_and_show(n, post, "預覽")
    if auto:
        post = load_post(n)
        blockers = []
        if not post.get("image_sha"):
            blockers.append("圖片沒有產生成功（可能譯文太長）")
        if post.get("truncated"):
            blockers.append("原文可能被截斷")
        if post.get("has_media"):
            blockers.append("推文附有圖片／影片，圖卡上看不到")
        if caption_too_long(post):
            blockers.append(f"說明欄超過 Instagram 上限 {IG_CAPTION_LIMIT} 字，請用 `/caption` 縮短")
        if blockers:
            comment(n, f"⏸️ 你要求 `{auto}`，但這則需要先人工確認：" + "、".join(blockers)
                    + f"。\n確認預覽沒問題後，留言 `{auto}` 即可。")
            return
        cmd_command(n, auto)


def cmd_command(n: int, body: str):
    body = (body or "").strip()
    if not body.startswith("/"):
        return
    first, _, rest = body.partition("\n")
    cmd, _, arg = first.partition(" ")
    cmd = cmd.lower()
    arg = (arg + ("\n" + rest if rest else "")).strip()

    if cmd == "/retry":
        cmd_prepare(n)
        return
    if not post_path(n).exists():
        comment(n, "❌ 這則還沒有預覽資料。留言 `/retry` 重新產生。")
        return
    post = load_post(n)

    if cmd == "/edit":
        if not arg:
            comment(n, "用法：`/edit 新譯文`（譯文可以換行）")
            return
        post["translation"] = tr.to_taiwan(arg)
        post["model"] = "手動"
        post["status"] = "pending"
        render_and_show(n, post, "已更新譯文")
    elif cmd == "/caption":
        if post.get("status") == "posted":
            comment(n, "❌ 這則已經發布了，說明欄無法再改。")
            return
        post["caption"] = arg
        full = build_caption(post)
        if caption_too_long(post):
            comment(n, f"❌ 說明欄太長（{len(full)} 字，Instagram 上限 {IG_CAPTION_LIMIT} 字，含原文連結）。")
            return
        save_post(n, post)
        commit_and_push([post_path(n)], f"#{n} 更新說明欄")
        msg = "✏️ 已更新說明欄：" if arg else "✏️ 已清除自訂說明欄，只放原文連結："
        tail = "" if post.get("status") == "approved" else "\n\n確認沒問題後留言 `/approve` 或 `/now`。"
        comment(n, f"{msg}\n\n{quote(full)}{tail}")
    elif cmd == "/retranslate":
        try:
            post["translation"], post["model"] = tr.translate(post["name"], post["handle"], post["original"], CFG)
        except tr.TranslateError as e:
            comment(n, f"⚠️ 重新翻譯失敗：\n```\n{e}\n```")
            return
        post["status"] = "pending"
        render_and_show(n, post, "重新翻譯")
    elif cmd in ("/approve", "/now"):
        if not post.get("image_sha"):
            comment(n, "❌ 還沒有可發布的圖片，請先 `/edit` 提供譯文。")
            return
        if caption_too_long(post):
            comment(n, f"❌ 說明欄超過 Instagram 上限 {IG_CAPTION_LIMIT} 字（含原文連結），請先用 `/caption` 縮短。")
            return
        post["status"] = "approved"
        post["approved_at"] = now().isoformat()
        post["post_now"] = cmd == "/now"
        save_post(n, post)
        commit_and_push([post_path(n)], f"#{n} 核准")
        set_label(n, L_APPROVED)
        if cmd == "/now":
            comment(n, "✅ 已核准，馬上發布。")
            publish_one(n, post)
        else:
            comment(n, f"✅ 已核准，排入佇列。下一個可發文時段：{next_slot_text()}")
    elif cmd == "/reject":
        post["status"] = "rejected"
        save_post(n, post)
        commit_and_push([post_path(n)], f"#{n} 不發布")
        comment(n, "🗑️ 不發布，已關閉。")
        close_issue(n, "not_planned")
    else:
        comment(n, f"看不懂的指令：`{cmd}`\n\n{HELP}")


# ---------- scheduling ----------

def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {}


def slots_for(day: datetime) -> list:
    out = []
    for s in CFG["slots"]:
        h, m = map(int, s.split(":"))
        out.append(day.replace(hour=h, minute=m, second=0, microsecond=0))
    return sorted(out)


def current_slot(t: datetime):
    past = [s for s in slots_for(t) if s <= t]
    return past[-1] if past else None


def can_post_now(t: datetime, state: dict) -> bool:
    slot = current_slot(t)
    if slot is None:
        return False
    if state.get("last_slot") == slot.isoformat():
        return False
    last = state.get("last_post_at")
    if last and t - datetime.fromisoformat(last) < timedelta(hours=CFG.get("min_gap_hours", 3)):
        return False
    return True


def next_slot_text() -> str:
    t, state = now(), load_state()
    if can_post_now(t, state):
        return "30 分鐘內"
    gap_end = None
    if state.get("last_post_at"):
        gap_end = datetime.fromisoformat(state["last_post_at"]) + timedelta(hours=CFG.get("min_gap_hours", 3))
    for d in range(0, 3):
        for s in slots_for(t + timedelta(days=d)):
            if s > t and (gap_end is None or s >= gap_end):
                return s.strftime("%m/%d %H:%M")
    return "稍後"


def approved_queue() -> list:
    items = []
    for f in POSTS.glob("*.json") if POSTS.exists() else []:
        p = json.loads(f.read_text(encoding="utf-8"))
        if p.get("status") == "approved":
            items.append((p.get("approved_at", ""), int(f.stem), p))
    return [(n, p) for _, n, p in sorted(items)]


# ---------- Instagram ----------

def ig(method: str, path: str, **params):
    base = f"https://{CFG.get('ig_api_host', 'graph.facebook.com')}/{CFG.get('ig_api_version', 'v27.0')}"
    params["access_token"] = os.environ["IG_ACCESS_TOKEN"]
    if method == "GET":
        r = requests.get(f"{base}{path}", params=params, timeout=60)
    else:
        r = requests.post(f"{base}{path}", data=params, timeout=60)
    data = r.json()
    if r.status_code != 200 or "error" in data:
        raise RuntimeError(f"Instagram API: {data.get('error', data)}")
    return data


def instagram_publish(image_url: str, caption: str) -> str:
    uid = os.environ.get("IG_USER_ID")
    if not uid:
        if CFG.get("ig_api_host") == "graph.instagram.com":
            uid = "me"
        else:
            raise RuntimeError("沒有設定 IG_USER_ID secret（Instagram 帳號 ID）")
    container = ig("POST", f"/{uid}/media", image_url=image_url, caption=caption)["id"]
    for _ in range(30):
        status = ig("GET", f"/{container}", fields="status_code").get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram 處理圖片失敗：{status}")
        time.sleep(5)
    media_id = ig("POST", f"/{uid}/media_publish", creation_id=container)["id"]
    try:
        return ig("GET", f"/{media_id}", fields="permalink").get("permalink", "")
    except RuntimeError:
        return ""


def publish_one(n: int, post: dict):
    try:
        link = instagram_publish(raw_url(post["image_sha"], post["image"]), build_caption(post))
    except Exception as e:  # noqa: BLE001
        post["status"] = "failed"
        save_post(n, post)
        commit_and_push([post_path(n)], f"#{n} 發布失敗")
        set_label(n, L_FAILED)
        comment(n, f"❌ 發布失敗：\n```\n{e}\n```\n修正後留言 `/approve` 重試。")
        return
    t = now()
    post.update(status="posted", posted_at=t.isoformat(), permalink=link)
    save_post(n, post)
    state = load_state()
    state["last_post_at"] = t.isoformat()
    slot = current_slot(t)
    if slot and not post.get("post_now"):
        state["last_slot"] = slot.isoformat()
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    commit_and_push([post_path(n), STATE], f"#{n} 已發布")
    set_label(n, L_POSTED)
    comment(n, f"🎉 已發布到 Instagram：{link or '（取得連結失敗，請到帳號確認）'}")
    close_issue(n)


def cmd_publish():
    t, state = now(), load_state()
    queue = approved_queue()
    if not queue:
        print("佇列是空的")
        return
    if not can_post_now(t, state):
        print(f"現在不是發文時段（{t:%H:%M}）")
        return
    n, post = queue[0]
    print(f"發布 #{n}")
    publish_one(n, post)


def cmd_check():
    uid = os.environ.get("IG_USER_ID") or "me"
    info = ig("GET", f"/{uid}", fields="username,name")
    limit = ig("GET", f"/{uid}/content_publishing_limit", fields="quota_usage,config")
    print(f"✅ 連線成功：@{info.get('username')}（{info.get('name', '')}）")
    print(f"24 小時內已發文數：{limit}")


# ---------- token refresh ----------

def cmd_refresh():
    from base64 import b64encode

    from nacl import encoding, public

    if CFG.get("ig_api_host", "graph.facebook.com") != "graph.instagram.com":
        print("使用 Facebook 粉絲專頁權杖：不會過期，不需要更新。")
        return
    r = requests.get(
        "https://graph.instagram.com/refresh_access_token",
        params={"grant_type": "ig_refresh_token", "access_token": os.environ["IG_ACCESS_TOKEN"]},
        timeout=30,
    )
    data = r.json()
    if "access_token" not in data:
        raise SystemExit(f"Token 更新失敗：{data}")
    admin = os.environ["GH_ADMIN_TOKEN"]
    headers = {"Authorization": f"Bearer {admin}", "Accept": "application/vnd.github+json"}
    key = requests.get(f"{API}/repos/{REPO}/actions/secrets/public-key", headers=headers, timeout=30).json()
    box = public.SealedBox(public.PublicKey(key["key"].encode(), encoding.Base64Encoder()))
    sealed = b64encode(box.encrypt(data["access_token"].encode())).decode()
    resp = requests.put(
        f"{API}/repos/{REPO}/actions/secrets/IG_ACCESS_TOKEN",
        headers=headers,
        json={"encrypted_value": sealed, "key_id": key["key_id"]},
        timeout=30,
    )
    resp.raise_for_status()
    days = int(data.get("expires_in", 0)) // 86400
    print(f"Token 已更新，有效 {days} 天")


def report_crash(n: int, err: Exception):
    import traceback
    tb = "".join(traceback.format_exception(err))[-1500:]
    try:
        comment(n, f"❌ 處理時發生錯誤，留言 `/retry` 可重試：\n```\n{tb}\n```")
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    action = sys.argv[1]
    if action in ("prepare", "command"):
        num = int(sys.argv[2])
        try:
            if action == "prepare":
                cmd_prepare(num)
            else:
                cmd_command(num, os.environ.get("COMMENT_BODY", ""))
        except Exception as e:  # noqa: BLE001
            report_crash(num, e)
            raise
    elif action == "publish":
        cmd_publish()
    elif action == "check":
        cmd_check()
    elif action == "refresh":
        cmd_refresh()
    else:
        raise SystemExit(f"unknown action {action}")
