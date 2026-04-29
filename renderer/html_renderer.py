"""
HTML 渲染管線（v3 — 主路徑）

流程：
  text_data (dict, from generator.generate_text)
        │
        ├── render_html()              Jinja2 obituary.html.j2  -> HTML 字串
        ├── render_html_textonly()     Jinja2 textonly.html.j2  -> HTML 字串
        ├── html_to_image_bytes()      Playwright 截圖 -> JPEG bytes
        ├── html_to_transparent_png()  Playwright 截圖 -> 透明 PNG bytes
        ├── html_to_pdf_bytes()        Playwright print -> PDF bytes
        ├── html_to_pillow()           JPEG bytes -> PIL Image
        └── compose_html()             一站式（text_data → PIL Image），與 v1 介面相容

Autofit 三軸溢出偵測（v3 修復）：
  軸1：欄數水平溢出（scrollWidth > clientWidth）
  軸2：單欄垂直溢出（任一 span.bottom > container.bottom）
  軸3：欄數左溢出（任一 span.left < container.left）

  縮放順序：字級縮小 → para-major margin 縮小 → line-height 縮小
  三階段均失敗時 raise OverflowError。
"""
from __future__ import annotations

import io
import logging
import re
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image

import config

logger = logging.getLogger(__name__)


# ──────────────────────────────────────────────────────────────
# Jinja2 環境
# ──────────────────────────────────────────────────────────────

_env = Environment(
    loader=FileSystemLoader(str(config.RENDERER_TEMPLATES_DIR)),
    autoescape=select_autoescape(enabled_extensions=("html", "j2")),
    trim_blocks=True,
    lstrip_blocks=True,
)

# ── pt → px 換算（300 DPI；1pt = 300/72 px）────────────────────
_PT_TO_PX: float = 300 / 72  # ≈ 4.1667


def _pt_to_px(value: float) -> str:
    """Jinja2 filter：把 pt 數值轉為 '圓整px' 字串。用法：{{ 24 | pt }}"""
    return f"{round(float(value) * _PT_TO_PX)}px"


_env.filters["pt"] = _pt_to_px

# ── 廳名高亮 regex ─────────────────────────────────────────────
_HALL_RE = re.compile(r"【(.+?)】")

# ── 年次生肖備註過濾（如「53龍」「72鼠」），不顯示在訃聞上 ─────────
_AGE_NOTE_RE = re.compile(r"^\d+")


def _highlight_hall(text: str) -> str:
    """把 【廳名】 包成 <span class="hall">廳名</span>（不含方括號）"""
    return _HALL_RE.sub(r'<span class="hall">\1</span>', text)


# ──────────────────────────────────────────────────────────────
# 內部工具
# ──────────────────────────────────────────────────────────────

def _group_family(family_members: List[Any]) -> List[Dict[str, Any]]:
    """把已排序的家屬列表依稱謂分組（相同稱謂共用標籤）。

    每個 group dict：
      - role: 稱謂字串
      - members: [{name, note}, ...]
      - generation: 與亡者的世代偏移（+2 父母輩、+1 配偶/手足、0 子女、-1 孫、-2 曾孫）
                    用於模板計算階梯式 padding-top
    """
    from generator.family_sorter import get_generation

    groups: List[Dict[str, Any]] = []
    for m in family_members:
        if isinstance(m, dict):
            role = m.get("role", "")
            name = m.get("name", "")
            note = m.get("note")
        else:
            role = getattr(m, "role", "")
            name = getattr(m, "name", "")
            note = getattr(m, "note", None)

        if note and _AGE_NOTE_RE.match(note):
            note = None

        if groups and groups[-1]["role"] == role:
            groups[-1]["members"].append({"name": name, "note": note})
        else:
            groups.append({
                "role": role,
                "generation": get_generation(role),
                "members": [{"name": name, "note": note}],
            })
    return groups


def _path_to_file_url(p: Any) -> str:
    """Windows 安全的 file:/// URL 轉換"""
    return Path(str(p)).resolve().as_uri()


