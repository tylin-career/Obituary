# CLAUDE.md — 自動訃聞排版系統

## 1. 系統目標

使用者上傳一張手寫「家屬基本資料表」照片 → 系統自動辨識 → 使用者校正並補填儀式資訊 → 產出傳統中式訃聞 JPG/PDF。

```
上傳手寫表格照片
       │
       ▼
 ┌─────────────┐
 │ AI Vision    │  GPT-4o-mini 辨識手寫 → 結構化 JSON
 │ OCR 辨識     │  自動判斷表格版本 A/B
 └──────┬──────┘
        │
        ▼
 ┌─────────────┐
 │ 人工校正      │  Web UI 表單：確認姓名、日期、家屬
 │ + 補填資訊    │  ★ 手動填入：儀式日期、地點、廳名、時間
 └──────┬──────┘
        │
        ▼
 ═══════════════════════════════════════════════
 ║         新渲染管線（兩步驟 AI 驅動）         ║
 ═══════════════════════════════════════════════
        │
 ┌──────┴──────┐
 │ Step 1       │  GPT-4o-mini 依照結構化資料 + 範例模板
 │ 文案生成 (AI) │  產出完整訃聞純文字內容
 │              │  輸出：各區塊分段文字 (JSON)
 └──────┬──────┘
        │
        ▼
 ┌─────────────┐
 │ Step 2       │  GPT-4o-mini 根據文字 + 版面規格
 │ 圖片生成 (AI) │  產出完整 HTML/CSS 直書排版
 │              │  Playwright 截圖 → JPG/PDF
 └──────┬──────┘
        │
        ▼
  下載 JPG / PDF
```

> ⚠️ **架構變更紀錄 (2026-04-22)**
> 原本使用 Jinja2 模板 + Pillow 逐字座標繪製，但因中文直書座標計算
> 導致嚴重的文字重疊問題。改為兩步驟 AI 管線：
> Step 1) GPT 生成文案 → Step 2) GPT 生成 HTML 排版 → Playwright 截圖。

---

## 2. 開發參考樣本

`input/` 與 `output/` 各含 4 組配對樣本，**僅供開發參考與驗證**，不參與生產邏輯。

| # | 輸入 | 輸出 | 亡者 | 性別 | 歲 | 宗教 | 稱謂風格 | 背景 |
|---|------|------|------|------|-----|------|---------|------|
| 1 | `1_input.jpg` | `1_output.jpg` | 陳伯言 | 男 | 101 | 一般 | 親暱式 | 山水(綠) |
| 2 | `2_input.jpg` | `2_output.jpg` | 侯權峯 | 男 | 59 | 佛教 | 佛教式 | 山水(暖)+QR |
| 3 | `3_input.jpg` | `3_output.jpg` | 吳葉麗玲 | 女 | 90 | 一般 | 顯姚式 | 蓮花+金框 |
| 4 | `4_input.jpg` | `4_output.jpg` | 陳良雄 | 男 | 89 | 一般 | 顯考式 | 山水(暖)+QR |

---

## 3. 輸入表格規格

### 3.1 表格版本辨識

| 版本 | 辨識特徵 | 樣本 |
|------|---------|------|
| **A** | 表頭印有「萬安生命」logo + 「亡者生肖：」寫在表頭上方 | #1, #2 |
| **B** | 表頭印有「萬安生命事業集團 家屬基本資料　豎靈：」 | #3, #4 |

### 3.2 欄位對照表

| 欄位 | 型別 | 必填 | 版本A位置 | 版本B位置 |
|------|------|------|---------|---------|
| 亡者姓名 | `str` | ✅ | 第1行「亡者姓名」 | 第1行「亡者姓名」 |
| 性別 | `男/女` | ✅ | 第1行「性別」 | 第1行「性別」 |
| 年齡 | `int` | ✅ | 第1行「年齡」 | 第1行「年齡」 |
| 出生日期(國曆) | `date` | ✅ | 第1行右側「出生日期 國：」 | 第1行右側「出生日期 國曆」 |
| 出生日期(農曆) | `date` | ⬜ | 第1行右側「農：」 | 第1行右側「農曆」 |
| 往生日期(國曆) | `date+time` | ✅ | 第2行右側「往生日期 國：」 | 第2行右側「死亡日期 國曆」 |
| 往生日期(農曆) | `date+time` | ⬜ | 第2行右側「農：」 | 第2行右側「農曆」 |
| 地址 | `str` | ⬜ | 「居住地址」 | 「地址」 |
| 宗教 | `enum` | ✅ | 勾選：佛教/佛道/天主/基督 | 勾選：一般信仰/佛教/基督教/天主教 |
| 籍貫 | `enum` | ⬜ | 勾選：本省/外省/客家/其他 | 勾選：本省/外省/客家 |
| 聯絡電話 | `str` | ⬜ | 「聯絡電話」 | 「聯絡電話」 |
| 生肖 | `str` | ⬜ | 表頭上方手寫 | 「生肖」欄 |
| 法名 | `str` | ⬜ | 表頭上方手寫(如有) | 「豎靈：」欄 |
| 死亡地點 | `str` | ⬜ | 無 | 「死亡地點」 |

### 3.3 家屬關係欄位 (按訃聞排列順序)

