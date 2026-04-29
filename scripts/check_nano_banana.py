"""Stage 0 驗證：確認 Gemini API 連線與 image generation 可用"""
import os, sys, base64, io
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

def main():
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        print("[FAIL] GEMINI_API_KEY 未設定，請在 .env 加入")
        sys.exit(1)
    print(f"[INFO] GEMINI_API_KEY 存在，長度 {len(key)}")

    try:
        from google import genai
        from google.genai import types
    except ImportError:
        print("[FAIL] google-genai 未安裝：pip install google-genai")
        sys.exit(1)

    client = genai.Client(api_key=key)

    # 列出可用模型
    print("[INFO] 列出可用模型...")
    models = [m.name for m in client.models.list()]
    image_models = [m for m in models if "image" in m or "imagen" in m]
    flash_models  = [m for m in models if "flash" in m]
    print(f"[INFO] image-generation 相關模型: {image_models[:5]}")
    print(f"[INFO] flash 相關模型: {flash_models[:5]}")

    # 小圖測試（128×128，節省成本）
    print("[INFO] 發送小圖生成測試...")
    response = client.models.generate_images(
        model="imagen-3.0-generate-001",   # 正確模型名稱
        prompt="A small blank white square. No text.",
        config=types.GenerateImagesConfig(
            number_of_images=1,
            aspect_ratio="1:1",
        ),
    )
    if response.generated_images:
        img_data = response.generated_images[0].image.image_bytes
        print(f"[PASS] 圖片生成成功，size={len(img_data)} bytes")
        # 存到 generated/ 確認可開啟
        out = Path("generated/check_nano_banana_test.jpg")
        out.write_bytes(img_data)
        print(f"[PASS] 已儲存到 {out}，請目視確認")
    else:
        print("[FAIL] 無圖片回傳")
        sys.exit(1)

if __name__ == "__main__":
    main()