def _build_template_vars(
    text_data: Dict[str, Any],
    template_id: str,
    width: int,
    height: int,
) -> Dict[str, Any]:
    """從 text_data + 設定 建立 Jinja2 模板變數字典。"""
    tmpl_cfg = config.TEMPLATES.get(template_id, config.TEMPLATES["mountain_green"])
    bg_path = tmpl_cfg.get("path")
    background_url = (
        _path_to_file_url(bg_path)
        if bg_path and Path(str(bg_path)).exists()
        else ""
    )

    font_url = (
        _path_to_file_url(config.FONT_PATH)
        if Path(str(config.FONT_PATH)).exists()
        else ""
    )

    # mountain_green → 方框聞字；其他 → 圓框
    wen_circle = template_id != "mountain_green"

    sign_off = text_data.get("sign_off", "同　泣　啟")
    sign_off_chars = [c for c in sign_off if c.strip()]

    body = [
        (cls, _highlight_hall(text))
        for cls, text in text_data.get("body", [])
    ]

    fs = {
        "wen":         config.FS_WEN,
        "subtitle":    config.FS_SUBTITLE,
        "subtitle_ai": config.FS_SUBTITLE_AI,
        "header":      config.FS_HEADER,
        "body":        config.FS_BODY,
        "hall":        config.FS_HALL,
        "family_role": config.FS_FAMILY_ROLE,
        "family_name": config.FS_FAMILY_NAME,
        "family_note": config.FS_FAMILY_NOTE,
        "signoff":     config.FS_SIGNOFF,
        "decline":     config.FS_DECLINE,
        "bottom_note": config.FS_BOTTOM_NOTE,
    }

    family_groups = _group_family(text_data.get("family", []))
    family_min_gen = min((g["generation"] for g in family_groups), default=0)
    family_max_gen = max((g["generation"] for g in family_groups), default=0)

    return {
        "width":           width,
        "height":          height,
        "font_url":        font_url,
        "background_url":  background_url,
        "fs":              fs,
        "fs_body_min":     config.FS_BODY_MIN,
        "fs_body_max":     config.FS_BODY_MAX,
        "wen_char":        text_data.get("wen_char", "聞"),
        "wen_circle":      wen_circle,
        "subtitle":        text_data.get("subtitle", ["謹", "哀", "此", "訃"]),
        "header":          text_data.get("header", ""),
        "title":           text_data.get("title", ""),
        "body":            body,
        "family_groups":   family_groups,
        "family_min_gen":  family_min_gen,
        "family_max_gen":  family_max_gen,
        "sign_off_chars":  sign_off_chars,
        "decline_gifts":   text_data.get("decline_gifts", ""),
        "bottom_note":     text_data.get("bottom_note", False),
    }


# ──────────────────────────────────────────────────────────────
# HTML 字串生成
# ──────────────────────────────────────────────────────────────

def render_html(
    text_data: Dict[str, Any],
    template_id: str = "mountain_green",
    width: int = config.OUTPUT_WIDTH,
    height: int = config.OUTPUT_HEIGHT,
) -> str:
    """text_data → HTML 字串（含背景，使用 obituary.html.j2）"""
    tmpl = _env.get_template("obituary.html.j2")
    return tmpl.render(**_build_template_vars(text_data, template_id, width, height))


def render_html_textonly(
    text_data: Dict[str, Any],
    template_id: str = "mountain_green",
    width: int = config.OUTPUT_WIDTH,
    height: int = config.OUTPUT_HEIGHT,
) -> str:
    """text_data → HTML 字串（透明背景，使用 obituary_textonly.html.j2，Path B 用）"""
    tmpl = _env.get_template("obituary_textonly.html.j2")
    return tmpl.render(**_build_template_vars(text_data, template_id, width, height))


# ──────────────────────────────────────────────────────────────
# Playwright 啟動工具
# ──────────────────────────────────────────────────────────────

def _launch_and_load(html_str: str, width: int, height: int):
    """
    啟動 Playwright，載入 HTML，等字型就緒。
    回傳 (pw, browser, page, tmp_path)。
    呼叫端負責 browser.close() / pw.stop() / tmp_path.unlink()。
    """
    from playwright.sync_api import sync_playwright

    tmp = tempfile.NamedTemporaryFile(
        suffix=".html", delete=False, mode="w", encoding="utf-8"
    )
    tmp.write(html_str)
    tmp.close()
    tmp_path = Path(tmp.name)

    pw = sync_playwright().start()
    browser = pw.chromium.launch(
        headless=True,
        args=["--no-sandbox", "--disable-dev-shm-usage"],
    )
    page = browser.new_page(
        viewport={"width": width, "height": height},
        device_scale_factor=1,
    )
    page.goto(tmp_path.as_uri(), wait_until="domcontentloaded")

    try:
        page.wait_for_function("window.__obituary_ready__ === true", timeout=15_000)
    except Exception:
        logger.warning("字型 ready flag 等待超時，仍嘗試繼續")

    return pw, browser, page, tmp_path


