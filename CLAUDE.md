# CLAUDE.md — 訃聞自動排版系統

> 給 Claude Code 的工程指引：本檔是專案的核心規格與行動準則。
> 修改任何重要邏輯（OCR prompt、文案模板、版面比例、家屬排序）後，請同步更新此文件。

---

## 1. 系統概覽

家屬上傳一張手寫「家屬基本資料表」照片 → 系統 OCR 辨識 → 使用者校正資料並補填儀式資訊 → 系統渲染傳統中式直書訃聞 → 下載 JPG / PDF。

```
┌────────────┐    ┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│ 上傳手寫表格 │ -> │ OCR 辨識     │ -> │ 校正 & 補填  │ -> │ 渲染 & 下載  │
│ (jpg/png)  │    │ GPT-4o-mini │    │ Web 表單     │    │ HTML→JPG/PDF│
└────────────┘    └─────────────┘    └─────────────┘    └─────────────┘
```

### 1.1 架構演進紀錄

| 版本 | 渲染方案 | 結果 |
|------|---------|------|
| v1 | Pillow 直接畫圖 | 中文直書座標難算、字距/行距難精準 |
| v2 | Gemini Image Generation API | 文字渲染品質不穩、成本高、安全審查擋字 |
| v3 | Jinja2 HTML/CSS + Playwright 截圖 | CSS `writing-mode: vertical-rl` 處理直書，瀏覽器渲染中文最穩、零 LLM 成本 |
| **v4 (current)** | **三路徑混合管線（Path A/B/C）** | **Path A：v3 純 HTML（穩定預設）；Path B：Nano Banana 藝術層 + HTML 文字層 Pillow 合成（高品質）；Path C：全 Gemini 生成（實驗）** |

> v1 的 Pillow 程式碼仍保留在 `renderer/compositor.py`，作為 fallback 與開發參考。
> v4 主管線入口：`renderer/__init__.py` → `render(req, path="A"|"B"|"C")`。

---

## 2. 開發樣本（input/ + output/）

`input/` 與 `output/` 各 4 組配對檔案，**僅供開發驗證**，不參與生產邏輯。

| # | 輸入 | 輸出 | 亡者 | 性別 | 歲 | 宗教 | 稱謂 | 背景 |
|---|------|------|------|------|-----|------|------|------|
| 1 | `1_input.jpg` | `1_output.jpg` | 陳伯言 | 男 | 101 | 一般 | 親暱式 | 山水(綠) |
| 2 | `2_input.jpg` | `2_output.jpg` | 侯權峯 | 男 | 59 | 佛教 | 佛教式 | 山水(暖)+QR |
| 3 | `3_input.jpg` | `3_output.jpg` | 吳葉麗玲 | 女 | 90 | 一般 | 顯姚式 | 蓮花+金框 |
| 4 | `4_input.jpg` | `4_output.jpg` | 陳良雄 | 男 | 89 | 一般 | 顯考式 | 山水(暖)+QR |

---

## 3. 輸入表格規格

### 3.1 表格版本辨識

| 版本 | 辨識特徵 | 樣本 |
|------|---------|------|
| **A** | 表頭印有「萬安生命」logo，亡者生肖寫在表頭上方 | #1, #2 |
| **B** | 表頭印有「萬安生命事業集團 家屬基本資料 豎靈：」 | #3, #4 |

### 3.2 欄位對照（簡表）

亡者基本：姓名、性別、年齡、出生日期（國/農曆）、往生日期（國/農曆）、地址、宗教、籍貫、聯絡電話、生肖、法名、死亡地點。

家屬欄位（按訃聞排列順序）：

```
1.  杖期夫        往生者之夫（妻先亡）
2.  護喪妻        往生者之妻
3.  反服父/反服母  父母（白髮人送黑髮人）
4.  反服翁/反服姑  公婆
5.  孝男 → 孝媳
6.  孝女 → 孝女婿
7.  孝孫 → 孝孫媳
8.  孝孫女 → 孝孫女婿
9.  孝外孫 → 孝外孫媳
10. 孝外孫女 → 孝外孫婿
11. 孝曾孫 / 孝曾孫女
12. 孝曾外孫 / 孝曾外孫女
13. 孝外曾孫 / 孝外曾孫女
14. 胞兄/嫂、胞弟/媳、胞姊/夫、胞妹/婿
```

> 部分手寫表格在姓名後附註農曆年次與生肖（例：`陳億成-53龍`），存入 `note`。

