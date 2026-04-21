"""OCR 引擎：呼叫 GPT-4o Vision API 辨識手寫表格"""
import base64
import json
import logging
from pathlib import Path
from typing import Tuple, List, Dict, Any

from openai import OpenAI

import config
from models import DeceasedInfo, FamilyMember
from ocr.prompts import SYSTEM_PROMPT, build_user_prompt
from ocr.validator import validate_and_fix

logger = logging.getLogger(__name__)


def _encode_image(image_path: str | Path) -> str:
    """將圖片編碼為 base64"""
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def recognize(image_path: str | Path) -> Tuple[Dict[str, Any], List[str], List[str]]:
    """
    主入口：辨識手寫表格圖片。

    Returns:
        (raw_dict, errors, warnings)
        raw_dict: 驗證後的 dict（含 deceased + family_members）
        errors:   嚴重錯誤列表
        warnings: 警告列表
    """
    client = OpenAI(api_key=config.OPENAI_API_KEY)
    image_b64 = _encode_image(image_path)

    logger.info("開始辨識圖片: %s", image_path)

    response = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{image_b64}",
                            "detail": "high",
                        },
                    },
                    {"type": "text", "text": build_user_prompt()},
                ],
            },
        ],
        max_tokens=4096,
        temperature=0,
    )

    raw_text = response.choices[0].message.content.strip()
    logger.debug("原始 GPT 回應:\n%s", raw_text)

    # 移除可能的 markdown code block
    if raw_text.startswith("```"):
        lines = raw_text.split("\n")
        raw_text = "\n".join(lines[1:-1])

    try:
        raw_dict = json.loads(raw_text)
    except json.JSONDecodeError as e:
        logger.error("JSON 解析失敗: %s\n原文: %s", e, raw_text)
        raise ValueError(f"OCR 回傳的 JSON 格式錯誤: {e}") from e

    validated, errors, warnings = validate_and_fix(raw_dict)
    logger.info("辨識完成，錯誤: %d, 警告: %d", len(errors), len(warnings))
    return validated, errors, warnings


def to_models(raw_dict: Dict[str, Any]) -> Tuple[DeceasedInfo, List[FamilyMember]]:
    """將驗證後的 dict 轉為 Pydantic 模型"""
    deceased = DeceasedInfo(**raw_dict["deceased"])
    members = [FamilyMember(**m) for m in raw_dict.get("family_members", [])]
    return deceased, members
