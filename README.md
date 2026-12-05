# 自由世界 @freeworld.tw

把推文翻成台灣繁體中文圖卡，經你核准後自動發到 Instagram。全部用免費服務：GitHub Actions、GitHub Models、Instagram API。

## 運作流程

1. **送出**：在 iPhone 對推文按「分享」→「送到自由世界」捷徑 → 自動在這個 repo 開一個 issue。
2. **預覽**（約 1–2 分鐘）：抓推文 → 翻譯 → 產生 1080×1350 圖卡 → 在 issue 留言貼出預覽、原文、譯文。
3. **審核**：在 GitHub App 的 issue 底下留言：
   | 指令 | 作用 |
   |---|---|
   | `/approve` | 核准，排入下一個發文時段 |
   | `/now` | 核准並立刻發布 |
   | `/edit 新譯文` | 用你的譯文重做圖片（之後要再 `/approve`） |
   | `/retranslate` | 重新翻譯 |
   | `/reject` | 不發，關閉 |
   - **跳過預覽**：開 issue 時在連結旁邊加上 `/now`（立刻發）或 `/approve`（排入時段）。如果推文附圖片／影片、原文被截斷，或圖片產生失敗，會改成停在預覽等你確認。
4. **發布**：每 30 分鐘檢查佇列，在 `config.yml` 設定的時段（預設 08:00、12:00、18:00、21:00）各發一篇，兩篇至少隔 3 小時。說明欄只放原推文連結。發布後 issue 會附上 Instagram 連結並自動關閉。
5. **維護**：粉絲專頁權杖不會過期；每週的 token 更新工作會自動略過。

只有你本人開的 issue、你本人留的指令會被執行。別人在公開 repo 開 issue 或留言都會被忽略。

---

## 一次性設定

### 1. Instagram 帳號
1. 建立新帳號 **@freeworld.tw**，顯示名稱「自由世界 Free World」。
   - 用 **email** 註冊（不需要第二個手機號碼），最好用一個沒在別處用過的新 email。
   - 建議在電腦瀏覽器的 instagram.com 註冊，比較不會被要求連結你的個人帳號。
   - Instagram 問要不要加入**帳號管理中心**（Accounts Center）時選「**稍後再說**」，不要和個人 IG／Facebook 連結。
   - 不要同步聯絡人。這樣你的親友比較不會在「為你推薦」看到這個帳號（Meta 本身仍然知道是你）。
2. 設定 → 帳號類型與工具 → **切換為專業帳號** → 選「創作者」。
3. 帳號必須是**公開**的。
4. Meta 開發者帳號用你**現有的** Facebook 帳號即可，不需要新的 Meta 帳號。

### 2. GitHub repo
1. 在 GitHub 建立新的 **public** repo，名稱例如 `freeworld`。
2. 把這個資料夾的所有檔案上傳進去（包含 `.github` 資料夾）。
   - 網頁上傳：repo 頁面 → Add file → Upload files，把整個資料夾內容拖進去。macOS Finder 預設隱藏 `.github`，按 `Cmd + Shift + .` 顯示。
3. Settings → Actions → General → Workflow permissions 選 **Read and write permissions**，儲存。

