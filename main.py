"""CLI 入口：單檔測試用"""
import argparse
import json
import logging
import sys
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger(__name__)


def _load_sample(sample_path: str):
    """從 samples/ 目錄的 ground_truth.json 直接建立 ObituaryRequest（跳過 OCR）。"""
    from models import (CeremonyInfo, DeceasedInfo, FamilyMember, ObituaryRequest,
                        DateInfo, TitleStyle, Religion, Gender)

    p = Path(sample_path)
    if not p.exists():
        p = Path("samples") / sample_path
    gt_file = p / "ground_truth.json"
    if not gt_file.exists():
        raise FileNotFoundError(f"找不到 ground_truth.json：{gt_file}")

    with open(gt_file, encoding="utf-8") as f:
        gt = json.load(f)

    # ground_truth.json 用英文 key；模型 enum 用中文值，需映射
    _gender_map = {"male": Gender.MALE, "female": Gender.FEMALE,
                   "男": Gender.MALE, "女": Gender.FEMALE}
    _religion_map = {
        "general": Religion.GENERAL, "buddhist": Religion.BUDDHIST,
        "taoist": Religion.TAOIST, "catholic": Religion.CATHOLIC,
        "christian": Religion.CHRISTIAN,
        "一般信仰": Religion.GENERAL, "佛教": Religion.BUDDHIST,
        "佛道": Religion.TAOIST, "天主教": Religion.CATHOLIC,
        "基督教": Religion.CHRISTIAN,
    }

    d = gt["deceased"]
    deceased = DeceasedInfo(
        name=d["name"],
        gender=_gender_map[d["gender"]],
        age=d["age"],
        birth_date=DateInfo(**d["birth_date"]),
        death_date=DateInfo(**d["death_date"]),
        religion=_religion_map.get(d.get("religion", "general"), Religion.GENERAL),
        dharma_name=d.get("dharma_name"),
        birthplace=d.get("birthplace"),
    )

    c = gt["ceremony"]
    ceremony = CeremonyInfo(
        date=DateInfo(**c["date"]),
        weekday=c["weekday"],
        venue_name=c["venue_name"],
        venue_hall=c["venue_hall"],
        venue_address=c["venue_address"],
        family_time=c.get("family_time", ""),
        public_time=c.get("public_time"),
    )

    members = [FamilyMember(**m) for m in gt.get("family_members", [])]

    style_map = {
        "intimate": TitleStyle.INTIMATE,
        "formal_male": TitleStyle.FORMAL_MALE,
        "formal_female": TitleStyle.FORMAL_FEMALE,
        "buddhist": TitleStyle.BUDDHIST,
    }
    style = style_map.get(gt.get("title_style", "intimate"), TitleStyle.INTIMATE)
    template_id = gt.get("template_id", "mountain_green")

    req = ObituaryRequest(
        deceased=deceased,
        ceremony=ceremony,
        family_members=members,
        title_style=style,
        template_id=template_id,
        husband_surname=gt.get("husband_surname"),
        maiden_surname=gt.get("maiden_surname"),
        decline_gifts=bool(gt.get("decline_gifts", False)),
    )
    return req, template_id


def main():
    parser = argparse.ArgumentParser(description="訃聞自動排版系統 CLI")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", "-i", help="手寫表格圖片路徑（跑 OCR）")
    src.add_argument("--sample", "-s",
                     help="samples/ 目錄下的樣本名稱，例如 001_chen_boyan（跳過 OCR）")
    parser.add_argument("--output", "-o", default="generated/result.jpg",
                        help="輸出路徑 (.jpg/.pdf)")
    parser.add_argument("--json-only", action="store_true",
                        help="只輸出 OCR JSON，不產生圖片（--input 模式才有效）")
    parser.add_argument("--template", default=None,
                        choices=["mountain_green", "mountain_warm", "lotus_gold"],
                        help="背景模板（--sample 模式預設從 ground_truth.json 讀取）")
    parser.add_argument("--path", default="A", choices=["A", "B", "C"],
                        help="渲染管線：A=v3 純 HTML、B=混合、C=全 Nano Banana（實驗）")
    args = parser.parse_args()

    # ── Step 1: 取得 ObituaryRequest ──────────────────────
    if args.sample:
        logger.info("Step 1: 從 ground_truth.json 載入樣本 %s", args.sample)
        req, template_id = _load_sample(args.sample)
        if args.template:
            req.template_id = args.template
            template_id = args.template
        logger.info("樣本載入完成：%s  %s歲  %s",
                    req.deceased.name, req.deceased.age, req.deceased.religion)
    else:
        from ocr import recognize, to_models
        logger.info("Step 1: OCR 辨識 %s", args.input)
        raw_dict, errors, warnings = recognize(args.input)
        if errors:
            for e in errors:
                logger.error("錯誤: %s", e)
        if warnings:
            for w in warnings:
                logger.warning("警告: %s", w)
        if args.json_only:
            print(json.dumps(raw_dict, ensure_ascii=False, indent=2))
            return
        deceased, members = to_models(raw_dict)
        logger.info("辨識完成：%s  %s歲  %s",
                    deceased.name, deceased.age, deceased.religion)
        from models import CeremonyInfo, ObituaryRequest, DateInfo, TitleStyle, Religion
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
        template_id = args.template or "mountain_green"
        req = ObituaryRequest(
            deceased=deceased,
            ceremony=ceremony,
            family_members=members,
            title_style=style,
            template_id=template_id,
        )

    # ── Step 2: 文案生成 ───────────────────────────────────
    from generator import generate_text
    logger.info("Step 2: 文案生成")
    text_data = generate_text(req)
    logger.info("主文段落數: %d，家屬人數: %d",
                len(text_data["body"]), len(text_data["family"]))

    # ── Step 3: 排版渲染 ───────────────────────────────────
    from renderer import save_jpg, save_pdf
    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    path_choice = args.path.upper()
    logger.info("Step 3: 排版渲染（管線: Path %s，模板: %s）", path_choice, template_id)

    try:
        if path_choice == "B":
            from renderer.composite import path_b_render
            img = path_b_render(text_data, template_id, output_path=None)

        elif path_choice == "C":
            from renderer.nano_banana_renderer import generate_full_obituary
            if args.sample:
                sample_dir = (Path(args.sample) if Path(args.sample).exists()
                              else Path("samples") / args.sample)
                ref = sample_dir / "output.jpg"
            else:
                ref = Path("samples") / "001_chen_boyan" / "output.jpg"
            if not ref.exists():
                logger.warning("Path C: 找不到 reference image，改用 Path A")
                from renderer import compose
                img = compose(text_data, template_id)
            else:
                img = generate_full_obituary(text_data, ref, template_id)

        else:
            from renderer import compose
            img = compose(text_data, template_id)

    except OverflowError as e:
        logger.error("[FAIL] 排版溢出（字體縮到最小仍無法塞下）: %s", e)
        sys.exit(2)

    if out.suffix.lower() == ".pdf":
        saved = save_pdf(img, out)
    else:
        saved = save_jpg(img, out)

    logger.info("[DONE] 完成！輸出：%s", saved)


if __name__ == "__main__":
    main()
