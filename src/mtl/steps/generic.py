"""通用圖片的偵測＋OCR：RapidOCR（PP-OCR 系列 ONNX，CPU）。

不是漫畫專用：適合資訊圖、簡報、截圖這類橫排文字。
輸出與漫畫流程相同的 regions.json（direction 固定為 h），並由框產生遮罩。
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np


def _box_to_quad(box) -> list[list[int]]:
    pts = np.asarray(box, dtype=float)
    x0, y0 = pts[:, 0].min(), pts[:, 1].min()
    x1, y1 = pts[:, 0].max(), pts[:, 1].max()
    return [[int(x0), int(y0)], [int(x1), int(y0)], [int(x1), int(y1)], [int(x0), int(y1)]]


def _sample_text_color(img: np.ndarray, quad: list[list[int]]) -> list[int]:
    """取框內偏暗的前 25% 像素中位數，當作文字顏色。"""
    x0, y0 = quad[0]
    x1, y1 = quad[2]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(img.shape[1], x1), min(img.shape[0], y1)
    if x1 <= x0 or y1 <= y0:
        return [0, 0, 0]
    crop = img[y0:y1, x0:x1].reshape(-1, 3).astype(np.float32)
    lum = crop.mean(axis=1)
    thr = np.quantile(lum, 0.25)
    dark = crop[lum <= thr]
    if len(dark) == 0:
        return [0, 0, 0]
    med = np.median(dark, axis=0)
    return [int(v) for v in med]


def detect_and_ocr(image_path: Path, work_dir: Path,
                   box_thresh: float = 0.5, text_score: float = 0.5,
                   unclip_ratio: float = 1.6) -> dict:
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:
        raise RuntimeError(
            "rapidocr not installed; install the generic extra: "
            "uv tool install --python 3.12 'mtl-manga[generic]'"
        ) from exc

    img = cv2.imread(str(image_path))
    if img is None:
        raise FileNotFoundError(image_path)

    engine = RapidOCR()
    result, _ = engine(str(image_path), box_thresh=box_thresh,
                       text_score=text_score, unclip_ratio=unclip_ratio)
    regions = []

    for box, text, score in (result or []):
        text = (text or "").strip()
        if not text:
            continue
        quad = _box_to_quad(box)
        h = quad[2][1] - quad[0][1]
        regions.append({
            "lines": [quad],
            "text": text,
            "direction": "h",
            "font_size": float(max(8, int(h * 0.62))),
            "prob": float(score or 1.0),
            "fg_colors": _sample_text_color(img, quad),
        })

    page = {"width": img.shape[1], "height": img.shape[0], "regions": regions}
    from .mask import mask_from_page
    mask = mask_from_page(page, pad=0.10)

    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "regions.json").write_text(json.dumps(page, ensure_ascii=False, indent=2))
    cv2.imwrite(str(work_dir / "mask.png"), mask)
    return {"regions": len(regions), "mask_px": int((mask > 0).sum())}
