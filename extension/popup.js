// Toolbar popup: sends the tweet open in the current tab.
const TWEET_RE = /^https?:\/\/(?:www\.|mobile\.)?(?:x|twitter)\.com\/[A-Za-z0-9_]{1,15}\/status\/\d+/i;
const $ = (id) => document.getElementById(id);

function show(text, ok) {
  const s = $("status");
  s.textContent = text;
  s.className = "status " + (ok ? "ok" : "err");
}

chrome.tabs.query({ active: true, currentWindow: true }, ([tab]) => {
  const url = tab && tab.url;
  if (!url || !TWEET_RE.test(url)) {
    $("url").textContent = "請先開啟一則推文（網址含 /status/），或在推文下方按「送」。";
    return;
  }
  $("url").textContent = url.replace(/^https:\/\//, "").split("?")[0];
  $("actions").hidden = false;
  $("caption").hidden = false;

  const send = (now) => {
    $("preview").disabled = $("now").disabled = $("caption").disabled = true;
    show("送出中…", true);
    chrome.runtime.sendMessage({ type: "send", url, now, caption: $("caption").value }, (res) => {
      if (res && res.ok) show(now ? `已送出 #${res.number}，產生圖片後直接發布。` : `已送出 #${res.number}，1–2 分鐘後到 GitHub 看預覽。`, true);
      else { show("沒送出：" + ((res && res.error) || "未知錯誤"), false); $("preview").disabled = $("now").disabled = $("caption").disabled = false; }
    });
  };
  $("preview").addEventListener("click", () => send(false));
  const nowBtn = $("now");
  nowBtn.addEventListener("click", () => {
    if (nowBtn.dataset.armed) return send(true);
    nowBtn.dataset.armed = "1";
    nowBtn.textContent = "再按一次確認";
    nowBtn.classList.add("danger");
  });
});

$("settings").addEventListener("click", (e) => { e.preventDefault(); chrome.runtime.openOptionsPage(); });
