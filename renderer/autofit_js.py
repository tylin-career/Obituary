"""Autofit JavaScript snippets executed by Playwright via `page.evaluate()`.

Three operations:
- `BODY_AUTOFIT_JS`：縮小 body 字級 / margin / line-height 以塞入 body 區
- `FAMILY_AUTOFIT_JS`：縮小 --family-step / 姓名字級 / group 間距以塞入 family 區
- `SIGNOFF_CHECK_JS`：驗證 signoff 不超出 canvas 底部

每段字串是 JavaScript IIFE，回傳 result dict 供 Python 端決策。
Python 常數透過 f-string 在 module 載入時注入一次。
"""
from __future__ import annotations

import config

# pt → px @ 300DPI（1pt = 300/72 px）
PT_TO_PX = 300 / 72

# Pre-computed pixel limits for f-string interpolation
_BODY_FS_MIN_PX = config.FS_BODY_MIN * PT_TO_PX
_BODY_FS_MAX_PX = config.FS_BODY_MAX * PT_TO_PX
_FAMILY_FS_MIN_PX = round(config.FS_FAMILY_NAME_MIN * PT_TO_PX)
_FAMILY_FS_MAX_PX = round(config.FS_FAMILY_NAME_MAX * PT_TO_PX)


# ──────────────────────────────────────────────────────────────
# 主文 autofit：3 階段（字級 → para margin → line-height）
# ──────────────────────────────────────────────────────────────
BODY_AUTOFIT_JS = f"""
() => {{
    const el = document.querySelector('.body');
    if (!el) return {{ok: false, error: 'no .body'}};

    const minFsPx = {_BODY_FS_MIN_PX:.4f};
    const maxFsPx = {_BODY_FS_MAX_PX:.4f};

    // 三軸溢出檢查：
    //   軸1：水平 scrollWidth（欄數超載）
    //   軸2：單欄 bottom 超出容器底部（被 overflow:hidden 靜默截字的主因）
    //   軸3：欄位 left 超出容器左側（與軸1 belt+suspenders）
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

    // 階段 3：縮 line-height（1.60 → 1.45）
    let lh = 1.60;
    while (!bodyIsFit(el) && lh > 1.45) {{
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


# ──────────────────────────────────────────────────────────────
# 家屬 autofit：3 階段（step → 字級 → group 間距）
# ──────────────────────────────────────────────────────────────
FAMILY_AUTOFIT_JS = f"""
() => {{
    const fam = document.querySelector('.family');
    if (!fam) return {{ok: false, error: 'no .family'}};

    const maxFsPx = {_FAMILY_FS_MAX_PX};
    const minFsPx = {_FAMILY_FS_MIN_PX};

    /* 四軸 fit 檢查：右 scroll、底、頂、左
       tolerance +5 為避免子像素邊界誤觸，特別是 vertical-rl + flex 的舍入差異 */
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
            if (r.bottom > cb.bottom + 5) {{
                result.bottomOverflow = true;
                result.details.push('bot+' + Math.round(r.bottom - cb.bottom));
            }}
            if (r.top < cb.top - 5) {{
                result.topOverflow = true;
                result.details.push('top-' + Math.round(cb.top - r.top));
            }}
            if (r.left < cb.left - 5) {{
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
    let step  = 60;     /* 與模板 --family-step 初值一致；60px ≈ 0.5 字身（微抬頭） */
    let gm    = 18;
    names.forEach(n => n.style.fontSize = famFs + 'px');

    /* 階段 1：bottomOverflow 時縮 --family-step（60 → 30，每次 -5px）
       step 最低保 30px 維持輩分視覺差；step=60 起手已小，此階段為微調 */
    while (famCheck(fam).bottomOverflow && step > 30) {{
        step -= 5;
        fam.style.setProperty('--family-step', step + 'px');
    }}
    let chk = famCheck(fam);
    if (chk.ok) return {{ok: true, famFs: Math.round(famFs), step: step, phase: 1}};

    /* 階段 2：縮姓名字級到 FS_FAMILY_NAME_MIN */
    while (!famCheck(fam).ok && famFs > minFsPx) {{
        famFs -= 1;
        names.forEach(n => n.style.fontSize = famFs + 'px');
    }}
    chk = famCheck(fam);
    if (chk.ok) return {{ok: true, famFs: Math.round(famFs), step: step, phase: 2}};

    /* 階段 3：縮 group margin-left（18 → 6px，flex 模式下適用 inline-flow fallback） */
    while (!famCheck(fam).ok && gm > 6) {{
        gm -= 2;
        groups.forEach(g => g.style.marginLeft = gm + 'px');
    }}
    chk = famCheck(fam);
    if (chk.ok) return {{ok: true, famFs: Math.round(famFs), step: step, phase: 3}};

    /* 三階段均耗盡：回傳詳細溢出資訊供上層 raise OverflowError */
    return {{
        ok: false, famFs: Math.round(famFs), step: step, phase: 'exhausted',
        scrollWidth: fam.scrollWidth, clientWidth: fam.clientWidth,
        details: chk.details.slice(0, 8),
    }};
}}
"""


# ──────────────────────────────────────────────────────────────
# Signoff 區塊不可超出 canvas 底部（單一檢查、無階段）
# ──────────────────────────────────────────────────────────────
SIGNOFF_CHECK_JS = f"""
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


__all__ = [
    "BODY_AUTOFIT_JS",
    "FAMILY_AUTOFIT_JS",
    "SIGNOFF_CHECK_JS",
    "PT_TO_PX",
]
