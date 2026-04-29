"""
美感軸驗證：GPT-4o + Claude Sonnet 雙評審 rubric scoring。
兩個評審各自獨立打分，取共識平均，並列出分歧點。
"""
from __future__ import annotations

import base64
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

RUBRIC = """You are a senior typographer specializing in traditional Chinese ceremonial documents (訃聞).
Compare the REFERENCE image (target) and the CANDIDATE image (generated output).

Score the CANDIDATE on each dimension 1-5:

1. layout_density    — Content density balance (1=too sparse/empty, 5=well-balanced)
2. vertical_typography — Right-to-left vertical text rendering quality
3. decorative_elements — Ornamental frames, borders, 「聞」character frame quality
4. classical_aesthetic — Traditional Chinese obituary aesthetic feel
5. family_section     — Family names matrix organization and clarity
6. overall_solemnity  — Does it convey solemnity and respect?

Then identify the TOP 3 issues preventing CANDIDATE from matching REFERENCE.

Output ONLY valid JSON (no markdown, no explanation):
{
  "scores": {
    "layout_density": <1-5>,
    "vertical_typography": <1-5>,
    "decorative_elements": <1-5>,
    "classical_aesthetic": <1-5>,
    "family_section": <1-5>,
    "overall_solemnity": <1-5>
  },
  "average": <float>,
  "top_issues": ["<issue1>", "<issue2>", "<issue3>"],
  "would_publish": <true|false>
}"""


def _load_b64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def _call_gpt4o(candidate: Path, reference: Path) -> Dict[str, Any]:
    """GPT-4o 評審。"""
    from openai import OpenAI
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))

    resp = client.chat.completions.create(
        model="gpt-4o",
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": RUBRIC},
                {"type": "text", "text": "REFERENCE image (target):"},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_load_b64(reference)}"}},
                {"type": "text", "text": "CANDIDATE image (generated):"},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{_load_b64(candidate)}"}},
            ],
        }],
        response_format={"type": "json_object"},
        max_tokens=500,
    )
    return json.loads(resp.choices[0].message.content)


def _call_claude(candidate: Path, reference: Path) -> Dict[str, Any]:
    """Claude Sonnet 評審（透過 Anthropic SDK）。"""
    try:
        import anthropic
    except ImportError:
        logger.warning("anthropic 套件未安裝，跳過 Claude 評審")
        return {}

    client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))
    ref_b64 = _load_b64(reference)
    cand_b64 = _load_b64(candidate)

    resp = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=500,
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": RUBRIC},
                {"type": "text", "text": "REFERENCE image (target):"},
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": ref_b64}},
                {"type": "text", "text": "CANDIDATE image (generated):"},
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": cand_b64}},
            ],
        }],
    )
    text = resp.content[0].text
    # 找 JSON 區塊
    start = text.find("{")
    end   = text.rfind("}") + 1
    return json.loads(text[start:end]) if start >= 0 else {}


def _diff_scores(a: Dict, b: Dict) -> List[str]:
    """列出兩個評審分歧超過 1 分的維度。"""
    disagreements = []
    a_scores = a.get("scores", {})
    b_scores = b.get("scores", {})
    for dim in a_scores:
        if dim in b_scores and abs(a_scores[dim] - b_scores[dim]) > 1:
            disagreements.append(f"{dim}: GPT4o={a_scores[dim]} vs Claude={b_scores[dim]}")
    return disagreements


def aesthetic_axis_score(
    candidate: Path,
    reference: Path,
    skip_claude: bool = False,
) -> Dict[str, Any]:
    """
    美感軸雙 LLM 評審。

    Returns:
        {
            "gpt4o":         {...},
            "claude":        {...},     # 若未安裝 anthropic 則為 {}
            "consensus_avg": float,
            "disagreements": [...],
        }
    """
    logger.info("美感評審 GPT-4o ...")
    try:
        g4o = _call_gpt4o(candidate, reference)
    except Exception as e:
        logger.error("GPT-4o 評審失敗: %s", e)
        g4o = {}

    claude_result: Dict = {}
    if not skip_claude:
        logger.info("美感評審 Claude ...")
        try:
            claude_result = _call_claude(candidate, reference)
        except Exception as e:
            logger.warning("Claude 評審失敗 (non-fatal): %s", e)

    # 計算共識平均
    avgs = [r.get("average", 0) for r in [g4o, claude_result] if r.get("average")]
    consensus = round(sum(avgs) / len(avgs), 2) if avgs else 0.0

    return {
        "gpt4o":         g4o,
        "claude":        claude_result,
        "consensus_avg": consensus,
        "disagreements": _diff_scores(g4o, claude_result) if g4o and claude_result else [],
    }


__all__ = ["aesthetic_axis_score"]
