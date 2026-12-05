"""翻譯階段：OpenAI 相容端點（本機 vLLM 或任何相容服務）。

讀 regions.json 的 text，寫回 translation。術語表可從 reference/glossary.yaml 注入。
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import httpx

DEFAULT_BASE = "http://127.0.0.1:8888/v1"
DEFAULT_MODEL = "model"
DEFAULT_KEY = "sk-local"

SYSTEM_JA = """你是日文漫畫翻譯。把每一條日文翻成自然的繁體中文（台灣用語）。
規則：
1. 人名、地名保留日文原文，不要翻譯或音譯。
2. 數字、貨幣、百分比照原樣。
3. 不要保留日文假名（人名除外）。
4. 只輸出 JSON 陣列，每項格式 {"id": 編號, "translation": "譯文"}，不要任何解釋。"""

SYSTEM_EN = """你是翻譯。把每一條英文翻成自然的繁體中文（台灣用語）。
規則：
1. 專有名詞、產品名、模型名稱保留英文原文。
2. 數字、單位、百分比照原樣。
3. 只輸出 JSON 陣列，每項格式 {"id": 編號, "translation": "譯文"}，不要任何解釋。"""


def _glossary_block(path: Path | None) -> str:
    if not path or not path.exists():
        return ""
    import yaml

    data = yaml.safe_load(path.read_text()) or {}
    lines = ["術語表（必須遵守）："]
    for section, items in (data or {}).items():
        if not isinstance(items, list):
            continue
        for it in items:
            if not isinstance(it, dict) or not it.get("original"):
                continue
            tr = it.get("translation") or ""
            if tr:
                lines.append(f"- {it['original']} => {tr}")
    return "\n".join(lines) if len(lines) > 1 else ""


def _parse(text: str, ids: set[int]) -> dict[int, str]:
    t = text.strip()
    m = re.search(r"```(?:json)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    a, b = t.find("["), t.rfind("]")
    if a != -1 and b != -1:
        t = t[a : b + 1]
    data = json.loads(t)
    out: dict[int, str] = {}
    for item in data:
        try:
            i = int(item.get("id"))
        except Exception:
            continue
        zh = item.get("translation")
        if isinstance(zh, str) and zh.strip():
            out[i] = zh.strip()
    missing = ids - set(out)
    if missing:
        raise ValueError(f"missing ids: {sorted(missing)}")
    return out


def _detect_lang(texts: list[str]) -> str:
    try:
        import py3langid as langid
        code, _ = langid.classify("\n".join(texts)[:2000])
        return "en" if code == "en" else "ja"
    except Exception:
        return "ja"


async def translate_page(work_dir: Path, glossary: Path | None = None,
                         base: str | None = None, model: str | None = None,
                         key: str | None = None, attempts: int = 3,
                         source_lang: str = "ja") -> dict:
    data = json.loads((work_dir / "regions.json").read_text())
    items, ids = [], set()
    for i, r in enumerate(data["regions"], 1):
        ja = (r.get("text") or "").strip()
        if not ja:
            continue
        items.append({"id": i, "text": ja})
        ids.add(i)
    if not items:
        return {"translated": 0, "skipped": len(data["regions"])}

    base = base or os.getenv("MTL_API_BASE", DEFAULT_BASE)
    model = model or os.getenv("MTL_MODEL", DEFAULT_MODEL)
    key = key or os.getenv("MTL_API_KEY", DEFAULT_KEY)

    if source_lang == "auto":
        source_lang = _detect_lang([it["text"] for it in items])
    system = SYSTEM_EN if source_lang == "en" else SYSTEM_JA
    gl = _glossary_block(glossary)
    if gl:
        system += "\n\n" + gl

    last_err = None
    for attempt in range(attempts):
        user = json.dumps(items, ensure_ascii=False) if attempt == 0 else (
            "上一輪輸出格式有問題，請重試。\n" + json.dumps(items, ensure_ascii=False)
        )
        payload = {
            "model": model,
            "messages": [{"role": "system", "content": system},
                          {"role": "user", "content": user}],
            "temperature": 0.2,
            "chat_template_kwargs": {"enable_thinking": False},
        }
        try:
            async with httpx.AsyncClient(timeout=180) as cli:
                resp = await cli.post(f"{base}/chat/completions",
                                      json=payload,
                                      headers={"Authorization": f"Bearer {key}"})
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
            out = _parse(content, ids)
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            continue
        for i, zh in out.items():
            data["regions"][i - 1]["translation"] = zh
        (work_dir / "regions.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
        return {"translated": len(out), "attempts": attempt + 1}

    raise RuntimeError(f"translation failed after {attempts} attempts: {last_err}")