```
 1. 杖期夫          往生者之夫（妻先亡）
 2. 護喪妻          往生者之妻
 3. 反服父/反服母    往生者之父母（白髮人送黑髮人）
 4. 反服翁/反服姑    往生者之公婆
 5. 孝男   → 孝媳   兒子 → 媳婦
 6. 孝女   → 孝女婿 女兒 → 女婿
 7. 孝孫   → 孝孫媳 孫子 → 孫媳
 8. 孝孫女 → 孝孫女婿
 9. 孝外孫 → 孝外孫媳
10. 孝外孫女 → 孝外孫婿
11. 孝曾孫 / 孝曾孫女
12. 孝曾外孫 / 孝曾外孫女
13. 孝外曾孫 / 孝外曾孫女
14. 胞兄/胞兄嫂（僅版本B）
15. 胞弟/胞弟媳
16. 胞姊/胞姊夫
17. 胞妹/胞妹婿
```

> ⚠️ 部分手寫表格在姓名後附註農曆年次與生肖（如 `陳億成-53龍`），為輔助資訊，辨識後存入 `note` 欄位。

---

## 4. 輸出訃聞規格

### 4.1 圖片尺寸

```
寬 3508px × 高 2480px  (A4 橫向, 300 DPI)
 ─ 等同 297mm × 210mm 印刷尺寸
 ─ 輸出格式：JPG (品質95) / PDF (A4橫向)
```

### 4.2 版面分區 (比例座標)

```
┌─────────────────────────────────────────────────────────┐
│ ┌──────────────────────┐  ┌──────────────────────────┐  │
│ │                      │  │                          │  │
│ │    左側面板 (25%)     │  │     主文區 (75%)          │  │
│ │                      │  │                          │  │
│ │  「聞」字 (上方)      │  │   直書由右→左             │  │
│ │  訃告對象 (紅字)      │  │   約 15~20 行             │  │
│ │  「謹哀此計」         │  │                          │  │
│ │                      │  │                          │  │
│ │  懇辭/QR (中下方)     │  │                          │  │
│ │                      │  ├──────────────────────────┤  │
│ │                      │  │   家屬區 (下方 ~35%)      │  │
│ │  (族繁不及備載)       │  │   直書由右→左 按輩分排列   │  │
│ │                      │  │                          │  │
│ │                      │  │   ────  啟  泣  同  ───── │  │
│ └──────────────────────┘  └──────────────────────────┘  │
│              ↑ 全幅背景圖（山水/蓮花）                     │
└─────────────────────────────────────────────────────────┘
```

### 4.3 版面元素詳細規格

| 元素 | 位置(相對%) | 字體 | 字號(pt) | 顏色 | 說明 |
|------|-----------|------|---------|------|------|
| 訃告對象 | 頂部居中, y≈5% | 標楷體 | 28 | 紅 `#8B0000` | `煙親戚友鄉學寅世` (橫書由右至左) |
| 「聞」字 | 左上, x≈8% y≈8% | 裝飾字體 | 120 | 黑 `#000000` | 方框(樣本1)或圓框(樣本2-4) |
| 「謹哀此計」 | 「聞」右側 | 標楷體 | 36/48 | 「謹」紅`#CC0000` 其餘黑 | 直書4字,「哀」字最大 |
| 主文 | x: 30%~95%, y: 12%~60% | 標楷體 | 24 | 黑 `#1a1a1a` | 直書由右→左, 行距≈字寬×1.8 |
| 場地強調 | 主文中 | 標楷體 | 28 | 黑, **加粗** | 【廳名】用方括號突出 |
| 家屬稱謂 | x: 30%~95%, y: 62%~88% | 標楷體 | 20 | 黑 `#333333` | 上方：稱謂(孝男), 下方：姓名 |
| 「同泣啟」 | 底部居中, y≈93% | 標楷體 | 22 | 黑 | 三字橫向間距均勻分布 |
| 懇辭區塊 | 左側中下, x≈3% y≈45% | 標楷體 | 16 | 黑 | 懇辭/花/陣車/奠頭/奠儀 或 QR Code |
| 佛教附註 | 主文下方 | 標楷體 | 18 | 黑 | 懇請/寒家務喪悉遵佛制... |
| 族繁不及備載 | 左下角 | 標楷體 | 14 | 灰 `#666666` | `（族繁不及備載）` |

### 4.4 背景模板

| 模板ID | 風格 | 適用 | 邊框 | 參考 |
|--------|------|------|------|------|
| `mountain_green` | 山水畫(綠色調) | 一般 | 無 | 樣本1 |
| `mountain_warm` | 山水畫(暖色調) | 一般 | 無 | 樣本2,4 |
| `lotus_gold` | 蓮花+金色花紋邊框 | 佛教/女性 | 金邊 | 樣本3 |

---

## 5. 文案生成規則 (核心邏輯)

> **實作方式：Step 1 — GPT-4o-mini AI 生成**
>
> 不再使用 Jinja2 模板引擎，改由 GPT-4o-mini 根據 `ObituaryRequest` 結構化資料，
> 參照下方模板範例，產出完整訃聞文案。AI 可以自然處理語序調整、敬語銜接、
> 數字國字轉換等複雜邏輯，免去人工規則維護。

### 5.1 稱謂模式選擇

系統依 **性別 + 宗教 + 使用者偏好** 決定稱謂模式：