完整 OCR JSON Schema 見 `ocr/prompts.py`。

---

## 4. 輸出訃聞規格

### 4.1 圖片尺寸

```
寬 3508px × 高 2480px  (A4 橫向, 300 DPI)
≡ 297mm × 210mm
輸出：JPG (品質 95) / PDF (A4 橫向)
```

### 4.2 版面分區（比例座標）

```
┌─────────────────────────────────────────────────────────┐
│ ┌──────────────────────┐  ┌──────────────────────────┐  │
│ │   左側面板 (25%)      │  │     主文區 (75%)          │  │
│ │   「聞」字 (上方)     │  │   直書由右→左             │  │
│ │   訃告對象 (紅字)     │  │   約 15~20 行             │  │
│ │   「謹哀此計」        │  │                          │  │
│ │   懇辭/QR (中下)      │  ├──────────────────────────┤  │
│ │   (族繁不及備載)      │  │   家屬區 (下方 ~35%)      │  │
│ │                      │  │   ──── 同 泣 啟 ────       │  │
│ └──────────────────────┘  └──────────────────────────┘  │
│              ↑ 全幅背景圖（山水/蓮花）                     │
└─────────────────────────────────────────────────────────┘
```

### 4.3 版面元素規格

| 元素 | 字體 | 字號 | 顏色 | 備註 |
|------|------|------|------|------|
| 訃告對象 | 標楷體 | 28pt | 紅 `#8B0000` | 頂部居中橫書 |
| 「聞」字 | 裝飾字體 | 120pt | 黑 | 左上方框/圓框 |
| 「謹哀此計」 | 標楷體 | 36/48pt | 「謹」紅其餘黑 | 直書，「哀」最大 |
| 主文 | 標楷體 | 24pt | 黑 `#1a1a1a` | 直書由右→左 |
| 場地強調 | 標楷體 | 28pt 加粗 | 黑 | `【廳名】` |
| 家屬稱謂 | 標楷體 | 20pt | 黑 `#333333` | 上稱謂下姓名 |
| 同泣啟 | 標楷體 | 22pt | 黑 | 底部居中等距 |
| 懇辭 | 標楷體 | 16pt | 黑 | 左側中下 |
| 族繁不及備載 | 標楷體 | 14pt | 灰 `#666666` | 左下角 |

### 4.4 背景模板

| 模板 ID | 風格 | 適用 | 對應樣本 |
|---------|------|------|---------|
| `mountain_green` | 山水畫（綠色調） | 一般 | #1 |
| `mountain_warm` | 山水畫（暖色調） | 一般 | #2, #4 |
| `lotus_gold` | 蓮花 + 金邊 | 佛教/女性 | #3 |

背景圖檔放 `assets/backgrounds/`；若檔案不存在則 fallback 為素色底。

---

## 5. 文案生成規則

> 實作位置：`generator/text_generator.py`
>
> 採規則式（非 LLM）以節省成本與保證一致性。複雜變化由 4 套模板涵蓋。

### 5.1 稱謂模式選擇

| 模式 | 條件 | 範例 |
|------|------|------|
| `intimate` | 男/女、有子女 | 我們最摯愛的父親{姓名}先生 |
| `formal_male` | 男、正式 | 顯考{姓}公　諱名{名}　府君 |
| `formal_female` | 女、冠夫姓 | 顯姚{夫姓}媽　聞名{名}　{夫姓}{本姓}老夫人 |
| `buddhist` | 佛教 | 佛力超薦{姓名}（法名：{法名}）居士 |

### 5.2 主文段落順序

```
[1] 稱謂 + 辭世
[2] 出生日期 + 享壽/得年
[3] 感懷 / 祈願
[4] 儀式資訊（日期 + 地點 + 時間）
[5] 家祭 / 公祭
[6] 後續（火化 / 安葬）
[7] 感謝詞（一般）或 佛教附註
```

### 5.3 措辭對照

| 欄位 | 男 | 女 | 佛教 |
|------|----|----|------|
| 壽終 | 正寢 | 內寢 | 視性別 |
| 年齡用語(≥60) | 享壽 | 享壽 | 世界享年 |
| 年齡用語(<60) | 得年 | 得年 | 世界得年 |
| 年齡格式 | N歲 / N有N歲 | 同左 | N歲 |
| 辭世 | 祥和寧靜地辭世 | 同 | 緣盡 |
| 配偶稱謂 | 護喪妻 | 杖期夫 | — |
| 後事 | 發引火化 | 發引火化 | + 佛事迴向 |
| 署名 | 同　泣　啟 | 同　泣　啟 | 合　泣　啟 |

