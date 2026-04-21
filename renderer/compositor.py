"""
訃聞版面合成器
將各文字區塊繪製到背景圖上，產出最終圖片
"""
from __future__ import annotations
from pathlib import Path
from typing import Tuple, List, Dict, Any

from PIL import Image, ImageDraw, ImageFont

import config
from models import FamilyMember
from renderer.layout_engine import VerticalLayoutEngine

# ─── 顏色常數 ──────────────────────────────────────────────
COLOR_BLACK = (26, 26, 26)
COLOR_DARK = (40, 20, 10)
COLOR_RED = (139, 0, 0)
COLOR_RED2 = (180, 20, 20)
COLOR_GRAY = (100, 100, 100)
COLOR_WHITE = (255, 255, 255)


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(config.FONT_PATH, size)
    except Exception:
        # fallback: 系統預設（無中文支援，僅開發環境備用）
        return ImageFont.load_default()


def _load_background(template_id: str) -> Image.Image:
    tmpl = config.TEMPLATES.get(template_id)
    if tmpl and Path(tmpl["path"]).exists():
        bg = Image.open(tmpl["path"]).convert("RGB")
        return bg.resize((config.OUTPUT_WIDTH, config.OUTPUT_HEIGHT), Image.LANCZOS)
    # 無背景圖時產生素色底
    img = Image.new("RGB", (config.OUTPUT_WIDTH, config.OUTPUT_HEIGHT), (240, 232, 210))
    return img


def _draw_header(draw: ImageDraw.ImageDraw, W: int):
    """頂部：世寅學鄉友成親煙（橫書，紅色）"""
    font = _load_font(52)
    text = "煙親戚友鄉學寅世"
    bbox = font.getbbox(text)
    tw = bbox[2] - bbox[0]
    x = (W - tw) // 2
    draw.text((x, int(W * 0.022)), text, font=font, fill=COLOR_RED)


def _draw_wen(draw: ImageDraw.ImageDraw, img: Image.Image):
    """「聞」字（左上，巨字）"""
    font = _load_font(240)
    x = int(config.OUTPUT_WIDTH * 0.03)
    y = int(config.OUTPUT_HEIGHT * 0.06)
    draw.text((x, y), "聞", font=font, fill=COLOR_DARK)


def _draw_subtitle(draw: ImageDraw.ImageDraw):
    """「謹哀此計」直書（「聞」字右側）"""
    W, H = config.OUTPUT_WIDTH, config.OUTPUT_HEIGHT
    x = int(W * 0.165)
    y_start = int(H * 0.07)

    chars = [("謹", 34, COLOR_RED2), ("哀", 68, COLOR_DARK),
             ("此", 44, COLOR_DARK), ("計", 44, COLOR_DARK)]
    for ch, size, color in chars:
        font = _load_font(size)
        draw.text((x, y_start), ch, font=font, fill=color)
        y_start += _load_font(size).getbbox(ch)[3] + 4


def _draw_body(
    draw: ImageDraw.ImageDraw,
    text_data: Dict[str, Any],
    W: int, H: int,
):
    """主文：直書由右至左"""
    engine = VerticalLayoutEngine(W, H)

    font_body = _load_font(44)
    font_title = _load_font(50)

    # 主文區域：x 從 95% 開始，往左到 25%
    x_right = int(W * 0.955)
    y_top = int(H * 0.095)
    area_h = int(H * 0.58)
    col_gap = 14

    cur_x = x_right

    # 第1列：稱謂（加大）
    cur_x = engine.draw_vertical_text(
        draw, text_data["title"],
        x=cur_x, y=y_top,
        font=font_title, color=COLOR_DARK,
        line_spacing=1.55, col_gap=col_gap,
        max_height=area_h,
    )
    cur_x -= 20  # 額外間距

    # 後續段落
    for para in text_data["body"]:
        cur_x = engine.draw_vertical_text(
            draw, para,
            x=cur_x, y=y_top,
            font=font_body, color=COLOR_BLACK,
            line_spacing=1.55, col_gap=col_gap,
            max_height=area_h,
        )
        cur_x -= 6


