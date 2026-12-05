const $ = (id) => document.getElementById(id);
const DEFAULT_REPO = "spv7d5ymkg-beep/freeworld";

function show(text, ok) {
  $("status").textContent = text;
  $("status").className = "status " + (ok ? "ok" : "err");
}

chrome.storage.local.get(["token", "repo"], ({ token, repo }) => {
  $("token").value = token || "";
  $("repo").value = repo || DEFAULT_REPO;
});

$("save").addEventListener("click", async () => {
  const token = $("token").value.trim();
  const repo = $("repo").value.trim() || DEFAULT_REPO;
  if (!/^(github_pat_|ghp_)/.test(token)) return show("token 格式不對，應該以 github_pat_ 開頭。", false);
  if (!/^[\w.-]+\/[\w.-]+$/.test(repo)) return show("repo 格式應為 owner/repo。", false);
  await chrome.storage.local.set({ token, repo });
  show("已儲存。", true);
});

// Checks the token can see the repo without creating anything.
$("test").addEventListener("click", async () => {
  const { token, repo } = await chrome.storage.local.get(["token", "repo"]);
  if (!token) return show("請先儲存 token。", false);
  try {
    const r = await fetch(`https://api.github.com/repos/${repo || DEFAULT_REPO}`, {
      headers: { Authorization: `Bearer ${token}`, Accept: "application/vnd.github+json" },
    });
    if (!r.ok) return show(`失敗：GitHub ${r.status}${r.status === 401 ? "（token 無效）" : ""}`, false);
    const j = await r.json();
    const canIssue = j.permissions ? j.permissions.push || j.permissions.triage || j.permissions.admin : null;
    show(`連線成功：${j.full_name}${canIssue === false ? "（注意：可能沒有開 issue 的權限）" : ""}`, true);
  } catch (e) {
    show("連不到 GitHub：" + e.message, false);
  }
});