### 5.4 數字 → 國字（`generator/number_utils.py`）

```
年份逐字:    115 → 一一五      2026 → 二〇二六
月日標準:    1→一  10→十  11→十一  20→二十  21→廿一  30→三十
年齡:       89 → 八十有九     90 → 九十     101 → 一百零一
時間:       7:10 → 七時十分   10:19 → 十時十九分
```

### 5.5 家屬排列（`generator/family_sorter.py`）

排列方向：直書由右至左。每位家屬一欄（上方稱謂、下方姓名）。
相同稱謂多人時共用一個稱謂標籤、姓名各佔一欄。
護喪妻 / 杖期夫永遠排最右。底部「同　泣　啟」橫向等距。
備註（適陳、生肖年次）以小字接於姓名下方。

---

## 6. OCR Prompt 設計

完整內容見 `ocr/prompts.py`。重點：

1. 人名是最重要的欄位，逐字辨識，避免錯字
2. 自動判斷表格版本 A/B
3. 勾選欄位辨識被勾選的選項
4. 日期格式為民國年（含農曆）
5. 空白家屬欄位省略
6. 姓名後的數字+生肖（如「53龍」）存入 `note`
7. 嚴格只輸出合法 JSON（無 markdown code block、無說明文字）

驗證：`ocr/validator.py` 做交叉驗證（年齡 vs 出生/往生年差距、稱謂在合法清單內、宗教/性別 enum）。

---

## 7. 資料模型（`models/obituary.py`）

```python
ObituaryRequest = DeceasedInfo + CeremonyInfo + List[FamilyMember] + 風格設定
```

| 模型 | 來源 | 必填欄位 |
|------|------|---------|
| `DeceasedInfo` | OCR 辨識 + 使用者校正 | name, gender, age, birth_date, death_date, religion |
| `CeremonyInfo` | **使用者手動填寫**（表格上沒有） | date, weekday, venue_name, venue_hall, venue_address, family_time |
| `FamilyMember` | OCR 辨識 + 使用者增刪 | role, name |
| 風格欄位 | 使用者選擇 | title_style, template_id, husband_surname, maiden_surname |

---

## 8. 渲染管線（v4 — 三路徑混合）

### 8.1 主入口

```python
# renderer/__init__.py
render(req, path="A"|"B"|"C", use_cache=True, output_path=None) -> Image.Image
```

### 8.2 Path A — v3 純 HTML（預設、零成本）

```
ObituaryRequest
  → generator.generate_text()  → text_data dict
  → render_html(text_data, template_id)  → Jinja2 → HTML 字串
  → html_to_image_bytes(html)  → Playwright 截圖
  → PIL Image
```

重點：
- CSS Grid `25% | 75%`，5 個 grid-area
- `writing-mode: vertical-rl` 直書由右至左
- `@font-face` 以 `file://` 絕對路徑載入 `KAIU.TTF`
- `device_scale_factor=1`，避免 HiDPI 倍率
- 三段式 autofit JS（在 `renderer/autofit_js.py`）由 Playwright `page.evaluate()` 執行：
  - `BODY_AUTOFIT_JS`：body 區字級 → para margin → line-height（FS_BODY_MIN ~ FS_BODY_MAX）
  - `FAMILY_AUTOFIT_JS`：family 區 --family-step → 姓名字級 → group margin（FS_FAMILY_NAME_MIN ~ FS_FAMILY_NAME_MAX）
  - `SIGNOFF_CHECK_JS`：驗證 signoff 不超出 canvas 底部
- `document.fonts.ready` → `window.__obituary_ready__ = true` 等字型就緒才截圖

### 8.3 Path B — 混合管線（Nano Banana 藝術層 + HTML 文字層）

```
ObituaryRequest
  → A. generate_layout_blank(template_id)  → Gemini imagen 生成「空版」PNG
       └── 快取：cache/nano_banana/<sha256>.png（相同 template + prompt_version 重用）
  → B. render_html_textonly(text_data)  → 透明背景 HTML
       └── html_to_transparent_png(html)  → Playwright omit_background=True
  → C. overlay_text_on_blank(blank, text_png)  → Pillow alpha_composite
  → PIL Image
```

