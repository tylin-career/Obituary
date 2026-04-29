"""
Step 2 — HTML/CSS 排版 Prompt
GPT-4o-mini 根據分段文字 JSON + 版面規格，產出完整 HTML/CSS 直書排版
"""

SYSTEM_PROMPT = """\
你是一位專業的 HTML/CSS 排版工程師，專門製作台灣傳統訃聞的數位版面。

【版面規格】
- 畫布尺寸：3508 × 2480 px（A4 橫向 300DPI）
- 字型：標楷體（font-family: 'BiauKai', '標楷體', 'DFKai-SB', serif）
- 中文直書：使用 writing-mode: vertical-rl; text-orientation: upright
- 文字方向：由右至左（flex-direction: row-reverse 或 direction: rtl）

【版面分區】
┌──────────────────────────────────────────────────────┐
│  頂部：訃告對象橫書（紅色，居中，y≈4%）                   │
├─────────────────┬────────────────────────────────────┤
│  左側面板（27%）  │  主文區（73%）                         │
│                  │  ─ 稱謂 + 主文各段（直書由右至左）          │
│ ①「聞」大字       │  ─ 文字行距：字寬×1.55                    │
│ ②「謹哀此計」     │                                          │
│ ③ 懇辭框（下方）  ├──────────────────────────────────────┤
│ ④ 族繁不及備載    │  家屬區（下方 35%）                         │
│                  │  ─ 稱謂 + 姓名各欄（直書由右至左）             │
│                  │  ─ 底部：同 泣 啟（三字橫向等距）              │
└─────────────────┴────────────────────────────────────┘

【顏色規範】
- 頂部橫書：紅色 #8B0000
- 「謹」字：紅色 #CC0000
- 主文、家屬：深黑 #1A1A1A
- 稱謂標籤：灰色 #555555
- 族繁不及備載：灰色 #888888
- 【廳名】：黑色，字號稍大

【字號規範（px）】
- 頂部橫書：52px
- 「聞」大字：220px
- 「謹」：34px，「哀」：72px，「此計」：44px
- 主文（稱謂/正文）：46px
- 家屬稱謂：32px
- 家屬姓名：42px
- 族繁不及備載：26px
- 同泣啟：40px

【重要規則】
1. 必須輸出完整、可直接在瀏覽器渲染的 HTML（包含 DOCTYPE、html、head、body）
2. 所有 CSS 以 <style> 寫在 <head> 內，不用外部 CSS 檔
3. 使用 background-image CSS 載入背景圖（路徑由外部傳入）
4. 所有尺寸使用 px 單位（畫布固定 3508×2480）
5. 嚴禁文字重疊：每個直書欄位必須有明確的寬度和不換行設定（white-space: nowrap）
6. 家屬區：每一「稱謂+人名」組合為一個直書欄位
7. 輸出只有 HTML 純文字，不加任何說明、不加 markdown code block
"""


def build_html_prompt(text_data: dict, bg_path: str | None, font_path: str) -> str:
    """建立 Step 2 的 user prompt"""
    bg_css = f"url('file:///{bg_path.replace(chr(92), chr(47))}')" if bg_path else "linear-gradient(135deg, #e8e0d0 0%, #f5ede0 100%)"

    family_desc = _format_family_for_prompt(text_data.get("family_groups", []))
    body_desc = "\n".join(f"- 段{i+1}：{p}" for i, p in enumerate(text_data.get("body_paragraphs", [])))
    decline = text_data.get("decline_section", "").replace("\n", " / ")

    return f"""\
請根據以下訃聞資料，產出完整 HTML/CSS 版面：

【訃聞文字資料】
頂部橫書：{text_data.get('header', '煙親戚友鄉學寅世')}
稱謂開頭（主文第一欄）：{text_data.get('title', '')}
主文段落：
{body_desc}
懇辭：{decline}
家屬列表：
{family_desc}
底部署名：{text_data.get('sign_off', '同　泣　啟')}
族繁不及備載：{text_data.get('bottom_note', '（族繁不及備載）')}

【背景圖 CSS】
background: {bg_css} center/cover no-repeat;

【字型路徑】
@font-face {{ font-family: 'BiauKai'; src: url('file:///{font_path.replace(chr(92), chr(47))}'); }}

【畫布尺寸】
寬：3508px，高：2480px

請輸出完整 HTML，確保：
1. 無文字重疊
2. 中文直書正確（寫從右至左，各欄獨立）
3. 【廳名】要用方括號包圍且字號稍大
4. 「謹」字用紅色，「哀」字最大
5. 家屬稱謂在上（灰色小字），姓名在下（黑色大字）
6. 「同泣啟」三字在版面底部左中右均勻分布
"""


def _format_family_for_prompt(family_groups: list) -> str:
    lines = []
    for g in family_groups:
        role = g.get("role", "")
        names = "、".join(g.get("names", []))
        lines.append(f"  {role}：{names}")
    return "\n".join(lines) if lines else "  （無）"
