"""
tests/test_generator.py
=======================
generator 子模組的單元測試（純函數，無需 Playwright / API key）。

執行方式：
    pytest tests/test_generator.py -v
"""
import sys
from pathlib import Path

# 確保專案根目錄在 import 路徑
sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest
from generator.number_utils import (
    digits_to_chinese,
    number_to_chinese,
    age_to_chinese,
    age_term,
    format_roc_date,
    format_time,
)
from generator.family_sorter import sort_family
from models import FamilyMember


# ─────────────────────────────────────────────
# number_utils — digits_to_chinese（年份逐字）
# ─────────────────────────────────────────────

class TestDigitsToChinese:
    def test_three_digits(self):
        assert digits_to_chinese(115) == "一一五"

    def test_four_digits(self):
        assert digits_to_chinese(2026) == "二〇二六"

    def test_single_digit(self):
        assert digits_to_chinese(9) == "九"

    def test_zero(self):
        assert digits_to_chinese(100) == "一〇〇"


# ─────────────────────────────────────────────
# number_utils — number_to_chinese（月日時分）
# ─────────────────────────────────────────────

class TestNumberToChinese:
    @pytest.mark.parametrize("n,expected", [
        (1, "一"),
        (9, "九"),
        (10, "十"),
        (11, "十一"),
        (19, "十九"),
        (20, "二十"),
        (21, "廿一"),
        (25, "廿五"),
        (29, "廿九"),
        (30, "三十"),
        (31, "三十一"),
    ])
    def test_values(self, n, expected):
        assert number_to_chinese(n) == expected


# ─────────────────────────────────────────────
# number_utils — age_to_chinese（享壽年齡）
# ─────────────────────────────────────────────

class TestAgeToChinese:
    @pytest.mark.parametrize("age,expected", [
        (1,   "一"),
        (10,  "一十"),       # 注意：age_to_chinese 的十位處理
        (59,  "五十有九"),
        (60,  "六十"),
        (89,  "八十有九"),
        (90,  "九十"),
        (100, "一百"),
        (101, "一百零一"),
        (109, "一百零九"),
        (110, "一百十"),
        (115, "一百十五"),
    ])
    def test_age(self, age, expected):
        assert age_to_chinese(age) == expected

    def test_sample1_age(self):
        """樣本 1：陳伯言 101 歲"""
        assert age_to_chinese(101) == "一百零一"

    def test_sample2_age(self):
        """樣本 2：侯權峯 59 歲 → 得年，應用 age_to_chinese"""
        assert age_to_chinese(59) == "五十有九"


# ─────────────────────────────────────────────
# number_utils — age_term
# ─────────────────────────────────────────────

class TestAgeTerm:
    def test_senior(self):
        assert age_term(60) == "享壽"
        assert age_term(90) == "享壽"
        assert age_term(101) == "享壽"

    def test_young(self):
        assert age_term(59) == "得年"
        assert age_term(1)  == "得年"


# ─────────────────────────────────────────────
# number_utils — format_roc_date
# ─────────────────────────────────────────────

class TestFormatRocDate:
    def test_full_with_time(self):
        result = format_roc_date(115, 4, 8, hour=9, minute=6)
        assert result == "一一五年四月八日九時六分"

    def test_no_minute(self):
        result = format_roc_date(115, 4, 20)
        assert result == "一一五年四月二十日"

    def test_minute_zero_omitted(self):
        """0 分不顯示"""
        result = format_roc_date(115, 4, 8, hour=8, minute=0)
        assert "分" not in result

    def test_month_day_only(self):
        result = format_roc_date(None, 4, 20)
        assert result == "四月二十日"


# ─────────────────────────────────────────────
# number_utils — format_time
# ─────────────────────────────────────────────

class TestFormatTime:
    def test_with_minute(self):
        assert format_time(7, 10) == "七時十分"

    def test_hour_only(self):
        assert format_time(8) == "八時"

    def test_minute_zero(self):
        assert format_time(9, 0) == "九時"

    def test_none(self):
        assert format_time(None) == ""


# ─────────────────────────────────────────────
# family_sorter — sort_family
# ─────────────────────────────────────────────

class TestSortFamily:
    def _m(self, role, name):
        return FamilyMember(role=role, name=name)

    def test_spouse_first(self):
        """護喪妻/杖期夫永遠排最右（index 0）"""
        members = [
            self._m("孝男", "陳隆昌"),
            self._m("護喪妻", "陳張秀娥"),
            self._m("孝媳", "楊淑惠"),
        ]
        sorted_m = sort_family(members)
        assert sorted_m[0].role == "護喪妻"

    def test_order_male_before_daughter(self):
        """孝男排在孝女前"""
        members = [
            self._m("孝女", "陳秀珍"),
            self._m("孝男", "陳隆昌"),
        ]
        sorted_m = sort_family(members)
        roles = [m.role for m in sorted_m]
        assert roles.index("孝男") < roles.index("孝女")

    def test_grandchildren_after_children(self):
        """孝孫在孝男/孝女之後"""
        members = [
            self._m("孝孫", "陳瑋城"),
            self._m("孝男", "陳隆昌"),
        ]
        sorted_m = sort_family(members)
        roles = [m.role for m in sorted_m]
        assert roles.index("孝男") < roles.index("孝孫")

    def test_same_role_order_preserved(self):
        """相同稱謂的成員，原始順序應保留"""
        members = [
            self._m("孝男", "陳隆昌"),
            self._m("孝男", "陳忠澤"),
            self._m("孝男", "陳文雄"),
        ]
        sorted_m = sort_family(members)
        names = [m.name for m in sorted_m if m.role == "孝男"]
        assert names == ["陳隆昌", "陳忠澤", "陳文雄"]

    def test_sample1_full_family(self):
        """樣本 1 完整家屬排序：護喪妻應排第一"""
        members = [
            self._m("護喪妻", "陳張秀娥"),
            self._m("孝男", "陳隆昌"),
            self._m("孝男", "陳忠澤"),
            self._m("孝男", "陳文雄"),
            self._m("孝媳", "楊淑惠"),
            self._m("孝媳", "廖玉霞"),
            self._m("孝媳", "林素芬"),
            self._m("孝女", "陳秀珍"),
            self._m("孝女婿", "謝文明"),
            self._m("孝孫", "陳瑋城"),
            self._m("孝孫", "陳博文"),
            self._m("孝孫媳", "李芳儀"),
            self._m("孝孫女", "陳怡君"),
            self._m("孝曾孫", "陳冠宇"),
        ]
        sorted_m = sort_family(members)
        assert sorted_m[0].role == "護喪妻"
        assert len(sorted_m) == 14
