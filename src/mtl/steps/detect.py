"""偵測階段：koharu_layout_highres。

輸出：
    work/<ep>/<page>/regions.json   文字框、方向、估計字級
    work/<ep>/<page>/mask.png       文字抹除遮罩
    work/<ep>/<page>/bubble.png     氣泡遮罩（給排版用）
"""
from __future__ import annotations

import asyncio
import json
from pathlib import Path

import cv2
import numpy as np


def _quad_to_region(q) -> dict:
    pts = np.asarray(q.pts, dtype=float).round().astype(int).tolist()
    return {
        "lines": [pts],
        "text": getattr(q, "text", "") or "",
        "direction": getattr(q, "direction", "v") or "v",
        "font_size": float(getattr(q, "font_size", 0) or 0),
        "prob": float(getattr(q, "prob", 1.0) or 1.0),
        "label": getattr(q, "det_label", "text"),
    }


async def detect_page(image_path: Path, out_dir: Path, device: str = "cuda",
                      detect_size: int = 2048, text_threshold: float = 0.5,
                      box_threshold: float = 0.5, unclip_ratio: float = 2.5) -> dict:
    from mtl._vendor.detection.koharu_layout_highres import KoharuLayoutHighresDetector

    det = KoharuLayoutHighresDetector()
    await det.load(device)
    # 這些旗標由 dispatch 層在 detect 前設定，load() 會重置，所以要在 load 之後設
    det._pending_want_bubble_mask = True
    det._pending_want_panels = True
    det._pending_sfx_filter = False

    bgr = cv2.imread(str(image_path))
    if bgr is None:
        raise FileNotFoundError(image_path)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

    textlines, mask, _ = await det.detect(
        rgb, detect_size, text_threshold, box_threshold, unclip_ratio,
        verbose=False, min_box_area_ratio=0.0009,
    )
    bubble = det.take_last_bubble_mask()

    out_dir.mkdir(parents=True, exist_ok=True)
    regions = [_quad_to_region(q) for q in textlines]
    (out_dir / "regions.json").write_text(
        json.dumps({"width": rgb.shape[1], "height": rgb.shape[0], "regions": regions},
                   ensure_ascii=False, indent=2)
    )
    if mask is not None and getattr(mask, "size", 0):
        cv2.imwrite(str(out_dir / "mask.png"), mask)
    if isinstance(bubble, np.ndarray) and bubble.size:
        cv2.imwrite(str(out_dir / "bubble.png"), bubble)

    await det.unload()
    return {"regions": len(regions), "mask": mask is not None, "bubble": isinstance(bubble, np.ndarray)}