| 模式 | 條件 | 開頭格式 | 範例 |
|------|------|---------|------|
| `intimate` | 有子女、偏好親暱 | `我們最摯愛的{稱謂}{姓名}先生/女士` | 我們最摯愛的父親陳伯言先生 |
| `formal_male` | 男性、正式 | `顯考{姓}公 諱名{名} 府君` | 顯考陳公 諱名良雄 府君 |
| `formal_female` | 女性、冠夫姓 | `顯姚{夫姓}媽 聞名{名} {本姓}老夫人` | 顯姚吳媽 聞名麗玲 葉老夫人 |
| `buddhist` | 佛教 | `佛力超薦{姓名}（法名：{法名}）居士` | 佛力超薦侯權峯（法名：果揚）居士 |

### 5.2 主文段落結構

每份訃聞主文由以下段落依序組成（直書由右至左）：

```
[段落1] 稱謂 + 辭世
[段落2] 出生日期 + 享壽
[段落3] 感懷/祈願
[段落4] 儀式資訊（日期+地點+時間）
[段落5] 家祭/公祭
[段落6] 後續（火化/安葬）
[段落7] 感謝詞（一般）或 佛教附註
```

### 5.3 完整文案模板

#### 模板 A：一般信仰 × 親暱式（參照樣本1）

```
我們最摯愛的{稱謂}{全名}先生，
於中華民國{往生年}年{往生月}月{往生日}日
祥和寧靜地辭世，
距生於民國{出生年}年{出生月}月{出生日}日，
走完了{年齡國字}年人生歲月。
心中雖有萬般離情深痛難捨，
祈願{稱謂}能了無牽掛。
謹擇於民國{儀式年}年{儀式月}月{儀式日}日
星期{星期}
假{場地名}
{場地樓層資訊}
（{場地地址}），
【{廳名}】
上午{家祭時}時{家祭分}分設奠
後隨即發引火化，
我們衷心感謝諸位長輩、
親戚及好友所給予的
關懷與慰問，
家眷們致上無盡的感恩。
```

#### 模板 B：佛教（參照樣本2）

```
佛力超薦{全名}（法名：{法名}）居士，
緣盡於中華民國{往生年}年
{往生月}月{往生日}日
（農曆{農往生月}月{農往生日}日）
{往生時辰}時
壽終{正寢|內寢}，
距生於民國{出生年}年
{出生月}月{出生日}日
（農曆{農出生月}月{農出生日}日），
世界享年{年齡國字}歲。
護喪妻{配偶名}率全體家眷等
陪伴在側如法助念。
謹擇於中華民國{儀式年}年
{儀式月}月{儀式日}日
星期{星期}假該館
{場地名}
【{廳名}】
（{場地地址}），
親視含殮
佛號設靈於{場地名}
上午{家祭時}時{家祭分}分
設奠家祭
{公祭時}時{公祭分}分
舉行公祭
後隨即發引火化
上品上生西方極樂世界

懇請
寒家務喪悉遵佛制
宴席用素果
弔啟懇請隨喜念佛
功德無量阿彌陀佛
```

#### 模板 C：一般信仰 × 顯考式 男性（參照樣本4）

```
顯考{姓}公 諱名{名} 府君
慟於民國{往生年}年{往生月}月{往生日}日
（農曆{農往生月}月{農往生日}日）
{往生時辰}時
壽終正寢
距生於民國{出生年}年{出生月}月{出生日}日
（農曆{農出生月}月{農出生日}日）
享壽{年齡國字}歲
孝男{長子名} 孝女{長女名} {次女名}等
隨侍在側
親視含殮
遵禮成服設靈於{場地名}
【{廳名}】
（{場地地址}）
謹擇於民國{儀式年}年{儀式月}月{儀式日}日
星期{星期}假該館
{場地樓層}
上午{家祭時}時 設奠家祭
{公祭時}時{公祭分}分 舉行公祭
後隨即發引{火化地}
```

#### 模板 D：一般信仰 × 顯姚式 女性（參照樣本3）

```
顯姚{夫姓}媽 聞名{本名}
{本姓}老夫人
慟於民國{往生年}年{往生月}月{往生日}日
（農曆{農往生月}月{農往生日}日）
上午{往生時}時{往生分}分
壽終內寢
距生於民國{出生年}年{出生月}月{出生日}日
（農曆{農出生月}月{農出生日}日）
享壽{年齡國字}歲
孝男{長子名} 孝女{長女名} {次女名}等
隨侍在側
親視含殮
遵禮成服設靈於{場地名}
【{廳名}】
（{場地地址}）
謹擇於民國{儀式年}年{儀式月}月{儀式日}日
星期{星期}假{場地名}
{場地樓層}
上午{家祭時}時 設奠家祭
{公祭時}時{公祭分}分 舉行公祭
後隨即發引火化
```

### 5.4 措辭對照表

