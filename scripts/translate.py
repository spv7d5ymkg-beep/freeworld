"""Translate a tweet into Traditional Chinese for Taiwanese readers, using free model tiers."""
import os

import requests

SYSTEM_PROMPT = """你是專業譯者，負責把社群貼文翻譯成給台灣讀者看的繁體中文。

規則：
1. 只輸出譯文本身。不要加前言、註解、引號或「譯文：」之類的標籤。
2. 使用台灣正體字與台灣用語，絕對不要用中國大陸用語。例如：影片（非視頻）、品質（非質量）、網路（非網絡）、軟體（非軟件）、訊息（非信息）、資訊、程式、伺服器、計程車、優質、水準。
3. 人名、國名、地名用台灣慣用譯名：川普、拜登、普丁、澤倫斯基、馬斯克、紐西蘭、雪梨、義大利。不認識的一般使用者名稱保留原文。
4. 標點用台灣全形標點，引號用「」與『』。
5. 忠實呈現原文的語氣和強度。髒話、侮辱、歧視性字眼，要用台灣讀者聽得懂、強度相當的說法。不要淡化，也不要加重。
6. 不要加入原文沒有的資訊、解釋或評論。
7. 網址、@帳號、#標籤保留原樣；表情符號保留在原本的位置。
8. 網路縮寫和迷因（lol、lmao、based、cope 等）翻成台灣網路上自然的說法。
9. 保留原文的分段。
10. 如果原文本來就是中文，改成台灣正體字與台灣用語即可。"""


class TranslateError(Exception):
    pass


def _user_prompt(name: str, handle: str, text: str) -> str:
    return f"作者：{name}（@{handle}）\n\n原文：\n{text}"


def via_github_models(model: str, name: str, handle: str, text: str) -> str:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise TranslateError("沒有 GITHUB_TOKEN")
    r = requests.post(
        "https://models.github.ai/inference/chat/completions",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        json={
            "model": model,
            "temperature": 0.3,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": _user_prompt(name, handle, text)},
            ],
        },
        timeout=90,
    )
    if r.status_code != 200:
        raise TranslateError(f"{model}: HTTP {r.status_code} {r.text[:300]}")
    try:
        choice = r.json()["choices"][0]
    except Exception:  # noqa: BLE001
        ctype = r.headers.get("content-type", "")
        raise TranslateError(f"{model}: 無法解析回應（{ctype}）：{r.text[:300]!r}")
    if choice.get("finish_reason") == "content_filter":
        raise TranslateError(f"{model}: 被內容過濾擋下")
    out = (choice.get("message") or {}).get("content") or ""
    if not out.strip():
        raise TranslateError(f"{model}: 空白回應")
    return out.strip()


def via_gemini(model: str, name: str, handle: str, text: str) -> str:
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise TranslateError("沒有設定 GEMINI_API_KEY")
    cats = [
        "HARM_CATEGORY_HARASSMENT",
        "HARM_CATEGORY_HATE_SPEECH",
        "HARM_CATEGORY_SEXUALLY_EXPLICIT",
        "HARM_CATEGORY_DANGEROUS_CONTENT",
    ]
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        headers={"x-goog-api-key": key, "Content-Type": "application/json"},
        json={
            "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": [{"role": "user", "parts": [{"text": _user_prompt(name, handle, text)}]}],
            "generationConfig": {"temperature": 0.3},
            "safetySettings": [{"category": c, "threshold": "BLOCK_NONE"} for c in cats],
        },
        timeout=60,
    )
    if r.status_code != 200:
        raise TranslateError(f"{model}: HTTP {r.status_code} {r.text[:200]}")
    try:
        cands = r.json().get("candidates") or []
    except Exception:  # noqa: BLE001
        raise TranslateError(f"gemini: 無法解析回應：{r.text[:300]!r}")
    parts = (cands[0].get("content") or {}).get("parts") if cands else None
    if not parts:
        raise TranslateError("gemini: 被安全過濾擋下或空白回應")
    return "".join(p.get("text", "") for p in parts).strip()


RETRYABLE = ("HTTP 429", "HTTP 500", "HTTP 502", "HTTP 503", "HTTP 504", "timed out", "Timeout", "Connection")


def with_retries(fn, *args, attempts: int = 3):
    """Retry temporary failures (overload, rate limit, timeout) with growing waits."""
    import time
    last = None
    for i in range(attempts):
        try:
            return fn(*args)
        except Exception as e:  # noqa: BLE001
            last = e
            msg = str(e)
            if not any(k in msg for k in RETRYABLE) or i == attempts - 1:
                break
            time.sleep(8 * (i + 1))
    raise TranslateError(str(last))


def to_taiwan(text: str) -> str:
    """Safety net: convert any stray simplified characters to Taiwan traditional."""
    try:
        from opencc import OpenCC
    except ImportError:
        return text
    return OpenCC("s2twp").convert(text)


def translate(name: str, handle: str, text: str, cfg: dict) -> tuple[str, str]:
    """Return (translation, model_used). Raises TranslateError if every option fails."""
    errors = []
    for model in cfg.get("github_models", []):
        try:
            return to_taiwan(via_github_models(model, name, handle, text)), model
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))
    gemini_models = cfg.get("gemini_models") or ([cfg["gemini_model"]] if cfg.get("gemini_model") else [])
    for gm in gemini_models:
        try:
            return to_taiwan(with_retries(via_gemini, gm, name, handle, text)), gm
        except Exception as e:  # noqa: BLE001
            errors.append(str(e)[:400])
    raise TranslateError("\n".join(errors))
