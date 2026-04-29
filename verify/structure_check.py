"""
結構軸驗證：SSIM 灰階結構相似度 + CLIP embedding cosine。
分區 SSIM 能指出哪個版面區塊劣化最嚴重。
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Any, Optional

import numpy as np

logger = logging.getLogger(__name__)

# Grid 分區定義（對應 obituary.html.j2 的 grid-template-areas）
# 格式：(y_start_pct, y_end_pct, x_start_pct, x_end_pct)
_REGIONS = {
    "left_panel": (0.0, 1.0,  0.0, 0.25),
    "header":     (0.0, 0.08, 0.25, 1.0),
    "body":       (0.08, 0.62, 0.25, 1.0),
    "family":     (0.62, 0.92, 0.25, 1.0),
    "signoff":    (0.92, 1.0,  0.25, 1.0),
}


def _load_gray(path: Path, size=(1754, 1240)) -> np.ndarray:
    """載入圖片、灰階化、縮放到標準尺寸。"""
    from PIL import Image
    img = Image.open(path).convert("L").resize(size, Image.LANCZOS)
    return np.array(img, dtype=np.float32)


def _region_crop(arr: np.ndarray, region: tuple) -> np.ndarray:
    h, w = arr.shape
    y0, y1, x0, x1 = region
    return arr[int(h*y0):int(h*y1), int(w*x0):int(w*x1)]


def ssim_score(rendered: Path, reference: Path) -> Dict[str, float]:
    """全圖 + 分區 SSIM。"""
    from skimage.metrics import structural_similarity as ssim

    actual   = _load_gray(rendered)
    expected = _load_gray(reference)

    global_ssim = float(ssim(actual, expected, data_range=255))

    region_ssim: Dict[str, float] = {}
    for name, bounds in _REGIONS.items():
        a_crop = _region_crop(actual,   bounds)
        e_crop = _region_crop(expected, bounds)
        if a_crop.size > 0 and e_crop.size > 0:
            region_ssim[name] = float(ssim(a_crop, e_crop, data_range=255))

    # 加權平均（主文區與家屬區權重較高）
    weights = {"left_panel": 0.15, "header": 0.10,
               "body": 0.35, "family": 0.30, "signoff": 0.10}
    weighted = sum(region_ssim.get(k, 0) * w for k, w in weights.items())

    return {
        "global":   round(global_ssim, 4),
        "regions":  {k: round(v, 4) for k, v in region_ssim.items()},
        "weighted": round(weighted, 4),
    }


def clip_cosine(rendered: Path, reference: Path) -> float:
    """CLIP image embedding cosine similarity（本地模型）。"""
    try:
        from transformers import CLIPProcessor, CLIPModel
        import torch
        from PIL import Image

        model_name = "openai/clip-vit-base-patch32"
        model     = CLIPModel.from_pretrained(model_name)
        processor = CLIPProcessor.from_pretrained(model_name)

        imgs = [Image.open(rendered).convert("RGB"),
                Image.open(reference).convert("RGB")]
        inputs = processor(images=imgs, return_tensors="pt", padding=True)

        with torch.no_grad():
            feats = model.get_image_features(**inputs)
            feats = feats / feats.norm(dim=-1, keepdim=True)

        cos = float((feats[0] * feats[1]).sum())
        return round(cos, 4)

    except Exception as e:
        logger.warning("CLIP cosine 計算失敗（可能未安裝 transformers）: %s", e)
        return -1.0


def structure_axis_score(
    rendered: Path,
    reference: Path,
    skip_clip: bool = False,
) -> Dict[str, Any]:
    """
    結構軸評分。

    Returns:
        {
            "ssim": {"global": float, "regions": {...}, "weighted": float},
            "clip_cosine": float,   # -1 表示未計算
            "overall": float,       # 加權總分（SSIM 0.7 + CLIP 0.3）
        }
    """
    ssim_result = ssim_score(rendered, reference)
    clip = clip_cosine(rendered, reference) if not skip_clip else -1.0

    # 整體分數
    if clip >= 0:
        overall = ssim_result["weighted"] * 0.7 + clip * 0.15 + 0.15
    else:
        overall = ssim_result["weighted"]

    return {
        "ssim":        ssim_result,
        "clip_cosine": clip,
        "overall":     round(overall, 4),
    }


__all__ = ["structure_axis_score", "ssim_score", "clip_cosine"]
