"""數字→國字、日期格式化工具"""
from typing import Optional

# ─── 基礎數字轉換 ─────────────────────────────────────────────

_DIGITS = ["〇", "一", "二", "三", "四", "五", "六", "七", "八", "九"]
_TENS = ["", "十", "二十", "三十", "四十", "五十", "六十", "七十", "八十", "九十"]
_WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"]


def digits_to_chinese(n: int) -> str:
    """年份逐字轉換：115 → 一一五"""
    return "".join(_DIGITS[int(c)] for c in str(n))


def number_to_chinese(n: int) -> str:
    """
    一般數字→國字（月份、日期、時間用）
    1→一  10→十  11→十一  20→二十  21→廿一  29→廿九  30→三十
    """
    if n <= 0:
        return "〇"
    if n < 10:
        return _DIGITS[n]
    if n == 10:
        return "十"
    if n < 20:
        return f"十{_DIGITS[n - 10]}"
    if n == 20:
        return "二十"
    if 21 <= n <= 29:
        return f"廿{_DIGITS[n - 20]}"
    if n == 30:
        return "三十"
    if 31 <= n <= 39:
        return f"三十{_DIGITS[n - 30]}"
    # 通用
    tens = n // 10
    ones = n % 10
    result = _DIGITS[tens] + "十"
    if ones:
        result += _DIGITS[ones]
    return result


def age_to_chinese(age: int) -> str:
    """
    年齡→國字
    89 → 八十有九   90 → 九十   101 → 一百零一
    """
    if age < 10:
        return _DIGITS[age]
    if age == 100:
        return "一百"
    if 100 < age < 110:
        return f"一百零{_DIGITS[age - 100]}"
    if age >= 110:
        return f"一百{number_to_chinese(age - 100)}"
    tens = age // 10
    ones = age % 10
    if ones == 0:
        return f"{_DIGITS[tens]}十"
    return f"{_DIGITS[tens]}十有{_DIGITS[ones]}"


def age_term(age: int) -> str:
    """享壽 / 得年"""
    return "享壽" if age >= 60 else "得年"


# ─── 日期格式化 ───────────────────────────────────────────────

def format_roc_date(roc_year: Optional[int], month: Optional[int],
                    day: Optional[int], hour: Optional[int] = None,
                    minute: Optional[int] = None) -> str:
    """
    民國年月日(時分) → 中文字串
    範例：115年4月8日9時6分 → 一一五年四月八日九時六分
    """
    parts = []
    if roc_year:
        parts.append(f"{digits_to_chinese(roc_year)}年")
    if month:
        parts.append(f"{number_to_chinese(month)}月")
    if day:
        parts.append(f"{number_to_chinese(day)}日")
    if hour is not None:
        parts.append(f"{number_to_chinese(hour)}時")
    if minute is not None and minute > 0:
        parts.append(f"{number_to_chinese(minute)}分")
    return "".join(parts)


def format_lunar_date(month: Optional[int], day: Optional[int]) -> str:
    """農曆月日 → 中文字串（農曆X月X日）"""
    if not month or not day:
        return ""
    return f"農曆{number_to_chinese(month)}月{number_to_chinese(day)}日"


def format_time(hour: Optional[int], minute: Optional[int] = None) -> str:
    """時間 → 中文字串：7:10 → 七時十分"""
    if hour is None:
        return ""
    result = f"{number_to_chinese(hour)}時"
    if minute and minute > 0:
        result += f"{number_to_chinese(minute)}分"
    return result


def weekday_to_chinese(weekday: str | int) -> str:
    """
    接受 'Monday'/'1'/1 等格式，回傳 '一'~'日'
    也直接接受中文 '一'~'日'
    """
    mapping = {
        "1": "一", "2": "二", "3": "三", "4": "四",
        "5": "五", "6": "六", "7": "日",
        "monday": "一", "tuesday": "二", "wednesday": "三",
        "thursday": "四", "friday": "五", "saturday": "六", "sunday": "日",
        "一": "一", "二": "二", "三": "三", "四": "四",
        "五": "五", "六": "六", "日": "日",
    }
    return mapping.get(str(weekday).strip().lower(), str(weekday))