| 欄位 | 男性 | 女性 | 佛教 |
|------|------|------|------|
| 壽終 | 壽終正寢 | 壽終內寢 | 壽終正寢(男)/壽終內寢(女) |
| 年齡稱呼(≥60) | 享壽 | 享壽 | 世界享年 |
| 年齡稱呼(<60) | 得年 | 得年 | 世界得年 |
| 年齡格式 | N歲 或 N有N歲 | 同左 | N歲 |
| 辭世措辭 | 祥和寧靜地辭世 | 祥和寧靜地辭世 | 緣盡 |
| 感懷 | 祈願父親能了無牽掛 | 祈願母親能了無牽掛 | 上品上生西方極樂世界 |
| 配偶稱謂 | 護喪妻 | 杖期夫 | 護喪妻/杖期夫 |
| 後事 | 發引火化 | 發引火化 | 發引火化 (+ 佛事迴向) |
| 底部署名 | 同 泣 啟 | 同 泣 啟 | 合 (部分樣本) |

### 5.5 數字→國字轉換規則

```python
# 基本對照
DIGITS = {0:'〇', 1:'一', 2:'二', 3:'三', 4:'四',
          5:'五', 6:'六', 7:'七', 8:'八', 9:'九'}

# 年份：逐字轉換
# 115 → 一一五    15 → 十五    2026 → 二〇二六

# 月份/日期：標準中文數字
# 1→一  10→十  11→十一  20→二十  21→廿一  30→三十

# 年齡：
# 89 → 八十有九 (或 八十九)
# 90 → 九十
# 101 → 一百零一

# 時間：
# 7:10 → 七時十分
# 10:19 → 十時十九分

# 「廿」的使用：21~29日 寫「廿一」~「廿九」
```

### 5.6 家屬排列規則

```
排列方向：直書由右至左

每位家屬佔一欄：
  上方 → 稱謂（孝男）
  下方 → 姓名（陳億成）
  若有備註 → 姓名下方（適陳）

相同稱謂多人：共用一個稱謂標籤，姓名各自一欄

特殊規則：
  - 護喪妻/杖期夫 永遠排最右
  - 「（族繁不及備載）」放左下角
  - 底部「同 泣 啟」三字等距水平排列
```

---

## 6. OCR Prompt 設計

### 6.1 System Prompt

```
你是一個專業的OCR辨識系統，專門辨識台灣殯葬業的手寫「家屬基本資料表」。
請仔細辨識圖片中的手寫中文字，並輸出結構化 JSON。

注意事項：
1. 人名是最重要的欄位，請特別仔細辨識每個字
2. 表格有兩種版本：
   - 版本A：表頭有「萬安生命」logo
   - 版本B：表頭有「萬安生命事業集團 家屬基本資料 豎靈：」
3. 勾選欄位（☑）請辨識哪個選項被勾選
4. 日期格式為民國年，如「115年4月8日9時6分」
5. 家屬欄位若為空白則不輸出
6. 姓名旁的數字和生肖（如「53龍」）是農曆年次和生肖，請記錄在 note 欄位
```

### 6.2 輸出 JSON Schema

```json
{
  "form_version": "A" | "B",
  "deceased": {
    "name": "陳伯言",
    "gender": "男",
    "age": 101,
    "birth_date": {
      "roc_year": 15, "month": 2, "day": 14,
      "hour": null, "minute": null
    },
    "birth_date_lunar": {
      "year": null, "month": null, "day": null
    },
    "death_date": {
      "roc_year": 115, "month": 4, "day": 8,
      "hour": 9, "minute": 6
    },
    "death_date_lunar": {
      "year": null, "month": null, "day": null
    },
    "address": "新北市...",
    "origin": "本省",
    "religion": "一般信仰",
    "phone": "0913390593",
    "zodiac": "虎",
    "dharma_name": null,
    "death_place": null
  },
  "family_members": [
    {"role": "護喪妻", "name": "藍少文", "note": null},
    {"role": "孝男", "name": "隆昌", "note": null},
    {"role": "孝媳", "name": "胡靜怡", "note": null},
    {"role": "孝女", "name": "蘊蘭", "note": null},
    {"role": "孝孫", "name": "忠澤", "note": null},
    {"role": "孝孫", "name": "忠威", "note": null},
    {"role": "孝孫", "name": "忠恩", "note": null},
    {"role": "孝外孫", "name": "吳函燁", "note": null},
    {"role": "孝外孫", "name": "吳承叡", "note": null}
  ]
}
```

---

## 7. 資料模型

