"""
Path B 合成模組：把空版（Nano Banana）+ 文字層（Playwright PNG）用 Pillow 合成。
"""
from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Optional

from PIL import Image

import config

logger = logging.getLogger(__name__)


def overlay_text_on_blank(
    blank: Image.Image,
    text_layer_bytes: bytes,
    output_path: Optional[Path] = None,
) -> Image.Image:
    """
    Path B 合成主入口。

    Args:
        blank           : generate_layout_blank() 回傳的 RGBA/RGB Image
        text_layer_bytes: html_to_transparent_png() 回傳的透明 PNG bytes
        output_path     : 若給定則同時儲存 JPG，品質 95

    Returns:
        RGB PIL Image（可直接存為 JPG/PDF）
    """
    text_layer = Image.open(io.BytesIO(text_layer_bytes)).convert("RGBA")

    # 尺寸對齊（空版可能因 Gemini aspect_ratio 有微差）
    target = (config.OUTPUT_WIDTH, config.OUTPUT_HEIGHT)
    if blank.size != target:
        blank = blank.resize(target, Image.LANCZOS)
        logger.info("blank resize -> %dx%d", *target)
    if text_layer.size != target:
        text_layer = text_layer.resize(target, Image.LANCZOS)
        logger.info("text_layer resize -> %dx%d", *target)

    # Alpha 合成：空版（底層）+ 文字（頂層）
    composite = Image.alpha_composite(blank.convert("RGBA"), text_layer)
    result = composite.convert("RGB")

    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        result.save(str(output_path), "JPEG", quality=95, optimize=True)
        logger.info("composite saved -> %s", output_path)

    return result


def path_b_render(
    text_data: dict,
    template_id: str = "mountain_green",
    use_cache: bool = True,
    output_path: Optional[Path] = None,
) -> Image.Image:
    """
    Path B 一站式入口：
      1. Nano Banana 生成空版（有快取則跳過）
      2. Playwright 截透明文字層
      3. Pillow alpha 合成

    Args:
        text_data   : generator.generate_text() 的輸出
        template_id : mountain_green / mountain_warm / lotus_gold
        use_cache   : 是否使用 Nano Banana 空版快取
        output_path : 若給定則儲存最終 JPG

    Returns:
        RGB PIL Image
    """
    from renderer.nano_banana_renderer import generate_layout_blank
    from renderer.html_renderer import render_html_textonly, html_to_transparent_png

    # Step 1: 空版（美術層）
    logger.info("Path B Step 1: 取得 Nano Banana 空版 (template=%s)", template_id)
    blank = generate_layout_blank(template_id, use_cache=use_cache)

    # Step 2: 文字層（透明 PNG）
    logger.info("Path B Step 2: 渲染透明文字層...")
    html = render_html_textonly(text_data, template_id)
    text_bytes = html_to_transparent_png(html)
    logger.info("Path B Step 2: 文字層 PNG size=%d bytes", len(text_bytes))

    # Step 3: 合成
    logger.info("Path B Step 3: Pillow alpha 合成...")
    return overlay_text_on_blank(blank, text_bytes, output_path=output_path)


__all__ = ["overlay_text_on_blank", "path_b_render"]
