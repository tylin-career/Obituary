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
from renderer.autofit_js import (
    BODY_AUTOFIT_JS,
    FAMILY_AUTOFIT_JS,
    SIGNOFF_CHECK_JS,
    PT_TO_PX,
)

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

# 對外保留 _PT_TO_PX 作 backward-compat 別名（原模組級常數）
_PT_TO_PX: float = PT_TO_PX  # ≈ 4.1667


def _pt_to_px(value: float) -> str:
    """Jinja2 filter：把 pt 數值轉為 '圓整px' 字串。用法：{{ 24 | pt }}"""
    return f"{round(float(value) * PT_TO_PX)}px"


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

        # note（生肖/年次/年齡備註）一律不傳給模板渲染
        # FamilyMember.note 欄位仍保留在資料層供 OCR 偵錯使用

        if groups and groups[-1]["role"] == role:
            groups[-1]["members"].append({"name": name, "note": None})
        else:
            groups.append({
                "role": role,
                "generation": get_generation(role),
                "members": [{"name": name, "note": None}],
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
# Autofit / 區塊檢查（JS 字串實作於 renderer/autofit_js.py）
# ──────────────────────────────────────────────────────────────

def _autofit_body(page) -> dict:
    """執行主文 3 階段 autofit（字級 → para-margin → line-height）。
    三階段均無法塞入時 raise OverflowError。"""
    result = page.evaluate(BODY_AUTOFIT_JS)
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
    """執行家屬區 3 階段 autofit（step → 字級 → group 間距）。
    三階段均無法塞入時 raise OverflowError。"""
    result = page.evaluate(FAMILY_AUTOFIT_JS)

    if result.get("ok"):
        logger.info("[family] 無溢出 (phase=%s, famFs=%s px, step=%s px)",
                    result.get("phase"), result.get("famFs"), result.get("step"))
    else:
        detail = (
            f"scrollWidth={result.get('scrollWidth')} "
            f"clientWidth={result.get('clientWidth')} "
            f"details={result.get('details')}"
        )
        raise OverflowError(f"family autofit failed after 3 phases — {detail}")

    return result


def _check_region_collision(page) -> None:
    """檢查 signoff 是否超出畫面底部，有問題則 raise OverflowError。"""
    result = page.evaluate(SIGNOFF_CHECK_JS)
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
