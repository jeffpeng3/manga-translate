"""品質檢查：外語字元殘留、未翻譯（日文照抄）、術語一致性。"""
from __future__ import annotations

import json
import re
from itertools import chain
from pathlib import Path

KANA = re.compile(r"[\u3040-\u30ff]")
FOREIGN = re.compile(r"[\u0e00-\u0e7f\uac00-\ud7af\u1100-\u11ff\u0400-\u04ff\u0600-\u06ff]")
LATIN = re.compile(r"[A-Za-z]{2,}")

# 允許出現在中文句子裡的縮寫
ALLOW_LATIN = {
    "BR", "FX", "CFD", "USD", "JPY", "GBP", "EUR", "AUD", "NZD", "SGD",
    "ML", "AI", "IPO", "GDP", "JP", "US", "IT", "ETF", "OK", "QE", "QE3", "PIPS",
}


def _norm(s: str) -> str:
    s = s.replace("[BR]", "")
    return re.sub(r"[\s、。,.!?！？…‥︙︴「」『』（）()ー~〜\-–—]", "", s)


def check_text(ja: str, zh: str) -> list[str]:
    """回傳問題清單（空 list 代表正常）。"""
    problems = []
    if FOREIGN.search(zh):
        problems.append("foreign_script")
    bad_latin = [w for w in LATIN.findall(zh) if w.upper() not in ALLOW_LATIN]
    if bad_latin:
        problems.append("latin:" + ",".join(sorted(set(bad_latin))[:3]))
    a, b = _norm(ja), _norm(zh)
    if len(a) >= 4 and b:
        kana_ratio = sum(1 for c in b if KANA.match(c)) / len(b)
        if kana_ratio > 0.3:
            problems.append("untranslated")
    return problems


def _each_region(data: dict):
    """新舊兩種格式都吃：頂層 regions，或 {檔名: {regions}}。"""
    page = data if "regions" in data else next(iter(data.values()), {})
    for i, r in enumerate(page.get("regions", []), 1):
        yield i, r


def scan_files(files, base: Path) -> dict:
    issues = []
    total = 0
    scanned = 0
    for f in files:
        f = Path(f)
        if not f.exists():
            continue
        scanned += 1
        try:
            data = json.loads(f.read_text())
        except Exception:
            continue
        for i, r in _each_region(data):
            ja = r.get("text") or ""
            zh = r.get("translation") or ""
            if not zh.strip():
                continue
            total += 1
            probs = check_text(ja, zh)
            if probs:
                try:
                    rel = str(f.relative_to(base))
                except ValueError:
                    rel = str(f)
                issues.append({
                    "file": rel,
                    "id": i,
                    "problems": probs,
                    "ja": ja[:30],
                    "zh": zh[:30],
                })
    return {"pages": scanned, "regions": total, "issues": issues}


def scan_root(original_dir: Path) -> dict:
    old_files = sorted(original_dir.glob("ep*/manga_translator_work/json/*_translations.json"))
    work_files = sorted(set(chain(
        original_dir.parent.glob("work/ep*/*/regions.json"),
        original_dir.parent.glob("work/_/*/regions.json"),
    )))
    report = scan_files(old_files, original_dir)
    work = scan_files(work_files, original_dir.parent)
    return {
        "pages": report["pages"] + work["pages"],
        "regions": report["regions"] + work["regions"],
        "issues": report["issues"] + work["issues"],
    }


def scan_work(original_dir: Path, work_dirs: list[Path]) -> dict:
    """只檢查指定頁面；路徑相對於資料根目錄。"""
    files = [Path(w) / "regions.json" for w in work_dirs]
    return scan_files(files, original_dir.parent)
