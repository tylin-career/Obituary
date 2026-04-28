"""
OCR 辨識率驗收工具

用法:
  python scripts/validate_ocr.py --unit              # validator 單元測試（不呼叫 API）
  python scripts/validate_ocr.py --val               # 跑驗證集（有 ground truth）
  python scripts/validate_ocr.py --test              # 跑測試集（顯示結果，無自動比對）
  python scripts/validate_ocr.py --all               # 驗證集 + 測試集
  python scripts/validate_ocr.py --sample 廖秀秀     # 跑單一樣本
  python scripts/validate_ocr.py --image PATH        # 辨識任意圖片並顯示結果

Dataset split: scripts/dataset.json
  validation = 6 樣本（有 GT，指引 prompt 調整）
  test       = 6 樣本（封存，無 GT，只在重大改動前跑）
"""
import argparse
import io
import json
import sys
from pathlib import Path

# Windows cp950 terminal garbles Chinese; force UTF-8 for all output.
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "buffer"):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ocr.validator import validate_and_fix

# ── Dataset split ──────────────────────────────────────────────────────────────
_DATASET = json.loads((ROOT / "scripts" / "dataset.json").read_text(encoding="utf-8"))
VAL_SET  = _DATASET["validation"]
TEST_SET = _DATASET["test"]

# ── Ground Truth（驗證集專用）──────────────────────────────────────────────────
GROUND_TRUTH = {
    "陳伯言": {
        "label": "陳伯言 (男/101/一般信仰)",
        "deceased": {
            "name": "陳伯言",
            "gender": "男",
            "age": 101,
            "birth_year": 15, "birth_month": 2, "birth_day": 14,
            "death_year": 115, "death_month": 4, "death_day": 8,
            "death_hour": 9, "death_minute": 6,
            "religion": "一般信仰",
        },
        "family": {
            "min_count": 8,
            "must_include": [("護喪妻", "藍少文"), ("孝男", "陳隆昌")],
            "no_surname_mismatch_warn": True,
        },
    },
    "侯權峯": {
        "label": "侯權峯 (男/59/佛教)",
        "deceased": {
            "name": "侯權峯",
            "gender": "男",
            "age": 59,
            "birth_year": 56, "birth_month": 5, "birth_day": 26,
            "death_year": 114, "death_month": 7, "death_day": 22,
            "death_hour": 8, "death_minute": 6,
            "religion": "佛教",
        },
        "family": {
            "min_count": 6,
            "must_include": [("護喪妻", "張湘蓉")],
            "no_surname_mismatch_warn": None,  # 亡者姓名常被誤讀，導致連鎖 surname 警告
        },
    },
    "吳葉麗玲": {
        "label": "吳葉麗玲 (女/90/一般信仰)",
        "deceased": {
            "name": "吳葉麗玲",
            "gender": "女",
            "age": 90,
            "religion": "一般信仰",
        },
        "family": {
            "min_count": 4,
            "must_include": [],
            "no_surname_mismatch_warn": None,
        },
    },
    "陳良雄": {
        "label": "陳良雄 (男/89/一般信仰)",
        "deceased": {
            "name": "陳良雄",
            "gender": "男",
            "age": 89,
            "religion": "一般信仰",
        },
        "family": {
            "min_count": 5,
            "must_include": [],
            "no_surname_mismatch_warn": None,
        },
    },
    "廖秀秀": {
        "label": "廖秀秀 (女/57/一般信仰)",
        "deceased": {
            "name": "廖秀秀",
            "gender": "女",
            "age": 57,
            "death_year": 115, "death_month": 3,
            "death_minute": 41,
            "religion": "一般信仰",
        },
        "family": {
            "min_count": 7,
            "must_include": [("杖期夫", "羅元志"), ("反服母", "廖林來好")],
            "no_surname_mismatch_warn": None,  # 子孫姓羅，亡者姓廖，必然觸發
        },
    },
    "史少華": {
        "label": "史少華 (男/73/一般信仰)",
        "deceased": {
            "name": "史少華",
            "gender": "男",
            "age": 73,
            "death_year": 115, "death_month": 4, "death_day": 10,
            "religion": "一般信仰",
        },
        "family": {
            "min_count": 4,
            "must_include": [],
            "no_surname_mismatch_warn": None,
        },
    },
}


# ── 路徑工具 ───────────────────────────────────────────────────────────────────

def _input_path(name: str) -> Path:
    """{name}_input.jpg（郭建成 用 .png）"""
    ext = "png" if name == "郭建成" else "jpg"
    return ROOT / "input" / f"{name}_input.{ext}"


