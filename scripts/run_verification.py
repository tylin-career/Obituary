"""
一鍵跑全集三軸驗證，產生 reports/run_YYYYMMDD_HHMM.html 比對報告。

用法：
  python scripts/run_verification.py --path A        # 只跑 Path A
  python scripts/run_verification.py --path all      # 三條路徑
  python scripts/run_verification.py --samples 001   # 只跑特定樣本
  python scripts/run_verification.py --skip-llm      # 跳過 LLM 美感評分（節省成本）
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).parent.parent
sys.path.insert(0, str(BASE))

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("run_verification")


def load_ground_truth(sample_dir: Path) -> dict:
    return json.loads((sample_dir / "ground_truth.json").read_text(encoding="utf-8"))


def run_path_a(sample_dir: Path, gt: dict) -> Path:
    """跑 Path A（v3 純 HTML）。"""
    from models import ObituaryRequest
    from generator import generate_text
    from renderer.html_renderer import render_html, html_to_image_bytes
    import config

    req = ObituaryRequest(**{k: v for k, v in gt.items()
                             if k not in ("sample_id", "metadata")})
    text = generate_text(req)
    html = render_html(text, req.template_id or "mountain_green")
    img_bytes = html_to_image_bytes(html)

    out = sample_dir / "results" / "path_a.jpg"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(img_bytes)
    logger.info("Path A 完成: %s", out)
    return out


def run_path_b(sample_dir: Path, gt: dict) -> Path:
    """跑 Path B（混合：Nano Banana + HTML 文字）。"""
    from models import ObituaryRequest
    from generator import generate_text
    from renderer.composite import path_b_render

    req = ObituaryRequest(**{k: v for k, v in gt.items()
                             if k not in ("sample_id", "metadata")})
    text = generate_text(req)
    out = sample_dir / "results" / "path_b.jpg"
    img = path_b_render(text, req.template_id or "mountain_green", output_path=out)
    logger.info("Path B 完成: %s (%dx%d)", out, *img.size)
    return out


def run_path_c(sample_dir: Path, gt: dict) -> Path:
    """跑 Path C（全 Nano Banana 純生成，實驗）。"""
    from models import ObituaryRequest
    from generator import generate_text
    from renderer.nano_banana_renderer import generate_full_obituary

    req = ObituaryRequest(**{k: v for k, v in gt.items()
                             if k not in ("sample_id", "metadata")})
    text = generate_text(req)
    reference = sample_dir / "output.jpg"

    img = generate_full_obituary(text, reference, req.template_id or "mountain_green")
    out = sample_dir / "results" / "path_c.jpg"
    out.parent.mkdir(exist_ok=True)
    img.save(str(out), "JPEG", quality=95)
    logger.info("Path C 完成: %s", out)
    return out


def verify_result(rendered: Path, reference: Path, gt: dict,
                  skip_llm: bool = False) -> dict:
    """三軸驗證。"""
    from verify.text_check import text_axis_score
    from verify.structure_check import structure_axis_score
    from verify.aesthetic_check import aesthetic_axis_score
    from verify.verdict import final_verdict

    logger.info("驗證: %s", rendered.name)
    text_s   = text_axis_score(rendered, gt)
    struct_s = structure_axis_score(rendered, reference, skip_clip=True)
    aesth_s  = aesthetic_axis_score(rendered, reference,
                                    skip_claude=skip_llm) if not skip_llm else {}
    verdict  = final_verdict(text_s, struct_s, aesth_s) if not skip_llm else {
        "passed": None, "scores": {}, "blockers": ["skip_llm=True"], "improvements": []
    }

    return {
        "text":      text_s,
        "structure": struct_s,
        "aesthetic": aesth_s,
        "verdict":   verdict,
    }


def generate_html_report(results: list, run_ts: str) -> str:
    """產生 HTML 並排比對報告。"""
    rows = ""
    for r in results:
        sid    = r["sample_id"]
        path   = r["path"]
        v      = r.get("verdict", {})
        passed = v.get("passed")
        badge  = ('<span style="color:green">PASS</span>' if passed
                  else '<span style="color:red">FAIL</span>' if passed is False
                  else '<span style="color:grey">N/A</span>')
        scores = v.get("scores", {})
        issues = "<br>".join(v.get("blockers", []) + v.get("improvements", [])[:2])
        rendered_img = r.get("rendered_path", "")
        ref_img      = r.get("reference_path", "")

        rows += f"""
        <tr>
          <td>{sid}</td><td>Path {path}</td>
          <td>{badge}</td>
          <td>文:{scores.get("text","-")}<br>結:{scores.get("structure","-")}<br>美:{scores.get("aesthetic","-")}</td>
          <td style="font-size:11px">{issues[:200]}</td>
          <td><img src="{ref_img}" style="height:120px" title="reference"></td>
          <td><img src="{rendered_img}" style="height:120px" title="rendered"></td>
        </tr>"""

    return f"""<!DOCTYPE html>
