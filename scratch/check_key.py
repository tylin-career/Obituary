import os
import sys
from dotenv import load_dotenv
from openai import OpenAI

# 載入 .env
load_dotenv()

def test_key():
    raw_key = os.getenv("OPENAI_API_KEY", "")
    
    if not raw_key:
        print("❌ 錯誤：找不到 OPENAI_API_KEY。請檢查 .env 檔案是否正確儲存。")
        return

    # 檢查是否含有空格或註解符號
    if " " in raw_key:
        print(f"⚠️ 警告：金鑰中偵測到空格！這通常會導致辨識失敗。")
    if "#" in raw_key:
        print(f"⚠️ 警告：金鑰中偵測到 '#' 符號！請移除 .env 中的註解文字。")
    
    # 清理後的金鑰（僅用於測試，不儲存回檔案）
    clean_key = raw_key.split("#")[0].strip()
    
    print(f"正在測試金鑰 (前 10 字元: {clean_key[:10]}...)")
    
    client = OpenAI(api_key=clean_key)
    
    try:
        # 使用最便宜的模型做簡單測試
        print("正在嘗試連線到 OpenAI API...")
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=5
        )
        print("✅ 測試成功！此金鑰可以正常使用。")
        print(f"回應內容: {response.choices[0].message.content}")
        
        # 再測試 gpt-4o (本專案使用的模型)
        print("\n正在測試 gpt-4o 權限...")
        client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": "hi"}],
            max_tokens=5
        )
        print("✅ gpt-4o 測試成功！")
        
    except Exception as e:
        print(f"❌ 測試失敗！")
        print(f"錯誤訊息: {str(e)}")
        
        if "insufficient_quota" in str(e):
            print("\n💡 提示：您的 OpenAI 帳戶餘額不足或試用期已過。請前往 platform.openai.com 儲值。")
        elif "invalid_api_key" in str(e):
            print("\n💡 提示：API 金鑰不正確。請重新從 OpenAI 後台複製，並確保中間沒有多餘字元。")

if __name__ == "__main__":
    test_key()
