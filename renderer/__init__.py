"""
渲染管線公開介面（v4）。

Path A：v3 純 HTML（Jinja2 + Playwright）—— fallback、速度最快
Path B：混合（Nano Banana 空版 + HTML 文字 + Pillow 合成）—— 主路徑
Path C：全 Nano Banana（實驗，品質上限探索）
"""
from typing import Any, Dict, Literal, Optional
from pathlib import Path
from PIL import Image

import config

# v3 HTML 管線（Path A）
from .html_renderer import (
    render_html,
    render_html_textonly,
    html_to_image_bytes,
    html_to_transparent_png,
    html_to_pdf_bytes,
    html_to_pillow,
    compose_html,
)

# Path B 合成
from .composite import path_b_render, overlay_text_on_blank

# Nano Banana（Path B 空版 + Path C 全生成）
from .nano_banana_renderer import (
    generate_layout_blank,
    composite_text_on_blank,
    generate_full_obituary,
)

# v1 Pillow 管線（fallback）
from .compositor import compose as compose_pillow
from .pdf_export import save_jpg, save_pdf


def render(
    req,                                         # ObituaryRequest
    path: Literal["A", "B", "C"] = "A",
    use_cache: bool = True,
    output_path: Optional[Path] = None,
) -> Image.Image:
    """
    主入口：依 path 選擇管線。

    Path A: v3 純 HTML（無 AI 成本，最穩定，預設）
    Path B: 混合管線（Nano Banana 空版 + HTML 文字）
    Path C: 全 Nano Banana 純生成（實驗用）
    """
    from generator import generate_text

    text_data = generate_text(req)
    template_id = getattr(req, "template_id", "mountain_green") or "mountain_green"

    if path == "B":
        return path_b_render(text_data, template_id,
                             use_cache=use_cache, output_path=output_path)
    elif path == "C":
        # Path C 需要 reference image
        ref = _find_reference(template_id)
        img = generate_full_obituary(text_data, ref, template_id)
        if output_path:
            img.save(str(output_path), "JPEG", quality=95)
        return img
    else:
        # Path A
        return compose_html(text_data, template_id)


def _find_reference(template_id: str) -> Path:
    """找 reference image（Path C 用）。"""
    mapping = {
        "mountain_green": "001_chen_boyan",
        "mountain_warm":  "002_hou_quanfeng",
        "lotus_gold":     "003_wu_yelin",
    }
    sid = mapping.get(template_id, "001_chen_boyan")
    ref = config.BASE_DIR / "samples" / sid / "output.jpg"
    if not ref.exists():
        ref = config.BASE_DIR / "output" / "1_output.jpg"
    return ref


def compose(
    text_data: Dict[str, Any],
    template_id: str = "mountain_green",
    preview: bool = False,
) -> Image.Image:
    """
    向後相容入口（v3 介面）。根據 config.RENDER_BACKEND 選管線。
    """
    backend = (config.RENDER_BACKEND or "html").lower()
    if backend == "pillow":
        return compose_pillow(text_data, template_id)
    return compose_html(text_data, template_id, preview=preview)


__all__ = [
    # 主要入口
    "render",
    "compose",
    # Path A
    "compose_html",
    "compose_pillow",
    "render_html",
    "render_html_textonly",
    "html_to_image_bytes",
    "html_to_transparent_png",
    "html_to_pdf_bytes",
    "html_to_pillow",
    # Path B
    "path_b_render",
    "overlay_text_on_blank",
    "generate_layout_blank",
    # Path C
    "generate_full_obituary",
    # 共用
    "save_jpg",
    "save_pdf",
]
