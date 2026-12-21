# YouTube 留言區 AI 語意淨化器 & BlockTube 名單生成器

本專題透過 **YouTube Data API v3** 擷取影片全部公開留言（含完整樓中樓回覆），結合 **Beautiful Soup** 動態防詐詞庫爬蟲與 **Google Gemini AI** 跨繁簡語意審查，並搭配 **Regex 規則雙軌補強**與 **Streamlit 互動式人工覆核介面**，最終匯出相容於瀏覽器擴充功能 **BlockTube** 的黑名單（支援 `@username`、`Channel ID` 與 `.json` 設定檔）。

---

## 目錄

1. [主要功能](#主要功能)
2. [專案檔案結構](#專案檔案結構)
3. [快速開始（四步驟上手）](#快速開始四步驟上手)
   - [步驟 1：確認／安裝 Python，並安裝所需套件](#步驟-1確認安裝-python並安裝所需套件)
   - [步驟 2：申請並設定 API 金鑰](#步驟-2申請並設定-api-金鑰)
   - [步驟 3：啟動程式](#步驟-3啟動程式)
   - [步驟 4：安裝 BlockTube 並驗證清除結果](#步驟-4安裝-blocktube-並驗證清除結果)
4. [常見報錯與排解](#常見報錯與排解)

---

## 主要功能

- **完整留言擷取**：透過 YouTube Data API v3 抓取主留言與完整樓中樓回覆。
- **動態防詐詞庫**：以 Beautiful Soup 爬取維基百科五個防詐相關條目（《網路詐騙》、《電信詐騙》、《殺豬盤》、《網路釣魚》、《龐氏騙局》），純記憶體載入不產生額外暫存檔。
- **AI 語意審查與自動容錯**：
  - 動態查詢 API Key 支援的高速 Flash 模型清單（`get_available_gemini_models()`），遇 HTTP 429 或逾時自動切換備援模型。
  - 若未提供 Gemini API Key 或所有模型皆失敗，自動降級為原生 Regex 關鍵字過濾模式。
- **分批審查與雙軌補強（網頁版）**：
  - `app.py` 透過 `analyze_in_batches()` 突破單次 120 則上限，支援大批量留言分批審查。
  - 針對使用者自訂關鍵詞額外執行 Regex 規則補抓，避免 AI 漏判。
- **人工覆核與視覺化匯出**：
  - 提供 `st.data_editor` 可編輯表格，讓使用者勾選／取消「確認封鎖」。
  - 提供正常 vs. 違規留言數與命中概念分布圖表。
  - 支援匯出 `@username` 純文字檔、`Channel ID` 純文字檔（防改名規避）及 BlockTube `.json` 設定檔。

---

## 專案檔案結構

```text
.
├── app.py             # Streamlit 互動式網頁前端（快取、分批審查、人工覆核、圖表與匯出）
├── f.py               # 後端核心引擎（爬蟲、YouTube/Gemini API、容錯降級、CLI 介面）
├── requirements.txt   # 套件需求清單
├── .env.example       # 環境變數範本（不含真實金鑰）
└── README.md          # 本說明文件
```

---

## 快速開始（四步驟上手）

### 步驟 1：確認／安裝 Python，並安裝所需套件

#### 1. 檢查電腦是否已安裝 Python
先照下方「3. 在專案資料夾內開啟『終端機』」的方法打開視窗，輸入以下指令並按 **Enter**：

```bash
python --version
```

- **如果有顯示版本號**（例如 `Python 3.11.x`，建議 **3.10 以上**）：代表已經裝好了，直接跳到「4. 安裝所需套件」。
- **如果出現「找不到」或自動跳出 Microsoft Store**：代表尚未安裝，請接著看下面的安裝教學。

#### 2. 尚未安裝？請先下載安裝 Python
- **Windows**：
  1. 前往 [Python 官方下載頁](https://www.python.org/downloads/) 點選黃色按鈕下載最新版安裝檔。
  2. 點開安裝檔後，**⚠️ 最重要的一步：務必勾選視窗最下方的 `Add python.exe to PATH`**，再點 **「Install Now」**。
  3. 安裝完成後，**關掉原本的終端機再重新打開**，重新輸入 `python --version` 確認有顯示版本號即可。
- **macOS**：
  1. 前往 [Python 官方下載頁](https://www.python.org/downloads/) 下載 macOS 安裝檔並照畫面完成安裝。
  2. macOS 終端機通常使用 `python3` 指令（可輸入 `python3 --version` 確認）；若使用 `python3`，後續指令中的 `python` 也請一併改為 `python3`。

#### 3. 在專案資料夾內開啟「終端機」
請先把壓縮檔解壓縮到好找的位置（例如桌面），接著選擇**任一種**方式開啟終端機：

- **Windows（最直觀）**：打開解壓縮後的資料夾 → 在**空白處按滑鼠右鍵** → 點選 **「在終端機中開啟」**（Open in Terminal）。
- **Windows（通用方法）**：打開資料夾後，滑鼠點一下最上方顯示路徑的長條（例如 `本機 > 桌面 > final project`）→ 直接打字輸入 `powershell` → 按 **Enter**。
- **VS Code 使用者**：點選左上角「檔案 → 開啟資料夾」選取本專案 → 再點上方選單「終端機（Terminal）→ 新增終端機（New Terminal）」。
- **macOS**：在資料夾上按右鍵 → 「服務」→「新增位於資料夾位置的終端機標籤頁」。

#### 4. 安裝所需套件
在終端機複製貼上以下指令並按 **Enter**：

```bash
python -m pip install -r requirements.txt
```


---

### 步驟 2：申請並設定 API 金鑰

> **重要提醒**：為遵守繳交規範，本提交版本**不包含任何真實 API Key**，所有範例皆以佔位符（`YOUR_API_KEY_HERE`）取代。

#### A. 取得金鑰
1. **YouTube Data API v3 Key（必填）**
   - 前往 [Google Cloud Console](https://console.cloud.google.com/) 並建立新專案。
   - 前往「API 和服務 → 程式庫」，搜尋並啟用 **YouTube Data API v3**。
   - 前往「憑證 → 建立憑證 → API 金鑰」，複製產生的金鑰。
2. **Gemini API Key（選填）**
   - 前往 [Google AI Studio](https://aistudio.google.com/) 登入 Google 帳號。
   - 點選「Get API key → Create API key」，複製產生的金鑰。
   - *若不填寫，系統會自動降級為 Regex 關鍵字過濾模式，仍可正常運作。*

#### B. 填入金鑰（二選一）
- **方式一：直接於網頁介面輸入（最簡單，推薦）**  
  啟動 `app.py` 後，直接將金鑰貼入左側邊欄的密碼輸入框即可，不用自己建立設定檔。
- **方式二：使用 `.env` 設定檔**  
  將專案資料夾裡的 `.env.example` 複製一份並重新命名為 **`.env`**（注意：檔名開頭有一個點，且副檔名不能變成 `.env.txt` 或 `key.env`），把佔位符換成自己的金鑰（等號兩側不要加空格）：
  ```env
  YOUTUBE_API_KEY=YOUR_API_KEY_HERE
  GEMINI_API_KEY=YOUR_GEMINI_API_KEY_HERE
  ```

---

### 步驟 3：啟動程式

在剛剛同一個終端機視窗裡，依需求選擇一種方式啟動：

#### 選項 A：Streamlit 網頁介面版（推薦）
```bash
python -m streamlit run app.py
```
執行後瀏覽器會自動開啟 `http://localhost:8501`。依序確認左側 API 金鑰、貼上 YouTube 影片連結與欲屏蔽的關鍵詞（可用逗號或頓號分隔），點擊 **「開始全片分析與淨化」** 即可。

#### 選項 B：終端機命令列版
```bash
python f.py
```
若未建立 `.env`，畫面會依序提示手動貼上 `YouTube Data API Key` 與 `Gemini API Key`（可按 Enter 略過以啟用關鍵字模式），接著輸入影片連結、關鍵詞與是否啟用維基百科防詐詞庫（`Y`/`N`）即可執行。

---

### 步驟 4：安裝 BlockTube 並驗證清除結果

#### 1. 下載 BlockTube 擴充功能
- **Google Chrome / Edge / Brave**：[BlockTube - Chrome Web Store](https://chromewebstore.google.com/detail/blocktube/bbeaicapbccfllodepmimpkgecanonai)
- **Mozilla Firefox**：[BlockTube - Firefox Add-ons](https://addons.mozilla.org/en-US/firefox/addon/blocktube/)

安裝完成後，建議將 BlockTube 圖示釘選在瀏覽器右上角工具列，方便操作。

#### 2. 匯入黑名單
1. 點擊瀏覽器右上角的 **BlockTube** 圖示，進入設定頁面。
2. 將本系統輸出的 `@username` 清單貼入 **[Channel name]** 分頁（或改貼 `Channel ID` 至 **[Channel ID]** 分頁，也可直接匯入 `.json` 設定檔）。
3. 點擊 **[✓ SAVE]** 儲存設定。

#### 3. 驗證惡意留言是否已清除
1. 回到原本的 YouTube 影片頁面，按 **`F5`**（Mac 為 `Cmd + R`）重新載入。
2. 捲動至留言區（建議展開樓中樓回覆），按 **`Ctrl + F`** 搜尋剛剛封鎖的 `@username` 或關鍵詞，確認主留言與樓中樓中都已找不到該帳號的留言。
3. **前後對照技巧**：點擊右上角 BlockTube 圖示，切換 **On/Off** 開關並按 `F5` 重新整理，就能立即對照封鎖前與封鎖後的差異。

> BlockTube 屬於「瀏覽器前端隱藏」工具，只會屏蔽你自己看到的畫面，不會真的刪除對方在 YouTube 伺服器上的留言；若用無痕視窗打開仍會看到原留言，屬正常現象。

---

## 常見報錯與排解

- **出現 `無法辨識 'streamlit' 詞彙`**：  
  這是 Windows 環境變數找不到指令所致，請改用 **`python -m streamlit run app.py`** 啟動即可解決。
- **出現 `No module named streamlit` / `No module named bs4` / `No module named pandas`**：  
  表示目前使用的 Python 尚未安裝套件，請先執行 **`python -m pip install beautifulsoup4 streamlit pandas`**，裝完後再重新啟動。
- **已經填好 `.env` 但執行 `f.py` 還是要我輸入金鑰**：  
  請確認檔案名稱**一字不差叫做 `.env`**（不能是 `.env.txt` 或 `key.env`），而且已經按 `Ctrl + S` 存檔。
- **為什麼直接跑 `f.py` 沒有審查超過 120 則的留言？**  
  `f.py` 為避免單次請求逾時，預設最多送前 120 則留言給 Gemini 審查，第 121 則起會自動交由 Regex 補位；若想讓全部留言都經過 AI 審查，請改用網頁版 `app.py`。
- **上傳或分享專案前要注意什麼？**  
  請務必確認已移除含有真實金鑰的 `.env` 檔案，僅保留 `.env.example`。
