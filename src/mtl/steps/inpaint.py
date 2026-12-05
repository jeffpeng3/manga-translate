"""修補階段：lama_large。"""
from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np


async def inpaint_page(image_path: Path, work_dir: Path, device: str = "cuda",
                       size: int = 2048) -> dict:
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

    print_cfg = InpainterConfig(inpainter=Inpainter.lama_large, inpainting_size=size)
    model = LamaLargeInpainter()
    await model.load(device)
    out = await model.inpaint(rgb, mask, print_cfg, inpainting_size=size, verbose=False)
    await model.unload()

    out_bgr = cv2.cvtColor(out, cv2.COLOR_RGB2BGR)
    dst = work_dir / "inpainted.png"
    cv2.imwrite(str(dst), out_bgr)
    return {"out": str(dst), "shape": list(out.shape),
            "mask": mask_path.name, "mask_rebuilt": rebuilt}