**核心設計思想**：Nano Banana 只負責「裝飾美術層」（紙紋、邊框、留白），完全不含中文文字 → 規避安全審查、消除錯字風險。HTML 負責所有文字的精準渲染。

### 8.4 Path C — 全 Nano Banana（實驗，品質上限探索）

```
ObituaryRequest + reference image（output/*.jpg）
  → generate_full_obituary(text_data, ref_path, template_id)
  → Gemini gemini-2.5-flash 多模態生圖（含文字）
  → PIL Image
```

> ⚠️ 中文錯字率高，僅作為對照組，不建議量產。

### 8.5 PDF 輸出

`renderer/pdf_export.py`：
- `save_jpg(img, path)` — Pillow 存 JPEG 品質 95
- `save_pdf(img, path)` — img2pdf 封裝（A4 橫向，保留 300 DPI）
- 亦可用 `page.pdf(format='A4', landscape=True)` 直接輸出向量 PDF

---

## 9. API 設計（Flask — `app.py`）

| Method | Path | 功能 | 輸入 | 輸出 |
|--------|------|------|------|------|
| `GET` | `/` | 上傳頁 | — | HTML |
| `POST` | `/api/ocr` | OCR 辨識 | `multipart: image` | JSON `{ocr, warnings, redirect}` |
| `GET` | `/edit/<sid>` | 校正頁 | session id | HTML |
| `POST` | `/api/preview` | 預覽 JPG | `JSON: ObituaryRequest` | `image/jpeg` |
| `GET` | `/preview/<sid>` | 預覽頁 | session id | HTML |
| `POST` | `/api/generate` | 下載 | `JSON + ?format=jpg|pdf` | `image/jpeg` 或 `application/pdf` |
| `GET` | `/api/templates` | 模板清單 | — | JSON |
| `GET` | `/uploads/<sid>.jpg` | 服務上傳的原始圖 | — | image |

### 9.1 使用者流程

```
upload.html  →  /api/ocr  →  OCR JSON 暫存於 session  →  redirect 到 edit.html
edit.html    →  buildPayload() (儲存於 sessionStorage)  →  /api/preview
                                                       ↓
                                          preview.html (重新 fetch /api/preview)
                                                       ↓
                                       /api/generate?format=jpg|pdf  →  下載
```

> **Blob URL 跨頁陷阱**：`URL.createObjectURL()` 產生的 blob 在頁面導航後會被 GC。
> 解法：edit.html **不傳 blob URL**，只把 payload 存到 sessionStorage；preview.html 進入後自行重新呼叫 `/api/preview`。

---

## 10. 目錄結構

