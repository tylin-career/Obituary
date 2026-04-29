---
description: 對開發樣本跑 OCR 並印出結構化 JSON
argument-hint: "[1-4]"
allowed-tools: Bash(python:*), Read
---

# /ocr-test

對 `input/$1_input.jpg` 跑 OCR，列印結構化 JSON 結果，方便檢查辨識率。

## 步驟

1. 先確認 `input/$1_input.jpg` 存在
2. 執行：
   ```
   python main.py --input input/$1_input.jpg --json-only
   ```
3. 對照 `output/$1_output.jpg`（已知正確答案）逐欄檢查：
   - 亡者姓名、年齡、性別、宗教
   - 出生 / 往生日期（含農曆）
   - 家屬列表完整性與稱謂正確性
4. 若有錯誤或落差，建議修改：
   - `ocr/prompts.py`：補充辨識指引
   - `ocr/validator.py`：加交叉驗證規則

如果使用者沒指定 n（$1 為空），則跑樣本 1。
