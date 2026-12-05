"""從 regions.json 重建文字遮罩。

偵測階段（koharu／RapidOCR）會直接產生遮罩；但手動改過框之後，
遮罩就過期了。這裡用 regions 的 lines 重新畫一份，供 `mask` 子命令
與 `inpaint` 自動重建使用。
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np


def _expand(pts: np.ndarray, pad: float) -> np.ndarray:
    """以四邊形中心為原點，往外擴 pad 像素。"""
    if pad <= 0:
        return pts.astype(np.int32)
    c = pts.mean(axis=0)
    v = pts - c
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (pts + v / n * pad).astype(np.int32)


def mask_from_page(page: dict, pad: float = 0.03) -> np.ndarray:
    """把一頁的 regions 畫成 0/255 遮罩。pad 是相對四邊形短邊的擴張比例。"""
    regions = page.get("regions", [])
    w = int(page.get("width") or 0)
    h = int(page.get("height") or 0)
    if not w or not h:
        xs = [pt[0] for r in regions for line in (r.get("lines") or []) for pt in line]
        ys = [pt[1] for r in regions for line in (r.get("lines") or []) for pt in line]
        w = int(max(xs)) + 1 if xs else 1
        h = int(max(ys)) + 1 if ys else 1
    mask = np.zeros((h, w), dtype=np.uint8)
    for r in regions:
        for line in r.get("lines") or []:
            pts = np.asarray(line, dtype=float)
            if len(pts) < 3:
                continue
            bw = float(pts[:, 0].max() - pts[:, 0].min())
            bh = float(pts[:, 1].max() - pts[:, 1].min())
            pad_px = max(0.0, min(bw, bh) * pad)
            cv2.fillPoly(mask, [_expand(pts, pad_px)], 255)
    if mask.any():
        # 補掉反鋸齒邊緣
        mask = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=1)
    return mask


def rebuild_mask(work_dir: Path, pad: float = 0.03) -> dict:
    """讀 work_dir/regions.json，重寫 mask.png。"""
    regions_path = work_dir / "regions.json"
    if not regions_path.exists():
        raise FileNotFoundError(f"regions.json not found: {regions_path} (先跑 detect 或 ocr)")
    data = json.loads(regions_path.read_text())
    page = data if "regions" in data else next(iter(data.values()))
    mask = mask_from_page(page, pad=pad)
    out = work_dir / "mask.png"
    cv2.imwrite(str(out), mask)
    return {
        "mask": str(out),
        "regions": len(page.get("regions", [])),
        "mask_px": int((mask > 0).sum()),
        "pad": pad,
    }
