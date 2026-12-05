"""修補階段：lama_large。

對白底、純色底上的文字，LaMa 常留下淺色殘影（尤其細字）。
`--fill auto` 會先找「四周背景均勻」的框，直接用背景色填掉，
只把非平坦區域交給 LaMa；全部平坦時完全不載入模型。
"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np


def _ring_stats(rgb: np.ndarray, box: tuple[int, int, int, int],
                pad: int = 8, tol: float = 24.0):
    """取框外一圈，回傳 (中位色, 最大通道標準差, 落在 tol 內的比例)。"""
    h, w = rgb.shape[:2]
    x0, y0, x1, y1 = box
    bx0, by0 = max(0, x0 - pad), max(0, y0 - pad)
    bx1, by1 = min(w, x1 + pad), min(h, y1 + pad)
    outer = rgb[by0:by1, bx0:bx1]
    if outer.size == 0:
        return None
    sel = np.ones(outer.shape[:2], dtype=bool)
    ix0, iy0 = x0 - bx0, y0 - by0
    ix1, iy1 = x1 - bx0, y1 - by0
    sel[iy0:iy1, ix0:ix1] = False
    ring = outer[sel].reshape(-1, 3)
    if len(ring) < 30:
        return None
    med = np.median(ring, axis=0)
    std = float(np.max(ring.std(axis=0)))
    cov = float((np.abs(ring - med).max(axis=1) <= tol).mean())
    return med, std, cov


def _expand(pts: np.ndarray, pad: float) -> np.ndarray:
    c = pts.mean(axis=0)
    v = pts - c
    n = np.linalg.norm(v, axis=1, keepdims=True)
    n[n == 0] = 1.0
    return (pts + v / n * pad).astype(np.int32)


def apply_flat_fill(rgb: np.ndarray, page: dict, force: bool = False):
    """把背景均勻的區塊直接填背景色。

    回傳 (填好的圖, flat 遮罩, 填充區塊數)。
    """
    out = rgb.copy()
    h, w = rgb.shape[:2]
    flat = np.zeros((h, w), dtype=np.uint8)
    count = 0
    for r in page.get("regions", []):
        for line in r.get("lines") or []:
            pts = np.asarray(line, dtype=float)
            if len(pts) < 3:
                continue
            box = (int(pts[:, 0].min()), int(pts[:, 1].min()),
                   int(pts[:, 0].max()), int(pts[:, 1].max()))
            stats = _ring_stats(rgb, box)
            if stats is None:
                continue
            color, std, cov = stats
            if not force and (std > 8.0 or cov < 0.9):
                continue
            side = min(max(1, box[2] - box[0]), max(1, box[3] - box[1]))
            expanded = _expand(pts, max(3, int(side * 0.12)))
            rx0 = max(0, int(expanded[:, 0].min()))
            ry0 = max(0, int(expanded[:, 1].min()))
            rx1 = min(w, int(expanded[:, 0].max()) + 1)
            ry1 = min(h, int(expanded[:, 1].max()) + 1)
            if rx1 <= rx0 or ry1 <= ry0:
                continue
            local = np.zeros((ry1 - ry0, rx1 - rx0), dtype=np.uint8)
            cv2.fillPoly(local, [expanded - np.array([rx0, ry0])], 255)
            sel = local > 0
            out[ry0:ry1, rx0:rx1][sel] = color.astype(np.uint8)
            flat[ry0:ry1, rx0:rx1] |= local
            count += 1
    return out, flat, count


def _load_page(work_dir: Path):
    path = work_dir / "regions.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    return data if "regions" in data else next(iter(data.values()))


async def inpaint_page(image_path: Path, work_dir: Path, device: str = "cuda",
                       size: int = 2048, fill: str = "auto") -> dict:
    from mtl._vendor.config import Inpainter, InpainterConfig
    from mtl._vendor.inpainting.inpainting_lama_mpe import LamaLargeInpainter

    bgr = cv2.imread(str(image_path))
    if bgr is None:
        raise FileNotFoundError(image_path)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

    regions_path = work_dir / "regions.json"
    mask_path = work_dir / "mask.png"
    rebuilt = False
    if regions_path.exists():
        regions_mtime = regions_path.stat().st_mtime_ns
        if not mask_path.exists() or mask_path.stat().st_mtime_ns < regions_mtime:
            from .mask import rebuild_mask
            rebuild_mask(work_dir)
            rebuilt = True

    refined = work_dir / "mask_refined.png"
    if refined.exists():
        if regions_path.exists() and refined.stat().st_mtime_ns < regions_path.stat().st_mtime_ns:
            print(f"略過過期的 {refined.name}（regions.json 較新，改用重建的 mask.png）")
            refined = None
    else:
        refined = None
    mask_path = refined if refined is not None else mask_path
    if not mask_path.exists():
        raise FileNotFoundError(f"mask not found: {mask_path} (先跑 detect)")
    mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
    if mask is None:
        raise RuntimeError(f"cannot read mask: {mask_path}")
    if mask.shape[:2] != rgb.shape[:2]:
        mask = cv2.resize(mask, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_NEAREST)

    fill = fill if fill in ("auto", "always", "never") else "auto"
    page = _load_page(work_dir)
    fill_img = flat = None
    filled = 0
    if page is not None and fill != "never":
        fill_img, flat, filled = apply_flat_fill(rgb, page, force=(fill == "always"))

    rest = mask
    if flat is not None and flat.any():
        rest = cv2.bitwise_and(mask, cv2.bitwise_not(flat))

    out = rgb.copy()
    lama_px = int((rest > 0).sum())
    if lama_px:
        print_cfg = InpainterConfig(inpainter=Inpainter.lama_large, inpainting_size=size)
        model = LamaLargeInpainter()
        await model.load(device)
        lama_out = await model.inpaint(rgb, rest, print_cfg, inpainting_size=size, verbose=False)
        await model.unload()
        out[rest > 0] = lama_out[rest > 0]
    if fill_img is not None and flat is not None and flat.any():
        out[flat > 0] = fill_img[flat > 0]

    stale = work_dir / "mask_stale.flag"
    if stale.exists():
        stale.unlink()

    out_bgr = cv2.cvtColor(out, cv2.COLOR_RGB2BGR)
    dst = work_dir / "inpainted.png"
    cv2.imwrite(str(dst), out_bgr)
    return {"out": str(dst), "shape": list(out.shape),
            "mask": mask_path.name, "mask_rebuilt": rebuilt,
            "filled": filled, "lama_px": lama_px}
