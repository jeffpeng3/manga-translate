import json
from pathlib import Path

from mtl.cli import main


def _make_page(tmp_path: Path):
    d = tmp_path / "work" / "ep01" / "001"
    d.mkdir(parents=True)
    (d / "regions.json").write_text(
        '{"width":10,"height":10,"regions":[{"lines":[[[0,0],[1,0],[1,1],[0,1]]],'
        '"text":"テスト","translation":"測試"}]}', encoding="utf-8")
    return d


def test_text_and_set_text(tmp_path, capsys):
    d = _make_page(tmp_path)
    assert main(["--root", str(tmp_path), "manga", "text", "--ep", "ep01", "--page", "001"]) == 0
    out = capsys.readouterr().out
    assert "測試" in out

    assert main(["--root", str(tmp_path), "manga", "set-text", "--ep", "ep01", "--page", "001", "--id", "1", "新譯文"]) == 0
    import json
    data = json.loads((d / "regions.json").read_text())
    assert data["regions"][0]["translation"] == "新譯文"


def test_set_text_bad_id(tmp_path):
    _make_page(tmp_path)
    assert main(["--root", str(tmp_path), "manga", "set-text", "--ep", "ep01", "--page", "001", "--id", "9", "x"]) == 2


def test_import_old_translations(tmp_path):
    import json
    work = tmp_path / "work" / "ep01" / "001"
    work.mkdir(parents=True)
    (work / "regions.json").write_text(json.dumps({
        "width": 100, "height": 100,
        "regions": [{"lines": [[[10, 10], [40, 10], [40, 40], [10, 40]]], "text": "", "translation": ""}]
    }, ensure_ascii=False), encoding="utf-8")
    old = tmp_path / "original" / "ep01" / "manga_translator_work" / "json"
    old.mkdir(parents=True)
    (old / "001_translations.json").write_text(json.dumps({
        "img": {"regions": [{"lines": [[[10, 10], [40, 10], [40, 40], [10, 40]]],
                             "text": "テスト", "translation": "測試"}]}
    }, ensure_ascii=False), encoding="utf-8")

    assert main(["--root", str(tmp_path), "import", "--ep", "ep01", "--page", "001"]) == 0
    data = json.loads((work / "regions.json").read_text())
    assert data["regions"][0]["translation"] == "測試"


def test_single_image_text_and_set(tmp_path, capsys):
    img = tmp_path / "page.png"
    img.write_bytes(b"")
    work = tmp_path / "work" / "_" / "page"
    work.mkdir(parents=True)
    (work / "regions.json").write_text(json.dumps({
        "width": 10, "height": 10,
        "regions": [{"lines": [[[0, 0], [1, 0], [1, 1], [0, 1]]], "text": "テスト", "translation": "測試"}]
    }, ensure_ascii=False), encoding="utf-8")

    assert main(["--root", str(tmp_path), "manga", "text", "--image", str(img)]) == 0
    assert "測試" in capsys.readouterr().out
    assert main(["--root", str(tmp_path), "manga", "set-text", "--image", str(img), "--id", "1", "換掉"]) == 0
    data = json.loads((work / "regions.json").read_text())
    assert data["regions"][0]["translation"] == "換掉"


def test_iter_targets_modes(tmp_path):
    from mtl.cli import _iter_targets
    import argparse

    (tmp_path / "original" / "ep01").mkdir(parents=True)
    (tmp_path / "original" / "ep02").mkdir(parents=True)
    for ep in ("ep01", "ep02"):
        (tmp_path / "original" / ep / "001.png").write_bytes(b"")
        (tmp_path / "original" / ep / "002.png").write_bytes(b"")
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "a.png").write_bytes(b"")
    (inbox / "b.jpg").write_bytes(b"")

    ns = lambda **kw: argparse.Namespace(**kw)
    assert len(_iter_targets(tmp_path, ns(image=str(inbox / "a.png")))) == 1
    assert len(_iter_targets(tmp_path, ns(dir=str(inbox)))) == 2
    assert len(_iter_targets(tmp_path, ns(ep="ep01", page=None))) == 2
    assert len(_iter_targets(tmp_path, ns(all=True, page=None))) == 4


def test_box_to_quad():
    from mtl.steps.generic import _box_to_quad
    q = _box_to_quad([[10, 20], [50, 18], [52, 40], [12, 42]])
    assert q == [[10, 18], [52, 18], [52, 42], [10, 42]]


def test_detect_lang():
    from mtl.steps.translate import _detect_lang
    assert _detect_lang(["This is an English sentence about models."]) == "en"
    assert _detect_lang(["これは日本語の文章です。"]) == "ja"


def test_run_help_mentions_paths(capsys):
    try:
        main(["manga", "run", "--help"])
    except SystemExit:
        pass
    out = capsys.readouterr().out
    assert "translated/ep03" in out and "<root>/work/" in out


