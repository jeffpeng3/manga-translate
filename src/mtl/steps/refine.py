"""遮罩精煉：用 DenseCRF 讓文字遮罩貼合字形邊緣。

需要 `crf-reborn`（提供 pydensecrf 模組）。沒安裝時明確報錯。
輸出 mask_refined.png，inpaint 會優先使用它。
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np


def _require_crf():
    try:
        import pydensecrf.densecrf as dcrf  # noqa: F401
        from pydensecrf.utils import unary_from_softmax  # noqa: F401
    except ImportError as exc:  # pragma: no cover - 取決於環境
        raise RuntimeError(
            "pydensecrf not installed; install the crf extra: "
            "uv tool install --python 3.12 'mtl-manga[gpu,crf]'"
        ) from exc
    return dcrf, unary_from_softmax


def refine_mask(image_rgb: np.ndarray, mask: np.ndarray, iters: int = 5,
                sxy: int = 3, srgb: int = 13) -> np.ndarray:
    """把粗略的文字遮罩用 DenseCRF 收斂到字形邊緣，回傳 0/255 uint8。"""
    dcrf, unary_from_softmax = _require_crf()

    h, w = mask.shape[:2]
    soft = np.stack([255 - mask, mask], axis=0).astype(np.float32) / 255.0
    soft += 1e-6
    soft /= soft.sum(axis=0, keepdims=True)
    unary = np.ascontiguousarray(unary_from_softmax(soft))

    d = dcrf.DenseCRF2D(w, h, 2)
    d.setUnaryEnergy(unary)
    d.addPairwiseGaussian(sxy=sxy, compat=3, kernel=dcrf.DIAG_KERNEL,
                          normalization=dcrf.NORMALIZE_SYMMETRIC)
    d.addPairwiseBilateral(sxy=10, srgb=srgb, rgbim=np.ascontiguousarray(image_rgb),
                           compat=10, kernel=dcrf.DIAG_KERNEL,
                           normalization=dcrf.NORMALIZE_SYMMETRIC)
    q = d.inference(iters)
    prob = np.array(q, dtype=np.float32).reshape(2, h, w)[1]
    return ((prob > 0.5).astype(np.uint8)) * 255


def refine_page(image_path: Path, work_dir: Path, iters: int = 5) -> dict:
    bgr = cv2.imread(str(image_path))
    if bgr is None:
        raise FileNotFoundError(image_path)
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)

    mask_path = work_dir / "mask.png"
    if not mask_path.exists():
        raise FileNotFoundError(f"mask not found: {mask_path}（先跑 detect）")
    mask = cv2.imread(str(mask_path), cv2.IMREAD_GRAYSCALE)
    if mask is None:
        raise RuntimeError(f"cannot read mask: {mask_path}")
    if mask.shape[:2] != rgb.shape[:2]:
        mask = cv2.resize(mask, (rgb.shape[1], rgb.shape[0]), interpolation=cv2.INTER_NEAREST)

    refined = refine_mask(rgb, mask, iters=iters)
    out = work_dir / "mask_refined.png"
    cv2.imwrite(str(out), refined)
    return {
        "out": str(out),
        "before": int((mask > 0).sum()),
        "after": int((refined > 0).sum()),
    }