# ──────────────────────────────────────────────────────────────
# Autofit JavaScript（三軸溢出偵測）
# ──────────────────────────────────────────────────────────────

_BODY_AUTOFIT_JS = f"""
() => {{
    const el = document.querySelector('.body');
    if (!el) return {{ok: false, error: 'no .body'}};

    const minFsPx = {config.FS_BODY_MIN * _PT_TO_PX:.4f};
    const maxFsPx = {config.FS_BODY_MAX * _PT_TO_PX:.4f};

    // 三軸溢出檢查
    // 軸1：水平 scrollWidth（欄數超載）
    // 軸2：單欄 bottom 超出容器底部（垂直溢出，被 overflow:hidden 靜默截斷的主因）
    // 軸3：欄位 left 超出容器左側（與軸1 belt+suspenders）
    function bodyIsFit(el) {{
        if (el.scrollWidth - el.clientWidth > 2) return false;
        const cb = el.getBoundingClientRect();
        for (const sp of el.querySelectorAll('.title, .para')) {{
            const r = sp.getBoundingClientRect();
            if (r.bottom > cb.bottom + 2) return false;
            if (r.left   < cb.left   - 2) return false;
        }}
        return true;
    }}

    let fs = maxFsPx;
    el.style.fontSize = fs + 'px';

    // 階段 1：縮字級
    while (!bodyIsFit(el) && fs > minFsPx) {{
        fs -= 1;
        el.style.fontSize = fs + 'px';
    }}
    if (bodyIsFit(el)) return {{ok: true, fs: Math.round(fs), phase: 1}};

    // 階段 2：縮 para-major margin-left（1.1em → 0.5em）
    const majors = el.querySelectorAll('.para-major');
    let margin = 1.1;
    while (!bodyIsFit(el) && margin > 0.5) {{
        margin = Math.round((margin - 0.1) * 10) / 10;
        majors.forEach(m => m.style.marginLeft = margin + 'em');
    }}
    if (bodyIsFit(el)) return {{ok: true, fs: Math.round(fs), phase: 2}};

    // 階段 3：縮 line-height（1.55 → 1.35）
    let lh = 1.55;
    while (!bodyIsFit(el) && lh > 1.35) {{
        lh = Math.round((lh - 0.02) * 100) / 100;
        el.style.lineHeight = lh.toString();
    }}
    if (bodyIsFit(el)) return {{ok: true, fs: Math.round(fs), phase: 3}};

    // 三階段均耗盡：收集溢出詳細資訊
    const cb = el.getBoundingClientRect();
    const overflows = [];
    for (const sp of el.querySelectorAll('.title, .para')) {{
        const r = sp.getBoundingClientRect();
        if (r.bottom > cb.bottom + 2)
            overflows.push('bottom+' + Math.round(r.bottom - cb.bottom) + 'px');
        if (r.left < cb.left - 2)
            overflows.push('left-' + Math.round(cb.left - r.left) + 'px');
    }}
    return {{
        ok: false, fs: Math.round(fs), phase: 'exhausted',
        scrollWidth: el.scrollWidth, clientWidth: el.clientWidth,
        overflows: overflows.slice(0, 8)
    }};
}}
"""

_FAMILY_FS_MAX_PX = round(config.FS_FAMILY_NAME_MAX * _PT_TO_PX)
_FAMILY_FS_MIN_PX = round(config.FS_FAMILY_NAME_MIN * _PT_TO_PX)

