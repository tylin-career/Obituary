"""家屬排序與主事人推斷。

ROLE_META 的每筆紀錄包含三個欄位：
  - sort:      family 區的「自然輩分排序」索引（小→先；支援浮點數以插入義子女等）
  - generation: 與亡者的世代偏移
       +2 = 亡者父母輩（反服父/母、反服翁/姑）
       +1 = 與亡者同輩（配偶、胞兄弟姊妹及其配偶）
        0 = 子女輩（孝男/女及其配偶）
       -1 = 孫輩（孝孫/外孫及其配偶）
       -2 = 曾孫輩（孝曾孫/外曾孫等）
     此值控制 family 區「階梯式高度」：generation 越高，欄位越往上頂。
  - chief_priority: 自動推斷主事人時的優先級（小→優先；None = 不可作為主事人）
       依傳統訃聞，配偶最先、其次父母、再來長子女。
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from models import FamilyMember


ROLE_META: Dict[str, Dict[str, object]] = {
    # 配偶 — 同輩（generation +1），最優先主事
    "杖期夫":      {"sort":  0,    "generation": +1, "chief_priority":  1},
    "護喪妻":      {"sort":  1,    "generation": +1, "chief_priority":  1},
    "壽成夫":      {"sort": 50,    "generation": +1, "chief_priority": 90},

    # 亡者父母輩 — 高一輩（白髮人送黑髮人）
    "反服父":      {"sort":  2,    "generation": +2, "chief_priority": 10},
    "反服母":      {"sort":  3,    "generation": +2, "chief_priority": 10},
    "反服翁":      {"sort":  4,    "generation": +2, "chief_priority": 12},
    "反服姑":      {"sort":  5,    "generation": +2, "chief_priority": 12},

    # 子女輩 — 同代（generation 0）
    "孝男":        {"sort":  6,    "generation":  0, "chief_priority": 20},
    "孝媳":        {"sort":  7,    "generation":  0, "chief_priority": 30},
    "孝女":        {"sort":  8,    "generation":  0, "chief_priority": 22},
    "孝女婿":      {"sort":  9,    "generation":  0, "chief_priority": 32},

    # 義子女 — 同代（generation 0），排在孝女婿之後
    "義子":        {"sort":  9.1,  "generation":  0, "chief_priority": None},
    "義媳":        {"sort":  9.2,  "generation":  0, "chief_priority": None},
    "義女":        {"sort":  9.3,  "generation":  0, "chief_priority": None},
    "義女婿":      {"sort":  9.4,  "generation":  0, "chief_priority": None},

    # 孫輩 — generation -1
    "孝孫":        {"sort": 10,    "generation": -1, "chief_priority": 40},
    "孝孫媳":      {"sort": 11,    "generation": -1, "chief_priority": 50},
    "孝孫女":      {"sort": 12,    "generation": -1, "chief_priority": 42},
    "孝孫女婿":    {"sort": 13,    "generation": -1, "chief_priority": 52},
    "孝外孫":      {"sort": 14,    "generation": -1, "chief_priority": 44},
    "孝外孫媳":    {"sort": 15,    "generation": -1, "chief_priority": 54},
    "孝外孫女":    {"sort": 16,    "generation": -1, "chief_priority": 46},
    "孝外孫婿":    {"sort": 17,    "generation": -1, "chief_priority": 56},

    # 義孫輩 — generation -1，排在孝外孫婿之後
    "義孫":        {"sort": 17.1,  "generation": -1, "chief_priority": None},
    "義孫媳":      {"sort": 17.2,  "generation": -1, "chief_priority": None},
    "義孫女":      {"sort": 17.3,  "generation": -1, "chief_priority": None},
    "義孫女婿":    {"sort": 17.4,  "generation": -1, "chief_priority": None},

    # 曾孫輩 — generation -2
    "孝曾孫":      {"sort": 18,    "generation": -2, "chief_priority": None},
    "孝曾孫女":    {"sort": 19,    "generation": -2, "chief_priority": None},
    "孝曾外孫":    {"sort": 20,    "generation": -2, "chief_priority": None},
    "孝曾外孫女":  {"sort": 21,    "generation": -2, "chief_priority": None},
    "孝外曾孫":    {"sort": 22,    "generation": -2, "chief_priority": None},
    "孝外曾孫女":  {"sort": 23,    "generation": -2, "chief_priority": None},

    # 兄弟姊妹及其配偶 — 同輩，主事優先級低於配偶/父母/子女
    "胞兄":        {"sort": 30,    "generation": +1, "chief_priority": 60},
    "胞兄嫂":      {"sort": 31,    "generation": +1, "chief_priority": 70},
    "胞弟":        {"sort": 32,    "generation": +1, "chief_priority": 62},
    "胞弟媳":      {"sort": 33,    "generation": +1, "chief_priority": 72},
    "胞姊":        {"sort": 34,    "generation": +1, "chief_priority": 64},
    "胞姊夫":      {"sort": 35,    "generation": +1, "chief_priority": 74},
    "胞妹":        {"sort": 36,    "generation": +1, "chief_priority": 66},
    "胞妹婿":      {"sort": 37,    "generation": +1, "chief_priority": 76},
}


def _get_meta(role: str) -> Dict[str, object]:
    """取得 role 的 metadata；未知 role 回傳保守預設值。"""
    return ROLE_META.get(role, {"sort": 999, "generation": 0, "chief_priority": None})


def get_generation(role: str) -> int:
    """取得 role 對應的世代偏移；未知 role 回傳 0。"""
    return int(_get_meta(role).get("generation", 0))


def sort_family(members: List[FamilyMember]) -> List[FamilyMember]:
    """依輩分順序排序家屬列表（不考慮主事人）。"""
    return sorted(members, key=lambda m: float(_get_meta(m.role).get("sort", 999)))


def infer_chief_mourner(
    members: List[FamilyMember],
    explicit_role: Optional[str] = None,
) -> Optional[FamilyMember]:
    """挑出主事人。

    Args:
        members: 家屬列表。
        explicit_role: user 在 ObituaryRequest 顯式指定的稱謂（如「孝男」）。
                       若指定且 members 中存在該 role，回傳該 role 第一位。

    Returns:
        主事人（FamilyMember），或 None（家屬列表為空時）。

    推斷邏輯：
      1. 若 explicit_role 有指定且能在 members 中找到，回傳該成員（第一筆）
      2. 否則依 ROLE_META.chief_priority 升冪挑出可作為主事人者
      3. 若全員 chief_priority 皆為 None（如全員只有曾孫），仍回傳 sort 最小者
    """
    if not members:
        return None

    if explicit_role:
        for m in members:
            if m.role == explicit_role:
                return m

    candidates: List[Tuple[int, int, FamilyMember]] = []
    for idx, m in enumerate(members):
        meta = _get_meta(m.role)
        cp = meta.get("chief_priority")
        if cp is None:
            continue
        candidates.append((int(cp), idx, m))

    if candidates:
        candidates.sort(key=lambda t: (t[0], t[1]))
        return candidates[0][2]

    return sort_family(members)[0]


def strip_family_surname(full_name: str, deceased_surname: str) -> str:
    """親暱式去姓：將與亡者同姓的直系子孫姓名去掉前綴姓氏，只保留名。

    Examples:
        strip_family_surname("陳柏言", "陳") → "柏言"
        strip_family_surname("吳函暉", "陳") → "吳函暉"  # 姓不同，不去
        strip_family_surname("胡軒怡", "陳") → "胡軒怡"  # 孝媳外姓，呼叫端不套用此函式

    Note:
        僅供 title_style=intimate 且稱謂屬直系子孫時使用。
        複姓（歐陽、司馬…）：deceased_surname 傳入完整複姓時亦能正確去姓。
    """
    if deceased_surname and full_name.startswith(deceased_surname):
        stripped = full_name[len(deceased_surname):]
        # 防止去姓後剩空字串（極端：亡者姓「陳」、子名剛好也叫「陳」）
        return stripped if stripped else full_name
    return full_name


def arrange_family(
    members: List[FamilyMember],
    chief: Optional[FamilyMember] = None,
) -> List[FamilyMember]:
    """把主事人排到第一位（vertical-rl 下顯示為最右欄），其餘依輩分排序。

    Args:
        members: 家屬列表。
        chief:   主事人；若為 None 不做特別調整，純粹依輩分排序。

    Returns:
        重排後的列表。
    """
    base = sort_family(members)
    if not chief:
        return base

    # 把 chief 抽出放第一位；其餘維持排序順序
    rest = [m for m in base if not (m.role == chief.role and m.name == chief.name)]
    return [chief] + rest
