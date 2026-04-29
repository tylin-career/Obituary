---
description: 建立新背景模板的設定樣板
argument-hint: "<template_id> <顯示名稱>"
allowed-tools: Read, Edit, Write
---

# /new-template

新增一組訃聞背景模板。

## 步驟

1. 確認 `assets/backgrounds/$1.jpg` 已準備好（3508×2480 px、A4 橫向）
2. 在 `config.py` 的 `TEMPLATES` dict 加入：
   ```python
   "$1": {
       "name": "$2",
       "path": BACKGROUNDS_DIR / "$1.jpg",
       "tone": "general",  # 或 "buddhist_or_female"
   },
   ```
3. 對 4 份開發樣本逐一試套此模板，確認文字顏色 / 對比度足夠
4. 若需要特殊字色，於 `renderer/templates/obituary.html.j2`
   針對該 `template_id` 加入 conditional CSS

## 命名建議

- 山水 / 自然系：`mountain_*`、`river_*`、`bamboo_*`
- 蓮花 / 佛教系：`lotus_*`、`buddhist_*`
- 邊框系：`*_gold`、`*_silver`
