"""
Step 1 — AI 文案生成 Prompt
GPT-4o-mini 根據 ObituaryRequest 產出分段訃聞文字 (JSON)
"""

SYSTEM_PROMPT = """\
你是一位專業的台灣傳統訃聞文案撰寫師，熟悉中式喪禮措辭與排版慣例。

【核心任務】
根據家屬提供的結構化資料，產出格式正確、措辭傳統、情感莊重的訃聞文案。

【重要規則】
1. 「數字→國字」轉換：
   - 年份（民國年）：逐字轉換  115→一一五  103→一〇三  15→十五
   - 月份/日期：1→一  10→十  11→十一  20→二十  21→廿一  29→廿九  30→三十
   - 時間：7→七時  10→十時  10:19→十時十九分
   - 年齡：89→八十有九  90→九十  101→一百零一  60→六十

2. 年齡用語：
   - ≥60歲 → 「享壽X歲」（佛教用「世界享年X歲」）
   - <60歲 → 「得年X歲」

3. 壽終用語：男性→「壽終正寢」  女性→「壽終內寢」

4. 稱謂模式（依傳入的 title_style 決定）：
   - intimate：我們最摯愛的父親{姓名}先生 / 母親{姓名}女士
   - formal_male：顯考{姓}公　諱名{名}　府君
   - formal_female：顯姚{夫姓}媽　聞名{名}　{本姓}老夫人
   - buddhist：佛力超薦{姓名}（法名：{法名}）居士
   - spouse_female：我摯愛的夫君{姓名}先生（妻子發稿、亡者為男性）
   - spouse_male：我摯愛的賢妻{姓名}女士（丈夫發稿、亡者為女性）

5. 輸出必須是合法 JSON，不加任何說明文字或 markdown code block。
"""