```
Obituary/
├── CLAUDE.md                    本文件
├── README.md                    使用者文件
├── requirements.txt
├── .env.example                 環境變數範本
├── .gitignore
├── config.py                    全域設定（路徑、字型、尺寸、模板清單、字級常數）
├── app.py                       Flask 主程式 + API 路由
├── main.py                      CLI 入口（支援 --path A/B/C）
│
├── input/                       開發樣本：手寫表格照片（原始）
├── output/                      開發樣本：目標訃聞成品（原始）
│
├── samples/                     ★ v4 新增：結構化樣本資料集
│   ├── _meta.json               樣本索引
│   ├── 001_chen_boyan/
│   │   ├── input.jpg
│   │   ├── output.jpg
│   │   ├── ground_truth.json    完整 ObituaryRequest + metadata
│   │   ├── notes.md
│   │   └── results/             渲染結果（gitignore）
│   ├── 002_hou_quanfeng/
│   ├── 003_wu_yelin/
│   └── 004_chen_liangxiong/
│
├── models/
│   ├── __init__.py
│   └── obituary.py              Pydantic 資料模型
│
├── ocr/
│   ├── __init__.py
│   ├── engine.py                GPT-4o-mini Vision API 呼叫
│   ├── prompts.py               System / User prompt
│   └── validator.py             辨識結果驗證
│
├── generator/
│   ├── __init__.py
│   ├── text_generator.py        規則式文案組裝
│   ├── number_utils.py          數字 → 國字、日期格式化
│   └── family_sorter.py         家屬輩分排序
│
├── renderer/
│   ├── __init__.py              主入口：render(req, path="A"|"B"|"C")
│   ├── html_renderer.py         ★ Path A：Jinja2 + Playwright 主流程
│   ├── autofit_js.py            ★ 三段式 autofit JS（body / family / signoff），由 html_renderer 載入執行
│   ├── nano_banana_prompts.py   ★ Path B/C：Gemini 生圖 prompt 定義
│   ├── nano_banana_renderer.py  ★ Path B：空版生成 + Path C：全生成
│   ├── composite.py             ★ Path B：Pillow alpha 合成
│   ├── compositor.py            Path A fallback：Pillow 直書（v1）
│   ├── layout_engine.py         Pillow 直書座標引擎
│   ├── pdf_export.py            JPG / PDF 輸出
│   └── templates/
│       ├── obituary.html.j2     訃聞 HTML 模板（含背景）
│       └── obituary_textonly.html.j2  透明背景版（Path B 文字層）
│
├── verify/                      ★ v4 新增：三軸驗證系統
│   ├── __init__.py
│   ├── text_check.py            文字軸：OCR 回讀 + 欄位 diff
│   ├── structure_check.py       結構軸：SSIM + CLIP cosine
│   ├── aesthetic_check.py       美感軸：GPT-4o + Claude 雙評審
│   └── verdict.py               綜合判定（pass/fail + 改進建議）
│
├── scripts/                     ★ v4 新增：開發工具 CLI
│   ├── check_nano_banana.py     Gemini 連線測試
│   ├── migrate_samples.py       input/output → samples/ 搬遷（已執行）
│   └── run_verification.py      一鍵全集驗證（--path all --samples all）
│
├── cache/                       ★ v4 新增：Nano Banana 空版快取（gitignore）
│   └── nano_banana/             <sha256>.png
│
├── reports/                     ★ v4 新增：驗證報告 HTML（gitignore）
│
├── assets/
│   ├── fonts/KAIU.TTF           標楷體
│   ├── backgrounds/             背景模板圖
│   └── elements/                聞字框、邊框等
│
├── web/
│   ├── static/
│   └── templates/
│       ├── upload.html
│       ├── edit.html
│       └── preview.html
│
├── tests/
│   ├── test_ocr.py
│   ├── test_generator.py
│   ├── test_number_utils.py
│   └── test_renderer.py
│
├── generated/                   輸出目錄（gitignore）
│
└── .claude/                     Claude Code 工作流元件
    ├── settings.json
    ├── commands/
    ├── agents/
    └── hooks/
```

---

## 11. MVP 開發進度

### Phase 1 — OCR 辨識 ✅
- [x] `models/obituary.py`
- [x] `ocr/prompts.py`、`ocr/engine.py`、`ocr/validator.py`
- [ ] `tests/test_ocr.py`：4 份樣本 ≥ 90% 準確率

### Phase 2 — 文案生成 ✅
- [x] `generator/text_generator.py`、`number_utils.py`、`family_sorter.py`
- [ ] `tests/test_generator.py`：4 份樣本與 output 對照

### Phase 3 — HTML 渲染管線 ✅
- [x] `renderer/templates/obituary.html.j2`（CSS Grid、pt filter、hall 高亮、shrink-to-fit）
- [x] `renderer/html_renderer.py`（Path A 完整實作）
- [x] `renderer/templates/obituary_textonly.html.j2`（透明背景，Path B 文字層）
- [x] `html_to_transparent_png()`（omit_background=True）
- [x] 更新 `renderer/__init__.py`（Path A/B/C 主入口 `render()`）
- [ ] `tests/test_renderer.py`：人工目視 4 份樣本

### Phase 3.5 — v4 混合管線（Nano Banana）✅
- [x] `renderer/nano_banana_prompts.py`（LAYOUT_PROMPTS、FULL_GENERATION_PROMPT）
- [x] `renderer/nano_banana_renderer.py`（Path B 空版生成 + cache；Path C 全生成）
- [x] `renderer/composite.py`（Pillow alpha 合成）
- [x] `samples/` 資料集架構 + 4 份 ground_truth.json
- [x] `verify/` 三軸驗證系統（text/structure/aesthetic/verdict）
- [x] `scripts/run_verification.py`（一鍵全集驗證 + HTML 報告）
- [x] `main.py` 新增 `--path A/B/C`

### Phase 4 — Web 介面 🟡
- [x] `app.py`（OCR / preview / generate API）
- [x] `web/templates/upload.html`、`edit.html`、`preview.html`
- [ ] `app.py` 新增「品質模式」Path A/B/C 選擇（UI 尚未整合）
- [ ] 端到端整合測試

