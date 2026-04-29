#!/usr/bin/env python3
"""
validate_render.py — 訃聞渲染截斷驗證 Pipeline
===============================================
Layer 5: Playwright DOM overflow 檢查（不需要實際渲染 JPG）
Layer 6: PIL 像素邊緣分析（偵測圖片中截斷的深色像素）

用法：
  # 對 sample 001 做完整驗證（Path A，含 Layer 5+6）
  python scripts/validate_render.py --sample 001_chen_boyan

  # 對已有的 JPG 只做 Layer 6 像素分析
  python scripts/validate_render.py --jpg generated/smoke_test.jpg

  # 對所有 samples 批次驗證
  python scripts/validate_render.py --all --path A

退出碼：
  0 = 全部通過
  1 = 有任何 Layer 失敗
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import tempfile
from pathlib import Path

# ── 加入專案根目錄到 sys.path ───────────────────────────────────
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import config

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s %(message)s",
)
logger = logging.getLogger("validate_render")


# ══════════════════════════════════════════════════════════════════
# Layer 1-3 快速語法檢查（複用）
# ══════════════════════════════════════════════════════════════════

def check_syntax(files: list[str]) -> bool:
    """對指定 .py 檔做 ast.parse 語法驗證。"""
    import ast
    ok = True
    for rel in files:
        f = PROJECT_ROOT / rel
        if not f.exists():
            logger.warning("[Layer1] 找不到 %s，跳過", rel)
            continue
        try:
            ast.parse(f.read_text(encoding="utf-8"))
            logger.info("[Layer1][OK] %s", rel)
        except SyntaxError as e:
            logger.error("[Layer1][FAIL] %s: %s", rel, e)
            ok = False
    return ok


def check_templates() -> bool:
    """Jinja2 模板語法驗證。"""
    from jinja2 import Environment, FileSystemLoader, TemplateSyntaxError
    env = Environment(
        loader=FileSystemLoader(str(config.RENDERER_TEMPLATES_DIR))
    )
    # 必須註冊專案自訂 filter，否則 Jinja2 解析時報 "No filter named 'pt'"
    env.filters["pt"] = lambda v: f"{round(float(v) * 300 / 72)}px"
    ok = True
    for tmpl in ["obituary.html.j2", "obituary_textonly.html.j2"]:
        try:
            env.get_template(tmpl)
            logger.info("[Layer2][OK] %s", tmpl)
        except TemplateSyntaxError as e:
            logger.error("[Layer2][FAIL] %s: %s", tmpl, e)
            ok = False
    return ok


# ══════════════════════════════════════════════════════════════════
# Layer 5 — Playwright DOM overflow 分析
# ══════════════════════════════════════════════════════════════════

_DOM_CHECK_JS = """
() => {
    const W = document.documentElement.clientWidth;
    const H = document.documentElement.clientHeight;
    const results = {};

    // 1. 各區塊邊界溢出
    const areas = [
        '.body', '.family', '.signoff', '.header',
        '.left-panel', '.wen', '.subtitle', '.bottom-row'
    ];
    // .decline 是選擇性元素（decline_gifts=False 時不渲染），單獨處理
    const declineEl = document.querySelector('.decline');
    if (declineEl) {
        const r = declineEl.getBoundingClientRect();
        if (r.right  > W + 2) overflow_areas.push('.decline:right=' + Math.round(r.right));
        if (r.bottom > H + 2) overflow_areas.push('.decline:bottom=' + Math.round(r.bottom));
    }
    const overflow_areas = [];
    areas.forEach(sel => {
        const el = document.querySelector(sel);
        if (!el) { overflow_areas.push(sel + ':missing'); return; }
        const r = el.getBoundingClientRect();
        if (r.right  > W + 2) overflow_areas.push(sel + ':right=' + Math.round(r.right));
        if (r.bottom > H + 2) overflow_areas.push(sel + ':bottom=' + Math.round(r.bottom));
        if (r.top    < -2)    overflow_areas.push(sel + ':top=' + Math.round(r.top));
    });
    results.overflow_areas = overflow_areas;

    // 2. .body 水平滾動（欄數超載）
    const body = document.querySelector('.body');
    results.body_scroll_overflow = body
        ? (body.scrollWidth - body.clientWidth)
        : -1;

    // 3. .body 單欄垂直溢出（三軸檢查的核心 — 舊版遺漏此項）
    let body_col_overflow = [];
    if (body) {
        const cb = body.getBoundingClientRect();
        for (const sp of body.querySelectorAll('.title, .para')) {
            const r = sp.getBoundingClientRect();
            if (r.bottom > cb.bottom + 2)
                body_col_overflow.push('bottom+' + Math.round(r.bottom - cb.bottom) + 'px');
            if (r.left < cb.left - 2)
                body_col_overflow.push('left-' + Math.round(cb.left - r.left) + 'px');
        }
    }
    results.body_col_overflow = body_col_overflow;

    // 4. signoff 三字是否都在畫面內
    const signoff = document.querySelector('.signoff');
    const signoff_ok = signoff
        ? (signoff.getBoundingClientRect().bottom <= H + 2)
        : false;
    results.signoff_visible = signoff_ok;

    // 5. 標題 .title span 是否完全可見
    const title = document.querySelector('.body .title');
    results.title_ok = title
        ? (title.getBoundingClientRect().right <= W + 2)
        : false;

    // 6. 最後一個 para 是否在畫面內（垂直-rl 最後欄靠左）
    const paras = document.querySelectorAll('.body .para');
    let last_para_ok = true;
    if (paras.length > 0) {
        const last = paras[paras.length - 1].getBoundingClientRect();
        last_para_ok = (last.left >= -2);
    }
    results.last_para_ok = last_para_ok;
    results.para_count = paras.length;

    // 7. family 區塊欄垂直溢出（4 軸：bottom / top / left + scroll）
    const fam = document.querySelector('.family');
    let fam_col_overflow = [];
    if (fam) {
        const fb = fam.getBoundingClientRect();
        for (const g of fam.querySelectorAll('.group')) {
            const r = g.getBoundingClientRect();
            if (r.bottom > fb.bottom + 2)
                fam_col_overflow.push('bottom+' + Math.round(r.bottom - fb.bottom) + 'px');
            if (r.top < fb.top - 2)
                fam_col_overflow.push('top-' + Math.round(fb.top - r.top) + 'px');
            if (r.left < fb.left - 2)
                fam_col_overflow.push('left-' + Math.round(fb.left - r.left) + 'px');
        }
    }
    results.fam_col_overflow = fam_col_overflow;

    // 8. family 區塊 groups 數量
    results.family_groups = document.querySelectorAll('.family .group').length;

    return results;
}
"""


def layer5_dom_check(html: str, width: int, height: int) -> dict:
    """
    在 Playwright 頁面中執行 JS DOM 分析。
    回傳 {'pass': bool, 'details': dict, 'issues': list[str]}
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        logger.error("[Layer5] Playwright 未安裝")
        return {"pass": False, "issues": ["playwright not installed"]}

    with tempfile.NamedTemporaryFile(
        suffix=".html", delete=False, mode="w", encoding="utf-8"
    ) as tmp:
        tmp.write(html)
        tmp_path = Path(tmp.name)

    issues: list[str] = []
    details: dict = {}

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            page = browser.new_page(
                viewport={"width": width, "height": height},
                device_scale_factor=1,
            )
            page.goto(tmp_path.as_uri(), wait_until="domcontentloaded")

            # 等字型 ready
            try:
                page.wait_for_function(
                    "window.__obituary_ready__ === true", timeout=15_000
                )
            except Exception:
                logger.warning("[Layer5] 字型 ready flag 超時，仍繼續分析")

            # 先跑 autofit（重現實際渲染狀態）
            _autofit_js(page)

            # 執行 DOM 檢查
            details = page.evaluate(_DOM_CHECK_JS)

            browser.close()
    finally:
        tmp_path.unlink(missing_ok=True)

    # 整理問題清單
    for area_msg in details.get("overflow_areas", []):
        issues.append(f"區塊溢出: {area_msg}")

    scroll_ov = details.get("body_scroll_overflow", 0)
    if scroll_ov and scroll_ov > 5:
        issues.append(f"主文欄位水平溢出 {scroll_ov}px（文字超出 .body 右邊界）")

    for ov in details.get("body_col_overflow", []):
        issues.append(f"主文單欄垂直溢出: {ov}")

    for ov in details.get("fam_col_overflow", []):
        issues.append(f"家屬欄垂直溢出: {ov}")

    if not details.get("signoff_visible", True):
        issues.append("同泣啟 signoff 超出畫面底部")

    if not details.get("title_ok", True):
        issues.append("標題 .title 超出右側邊界")

    if not details.get("last_para_ok", True):
        issues.append("最後一個段落（感謝段）超出左側邊界（欄數過多）")

    if details.get("para_count", 0) == 0:
        issues.append("警告：.body 內找不到任何 .para span")

    passed = len(issues) == 0
    return {"pass": passed, "details": details, "issues": issues}


