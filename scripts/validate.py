#!/usr/bin/env python3
"""
驗證腳本 — Layer 1~3 自動化（對應 CLAUDE.md §12）
用法：python scripts/validate.py [--files a.py b.py ...]
"""
import ast
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).parent.parent
TMPL_DIR = BASE / "renderer" / "templates"

# 預設驗證所有核心 Python 檔
DEFAULT_PY = [
    "main.py",
    "config.py",
    "app.py",
    "renderer/html_renderer.py",
    "renderer/autofit_js.py",
    "renderer/__init__.py",
    "renderer/composite.py",
    "renderer/nano_banana_renderer.py",
    "renderer/nano_banana_prompts.py",
    "generator/text_generator.py",
    "generator/number_utils.py",
    "generator/family_sorter.py",
    "verify/text_check.py",
    "verify/structure_check.py",
    "verify/aesthetic_check.py",
    "verify/verdict.py",
    "scripts/run_verification.py",
]

TEMPLATES = ["obituary.html.j2", "obituary_textonly.html.j2"]


def layer1_syntax(files):
    print("=== Layer 1: Python 語法檢查 ===")
    ok = True
    for f in files:
        path = BASE / f
        if not path.exists():
            print(f"  [SKIP] {f} (not found)")
            continue
        try:
            ast.parse(path.read_text(encoding="utf-8"))
            print(f"  [OK]   {f}")
        except SyntaxError as e:
            print(f"  [FAIL] {f}: {e}")
            ok = False
    return ok


def layer2_templates():
    print("=== Layer 2: Jinja2 模板語法 ===")
    try:
        from jinja2 import Environment, FileSystemLoader, TemplateSyntaxError, select_autoescape
    except ImportError:
        print("  [SKIP] jinja2 未安裝")
        return True
    env = Environment(
        loader=FileSystemLoader(str(TMPL_DIR)),
        autoescape=select_autoescape(enabled_extensions=("html", "j2")),
        trim_blocks=True,
        lstrip_blocks=True,
    )
    env.filters["pt"] = lambda v: f"{round(float(v) * 300/72)}px"
    ok = True
    for tmpl in TEMPLATES:
        try:
            env.get_template(tmpl)
            print(f"  [OK]   {tmpl}")
        except TemplateSyntaxError as e:
            print(f"  [FAIL] {tmpl}: {e}")
            ok = False
    return ok


def layer3_cli():
    print("=== Layer 3: CLI 結構檢查 ===")
    r = subprocess.run(
        [sys.executable, "main.py", "--help"],
        capture_output=True, text=True, cwd=str(BASE)
    )
    if r.returncode != 0:
        print(f"  [FAIL] main.py --help 崩潰:\n{r.stderr}")
        return False
    required = ["--sample", "--input", "--path", "--output"]
    missing = [f for f in required if f not in r.stdout]
    if missing:
        print(f"  [FAIL] 缺少 flags: {missing}")
        return False
    print("  [OK]   main.py --help 正常，所有 flags 存在")
    return True


def layer4_render(sample: str):
    """
    Layer 4：實際渲染指定樣本（端到端冒煙測試）。
    渲染輸出到 generated/_verify_{sample}.jpg，回傳 (是否成功, 輸出路徑)。
    """
    print(f"=== Layer 4: 渲染樣本 {sample} ===")
    out_dir = BASE / "generated"
    out_dir.mkdir(exist_ok=True)
    out_path = out_dir / f"_verify_{sample}.jpg"

    r = subprocess.run(
        [
            sys.executable, "main.py",
            "--sample", sample,
            "--path", "A",
            "--output", str(out_path),
        ],
        capture_output=True, text=True, cwd=str(BASE),
        encoding="utf-8", errors="replace",
    )

    if r.returncode != 0:
        print(f"  [FAIL] 渲染失敗（exit={r.returncode}）")
        # 取最後 800 字 stderr 避免轟炸
        stderr_tail = (r.stderr or "")[-800:]
        if stderr_tail.strip():
            print("  --- stderr (末 800 字) ---")
            for line in stderr_tail.splitlines()[-15:]:
                print(f"  | {line}")
        return False, out_path

    if not out_path.exists():
        print(f"  [FAIL] 輸出檔不存在：{out_path}")
        return False, out_path

    size_kb = out_path.stat().st_size / 1024
    if size_kb < 100:
        print(f"  [FAIL] 輸出檔太小：{size_kb:.0f} KB（預期 > 500 KB）")
        return False, out_path

    print(f"  [OK]   {out_path.name}（{size_kb:.0f} KB）")
    return True, out_path