---

## 12. 驗證規範（每次修改都必須執行）

> **強制規則**：任何 Python 檔案或 Jinja2 模板的修改，在回覆使用者「完成」之前，必須先通過以下四層驗證。未通過不算完成。

### 12.1 四層驗證流程

#### Layer 1 — 語法檢查（所有修改的 .py 檔）

```bash
# Linux sandbox 執行
python3 -c "
import ast, sys
files = ['main.py', 'config.py', 'renderer/html_renderer.py']  # 改成實際修改的檔案
for f in files:
    try:
        ast.parse(open(f'/sessions/sharp-trusting-pasteur/mnt/Obituary/{f}').read())
        print(f'[OK] {f}')
    except SyntaxError as e:
        print(f'[FAIL] {f}: {e}')
        sys.exit(1)
"
```

#### Layer 2 — 模板語法檢查（修改 .j2 時）

```bash
python3 -c "
import sys
sys.path.insert(0, '/sessions/sharp-trusting-pasteur/mnt/Obituary')
from jinja2 import Environment, FileSystemLoader, TemplateSyntaxError
env = Environment(loader=FileSystemLoader('/sessions/sharp-trusting-pasteur/mnt/Obituary/renderer/templates'))
for tmpl in ['obituary.html.j2', 'obituary_textonly.html.j2']:
    try:
        env.get_template(tmpl)
        print(f'[OK] {tmpl}')
    except TemplateSyntaxError as e:
        print(f'[FAIL] {tmpl}: {e}')
        sys.exit(1)
"
```

#### Layer 3 — 結構完整性檢查（CLI / API 介面異動時）

```bash
# 確認 main.py 的 argparse 設定正確（help 不能報錯）
python3 -c "
import subprocess, sys
r = subprocess.run(
    ['python3', 'main.py', '--help'],
    capture_output=True, text=True,
    cwd='/sessions/sharp-trusting-pasteur/mnt/Obituary'
)
if r.returncode != 0:
    print('[FAIL] main.py --help crashed:')
    print(r.stderr)
    sys.exit(1)
# 確認關鍵旗標存在
for flag in ['--sample', '--input', '--path', '--output']:
    if flag not in r.stdout:
        print(f'[FAIL] missing flag: {flag}')
        sys.exit(1)
print('[OK] main.py --help OK, all flags present')
"
```

#### Layer 4 — 功能冒煙測試（Windows 本機執行）

每次修改渲染相關程式碼後，在 Windows 機器上跑：

```powershell
cd d:\codeFactory\Obituary
venv\Scripts\activate

# 基本冒煙：Path A + sample 1，確認輸出檔案存在且 > 500KB
python main.py --sample 001_chen_boyan --path A --output generated\smoke_test.jpg
if (Test-Path generated\smoke_test.jpg) {
    $size = (Get-Item generated\smoke_test.jpg).Length
    if ($size -gt 500KB) { Write-Host "[OK] smoke_test.jpg ${size} bytes" }
    else { Write-Host "[FAIL] file too small: ${size} bytes" }
} else {
    Write-Host "[FAIL] output file not found"
}
```

### 12.2 驗證 Checklist（貼在每次修改說明的末尾）

```
驗證結果：
[ ] Layer 1 語法檢查：python3 ast.parse 全部 [OK]
[ ] Layer 2 模板語法：jinja2 env.get_template [OK]（有改 .j2 才填）
[ ] Layer 3 結構檢查：main.py --help 含所有 flags [OK]
[ ] Layer 4 冒煙測試：Windows 本機 smoke_test.jpg > 500KB [待使用者確認]
```

### 12.3 驗證失敗處理

- Layer 1/2/3 失敗 → **必須修復後重新驗證，不能交付**
- Layer 4 失敗 → 使用者把錯誤訊息貼回來，Claude 繼續排查
- Windows 無法立即測試 → Layer 1–3 全過後可先交付，並在回覆末尾標註「Layer 4 待你確認」

---

## 13. 環境設定

### requirements.txt（最低需求）


```
flask>=3.0
pydantic>=2.0
openai>=1.0
python-dotenv>=1.0
jinja2>=3.1
playwright>=1.40
pillow>=10.0
img2pdf>=0.5
qrcode>=7.4
# v4 新增（Path B/C + 驗證系統）
google-generativeai>=0.8    # Gemini Imagen / gemini-2.5-flash
scikit-image>=0.21          # SSIM（structure_check.py）
transformers>=4.40          # CLIP embedding（structure_check.py）
torch>=2.0                  # CLIP 依賴
opencv-python-headless>=4.9 # template matching（可選）
```