def _autofit_js(page):
    """複用生產端 _autofit_body + _autofit_family（避免雙份維護）。"""
    from renderer.html_renderer import _autofit_body, _autofit_family
    try:
        _autofit_body(page)
        _autofit_family(page)
    except OverflowError as e:
        logger.warning("[Layer5] autofit OverflowError: %s", e)


# ══════════════════════════════════════════════════════════════════
# Layer 6 — PIL 像素邊緣分析
# ══════════════════════════════════════════════════════════════════

def layer6_pixel_check(img_path: Path) -> dict:
    """
    對已渲染的 JPG 做像素邊緣分析：
    - 偵測圖片四個邊緣附近是否有深色文字像素（潛在截斷）
    - 偵測右側 body 區（x: 22%–100%，y: 8%–65%）的最右欄是否被截
    - 偵測底部 family 區最下方是否有文字像素緊貼邊界

    threshold: 像素亮度 < 80（深色 = 可能是文字）
    edge_margin: 邊緣偵測帶寬（pixel）
    """
    try:
        from PIL import Image, ImageStat
        import numpy as np
    except ImportError:
        return {"pass": False, "issues": ["Pillow/numpy 未安裝"]}

    if not img_path.exists():
        return {"pass": False, "issues": [f"檔案不存在: {img_path}"]}

    img = Image.open(img_path).convert("RGB")
    W, H = img.size
    arr = __import__("numpy").array(img)   # shape: (H, W, 3)

    # 亮度（灰階近似）
    brightness = arr.mean(axis=2)  # shape: (H, W)

    DARK = 80      # 亮度低於此視為深色像素（文字/墨水）
    MARGIN = 15    # 邊緣偵測帶寬（px）

    issues: list[str] = []

    def count_dark(region):
        return int((region < DARK).sum())

    # ── 右側邊緣（body 區右邊 = 圖片右側）──────────────────────
    right_strip = brightness[:, W - MARGIN:]
    dark_right = count_dark(right_strip)
    if dark_right > 50:
        issues.append(
            f"右側邊緣 (最後 {MARGIN}px) 有 {dark_right} 個深色像素，"
            "可能有文字被截斷於右側（body 起始列）"
        )

    # ── 底部邊緣（family 底部 / signoff）──────────────────────
    bottom_strip = brightness[H - MARGIN:, :]
    dark_bottom = count_dark(bottom_strip)
    if dark_bottom > 50:
        issues.append(
            f"底部邊緣 (最後 {MARGIN}px) 有 {dark_bottom} 個深色像素，"
            "可能有文字被截斷於畫面底部"
        )

    # ── 左側邊緣（body 最後欄靠左，vertical-rl）──────────────
    # body 區 x: 22%~100%，最後欄在最左端
    body_x_start = int(W * 0.22)
    body_y_start = int(H * 0.08)
    body_y_end   = int(H * 0.65)
    left_strip = brightness[body_y_start:body_y_end, body_x_start:body_x_start + MARGIN]
    dark_left = count_dark(left_strip)
    if dark_left > 30:
        issues.append(
            f"主文區最左欄 (body x={body_x_start}~{body_x_start+MARGIN}px) "
            f"有 {dark_left} 個深色像素，可能有段落在左側截斷（欄位過多）"
        )

    # ── family 右側（直書 family 的第一欄靠右）───────────────
    family_y_start = int(H * 0.65)
    family_y_end   = int(H * 0.92)
    fam_x_start    = int(W * 0.22)
    right_fam = brightness[family_y_start:family_y_end, W - MARGIN:]
    dark_fam_right = count_dark(right_fam)
    if dark_fam_right > 30:
        issues.append(
            f"家屬區右側邊緣有 {dark_fam_right} 個深色像素，"
            "可能第一家屬欄被截斷"
        )

    # ── 整體深色像素比例（偵測空白頁 / 全黑頁）──────────────
    total_dark = count_dark(brightness)
    dark_ratio = total_dark / (W * H)
    if dark_ratio < 0.002:
        issues.append(f"圖片幾乎全白（深色像素 {dark_ratio:.4%}），渲染可能失敗")
    elif dark_ratio > 0.5:
        issues.append(f"圖片深色像素異常多（{dark_ratio:.1%}），可能渲染錯誤")

    passed = len(issues) == 0
    return {
        "pass": passed,
        "issues": issues,
        "stats": {
            "size": f"{W}x{H}",
            "dark_right": dark_right,
            "dark_bottom": dark_bottom,
            "dark_left_body": dark_left,
            "dark_ratio": f"{dark_ratio:.4%}",
        },
    }


