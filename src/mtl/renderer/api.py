"""把一頁的翻譯 JSON 畫到圖上。

若底圖是修補後的乾淨頁面，會用白色連通區域近似氣泡範圍，
讓文字盡量待在氣泡內，而不是只貼著偵測框。
"""
from __future__ import annotations

import json
import os
from collections import deque
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .layout import Region, draw_region, fit_size_masked, fits, _load_font

_FONT_CANDIDATES = [
    os.environ.get("MTL_FONT", ""),
    str(Path.home() / "manga-translate/fonts/msyh.ttc"),
    str(Path.home() / ".local/share/fonts/msyh.ttc"),
    "/usr/share/fonts/truetype/msttcorefonts/Arial.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKtc-Regular.otf",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]
DEFAULT_FONTS = [p for p in _FONT_CANDIDATES if p]


def _bbox(lines) -> tuple[int, int, int, int]:
    pts = [pt for line in lines for pt in line]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))


def _color(region) -> tuple[int, int, int]:
    fg = region.get("fg_colors")
    bg = region.get("bg_colors")
    if isinstance(fg, (list, tuple)) and len(fg) >= 3:
        vals = [max(0, min(255, int(v))) for v in fg[:3]]
        bright = sum(vals)
        bg_vals = [int(v) for v in bg[:3]] if isinstance(bg, (list, tuple)) and len(bg) >= 3 else None
        if bright > 700 and bg_vals and sum(bg_vals) < 300:
            return tuple(vals)  # 深底白字
        if bright > 700:
            return (0, 0, 0)
        return tuple(vals)  # type: ignore[return-value]
    return (0, 0, 0)


def _nearest_white(gray: np.ndarray, x: int, y: int, r: int = 45) -> tuple[int, int] | None:
    h, w = gray.shape
    for d in range(r + 1):
        for dy in range(-d, d + 1):
            for dx in range(-d, d + 1):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and gray[ny, nx] >= 235:
                    return nx, ny
    return None


def trim_white(gray: np.ndarray, box: tuple[int, int, int, int], limit: int = 12):
    """把框的四邊往內縮，直到不再壓在深色邊線上（找白色內緣）。"""
    x0, y0, x1, y1 = box

    def dark_ratio_line(vals):
        return float((vals < 160).mean()) if vals.size else 1.0

    for _ in range(limit):
        if x1 - x0 < 8 or y1 - y0 < 8:
            break
        moved = False
        if dark_ratio_line(gray[y0, x0:x1]) > 0.25:
            y0 += 1; moved = True
        if dark_ratio_line(gray[y1 - 1, x0:x1]) > 0.25:
            y1 -= 1; moved = True
        if dark_ratio_line(gray[y0:y1, x0]) > 0.25:
            x0 += 1; moved = True
        if dark_ratio_line(gray[y0:y1, x1 - 1]) > 0.25:
            x1 -= 1; moved = True
        if not moved:
            break
    return (x0, y0, x1, y1)


