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
