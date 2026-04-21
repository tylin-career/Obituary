"""CLI 入口：單檔測試用"""
import argparse
import json
import logging
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="訃聞自動排版系統 CLI")
    parser.add_argument("--input", "-i", required=True, help="手寫表格圖片路徑")
    parser.add_argument("--output", "-o", default="generated/result.jpg", help="輸出路徑 (.jpg/.pdf)")
    parser.add_argument("--json-only", action="store_true", help="只輸出 OCR JSON，不產生圖片")
    parser.add_argument("--template", default="mountain_green",
                        choices=["mountain_green", "mountain_warm", "lotus_gold"])
    args = parser.parse_args()

    # ─── Step 1: OCR ──────────────────────────────────
    from ocr import recognize, to_models
    logger.info("Step 1: OCR 辨識 %s", args.input)
    raw_dict, errors, warnings = recognize(args.input)

    if errors:
        for e in errors: logger.error("錯誤: %s", e)
    if warnings:
        for w in warnings: logger.warning("警告: %s", w)

    if args.json_only:
        print(json.dumps(raw_dict, ensure_ascii=False, indent=2))
        return

    deceased, members = to_models(raw_dict)
    logger.info("辨識完成：%s  %s歲  %s", deceased.name, deceased.age, deceased.religion)

    # ─── Step 2: 使用者需補填儀式資訊（CLI 模式用空值佔位）──
    from models import CeremonyInfo, ObituaryRequest, DateInfo, TitleStyle, Religion

    # CLI 模式：使用示範儀式資訊（實際系統由 Web 表單填寫）
    ceremony = CeremonyInfo(
        date=DateInfo(roc_year=115, month=4, day=20),
        weekday="日",
        venue_name="懷愛館",
        venue_hall="至仁二廳",
        venue_address="台北市大安區辛亥路三段三三○號",
        family_time="七時十分",
        public_time="八時",
    )

    style = TitleStyle.BUDDHIST if deceased.religion == Religion.BUDDHIST else TitleStyle.INTIMATE
    req = ObituaryRequest(
        deceased=deceased,
        ceremony=ceremony,
        family_members=members,
        title_style=style,
        template_id=args.template,
    )

    # ─── Step 3: 文案生成 ──────────────────────────────
    from generator import generate_text
    logger.info("Step 2: 文案生成")
    text_data = generate_text(req)
    logger.info("主文段落數: %d，家屬人數: %d", len(text_data["body"]), len(text_data["family"]))

    # ─── Step 4: 排版渲染 ──────────────────────────────
    from renderer import compose, save_jpg, save_pdf
    logger.info("Step 3: 排版渲染（模板: %s）", args.template)
    img = compose(text_data, args.template)

    out = Path(args.output)
    if out.suffix.lower() == ".pdf":
        saved = save_pdf(img, out)
    else:
        saved = save_jpg(img, out)

    logger.info("✅ 完成！輸出：%s", saved)


if __name__ == "__main__":
    main()
