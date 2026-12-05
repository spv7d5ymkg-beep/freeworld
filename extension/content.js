// Adds a small 送 button to each tweet's action bar on x.com.
// Clicking opens a confirm panel (protects against mis-taps): 先預覽 / 直接發 / 取消.
(() => {
  const MARK = "data-fw-added";

  function tweetUrl(article) {
    // The timestamp link always points at the tweet itself.
    const time = article.querySelector("a[href*='/status/'] time");
    const a = time ? time.closest("a") : null;
    return a ? new URL(a.getAttribute("href"), location.origin).href.split("?")[0] : null;
  }

  function toast(text, ok) {
    const t = document.createElement("div");
    t.className = "fw-toast " + (ok ? "fw-ok" : "fw-err");
    t.textContent = text;
    document.body.appendChild(t);
    setTimeout(() => t.remove(), ok ? 3500 : 7000);
  }

  function closePanels() {
    document.querySelectorAll(".fw-panel").forEach((p) => p.remove());
  }

  function openPanel(button, url) {
    closePanels();
    const panel = document.createElement("div");
    panel.className = "fw-panel";
    panel.innerHTML = `
      <div class="fw-title">送到自由世界</div>
      <div class="fw-url"></div>
      <div class="fw-row">
        <button class="fw-btn fw-preview">先預覽</button>
        <button class="fw-btn fw-now">直接發</button>
      </div>
      <button class="fw-btn fw-cancel">取消</button>`;
    panel.querySelector(".fw-url").textContent = url.replace("https://", "");
    document.body.appendChild(panel);
    const r = button.getBoundingClientRect();
    panel.style.top = `${window.scrollY + r.bottom + 6}px`;
    panel.style.left = `${Math.max(8, window.scrollX + r.right - panel.offsetWidth)}px`;

    const send = (now) => {
      panel.querySelectorAll("button").forEach((b) => (b.disabled = true));
      panel.querySelector(".fw-title").textContent = "送出中…";
      chrome.runtime.sendMessage({ type: "send", url, now }, (res) => {
        closePanels();
        if (res && res.ok) {
          button.classList.add("fw-sent");
          toast(now ? `已送出 #${res.number}，產生圖片後會直接發布` : `已送出 #${res.number}，1–2 分鐘後到 GitHub 看預覽`, true);
        } else {
          toast("沒送出：" + ((res && res.error) || "未知錯誤"), false);
        }
      });
    };
    panel.querySelector(".fw-preview").addEventListener("click", () => send(false));
    // "直接發" needs a second click so a stray tap can't publish.
    const nowBtn = panel.querySelector(".fw-now");
    nowBtn.addEventListener("click", () => {
      if (nowBtn.dataset.armed) return send(true);
      nowBtn.dataset.armed = "1";
      nowBtn.textContent = "再按一次確認";
      nowBtn.classList.add("fw-armed");
    });
    panel.querySelector(".fw-cancel").addEventListener("click", closePanels);
  }

  function addButton(article) {
    if (article.hasAttribute(MARK)) return;
    const bar = article.querySelector("[role='group']");
    const url = tweetUrl(article);
    if (!bar || !url) return;
    article.setAttribute(MARK, "1");
    const b = document.createElement("button");
    b.className = "fw-send";
    b.type = "button";
    b.title = "送到自由世界";
    b.textContent = "送";
    b.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      openPanel(b, tweetUrl(article) || url);
    });
    bar.appendChild(b);
  }

  function scan() {
    document.querySelectorAll("article[data-testid='tweet']").forEach(addButton);
  }

  new MutationObserver(scan).observe(document.body, { childList: true, subtree: true });
  scan();

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".fw-panel") && !e.target.closest(".fw-send")) closePanels();
  });
  document.addEventListener("keydown", (e) => e.key === "Escape" && closePanels());

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg && msg.type === "toast") {
      const res = msg.res || {};
      toast(res.ok ? `已送出 #${res.number}` : "沒送出：" + (res.error || "未知錯誤"), !!res.ok);
    }
  });
})();
