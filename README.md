# 自動訃聞排版系統

上傳手寫「家屬基本資料表」照片，系統自動 OCR 辨識、使用者校正後，產出傳統中式訃聞 JPG / PDF（A4 橫向 300 DPI）。

---

## 環境需求

- Python 3.11+
- Playwright（Chromium）用於 HTML → JPG 渲染

---

## 安裝

```bash
# 1. 建立虛擬環境
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

# 2. 安裝套件
pip install -r requirements.txt

# 3. 安裝 Playwright 瀏覽器
playwright install chromium

# 4. 設定 API Key
copy .env.example .env         # Windows
# cp .env.example .env         # macOS / Linux
# 以文字編輯器開啟 .env，填入 GEMINI_API_KEY
```

---

## 環境變數設定（.env）

| 變數 | 說明 | 必填 |
|------|------|------|
| `GEMINI_API_KEY` | Google Gemini API Key（主要 OCR 引擎）| ✅ |
| `OPENAI_API_KEY` | OpenAI API Key（備援）| ⬜ |

範例：

```
GEMINI_API_KEY=AIzaSy...
OPENAI_API_KEY=sk-proj-...
```

> 注意：金鑰行不加引號、不加尾部空格、不加 `#` 註解。

---

## 使用方式 A：Web 介面（推薦）

```bash
python app.py
```

開啟瀏覽器前往 **http://127.0.0.1:5001**，依照以下流程操作：

1. **上傳** — 拖拽或選取手寫表格照片（JPG / PNG）
2. **校正** — 確認 OCR 辨識結果，補填儀式資訊（日期、地點、廳名、時間）
3. **預覽** — 查看訃聞版面
4. **下載** — 選擇 JPG 或 PDF 格式下載

Web 介面支援完整的儀式資訊輸入，以及稱謂模式與背景模板選擇，適合正式出稿使用。

---

## 使用方式 B：CLI（快速測試）

```bash
# 基本用法（輸出至 generated/result.jpg）
python main.py --input path/to/form.jpg

# 指定輸出路徑
python main.py -i input/1_input.jpg -o generated/output.jpg

# 輸出 PDF
python main.py -i input/1_input.jpg -o generated/output.pdf

# 指定背景模板
python main.py -i input/1_input.jpg --template mountain_warm

# 只輸出 OCR JSON（不渲染圖片）
python main.py -i input/1_input.jpg --json-only
```

### CLI 參數

| 參數 | 縮寫 | 預設值 | 說明 |
|------|------|--------|------|
| `--input` | `-i` | （必填）| 手寫表格圖片路徑 |
| `--output` | `-o` | `generated/result.jpg` | 輸出路徑（`.jpg` 或 `.pdf`）|
| `--template` | — | `mountain_green` | 背景模板 ID |
| `--json-only` | — | false | 僅輸出 OCR JSON，不產生圖片 |

> **注意**：CLI 模式使用內建的示範儀式資訊（固定場地、時間）。若需填入實際儀式資訊，請使用 Web 介面。

---

## 背景模板

| ID | 名稱 | 適用場景 |
|----|------|---------|
| `mountain_green` | 山水（綠色調） | 一般信仰 |
| `mountain_warm` | 山水（暖色調） | 一般信仰 |
| `lotus_gold` | 蓮花（金色邊框） | 佛教 / 女性 |

---

## 常見問題

**Port 5001 被佔用**

```powershell
# 找出佔用的 PID
$p = (Get-NetTCPConnection -LocalPort 5001 -EA 0).OwningProcess
Stop-Process -Id $p -Force
# 再重新啟動
python app.py
```

**OCR 辨識失敗 / 401 錯誤**

確認 `.env` 中 `GEMINI_API_KEY` 正確，無多餘空格或引號。可用以下指令快速驗證：

```bash
python -c "import os; from dotenv import load_dotenv; load_dotenv(); print(repr(os.getenv('GEMINI_API_KEY', '')[:10]))"
```

**字型顯示異常**

系統會優先使用 `assets/fonts/KAIU.TTF`（已內建）。若無法載入，會嘗試 `C:/Windows/Fonts/kaiu.ttf`（Windows 標楷體）。
