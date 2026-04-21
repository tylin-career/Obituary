"""家屬排序：依輩分規定的順序排列"""
from typing import List
from models import FamilyMember

# 依訃聞慣例的輩分排序優先順序
ROLE_ORDER = [
    "杖期夫",
    "護喪妻",
    "反服父", "反服母",
    "反服翁", "反服姑",
    "孝男", "孝媳",
    "孝女", "孝女婿",
    "孝孫", "孝孫媳",
    "孝孫女", "孝孫女婿",
    "孝外孫", "孝外孫媳",
    "孝外孫女", "孝外孫婿",
    "孝曾孫", "孝曾孫女",
    "孝曾外孫", "孝曾外孫女",
    "孝外曾孫", "孝外曾孫女",
    "胞兄", "胞兄嫂",
    "胞弟", "胞弟媳",
    "胞姊", "胞姊夫",
    "胞妹", "胞妹婿",
    "壽成夫",
]

_ROLE_PRIORITY = {role: i for i, role in enumerate(ROLE_ORDER)}


def sort_family(members: List[FamilyMember]) -> List[FamilyMember]:
    """依輩分順序排序家屬列表"""
    return sorted(
        members,
        key=lambda m: _ROLE_PRIORITY.get(m.role, 999)
    )