# ══════════════════════════════════════════════════════════════════
# 載入樣本 + 渲染 HTML（供 Layer 5 使用）
# ══════════════════════════════════════════════════════════════════

def load_sample_html(sample_name: str, path_mode: str = "A") -> tuple[str, dict]:
    """
    從 samples/<name>/ground_truth.json 載入，生成 ObituaryRequest，
    呼叫 generator.generate_text()，再呼叫 html_renderer.render_html()。
    回傳 (html_str, text_data)。
    """
    from models import ObituaryRequest
    from generator import generate_text
    from renderer.html_renderer import render_html

    sample_dir = PROJECT_ROOT / "samples" / sample_name
    gt_file = sample_dir / "ground_truth.json"
    if not gt_file.exists():
        raise FileNotFoundError(f"找不到 {gt_file}")

    raw = json.loads(gt_file.read_text(encoding="utf-8"))

    # Gender / Religion enum 相容性處理
    _gender_map = {"male": "男", "female": "女"}
    _religion_map = {"general": "一般信仰", "buddhist": "佛教", "christian": "基督教", "catholic": "天主教", "taoist": "佛道"}
    deceased = raw.get("deceased", {})
    if deceased.get("gender") in _gender_map:
        deceased["gender"] = _gender_map[deceased["gender"]]
    if deceased.get("religion") in _religion_map:
        deceased["religion"] = _religion_map[deceased["religion"]]

    req = ObituaryRequest(**raw)
    text_data = generate_text(req)

    template_id = raw.get("template_id", "mountain_green")
    html = render_html(text_data, template_id)
    return html, text_data


