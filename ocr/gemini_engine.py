"""Gemini 2.5 Flash OCR 引擎（主要引擎）"""
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Tuple

from google import genai
from google.genai import types

import config
from ocr.prompts import SYSTEM_PROMPT, build_user_prompt
from ocr.validator import validate_and_fix

logger = logging.getLogger(__name__)

_client: genai.Client | None = None
_MAX_RETRY = 1
_JSON_RETRY_SUFFIX = "\n\n重要：你的回應只能是合法 JSON 字串，開頭必須是 { 結尾必須是 }，不得包含任何說明文字或 markdown code block。"


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if not config.GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY 未設定，無法使用 Gemini OCR")
        _client = genai.Client(api_key=config.GEMINI_API_KEY)
    return _client


def _parse_json(raw_text: str) -> dict:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:-1])
    return json.loads(text)


def recognize(image_path: str | Path) -> Tuple[Dict[str, Any], List[str], List[str]]:
    """
    用 Gemini 2.5 Flash 辨識手寫表格圖片。
    JSON 解析失敗時自動重試一次並附加強制 JSON 指令。

    Returns:
        (validated_dict, errors, warnings)
    """
    client = _get_client()

    with open(image_path, "rb") as f:
        image_bytes = f.read()

    path_str = str(image_path).lower()
    mime = "image/png" if path_str.endswith(".png") else "image/jpeg"
    image_part = types.Part.from_bytes(data=image_bytes, mime_type=mime)

    logger.info("[Gemini] 開始辨識: %s", image_path)

    last_exc: Exception | None = None
    for attempt in range(_MAX_RETRY + 1):
        user_prompt = build_user_prompt() + (_JSON_RETRY_SUFFIX if attempt > 0 else "")
        response = client.models.generate_content(
            model=config.GEMINI_OCR_MODEL,
            contents=[image_part, user_prompt],
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                temperature=0,
                max_output_tokens=4096,
            ),
        )
        raw_text = response.text
        logger.debug("[Gemini] 原始回應 (attempt=%d):\n%s", attempt, raw_text)

        try:
            raw_dict = _parse_json(raw_text)
            break
        except json.JSONDecodeError as e:
            last_exc = e
            if attempt < _MAX_RETRY:
                logger.warning("[Gemini] JSON 解析失敗，重試 (attempt %d): %s", attempt + 1, e)
            else:
                logger.error("[Gemini] JSON 解析失敗（已重試 %d 次）: %s\n原文: %s",
                             _MAX_RETRY, e, raw_text)
                raise ValueError(
                    f"Gemini OCR JSON 解析失敗（已重試 {_MAX_RETRY} 次）: {e}"
                ) from last_exc

    validated, errors, warnings = validate_and_fix(raw_dict)
    logger.info("[Gemini] 辨識完成，錯誤: %d, 警告: %d", len(errors), len(warnings))
    return validated, errors, warnings