<html lang="zh-TW"><head><meta charset="UTF-8">
<title>訃聞渲染驗證報告 {run_ts}</title>
<style>
  body{{font-family:sans-serif;font-size:14px;padding:20px}}
  table{{border-collapse:collapse;width:100%}}
  th,td{{border:1px solid #ccc;padding:6px 10px;vertical-align:top}}
  th{{background:#f5f5f5}}
</style></head>
<body>
<h1>訃聞渲染驗證報告</h1>
<p>產出時間：{run_ts} | 共 {len(results)} 筆</p>
<table>
  <tr><th>樣本</th><th>管線</th><th>判定</th><th>分數</th><th>問題/建議</th>
      <th>Reference</th><th>Rendered</th></tr>
  {rows}
</table>
</body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--path", default="A", choices=["A", "B", "C", "all"])
    ap.add_argument("--samples", default="all")
    ap.add_argument("--skip-llm", action="store_true", help="跳過 LLM 美感評分")
    args = ap.parse_args()

    samples_root = BASE / "samples"
    if args.samples == "all":
        sample_dirs = sorted(d for d in samples_root.iterdir()
                             if d.is_dir() and not d.name.startswith("_"))
    else:
        sample_dirs = [samples_root / s for s in args.samples.split(",")]

    paths = ["A", "B", "C"] if args.path == "all" else [args.path]

    all_results = []
    run_ts = datetime.now().strftime("%Y%m%d_%H%M")

    for sample_dir in sample_dirs:
        gt_file = sample_dir / "ground_truth.json"
        if not gt_file.exists():
            logger.warning("跳過 %s（無 ground_truth.json）", sample_dir.name)
            continue
        gt = json.loads(gt_file.read_text(encoding="utf-8"))

        for p in paths:
            try:
                if p == "A":
                    rendered = run_path_a(sample_dir, gt)
                elif p == "B":
                    rendered = run_path_b(sample_dir, gt)
                else:
                    rendered = run_path_c(sample_dir, gt)

                reference = sample_dir / "output.jpg"
                scores = verify_result(rendered, reference, gt, skip_llm=args.skip_llm)
                all_results.append({
                    "sample_id": sample_dir.name,
                    "path": p,
                    "rendered_path": str(rendered),
                    "reference_path": str(reference),
                    **scores,
                })

                v = scores.get("verdict", {})
                status = "PASS" if v.get("passed") else "FAIL"
                logger.info("%s Path%s: %s (struct=%.3f)",
                            sample_dir.name, p, status,
                            scores["structure"]["ssim"]["weighted"])

            except Exception as e:
                logger.error("%s Path%s 失敗: %s", sample_dir.name, p, e, exc_info=True)
                all_results.append({
                    "sample_id": sample_dir.name, "path": p,
                    "error": str(e), "verdict": {"passed": False, "scores": {}, "blockers": [str(e)], "improvements": []},
                })

    # 產生報告
    report_dir = BASE / "reports"
    report_dir.mkdir(exist_ok=True)
    report_path = report_dir / f"run_{run_ts}.html"
    report_path.write_text(generate_html_report(all_results, run_ts), encoding="utf-8")
    logger.info("報告已產生: %s", report_path)

    # Summary table
    print("\n" + "="*60)
    print(f"{'樣本':<20} {'Path':<6} {'通過':<6} {'結構':>6} {'美感':>6}")
    print("-"*60)
    for r in all_results:
        v = r.get("verdict", {})
        sc = v.get("scores", {})
        status = "PASS" if v.get("passed") else ("FAIL" if v.get("passed") is False else "N/A")
        print(f"{r['sample_id'][:18]:<20} {r['path']:<6} {status:<6} "
              f"{sc.get('structure', '-'):>6} {sc.get('aesthetic', '-'):>6}")
    print("="*60)


if __name__ == "__main__":
    main()
