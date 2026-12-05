import json

import numpy as np

from mtl.steps.mask import mask_from_page, rebuild_mask


def test_mask_from_page_covers_regions():
    page = {"width": 100, "height": 100, "regions": [
        {"lines": [[[10, 10], [40, 10], [40, 30], [10, 30]]]},
        {"lines": [[[60, 60], [90, 60], [90, 80], [60, 80]]]},
    ]}
    mask = mask_from_page(page, pad=0.0)
    assert mask.shape == (100, 100)
    assert mask[20, 20] == 255
    assert mask[70, 70] == 255
    assert mask[50, 50] == 0


def test_rebuild_mask_writes_png(tmp_path):
    d = tmp_path / "work" / "_" / "page"
    d.mkdir(parents=True)
    (d / "regions.json").write_text(json.dumps({
        "width": 80, "height": 60,
        "regions": [{"lines": [[[10, 10], [50, 10], [50, 40], [10, 40]]]}],
    }), encoding="utf-8")
    res = rebuild_mask(d)
    assert res["regions"] == 1
    assert res["mask_px"] > 0
    assert (d / "mask.png").exists()
    import cv2
    m = cv2.imread(str(d / "mask.png"), cv2.IMREAD_GRAYSCALE)
    assert m[25, 30] == 255
