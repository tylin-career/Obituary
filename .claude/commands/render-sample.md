---
description: 用樣本 n 跑端到端管線（OCR → 文案 → 排版），輸出到 generated/
argument-hint: "[1-4] [template_id?]"
allowed-tools: Bash(python:*), Read
---

# /render-sample

跑完整端到端管線：手寫表格 → OCR → 文案 → HTML 渲染 → JPG。

## 步驟

1. 預設樣本對應的模板：
   - 樣本 1, 4 → `mountain_warm`
   - 樣本 2 → `mountain_warm`（佛教）
   - 樣本 3 → `lotus_gold`（女性 / 蓮花）
2. 執行：
   ```
   python main.py --input input/$1_input.jpg --output generated/$1_result.jpg --template ${2:-mountain_green}
   ```
3. 完成後比對 `generated/$1_result.jpg` 與 `output/$1_output.jpg`
4. 不一致時的常見問題：
   - 直書座標跑掉 → 檢查 `renderer/templates/obituary.html.j2` 的 CSS
   - 中文字型錯誤 → 確認 `assets/fonts/KAIU.TTF` 存在 + Playwright 已安裝
   - 文案措辭錯誤 → 檢查 `generator/text_generator.py`

如果使用者沒指定 n，則跑樣本 1。