_FAMILY_AUTOFIT_JS = f"""
() => {{
    const fam = document.querySelector('.family');
    if (!fam) return {{ok: false, error: 'no .family'}};

    const maxFsPx = {_FAMILY_FS_MAX_PX};
    const minFsPx = {_FAMILY_FS_MIN_PX};

    /* 四軸 fit 檢查：右 scroll、底、頂（padding-top 過大會頂出）、左 */
    function famCheck(el) {{
        const cb = el.getBoundingClientRect();
        const result = {{
            scrollOverflow: el.scrollWidth - el.clientWidth > 2,
            bottomOverflow: false,
            topOverflow: false,
            leftOverflow: false,
            details: [],
        }};
        for (const g of el.querySelectorAll('.group')) {{
            const r = g.getBoundingClientRect();
            if (r.bottom > cb.bottom + 2) {{
                result.bottomOverflow = true;
                result.details.push('bot+' + Math.round(r.bottom - cb.bottom));
            }}
            if (r.top < cb.top - 2) {{
                result.topOverflow = true;
                result.details.push('top-' + Math.round(cb.top - r.top));
            }}
            if (r.left < cb.left - 2) {{
                result.leftOverflow = true;
                result.details.push('left-' + Math.round(cb.left - r.left));
            }}
        }}
        result.ok = !(result.scrollOverflow || result.bottomOverflow
                      || result.topOverflow || result.leftOverflow);
        return result;
    }}

    const names = fam.querySelectorAll('.name');
    const groups = fam.querySelectorAll('.group');

    let famFs = maxFsPx;
    let step  = 160;        /* CSS --family-step 初始值，與模板一致 */
    let gm    = 18;
    names.forEach(n => n.style.fontSize = famFs + 'px');

    /* 階段 1：底部溢出時，先縮 --family-step（180→60，每次 -20px） */
    /*   vertical-align:top 佈局下，step 過大會使低輩分 group 向下超出容器 */
    while (famCheck(fam).bottomOverflow && step > 60) {{
        step -= 20;
        fam.style.setProperty('--family-step', step + 'px');
    }}
    let chk = famCheck(fam);
    if (chk.ok) return {{ok: true, famFs: Math.round(famFs), step: step, phase: 1}};

    /* 階段 2：縮姓名字級（解 bottom / scroll / left） */
    while (!famCheck(fam).ok && famFs > minFsPx) {{
        famFs -= 1;
        names.forEach(n => n.style.fontSize = famFs + 'px');
    }}
    chk = famCheck(fam);
    if (chk.ok) return {{ok: true, famFs: Math.round(famFs), step: step, phase: 2}};

    /* 階段 3：縮 group margin-left（18→6px） */
    while (!famCheck(fam).ok && gm > 6) {{
        gm -= 2;
        groups.forEach(g => g.style.marginLeft = gm + 'px');
    }}
    chk = famCheck(fam);
    if (chk.ok) return {{ok: true, famFs: Math.round(famFs), step: step, phase: 3}};

    /* 階段 4：再次縮 step 至最小（60→20），讓世代差距變小但保證不溢出 */
    while (!famCheck(fam).ok && step > 20) {{
        step -= 10;
        fam.style.setProperty('--family-step', step + 'px');
    }}
    chk = famCheck(fam);
    if (chk.ok) return {{ok: true, famFs: Math.round(famFs), step: step, phase: 4}};

    return {{
        ok: false, famFs: Math.round(famFs), step: step, phase: 'exhausted',
        scrollWidth: fam.scrollWidth, clientWidth: fam.clientWidth,
        details: chk.details.slice(0, 8),
    }};
}}
"""

_SIGNOFF_CHECK_JS = f"""
() => {{
    const H = {config.OUTPUT_HEIGHT};
    const signoff = document.querySelector('.signoff');
    if (!signoff) return {{ok: false, issues: ['signoff element missing']}};
    const sr = signoff.getBoundingClientRect();
    const issues = [];
    if (sr.bottom > H + 2)
        issues.push('signoff bottom=' + Math.round(sr.bottom) + ' > H=' + H);
    return {{ok: issues.length === 0, issues}};
}}
"""


def _autofit_body(page) -> dict:
    """
    執行主文三軸 autofit。
    若三個縮放階段均無法消除溢出，raise OverflowError。
    """
    result = page.evaluate(_BODY_AUTOFIT_JS)
    logger.info("主文字級 (autofit): %d px", result.get("fs", 0))

    if result.get("ok"):
        logger.info("[overflow] 無溢出 (phase=%s)", result.get("phase"))
    else:
        detail = (
            f"scrollWidth={result.get('scrollWidth')} "
            f"clientWidth={result.get('clientWidth')} "
            f"overflows={result.get('overflows')}"
        )
        raise OverflowError(f"body autofit failed after 3 phases — {detail}")

    return result


def _autofit_family(page) -> dict:
    """
    執行家屬區 autofit（4 軸：scroll / bottom / top / left；4 階段縮放）。
    若所有階段均無法消除溢出，raise OverflowError。
    """
    result = page.evaluate(_FAMILY_AUTOFIT_JS)

    if result.get("ok"):
        logger.info("[family] 無溢出 (phase=%s, famFs=%s px, step=%s px)",
                    result.get("phase"), result.get("famFs"), result.get("step"))
    else:
        detail = (
            f"scrollWidth={result.get('scrollWidth')} "
            f"clientWidth={result.get('clientWidth')} "
            f"details={result.get('details')}"
        )
        raise OverflowError(f"family autofit failed after 4 phases — {detail}")

    return result


