"""文字排版：把翻譯文字塞進指定區塊（不依賴 Qt）。

- 直排：自動分欄，欄內由上而下，欄序由右而左
- 橫排：自動換行
- [BR] 視為強制換欄／換行
- 字級用二分搜尋，選能塞進框內的最大值
"""
from __future__ import annotations

import math
import logging
import re
from dataclasses import dataclass, field

from PIL import ImageFont

log = logging.getLogger(__name__)

_TOP_RIGHT = set("、。，．,.")
# 不能放在行首的收尾標點（避免「。」單獨一行）
_NO_LINE_START = set("、。，．,.!?！？…‥」』）)】〕》〉”’%")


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


def _chunk(seg: str, per: int) -> list[str]:
    return [seg[i : i + per] for i in range(0, len(seg), per)] or [""]


def _wrap(seg: str, per: int) -> list[str]:
    """拉丁單字優先斷在空白；CJK 逐字可斷。單字本身過長則保留，讓字級往下縮。"""
    tokens = re.findall(r"[A-Za-z0-9][A-Za-z0-9'’._%+/-]*|.", seg, re.S)
    lines: list[str] = []
    cur = ""
    for tok in tokens:
        if tok.isspace():
            if cur:
                cur += " "
            continue
        if tok in _NO_LINE_START and cur.strip():
            cur += tok  # 收尾標點黏在前一行，必要時讓字級縮一級
            continue
        if len(cur) + len(tok) <= per:
            cur += tok
            continue
        if cur.strip():
            lines.append(cur.rstrip())
        cur = tok
    if cur.strip() or not lines:
        lines.append(cur.rstrip())
    return lines


def _split(segments: list[str], per: int, direction: str = "v",
           break_words: bool = False) -> list[str]:
    """把強制段落再切成每欄/每行。橫排有拉丁字母時以單字為單位換行。"""
    per = max(1, per)
    out: list[str] = []
    for seg in segments:
        if not seg:
            continue
        words = bool(re.search(r"[A-Za-z0-9]", seg))
        if direction == "h" and words and not break_words:
            out.extend(_wrap(seg, per))
        else:
            out.extend(_chunk(seg, per))
    return out or [""]


def _char_width(size: int, segments: list[str]) -> float:
    """ASCII 平均字寬約 0.55em；含 CJK 時用 1em 比較保守。"""
    text = "".join(segments)
    if text and all(ord(c) < 128 for c in text):
        return size * 0.55
    return float(size)


