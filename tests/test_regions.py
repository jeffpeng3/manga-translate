import json

from mtl.steps import regions as R


def _page():
    return {"width": 100, "height": 100, "regions": [
        {"lines": [[[10, 10], [40, 10], [40, 30], [10, 30]]],
         "text": "a", "translation": "甲", "direction": "h"},
    ]}


def test_rows_reports_bbox_and_id():
    rows = R.rows(_page())
    assert rows[0]["id"] == 1
    assert rows[0]["box"] == [10, 10, 40, 30]
    assert rows[0]["translation"] == "甲"


def test_add_appends_and_returns_id():
    page = _page()
    rid = R.add(page, (50, 50, 80, 70), text="b", translation="乙", direction="v")
    assert rid == 2
    assert page["regions"][1]["translation"] == "乙"
    assert page["regions"][1]["direction"] == "v"


def test_set_box_updates_quad_and_size():
    page = _page()
    R.set_box(page, 1, (0, 0, 100, 40))
    quad = page["regions"][0]["lines"][0]
    assert quad == [[0, 0], [100, 0], [100, 40], [0, 40]]
    assert page["regions"][0]["font_size"] == 24


def test_delete_removes_region():
    page = _page()
    removed = R.delete(page, 1)
    assert removed["text"] == "a"
    assert page["regions"] == []


def test_load_and_save_roundtrip(tmp_path):
    d = tmp_path / "work"
    d.mkdir()
    (d / "regions.json").write_text(json.dumps(_page(), ensure_ascii=False), encoding="utf-8")
    path, data, page = R.load_page(d)
    R.add(page, (1, 1, 5, 5), translation="丙")
    R.save_page(path, data)
    again = json.loads(path.read_text())
    assert len(again["regions"]) == 2