# ── Validator 單元測試（不呼叫 API）──────────────────────────────────────────

def _unit_tests() -> bool:
    results = []

    # 1a: 全幻覺 → surname_mismatch_deceased 只觸發一次
    mock1a = {
        "deceased": {"name": "廖秀秀", "gender": "女", "age": 57,
                     "birth_date": {"roc_year": 59, "month": 1, "day": 9},
                     "death_date": {"roc_year": 115, "month": 3, "day": 14, "hour": 12, "minute": None},
                     "religion": "一般信仰"},
        "family_members": [
            {"role": "杖期夫", "name": "羅元志", "note": None},
            {"role": "孝男",   "name": "賴盛椎", "note": None},
            {"role": "孝女",   "name": "賴靜",   "note": None},
        ],
    }
    _, _, w1a = validate_and_fix(mock1a)
    pt = [w.split(":")[0] for w in w1a]
    results.append(("surname_mismatch_deceased 觸發", "surname_mismatch_deceased" in pt))
    results.append(("全幻覺不誤報個別 mismatch", "surname_mismatch" not in pt))

    # 1b: 混合 → surname_mismatch 觸發
    mock1b = {
        "deceased": {"name": "廖秀秀", "gender": "女", "age": 57,
                     "birth_date": {"roc_year": 59, "month": 1, "day": 9},
                     "death_date": {"roc_year": 115, "month": 3, "day": 14, "hour": 12, "minute": 41},
                     "religion": "一般信仰"},
        "family_members": [
            {"role": "孝男",   "name": "廖盛椎", "note": None},
            {"role": "孝女",   "name": "廖靜",   "note": None},
            {"role": "孝女婿", "name": "賴志榮", "note": None},
        ],
    }
    _, _, w1b = validate_and_fix(mock1b)
    results.append(("混合幻覺觸發 surname_mismatch", "surname_mismatch" in [w.split(":")[0] for w in w1b]))

    # 2: death_minute_missing
    mock2 = {
        "deceased": {"name": "測試", "gender": "男", "age": 70,
                     "birth_date": {"roc_year": 45, "month": 1, "day": 1},
                     "death_date": {"roc_year": 115, "month": 1, "day": 1, "hour": 10, "minute": None},
                     "religion": "一般信仰"},
        "family_members": [],
    }
    _, _, w2 = validate_and_fix(mock2)
    results.append(("death_minute_missing 偵測", any(w.startswith("death_minute_missing") for w in w2)))

    # 3: 空白家屬過濾
    mock3 = {
        "deceased": {"name": "王大明", "gender": "男", "age": 80,
                     "birth_date": {"roc_year": 35, "month": 6, "day": 1},
                     "death_date": {"roc_year": 115, "month": 6, "day": 1, "hour": 8, "minute": 30},
                     "religion": "一般信仰"},
        "family_members": [
            {"role": "孝男", "name": "王小明", "note": None},
            {"role": "孝女", "name": "",       "note": None},
            {"role": "孝媳", "name": "   ",    "note": None},
        ],
    }
    r3, _, _ = validate_and_fix(mock3)
    results.append(("空白家屬過濾", len(r3["family_members"]) == 1))

    # 4: 正常姓氏無誤報
    mock4 = {
        "deceased": {"name": "陳伯言", "gender": "男", "age": 101,
                     "birth_date": {"roc_year": 15, "month": 2, "day": 14},
                     "death_date": {"roc_year": 115, "month": 4, "day": 8, "hour": 9, "minute": 6},
                     "religion": "一般信仰"},
        "family_members": [
            {"role": "護喪妻", "name": "藍少文", "note": None},
            {"role": "孝男",   "name": "陳隆昌", "note": None},
            {"role": "孝女",   "name": "陳蘊蘭", "note": None},
        ],
    }
    _, _, w4 = validate_and_fix(mock4)
    results.append(("正常姓氏無誤報", not any("surname_mismatch" in w for w in w4)))

    # 5: 9 碼手機觸發警告
    mock5 = {
        "deceased": {"name": "李小華", "gender": "男", "age": 70,
                     "birth_date": {"roc_year": 45, "month": 1, "day": 1},
                     "death_date": {"roc_year": 115, "month": 1, "day": 1, "hour": 8, "minute": 30},
                     "religion": "一般信仰", "contact_phone": "097587866"},
        "family_members": [],
    }
    _, _, w5 = validate_and_fix(mock5)
    results.append(("9 碼手機觸發 phone_digit_count", any(w.startswith("phone_digit_count") for w in w5)))

    # 6: 10 碼手機不觸發
    mock6 = {
        "deceased": {"name": "李小華", "gender": "男", "age": 70,
                     "birth_date": {"roc_year": 45, "month": 1, "day": 1},
                     "death_date": {"roc_year": 115, "month": 1, "day": 1, "hour": 8, "minute": 30},
                     "religion": "一般信仰", "contact_phone": "0975878663"},
        "family_members": [],
    }
    _, _, w6 = validate_and_fix(mock6)
    results.append(("10 碼手機不誤報", not any(w.startswith("phone_digit_count") for w in w6)))

    # 7: 地址過短觸發
    mock7 = {
        "deceased": {"name": "李小華", "gender": "男", "age": 70,
                     "birth_date": {"roc_year": 45, "month": 1, "day": 1},
                     "death_date": {"roc_year": 115, "month": 1, "day": 1, "hour": 8, "minute": 30},
                     "religion": "一般信仰", "address": "中和區6號"},
        "family_members": [],
    }
    _, _, w7 = validate_and_fix(mock7)
    results.append(("過短地址觸發 address_too_short", any(w.startswith("address_too_short") for w in w7)))

    print("\n" + "=" * 55)
    print("  Validator 單元測試")
    print("=" * 55)
    passed = sum(1 for _, ok in results if ok)
    for name, ok in results:
        print(f"  {'[OK]' if ok else '[FAIL]'} {name}")
    print("-" * 55)
    print(f"  {passed}/{len(results)} 通過")
    print("=" * 55)
    return passed == len(results)