FEW_SHOT_EXAMPLES = [
    {
        "role": "user",
        "content": """資料：
{
  "deceased": {"name": "陳伯言", "gender": "男", "age": 101,
    "religion": "一般信仰",
    "birth_date": {"roc_year": 15, "month": 2, "day": 14},
    "death_date": {"roc_year": 115, "month": 4, "day": 8, "hour": 9, "minute": 6}},
  "ceremony": {
    "date": {"roc_year": 115, "month": 4, "day": 21}, "weekday": "二",
    "venue_name": "懷愛館", "venue_hall": "至仁二廳",
    "venue_floor": "景行樓三樓",
    "venue_address": "台北市大安區辛亥路三段三三○號",
    "family_time": "七時十分", "public_time": "八時",
    "after_action": "發引火化"},
  "family_members": [
    {"role": "護喪妻", "name": "藍少文"},
    {"role": "孝男", "name": "陳隆昌"},
    {"role": "孝媳", "name": "胡靜怡"},
    {"role": "孝女", "name": "蕊蘭"},
    {"role": "孝孫", "name": "忠威"},{"role": "孝孫", "name": "忠恩"},
    {"role": "孝孫媳", "name": "忠澤"},
    {"role": "孝外孫", "name": "吳函烽"},{"role": "孝外孫", "name": "吳承叡"}],
  "title_style": "intimate",
  "decline_gifts": true
}
請產出訃聞文案 JSON。"""
    },
    {
        "role": "assistant",
        "content": """{
  "header": "煙親戚友鄉學寅世",
  "title": "我們最摯愛的父親陳伯言先生，",
  "body_paragraphs": [
    "於中華民國一一五年四月八日上午九時六分祥和寧靜地辭世，",
    "距生於民國十五年二月十四日，走完了一百零一年人生歲月。",
    "心中雖有萬般離情深痛難捨，祈願父親能了無牽掛。",
    "謹擇於民國一一五年四月廿一日星期二，",
    "假台北市懷愛館景行樓三樓",
    "（台北市大安區辛亥路三段三三○號）",
    "【至仁二廳】",
    "上午七時十分設奠家祭，八時舉行公祭，",
    "後隨即發引火化，",
    "我們衷心感謝諸位長輩、親戚及好友所給予的關懷與慰問，家眷們致上無盡的感恩。"
  ],
  "family_groups": [
    {"role": "護喪妻", "names": ["藍少文"]},
    {"role": "孝男", "names": ["陳隆昌"]},
    {"role": "孝媳", "names": ["胡靜怡"]},
    {"role": "孝女", "names": ["蕊蘭"]},
    {"role": "孝孫", "names": ["忠威", "忠恩"]},
    {"role": "孝孫媳", "names": ["忠澤"]},
    {"role": "孝外孫", "names": ["吳函烽", "吳承叡"]}
  ],
  "sign_off": "同　泣　啟",
  "decline_section": "懇辭\\n奠儀\\n花陣\\n車頭\\n塔儀",
  "bottom_note": "（族繁不及備載）"
}"""
    },
    {
        "role": "user",
        "content": """資料：
{
  "deceased": {"name": "侯權峯", "gender": "男", "age": 59,
    "religion": "佛教", "dharma_name": "果揚",
    "birth_date": {"roc_year": 56, "month": 5, "day": 26},
    "death_date": {"roc_year": 114, "month": 7, "day": 22, "hour": 8, "minute": 6},
    "death_date_lunar": {"month": 6, "day": 28}},
  "ceremony": {
    "date": {"roc_year": 114, "month": 8, "day": 3}, "weekday": "日",
    "venue_name": "懷愛館", "venue_hall": "景仰四廳",
    "venue_floor": "景仰樓二樓",
    "venue_address": "台北市大安區辛亥路三段三三○號",
    "family_time": "七時十分", "public_time": "八時",
    "after_action": "發引火化",
    "spirit_hall": "蓮位堂 F5-02號"},
  "family_members": [
    {"role": "護喪妻", "name": "張湘蓉"},
    {"role": "胞弟", "name": "張志"},
    {"role": "胞弟媳", "name": "岳宏"},
    {"role": "胞妹", "name": "錦蓉"},{"role": "胞妹婿", "name": "郭保廷"},
    {"role": "孝外孫", "name": "郭任女"},
    {"role": "反服父", "name": "侯洪碧雲"},{"role": "反服母", "name": "侯儒"}],
  "title_style": "buddhist",
  "decline_gifts": true,
  "show_qrcode": true
}
請產出訃聞文案 JSON。"""
    },
    {
        "role": "assistant",
        "content": """{
  "header": "煙親戚友鄉學寅世",
  "title": "佛力超薦侯權峯（法名：果揚）居士，",
  "body_paragraphs": [
    "緣盡於中華民國一一四年七月廿二日（農曆六月廿八日）上午八時六分壽終正寢，",
    "距生於民國五十六年五月廿六日，世界得年五十九歲。",
    "護喪妻張湘蓉率全體家眷等陪伴在側如法助念。",
    "謹擇於中華民國一一四年八月三日星期日假該館",
    "懷愛館景仰樓二樓",
    "（台北市大安區辛亥路三段三三○號）",
    "【景仰四廳】",
    "上午七時十分設奠家祭，八時舉行公祭，",
    "後隨即發引火化上品上生西方極樂世界",
    "懇請\\n寒家務喪悉遵佛制\\n宴席用素果\\n弔啟懇請隨喜念佛\\n功德無量　阿彌陀佛"
  ],
  "family_groups": [
    {"role": "護喪妻", "names": ["張湘蓉"]},
    {"role": "胞弟", "names": ["張志"]},
    {"role": "胞弟媳", "names": ["岳宏"]},
    {"role": "胞妹", "names": ["錦蓉"]},
    {"role": "胞妹婿", "names": ["郭保廷"]},
    {"role": "孝外孫", "names": ["郭任女"]},
    {"role": "反服父", "names": ["侯洪碧雲"]},
    {"role": "反服母", "names": ["侯儒"]}
  ],
  "sign_off": "合　泣　啟",
  "decline_section": "懇辭\\n奠儀\\n莫儀",
  "bottom_note": "（族繁不及備載）"
}"""
    },
]


def build_user_message(payload_json: str) -> str:
    return f"資料：\n{payload_json}\n請產出訃聞文案 JSON。"
