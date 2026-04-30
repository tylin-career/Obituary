"""全域設定"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── 路徑 ──────────────────────────────────────────────
BASE_DIR = Path(__file__).parent
ASSETS_DIR = BASE_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
BACKGROUNDS_DIR = ASSETS_DIR / "backgrounds"
RENDERER_TEMPLATES_DIR = BASE_DIR / "renderer" / "templates"
GENERATED_DIR = BASE_DIR / "generated"
UPLOADS_DIR = GENERATED_DIR / "uploads"

GENERATED_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)

# ── OpenAI（文案生成 + OCR fallback）────────────────────
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = "gpt-4o-mini"

# ── Google Gemini（主要 OCR 引擎）────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_OCR_MODEL = "gemini-2.5-flash"

# ── 字型 ──────────────────────────────────────────────
_BUNDLED_FONT = FONTS_DIR / "KAIU.TTF"
FONT_PATH = str(_BUNDLED_FONT) if _BUNDLED_FONT.exists() \
    else os.getenv("FONT_PATH", "C:/Windows/Fonts/kaiu.ttf")

# ── 圖片輸出規格：A4 橫向 300DPI ─────────────────────
OUTPUT_WIDTH = 3508
OUTPUT_HEIGHT = 2480
OUTPUT_DPI = 300

# 預覽用尺寸
PREVIEW_WIDTH = 1754
PREVIEW_HEIGHT = 1240

# ── Flask ─────────────────────────────────────────────
SECRET_KEY = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")
DEBUG = os.getenv("FLASK_DEBUG", "true").lower() == "true"
PORT = int(os.getenv("FLASK_PORT", "5001"))

# ── 渲染管線選擇 ──────────────────────────────────────
RENDER_BACKEND = os.getenv("RENDER_BACKEND", "html").lower()

# ── 字級規格（pt，依 CLAUDE.md 4.3；由 _pt_to_px 轉 px @300DPI）──
FS_HEADER      = 32   # 訃告對象：28 → 32，對齊範例量感
FS_WEN         = 80   # 聞字：62 → 90 → 80（90pt≈375px 超出 clamp max，縮回 80pt≈333px）
FS_SUBTITLE_AI = 64
FS_SUBTITLE    = 28
FS_TITLE       = 28
FS_BODY        = 26
FS_HALL        = 30
FS_FAMILY_ROLE = 16   # 稱謂：20 → 16（家屬區下移 + 縮字）
FS_FAMILY_NAME = 22   # 家屬姓名：30 → 22（autofit 起手）
FS_FAMILY_NOTE = 14   # 保留常數（不再渲染，供日後擴充）
FS_SIGNOFF     = 30   # 同泣啟：28 → 30
FS_DECLINE     = 18
FS_BOTTOM_NOTE = 14
FS_BODY_MIN    = 14   # 主文 autofit 下限：20 → 14（方案 A 後 body 高度減半，需更多縮放空間）
FS_BODY_MAX    = 30   # 主文 autofit 上限：27 → 30
FS_FAMILY_NAME_MIN = 12   # autofit 下限：18 → 14 → 12（方案 A 後家屬高度縮小，需更激進縮放）
FS_FAMILY_NAME_MAX = 24   # autofit 上限：30 → 24

# ── 背景模板 ──────────────────────────────────────────
TEMPLATES = {
    "mountain_green": {
        "name": "山水（綠色調）",
        "path": BACKGROUNDS_DIR / "mountain_green.jpg",
        "tone": "general",
    },
    "mountain_warm": {
        "name": "山水（暖色調）",
        "path": BACKGROUNDS_DIR / "mountain_warm.jpg",
        "tone": "general",
    },
    "lotus_gold": {
        "name": "蓮花（金色邊框）",
        "path": BACKGROUNDS_DIR / "lotus_gold.jpg",
        "tone": "buddhist_or_female",
    },
}
