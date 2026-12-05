import pytest

pytest.importorskip("rapidocr_onnxruntime")

from PIL import Image, ImageDraw, ImageFont  # noqa: E402

from mtl.steps.generic import detect_and_ocr  # noqa: E402


def test_generic_detect_and_ocr(tmp_path):
    img = Image.new("RGB", (480, 140), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("/home/jeff/manga-translate/fonts/Arial-Unicode-Regular.ttf", 48)
    except Exception:
        pytest.skip("font not available")
    d.text((20, 40), "Hello World 2024", font=font, fill="black")
    src = tmp_path / "sample.png"
    img.save(src)

    work = tmp_path / "work"
    res = detect_and_ocr(src, work)
    assert res["regions"] >= 1
    assert (work / "mask.png").exists()
    import json
    data = json.loads((work / "regions.json").read_text())
    joined = " ".join(r["text"] for r in data["regions"])
    assert "Hello" in joined or "World" in joined


def test_sample_text_color_red():
    import numpy as np
    from mtl.steps.generic import _sample_text_color

    img = np.full((60, 200, 3), 255, dtype=np.uint8)
    img[20:40, 20:180] = (200, 10, 10)  # 紅字
    color = _sample_text_color(img, [[20, 20], [180, 20], [180, 40], [20, 40]])
    assert color[0] > 120 and color[1] < 80 and color[2] < 80
