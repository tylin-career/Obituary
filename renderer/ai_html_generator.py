"""
Step 2a — AI HTML 生成引擎
呼叫 GPT-4o-mini，將分段文字 JSON → 完整 HTML/CSS 直書排版
"""
import logging
import os
from pathlib import Path

from openai import OpenAI

import config
from renderer.prompts import SYSTEM_PROMPT, build_html_prompt

logger = logging.getLogger(__name__)

# 背景圖路徑對照
BACKGROUND_MAP = {
    "mountain_green": "assets/backgrounds/mountain_green.jpg",
    "mountain_warm":  "assets/backgrounds/mountain_warm.jpg",
    "lotus_gold":     "assets/backgrounds/lotus_gold.jpg",
}


def generate_html(text_data: dict) -> str:
    """
    Step 2a：呼叫 GPT-4o-mini 產出完整 HTML/CSS 字串。

    Args:
        text_data: Step 1 generate_text_ai 的回傳值

    Returns:
        HTML 字串（可直接寫入 .html 檔並由 Playwright 截圖）
    """
    client = OpenAI(api_key=config.OPENAI_API_KEY)

    template_id = text_data.get("template_id", "mountain_green")
    bg_rel = BACKGROUND_MAP.get(template_id, BACKGROUND_MAP["mountain_green"])
    # 轉為絕對路徑（供 Playwright 的 file:/// URL 使用）
    bg_abs = str(Path(bg_rel).resolve())
    bg_exists = Path(bg_abs).exists()
    if not bg_exists:
        logger.warning("背景圖不存在：%s，將使用漸層替代", bg_abs)

    font_path = str(Path(config.FONT_PATH).resolve())
    font_exists = Path(font_path).exists()
    if not font_exists:
        logger.warning("字型不存在：%s，將使用系統預設字型", font_path)

    user_msg = build_html_prompt(
        text_data=text_data,
        bg_path=bg_abs if bg_exists else None,
        font_path=font_path if font_exists else "",
    )

    logger.info("Step 2a: 呼叫 GPT-4o-mini 生成 HTML 排版")

    response = client.chat.completions.create(
        model=config.OPENAI_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": user_msg},
        ],
        max_tokens=8000,
        temperature=0.2,
    )

    raw = response.choices[0].message.content.strip()

    # 清理 AI 可能加的 markdown code block
    if raw.startswith("```html"):
        raw = raw[7:]
    elif raw.startswith("```"):
        raw = raw[3:]
    if raw.endswith("```"):
        raw = raw[:-3]
    raw = raw.strip()

    if not raw.startswith("<!DOCTYPE") and not raw.startswith("<html"):
        logger.error("Step 2a 回傳非 HTML 內容前 200 字元：%s", raw[:200])
        raise ValueError("AI 排版回傳非 HTML 格式，請重試")

    logger.info("Step 2a 完成：HTML 長度 %d 字元", len(raw))
    return raw