### .env

```env
OPENAI_API_KEY=sk-xxxxx
GEMINI_API_KEY=AIza-xxxxx   # Path B/C Nano Banana 用
OUTPUT_DIR=./generated
FONT_PATH=C:/Windows/Fonts/kaiu.ttf
FLASK_SECRET_KEY=change-me-in-production
FLASK_DEBUG=true
```

### 快速啟動

```powershell
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python -m playwright install chromium
copy .env.example .env             # 填入 OPENAI_API_KEY

# CLI 測試
python main.py --input input\1_input.jpg --output generated\1_result.jpg

# Web 介面
python app.py                      # http://localhost:5001
```

---

## 13. 開發規範

### 程式碼
- 檔名 `snake_case.py`、類別 `PascalCase`、函數 `snake_case`
- 全部 UTF-8 編碼
- 每個模組有 `__init__.py` 並提供清晰的公開介面
- 公開函數加 type hints 與簡短 docstring

### 中文處理
- 「廿」用於 21~29
- 年齡 ≥60 用「享壽」、<60 用「得年」
- 男「壽終正寢」、女「壽終內寢」
- 「有」字用法可選（八十有九 / 八十九）

### 測試
- 每個 Phase 跑 4 份開發樣本端到端測試
- `test_ocr.py`：辨識 JSON vs 人工標註
- `test_generator.py`：產出文案 vs output 解讀
- `test_renderer.py`：產出圖片人工目視 + 像素 hash 比對

---

## 14. 開發陷阱（Lessons Learned）

> 反覆遇到的問題；動手前先看一眼。

### 14.1 Windows / PowerShell

| 陷阱 | 正確做法 |
|------|---------|
| `&&` 不支援（Bash 語法） | 用 `;` 串接 |
| console 中文亂碼（cp950） | 不要在 print 用 emoji；改 `[PASS]` / `[FAIL]` |
| `.env` BOM 問題 | 存為 ASCII / UTF-8 without BOM；金鑰行不加引號/註解 |

### 14.2 Flask 啟動

| 陷阱 | 正確做法 |
|------|---------|
| Port 5000 被 Bonjour 佔用 | 預設用 5001 |
| `use_reloader=True` 在 Windows 偶爾崩 | `app.run(debug=True, port=5001, use_reloader=False)` |
| 修改 `.env` 後沒生效 | 手動 `Stop-Process` 殺 port 再重啟 |

### 14.3 OpenAI API

| 陷阱 | 正確做法 |
|------|---------|
| API Key 帶尾部註解/空格 → 401 | `.env` 中只放 `OPENAI_API_KEY=sk-...` |
| 模型名打錯（無 `gpt-4.1-mini`） | 用 `gpt-4o-mini` |
| 不確定金鑰是否壞 | 先跑 `scratch/check_key.py` 獨立測試 |

### 14.4 前端

| 陷阱 | 正確做法 |
|------|---------|
| Blob URL 跨頁失效 | 跨頁只傳 JSON payload（sessionStorage），目標頁 re-fetch |
| `<a>.click()` 下載未觸發 | 先 `appendChild` 再 click 再 `removeChild` |
| 錯誤只用 alert | 頁面內顯示錯誤 + 重試按鈕 |

### 14.5 Playwright（v3/v4）

| 陷阱 | 正確做法 |
|------|---------|
| 第一次跑沒裝瀏覽器 | `python -m playwright install chromium` |
| 中文字型 fallback 成系統字 | `@font-face` 用 `file://` 絕對路徑載入 KAIU.TTF |
| Retina/HiDPI 倍率讓圖變大 | `device_scale_factor=1`、明確指定 viewport |
| 圖片背景未載入就截圖 | `wait_until="networkidle"` |
| 字型載入未完成就截圖 | `page.wait_for_function("window.__obituary_ready__ === true")` |
| 透明 PNG 截圖背景仍不透明 | `omit_background=True` + JS 設 `background='transparent'` |

### 14.6 Nano Banana / Gemini（v4 新增）

