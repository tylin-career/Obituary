"""
文字軸驗證：對產出圖跑 GPT-4o-mini OCR，與 ground_truth 比對。
確保重要欄位（亡者姓名、廳名、日期、家屬姓名）無錯字。
"""
from __future__ import annotations

import base64
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def _image_to_b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def ocr_rendered_image(image_path: Path) -> str:
    """用 GPT-4o-mini 對產出圖做 OCR，回傳辨識到的純文字。"""
    from openai import OpenAI
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
    b64 = _image_to_b64(image_path)
    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text":
                    "這是一張中文訃聞圖片。請完整辨識圖中所有可見的中文字，"
                    "依版面順序列出（直書由右至左）。只輸出辨識到的文字，不要加說明。"},
                {"type": "image_url", "image_url": {
                    "url": f"data:image/jpeg;base64,{b64}"
                }},
            ],
        }],
        max_tokens=1000,
    )
    return resp.choices[0].message.content or ""


def _extract_key_fields(gt: Dict[str, Any]) -> Dict[str, List[str]]:
    """從 ground_truth dict 抽出關鍵文字欄位。"""
    fields: Dict[str, List[str]] = {}

    # 亡者姓名
    fields["deceased_name"] = [gt["deceased"]["name"]]

    # 廳名
    fields["venue_hall"] = [gt["ceremony"]["venue_hall"]]

    # 日期（民國年月日）
    d = gt["ceremony"]["date"]
    fields["ceremony_date"] = [str(d["roc_year"]), str(d["month"]), str(d["day"])]

    # 家屬姓名（前 5 位）
    names = [m["name"] for m in gt.get("family_members", [])[:5]]
    fields["family_names"] = names

    return fields


def text_axis_score(
    rendered_image: Path,
    ground_truth: Dict[str, Any],
    verbose: bool = False,
) -> Dict[str, Any]:
    """
    文字軸評分。

    Returns:
        {
            "score": 0.0~1.0,
            "key_field_match": {"deceased_name": bool, "venue_hall": bool, ...},
            "ocr_text": str,         # 完整 OCR 結果
            "missing": [...],        # 關鍵字串未找到
        }
    """
    try:
        ocr_text = ocr_rendered_image(rendered_image)
    except Exception as e:
        logger.error("OCR 失敗: %s", e)
        return {"score": 0.0, "error": str(e), "key_field_match": {}, "ocr_text": "", "missing": []}

    if verbose:
        logger.info("OCR 結果 (%d chars): %s...", len(ocr_text), ocr_text[:200])

    key_fields = _extract_key_fields(ground_truth)
    results: Dict[str, bool] = {}
    missing: List[str] = []

    for field, expected_list in key_fields.items():
        all_found = all(exp in ocr_text for exp in expected_list if exp)
        results[field] = all_found
        if not all_found:
            missing.extend([e for e in expected_list if e and e not in ocr_text])

    passed = sum(results.values())
    total  = len(results)
    score  = passed / total if total > 0 else 0.0

    return {
        "score": round(score, 3),
        "key_field_match": results,
        "ocr_text": ocr_text,
        "missing": missing,
        "passed": passed,
        "total": total,
    }


__all__ = ["text_axis_score", "ocr_rendered_image"]
