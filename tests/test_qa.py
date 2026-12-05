import json
from pathlib import Path

from mtl.qa import check_text, scan_root


def test_foreign_script_flagged():
    assert "foreign_script" in check_text("これは", "นี่คือ")


def test_untranslated_flagged():
    assert "untranslated" in check_text("これはテストです", "これはテストです")


def test_clean_text_passes():
    assert check_text("これはテストです", "這是測試") == []


def test_scan_root(tmp_path: Path):
    d = tmp_path / "ep01" / "manga_translator_work" / "json"
    d.mkdir(parents=True)
    (d / "001_translations.json").write_text(json.dumps({
        "img": {"regions": [
            {"text": "これはテスト", "translation": "這是測試"},
            {"text": "これは", "translation": "นี่คือ"},
        ]}
    }), encoding="utf-8")
    rep = scan_root(tmp_path)
    assert rep["pages"] == 1
    assert len(rep["issues"]) == 1
    assert rep["issues"][0]["id"] == 2


def test_scan_root_includes_single_image_work(tmp_path: Path):
    root = tmp_path
    d = root / "work" / "_" / "chart"
    d.mkdir(parents=True)
    (d / "regions.json").write_text(json.dumps({
        "width": 10, "height": 10,
        "regions": [{"text": "これは", "translation": "นี่คือ"}],
    }, ensure_ascii=False), encoding="utf-8")
    rep = scan_root(root / "original")
    assert rep["pages"] == 1
    assert len(rep["issues"]) == 1
    assert rep["issues"][0]["file"] == "work/_/chart/regions.json"


def test_scan_work_only_checks_given_page(tmp_path: Path):
    from mtl.qa import scan_work

    for name, zh in (("a", "นี่คือ"), ("b", "นี่คือ")):
        d = tmp_path / "work" / "_" / name
        d.mkdir(parents=True)
        (d / "regions.json").write_text(json.dumps({
            "regions": [{"text": "これは", "translation": zh}],
        }, ensure_ascii=False), encoding="utf-8")
    rep = scan_work(tmp_path / "original", [tmp_path / "work" / "_" / "a"])
    assert rep["pages"] == 1
    assert len(rep["issues"]) == 1