| 陷阱 | 正確做法 |
|------|---------|
| 模型名稱混淆 | 空版用 `imagen-3.0-generate-001`；全文用 `gemini-2.5-flash` |
| prompt 含中文訃聞文字 → 安全審查擋 | Path B prompt **只描述裝飾版面**，絕不含「死亡、辭世」等字 |
| prompt 用中文寫 → 效果差 | Nano Banana prompt 一律用英文 |
| 每次生圖都呼叫 API → 費用累積 | `sha256(template_id + prompt_version)` content-addressable cache |
| 沙盒環境 Gemini API 被防火牆擋 | Gemini 呼叫只能在 Windows 本機執行，不能在 Linux sandbox 跑 |

### 14.7 Windows NTFS 掛載與 .pyc 快取（v4 新增）

| 陷阱 | 正確做法 |
|------|---------|
| Edit/Write 工具寫檔後 Linux sandbox 看到舊版（filesystem sync lag） | 重要 Python 檔改完後，**從 Linux bash 用 Python 字串寫入**，不依賴 Edit/Write → bash 同步 |
| 改了 `config.py` 但 import 結果不變（stale .pyc） | 完整覆寫檔案（不只改部分）強制 Python 重新編譯 |
| bash heredoc 含特殊字元（`$`、`\`、引號）導致截斷 | 改用 Python `open(...).write(...)` 整個字串寫入，繞過 shell 解析 |

### 14.8 開發啟動 SOP

```powershell
cd d:\codeFactory\Obituary
venv\Scripts\activate

# 確認 OpenAI 金鑰
python scratch\check_key.py

# 確認 Gemini 連線（Path B/C）
python scripts\check_nano_banana.py

# CLI 測試（Path A）
python main.py --sample samples\001_chen_boyan --path A --output generated\001_a.jpg

# CLI 測試（Path B，需 GEMINI_API_KEY）
python main.py --sample samples\001_chen_boyan --path B --output generated\001_b.jpg

# 一鍵全集驗證（skip-llm = 略過美感雙 LLM，快速跑結構+文字軸）
python scripts\run_verification.py --path A --skip-llm

# Web 介面
python app.py                      # → http://127.0.0.1:5001

# 關閉
$p = (Get-NetTCPConnection -LocalPort 5001 -EA 0).OwningProcess
Stop-Process -Id $p -Force
```

---

## 15. Claude Code 工作流（`.claude/`）

本專案已配置 Claude Code 元件，請熟悉以下指令與代理人。

### 15.1 Slash Commands

| 指令 | 用途 |
|------|------|
| `/ocr-test [n]` | 對 `input/{n}_input.jpg` 跑 OCR 並印 JSON（n=1~4） |
| `/render-sample [n]` | 用樣本 n 的 OCR 結果跑完整管線、輸出到 `generated/` |
| `/new-template <id>` | 建立新背景模板的設定樣板 |
| `/lint-text` | 檢查 generator 輸出的中文（廿 用法、年齡用語、措辭） |
| `/start-server` | 殺 5001 port → 重啟 Flask |

### 15.2 Subagents

| 名稱 | 觸發時機 |
|------|---------|
| `ocr-validator` | 修改 OCR prompt / validator 後驗證 4 份樣本辨識率 |
| `template-designer` | 設計新背景或調整版面比例時 |
| `prompt-engineer` | 優化 OCR / 生成模型的 prompt |
| `obituary-reviewer` | 對產出訃聞做格式 / 措辭審查 |

### 15.3 Hooks

- `PostToolUse(Edit|Write)` 對 `*.py`：自動跑 `python -m py_compile` 檢查語法
- `PreToolUse(Bash)`：阻擋誤刪 `input/`、`output/`、`assets/`

---

## 16. 下一步（給 Claude 的優先序）

1. **Path B baseline 驗證**：在 Windows 本機確認 `GEMINI_API_KEY` 可用後，跑 `python scripts\check_nano_banana.py`，再跑 `python scripts\run_verification.py --path A --skip-llm` 取得 Path A baseline 數字
2. **app.py 整合 Path A/B/C 選擇**：在 Web UI 的 `/api/preview` 與 `/api/generate` 加 `?path=A|B|C` 參數（預設 A），讓使用者可選「品質模式」
3. **加測試**：補 `tests/test_renderer.py`（人工目視 + 結構軸自動比對）、`tests/test_generator.py`（純函數，最易測）
4. **整合驗證**：`main.py --path A` 跑通 4 份樣本，目視確認與 `output/` 接近

> 任何卡住超過 15 分鐘的問題都應該記到 §14 並反映回此檔。