# ══════════════════════════════════════════════════════════════════
# 主流程
# ══════════════════════════════════════════════════════════════════

def run_validation(
    sample_name: str | None = None,
    jpg_path: Path | None = None,
    path_mode: str = "A",
    skip_layer5: bool = False,
    skip_layer6: bool = False,
) -> bool:
    """
    執行 Layer 1-3 + Layer 5 + Layer 6。
    回傳 True 表示全部通過。
    """
    all_pass = True
    print(f"\n{'='*60}")
    print(f"  訃聞渲染驗證 Pipeline")
    if sample_name:
        print(f"  樣本: {sample_name}  Path: {path_mode}")
    if jpg_path:
        print(f"  JPG: {jpg_path}")
    print(f"{'='*60}\n")

    # ── Layer 1: 語法檢查 ──────────────────────────────────────
    print("── Layer 1: Python 語法檢查 ──")
    key_files = [
        "config.py",
        "renderer/html_renderer.py",
        "generator/text_generator.py",
        "models/obituary.py",
    ]
    l1 = check_syntax(key_files)
    if not l1:
        all_pass = False
        print("  [FAIL] Layer 1 語法錯誤\n")
    else:
        print("  [OK] Layer 1 通過\n")

    # ── Layer 2: Jinja2 模板語法 ───────────────────────────────
    print("── Layer 2: Jinja2 模板語法 ──")
    l2 = check_templates()
    if not l2:
        all_pass = False
        print("  [FAIL] Layer 2 模板語法錯誤\n")
    else:
        print("  [OK] Layer 2 通過\n")

    # ── Layer 5: DOM overflow（需要 sample）───────────────────
    if not skip_layer5 and sample_name:
        print("── Layer 5: Playwright DOM overflow 分析 ──")
        try:
            html, _ = load_sample_html(sample_name, path_mode)
            result5 = layer5_dom_check(html, config.OUTPUT_WIDTH, config.OUTPUT_HEIGHT)
            if result5["pass"]:
                print("  [OK] Layer 5 通過")
                details = result5.get("details", {})
                print(f"       body_scroll_overflow={details.get('body_scroll_overflow',0)}px  "
                      f"para_count={details.get('para_count',0)}  "
                      f"family_groups={details.get('family_groups',0)}")
            else:
                all_pass = False
                print("  [FAIL] Layer 5 發現問題：")
                for iss in result5["issues"]:
                    print(f"    [x] {iss}")
        except Exception as e:
            all_pass = False
            print(f"  [ERROR] Layer 5 執行失敗: {e}")
        print()

    # ── Layer 6: 像素邊緣分析（需要 JPG）─────────────────────
    if not skip_layer6 and jpg_path:
        print("── Layer 6: PIL 像素邊緣分析 ──")
        result6 = layer6_pixel_check(jpg_path)
        if result6["pass"]:
            stats = result6.get("stats", {})
            print(f"  [OK] Layer 6 通過  {stats}")
        else:
            all_pass = False
            print("  [FAIL] Layer 6 發現問題：")
            for iss in result6["issues"]:
                print(f"    [x] {iss}")
        print()

    # ── 總結 ──────────────────────────────────────────────────
    print("─" * 60)
    if all_pass:
        print("  [OK] 全部驗證通過")
    else:
        print("  [x] 有驗證項目未通過，請依上方提示修正")
    print()
    return all_pass


