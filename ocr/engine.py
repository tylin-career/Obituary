"""OCR 引擎：Gemini 2.0 Flash（主）→ GPT-4o-mini（備援）"""
import base64
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from openai import OpenAI

import config
from models import DeceasedInfo, FamilyMember
from ocr.prompts import SYSTEM_PROMPT, build_user_prompt
from ocr.validator import validate_and_fix

logger = logging.getLogger(__name__)


# ── Gemini 主引擎 ──────────────────────────────────────────────────────────────

def _recognize_gemini(image_path: str | Path) -> Tuple[Dict[str, Any], List[str], List[str]]:
    from ocr.gemini_engine import recognize as _gemini_recognize
    return _gemini_recognize(image_path)


# ── GPT-4o-mini 備援引擎 ───────────────────────────────────────────────────────

def _encode_image(image_path: str | Path) -> str:
    with open(image_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def _recognize_gpt(image_path: str | Path) -> Tuple[Dict[str, Any], List[str], List[str]]:
    client = OpenAI(api_key=config.OPENAI_API_KEY)
    image_b64 = _encode_image(image_path)

    logger.info("[GPT] 開始辨識: %s", image_path)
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
    logger.debug("[GPT] 原始回應:\n%s", raw_text)

    if raw_text.startswith("```"):
        lines = raw_text.split("\n")
        raw_text = "\n".join(lines[1:-1])

    try:
        raw_dict = json.loads(raw_text)
    except json.JSONDecodeError as e:
        logger.error("[GPT] JSON 解析失敗: %s\n原文: %s", e, raw_text)
        raise ValueError(f"GPT OCR 回傳的 JSON 格式錯誤: {e}") from e

    validated, errors, warnings = validate_and_fix(raw_dict)
    logger.info("[GPT] 辨識完成，錯誤: %d, 警告: %d", len(errors), len(warnings))
    return validated, errors, warnings


# ── 公開入口：自動選擇引擎 ────────────────────────────────────────────────────

def recognize(image_path: str | Path) -> Tuple[Dict[str, Any], List[str], List[str]]:
    """
    辨識手寫表格圖片。

    優先使用 Gemini 2.0 Flash（若 GEMINI_API_KEY 已設定）；
    失敗或未設定時自動 fallback 到 GPT-4o-mini。

    Returns:
        (validated_dict, errors, warnings)
    """
    if config.GEMINI_API_KEY:
        try:
            result, errors, warnings = _recognize_gemini(image_path)
            logger.info("[OCR] 使用 Gemini 2.0 Flash 完成")
            return result, errors, warnings
        except Exception as e:
            logger.warning("[OCR] Gemini 失敗，切換 GPT-4o-mini: %s", e)

    logger.info("[OCR] 使用 GPT-4o-mini")
    return _recognize_gpt(image_path)


def to_models(raw_dict: Dict[str, Any]) -> Tuple[DeceasedInfo, List[FamilyMember]]:
    """將驗證後的 dict 轉為 Pydantic 模型"""
    deceased = DeceasedInfo(**raw_dict["deceased"])
    members = [FamilyMember(**m) for m in raw_dict.get("family_members", [])]
    return deceased, members
