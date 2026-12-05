import numpy as np

from mtl.steps.inpaint import apply_flat_fill, _ring_stats


def _page(box):
    x0, y0, x1, y1 = box
    return {"width": 100, "height": 100, "regions": [
        {"lines": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]},
    ]}


def test_ring_is_uniform_on_white():
    rgb = np.full((100, 100, 3), 255, dtype=np.uint8)
    stats = _ring_stats(rgb, (10, 10, 90, 30))
    assert stats is not None
    _color, std, cov = stats
    assert std == 0 and cov == 1.0


def test_flat_fill_removes_text_on_white():
    rgb = np.full((100, 100, 3), 255, dtype=np.uint8)
    rgb[12:28, 12:88] = (20, 20, 20)
    out, flat, count = apply_flat_fill(rgb, _page((10, 10, 90, 30)))
    assert count == 1
    assert flat.sum() > 0
    assert (out[12:28, 12:88] == 255).all()


def test_flat_fill_skips_noisy_background():
    rng = np.random.default_rng(0)
    rgb = rng.integers(0, 255, (100, 100, 3), dtype=np.uint8)
    out, flat, count = apply_flat_fill(rgb, _page((10, 10, 90, 30)))
    assert count == 0
    assert flat.sum() == 0
    assert (out == rgb).all()
