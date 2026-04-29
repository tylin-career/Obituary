---
description: 檢查 generator 文案輸出的中文用字正確性
allowed-tools: Read, Bash(python:*)
---

# /lint-text

把 `generator.generate_text()` 對 4 份樣本的輸出，逐項檢查中文用字、措辭、數字格式。

## 檢查清單

### 數字 → 國字（`number_utils.py`）
- [ ] 年份逐字（115 → 一一五，不是「一百一十五」）
- [ ] 月日用標準中文數字（1→一，10→十，11→十一）
- [ ] 21~29 用「廿」（21→廿一，不是「二十一」）
- [ ] 年齡 ≥60 用「享壽」、<60 用「得年」
- [ ] 89 → 八十有九（或八十九，看風格）
- [ ] 100~109 → 一百零N

### 措辭（`text_generator.py`）
- [ ] 男「壽終正寢」、女「壽終內寢」
- [ ] 男配偶用「護喪妻」、女配偶用「杖期夫」
- [ ] 一般「祥和寧靜地辭世」、佛教「緣盡」
- [ ] 一般「同 泣 啟」、佛教「合 泣 啟」
- [ ] 場地用 `【廳名】` 強調

### 家屬排序（`family_sorter.py`）
- [ ] 護喪妻 / 杖期夫排最右（最先）
- [ ] 孝男 → 孝媳 → 孝女 → 孝女婿 順序
- [ ] 孝孫類別：孝孫 → 孝孫媳 → 孝孫女 → 孝孫女婿

## 操作

```
python -c "
from main import *
from generator import generate_text
from models import *
# 對每個樣本跑 generate_text，列印結果並檢查
"
```

或請 `obituary-reviewer` 子代理人進行完整審查。