def _layout(segments: list[str], size: int, box: tuple[int, int, int, int],
            direction: str, spacing: float, break_words: bool = False):
    x0, y0, x1, y1 = box
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    if direction == "v":
        per = max(1, int(h // max(1, size)))
        cols = _split(segments, per, "v")
        return cols, len(cols) * size * spacing, w, per
    per = max(1, int(w // max(1, _char_width(size, segments))))
    lines = _split(segments, per, "h", break_words)
    return lines, len(lines) * size * spacing, h, per


HARD_MIN_SIZE = 3


def fits(r: Region, size: int, break_words: bool = False) -> bool:
    cols, need, limit, per = _layout(r.segments, size, r.box, r.direction,
                                     r.line_spacing, break_words)
    widest = max((len(c) for c in cols), default=0)
    return (need <= limit and widest <= per
            and sum(len(c) for c in cols) == sum(len(x) for x in r.segments))


def fit_size(r: Region, min_size: int = 6, max_size: int = 96,
             break_words: bool = False) -> int:
    """回傳能塞進框的最大字級；必要時降到 HARD_MIN_SIZE 以下，寧可小也不要溢出。"""
    lo, hi, best = HARD_MIN_SIZE, max_size, HARD_MIN_SIZE
    while lo <= hi:
        mid = (lo + hi) // 2
        if fits(r, mid, break_words):
            best, lo = mid, mid + 1
        else:
            hi = mid - 1
    return best


def overflows(r: Region, size: int, break_words: bool = False) -> bool:
    return not fits(r, size, break_words)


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
    break_words = False
    if not fits(r, size):
        # 單字真的太長：先縮到極限，仍放不下才允許切字
        size = fit_size(r, min_size=min_size, max_size=max_size, break_words=True)
        break_words = True
    if overflows(r, size, break_words):
        log.warning("text still overflows box %s at size %d: %s", r.box, size, r.text[:20])
    font = _load_font(font_paths, size)
    x0, y0, x1, y1 = r.box
    w, h = x1 - x0, y1 - y0
    stroke = max(0, int(size * r.stroke))
    cols, _, _, _ = _layout(r.segments, size, r.box, r.direction, r.line_spacing, break_words)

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


def _column_span(mask, x: int, y0: int, y1: int):
    """回傳某一欄在 [y0,y1) 內最長的連續可排範圍 (top, bottom)。"""
    col = mask[y0:y1, x] > 0
    best = None
    start = None
    for i, v in enumerate(col):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if best is None or (i - start) > (best[1] - best[0]):
                best = (y0 + start, y0 + i)
            start = None
    if start is not None:
        if best is None or (len(col) - start) > (best[1] - best[0]):
            best = (y0 + start, y1)
    return best


def _row_span(mask, y: int, x0: int, x1: int):
    row = mask[y, x0:x1] > 0
    best = None
    start = None
    for i, v in enumerate(row):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if best is None or (i - start) > (best[1] - best[0]):
                best = (x0 + start, x0 + i)
            start = None
    if start is not None:
        if best is None or (len(row) - start) > (best[1] - best[0]):
            best = (x0 + start, x1)
    return best


def plan_masked(mask, r: Region, size: int):
    """依遮罩逐欄/逐列排字，回傳 (placements, all_placed)。

    placements: [(x, y, ch)]，y 是字元中心；橫排時 x 是中心、y 是基線。
    """
    x0, y0, x1, y1 = r.box
    placements = []
    if r.direction == "v":
        xs = list(range(x1 - size, x0 + size // 2, -size))
        spans = [_column_span(mask, x, y0, y1) for x in xs]
        spans = [sp for sp in spans if sp and (sp[1] - sp[0]) >= size]
        seg_i, pos = 0, 0
        for x, (top, bottom) in zip(xs, spans):
            if seg_i >= len(r.segments):
                break
            cap = (bottom - top - size) // size
            if cap <= 0:
                continue
            seg = r.segments[seg_i]
            chunk = seg[pos : pos + cap]
            for i, ch in enumerate(chunk):
                placements.append((x, top + size + i * size, ch))
            pos += len(chunk)
            if pos >= len(seg):
                seg_i += 1
                pos = 0
        return placements, seg_i >= len(r.segments)
    ys = list(range(y0 + size, y1 - size // 2, size))
    spans = [_row_span(mask, y, x0, x1) for y in ys]
    spans = [sp for sp in spans if sp and (sp[1] - sp[0]) >= size]
    seg_i, pos = 0, 0
    for y, (left, right) in zip(ys, spans):
        if seg_i >= len(r.segments):
            break
        cap = (right - left - size) // size
        if cap <= 0:
            continue
        seg = r.segments[seg_i]
        chunk = seg[pos : pos + cap]
        for i, ch in enumerate(chunk):
            placements.append((left + size + i * size, y, ch))
        pos += len(chunk)
        if pos >= len(seg):
            seg_i += 1
            pos = 0
    return placements, seg_i >= len(r.segments)


def fit_size_masked(mask, r: Region, max_size: int = 96) -> tuple[int, list, bool]:
    best = (HARD_MIN_SIZE, [], False)
    lo, hi = HARD_MIN_SIZE, max_size
    while lo <= hi:
        mid = (lo + hi) // 2
        placements, ok = plan_masked(mask, r, mid)
        if ok:
            best = (mid, placements, True)
            lo = mid + 1
        else:
            hi = mid - 1
    if best[2]:
        return best
    placements, ok = plan_masked(mask, r, HARD_MIN_SIZE)
    return HARD_MIN_SIZE, placements, ok
