"""對 regions.json 做結構性編輯：列出、新增、移動框、刪除。

手動改 JSON 時最容易出錯的是索引位移與四邊形格式；這裡集中處理。
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

MASK_STALE = "mask_stale.flag"


def mark_mask_stale(work_dir: Path) -> None:
    """框有變動：提醒 inpaint 前先重建遮罩。"""
    try:
        (work_dir / MASK_STALE).write_text("1")
    except OSError:
        pass


def load_page(work_dir: Path) -> tuple[Path, dict, dict]:
    path = work_dir / "regions.json"
    if not path.exists():
        raise FileNotFoundError(f"regions.json not found: {path}（先跑 detect 或 ocr）")
    data = json.loads(path.read_text())
    page = data if "regions" in data else next(iter(data.values()))
    return path, data, page


def save_page(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2))


def bbox(r: dict) -> tuple[int, int, int, int]:
    xs = [p[0] for line in (r.get("lines") or []) for p in line]
    ys = [p[1] for line in (r.get("lines") or []) for p in line]
    if not xs:
        return (0, 0, 0, 0)
    return int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))


def quad_from_box(box: tuple[int, int, int, int]) -> list[list[int]]:
    x0, y0, x1, y1 = box
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def rows(page: dict) -> list[dict]:
    out = []
    for i, r in enumerate(page.get("regions", []), 1):
        out.append({
            "id": i,
            "box": list(bbox(r)),
            "direction": r.get("direction", "v"),
            "font_size": r.get("font_size"),
            "text": r.get("text") or "",
            "translation": r.get("translation") or "",
        })
    return out


def add(page: dict, box: tuple[int, int, int, int], text: str = "",
        translation: str = "", direction: str = "h",
        font_size: float | None = None) -> int:
    x0, y0, x1, y1 = box
    height = max(1, y1 - y0)
    region = {
        "lines": [quad_from_box(box)],
        "text": text,
        "translation": translation,
        "direction": direction,
        "font_size": float(font_size) if font_size else float(max(8, int(height * 0.62))),
        "prob": 1.0,
        "label": "text",
    }
    page.setdefault("regions", []).append(region)
    return len(page["regions"])


def set_box(page: dict, region_id: int, box: tuple[int, int, int, int]) -> None:
    region = page["regions"][region_id - 1]
    # 新框取代第一個四邊形；保留其他行（例如多行文字框）
    if region.get("lines"):
        region["lines"][0] = quad_from_box(box)
    else:
        region["lines"] = [quad_from_box(box)]
    x0, y0, x1, y1 = box
    region["font_size"] = float(max(8, int(max(1, y1 - y0) * 0.62)))


def delete(page: dict, region_id: int) -> dict:
    return page["regions"].pop(region_id - 1)


def page_size(page: dict) -> tuple[int, int]:
    w = int(page.get("width") or 0)
    h = int(page.get("height") or 0)
    if w and h:
        return w, h
    arr = np.array([bbox(r) for r in page.get("regions", [])])
    if arr.size == 0:
        return 0, 0
    return int(arr[:, 2].max()), int(arr[:, 3].max())
