#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow>=11", "numpy>=2.0"]
# ///
"""把一頁的翻譯 JSON 畫到圖上。

用法：
    uv run scripts/render.py --base page_inpainted.png \
        --json 002_translations.json --out 002.png
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mtl.renderer.api import render_page  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="底圖（原圖或修補後）")
    ap.add_argument("--json", required=True, help="翻譯 JSON")
    ap.add_argument("--out", required=True)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--min-size", type=int, default=8)
    ap.add_argument("--max-size", type=int, default=96)
    ap.add_argument("--bubble", action="store_true", help="用白色連通區域近似氣泡（實驗中）")
    args = ap.parse_args()

    res = render_page(
        args.base, args.json, args.out,
        scale=args.scale,
        use_bubble=args.bubble,
        min_size=args.min_size,
        max_size=args.max_size,
    )
    print(f"{res['regions']} regions -> {res['out']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
