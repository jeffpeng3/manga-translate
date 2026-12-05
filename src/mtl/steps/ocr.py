"""OCR 階段：hayai_ocr（漫畫特化）。

讀 work/<ep>/<page>/regions.json，補上 text / prob / direction。
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np


async def ocr_page(image_path: Path, work_dir: Path, device: str = "cuda") -> dict:
    from mtl._vendor.config import Ocr, OcrConfig
    from mtl._vendor.ocr.model_hayai import ModelHayaiOCR
    from mtl._vendor.utils import Quadrilateral

    data = json.loads((work_dir / "regions.json").read_text())
    quads = []
    for r in data["regions"]:
        pts = np.asarray(r["lines"][0], dtype=np.int32)
        q = Quadrilateral(pts, "", float(r.get("prob") or 1.0))
        q.direction = r.get("direction") or "v"
        quads.append(q)

    bgr = cv2.imread(str(image_path))
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

    ocr = ModelHayaiOCR()
    await ocr.load(device)
    config = OcrConfig(ocr=Ocr.hayai_ocr)
    out = await ocr.recognize(rgb, quads, config, verbose=False)

    # recognize() 會原地改寫傳入的 quads，但回傳清單的順序不同，所以讀原本那串
    for r, q in zip(data["regions"], quads):
        text = getattr(q, "text", "") or ""
        r["text"] = text
        r["prob"] = float(getattr(q, "prob", 1.0) or 1.0)
        fg = getattr(q, "fg_colors", None)
        bg = getattr(q, "bg_colors", None)
        if fg is not None:
            r["fg_colors"] = [int(v) for v in fg]
        if bg is not None:
            r["bg_colors"] = [int(v) for v in bg]
        if getattr(q, "direction", None):
            r["direction"] = q.direction

    filled = sum(1 for r in data["regions"] if (r.get("text") or "").strip())
    (work_dir / "regions.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))

    await ocr.unload()
    return {"regions": len(out), "filled": filled}
