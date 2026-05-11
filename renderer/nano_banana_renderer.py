"""
Nano Banana (Gemini image generation) 渲染器

Path B — generate_layout_blank():
    生成「空版」美術層（無任何中文字）
    結果依 content-addressable hash 快取，相同輸入不重複付費

Path C — generate_full_obituary() [實驗]:
    讓 Gemini 根據 reference image + 文字內容一次生成完整訃聞
    文字準確度不保證，僅供品質上限探索

composite_text_on_blank():
    Path B 合成：把 HTML 渲染的透明文字層疊加到空版上
"""
from __future__ import annotations

import hashlib
import io
import logging
import os
from pathlib import Path
from typing import Optional

from PIL import Image

logger = logging.getLogger(__name__)

# ── 快取設定 ─────────────────────────────────────────────────────
import config as _cfg

_CACHE_DIR = _cfg.BASE_DIR / "cache" / "nano_banana"
_CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _cache_key(template_id: str, prompt_version: str, reference_md5: str = "") -> str:
    raw = f"{template_id}|{prompt_version}|{reference_md5}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def _load_cache(key: str) -> Optional[Image.Image]:
    path = _CACHE_DIR / f"{key}.png"
    if path.exists():
        logger.info("Nano Banana cache hit: %s", key)
        return Image.open(path).convert("RGBA")
    return None


def _save_cache(key: str, img: Image.Image) -> None:
    path = _CACHE_DIR / f"{key}.png"
    img.save(str(path), "PNG")
    logger.info("Nano Banana cache saved: %s", key)


# ── Gemini Client ────────────────────────────────────────────────
def _get_client():
    try:
        from google import genai
        from google.genai import types  # noqa: F401
    except ImportError as e:
        raise RuntimeError("請安裝 google-genai: pip install google-genai") from e

    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY 未設定，請在 .env 加入")
    return genai.Client(api_key=api_key)


# ── Imagen 模型 ──────────────────────────────────────────────
# imagen-3.0-generate-001 已從 v1beta API 下架（404 NOT_FOUND）。
# 可選：imagen-4.0-generate-001（標準）/ -fast-generate-001（便宜快）
#       / -ultra-generate-001（最高品質）。
# Path B 用途是「裝飾美術層」，選標準版品質/成本平衡最佳。
_IMAGEN_MODEL = "imagen-4.0-generate-001"


# ── Path B：空版生成 ─────────────────────────────────────────────
def generate_layout_blank(
    template_id: str,
    use_cache: bool = True,
) -> Image.Image:
    """
    生成「空版」美術層（無任何文字）。
    結果會快取：相同 template_id + prompt_version 不重複呼叫 API。

    Returns: RGBA PIL Image (3508x2480)
    """
    from renderer.nano_banana_prompts import LAYOUT_PROMPTS, PROMPT_VERSION

    prompt = LAYOUT_PROMPTS.get(template_id, LAYOUT_PROMPTS["mountain_green"])
    cache_key = _cache_key(template_id, PROMPT_VERSION)

    if use_cache:
        cached = _load_cache(cache_key)
        if cached is not None:
            return cached

    logger.info("Nano Banana: 生成空版 template_id=%s ...", template_id)
    from google.genai import types

    client = _get_client()
    response = client.models.generate_images(
        model=_IMAGEN_MODEL,
        prompt=prompt,
        config=types.GenerateImagesConfig(
            number_of_images=1,
            aspect_ratio="4:3",         # 接近 A4 橫向 (3508:2480 ≈ 1.414:1)
            output_mime_type="image/png",
        ),
    )

    if not response.generated_images:
        raise RuntimeError("Nano Banana 未回傳圖片，可能被安全審查攔截")

    img_bytes = response.generated_images[0].image.image_bytes
    img = Image.open(io.BytesIO(img_bytes)).convert("RGBA")

    # resize 到精確的 3508x2480
    target_w, target_h = _cfg.OUTPUT_WIDTH, _cfg.OUTPUT_HEIGHT
    if img.size != (target_w, target_h):
        img = img.resize((target_w, target_h), Image.LANCZOS)
        logger.info("Nano Banana: resize %s -> %dx%d", img.size, target_w, target_h)

    if use_cache:
        _save_cache(cache_key, img)

    return img


# ── Path B：合成 ─────────────────────────────────────────────────
def composite_text_on_blank(
    blank: Image.Image,
    text_layer_bytes: bytes,
) -> Image.Image:
    """
    把 HTML 渲染的透明文字層（PNG bytes）疊加到空版上。

    Args:
        blank: generate_layout_blank() 回傳的 RGBA Image
        text_layer_bytes: html_to_transparent_png() 回傳的 PNG bytes

    Returns: RGB PIL Image（可直接存為 JPG）
    """
    text_layer = Image.open(io.BytesIO(text_layer_bytes)).convert("RGBA")

    if text_layer.size != blank.size:
        text_layer = text_layer.resize(blank.size, Image.LANCZOS)

    # Alpha 合成：blank 在底，text_layer 在頂
    composite = Image.alpha_composite(blank.convert("RGBA"), text_layer)
    return composite.convert("RGB")


# ── Path C：全文字生成（實驗）────────────────────────────────────
def generate_full_obituary(
    text_data: dict,
    reference_image_path: Path,
    template_id: str = "mountain_green",
) -> Image.Image:
    """
    Path C：讓 Gemini 根據 reference image + 文字一次生成完整訃聞。
    文字準確度不保證。僅用於品質上限探索。
    """
    from renderer.nano_banana_prompts import FULL_GENERATION_PROMPT
    from google.genai import types

    # 組合文字內容給 prompt
    body_text = "\n".join(text_data.get("body", []))
    family_lines = []
    for m in text_data.get("family", []):
        role = getattr(m, "role", m.get("role", "")) if not isinstance(m, dict) else m.get("role", "")
        name = getattr(m, "name", m.get("name", "")) if not isinstance(m, dict) else m.get("name", "")
        family_lines.append(f"{role}：{name}")

    content_str = (
        f"【標題】{text_data.get('header', '')}\n"
        f"【稱謂】{text_data.get('title', '')}\n"
        f"【主文】\n{body_text}\n"
        f"【家屬】\n" + "\n".join(family_lines) + "\n"
        f"【署名】{text_data.get('sign_off', '同　泣　啟')}"
    )
    prompt = FULL_GENERATION_PROMPT.format(content=content_str)

    logger.info("Path C: 生成完整訃聞（含文字）...")
    ref_bytes = reference_image_path.read_bytes()

    client = _get_client()
    response = client.models.generate_content(
        model="gemini-2.5-flash",  # multimodal + image output
        contents=[
            {
                "role": "user",
                "parts": [
                    {"inline_data": {"mime_type": "image/jpeg", "data": ref_bytes}},
                    {"text": prompt},
                ],
            }
        ],
        config=types.GenerateContentConfig(
            response_modalities=["IMAGE", "TEXT"],
        ),
    )

    for part in response.candidates[0].content.parts:
        if hasattr(part, "inline_data") and part.inline_data:
            img = Image.open(io.BytesIO(part.inline_data.data)).convert("RGB")
            target_w, target_h = _cfg.OUTPUT_WIDTH, _cfg.OUTPUT_HEIGHT
            if img.size != (target_w, target_h):
                img = img.resize((target_w, target_h), Image.LANCZOS)
            return img

    raise RuntimeError("Path C: Gemini 未回傳圖片")


__all__ = [
    "generate_layout_blank",
    "composite_text_on_blank",
    "generate_full_obituary",
]
