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


def test_mask_box_expands_to_balloon():
    import numpy as np
    from mtl.renderer.api import mask_box

    mask = np.zeros((300, 200), dtype=np.uint8)
    mask[50:250, 40:160] = 255
    box = (90, 100, 110, 140)
    out = mask_box(mask, box)
    assert out[0] < box[0] and out[1] < box[1]
    assert out[2] > box[2] and out[3] > box[3]
    # 內縮後不應超出氣泡本身
    assert out[0] >= 40 and out[2] <= 160


def test_mask_box_falls_back_without_mask():
    import numpy as np
    from mtl.renderer.api import mask_box

    mask = np.zeros((100, 100), dtype=np.uint8)
    box = (10, 10, 40, 40)
    assert mask_box(mask, box) == box


def test_trim_white_pulls_inside_border():
    import numpy as np
    from mtl.renderer.api import trim_white

    gray = np.full((100, 100), 255, dtype=np.uint8)
    gray[20, 10:90] = 0
    gray[70, 10:90] = 0
    gray[20:70, 10] = 0
    gray[20:70, 89] = 0
    out = trim_white(gray, (12, 22, 88, 68))
    assert out[0] >= 11 and out[2] <= 89


def test_masked_layout_stays_inside_mask():
    import numpy as np
    from mtl.renderer.layout import Region, fit_size_masked, plan_masked

    mask = np.zeros((200, 120), dtype=np.uint8)
    mask[20:180, 30:90] = 255  # 直條氣泡
    r = Region(box=(30, 20, 90, 180), text="測試文字內容共八個字", direction="v")
    size, placements, ok = fit_size_masked(mask, r, max_size=40)
    assert ok, f"not placed at size {size}"
    for gx, gy, ch in placements:
        assert mask[gy, gx] > 0


def test_masked_layout_clips_outside_mask():
    import numpy as np
    from mtl.renderer.layout import Region, plan_masked

    mask = np.zeros((200, 120), dtype=np.uint8)
    mask[20:180, 30:90] = 255
    r = Region(box=(30, 20, 90, 180), text="一二三四五六七八九十", direction="v")
    placements, _ = plan_masked(mask, r, 20)
    assert placements
    assert all(mask[y, x] > 0 for x, y, _ in placements)


def test_split_keeps_latin_words():
    from mtl.renderer.layout import _split

    assert _split(["hello world"], per=7, direction="h") == ["hello", "world"]
    lines = _split(["Qwen4 的五種尺寸"], per=5, direction="h")
    assert lines[0] == "Qwen4"
    assert "".join(lines).replace(" ", "") == "Qwen4的五種尺寸"


def test_fit_size_leaves_long_word_intact():
    from mtl.renderer.layout import Region, fits

    r = Region(box=(0, 0, 140, 60), text="extraordinary", direction="h")
    # 140px 寬、字級 20 時每行只能放 7 字，單字放不下
    assert not fits(r, 20)
    # 縮到單字放得下
    assert fits(r, 10)


def test_render_report_has_ids(tmp_path):
    base, js = _page(tmp_path, "測試翻譯內容")
    res = render_page(base, js, tmp_path / "out.png")
    assert res["detail"][0]["id"] == 1
    assert "overflow" in res["detail"][0]


def test_closing_punctuation_not_alone_on_line():
    from mtl.renderer.layout import _wrap

    assert _wrap("這是測試。", 4) == ["這是測試。"]


def test_ascii_line_uses_narrower_char_width():
    from mtl.renderer.layout import Region, fits

    # 205px 寬、字級 20：舊的字寬模型只放得下 10 字，會把 tk/s 拆開
    r = Region(box=(0, 0, 205, 40), text="M5 Max tk/s", direction="h")
    assert fits(r, 20)

    r2 = Region(box=(0, 0, 74, 40), text="85.2", direction="h")
    assert fits(r2, 24)