### 3. Meta 開發者 App 與發文權杖（Facebook 粉絲專頁路線）
Meta 已停用新 App 的「Instagram 登入」權杖產生方式，所以改走粉絲專頁路線。權杖不會過期。
1. 用個人 Facebook 帳號註冊 [Meta for Developers](https://developers.facebook.com/)，建立 App（已完成：`freeworld-poster`），使用案例選「管理 Instagram 的訊息和內容」。
2. 建立商家資產管理組合（已完成：「自由世界」）。
3. 建立 Facebook 粉絲專頁（已完成：「自由世界 Free World」），在粉絲專頁設定 → 已連結的帳號 → **Instagram → 連結帳號**，登入 @freeworld.tw 並確認。
4. App 後台 → 使用案例 → 自訂 → **含有 Facebook 登入的 API 設定** → **Add required content permissions**（已完成）。
5. [圖形 API 測試工具](https://developers.facebook.com/tools/explorer/) 選 `freeworld-poster`，權限加入 `instagram_basic`、`instagram_content_publish`、`pages_show_list`、`pages_read_engagement`、`business_management` → **Generate Access Token**，在彈出視窗選「自由世界 Free World」粉絲專頁與 @freeworld.tw。
6. 把這個短期權杖貼到 [存取權杖偵錯工具](https://developers.facebook.com/tools/debug/accesstoken/) → **延長存取權杖**，得到長期用戶權杖。
7. 回到圖形 API 測試工具，把長期權杖貼進「存取權杖」欄，查詢
   `me/accounts?fields=name,access_token,instagram_business_account`
   - `access_token` 是**粉絲專頁權杖**（從長期用戶權杖取得，不會過期）→ 存成 secret `IG_ACCESS_TOKEN`
   - `instagram_business_account.id` → 存成 secret `IG_USER_ID`

> Meta 後台介面常改版，按鈕名稱可能和上面略有不同。

### 4. GitHub Secrets
repo → Settings → Secrets and variables → Actions → **New repository secret**：

| 名稱 | 內容 | 必要？ |
|---|---|---|
| `IG_ACCESS_TOKEN` | 第 3 步的粉絲專頁權杖 | 必要 |
| `IG_USER_ID` | 第 3 步的 Instagram 帳號 ID | 必要 |
| `GH_ADMIN_TOKEN` | 下面第 5 步的「token B」 | 選用（只有改用 graph.instagram.com 權杖時才需要） |
| `GEMINI_API_KEY` | [aistudio.google.com](https://aistudio.google.com/apikey) 免費 API key | 必要（翻譯用） |

### 5. 兩個 GitHub token
GitHub → 右上頭像 → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token。兩個都選 **Only select repositories → freeworld**：

- **token A（給 iPhone 捷徑）**：Repository permissions → **Issues：Read and write**。到期日設 1 年。
- **token B（`GH_ADMIN_TOKEN`）**：Repository permissions → **Secrets：Read and write**。到期日設 1 年。

到期前 GitHub 會寄信提醒，到時重新產生、更新捷徑與 secret 即可。

### 6. iPhone 捷徑「送到自由世界」
捷徑 App → 新增捷徑：

1. 點上方捷徑名稱 → 改名「送到自由世界」→ 開啟 **在分享表單中顯示**；接收類型只勾 **URL** 和 **文字**。
2. 加入動作 **從輸入取得 URL**（Get URLs from Input）。
3. 加入動作 **取得 URL 內容**（Get Contents of URL）：
   - URL：`https://api.github.com/repos/你的GitHub帳號/freeworld/issues`
   - 方法：**POST**
   - 標頭（Headers）新增兩個：
     - `Authorization` → `Bearer token A 的內容`
     - `Accept` → `application/vnd.github+json`
   - 請求本文（Request Body）：**JSON**，新增兩個文字欄位：
     - `title` → `推文`
     - `body` → 選擇變數「URL」（第 2 步的結果）
4. 加入動作 **顯示通知** → 內容「已送出，稍後到 GitHub 審核」。

測試：在 X App 對任一推文按分享 → 分享連結 → 送到自由世界。1–2 分鐘後 GitHub App 會收到 issue 留言通知。

### 7. 測試發文
1. 送一則推文、等預覽、留言 `/now`。
2. 確認 Instagram 有出現貼文。成功後就可以用 `/approve` 走正常排程。
3. 到 Actions 分頁 → 「更新 Instagram token」→ Run workflow，確認 token 更新成功。

---

## 調整
- **發文時段、間隔、翻譯模型**：改 `config.yml`。
- **圖卡樣式、警語文字、浮水印**：改 `templates/post.html`。
- **翻譯規則**：改 `scripts/translate.py` 開頭的 `SYSTEM_PROMPT`。

## 已知限制
- 推文附的圖片、影片不會出現在圖卡上；預覽留言會提醒。純圖片推文抓不到文字，會直接關閉。
- 被鎖帳號、已刪除的推文抓不到。
- GitHub Models 可能因內容過濾拒絕翻譯特別激烈的仇恨言論。這時會改用 Gemini（如果有設定），再不行就請你用 `/edit` 手動翻。
- GitHub 排程可能延遲 5–30 分鐘。
- 這是公開 repo：別人看得到你的待發佇列和所有圖卡。
