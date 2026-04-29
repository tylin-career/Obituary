# Hooks

Hooks 設定主檔位於 `.claude/settings.json` 的 `hooks` key。
本目錄存放輔助 script，被 hook 呼叫。

## 內建 hook

### PostToolUse(Edit|Write) — 自動 Python 語法檢查

任何 `.py` 檔被 Edit 或 Write 之後，會自動跑語法檢查，
避免送出有 SyntaxError 的程式碼。

實際指令見 `.claude/settings.json`。

## 自訂 hook

如要新增 hook，編輯 `.claude/settings.json`，例如：

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [
          { "type": "command", "command": "echo 'About to run bash'" }
        ]
      }
    ]
  }
}
```
