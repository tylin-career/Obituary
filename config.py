"""全域設定"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).parent
ASSETS_DIR = BASE_DIR / "assets"
GENERATED_DIR = BASE_DIR / "generated"
GENERATED_DIR.mkdir(exist_ok=True)

# OpenAI
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = "gpt-4o-mini"

# 字型
FONT_PATH = os.getenv("FONT_PATH", "C:/Windows/Fonts/kaiu.ttf")

# 圖片輸出規格：A4 橫向 300DPI
OUTPUT_WIDTH = 3508
OUTPUT_HEIGHT = 2480
OUTPUT_DPI = 300

# Flask
SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")
DEBUG = os.getenv("FLASK_DEBUG", "true").lower() == "true"

# 背景模板
TEMPLATES = {
    "mountain_green": {
        "name": "山水（綠色調）",
        "path": ASSETS_DIR / "backgrounds" / "mountain_green.jpg",
    },
    "mountain_warm": {
        "name": "山水（暖色調）",
        "path": ASSETS_DIR / "backgrounds" / "mountain_warm.jpg",
    },
    "lotus_gold": {
        "name": "蓮花（金色邊框）",
        "path": ASSETS_DIR / "backgrounds" / "lotus_gold.jpg",
    },
}
