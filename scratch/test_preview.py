"""
驗證流程：
  Step 1 - 文案生成 (不需 API)
  Step 2 - 排版渲染 (不需 API，只需字型)
  Step 3 - 預覽 API 呼叫 (POST /api/preview)
  Step 4 - 輸出診斷報告
"""
import sys, os, json, requests
from pathlib import Path

# ─── 設定 ─────────────────────────────────────────────────
sys.path.insert(0, str(Path(__file__).parent.parent))
os.chdir(Path(__file__).parent.parent)

from dotenv import load_dotenv
load_dotenv()

BASE_URL = "http://127.0.0.1:5001"
OUTPUT_DIR = Path("generated")
OUTPUT_DIR.mkdir(exist_ok=True)

PASS = "[PASS]"
FAIL = "[FAIL]"
WARN = "[WARN]"

results = []

# ─── 測試資料（使用範例數據，不需要 OCR）──────────────────
TEST_PAYLOAD = {
    "deceased": {
        "name": "王大明",
        "gender": "男",
        "age": 82,
        "religion": "一般信仰",
        "birth_date": {"roc_year": 33, "month": 5, "day": 10},
        "death_date": {"roc_year": 115, "month": 4, "day": 8, "hour": 9, "minute": 6},
        "death_date_lunar": {"year": 115, "month": 3, "day": 11},
        "address": "台北市中正區忠孝東路一段1號",
        "zodiac": "蛇",
    },
    "ceremony": {
        "date": {"roc_year": 115, "month": 4, "day": 20},
        "weekday": "日",
        "venue_name": "懷愛館",
        "venue_hall": "至仁二廳",
        "venue_floor": "景行樓三樓",
        "venue_address": "台北市大安區辛亥路三段三三○號",
        "family_time": "七時十分",
        "public_time": "八時",
        "after_action": "發引火化",
    },
    "family_members": [
        {"role": "護喪妻", "name": "李美華", "note": None},
        {"role": "孝男", "name": "王志明", "note": None},
        {"role": "孝媳", "name": "陳淑芬", "note": None},
        {"role": "孝女", "name": "王淑貞", "note": None},
    ],
    "title_style": "intimate",
    "template_id": "mountain_green",
    "show_qrcode": False,
    "decline_gifts": True,
}


def check(name, ok, detail=""):
    tag = PASS if ok else FAIL
    print(f"{tag} {name}" + (f": {detail}" if detail else ""))
    results.append((tag, name, detail))
    return ok


# ══ Step 1：文案生成 ══════════════════════════════════════
print("\n══ Step 1：文案生成測試 ══════════════════════")
try:
    from models import ObituaryRequest
    from generator import generate_text

    req = ObituaryRequest(**TEST_PAYLOAD)
    text_data = generate_text(req)

    check("ObituaryRequest 建立", True)
    check("generate_text 回傳 title",  bool(text_data.get("title")),
          text_data.get("title",""))
    check("generate_text 回傳 body",   len(text_data.get("body",[])) > 0,
          f"{len(text_data.get('body',[]))} 段")
    check("generate_text 回傳 family", len(text_data.get("family",[])) > 0,
          f"{len(text_data.get('family',[]))} 人")
    print(f"  標題: {text_data['title']}")
    print(f"  首段: {text_data['body'][0][:40]}…")
except Exception as e:
    check("文案生成", False, str(e))


# ══ Step 2：渲染測試 ══════════════════════════════════════
print("\n══ Step 2：排版渲染測試 ══════════════════════")
try:
    import config
    from renderer import compose, save_jpg

    font_ok = Path(config.FONT_PATH).exists()
    check("字型檔案存在", font_ok, config.FONT_PATH)
    if not font_ok:
        print(f"  {WARN} 字型不存在，將使用 Pillow 預設字型（中文可能無法顯示）")

    img = compose(text_data, "mountain_green")
    check("compose() 執行成功", img is not None)
    check("圖片尺寸正確",
          img.size == (config.OUTPUT_WIDTH, config.OUTPUT_HEIGHT),
          f"{img.size}")

    out = OUTPUT_DIR / "test_preview_render.jpg"
    save_jpg(img, out)
    check("JPG 儲存成功", out.exists(), str(out))
    print(f"  輸出檔案: {out} ({out.stat().st_size//1024} KB)")

except Exception as e:
    check("排版渲染", False, str(e))
    import traceback; traceback.print_exc()


# ══ Step 3：API 端點測試 ══════════════════════════════════
print("\n══ Step 3：預覽 API 端點測試 ══════════════")

# 3a. 伺服器連線
try:
    r = requests.get(BASE_URL, timeout=5)
    check("伺服器回應 /", r.status_code == 200, f"HTTP {r.status_code}")
except Exception as e:
    check("伺服器連線", False, f"無法連線 {BASE_URL}: {e}")
    print(f"\n{WARN} 請先執行: venv\\Scripts\\python app.py")
    sys.exit(1)

# 3b. POST /api/preview
try:
    r = requests.post(
        f"{BASE_URL}/api/preview",
        json=TEST_PAYLOAD,
        timeout=30,
    )
    content_type = r.headers.get("Content-Type", "")
    check("POST /api/preview 回應 200", r.status_code == 200,
          f"HTTP {r.status_code}, Content-Type: {content_type}")

    if r.status_code == 200:
        check("回傳 image/jpeg", "image/jpeg" in content_type, content_type)
        check("圖片大小 > 10KB", len(r.content) > 10*1024,
              f"{len(r.content)//1024} KB")

        # 儲存縮圖
        thumb = OUTPUT_DIR / "test_preview_thumb.jpg"
        thumb.write_bytes(r.content)
        check("縮圖儲存成功", thumb.exists(), str(thumb))
        print(f"  縮圖檔案: {thumb} ({len(r.content)//1024} KB)")
    else:
        try:
            err = r.json()
            print(f"  錯誤原因: {err.get('error', r.text[:200])}")
        except Exception:
            print(f"  回應內容: {r.text[:200]}")

except Exception as e:
    check("POST /api/preview", False, str(e))
    import traceback; traceback.print_exc()

# 3c. POST /api/generate (JPG)
try:
    r = requests.post(
        f"{BASE_URL}/api/generate?format=jpg",
        json=TEST_PAYLOAD,
        timeout=30,
    )
    check("POST /api/generate?format=jpg 回應 200", r.status_code == 200,
          f"HTTP {r.status_code}")
    if r.status_code == 200:
        out = OUTPUT_DIR / "test_generate.jpg"
        out.write_bytes(r.content)
        check("完整 JPG 大小 > 200KB", len(r.content) > 200*1024,
              f"{len(r.content)//1024} KB")
        print(f"  完整 JPG: {out} ({len(r.content)//1024} KB)")
except Exception as e:
    check("POST /api/generate", False, str(e))


# ══ 結果摘要 ══════════════════════════════════════════════
print("\n══ 驗證結果摘要 ══════════════════════════════")
passed = sum(1 for r in results if r[0] == PASS)
failed = sum(1 for r in results if r[0] == FAIL)
total = len(results)
print(f"通過: {passed}/{total}  失敗: {failed}/{total}")

if failed == 0:
    print("\n✅ 所有驗證通過！預覽功能正常。")
    print(f"   請在瀏覽器開啟 {BASE_URL} 進行完整流程測試")
    print(f"   或直接查看生成的測試圖: generated/test_preview_render.jpg")
else:
    print("\n❌ 有驗證項目失敗，請查看上方錯誤訊息。")
    for tag, name, detail in results:
        if tag == FAIL:
            print(f"  - {name}: {detail}")