# ── 單一驗證集樣本（有 GT）────────────────────────────────────────────────────

def _check_val_sample(name: str) -> bool:
    from ocr.engine import recognize

    gt = GROUND_TRUTH.get(name)
    if not gt:
        print(f"[ERROR] 找不到「{name}」的 ground truth（是否屬於測試集？）")
        return False

    img = _input_path(name)
    if not img.exists():
        print(f"[ERROR] 圖片不存在: {img}")
        return False

    print(f"\n{'=' * 60}")
    print(f"  [VAL] {name}: {gt['label']}")
    print("=" * 60)

    try:
        result, errors, warns = recognize(str(img))
    except Exception as e:
        print(f"  [FAIL] OCR 失敗: {e}")
        return False

    checks = []
    d  = result.get("deceased", {})
    bd = d.get("birth_date", {}) or {}
    dd = d.get("death_date", {}) or {}
    gd = gt["deceased"]
    gf = gt["family"]

    checks.append(("姓名",    d.get("name")     == gd["name"],
                   f"{d.get('name')} ≠ {gd['name']}"))
    checks.append(("性別",    d.get("gender")   == gd["gender"],
                   f"{d.get('gender')} ≠ {gd['gender']}"))
    checks.append(("宗教",    d.get("religion") == gd["religion"],
                   f"{d.get('religion')} ≠ {gd['religion']}"))

    for field, src, label in [
        ("birth_year",  bd, "出生年"),  ("birth_month", bd, "出生月"),
        ("birth_day",   bd, "出生日"),  ("death_year",  dd, "死亡年"),
        ("death_month", dd, "死亡月"),  ("death_day",   dd, "死亡日"),
        ("death_hour",  dd, "死亡時"),  ("death_minute",dd, "死亡分"),
    ]:
        key_map = {
            "birth_year": "roc_year", "birth_month": "month", "birth_day": "day",
            "death_year": "roc_year", "death_month": "month", "death_day": "day",
            "death_hour": "hour",     "death_minute": "minute",
        }
        if field in gd:
            got = src.get(key_map[field])
            checks.append((label, got == gd[field], f"{got} ≠ {gd[field]}"))

    family = result.get("family_members", [])
    checks.append(("家屬數量 >= 下限",
                   len(family) >= gf["min_count"],
                   f"{len(family)} < {gf['min_count']}"))
    for role, nm in gf.get("must_include", []):
        found = any(m.get("role") == role and m.get("name") == nm for m in family)
        checks.append((f"{role}={nm}", found, "未找到"))

    empty = [m for m in family if not m.get("name", "").strip()]
    checks.append(("無空名家屬", len(empty) == 0, f"{len(empty)} 筆空名"))

    if gf["no_surname_mismatch_warn"] is True:
        bad = [w for w in warns if "surname_mismatch" in w]
        checks.append(("姓氏無誤報", len(bad) == 0, str(bad)))

    if errors:
        checks.append(("無嚴重錯誤", False, str(errors)))
    else:
        checks.append(("無嚴重錯誤", True, ""))

    passed = 0
    for label, ok, detail in checks:
        tail = f" ({detail})" if not ok and detail else ""
        print(f"  {'[OK]' if ok else '[FAIL]'} {label}{tail}")
        if ok:
            passed += 1

    if warns:
        print(f"\n  [警告]")
        for w in warns:
            print(f"    - {w}")

    print(f"\n  {passed}/{len(checks)} 通過")
    print("=" * 60)
    return passed == len(checks)


