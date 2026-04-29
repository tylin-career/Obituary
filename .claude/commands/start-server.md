---
description: 殺 5001 port 上的舊 Flask 程序，重新啟動服務
allowed-tools: Bash(python:*), Bash(powershell:*), Bash(taskkill:*)
---

# /start-server

關掉佔用 port 5001 的程序、重新啟動 Flask。

## Windows (PowerShell)

```powershell
$p = (Get-NetTCPConnection -LocalPort 5001 -EA 0).OwningProcess
if ($p) { Stop-Process -Id $p -Force }
python app.py
```

## macOS / Linux

```bash
lsof -ti:5001 | xargs kill -9 2>/dev/null
python app.py
```

啟動後檢查：
- 開啟 http://127.0.0.1:5001
- 上傳 `input/1_input.jpg` 確認 OCR 流程跑通

## 常見問題

- **Port 5001 仍被佔**：可能有殘留 Python 程序，用 `Get-Process python | Stop-Process` 一次清掉
- **`use_reloader=True` 崩潰**：本專案已預設關閉 reloader（見 `app.py`）
- **API Key 無效**：先跑 `/ocr-test 1` 看 OCR 是否能呼叫
