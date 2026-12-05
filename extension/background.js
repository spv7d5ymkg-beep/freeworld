// Dev auto-reload (only active when extension/dev/.stamp exists; see dev/worker.js).
importScripts("dev/worker.js");

// Creates a GitHub issue in the freeworld repo; the repo's Actions take it from there.
const DEFAULTS = { repo: "spv7d5ymkg-beep/freeworld", token: "" };
const TWEET_RE = /^https?:\/\/(?:www\.|mobile\.)?(?:x|twitter)\.com\/([A-Za-z0-9_]{1,15})\/status\/(\d+)/i;

async function settings() {
  return { ...DEFAULTS, ...(await chrome.storage.local.get(["repo", "token"])) };
}

function canonical(url) {
  const m = TWEET_RE.exec(url || "");
  return m ? `https://x.com/${m[1]}/status/${m[2]}` : null;
}

// Instagram allows 2,200 characters; the pipeline appends "原文：<tweet link>" (~60).
const CAPTION_MAX = 2100;

function issueBody(tweet, now, caption) {
  let body = now ? `${tweet} /now` : tweet;
  // Everything after the /caption line is the caption (the pipeline never reads commands from it).
  if (caption) body += `\n\n/caption\n${caption}`;
  return body;
}

async function sendTweet(url, now, caption) {
  const tweet = canonical(url);
  if (!tweet) return { ok: false, error: "這不是推文連結（需要 /status/ 網址）" };
  caption = (caption || "").trim();
  if (caption.length > CAPTION_MAX) return { ok: false, error: `說明欄太長（${caption.length} 字，上限 ${CAPTION_MAX}）` };
  const { repo, token } = await settings();
  if (!token) {
    chrome.runtime.openOptionsPage();
    return { ok: false, error: "還沒設定 GitHub token，已開啟設定頁。" };
  }
  try {
    const r = await fetch(`https://api.github.com/repos/${repo}/issues`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ title: now ? "推文 /now" : "推文", body: issueBody(tweet, now, caption) }),
    });
    if (!r.ok) {
      const text = await r.text();
      const hint = r.status === 401 ? "token 無效或過期" : r.status === 403 || r.status === 404 ? "token 沒有這個 repo 的 Issues 權限" : "";
      return { ok: false, error: `GitHub ${r.status}${hint ? "：" + hint : ""}`, detail: text.slice(0, 200) };
    }
    const issue = await r.json();
    return { ok: true, number: issue.number, url: issue.html_url };
  } catch (e) {
    return { ok: false, error: "連不到 GitHub：" + e.message };
  }
}

chrome.runtime.onMessage.addListener((msg, _sender, reply) => {
  if (msg && msg.type === "send") {
    sendTweet(msg.url, !!msg.now, msg.caption).then(reply);
    return true; // async reply
  }
});

// Right-click on any tweet link → send (always preview first; context menus have no confirm step).
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "fw-send-link",
    title: "送到自由世界（先預覽）",
    contexts: ["link"],
    targetUrlPatterns: ["https://x.com/*/status/*", "https://twitter.com/*/status/*"],
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== "fw-send-link") return;
  const res = await sendTweet(info.linkUrl, false);
  if (tab && tab.id) chrome.tabs.sendMessage(tab.id, { type: "toast", res }).catch(() => {});
});