```python
from pydantic import BaseModel
from typing import Optional, List, Literal
from enum import Enum

class Gender(str, Enum):
    MALE = "男"
    FEMALE = "女"

class Religion(str, Enum):
    GENERAL = "一般信仰"
    BUDDHIST = "佛教"
    TAOIST = "佛道"
    CATHOLIC = "天主教"
    CHRISTIAN = "基督教"

class TitleStyle(str, Enum):
    INTIMATE = "intimate"          # 我們最摯愛的父親...先生
    FORMAL_MALE = "formal_male"    # 顯考X公 諱名X 府君
    FORMAL_FEMALE = "formal_female" # 顯姚X媽 聞名X X老夫人
    BUDDHIST = "buddhist"          # 佛力超薦...居士

class DateInfo(BaseModel):
    roc_year: Optional[int] = None
    month: Optional[int] = None
    day: Optional[int] = None
    hour: Optional[int] = None
    minute: Optional[int] = None

class LunarDateInfo(BaseModel):
    year: Optional[int] = None
    month: Optional[int] = None
    day: Optional[int] = None

class FamilyMember(BaseModel):
    role: str            # 孝男、孝女、護喪妻...
    name: str
    note: Optional[str] = None  # 適陳、年次生肖等

class DeceasedInfo(BaseModel):
    """亡者資料 — 由 OCR 辨識填入"""
    name: str
    gender: Gender
    age: int
    birth_date: DateInfo
    birth_date_lunar: Optional[LunarDateInfo] = None
    death_date: DateInfo
    death_date_lunar: Optional[LunarDateInfo] = None
    address: Optional[str] = None
    religion: Religion = Religion.GENERAL
    zodiac: Optional[str] = None
    dharma_name: Optional[str] = None
    contact_phone: Optional[str] = None

class CeremonyInfo(BaseModel):
    """儀式資訊 — 由使用者手動填入（表格上無此資訊）"""
    date: DateInfo
    date_lunar: Optional[LunarDateInfo] = None
    weekday: str                          # 一/二/三...日
    venue_name: str                       # 懷愛館
    venue_hall: str                       # 至仁二廳
    venue_floor: Optional[str] = None     # 景行樓三樓
    venue_address: str                    # 台北市大安區辛亥路三段330號
    family_time: str                      # 七時十分
    public_time: Optional[str] = None     # 八時 (可無)
    after_action: str = "發引火化"         # 火化/土葬/墓安葬
    cremation_place: Optional[str] = None # 富德示範公墓 (可選)
    spirit_hall: Optional[str] = None     # 蓮位堂 F5-02號 (佛教)

class ObituaryRequest(BaseModel):
    """完整訃聞請求 = OCR結果 + 手動填入 + 風格選擇"""
    deceased: DeceasedInfo
    ceremony: CeremonyInfo
    family_members: List[FamilyMember] = []
    title_style: TitleStyle = TitleStyle.INTIMATE
    template_id: str = "mountain_green"
    show_qrcode: bool = False
    decline_gifts: bool = True
    # 女性用：冠夫姓時需要
    husband_surname: Optional[str] = None  # 如「吳」
    maiden_surname: Optional[str] = None   # 如「葉」
```

---

## 8. API 設計

### 8.1 端點

| Method | Path | 功能 | 輸入 | 輸出 |
|--------|------|------|------|------|
| `GET` | `/` | 首頁(上傳) | — | HTML |
| `POST` | `/api/ocr` | OCR辨識 | `multipart: image` | `JSON: OCR結果` |
| `POST` | `/api/preview` | 預覽訃聞 | `JSON: ObituaryRequest` | `image/jpeg` |
| `POST` | `/api/generate` | 產生最終檔案 | `JSON: ObituaryRequest` | `image/jpeg` 或 `application/pdf` |
| `GET` | `/api/templates` | 可用背景模板列表 | — | `JSON: [{id, name, thumbnail}]` |

### 8.2 使用者流程 (Web UI 頁面)

```
Page 1: 上傳 (upload.html)
  ├─ 拖拽/選檔上傳手寫表格照片
  └─ 點擊「開始辨識」→ POST /api/ocr

Page 2: 校正+填寫 (edit.html)
  ├─ 左側：上傳的原始照片（供對照）
  ├─ 右側：OCR 辨識結果的可編輯表單
  │   ├─ 亡者基本資料（預填 OCR 結果）
  │   ├─ 家屬列表（可增刪改）
  │   ├─ ★ 儀式資訊（空白，需手動填入）
  │   │   ├─ 告別式日期 + 星期
  │   │   ├─ 場地名稱 + 廳名 + 地址
  │   │   ├─ 家祭時間 + 公祭時間
  │   │   └─ 後續處理（火化/土葬）
  │   └─ 風格選擇
  │       ├─ 稱謂模式 (intimate/formal/buddhist)
  │       ├─ 背景模板
  │       └─ 懇辭奠儀 / QR Code
  └─ 點擊「預覽」→ POST /api/preview

Page 3: 預覽+下載 (preview.html)
  ├─ 顯示預覽圖片
  ├─ 「返回修改」按鈕
  └─ 「下載 JPG」/「下載 PDF」按鈕 → POST /api/generate
```

---

## 9. 技術架構

### 9.1 技術棧

| 層 | 技術 | 理由 |
|----|------|------|
| OCR | OpenAI GPT-4o-mini Vision | 手寫中文辨識；能理解表格結構語意；成本較低 |
| 資料驗證 | Pydantic v2 | 強型別 + 自動 JSON 序列化 |
| **文案生成** | **OpenAI GPT-4o-mini** | **AI 直接產出訃聞全文，取代 Jinja2 模板** |
| **排版渲染** | **OpenAI GPT-4o-mini + Playwright** | **AI 產出 HTML/CSS 直書排版 → 截圖為圖片** |
| PDF輸出 | img2pdf | 輕量 JPG→PDF |
| Web框架 | Flask | 快速開發 MVP |
| 字型 | 標楷體 `kaiu.ttf` | Windows 內建，訃聞標準字型 |
| 瀏覽器引擎 | Playwright (Chromium) | 精確渲染 CSS vertical-rl 直書排版 |

### 9.2 兩步驟 AI 管線詳細設計

#### Step 1：文案生成 (GPT-4o-mini)

