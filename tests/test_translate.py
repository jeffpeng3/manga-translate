import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from mtl.steps.translate import translate_page


def _serve(handler_logic):
    class Handler(BaseHTTPRequestHandler):
        calls = 0

        def do_POST(self):  # noqa: N802
            Handler.calls += 1
            length = int(self.headers.get("content-length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
            user = body["messages"][-1]["content"]
            items = json.loads(user[user.find("["): user.rfind("]") + 1])
            content = handler_logic(items, Handler.calls)
            payload = json.dumps({
                "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                             "finish_reason": "stop"}]
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):  # 靜音
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, Handler


def _make_work(tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    (work / "regions.json").write_text(json.dumps({
        "width": 100, "height": 100,
        "regions": [
            {"lines": [[[0, 0], [10, 0], [10, 10], [0, 10]]], "text": "テスト", "translation": ""},
            {"lines": [[[0, 10], [10, 10], [10, 20], [0, 20]]], "text": "二つ目", "translation": ""},
        ],
    }, ensure_ascii=False), encoding="utf-8")
    return work


def test_translate_writes_translations(tmp_path):
    def logic(items, call):
        return json.dumps([{"id": i["id"], "translation": f"譯{i['id']}"} for i in items], ensure_ascii=False)

    srv, handler = _serve(logic)
    try:
        work = _make_work(tmp_path)
        res = asyncio.run(translate_page(work, base=f"http://127.0.0.1:{srv.server_port}/v1"))
        assert res["translated"] == 2
        data = json.loads((work / "regions.json").read_text())
        assert [r["translation"] for r in data["regions"]] == ["譯1", "譯2"]
    finally:
        srv.shutdown()


def test_translate_retries_bad_format(tmp_path):
    def logic(items, call):
        if call == 1:
            return "不是 JSON"
        return json.dumps([{"id": i["id"], "translation": "好"} for i in items], ensure_ascii=False)

    srv, handler = _serve(logic)
    try:
        work = _make_work(tmp_path)
        res = asyncio.run(translate_page(work, base=f"http://127.0.0.1:{srv.server_port}/v1"))
        assert res["attempts"] == 2
        data = json.loads((work / "regions.json").read_text())
        assert all(r["translation"] == "好" for r in data["regions"])
    finally:
        srv.shutdown()


def test_translate_missing_ids_fails(tmp_path):
    def logic(items, call):
        return json.dumps([{"id": items[0]["id"], "translation": "只有一個"}], ensure_ascii=False)

    srv, _ = _serve(logic)
    try:
        work = _make_work(tmp_path)
        with pytest.raises(RuntimeError):
            asyncio.run(translate_page(work, base=f"http://127.0.0.1:{srv.server_port}/v1", attempts=2))
    finally:
        srv.shutdown()
