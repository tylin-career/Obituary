"""文案生成引擎"""
from typing import List, Optional
from models import ObituaryRequest, TitleStyle, Religion, Gender, FamilyMember
from generator.number_utils import (
    format_roc_date, format_lunar_date, format_time,
    age_to_chinese, age_term, weekday_to_chinese, number_to_chinese
)
from generator.family_sorter import (
    sort_family, arrange_family, infer_chief_mourner, get_generation,
    strip_family_surname,
)


# ─── 主事人 + 稱謂模式自動推斷 ─────────────────────────────────

_SPOUSE_ROLES = {"護喪妻", "杖期夫"}

# 親暱式去姓：僅對亡者直系子孫（與亡者同姓者）省略姓氏
# 外姓稱謂（孝媳、孝女婿、孝外孫媳…）不在此列，永遠保留全名
_INTIMATE_STRIP_ROLES = {
    "孝男", "孝女",
    "孝孫", "孝孫女",
    "孝外孫", "孝外孫女",
    "孝曾孫", "孝曾孫女",
    "孝曾外孫", "孝曾外孫女",
    "孝外曾孫", "孝外曾孫女",
}


def _resolve_chief_and_style(
    req: ObituaryRequest,
) -> tuple[Optional[FamilyMember], TitleStyle]:
    """推斷主事人 + 解析最終的 title_style。

    title_style 解析規則（user 顯式選擇優先）：
      - 宗教 = BUDDHIST → BUDDHIST
      - user 明確選 FORMAL_MALE / FORMAL_FEMALE / SPOUSE_* / BUDDHIST → 維持
      - user 用預設 INTIMATE：
          chief = 護喪妻 → SPOUSE_FEMALE（妻子發稿、亡者為男性）
          chief = 杖期夫 → SPOUSE_MALE（丈夫發稿、亡者為女性）
          其他 → 維持 INTIMATE
    """
    chief = infer_chief_mourner(req.family_members, req.chief_mourner_role)

    # 宗教硬覆蓋
    if req.deceased.religion == Religion.BUDDHIST:
        return chief, TitleStyle.BUDDHIST

    # user 明確選了非 INTIMATE → 尊重
    if req.title_style != TitleStyle.INTIMATE:
        return chief, req.title_style

    return chief, TitleStyle.INTIMATE


# ─── nobr 包裝工具 ────────────────────────────────────────────

def _nobr(text: str) -> str:
    """包裝成不可跨欄的 HTML span（模板使用 | safe filter）。"""
    return f'<span class="nobr">{text}</span>'


# ─── 稱謂 ────────────────────────────────────────────────────

def _get_title(req: ObituaryRequest, style: TitleStyle) -> str:
    d = req.deceased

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
        return f"顯姚{h}媽　聞名{given}　{maiden}老夫人"

    # 配偶視角
    if style == TitleStyle.SPOUSE_FEMALE:
        # 妻子發稿，亡者為男性 → 「夫君」
        return f"我摯愛的夫君{d.name}先生"
    if style == TitleStyle.SPOUSE_MALE:
        # 丈夫發稿，亡者為女性 → 「賢妻」
        return f"我摯愛的賢妻{d.name}女士"

    # intimate（預設）
    if d.gender == Gender.MALE:
        return f"我們最摯愛的父親{d.name}先生"
    else:
        return f"我們最摯愛的母親{d.name}女士"


def _get_relation_term(req: ObituaryRequest, style: TitleStyle) -> str:
    """感懷段的稱謂（父親/母親/居士/夫君/賢妻）"""
    d = req.deceased
    if d.religion == Religion.BUDDHIST or style == TitleStyle.BUDDHIST:
        return "居士"
    if style == TitleStyle.SPOUSE_FEMALE:
        return "夫君"
    if style == TitleStyle.SPOUSE_MALE:
        return "賢妻"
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
        return f"緣盡於{_nobr('中華民國' + roc_str)}{lunar_part}"
    else:
        return f"於{_nobr('中華民國' + roc_str)}祥和寧靜地辭世"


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
        return f"距生於{_nobr('民國' + roc_str)}{lunar_part}，世界{term}{_nobr(age_cn + '歲')}。"
    else:
        return f"距生於{_nobr('民國' + roc_str)}{lunar_part}，{term}{_nobr(age_cn + '歲')}。"


def _para_feeling(req: ObituaryRequest, style: TitleStyle) -> str:
    d = req.deceased
    rel = _get_relation_term(req, style)
    if d.religion == Religion.BUDDHIST:
        return "上品上生西方極樂世界"
    return f"心中雖有萬般離情深痛難捨，祈願{rel}能了無牽掛。"