```
輸入：ObituaryRequest (結構化 JSON)
  ├─ 亡者資料 (姓名/性別/年齡/宗教/生卒日期)
  ├─ 儀式資訊 (日期/地點/時間)
  ├─ 家屬列表 (稱謂+姓名)
  └─ 風格設定 (稱謂模式/背景模板)

處理：
  ├─ System Prompt: 定義角色 + 格式要求
  ├─ Few-shot: 附帶 4 套範例 (模板 A/B/C/D)
  └─ 要求輸出 JSON 格式的分段文字

輸出：JSON
  {
    "header": "煙親戚友鄉學寅世",
    "title": "我們最摯愛的父親陳伯言先生，",
    "body_paragraphs": [
      "於中華民國一一五年四月八日祥和寧靜地辭世，",
      "距生於民國十五年二月十四日，走完了一百零一年人生歲月。",
      ...
    ],
    "ceremony_text": "謹擇於民國...【至仁二廳】...",
    "thanks_text": "我們衷心感謝諸位長輩...",
    "family_groups": [
      {"role": "護喪妻", "names": ["藍少文"]},
      {"role": "孝男",   "names": ["陳隆昌"]},
      ...
    ],
    "sign_off": "同 泣 啟",
    "decline_section": "懇辭\n奠儀\n花陣車\n頭奠\n塔儀",
    "bottom_note": "（族繁不及備載）"
  }
```

**Step 1 Prompt 設計重點：**
- 明確要求數字→國字轉換規則（年份逐字、「廿」的使用、「有」字用法）
- 附帶 4 套範例作為 few-shot（模板 A~D 的完整文案）
- 要求回傳 JSON 格式，不要自由格式文字
- 強調稱謂模式選擇邏輯（intimate/formal/buddhist）

#### Step 2：圖片生成 — HTML/CSS 排版 (GPT-4o-mini + Playwright)

```
輸入：Step 1 的 JSON 文字 + 排版規格
  ├─ 圖片尺寸：3508×2480px (A4 橫向 300DPI)
  ├─ 背景模板 ID
  ├─ 字型：標楷體 (kaiu.ttf)
  └─ 版面分區比例（4.2 節定義）

處理：
  ├─ System Prompt: HTML/CSS 排版專家
  ├─ 要求產出完整的單一 HTML 檔案
  ├─ 使用 CSS writing-mode: vertical-rl 實現直書
  ├─ 使用 @font-face 載入標楷體
  └─ 精確控制每個區塊的位置與字號

輸出：完整 HTML 字串
  → Playwright 開啟 HTML
  → 設定 viewport 為 3508×2480
  → 截圖為 PNG → 轉存 JPG/PDF
```

**Step 2 Prompt 設計重點：**
- 提供精確的 CSS 排版規格（字號、間距、顏色、區塊位置）
- 要求使用 `writing-mode: vertical-rl` + `text-orientation: upright`
- 背景圖以 CSS `background-image` 載入
- 產出的 HTML 必須是 self-contained（行內 CSS，無外部依賴）
- 字型透過 `@font-face` 指定本地 `kaiu.ttf` 路徑

#### 管線流程圖

```
ObituaryRequest (JSON)
     │
     ├──→ GPT-4o-mini [Step 1: 文案生成]
     │         │
     │    分段文字 JSON
     │         │
     │         ├──→ GPT-4o-mini [Step 2: HTML 排版]
     │         │         │
     │         │    完整 HTML 字串
     │         │         │
     │         │    Playwright.screenshot()
     │         │         │
     │         │    PNG/JPG (3508×2480)
     │         │         │
     │    ┌────┴────┐
     │    │ 預覽縮圖  │ → /api/preview
     │    │ 完整 JPG  │ → /api/generate?format=jpg
     │    │ PDF      │ → /api/generate?format=pdf
     │    └─────────┘
     │
     └──→ [快取: 相同 payload 不重複生成]
```

### 9.3 成本估算

| 步驟 | 模型 | 預估 Token | 單價 (USD) | 每次成本 |
|------|------|-----------|-----------|----------|
| OCR | GPT-4o-mini (Vision) | ~800 in + ~500 out | $0.15/1M in, $0.60/1M out | ~$0.0004 |
| Step 1 文案 | GPT-4o-mini | ~2000 in + ~800 out | 同上 | ~$0.0008 |
| Step 2 HTML | GPT-4o-mini | ~3000 in + ~2000 out | 同上 | ~$0.0017 |
| **合計** | | | | **~$0.003/份** |

> 每份訃聞約 0.3 美分（約 NT$0.1），成本極低。

### 9.4 備選方案（fallback）

若 GPT-4o-mini 產出的 HTML 排版品質不穩定，可退回到：
- **方案 B**：GPT 僅負責 Step 1 文案，Step 2 改用固定的 HTML 模板 + Jinja2 填值
- **方案 C**：恢復 Pillow 渲染（需修正座標計算邏輯）

---

## 10. 目錄結構

