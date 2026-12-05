"""Render a translated tweet into a 1080x1350 JPEG for Instagram."""
import html
import io
import os
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "post.html"


class TextTooLong(Exception):
    pass


def render(name: str, handle: str, text: str, date: str, out_path: str) -> str:
    page_html = (
        TEMPLATE.read_text(encoding="utf-8")
        .replace("{{NAME}}", html.escape(name or handle))
        .replace("{{HANDLE}}", html.escape(handle))
        .replace("{{TEXT}}", html.escape(text.strip()))
        .replace("{{DATE}}", html.escape(date or ""))
    )
    launch_args = {}
    if os.environ.get("CHROME_PATH"):
        launch_args["executable_path"] = os.environ["CHROME_PATH"]
    with sync_playwright() as p:
        browser = p.chromium.launch(**launch_args)
        page = browser.new_page(viewport={"width": 1080, "height": 1350})
        page.set_content(page_html, wait_until="load")
        page.wait_for_timeout(300)
        fitted = page.evaluate("document.body.dataset.fitted")
        png = page.screenshot(full_page=False)
        browser.close()
    if fitted != "yes":
        raise TextTooLong("譯文太長，最小字級也放不下。請用 /edit 縮短譯文。")
    # Instagram requires JPEG.
    Image.open(io.BytesIO(png)).convert("RGB").save(out_path, "JPEG", quality=92)
    return out_path


if __name__ == "__main__":
    import sys
    render(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])
