"""文字排版：把翻譯文字塞進指定區塊（不依賴 Qt）。

- 直排：自動分欄，欄內由上而下，欄序由右而左
- 橫排：自動換行
- [BR] 視為強制換欄／換行
- 字級用二分搜尋，選能塞進框內的最大值
"""
from __future__ import annotations

import math
import logging
from dataclasses import dataclass, field

from PIL import ImageFont

log = logging.getLogger(__name__)

_TOP_RIGHT = set("、。，．,.")


@dataclass
class Region:
    box: tuple[int, int, int, int]
    text: str
    direction: str = "v"
    color: tuple[int, int, int] = (0, 0, 0)
    stroke: float = 0.07
    line_spacing: float = 1.0
    segments: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.segments:
            self.segments = [s for s in self.text.split("[BR]") if s] or [""]


def _split(segments: list[str], per: int) -> list[str]:
    """把強制段落再切成每欄/每行 per 個字。"""
    per = max(1, per)
    out: list[str] = []
    for seg in segments:
        if not seg:
            continue
        out.extend(seg[i : i + per] for i in range(0, len(seg), per))
    return out or [""]


def _layout(segments: list[str], size: int, box: tuple[int, int, int, int], direction: str, spacing: float):
    x0, y0, x1, y1 = box
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    if direction == "v":
        per = max(1, int(h // max(1, size)))
        cols = _split(segments, per)
        return cols, len(cols) * size * spacing, w
    per = max(1, int(w // max(1, size)))
    lines = _split(segments, per)
    return lines, len(lines) * size * spacing, h


HARD_MIN_SIZE = 3


def fits(r: Region, size: int) -> bool:
    cols, need, limit = _layout(r.segments, size, r.box, r.direction, r.line_spacing)
    return need <= limit and sum(len(c) for c in cols) == sum(len(x) for x in r.segments)


def fit_size(r: Region, min_size: int = 6, max_size: int = 96) -> int:
    """回傳能塞進框的最大字級；必要時降到 HARD_MIN_SIZE 以下，寧可小也不要溢出。"""
    lo, hi, best = HARD_MIN_SIZE, max_size, HARD_MIN_SIZE
    while lo <= hi:
        mid = (lo + hi) // 2
        cols, need_a, limit_a = _layout(r.segments, mid, r.box, r.direction, r.line_spacing)
        total = sum(len(c) for c in cols)
        # 每個字都要放得進去，而且總欄寬/行高不能超過框
        fits_here = need_a <= limit_a and total == sum(len(s) for s in r.segments)
        if fits_here:
            best, lo = mid, mid + 1
        else:
            hi = mid - 1
    return best


def overflows(r: Region, size: int) -> bool:
    return not fits(r, size)


def _load_font(paths: list[str], size: int) -> ImageFont.FreeTypeFont:
    last = None
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except Exception as e:  # noqa: BLE001
            last = e
    raise RuntimeError(f"cannot load any font: {paths} ({last})")


def _offset(ch: str, size: int, direction: str) -> tuple[int, int]:
    if direction != "v":
        return 0, 0
    if ch in _TOP_RIGHT:
        return -int(size * 0.32), -int(size * 0.42)
    return 0, 0


def draw_region(draw, r: Region, font_paths: list[str], min_size: int = 6, max_size: int = 96) -> int:
    size = fit_size(r, min_size=min_size, max_size=max_size)
    if overflows(r, size):
        log.warning("text still overflows box %s at size %d: %s", r.box, size, r.text[:20])
    font = _load_font(font_paths, size)
    x0, y0, x1, y1 = r.box
    w, h = x1 - x0, y1 - y0
    stroke = max(0, int(size * r.stroke))
    cols, _, _ = _layout(r.segments, size, r.box, r.direction, r.line_spacing)

    if r.direction == "v":
        block_w = len(cols) * size * r.line_spacing
        start_x = x0 + (w - block_w) / 2 + size / 2
        ncols = len(cols)
        for ci, seg in enumerate(cols):
            # 直排由右而左：第一個 chunk 放最右欄
            cx = start_x + (ncols - 1 - ci) * size * r.line_spacing
            for li, ch in enumerate(seg):
                cy = y0 + size / 2 + li * size
                dx, dy = _offset(ch, size, "v")
                draw.text((cx + dx, cy + dy), ch, font=font, fill=r.color, anchor="mm",
                          stroke_width=stroke, stroke_fill=(255, 255, 255))
    else:
        block_h = len(cols) * size * r.line_spacing
        start_y = y0 + (h - block_h) / 2 + size / 2
        for li, line in enumerate(cols):
            cy = start_y + li * size * r.line_spacing
            draw.text((x0 + size * 0.1, cy), line, font=font, fill=r.color, anchor="lm",
                      stroke_width=stroke, stroke_fill=(255, 255, 255))
    return size
