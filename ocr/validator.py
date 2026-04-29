"""OCR 辨識結果驗證與修正"""
import re
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)

# 合法的家屬稱謂集合
VALID_ROLES = {
    "杖期夫", "護喪妻",
    "反服父", "反服母", "反服翁", "反服姑",
    "孝男", "孝媳", "孝女", "孝女婿",
    "孝孫", "孝孫媳", "孝孫女", "孝孫女婿",
    "孝外孫", "孝外孫媳", "孝外孫女", "孝外孫婿",
    "孝曾孫", "孝曾孫女", "孝曾外孫", "孝曾外孫女",
    "孝外曾孫", "孝外曾孫女",
    "胞兄", "胞兄嫂", "胞弟", "胞弟媳",
    "胞姊", "胞姊夫", "胞妹", "胞妹婿",
    "壽成夫",
    "義子", "義媳", "義女", "義女婿",
    "義孫", "義孫媳", "義孫女", "義孫女婿",
}

VALID_RELIGIONS = {"一般信仰", "佛教", "佛道", "天主教", "基督教"}
VALID_GENDERS = {"男", "女"}


def validate_and_fix(raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    驗證並修正 OCR 辨識結果。
    回傳修正後的 dict（仍為 raw dict，由 engine.py 轉為 Pydantic 模型）。
    """
    errors = []
    warnings = []

    # ── 亡者基本資料 ──────────────────────────────────
    deceased = raw.get("deceased", {})

    # 姓名
    if not deceased.get("name"):
        errors.append("亡者姓名缺失")

    # 性別
    if deceased.get("gender") not in VALID_GENDERS:
        warnings.append(f"性別值 '{deceased.get('gender')}' 不合法，設為 '男'")
        deceased["gender"] = "男"

    # 年齡
    age = deceased.get("age")
    if not isinstance(age, int) or age <= 0 or age > 130:
        warnings.append(f"年齡 '{age}' 異常，請確認")

    # 宗教（先做常見異體正規化）
    _RELIGION_ALIAS = {"佛道教": "佛道", "道教": "佛道", "一般": "一般信仰"}
    religion = deceased.get("religion") or ""
    if religion in _RELIGION_ALIAS:
        deceased["religion"] = religion = _RELIGION_ALIAS[religion]
    if religion not in VALID_RELIGIONS:
        warnings.append(f"宗教值 '{religion}' 不在清單中，設為 '一般信仰'")
        deceased["religion"] = "一般信仰"

    # 出生/往生日期交叉驗證
    birth = deceased.get("birth_date", {})
    death = deceased.get("death_date", {})
    if birth.get("roc_year") and death.get("roc_year"):
        calc_age = death["roc_year"] - birth["roc_year"]
        if abs(calc_age - (age or 0)) > 2:
            warnings.append(
                f"年齡 {age} 與出生/往生年計算差異 ({calc_age}) 超過 2 年，請確認"
            )

    # 死亡時間分鐘缺失
    if death.get("hour") is not None and death.get("minute") is None:
        warnings.append("death_minute_missing:死亡時間缺少分鐘數，請確認")

    # 電話號碼位數
    phone = deceased.get("contact_phone") or ""
    if phone:
        digits_only = re.sub(r"\D", "", phone)
        if digits_only.startswith("09") and len(digits_only) != 10:
            warnings.append(
                f"phone_digit_count:手機號碼應為 10 碼，目前辨識為 {len(digits_only)} 碼"
                f"（{phone}），請確認"
            )
        elif not digits_only.startswith("09") and len(digits_only) not in (8, 9, 10):
            warnings.append(
                f"phone_digit_count:電話號碼位數（{len(digits_only)} 碼）異常，請確認"
            )

    # 地址過短
    address = deceased.get("address") or ""
    if address and len(address) < 8:
        warnings.append(
            f"address_too_short:地址「{address}」可能辨識不完整（少於 8 字），請確認"
        )

    # ── 家屬 ──────────────────────────────────────────
    family = raw.get("family_members", [])
    cleaned_family = []
    for member in family:
        role = member.get("role", "")
        name = member.get("name", "")
        if not name or name.strip() == "":
            continue  # 跳過空名欄位
        if role not in VALID_ROLES:
            warnings.append(f"家屬稱謂 '{role}' 不在標準清單，仍保留")
        cleaned_family.append(member)

    raw["deceased"] = deceased
    raw["family_members"] = cleaned_family

    # 姓氏一致性檢查（在 cleaned_family 確定後執行）
    warnings.extend(_check_surname_consistency(deceased, cleaned_family))

    if errors:
        logger.error("OCR 驗證錯誤: %s", "; ".join(errors))
    if warnings:
        logger.warning("OCR 驗證警告: %s", "; ".join(warnings))

    return raw, errors, warnings


# 父系直系子孫：與亡者同姓。
# 排除：媳/婿（婚入異姓）、外孫系（隨父姓非亡者姓）。
_DESCENDANT_ROLES = {
    "孝男", "孝女",
    "孝孫", "孝孫女",
    "孝曾孫", "孝曾孫女",
}


def _check_surname_consistency(deceased: dict, family: list) -> list:
    """
    若多數子孫輩共享同一姓氏，而某些成員姓氏不同，產生 warning。
    warning 格式以 'surname_mismatch:' 開頭，供前端高亮對應家屬列。
    """
    deceased_surname = (deceased.get("name") or "")[:1]
    descendants = [
        m for m in family
        if m.get("role", "") in _DESCENDANT_ROLES and len(m.get("name", "")) >= 1
    ]
    if len(descendants) < 2:
        return []

    surnames = [m["name"][0] for m in descendants]
    most_common = max(set(surnames), key=surnames.count)
    # 需要至少 2 人同姓才觸發
    if surnames.count(most_common) < 2:
        return []

    result = []
    for m in descendants:
        if m["name"][0] != most_common:
            result.append(
                f"surname_mismatch:{m['role']} {m['name']}:子孫輩多數姓「{most_common}」，此欄姓氏不同，請確認"
            )
    # 若亡者姓氏也與多數不同，加提示（可能整批辨識錯誤）
    if deceased_surname and deceased_surname != most_common:
        result.insert(0,
            f"surname_mismatch_deceased:亡者姓「{deceased_surname}」與多數子孫姓「{most_common}」不同，"
            "可能為亡者姓名辨識錯誤，請核對"
        )
    return result