def _print_matrix(results: dict) -> None:
    """印出 samples × paths 驗證結果矩陣。"""
    samples = sorted({k[0] for k in results})
    paths   = sorted({k[1] for k in results})
    col_w   = max(len(s) for s in samples) + 2

    header = " " * col_w + "  ".join(f"Path {p}" for p in paths)
    print(header)
    print("-" * len(header))
    for s in samples:
        row = s.ljust(col_w)
        for p in paths:
            ok = results.get((s, p), None)
            row += ("  [OK] " if ok else "  [FAIL]") if ok is not None else "  [--]  "
        print(row)
    print()


def main():
    parser = argparse.ArgumentParser(
        description="訃聞渲染截斷驗證 Pipeline（Layer 1-3 + Layer 5 + Layer 6）"
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--sample", metavar="NAME",
                       help="樣本資料夾名稱（例: 001_chen_boyan）")
    group.add_argument("--all", action="store_true",
                       help="驗證所有 samples/ 下的資料夾")
    group.add_argument("--jpg", metavar="PATH",
                       help="直接指定 JPG 路徑，只做 Layer 6 像素分析")

    parser.add_argument("--path", default="A", choices=["A", "B", "C"],
                        help="渲染路徑（預設 A，與 --all 搭配時被 --paths 覆蓋）")
    parser.add_argument("--paths", default=None,
                        help="逗號分隔的路徑清單，如 A,B,C（與 --all 或 --sample 搭配）")
    parser.add_argument("--with-jpg", metavar="PATH",
                        help="搭配 --sample 同時做 Layer 6（指定 JPG 路徑）")
    parser.add_argument("--skip-layer5", action="store_true",
                        help="跳過 Playwright DOM 分析（無 Playwright 環境時使用）")
    parser.add_argument("--skip-layer6", action="store_true",
                        help="跳過像素邊緣分析")
    parser.add_argument("--save-debug-html", action="store_true",
                        help="失敗時把 HTML 存到 generated/_debug/ 供人工檢視")

    args = parser.parse_args()

    # 解析 paths 清單
    if args.paths:
        path_list = [p.strip().upper() for p in args.paths.split(",") if p.strip()]
    else:
        path_list = [args.path.upper()]

    overall = True

    if args.jpg:
        overall = run_validation(
            jpg_path=Path(args.jpg),
            skip_layer5=True,
            skip_layer6=args.skip_layer6,
        )

    elif args.all:
        samples_dir = PROJECT_ROOT / "samples"
        samples = sorted(d.name for d in samples_dir.iterdir() if d.is_dir()
                         and (d / "ground_truth.json").exists())
        if not samples:
            print("[ERROR] samples/ 目錄下找不到任何樣本")
            sys.exit(1)

        matrix: dict = {}
        debug_dir = PROJECT_ROOT / "generated" / "_debug"

        for s in samples:
            for p in path_list:
                ok = run_validation(
                    sample_name=s,
                    path_mode=p,
                    skip_layer5=args.skip_layer5,
                    skip_layer6=True,
                )
                matrix[(s, p)] = ok
                if not ok:
                    overall = False
                    if args.save_debug_html:
                        _save_debug_html(s, p, debug_dir)

        print("\n" + "=" * 60)
        print("  批次驗證結果矩陣")
        print("=" * 60)
        _print_matrix(matrix)
        total = len(matrix)
        passed = sum(1 for v in matrix.values() if v)
        print(f"  總計 {passed}/{total} 通過")

    else:
        sample = args.sample
        jpg = Path(args.with_jpg) if args.with_jpg else None
        for p in path_list:
            ok = run_validation(
                sample_name=sample,
                jpg_path=jpg,
                path_mode=p,
                skip_layer5=args.skip_layer5,
                skip_layer6=args.skip_layer6 or (jpg is None),
            )
            if not ok:
                overall = False

    sys.exit(0 if overall else 1)


def _save_debug_html(sample_name: str, path_mode: str, debug_dir: Path) -> None:
    """失敗時把 HTML 存到 debug_dir 供人工檢視。"""
    try:
        html, _ = load_sample_html(sample_name, path_mode)
        debug_dir.mkdir(parents=True, exist_ok=True)
        out = debug_dir / f"{sample_name}_{path_mode}.html"
        out.write_text(html, encoding="utf-8")
        logger.info("[debug] HTML saved -> %s", out)
    except Exception as e:
        logger.warning("[debug] 無法儲存 debug HTML: %s", e)


if __name__ == "__main__":
    main()
