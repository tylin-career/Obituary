"""OCR 辨識結果驗證與修正"""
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

    # 宗教
    if deceased.get("religion") not in VALID_RELIGIONS:
        warnings.append(f"宗教值 '{deceased.get('religion')}' 不在清單中，設為 '一般信仰'")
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

    if errors:
        logger.error("OCR 驗證錯誤: %s", "; ".join(errors))
    if warnings:
        logger.warning("OCR 驗證警告: %s", "; ".join(warnings))

    return raw, errors, warnings