# ── 測試集樣本（無 GT，僅顯示）───────────────────────────────────────────────

def _show_test_sample(name: str):
    from ocr.engine import recognize

    img = _input_path(name)
    if not img.exists():
        print(f"[ERROR] 圖片不存在: {img}")
        return

    print(f"\n{'─' * 60}")
    print(f"  [TEST] {name}")
    print("─" * 60)

    try:
        result, errors, warns = recognize(str(img))
    except Exception as e:
        print(f"  [ERROR] OCR 失敗: {e}")
        return

    d = result.get("deceased", {})
    print(f"  姓名: {d.get('name')}  性別: {d.get('gender')}  年齡: {d.get('age')}")
    print(f"  宗教: {d.get('religion')}  地址: {d.get('address')}")
    bd, dd = d.get("birth_date") or {}, d.get("death_date") or {}
    print(f"  出生: 民國{bd.get('roc_year')}年{bd.get('month')}月{bd.get('day')}日")
    print(f"  往生: 民國{dd.get('roc_year')}年{dd.get('month')}月{dd.get('day')}日 "
          f"{dd.get('hour')}時{dd.get('minute')}分")

    family = result.get("family_members", [])
    print(f"  家屬 ({len(family)} 人):")
    for m in family:
        note = f" ({m['note']})" if m.get("note") else ""
        print(f"    {m.get('role', '?'):8s}  {m.get('name', '?')}{note}")

    if errors:
        print(f"  [錯誤] {errors}")
    if warns:
        print(f"  [警告]")
        for w in warns:
            print(f"    - {w}")


# ── 任意圖片（--image）────────────────────────────────────────────────────────

def _show_image(path: str):
    from ocr.engine import recognize

    print(f"\n辨識: {path}")
    try:
        result, errors, warns = recognize(path)
    except Exception as e:
        print(f"[ERROR] {e}"); return

    d = result.get("deceased", {})
    for k, v in d.items():
        if v is not None:
            print(f"  {k}: {v}")
    print("\n=== 家屬 ===")
    for m in result.get("family_members", []):
        note = f" ({m['note']})" if m.get("note") else ""
        print(f"  {m.get('role','?'):8s}  {m.get('name','?')}{note}")
    if errors: print(f"\n[錯誤] {errors}")
    if warns:
        for w in warns: print(f"  警告: {w}")


# ── 主程式 ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="OCR 辨識率驗收工具")
    parser.add_argument("--unit",   action="store_true", help="Validator 單元測試（不呼叫 API）")
    parser.add_argument("--val",    action="store_true", help="跑驗證集（有 ground truth）")
    parser.add_argument("--test",   action="store_true", help="跑測試集（顯示結果，無自動比對）")
    parser.add_argument("--all",    action="store_true", help="驗證集 + 測試集")
    parser.add_argument("--sample", metavar="NAME",      help="跑單一樣本（填亡者姓名）")
    parser.add_argument("--image",  metavar="PATH",      help="辨識任意圖片")
    args = parser.parse_args()

    if not any(vars(args).values()):
        parser.print_help(); sys.exit(0)

    all_ok = True

    if args.unit:
        all_ok = _unit_tests() and all_ok

    if args.sample:
        name = args.sample
        if name in VAL_SET:
            all_ok = _check_val_sample(name) and all_ok
        elif name in TEST_SET:
            _show_test_sample(name)
        else:
            print(f"[ERROR] 找不到樣本「{name}」，有效名稱：{VAL_SET + TEST_SET}")
            sys.exit(1)

    if args.val or args.all:
        val_results = {}
        for name in VAL_SET:
            ok = _check_val_sample(name)
            val_results[name] = ok
            all_ok = ok and all_ok
        print(f"\n{'=' * 45}")
        print("  驗證集總結")
        print(f"{'=' * 45}")
        for name, ok in val_results.items():
            print(f"  {'[OK]' if ok else '[FAIL]'} {name}: {GROUND_TRUTH[name]['label']}")
        print(f"\n  {sum(val_results.values())}/{len(val_results)} 全通過")
        print(f"{'=' * 45}")

    if args.test or args.all:
        print(f"\n{'=' * 45}")
        print("  測試集（人工驗收，無自動比對）")
        print(f"{'=' * 45}")
        for name in TEST_SET:
            _show_test_sample(name)

    if args.image:
        _show_image(args.image)

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
