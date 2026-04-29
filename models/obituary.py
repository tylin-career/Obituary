"""Pydantic 資料模型"""
from pydantic import BaseModel
from typing import Optional, List
from enum import Enum


class Gender(str, Enum):
    MALE = "男"
    FEMALE = "女"


class Religion(str, Enum):
    GENERAL = "一般信仰"
    BUDDHIST = "佛教"
    TAOIST = "佛道"
    CATHOLIC = "天主教"
    CHRISTIAN = "基督教"


class TitleStyle(str, Enum):
    INTIMATE = "intimate"           # 我們最摯愛的父親...先生
    FORMAL_MALE = "formal_male"     # 顯考X公 諱名X 府君
    FORMAL_FEMALE = "formal_female" # 顯姚X媽 聞名X X老夫人
    BUDDHIST = "buddhist"           # 佛力超薦...居士
    SPOUSE_FEMALE = "spouse_female" # 妻子發稿：我摯愛的夫君...先生
    SPOUSE_MALE = "spouse_male"     # 丈夫發稿：我摯愛的賢妻...女士


class DateInfo(BaseModel):
    roc_year: Optional[int] = None
    month: Optional[int] = None
    day: Optional[int] = None
    hour: Optional[int] = None
    minute: Optional[int] = None


class LunarDateInfo(BaseModel):
    year: Optional[int] = None
    month: Optional[int] = None
    day: Optional[int] = None
    hour: Optional[int] = None
    minute: Optional[int] = None


class FamilyMember(BaseModel):
    role: str                        # 孝男、孝女、護喪妻...
    name: str
    note: Optional[str] = None       # 適陳、年次生肖等附註


class DeceasedInfo(BaseModel):
    """亡者資料 — 由 OCR 辨識填入"""
    name: str
    gender: Gender
    age: int
    birth_date: DateInfo
    birth_date_lunar: Optional[LunarDateInfo] = None
    death_date: DateInfo
    death_date_lunar: Optional[LunarDateInfo] = None
    address: Optional[str] = None
    religion: Religion = Religion.GENERAL
    origin: Optional[str] = None     # 本省/外省/客家
    zodiac: Optional[str] = None     # 生肖
    dharma_name: Optional[str] = None  # 佛教法名
    contact_phone: Optional[str] = None
    death_place: Optional[str] = None


class CeremonyInfo(BaseModel):
    """儀式資訊 — 由使用者手動填入（手寫表格上無此欄位）"""
    date: DateInfo
    date_lunar: Optional[LunarDateInfo] = None
    weekday: str                          # 一/二/三...日
    venue_name: str                       # 懷愛館
    venue_hall: str                       # 至仁二廳
    venue_floor: Optional[str] = None     # 景行樓三樓
    venue_address: str                    # 台北市大安區辛亥路三段330號
    family_time: str                      # 七時十分
    public_time: Optional[str] = None     # 八時（可無）
    after_action: str = "發引火化"
    cremation_place: Optional[str] = None
    spirit_hall: Optional[str] = None     # 蓮位堂 F5-02號


class ObituaryRequest(BaseModel):
    """完整訃聞請求 = OCR 結果 + 手動填入 + 風格選擇"""
    deceased: DeceasedInfo
    ceremony: CeremonyInfo
    family_members: List[FamilyMember] = []
    title_style: TitleStyle = TitleStyle.INTIMATE
    template_id: str = "mountain_green"
    show_qrcode: bool = False
    decline_gifts: bool = True
    # 女性冠夫姓時使用
    husband_surname: Optional[str] = None   # 如「吳」
    maiden_surname: Optional[str] = None    # 如「葉」
    chief_mourner_role: Optional[str] = None  # 顯式指定主事人稱謂（如「孝男」）
