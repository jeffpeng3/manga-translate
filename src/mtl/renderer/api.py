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

from .layout import Region, draw_region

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
    if isinstance(fg, (list, tuple)) and len(fg) >= 3:
        vals = [max(0, min(255, int(v))) for v in fg[:3]]
        if sum(vals) > 240:
            return (0, 0, 0)
        return tuple(vals)  # type: ignore[return-value]
    return (0, 0, 0)


def _nearest_white(gray: np.ndarray, x: int, y: int, r: int = 12) -> tuple[int, int] | None:
    h, w = gray.shape
    for d in range(r + 1):
        for dy in range(-d, d + 1):
            for dx in range(-d, d + 1):
                nx, ny = x + dx, y + dy
                if 0 <= nx < w and 0 <= ny < h and gray[ny, nx] >= 235:
                    return nx, ny
    return None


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
    draw = ImageDraw.Draw(img)
    used = []
    for r in page.get("regions", []):
        text = (r.get("translation") or "").strip()
        if not text:
            continue
        box = _bbox(r.get("lines") or [])
        if scale != 1.0:
            box = tuple(int(v * scale) for v in box)  # type: ignore[assignment]
        layout_box = bubble_box(gray, box) if use_bubble else box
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
        size = draw_region(draw, region, fonts, min_size=min_size, max_size=cap)
        used.append({"box": layout_box, "size": size, "text": text})

    img.save(out_path)
    return {"out": str(out_path), "regions": len(used), "detail": used}
