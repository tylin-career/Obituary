"""pytest 單元測試：ocr/validator.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from ocr.validator import validate_and_fix


def _make_deceased(**kwargs):
    base = {
        "name": "測試", "gender": "男", "age": 70,
        "birth_date": {"roc_year": 45, "month": 1, "day": 1},
        "death_date": {"roc_year": 115, "month": 1, "day": 1, "hour": 8, "minute": 30},
        "religion": "一般信仰",
    }
    base.update(kwargs)
    return base


# ── 姓氏一致性 ────────────────────────────────────────────────────────────────

def test_surname_mismatch_deceased_only():
    """子孫全部同一錯誤姓氏 → 只觸發 surname_mismatch_deceased，不誤報個別 mismatch。"""
    raw = {
        "deceased": _make_deceased(name="廖秀香", gender="女", age=57),
        "family_members": [
            {"role": "杖期夫", "name": "羅元志", "note": None},
            {"role": "孝男",   "name": "賴盛椎", "note": None},
            {"role": "孝女",   "name": "賴靜",   "note": None},
        ],
    }
    _, _, warns = validate_and_fix(raw)
    prefixes = [w.split(":")[0] for w in warns]
    assert "surname_mismatch_deceased" in prefixes
    assert "surname_mismatch" not in prefixes


def test_mixed_surname_triggers_individual_mismatch():
    """多數孝男姓廖，其中一筆姓賴 → 賴的那筆觸發 surname_mismatch。"""
    raw = {
        "deceased": _make_deceased(name="廖秀香", gender="女", age=57),
        "family_members": [
            {"role": "孝男", "name": "廖盛椎", "note": None},
            {"role": "孝女", "name": "廖靜",   "note": None},
            {"role": "孝男", "name": "賴志榮", "note": None},
        ],
    }
    _, _, warns = validate_and_fix(raw)
    prefixes = [w.split(":")[0] for w in warns]
    assert "surname_mismatch" in prefixes


def test_no_false_positive_surname():
    """正常情況（亡者與子孫同姓）不應觸發任何姓氏警告。"""
    raw = {
        "deceased": _make_deceased(name="陳伯言", gender="男", age=101),
        "family_members": [
            {"role": "護喪妻", "name": "藍少文", "note": None},
            {"role": "孝男",   "name": "陳隆昌", "note": None},
            {"role": "孝女",   "name": "陳蘊蘭", "note": None},
        ],
    }
    _, _, warns = validate_and_fix(raw)
    assert not any("surname_mismatch" in w for w in warns)


# ── 死亡時間分鐘 ──────────────────────────────────────────────────────────────

def test_death_minute_missing_warning():
    """有死亡小時但缺分鐘 → 觸發 death_minute_missing 警告。"""
    raw = {
        "deceased": _make_deceased(
            death_date={"roc_year": 115, "month": 1, "day": 1, "hour": 10, "minute": None}
        ),
        "family_members": [],
    }
    _, _, warns = validate_and_fix(raw)
    assert any(w.startswith("death_minute_missing") for w in warns)


# ── 空白家屬過濾 ──────────────────────────────────────────────────────────────

def test_empty_family_members_filtered():
    """空名或空白名的家屬欄位應被過濾掉，不出現在結果中。"""
    raw = {
        "deceased": _make_deceased(),
        "family_members": [
            {"role": "孝男", "name": "王小明", "note": None},
            {"role": "孝女", "name": "",       "note": None},
            {"role": "孝媳", "name": "   ",    "note": None},
        ],
    }
    result, _, _ = validate_and_fix(raw)
    assert len(result["family_members"]) == 1
    assert result["family_members"][0]["name"] == "王小明"


# ── 電話格式 ──────────────────────────────────────────────────────────────────

def test_phone_9_digit_triggers_warning():
    """9 碼手機號碼（少一碼）應觸發 phone_digit_count 警告。"""
    raw = {
        "deceased": _make_deceased(contact_phone="097587866"),  # 9 碼
        "family_members": [],
    }
    _, _, warns = validate_and_fix(raw)
    assert any(w.startswith("phone_digit_count") for w in warns)


def test_phone_10_digit_no_warning():
    """正確 10 碼手機號碼不應觸發任何電話警告。"""
    raw = {
        "deceased": _make_deceased(contact_phone="0975878663"),  # 10 碼
        "family_members": [],
    }
    _, _, warns = validate_and_fix(raw)
    assert not any(w.startswith("phone_digit_count") for w in warns)


# ── 地址長度 ──────────────────────────────────────────────────────────────────

def test_address_too_short_triggers_warning():
    """少於 8 個字的地址應觸發 address_too_short 警告。"""
    raw = {
        "deceased": _make_deceased(address="中和區6號"),  # 7 字
        "family_members": [],
    }
    _, _, warns = validate_and_fix(raw)
    assert any(w.startswith("address_too_short") for w in warns)


def test_address_sufficient_length_no_warning():
    """8 字以上的地址不應觸發地址警告。"""
    raw = {
        "deceased": _make_deceased(address="中和區景新街63號3F"),  # 10 字
        "family_members": [],
    }
    _, _, warns = validate_and_fix(raw)
    assert not any(w.startswith("address_too_short") for w in warns)
