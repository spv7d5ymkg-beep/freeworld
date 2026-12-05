# 自由世界 @freeworld.tw

Translates X/Twitter posts into Traditional Chinese (Taiwan) image cards and publishes them to the Instagram account @freeworld.tw. The owner reviews each post before it goes out (unless they choose 直接發 / `/now`).

The owner reads Traditional Chinese (Taiwan) and English. All user-facing text (UI labels, issue comments, toasts) is Traditional Chinese with Taiwan vocabulary (影片 not 視頻, 網路 not 網絡).

## How the pieces fit

```
X tweet ──► GitHub issue (body = tweet URL, optional "/now" or "/approve")
              │  created by: iPhone Shortcut (opens issues/new), Chrome extension (API), or by hand
              ▼
   .github/workflows/prepare.yml  → scripts/pipeline.py prepare <n>
              fetch tweet (scripts/tweet.py) → translate (scripts/translate.py) → render (scripts/render.py)
              → commit images/<n>.jpg + posts/<n>.json → comment preview on the issue
              │
   .github/workflows/command.yml  → owner comments /approve /now /edit /caption /retranslate /reject /retry
   .github/workflows/publish.yml  → cron every 30 min, posts next approved item in config.yml slots
   .github/workflows/check.yml    → manual, read-only Instagram connection check
```

- Only issues/comments by the repo owner are processed (workflow `if:` guards). Keep it that way: the repo is public.
- Tweet text: X oEmbed first; long posts are truncated there, so `tweet.fetch` falls back to fxtwitter / vxtwitter and keeps the longest text.
- Translation: Gemini (`GEMINI_API_KEY`), with retries and a fallback model (`config.yml: gemini_models`). GitHub Models is disabled because it returned plain `OK` for every request (Dec 2026).
- Publishing: Instagram Graph API on `graph.facebook.com` with a non-expiring Facebook Page token (`IG_ACCESS_TOKEN`) and the IG account id (`IG_USER_ID`). The token-refresh workflow is a no-op on this host.
- Images: 1080×1350 JPEG, old-Twitter "Dim" style, translation only, warning line 「⚠️ 本圖為中文翻譯，非原文。原文連結請見說明欄。」, watermark 自由世界 @freeworld.tw. Template: `templates/post.html`.

## Secrets (repo → Settings → Secrets → Actions)
`IG_ACCESS_TOKEN`, `IG_USER_ID`, `GEMINI_API_KEY`, `GH_ADMIN_TOKEN` (unused while on the Page token). Never print, log or commit any of them.

## Chrome extension (`extension/`)

Manifest V3. Adds 「送到自由世界」 as the first item of X's share menu on each tweet. Picking it opens a confirm panel: 先預覽 / 直接發 / 取消. It creates a GitHub issue via the REST API using a fine-grained token (Issues: read & write on this repo only) that the user pastes into the options page; it is stored in `chrome.storage.local`.

- `content.js` – remembers which tweet's share button was clicked (capture-phase click listener matching `aria-label` /share|分享/), watches for `[role=menu]`, clones X's first `menuitem` for styling and prepends ours. Only injects into a menu opened within 3 s of a share click.
- `background.js` – `sendTweet(url, now, caption)` → `POST /repos/{repo}/issues` (caption goes after a `/caption` line in the body); also a right-click menu on tweet links (always preview).
- `popup.*` – toolbar popup for the tweet in the current tab.
- `options.*` – token + repo settings, with a read-only "測試連線".

### Rules for extension changes
- **Mis-tap protection is a hard requirement.** Anything that publishes (直接發 / `/now`) must need a deliberate second action. Never add a one-click publish path.
- Keep the UI minimal: no extra buttons on the tweet action bar; the owner considers cluttered screens a failure.
- X changes its DOM often. Prefer `aria-label`, `role` and `data-testid` selectors over class names, and fail quietly (no item) rather than breaking X's page.
- Never send the token anywhere except `https://api.github.com`.
- Bump `manifest.json` `version` on every change the owner should reload.
- Auto-reload (same as the owner's Doomn't extension): after changing extension files, run `date +%s > extension/dev/.stamp`. Open x.com tabs notice within a second, the extension reloads itself and the tab refreshes. `dev/.stamp` is gitignored, so copies from GitHub never auto-reload. This only works when Chrome loads the unpacked extension from this repo's `extension/` folder.

### Testing the extension
`extension/tests/test_share_menu.py` loads the unpacked extension in headless Chrome against a fake x.com page whose share menu mirrors X's markup, and a fake GitHub API (no real issues are created):

```bash
pip install playwright && python -m playwright install chromium   # once
python extension/tests/test_share_menu.py                          # or CHROME_PATH=/path/to/chrome ...
```

The fake page can't prove the real x.com DOM still matches. After changes to `content.js`, ask the owner to reload the extension at `chrome://extensions` and try the share menu on a real tweet.

## Pipeline tests
There is no test suite for `scripts/`; changes have been verified with small mocked runs (patch `gh`, `tw.fetch`, `tr.translate`, `instagram_publish`). Real runs happen on GitHub Actions; issue comments show any error, and `/retry` reruns a whole issue.

## Git
Workflows commit to `main` (`posts/`, `images/`, `state.json`). Always `git pull --rebase` before pushing.