```
Obituary/
├── CLAUDE.md                     # 本文件（系統規格+開發指引）
├── README.md                     # 使用者文件
├── requirements.txt
├── .env.example
├── config.py                     # 全域設定（路徑、字型、尺寸）
├── app.py                        # Flask 主程式 + API 路由
├── main.py                       # CLI 入口（開發測試用）
│
├── input/                        # 📎 開發參考：手寫表格照片
├── output/                       # 📎 開發參考：目標訃聞成品
│
├── models/
│   ├── __init__.py
│   └── obituary.py               # Pydantic 資料模型（第7節）
│
├── ocr/
│   ├── __init__.py
│   ├── engine.py                 # GPT-4o Vision API 呼叫
│   ├── prompts.py                # System/User prompt 模板（第6節）
│   └── validator.py              # 辨識結果驗證（年齡/日期交叉檢查）
│
├── generator/
│   ├── __init__.py
│   ├── text_generator.py         # 主文案生成引擎（第5節邏輯）
│   ├── number_utils.py           # 數字→國字、日期格式化
│   ├── family_sorter.py          # 家屬排序邏輯
│   └── templates/                # Jinja2 文案模板
│       ├── intimate.j2           # 模板A：親暱式
│       ├── formal_male.j2        # 模板C：顯考式
│       ├── formal_female.j2      # 模板D：顯姚式
│       └── buddhist.j2           # 模板B：佛教式
│
├── renderer/
│   ├── __init__.py
│   ├── layout_engine.py          # 中文直書排版（座標計算）
│   ├── compositor.py             # 版面組合（背景+文字+元素）
│   └── pdf_export.py             # JPG → PDF
│
├── assets/
│   ├── fonts/                    # 字型檔
│   ├── backgrounds/              # 背景模板圖片 (3508×2480)
│   └── elements/                 # 裝飾元素（聞字框、邊框等）
│
├── web/
│   ├── static/
│   │   ├── css/style.css
│   │   └── js/app.js
│   └── templates/
│       ├── upload.html
│       ├── edit.html
│       └── preview.html
│
├── tests/
│   ├── test_ocr.py               # 用4份樣本測試辨識結果
│   ├── test_generator.py         # 測試文案生成正確性
│   ├── test_number_utils.py      # 測試數字轉換
│   └── test_renderer.py          # 測試排版輸出
│
└── generated/                    # 生成檔案輸出目錄 (gitignore)
```

---

## 11. MVP 開發計劃

### Phase 1：OCR 辨識 ✅ 已完成

```
輸入：手寫表格 JPG
輸出：結構化 JSON (DeceasedInfo + FamilyMember[])
```

- [x] `models/obituary.py` — Pydantic 模型
- [x] `ocr/prompts.py` — Vision AI prompt
- [x] `ocr/engine.py` — API 呼叫 + JSON 解析
- [x] `ocr/validator.py` — 交叉驗證（年齡 vs 日期差）
- [ ] `tests/test_ocr.py` — 4 份樣本測試

**驗收**：4 份樣本辨識準確率 ≥ 90%

### Phase 2：AI 文案生成 (Step 1) ⭐ 重構中

```
輸入：ObituaryRequest (JSON)
輸出：訃聞分段文字 (JSON)
模型：GPT-4o-mini
```

- [ ] `generator/ai_text_generator.py` — GPT-4o-mini 文案生成（取代舊 rule-based 版本）
- [ ] `generator/prompts.py` — Step 1 System Prompt + Few-shot 範例
- [x] `generator/number_utils.py` — 數字/日期工具（保留，供 prompt 範例參考）
- [x] `generator/family_sorter.py` — 家屬排序（保留，作為前處理）
- [ ] `tests/test_ai_generator.py` — 4 份樣本文案驗證

**驗收**：AI 產出的文案與 4 份參考樣本在措辭、數字轉換、格式上一致

### Phase 3：AI 圖片生成 (Step 2) ⭐ 重構中

```
輸入：Step 1 分段文字 JSON + 背景模板ID + 版面規格
輸出：3508×2480 JPG + PDF
模型：GPT-4o-mini（生成 HTML/CSS）+ Playwright（截圖）
```

- [ ] `renderer/ai_html_generator.py` — GPT-4o-mini 產出 HTML/CSS
- [ ] `renderer/html_renderer.py` — Playwright 截圖引擎
- [x] `renderer/pdf_export.py` — PDF 輸出（保留）
- [ ] `renderer/prompts.py` — Step 2 System Prompt + 排版規格
- [ ] `assets/backgrounds/` — 背景圖（CSS background-image 使用）
- [ ] `tests/test_html_renderer.py` — 視覺比對測試

**驗收**：
  1. 無文字重疊
  2. 中文直書由右至左排列正確
  3. 產出圖片與參考樣本版面一致
  4. 字型為標楷體

### Phase 4：Web 介面 ✅ 已完成（待接新管線）

```
完整使用者流程：上傳 → 校正 → 填寫 → 預覽 → 下載
```

- [x] `app.py` — Flask + API 路由（需更新預覽/生成 API 接新管線）
- [x] `web/templates/upload.html`
- [x] `web/templates/edit.html`
- [x] `web/templates/preview.html`
- [ ] 整合測試：新管線 + Web UI 端到端驗證

---

## 12. 環境設定

### requirements.txt

```
flask>=3.0
pillow>=10.0
pydantic>=2.0
jinja2>=3.1
openai>=1.0
img2pdf>=0.5
python-dotenv>=1.0
qrcode>=7.4
```

### .env

```env
OPENAI_API_KEY=sk-xxxxx
OUTPUT_DIR=./generated
FONT_PATH=C:/Windows/Fonts/kaiu.ttf
```

### 快速啟動

```bash
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env       # 填入 OPENAI_API_KEY

# CLI 測試
python main.py --input input/1_input.jpg --output generated/1_result.jpg

# Web 介面
python app.py                # → http://localhost:5001
```