def _draw_family(
    draw: ImageDraw.ImageDraw,
    members: List[FamilyMember],
    sign_off: str,
    W: int, H: int,
):
    """家屬區：直書，下方 35% 區域"""
    font_role = _load_font(32)   # 稱謂字號
    font_name = _load_font(40)   # 姓名字號
    font_sign = _load_font(38)

    y_top = int(H * 0.63)
    area_h = int(H * 0.32)
    x_right = int(W * 0.955)
    col_gap = 10

    engine = VerticalLayoutEngine(W, H)
    cur_x = x_right

    # 依稱謂分組（相同稱謂共用標籤）
    processed: List[Tuple[str, List[str], List[str | None]]] = []
    prev_role = None
    group_names: List[str] = []
    group_notes: List[str | None] = []

    for m in members:
        if m.role != prev_role:
            if prev_role is not None:
                processed.append((prev_role, group_names, group_notes))
            prev_role = m.role
            group_names = [m.name]
            group_notes = [m.note]
        else:
            group_names.append(m.name)
            group_notes.append(m.note)
    if prev_role:
        processed.append((prev_role, group_names, group_notes))

    for role, names, notes in processed:
        # 稱謂欄（上方）
        cur_x = engine.draw_vertical_text(
            draw, role,
            x=cur_x, y=y_top,
            font=font_role, color=COLOR_GRAY,
            line_spacing=1.4, col_gap=col_gap,
            max_height=int(area_h * 0.38),
        )
        cur_x += _load_font(32).getbbox("中")[2]  # 回到同欄

        # 姓名欄（下方緊接）
        name_y = y_top + int(area_h * 0.34)
        for i, name in enumerate(names):
            note = notes[i]
            full = name if not note else f"{name}\n（{note}）"
            left = engine.draw_vertical_text(
                draw, full,
                x=cur_x, y=name_y,
                font=font_name, color=COLOR_DARK,
                line_spacing=1.4, col_gap=0,
                max_height=int(area_h * 0.66),
            )
            cur_x = left
        cur_x -= col_gap

    # 底部：同 泣 啟
    sign_chars = sign_off.split("　")
    sign_x_positions = [int(W * 0.72), int(W * 0.50), int(W * 0.30)]
    sign_y = int(H * 0.925)
    for i, ch in enumerate(sign_chars):
        if i < len(sign_x_positions):
            draw.text((sign_x_positions[i], sign_y), ch,
                      font=font_sign, fill=COLOR_DARK)


def _draw_decline(draw: ImageDraw.ImageDraw, text: str, W: int, H: int):
    """懇辭區塊（左側中下）"""
    if not text:
        return
    font = _load_font(28)
    x = int(W * 0.025)
    y = int(H * 0.44)
    engine = VerticalLayoutEngine(W, H)
    engine.draw_vertical_text(
        draw, text,
        x=x + font.getbbox("中")[2],
        y=y, font=font, color=COLOR_DARK,
        line_spacing=1.5, col_gap=6,
        max_height=int(H * 0.40),
    )


def _draw_bottom_note(draw: ImageDraw.ImageDraw, W: int, H: int):
    """族繁不及備載"""
    font = _load_font(26)
    draw.text((int(W * 0.025), int(H * 0.86)),
              "（族繁不及備載）", font=font, fill=COLOR_GRAY)


# ─── 主合成函數 ────────────────────────────────────────────

def compose(text_data: Dict[str, Any], template_id: str) -> Image.Image:
    """
    主入口：合成完整訃聞圖片。
    text_data 來自 generator.generate_text()
    """
    W, H = config.OUTPUT_WIDTH, config.OUTPUT_HEIGHT

    img = _load_background(template_id)
    draw = ImageDraw.Draw(img)

    _draw_header(draw, W)
    _draw_wen(draw, img)
    _draw_subtitle(draw)
    _draw_body(draw, text_data, W, H)
    _draw_family(draw, text_data["family"], text_data["sign_off"], W, H)

    if text_data.get("decline_gifts"):
        _draw_decline(draw, text_data["decline_gifts"], W, H)

    if text_data.get("bottom_note"):
        _draw_bottom_note(draw, W, H)

    return img