def mask_box(mask: np.ndarray, box: tuple[int, int, int, int], pad: float = 0.25):
    """用偵測器的氣泡遮罩，找出框中心所屬的氣泡範圍。"""
    h, w = mask.shape
    x0, y0, x1, y1 = box
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    ex0 = max(0, int(x0 - bw * pad)); ex1 = min(w, int(x1 + bw * pad))
    ey0 = max(0, int(y0 - bh * pad)); ey1 = min(h, int(y1 + bh * pad))
    # 中心可能落在字上（遮罩內是氣泡，字被挖掉），往外找最近的氣泡像素
    start = None
    for r in range(0, max(bw, bh // 2) + 1, 2):
        for dy in range(-r, r + 1, 2):
            for dx in range(-r, r + 1, 2):
                nx, ny = cx + dx, cy + dy
                if ex0 <= nx < ex1 and ey0 <= ny < ey1 and mask[ny, nx] > 0:
                    start = (nx, ny); break
            if start: break
        if start: break
    if not start:
        return box
    from collections import deque
    seen = np.zeros_like(mask, dtype=bool)
    dq = deque([start]); seen[start[1], start[0]] = True
    xs, ys = [], []
    while dq:
        x, y = dq.popleft()
        if not (ex0 <= x < ex1 and ey0 <= y < ey1) or mask[y, x] == 0:
            continue
        xs.append(x); ys.append(y)
        for nx, ny in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
            if 0 <= nx < w and 0 <= ny < h and not seen[ny, nx]:
                seen[ny, nx] = True; dq.append((nx, ny))
    if len(xs) < 200:
        return box
    nb = (min(xs), min(ys), max(xs), max(ys))
    if nb[2] - nb[0] < bw * 0.6 or nb[3] - nb[1] < bh * 0.6:
        return box
    # 氣泡是圓角/橢圓，留一點內縮避免四個角落壓到邊線
    inset_x = int((nb[2] - nb[0]) * 0.08)
    inset_y = int((nb[3] - nb[1]) * 0.06)
    if nb[2] - nb[0] - 2 * inset_x > bw * 0.5 and nb[3] - nb[1] - 2 * inset_y > bh * 0.5:
        return (nb[0] + inset_x, nb[1] + inset_y, nb[2] - inset_x, nb[3] - inset_y)
    return nb


def bubble_box(gray: np.ndarray, box: tuple[int, int, int, int], pad: float = 0.35):
    """用白色連通區域估氣泡範圍；找不到或不合理就回原框。"""
    h, w = gray.shape
    x0, y0, x1, y1 = box
    bw, bh = max(1, x1 - x0), max(1, y1 - y0)
    start = _nearest_white(gray, (x0 + x1) // 2, (y0 + y1) // 2)
    if start is None:
        return box
    ex0 = max(0, int(x0 - bw * pad))
    ex1 = min(w, int(x1 + bw * pad))
    ey0 = max(0, int(y0 - bh * pad))
    ey1 = min(h, int(y1 + bh * pad))
    white = gray >= 235
    seen = np.zeros_like(white, dtype=bool)
    dq = deque([start])
    seen[start[1], start[0]] = True
    xs, ys = [], []
    while dq:
        x, y = dq.popleft()
        if not (ex0 <= x < ex1 and ey0 <= y < ey1):
            continue
        if not white[y, x]:
            continue
        xs.append(x)
        ys.append(y)
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not seen[ny, nx]:
                seen[ny, nx] = True
                dq.append((nx, ny))
    if len(xs) < 200:
        return box
    nx0, ny0, nx1, ny1 = min(xs), min(ys), max(xs), max(ys)
    area_old = bw * bh
    area_new = max(1, (nx1 - nx0) * (ny1 - ny0))
    if not (0.9 <= area_new / area_old <= 2.6):
        return box
    return (nx0, ny0, nx1, ny1)


def render_page(
    base_path: str | Path,
    json_path: str | Path,
    out_path: str | Path,
    fonts: list[str] | None = None,
    scale: float = 1.0,
    use_bubble: bool = False,
    bubble_mask_path: str | Path | None = None,
    min_size: int = 8,
    max_size: int = 96,
) -> dict:
    fonts = fonts or [f for f in DEFAULT_FONTS if Path(f).exists()]
    if not fonts:
        raise RuntimeError("no usable font found")

    data = json.load(open(json_path))
    page = data if "regions" in data else next(iter(data.values()))

    img = Image.open(base_path).convert("RGB")
    gray = np.array(img.convert("L"))
    full = img
    bubble = None
    bubble_soft = None
    bm_path = Path(bubble_mask_path) if bubble_mask_path else Path(json_path).parent / "bubble.png"
    if bm_path.exists():
        bm = Image.open(bm_path).convert("L")
        if bm.size == img.size:
            from PIL import ImageFilter
            bubble = np.array(bm)
            # 侵蝕 2~3px，讓文字與氣泡邊線保持距離，避免被裁掉
            bubble_soft = np.array(bm.filter(ImageFilter.MinFilter(7)))
    draw = ImageDraw.Draw(img)
    used = []
    for ri, r in enumerate(page.get("regions", []), 1):
        text = (r.get("translation") or "").strip()
        if not text:
            continue
        box = _bbox(r.get("lines") or [])
        if scale != 1.0:
            box = tuple(int(v * scale) for v in box)  # type: ignore[assignment]
        masked = False
        if bubble is not None:
            layout_box = mask_box(bubble, box)
            masked = layout_box != box
            if not masked:
                layout_box = trim_white(gray, box)
        else:
            layout_box = trim_white(gray, box)
        region = Region(
            box=layout_box,
            text=text,
            direction=r.get("direction", "v"),
            color=_color(r),
            stroke=float(r.get("stroke_width") or 0.07),
            line_spacing=float(r.get("line_spacing") or 1.0),
        )
        est = float(r.get("font_size") or 0)
        cap = max_size if est <= 0 else max(min_size, min(max_size, int(est * 2.4)))
        # 每個區塊畫在獨立圖層，只把框內的部分貼回，保證不會溢出框外
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        if masked:
            size, placements, ok = fit_size_masked(bubble_soft if bubble_soft is not None else bubble, region, max_size=cap)
            if ok and placements:
                font = _load_font(fonts, size)
                stroke = max(0, int(size * region.stroke))
                ld = ImageDraw.Draw(layer)
                for gx, gy, ch in placements:
                    ld.text((gx, gy), ch, font=font, fill=region.color, anchor="mm",
                            stroke_width=stroke, stroke_fill=(255, 255, 255))
            else:
                size = draw_region(ImageDraw.Draw(layer), region, fonts, min_size=min_size, max_size=cap)
                masked = False
        else:
            size = draw_region(ImageDraw.Draw(layer), region, fonts, min_size=min_size, max_size=cap)
        x0, y0, x1, y1 = layout_box
        x0 = max(0, min(x0, img.width)); y0 = max(0, min(y0, img.height))
        x1 = max(x0, min(x1, img.width)); y1 = max(y0, min(y1, img.height))
        if x1 > x0 and y1 > y0:
            crop = layer.crop((x0, y0, x1, y1))
            if masked:
                from PIL import ImageChops
                clip = Image.fromarray(bubble[y0:y1, x0:x1]).point(lambda v: 255 if v > 0 else 0).convert("L")
                combined = ImageChops.multiply(crop.getchannel("A"), clip)
                img.paste(crop.convert("RGB"), (x0, y0), combined)
            else:
                img.paste(crop, (x0, y0), crop)
        used.append({"id": ri, "box": layout_box, "size": size, "text": text,
                     "masked": masked, "overflow": not fits(region, size)
                     and not fits(region, size, break_words=True)})

    img.save(out_path)
    return {"out": str(out_path), "regions": len(used), "detail": used}
