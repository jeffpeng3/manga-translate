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
    assert main(["--root", str(tmp_path), "text", "--ep", "ep01", "--page", "001"]) == 0
    out = capsys.readouterr().out
    assert "測試" in out

    assert main(["--root", str(tmp_path), "set-text", "--ep", "ep01", "--page", "001", "--id", "1", "新譯文"]) == 0
    import json
    data = json.loads((d / "regions.json").read_text())
    assert data["regions"][0]["translation"] == "新譯文"


def test_set_text_bad_id(tmp_path):
    _make_page(tmp_path)
    assert main(["--root", str(tmp_path), "set-text", "--ep", "ep01", "--page", "001", "--id", "9", "x"]) == 2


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

    assert main(["--root", str(tmp_path), "text", "--image", str(img)]) == 0
    assert "測試" in capsys.readouterr().out
    assert main(["--root", str(tmp_path), "set-text", "--image", str(img), "--id", "1", "換掉"]) == 0
    data = json.loads((work / "regions.json").read_text())
    assert data["regions"][0]["translation"] == "換掉"