def layer5_image_edges(jpg_path: str):
    """
    Layer 5：檢查 JPG 是否有文字像素觸達邊界。
    只偵測近黑色像素（RGB 皆 < 40，對應文字色 #1a1a1a），
    不受山水背景深色干擾。純 Pillow 實作，無需 numpy。
    """
    print("=== Layer 5: 圖片邊界檢查（文字觸底偵測）===")
    try:
        from PIL import Image
    except ImportError:
        print("  [SKIP] Pillow 未安裝")
        return True

    p = Path(jpg_path)
    if not p.exists():
        print(f"  [SKIP] 圖片不存在：{jpg_path}")
        return True

    img = Image.open(p).convert("RGB")
    w, h = img.size
    TEXT_THRESHOLD = 40

    def count_text_pixels(region):
        count = 0
        for r, g, b in region.getdata():
            if r < TEXT_THRESHOLD and g < TEXT_THRESHOLD and b < TEXT_THRESHOLD:
                count += 1
        return count

    bottom_px = max(int(h * 0.015), 4)
    left_px   = max(int(w * 0.015), 4)

    bottom_count = count_text_pixels(img.crop((0, h - bottom_px, w, h)))
    left_count   = count_text_pixels(img.crop((0, 0, left_px, h)))

    issues = []
    if bottom_count > 5:
        issues.append(f"底邊最後 {bottom_px}px 有 {bottom_count} 個文字像素（可能被截）")
    if left_count > 5:
        issues.append(f"左邊最左 {left_px}px 有 {left_count} 個文字像素（可能被截）")

    if issues:
        for msg in issues:
            print(f"  [WARN] {msg}")
        print("  提示：請目視確認是否真的有文字被截掉")
        return False
    else:
        print(f"  [OK]  {p.name}  底邊={bottom_count}px  左邊={left_count}px")
        return True


ALL_SAMPLES = [
    "001_chen_boyan",
    "002_hou_quanfeng",
    "003_wu_yelin",
    "004_chen_liangxiong",
]


def clear_pycache():
    """清掉主 repo 的 __pycache__（不動 venv 與 .claude）。"""
    import shutil
    cleared = 0
    for cache_dir in BASE.rglob("__pycache__"):
        s = str(cache_dir)
        if "venv" in s or ".claude" in s or "site-packages" in s:
            continue
        shutil.rmtree(cache_dir, ignore_errors=True)
        cleared += 1
    if cleared:
        print(f"[CLEARED] 清掉 {cleared} 個 __pycache__")


def main():
    import argparse
    parser = argparse.ArgumentParser(
        description="訃聞系統一鍵驗證（Layer 1+2+3 + 可選 4+5）",
    )
    parser.add_argument("--files", nargs="*",
                        help="指定只檢查這些檔案（Layer 1）")
    parser.add_argument("--render", metavar="SAMPLE",
                        help="渲染樣本（如 001_chen_boyan、或 'all' 跑全部 4 份）")
    parser.add_argument("--check-image", metavar="JPG",
                        help="對指定 JPG 跑 Layer 5 邊界檢查（與 --render 互斥）")
    parser.add_argument("--clear-cache", action="store_true",
                        help="先清 __pycache__")
    args = parser.parse_args()

    if args.clear_cache:
        clear_pycache()

    files = args.files if args.files else DEFAULT_PY
    results = {
        "Layer 1": layer1_syntax(files),
        "Layer 2": layer2_templates(),
        "Layer 3": layer3_cli(),
    }

    # Layer 1-3 失敗就不繼續，避免浪費時間
    pre_pass = all(results.values())

    if args.render:
        if not pre_pass:
            print("\n[ABORT] Layer 1-3 未全通過，跳過渲染")
        else:
            samples = ALL_SAMPLES if args.render == "all" else [args.render]
            for sample in samples:
                ok, out_path = layer4_render(sample)
                results[f"Layer 4 ({sample})"] = ok
                if ok:
                    # Layer 4 成功後自動跑 Layer 5
                    results[f"Layer 5 ({sample})"] = layer5_image_edges(str(out_path))
    elif args.check_image:
        results["Layer 5"] = layer5_image_edges(args.check_image)

    print("\n=== 驗證摘要 ===")
    all_pass = True
    for layer, passed in results.items():
        status = "[PASS]" if passed else "[FAIL]"
        print(f"  {status} {layer}")
        if not passed:
            all_pass = False

    if all_pass:
        if args.render:
            print("\n[ALL PASS] Layer 1-5 全部通過。")
            print(f"產出：generated\\_verify_*.jpg，請目視確認")
        else:
            print("\n[ALL PASS] Layer 1-3 全部通過。")
            print("執行 Layer 4 渲染：")
            print("  python scripts\\validate.py --render 001_chen_boyan")
            print("  python scripts\\validate.py --render all")
    else:
        print("\n[BLOCKED] 有驗證失敗，請修復後重跑。")
        sys.exit(1)


if __name__ == "__main__":
    main()
