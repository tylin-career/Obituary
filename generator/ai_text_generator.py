"""
Step 1 — AI 文案生成引擎
呼叫 GPT-4o-mini，將 ObituaryRequest → 分段訃聞文字 JSON
"""
import json
import logging
from typing import Dict, Any

from openai import OpenAI

import config
from models import ObituaryRequest
from generator.family_sorter import sort_family
from generator.prompts import SYSTEM_PROMPT, FEW_SHOT_EXAMPLES, build_user_message

logger = logging.getLogger(__name__)


def generate_text_ai(req: ObituaryRequest) -> Dict[str, Any]:
    """
    主入口：呼叫 GPT-4o-mini 產出訃聞分段文字。

    Returns:
        {
          "header":          str   頂部橫書文字
          "title":           str   稱謂開頭（第一欄）
          "body_paragraphs": list  主文各段
          "family_groups":   list  [{role, names}, ...]
          "sign_off":        str   同/合 泣 啟
          "decline_section": str   懇辭文字（\n 分隔）
          "bottom_note":     str   族繁不及備載
        }
    """
    client = OpenAI(api_key=config.OPENAI_API_KEY)

    # 前處理：先排序家屬
    sorted_members = sort_family(req.family_members)
    req_copy = req.model_copy(update={"family_members": sorted_members})

    # 序列化（排除不必要欄位）
    payload = req_copy.model_dump(
        exclude_none=True,
        exclude={"template_id", "show_qrcode"},
    )
    payload_json = json.dumps(payload, ensure_ascii=False, indent=2)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        *FEW_SHOT_EXAMPLES,
        {"role": "user", "content": build_user_message(payload_json)},
    ]

    logger.info("Step 1: 呼叫 GPT-4o-mini 生成文案 (亡者：%s)", req.deceased.name)

    response = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=messages,
        max_tokens=2000,
        temperature=0.3,
        response_format={"type": "json_object"},
    )

    raw = response.choices[0].message.content.strip()
    logger.debug("Step 1 原始回應:\n%s", raw)

    try:
        result = json.loads(raw)
    except json.JSONDecodeError as e:
        logger.error("Step 1 JSON 解析失敗: %s\n原文: %s", e, raw)
        raise ValueError(f"AI 文案生成回傳格式錯誤: {e}") from e

    # 確保必要欄位存在
    result.setdefault("header", "煙親戚友鄉學寅世")
    result.setdefault("title", "")
    result.setdefault("body_paragraphs", [])
    result.setdefault("family_groups", [])
    result.setdefault("sign_off", "同　泣　啟")
    result.setdefault("decline_section", "")
    result.setdefault("bottom_note", "（族繁不及備載）")

    # 補充渲染所需資訊
    result["template_id"] = req.template_id
    result["show_qrcode"] = req.show_qrcode
    result["decline_gifts"] = req.decline_gifts

    logger.info("Step 1 完成：主文 %d 段，家屬 %d 組",
                len(result["body_paragraphs"]), len(result["family_groups"]))
    return result