def _check_region_collision(page) -> None:
    """
    跨區重疊：signoff 是否超出畫面底部。
    有問題則 raise OverflowError。
    """
    result = page.evaluate(_SIGNOFF_CHECK_JS)
    if not result.get("ok"):
        raise OverflowError(f"region collision — {result.get('issues')}")
    logger.info("[region] 版面區塊無重疊")


# ──────────────────────────────────────────────────────────────
# Playwright → bytes / PIL Image
# ──────────────────────────────────────────────────────────────

def html_to_image_bytes(
    html_str: str,
    width: int = config.OUTPUT_WIDTH,
    height: int = config.OUTPUT_HEIGHT,
    strict: bool = True,
) -> bytes:
    """HTML 字串 → JPEG bytes（含三軸 autofit + 區塊碰撞檢查）
    strict=False（preview 模式）：autofit 失敗只 warning，不 raise。
    """
    pw, browser, page, tmp_path = _launch_and_load(html_str, width, height)
    try:
        try:
            _autofit_body(page)
        except OverflowError as e:
            if strict:
                raise
            logger.warning("[preview] body autofit overflow（已截圖）: %s", e)
        try:
            _autofit_family(page)
        except OverflowError as e:
            if strict:
                raise
            logger.warning("[preview] family autofit overflow（已截圖）: %s", e)
        _check_region_collision(page)
        return page.screenshot(
            type="jpeg",
            quality=95,
            clip={"x": 0, "y": 0, "width": width, "height": height},
        )
    finally:
        browser.close()
        pw.stop()
        tmp_path.unlink(missing_ok=True)


def html_to_transparent_png(
    html_str: str,
    width: int = config.OUTPUT_WIDTH,
    height: int = config.OUTPUT_HEIGHT,
) -> bytes:
    """HTML 字串 → 透明背景 PNG bytes（Path B 文字層用）"""
    pw, browser, page, tmp_path = _launch_and_load(html_str, width, height)
    try:
        _autofit_body(page)
        _autofit_family(page)
        _check_region_collision(page)
        page.evaluate(
            "document.documentElement.style.background='transparent';"
            "document.body.style.background='transparent';"
        )
        return page.screenshot(
            type="png",
            omit_background=True,
            clip={"x": 0, "y": 0, "width": width, "height": height},
        )
    finally:
        browser.close()
        pw.stop()
        tmp_path.unlink(missing_ok=True)


def html_to_pdf_bytes(
    html_str: str,
    width: int = config.OUTPUT_WIDTH,
    height: int = config.OUTPUT_HEIGHT,
) -> bytes:
    """HTML 字串 → PDF bytes"""
    pw, browser, page, tmp_path = _launch_and_load(html_str, width, height)
    try:
        _autofit_body(page)
        _autofit_family(page)
        _check_region_collision(page)
        return page.pdf(
            width=f"{width}px",
            height=f"{height}px",
            print_background=True,
        )
    finally:
        browser.close()
        pw.stop()
        tmp_path.unlink(missing_ok=True)


def html_to_pillow(
    html_str: str,
    width: int = config.OUTPUT_WIDTH,
    height: int = config.OUTPUT_HEIGHT,
    strict: bool = True,
) -> Image.Image:
    """HTML 字串 → PIL Image"""
    return Image.open(io.BytesIO(html_to_image_bytes(html_str, width, height, strict=strict))).convert("RGB")


def compose_html(
    text_data: Dict[str, Any],
    template_id: str = "mountain_green",
    preview: bool = False,
) -> Image.Image:
    """
    一站式 Path A 入口：text_data → PIL Image。
    preview=True 時使用較小的輸出尺寸（PREVIEW_WIDTH × PREVIEW_HEIGHT）。
    """
    w = config.PREVIEW_WIDTH  if preview else config.OUTPUT_WIDTH
    h = config.PREVIEW_HEIGHT if preview else config.OUTPUT_HEIGHT
    html_str = render_html(text_data, template_id, w, h)
    return html_to_pillow(html_str, w, h, strict=not preview)


__all__ = [
    "render_html",
    "render_html_textonly",
    "html_to_image_bytes",
    "html_to_transparent_png",
    "html_to_pdf_bytes",
    "html_to_pillow",
    "compose_html",
    "_PT_TO_PX",
    "_autofit_body",
    "_autofit_family",
    "_check_region_collision",
]
