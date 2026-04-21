"""文案生成引擎"""
from typing import List
from models import ObituaryRequest, TitleStyle, Religion, Gender
from generator.number_utils import (
    format_roc_date, format_lunar_date, format_time,
    age_to_chinese, age_term, weekday_to_chinese, number_to_chinese
)
from generator.family_sorter import sort_family


# ─── 稱謂 ────────────────────────────────────────────────────

def _get_title(req: ObituaryRequest) -> str:
    d = req.deceased
    style = req.title_style

    if style == TitleStyle.BUDDHIST or d.religion == Religion.BUDDHIST:
        name_part = f"{d.name}（法名：{d.dharma_name}）" if d.dharma_name else d.name
        return f"佛力超薦{name_part}居士"

    if style == TitleStyle.FORMAL_MALE and d.gender == Gender.MALE:
        surname = d.name[0]
        given = d.name[1:]
        return f"顯考{surname}公　諱名{given}　府君"

    if style == TitleStyle.FORMAL_FEMALE and d.gender == Gender.FEMALE:
        h = req.husband_surname or ""
        maiden = req.maiden_surname or (d.name[0] if d.name else "")
        given = d.name[1:] if len(d.name) > 1 else d.name
        return f"顯姚{h}媽　聞名{given}　{h}{maiden}老夫人"

    # intimate（預設）
    if d.gender == Gender.MALE:
        return f"我們最摯愛的父親{d.name}先生"
    else:
        return f"我們最摯愛的母親{d.name}女士"


def _get_relation_term(req: ObituaryRequest) -> str:
    """感懷段的稱謂（父親/母親/居士）"""
    d = req.deceased
    if d.religion == Religion.BUDDHIST or req.title_style == TitleStyle.BUDDHIST:
        return "居士"
    return "父親" if d.gender == Gender.MALE else "母親"


# ─── 段落生成 ─────────────────────────────────────────────────

def _para_death(req: ObituaryRequest) -> str:
    d = req.deceased
    dd = d.death_date
    lunar = d.death_date_lunar

    roc_str = format_roc_date(dd.roc_year, dd.month, dd.day, dd.hour, dd.minute)
    lunar_str = format_lunar_date(lunar.month if lunar else None,
                                  lunar.day if lunar else None)
    lunar_part = f"（{lunar_str}）" if lunar_str else ""

    if d.religion == Religion.BUDDHIST:
        return f"緣盡於中華民國{roc_str}{lunar_part}"
    else:
        return f"於中華民國{roc_str}祥和寧靜地辭世"


def _para_repose(d) -> str:
    return "壽終正寢" if d.gender == Gender.MALE else "壽終內寢"


def _para_birth(req: ObituaryRequest) -> str:
    d = req.deceased
    bd = d.birth_date
    lunar = d.birth_date_lunar

    roc_str = format_roc_date(bd.roc_year, bd.month, bd.day)
    lunar_str = format_lunar_date(lunar.month if lunar else None,
                                  lunar.day if lunar else None)
    lunar_part = f"（{lunar_str}）" if lunar_str else ""

    age_cn = age_to_chinese(d.age)
    term = age_term(d.age)

    if d.religion == Religion.BUDDHIST:
        return f"距生於民國{roc_str}{lunar_part}，世界{term}{age_cn}歲。"
    else:
        return f"距生於民國{roc_str}{lunar_part}，{term}{age_cn}歲。"


def _para_feeling(req: ObituaryRequest) -> str:
    d = req.deceased
    rel = _get_relation_term(req)
    if d.religion == Religion.BUDDHIST:
        return "上品上生西方極樂世界"
    return f"心中雖有萬般離情深痛難捨，祈願{rel}能了無牽掛。"


def _para_ceremony(req: ObituaryRequest) -> str:
    c = req.ceremony
    date_str = format_roc_date(c.date.roc_year, c.date.month, c.date.day)
    wd = weekday_to_chinese(c.weekday)
    lunar = c.date_lunar
    lunar_str = format_lunar_date(lunar.month if lunar else None,
                                  lunar.day if lunar else None)
    lunar_part = f"（{lunar_str}）" if lunar_str else ""

    lines = [f"謹擇於民國{date_str}{lunar_part}星期{wd}"]

    # 場地
    floor = f"{c.venue_floor}　" if c.venue_floor else ""
    lines.append(f"假{c.venue_name}")
    lines.append(f"{floor}（{c.venue_address}）")
    lines.append(f"【{c.venue_hall}】")

    # 時間
    lines.append(f"上午{c.family_time}設奠家祭")
    if c.public_time:
        lines.append(f"{c.public_time}舉行公祭")

    # 後事
    action = c.after_action or "發引火化"
    if c.cremation_place:
        lines.append(f"後隨即發引{action}（{c.cremation_place}）")
    else:
        lines.append(f"後隨即{action}")

    return "\n".join(lines)


def _para_buddhist_note() -> str:
    return (
        "懇請\n寒家務喪悉遵佛制\n宴席用素果\n"
        "弔啟懇請隨喜念佛\n功德無量　阿彌陀佛"
    )


def _para_thanks(req: ObituaryRequest) -> str:
    if req.deceased.religion == Religion.BUDDHIST:
        return _para_buddhist_note()
    return (
        "我們衷心感謝諸位長輩、親戚及好友\n"
        "所給予的關懷與慰問，\n家眷們致上無盡的感恩。"
    )


def _sign_off(req: ObituaryRequest) -> str:
    """底部署名：同 泣 啟 / 合 十"""
    if req.deceased.religion == Religion.BUDDHIST:
        return "合　泣　啟"
    return "同　泣　啟"


# ─── 主入口 ──────────────────────────────────────────────────

def generate_text(req: ObituaryRequest) -> dict:
    """
    產生訃聞所有文字區塊。

    Returns:
        {
          "header":    頂部訃告對象（世寅學鄉友成親煙）
          "wen_char":  「聞」字
          "subtitle":  「謹哀此計」
          "title":     開頭稱謂（第一行）
          "body":      主文各段 (list of str)
          "family":    家屬列表（排序後）
          "bottom_note": 族繁不及備載 (bool)
          "sign_off":  同泣啟 / 合泣啟
          "decline_gifts": 懇辭奠儀文字
        }
    """
    d = req.deceased
    sorted_members = sort_family(req.family_members)

    body_paragraphs = [
        _para_death(req),
        _para_repose(d),
        _para_birth(req),
        _para_feeling(req),
        _para_ceremony(req),
        _para_thanks(req),
    ]

    decline_text = ""
    if req.decline_gifts:
        decline_text = "懇辭\n奠儀\n花\n陣\n車\n頭\n飯奠\n塔儀"

    return {
        "header": "煙親戚友鄉學寅世",
        "wen_char": "聞",
        "subtitle": ["謹", "哀", "此", "計"],
        "title": _get_title(req),
        "body": body_paragraphs,
        "family": sorted_members,
        "bottom_note": True,
        "sign_off": _sign_off(req),
        "decline_gifts": decline_text,
    }
