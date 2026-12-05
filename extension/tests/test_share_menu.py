import json, tempfile
from playwright.sync_api import sync_playwright
import os, sys
EXT=os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CHROME=os.environ.get("CHROME_PATH")
FAKE_X = """<html><body style="background:#000;color:#fff;font-family:sans-serif">
<div id="react-root">
<article data-testid="tweet" style="padding:20px">
  <div>Some tweet text</div>
  <a href="/kyliejanekremer/status/2128864672518475859"><time>Dec 4</time></a>
  <div role="group" style="display:flex;gap:20px">
    <button aria-label="Reply">reply</button><button aria-label="Like">like</button>
    <div><button aria-label="Share post" id="share">share</button></div>
  </div>
</article></div>
<div id="layers"></div>
<script>
document.getElementById('share').addEventListener('click', () => {
  document.getElementById('layers').innerHTML = `
   <div><div data-testid="mask" style="position:fixed;inset:0"></div>
    <div role="menu" style="position:absolute;top:90px;left:200px;background:#000;border:1px solid #333;border-radius:12px;box-shadow:0 0 12px #fff3">
     <div><div role="menuitem" style="display:flex;gap:12px;padding:12px 16px;font-weight:700"><svg width="19" height="19"><circle cx="9" cy="9" r="8" fill="#fff"/></svg><div><span>Copy link</span></div></div>
     <div role="menuitem" style="display:flex;gap:12px;padding:12px 16px;font-weight:700"><svg width="19" height="19"><rect width="18" height="18" fill="#fff"/></svg><div><span>Share post via …</span></div></div></div>
    </div></div>`;
});
document.addEventListener('keydown', e => { if (e.key === 'Escape') document.getElementById('layers').innerHTML = ''; });
</script></body></html>"""
created=[]
with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(tempfile.mkdtemp(), **({"executable_path": CHROME} if CHROME else {}),
        headless=True, args=["--headless=new", f"--disable-extensions-except={EXT}", f"--load-extension={EXT}"])
    def gh(route):
        created.append(json.loads(route.request.post_data))
        route.fulfill(status=201, content_type="application/json", body=json.dumps({"number": 43, "html_url": "u"}))
    ctx.route("https://api.github.com/**", gh)
    ctx.route("https://x.com/**", lambda r: r.fulfill(status=200, content_type="text/html", body=FAKE_X))
    sw = ctx.service_workers[0] if ctx.service_workers else ctx.wait_for_event("serviceworker")
    ext_id = sw.url.split("/")[2]
    op = ctx.new_page(); op.goto(f"chrome-extension://{ext_id}/options.html"); op.fill("#token","github_pat_TEST"); op.click("#save")
    pg = ctx.new_page(); pg.goto("https://x.com/kyliejanekremer/status/2128864672518475859")
    print("old button gone:", pg.locator(".fw-send").count() == 0)
    pg.click("#share"); pg.wait_for_selector(".fw-menu-item", timeout=5000)
    print("menu items:", [t.strip() for t in pg.locator("[role=menuitem]").all_inner_texts()])
    pg.screenshot(path="/tmp/menu.png")
    pg.click(".fw-menu-item"); pg.wait_for_selector(".fw-panel")
    print("menu closed:", pg.locator("[role=menu]").count() == 0, "| panel url:", pg.inner_text(".fw-url"))
    pg.screenshot(path="/tmp/menu_panel.png")
    pg.click(".fw-preview"); pg.wait_for_selector(".fw-toast", timeout=8000)
    print("toast:", pg.inner_text(".fw-toast")); print("payload:", created)
    assert created[-1]["body"] == "https://x.com/kyliejanekremer/status/2128864672518475859", created[-1]
    # caption typed in the panel goes into the issue after a /caption line
    pg.evaluate("document.querySelectorAll('.fw-toast').forEach(t => t.remove())")
    pg.click("#share"); pg.wait_for_selector(".fw-menu-item", timeout=5000)
    pg.click(".fw-menu-item"); pg.wait_for_selector(".fw-caption")
    pg.fill(".fw-caption", "第一行 /now\n#自由世界")
    pg.click(".fw-preview"); pg.wait_for_selector(".fw-toast", timeout=8000)
    print("caption payload:", created[-1])
    assert created[-1]["body"] == "https://x.com/kyliejanekremer/status/2128864672518475859\n\n/caption\n第一行 /now\n#自由世界", created[-1]
    assert created[-1]["title"] == "推文", created[-1]
    # a menu NOT opened from share (e.g. "More" menu) must not get the item
    pg.evaluate("document.getElementById('layers').innerHTML='<div role=menu><div role=menuitem><span>Mute</span></div></div>'")
    pg.wait_for_timeout(3500)
    pg.evaluate("document.getElementById('layers').innerHTML=''; setTimeout(()=>document.getElementById('layers').innerHTML='<div role=menu><div role=menuitem><span>Mute</span></div></div>',10)")
    pg.wait_for_timeout(500)
    print("not added to other menus:", pg.locator(".fw-menu-item").count() == 0)
    ctx.close()
