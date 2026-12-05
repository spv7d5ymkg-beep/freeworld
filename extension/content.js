// Adds "送到自由世界" to X's share menu on every tweet.
// Picking it opens a confirm panel (protects against mis-taps): 先預覽 / 直接發 / 取消.
(() => {
  const SHARE_LABEL = /share|分享|共有|공유/i;
  let lastShare = null; // { article, button, at }

  function tweetUrl(article) {
    // The timestamp link always points at the tweet itself.
    const time = article && article.querySelector("a[href*='/status/'] time");
    const a = time ? time.closest("a") : null;
    if (a) return new URL(a.getAttribute("href"), location.origin).href.split("?")[0];
    // On a tweet's own page the main tweet may have no timestamp link.
    const m = location.href.match(/^https:\/\/[^/]+\/[A-Za-z0-9_]{1,15}\/status\/\d+/);
    return m ? m[0] : null;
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

  function openPanel(anchorRect, url) {
    closePanels();
    const panel = document.createElement("div");
    panel.className = "fw-panel";
    panel.innerHTML = `
      <div class="fw-title">送到自由世界</div>
      <div class="fw-url"></div>
      <textarea class="fw-caption" rows="3" maxlength="2100" placeholder="說明欄（選填）"></textarea>
      <div class="fw-row">
        <button class="fw-btn fw-preview">先預覽</button>
        <button class="fw-btn fw-now">直接發</button>
      </div>
      <button class="fw-btn fw-cancel">取消</button>`;
    panel.querySelector(".fw-url").textContent = url.replace("https://", "");
    const captionBox = panel.querySelector(".fw-caption");
    // Keep X's keyboard shortcuts (j/k/l/n…) from firing while typing; Escape still closes the panel.
    for (const type of ["keydown", "keyup", "keypress"]) {
      captionBox.addEventListener(type, (e) => e.key !== "Escape" && e.stopPropagation());
    }
    document.body.appendChild(panel);
    const top = window.scrollY + anchorRect.bottom + 6;
    const left = window.scrollX + anchorRect.right - panel.offsetWidth;
    panel.style.top = `${top}px`;
    panel.style.left = `${Math.max(8, Math.min(left, window.scrollX + innerWidth - panel.offsetWidth - 8))}px`;

    const send = (now) => {
      panel.querySelectorAll("button, textarea").forEach((b) => (b.disabled = true));
      panel.querySelector(".fw-title").textContent = "送出中…";
      chrome.runtime.sendMessage({ type: "send", url, now, caption: captionBox.value }, (res) => {
        closePanels();
        if (res && res.ok) {
          toast(now ? `已送出 #${res.number}，產生圖片後會直接發布` : `已送出 #${res.number}，1–2 分鐘後到 GitHub 看預覽`, true);
        } else {
          toast("沒送出：" + ((res && res.error) || "未知錯誤"), false);
        }
      });
    };
    panel.querySelector(".fw-preview").addEventListener("click", () => send(false));
    // "直接發" needs a second click so a stray click can't publish.
    const nowBtn = panel.querySelector(".fw-now");
    nowBtn.addEventListener("click", () => {
      if (nowBtn.dataset.armed) return send(true);
      nowBtn.dataset.armed = "1";
      nowBtn.textContent = "再按一次確認";
      nowBtn.classList.add("fw-armed");
    });
    panel.querySelector(".fw-cancel").addEventListener("click", closePanels);
  }

  function closeMenu() {
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", keyCode: 27, bubbles: true }));
    const layer = document.querySelector("#layers [role='menu']");
    if (layer) {
      // Fallback: click X's transparent backdrop behind the menu.
      const backdrop = layer.closest("#layers > div")?.querySelector("[data-testid='mask'], div[aria-hidden='true']");
      if (backdrop) backdrop.click();
    }
  }

  // Remember which tweet's share button was pressed.
  document.addEventListener(
    "click",
    (e) => {
      const btn = e.target.closest("button, [role='button']");
      if (!btn) return;
      const label = btn.getAttribute("aria-label") || btn.getAttribute("data-testid") || "";
      if (!SHARE_LABEL.test(label)) return;
      const article = btn.closest("article");
      if (article) lastShare = { article, button: btn, at: Date.now() };
    },
    true
  );

  function buildItem(menu) {
    const template = menu.querySelector("[role='menuitem']");
    let item;
    if (template) {
      item = template.cloneNode(true); // keeps X's styling, drops X's click handlers
      item.removeAttribute("href");
      item.removeAttribute("data-testid");
      const svg = item.querySelector("svg");
      if (svg) {
        const badge = document.createElement("span");
        badge.className = "fw-menu-badge";
        badge.textContent = "送";
        svg.replaceWith(badge);
      }
      const spans = [...item.querySelectorAll("span")].filter((s) => s.children.length === 0 && s.textContent.trim() && !s.classList.contains("fw-menu-badge"));
      if (spans.length) {
        spans[0].textContent = "送到自由世界";
        spans.slice(1).forEach((s) => (s.textContent = ""));
      } else {
        item.textContent = "送到自由世界";
      }
    } else {
      item = document.createElement("div");
      item.setAttribute("role", "menuitem");
      item.className = "fw-menu-fallback";
      item.textContent = "送到自由世界";
    }
    item.classList.add("fw-menu-item");
    item.setAttribute("tabindex", "0");
    return item;
  }

  function injectIntoMenu(menu) {
    if (menu.querySelector(".fw-menu-item")) return;
    if (!lastShare || Date.now() - lastShare.at > 3000) return; // only menus opened from a share button
    const { article, button } = lastShare;
    const url = tweetUrl(article);
    if (!url) return;
    const item = buildItem(menu);
    const activate = (e) => {
      e.preventDefault();
      e.stopPropagation();
      const rect = button.getBoundingClientRect();
      closeMenu();
      openPanel(rect, url);
    };
    item.addEventListener("click", activate, true);
    item.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && activate(e));
    const first = menu.querySelector("[role='menuitem']");
    if (first && first.parentElement) first.parentElement.insertBefore(item, first);
    else menu.prepend(item);
  }

  new MutationObserver(() => {
    document.querySelectorAll("[role='menu']").forEach(injectIntoMenu);
  }).observe(document.body, { childList: true, subtree: true });

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".fw-panel") && !e.target.closest(".fw-menu-item")) closePanels();
  });
  document.addEventListener("keydown", (e) => e.key === "Escape" && closePanels());

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg && msg.type === "toast") {
      const res = msg.res || {};
      toast(res.ok ? `已送出 #${res.number}` : "沒送出：" + (res.error || "未知錯誤"), !!res.ok);
    }
  });
})();
