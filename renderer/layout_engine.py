"""
中文直書排版引擎
- 文字由上至下、欄位由右至左
- 支援不同字號、顏色
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Tuple, Optional
from PIL import ImageDraw, ImageFont


@dataclass
class TextBlock:
    """一個直書欄位"""
    text: str
    font: ImageFont.FreeTypeFont
    color: Tuple[int, int, int] = (26, 26, 26)
    line_spacing: float = 1.5   # 行距倍數（相對於字寬）


@dataclass
class VerticalColumn:
    """一欄直書文字的座標計算結果"""
    chars: List[str]
    positions: List[Tuple[int, int]]  # 每個字的 (x, y)
    col_width: int


class VerticalLayoutEngine:
    """
    直書排版引擎：將文字串轉為逐字座標

    使用方式：
        engine = VerticalLayoutEngine(canvas_w, canvas_h)
        engine.set_area(x_right, y_top, area_width, area_height)
        x_next = engine.add_column(draw, text, font, color)
    """

    def __init__(self, canvas_w: int, canvas_h: int):
        self.canvas_w = canvas_w
        self.canvas_h = canvas_h
        self._area_x_right = canvas_w
        self._area_y_top = 0
        self._area_h = canvas_h
        self._current_x = canvas_w   # 目前欄位的右邊界（由右往左推進）

    def set_area(self, x_right: int, y_top: int,
                 area_height: int, area_width: int):
        """設定可繪製區域"""
        self._area_x_right = x_right
        self._area_y_top = y_top
        self._area_h = area_height
        self._area_w = area_width
        self._current_x = x_right

    def add_column(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        font: ImageFont.FreeTypeFont,
        color: Tuple[int, int, int] = (26, 26, 26),
        line_spacing: float = 1.6,
        col_gap: int = 0,
        max_height: Optional[int] = None,
    ) -> int:
        """
        在目前位置繪製一欄直書文字，由右往左推進。
        回傳：下一欄的右邊界 x 座標（即目前欄位的左邊界）
        """
        char_w = self._get_char_size(font)
        char_h = int(char_w * line_spacing)
        area_h = max_height or self._area_h

        x = self._current_x - char_w
        y = self._area_y_top

        for ch in text:
            if ch == "\n":
                # 換行 = 往左移一欄
                self._current_x = x + char_w
                x = self._current_x - char_w
                x -= char_w + col_gap
                self._current_x = x + char_w
                y = self._area_y_top
                continue

            if y + char_h > self._area_y_top + area_h:
                # 目前欄滿，自動換欄
                x -= char_w + col_gap
                y = self._area_y_top

            draw.text((x, y), ch, font=font, fill=color)
            y += char_h

        self._current_x = x - col_gap
        return self._current_x

    def draw_vertical_text(
        self,
        draw: ImageDraw.ImageDraw,
        text: str,
        x: int,
        y: int,
        font: ImageFont.FreeTypeFont,
        color: Tuple[int, int, int] = (26, 26, 26),
        line_spacing: float = 1.6,
        col_gap: int = 8,
        max_height: Optional[int] = None,
    ) -> int:
        """
        從指定 (x, y) 起始繪製直書文字（單欄，換行時往左推進）。
        回傳最終的左邊界 x 值。
        """
        char_w = self._get_char_size(font)
        char_h = int(char_w * line_spacing)
        area_h = max_height or self._area_h
        cur_x = x
        cur_y = y

        for ch in text:
            if ch == "\n":
                cur_x -= (char_w + col_gap)
                cur_y = y
                continue
            if cur_y + char_h > y + area_h:
                cur_x -= (char_w + col_gap)
                cur_y = y
            draw.text((cur_x, cur_y), ch, font=font, fill=color)
            cur_y += char_h

        return cur_x

    @staticmethod
    def _get_char_size(font: ImageFont.FreeTypeFont) -> int:
        """取得字型的基準字寬（以常見中文字「中」為準）"""
        bbox = font.getbbox("中")
        return bbox[2] - bbox[0]