def _para_ceremony(req: ObituaryRequest) -> list:
    """
    回傳儀式段落列表，每項各自獨立成一個 para span，
    不使用 \\n，避免在直書下產生不自然短欄。
    每項 tuple：(text, class)
    """
    c = req.ceremony
    date_str = format_roc_date(c.date.roc_year, c.date.month, c.date.day)
    wd = weekday_to_chinese(c.weekday)
    lunar = c.date_lunar
    lunar_str = format_lunar_date(lunar.month if lunar else None,
                                  lunar.day if lunar else None)
    lunar_part = f"（{lunar_str}）" if lunar_str else ""

    items = []
    # 日期行：緊密排列，nobr 包住完整日期
    items.append(("major", f"謹擇於{_nobr('民國' + date_str + '星期' + wd)}{lunar_part}"))

    # 場地名稱
    items.append(("sub", f"假{_nobr(c.venue_name)}"))

    # 地址：不用 nobr（地址過長會溢出），靠 CSS line-break:strict 防止（）孤立
    floor = f"{c.venue_floor}　" if c.venue_floor else ""
    items.append(("sub", f"{floor}（{c.venue_address}）"))

    # 廳名：由 _highlight_hall 負責高亮，這裡保留【】
    items.append(("sub", f"【{c.venue_hall}】"))

    # 家祭時間（c.family_time 已是中文字串，如「七時十分」）
    items.append(("sub", f"{_nobr('上午' + c.family_time)}設奠家祭"))

    # 公祭時間（選填）
    if c.public_time:
        items.append(("sub", f"{_nobr(c.public_time)}舉行公祭"))

    # 後事
    action = c.after_action or "發引火化"
    if c.cremation_place:
        items.append(("sub", f"後隨即{_nobr(action + '（' + c.cremation_place + '）')}"))
    else:
        items.append(("sub", f"後隨即{action}"))

    return items


def _para_thanks(req: ObituaryRequest) -> str:
    """感謝段：純文字，不含 \\n（直書下讓文字自然流動）。"""
    if req.deceased.religion == Religion.BUDDHIST:
        return (
            "懇請寒家務喪悉遵佛制，宴席用素果，"
            "弔啟懇請隨喜念佛，功德無量，阿彌陀佛。"
        )
    return (
        "我們衷心感謝諸位長輩、親戚及好友"
        "所給予的關懷與慰問，家眷們致上無盡的感恩。"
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
          "header":       頂部訃告對象（橫書紅字）
          "wen_char":     「聞」字
          "subtitle":     「謹哀此訃」字元列表
          "title":        開頭稱謂（第一行）
          "body":         主文段落列表，每項為 (class, text) tuple
                          class: "major" | "sub" | "title-line"
          "family":       家屬列表（排序後）
          "bottom_note":  族繁不及備載 (bool)
          "sign_off":     同泣啟 / 合泣啟
          "decline_gifts": 懇辭奠儀文字
        }
    """
    d = req.deceased
    chief, effective_style = _resolve_chief_and_style(req)
    arranged_members = arrange_family(req.family_members, chief)

    # 親暱式去姓：直系子孫且與亡者同姓 → 省略姓氏，只顯示名
    # （OCR FamilyMember.name 全名不動，僅在文案層裁切）
    if effective_style == TitleStyle.INTIMATE:
        deceased_surname = req.deceased.name[0] if req.deceased.name else ""
        arranged_members = [
            FamilyMember(
                role=m.role,
                name=(
                    strip_family_surname(m.name, deceased_surname)
                    if m.role in _INTIMATE_STRIP_ROLES
                    else m.name
                ),
                note=m.note,
            )
            for m in arranged_members
        ]

    # 固定段落：每段 tuple (class, text)
    body_paragraphs = [
        ("major", _para_death(req)),
        ("sub",   _para_repose(d)),
        ("major", _para_birth(req)),
        ("major", _para_feeling(req, effective_style)),
    ]

    # 儀式段落：已是 list of (class, text)
    body_paragraphs.extend(_para_ceremony(req))

    # 感謝段
    body_paragraphs.append(("major", _para_thanks(req)))

    decline_text = ""
    if req.decline_gifts:
        decline_text = "懇辭奠儀花陣車頭飯奠塔儀"

    return {
        "header": "世寅學鄉友戚親世",
        "wen_char": "聞",
        "subtitle": ["謹", "哀", "此", "訃"],
        "title": _get_title(req, effective_style),
        "body": body_paragraphs,
        "family": arranged_members,
        "chief_role": chief.role if chief else None,
        "chief_name": chief.name if chief else None,
        "effective_title_style": effective_style.value,
        "bottom_note": True,
        "sign_off": _sign_off(req),
        "decline_gifts": decline_text,
    }
