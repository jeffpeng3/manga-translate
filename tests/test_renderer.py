from pathlib import Path

import numpy as np
from PIL import Image

from mtl.renderer.api import render_page
from mtl.renderer.layout import Region, fit_size


def _page(tmp_path: Path, text: str, direction: str = "v", box=(20, 20, 180, 280)):
    img = Image.new("RGB", (200, 300), "white")
    base = tmp_path / "base.png"
    img.save(base)
    js = tmp_path / "regions.json"
    x0, y0, x1, y1 = box
    js.write_text(
        '{"width":200,"height":300,"regions":[{"lines":[[[%d,%d],[%d,%d],[%d,%d],[%d,%d]]],'
        '"text":"x","translation":%s,"direction":%s,"font_size":12}]}'
        % (x0, y0, x1, y0, x1, y1, x0, y1, __import__("json").dumps(text), __import__("json").dumps(direction))
    )
    return base, js


def _dark_ratio(p: Path, box):
    a = np.array(Image.open(p).convert("L"))
    x0, y0, x1, y1 = box
    crop = a[y0:y1, x0:x1]
    return float((crop < 128).mean())


def test_fit_size_respects_box():
    r = Region(box=(0, 0, 60, 60), text="一二三四五六七八九十一二三四五", direction="v")
    size = fit_size(r)
    assert 6 <= size <= 60


def test_render_vertical(tmp_path):
    base, js = _page(tmp_path, "測試翻譯內容")
    out = tmp_path / "out.png"
    res = render_page(base, js, out)
    assert res["regions"] == 1
    assert out.exists()
    assert _dark_ratio(out, (20, 20, 180, 280)) > 0.01


def test_render_horizontal(tmp_path):
    base, js = _page(tmp_path, "橫排測試文字內容", direction="h")
    out = tmp_path / "out2.png"
    res = render_page(base, js, out)
    assert res["regions"] == 1
    assert _dark_ratio(out, (20, 20, 180, 280)) > 0.01


def test_br_forced_split(tmp_path):
    base, js = _page(tmp_path, "第一欄[BR]第二欄")
    out = tmp_path / "out3.png"
    render_page(base, js, out)
    assert out.exists()