def _render_fixture(tmp_path):
    import json
    from PIL import Image
    work = tmp_path / "work" / "_" / "page"
    work.mkdir(parents=True)
    Image.new("RGB", (200, 300), "white").save(work / "inpainted.png")
    (work / "regions.json").write_text(json.dumps({
        "width": 200, "height": 300,
        "regions": [{"lines": [[[20, 20], [180, 20], [180, 280], [20, 280]]],
                     "text": "x", "translation": "測試", "direction": "v", "font_size": 12}]
    }, ensure_ascii=False), encoding="utf-8")
    (tmp_path / "page.png").write_bytes(b"")
    return work


def test_render_with_image(tmp_path):
    work = _render_fixture(tmp_path)
    assert main(["--root", str(tmp_path), "manga", "render", "--image", str(tmp_path / "page.png")]) == 0
    assert (tmp_path / "translated" / "page.png").exists()


def test_render_with_json_only(tmp_path):
    work = _render_fixture(tmp_path)
    out = tmp_path / "explicit.png"
    assert main(["manga", "render", "--json", str(work / "regions.json"), "--out", str(out)]) == 0
    assert out.exists()


def test_render_json_defaults_to_rendered(tmp_path):
    work = _render_fixture(tmp_path)
    assert main(["manga", "render", "--json", str(work / "regions.json")]) == 0
    assert (work / "rendered.png").exists()


def test_set_text_batch_set(tmp_path):
    d = _make_page(tmp_path)
    (d / "regions.json").write_text(json.dumps({
        "width": 10, "height": 10,
        "regions": [
            {"lines": [[[0, 0], [1, 0], [1, 1], [0, 1]]], "text": "a", "translation": ""},
            {"lines": [[[0, 0], [1, 0], [1, 1], [0, 1]]], "text": "b", "translation": ""},
            {"lines": [[[0, 0], [1, 0], [1, 1], [0, 1]]], "text": "c", "translation": ""},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    assert main(["--root", str(tmp_path), "manga", "set-text", "--ep", "ep01", "--page", "001",
                 "--set", "1=一", "--set", "3=三"]) == 0
    data = json.loads((d / "regions.json").read_text())
    assert [r["translation"] for r in data["regions"]] == ["一", "", "三"]


def test_set_text_patch_file(tmp_path):
    d = _make_page(tmp_path)
    patch = tmp_path / "edits.json"
    patch.write_text(json.dumps({"1": "改過"}), encoding="utf-8")
    assert main(["--root", str(tmp_path), "manga", "set-text", "--ep", "ep01", "--page", "001",
                 "--patch", str(patch)]) == 0
    data = json.loads((d / "regions.json").read_text())
    assert data["regions"][0]["translation"] == "改過"


def test_render_report_prints_shrunk_region(tmp_path, capsys):
    work = _render_fixture(tmp_path)
    assert main(["--root", str(tmp_path), "manga", "render", "--image", str(tmp_path / "page.png"),
                 "--report", "--min-size", "200"]) == 0
    out = capsys.readouterr().out
    assert "report:" in out and "id=1" in out


def test_mask_command(tmp_path):
    d = _make_page(tmp_path)
    assert main(["--root", str(tmp_path), "manga", "mask", "--ep", "ep01", "--page", "001"]) == 0
    assert (d / "mask.png").exists()


def test_version_flag(capsys):
    try:
        main(["--version"])
    except SystemExit as exc:
        assert exc.code == 0
    assert "mtl 0.1" in capsys.readouterr().out


def test_region_list_add_box_delete(tmp_path, capsys):
    d = _make_page(tmp_path)
    base = ["--root", str(tmp_path), "generic", "region"]
    assert main(base + ["list", "--ep", "ep01", "--page", "001"]) == 0
    assert "測試" in capsys.readouterr().out

    assert main(base + ["add", "--ep", "ep01", "--page", "001",
                        "--box", "2,2,8,8", "--text", "new", "--translation", "新"]) == 0
    data = json.loads((d / "regions.json").read_text())
    assert len(data["regions"]) == 2
    assert data["regions"][1]["translation"] == "新"
    # 預設外擴 6px，蓋掉字緣
    assert data["regions"][1]["lines"][0] == [[0, 0], [14, 0], [14, 14], [0, 14]]

    assert main(base + ["box", "--ep", "ep01", "--page", "001",
                        "--id", "2", "--box", "5,5,9,9", "--pad", "0"]) == 0
    assert (d / "mask_stale.flag").exists()
    data = json.loads((d / "regions.json").read_text())
    assert data["regions"][1]["lines"][0] == [[5, 5], [9, 5], [9, 9], [5, 9]]

    assert main(base + ["delete", "--ep", "ep01", "--page", "001", "--id", "1"]) == 0
    data = json.loads((d / "regions.json").read_text())
    assert len(data["regions"]) == 1
    assert data["regions"][0]["translation"] == "新"


def test_render_warns_when_mask_stale(tmp_path, capsys):
    work = _render_fixture(tmp_path)
    (work / "mask_stale.flag").write_text("1")
    assert main(["--root", str(tmp_path), "manga", "render",
                 "--image", str(tmp_path / "page.png")]) == 0
    assert "先跑 inpaint" in capsys.readouterr().err

    (work / "mask_stale.flag").unlink()
    assert main(["--root", str(tmp_path), "manga", "render",
                 "--image", str(tmp_path / "page.png")]) == 0
    assert "先跑 inpaint" not in capsys.readouterr().err