---

## 13. 開發規範

### 程式碼
- 檔名：`snake_case.py`，類別：`PascalCase`，函數：`snake_case`
- 全部 UTF-8 編碼
- 每個模組有 `__init__.py` 且提供清晰的公開介面

### 中文處理
- 「廿」的使用：21~29 日/月 寫 `廿一`~`廿九`
- 年齡用語：≥60 歲 →「享壽」，<60 歲 →「得年」
- 男性壽終 →「正寢」，女性 →「內寢」
- 「有」的使用：如八十**有**九歲（可選風格）

### 測試
- 每個 Phase 跑 4 份開發樣本的端到端測試
- `test_ocr.py`：辨識 JSON vs 人工標註
- `test_generator.py`：產出文案 vs output 解讀
- `test_renderer.py`：產出圖片人工目視確認

---

## 14. 開發陷阱與踩坑紀錄（Lessons Learned）

> 此章節記錄開發過程中反覆遇到的問題，避免日後重蹈覆轍。

### 14.1 Windows / PowerShell 環境

| 陷阱 | 說明 | 正確做法 |
|------|------|----------|
| **`&&` 語法不支援** | PowerShell 不支援 `&&` 串接指令（Bash 語法），會報 `ParserError` | 使用 `;` 分號串接指令 |
| **console 中文亂碼** | PowerShell 預設用 `cp950` 編碼，Python `print()` 含 emoji（✅❌）會 crash `UnicodeEncodeError` | Python 腳本的終端輸出避免使用 emoji，改用 `[PASS]`/`[FAIL]` 等純 ASCII 標記 |
| **`.env` 檔案編碼** | VS Code 或 PowerShell `Out-File` 可能存成 UTF-8 BOM 或 UTF-16，導致 `python-dotenv` 讀取 API Key 時夾帶隱形字元 | `.env` 一律存為 **ASCII** 或 **UTF-8 without BOM**；金鑰行不加引號、不加註解、不加尾部空格 |

### 14.2 Flask 啟動

| 陷阱 | 說明 | 正確做法 |
|------|------|----------|
| **Port 5000 被佔用** | Windows 上 Port 5000 可能被系統服務佔用（如 Bonjour），報「連線遭拒」 | 預設使用 **Port 5001**（`app.run(port=5001)`） |
| **`use_reloader=True` 在 Windows 崩潰** | Flask Debug 模式的 auto-reloader 在 Windows 上偶爾導致連線中斷 | 使用 `use_reloader=False`：`app.run(debug=True, port=5001, use_reloader=False)` |
| **修改 `.env` 後服務未重啟** | 因關閉了 auto-reloader，修改環境變數、config 或模板後不會自動生效 | 手動重啟：先 `Stop-Process` 殺掉佔用 port 的程序，再重新 `python app.py` |

### 14.3 OpenAI API

| 陷阱 | 說明 | 正確做法 |
|------|------|----------|
| **API Key 格式錯誤** | `.env` 中金鑰後面帶了 `# 註解` 或空格，會被一起當作 key 送出，回報 401 | `.env` 中 API Key 那一行**只有** `OPENAI_API_KEY=sk-proj-...`，不加任何後綴 |
| **模型名稱打錯** | 曾誤用 `gpt-4.1-mini`（不存在），正確名稱有 `gpt-4o`、`gpt-4o-mini` 等 | `config.py` 中用字串常量 `OPENAI_MODEL = "gpt-4o-mini"`，不要使用 list 索引等花式寫法 |
| **新金鑰測試流程** | 直接跑主程式失敗時難以判斷是 key 問題還是程式問題 | 先用 `scratch/check_key.py` 獨立測試金鑰是否有效，確認 ✅ 後再重啟服務 |

### 14.4 前端（瀏覽器端）

| 陷阱 | 說明 | 正確做法 |
|------|------|----------|
| **Blob URL 跨頁失效** | `URL.createObjectURL()` 產生的 blob URL 存入 `sessionStorage`，導航到新頁面後 blob 已被 GC，圖片無法顯示 | **不要跨頁傳 blob URL**。只跨頁傳 JSON payload（`sessionStorage`），目標頁面進入後重新 `fetch()` API 產生新圖 |
| **`<a>.click()` 下載不觸發** | 某些瀏覽器要求 `<a>` 元素必須在 DOM 中才能點擊觸發下載 | 下載前先 `document.body.appendChild(a)`，click 後再 `removeChild(a)` |
| **錯誤處理不足** | 前端 `fetch()` 失敗只用 `alert()` 通知，使用者體驗差 | 頁面內顯示錯誤訊息 + **重試按鈕**，避免使用者需要手動重新整理 |

### 14.5 開發啟動 SOP（供快速參考）

```powershell
# 1. 進入專案目錄
cd d:\codeFactory\Obituary

# 2. 啟動虛擬環境（可選，直接用 venv\Scripts\python 也行）
venv\Scripts\activate

# 3. 測試 API Key 是否有效
python scratch\check_key.py

# 4. 啟動服務
python app.py
# → 瀏覽器開啟 http://127.0.0.1:5001

# 5. 關閉服務
# PowerShell:
$p = (Get-NetTCPConnection -LocalPort 5001 -EA 0).OwningProcess; Stop-Process -Id $p -Force
```
