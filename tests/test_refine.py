import numpy as np
import pytest

pytest.importorskip("pydensecrf")

from mtl.steps.refine import refine_mask  # noqa: E402


def test_refine_produces_binary_mask():
    rng = np.random.default_rng(0)
    img = rng.integers(0, 255, (64, 64, 3), dtype=np.uint8)
    mask = np.zeros((64, 64), dtype=np.uint8)
    mask[20:40, 20:40] = 255

    out = refine_mask(img, mask, iters=2)
    assert out.shape == mask.shape
    assert set(np.unique(out)).issubset({0, 255})
    # 大區塊不應該整塊消失
    assert (out > 0).sum() > 100


def test_refine_needs_crf(monkeypatch):
    import mtl.steps.refine as mod

    def boom():
        raise RuntimeError("no crf")

    monkeypatch.setattr(mod, "_require_crf", boom)
    with pytest.raises(RuntimeError):
        refine_mask(np.zeros((8, 8, 3), np.uint8), np.zeros((8, 8), np.uint8))
