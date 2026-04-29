"""
綜合判定：整合三軸分數，決定是否通過。
Pass 條件（全部符合）：
  - text.key_field_match 全部 True
  - structure.ssim.weighted >= 0.45  (Path A 基準；Path B 目標 0.55)
  - aesthetic.consensus_avg >= 3.5
"""
from __future__ import annotations

from typing import Any, Dict, List


def final_verdict(
    text_score: Dict[str, Any],
    struct_score: Dict[str, Any],
    aesthetic_score: Dict[str, Any],
    ssim_threshold: float = 0.45,
    aesthetic_threshold: float = 3.5,
) -> Dict[str, Any]:
    """
    Returns:
        {
            "passed": bool,
            "scores": {"text": float, "structure": float, "aesthetic": float},
            "blockers": [...],
            "improvements": [...],
        }
    """
    blockers: List[str] = []

    # 文字軸
    key_match = text_score.get("key_field_match", {})
    failed_keys = [k for k, v in key_match.items() if not v]
    if failed_keys:
        blockers.append(f"文字軸：關鍵欄位未通過 {failed_keys}")

    # 結構軸
    struct_weighted = struct_score.get("ssim", {}).get("weighted", 0.0)
    if struct_weighted < ssim_threshold:
        blockers.append(
            f"結構軸：SSIM weighted={struct_weighted:.3f} < 閾值 {ssim_threshold}"
        )

    # 美感軸
    aesthetic_avg = aesthetic_score.get("consensus_avg", 0.0)
    if aesthetic_avg < aesthetic_threshold:
        blockers.append(
            f"美感軸：雙評審平均={aesthetic_avg:.2f} < 閾值 {aesthetic_threshold}"
        )

    # 改進建議（來自 LLM 評審）
    improvements: List[str] = []
    for reviewer in ["gpt4o", "claude"]:
        issues = aesthetic_score.get(reviewer, {}).get("top_issues", [])
        improvements.extend(issues)
    improvements = list(dict.fromkeys(improvements))[:5]  # 去重，最多 5 條

    return {
        "passed":   len(blockers) == 0,
        "blockers": blockers,
        "scores": {
            "text":      round(text_score.get("score", 0), 3),
            "structure": round(struct_weighted, 3),
            "aesthetic": round(aesthetic_avg, 2),
        },
        "improvements": improvements,
        "would_publish": aesthetic_score.get("gpt4o", {}).get("would_publish", False)
                      or aesthetic_score.get("claude", {}).get("would_publish", False),
    }


__all__ = ["final_verdict"]
