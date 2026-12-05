// 開發用自動重載的分頁端，說明見 dev/worker.js。
// 每秒問 service worker 一次 stamp 有沒有變；變了（或擴充功能已經被重載、這支腳本成了孤兒）就重新整理頁面，
// 讓新版的 content script 載入。正式版（沒有 dev/.stamp）第一次就收到 dev:false，之後不再詢問。
// 目前載入的版本寫在 <html data-freeworld-build>，測試時可以用它確認新版已經生效。
(function () {
  const POLL_MS = 1000;
  let timer = 0;
  let reloading = false;

  function reloadPage() {
    if (reloading) return;
    reloading = true;
    clearInterval(timer);
    // 等舊的擴充功能卸下、新的裝好再重新整理，否則新頁面會沒有 content script
    const wait = setInterval(() => {
      if (chrome.runtime?.id) return;
      clearInterval(wait);
      setTimeout(() => location.reload(), 300);
    }, 100);
  }

  async function poll() {
    if (!chrome.runtime?.id) return reloadPage();
    let res;
    try {
      res = await chrome.runtime.sendMessage("freeworld-dev-check");
    } catch {
      // Extension context invalidated：擴充功能被重載了。其他錯誤（service worker 還沒醒）下一秒再試
      if (!chrome.runtime?.id) reloadPage();
      return;
    }
    if (!res || !res.dev) return clearInterval(timer);
    if (res.reload) return reloadPage();
    document.documentElement.dataset.freeworldBuild = res.build;
  }

  poll();
  timer = setInterval(poll, POLL_MS);
})();
