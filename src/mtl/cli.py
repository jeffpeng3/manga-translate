"""mtl 命令列入口。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

VERSION = "0.1.0"



def _iter_targets(root: Path, args):
    """把 --image / --dir / --ep / --all 展開成 [(image, work, out)]。"""
    if getattr(args, "image", None):
        return [_paths(root, args)]
    if getattr(args, "dir", None):
        d = Path(args.dir).expanduser()
        out = []
        for f in sorted(d.iterdir()):
            if f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
                out.append((f, root / "work" / "_" / f.stem, root / "translated" / f"{f.stem}.png"))
        return out
    if getattr(args, "all", False):
        eps = sorted(p for p in (root / "original").glob("ep*") if p.is_dir())
    elif getattr(args, "ep", None):
        eps = [root / "original" / args.ep]
    else:
        return [(_paths(root, args))]
    targets = []
    for ep_dir in eps:
        pages = [args.page] if getattr(args, "page", None) else sorted(f.stem for f in ep_dir.glob("*.png"))
        for page in pages:
            img = ep_dir / f"{page}.png"
            targets.append((img, root / "work" / ep_dir.name / page,
                            root / "translated" / ep_dir.name / f"{page}.png"))
    return targets


def _add_input(p):
    p.add_argument("--ep")
    p.add_argument("--page")
    p.add_argument("--image", help="單張圖片路徑（取代 --ep/--page）")


def _paths(root: Path, args):
    """回傳 (原圖, work 目錄, 預設輸出)。支援 ep/page 與單張圖片兩種輸入。"""
    image = getattr(args, "image", None)
    if image:
        img = Path(image).expanduser()
        key = img.stem
        return img, root / "work" / "_" / key, root / "translated" / f"{key}.png"
    ep, page = getattr(args, "ep", None), getattr(args, "page", None)
    if not ep or not page:
        raise SystemExit("需要 --image，或 --ep 加 --page")
    return (root / "original" / ep / f"{page}.png",
            root / "work" / ep / page,
            root / "translated" / ep / f"{page}.png")


def _page_json(root: Path, ep: str, page: str) -> Path:
    new = root / "work" / ep / page / "regions.json"
    if new.exists():
        return new
    return root / "original" / ep / "manga_translator_work" / "json" / f"{page}_translations.json"


def _base_image(root: Path, ep: str, page: str) -> Path:
    work = root / "work" / ep / page / "inpainted.png"
    if work.exists():
        return work
    old = root / "original" / ep / "manga_translator_work" / "inpainted" / f"{page}_inpainted.png"
    return old if old.exists() else root / "original" / ep / f"{page}.png"


def cmd_render(args) -> int:
    from .renderer.api import render_page

    root = Path(args.root).expanduser()
    img, work, default_out = _paths(root, args)
    js = Path(args.json) if args.json else (work / "regions.json" if (work / "regions.json").exists() else _page_json(root, getattr(args, "ep", ""), getattr(args, "page", "")))
    base = Path(args.base) if args.base else (work / "inpainted.png" if (work / "inpainted.png").exists() else img)
    out = Path(args.out) if args.out else default_out
    out.parent.mkdir(parents=True, exist_ok=True)
    res = render_page(base, js, out, scale=args.scale, use_bubble=args.bubble,
                      min_size=args.min_size, max_size=args.max_size)
    print(f"{res['regions']} regions -> {out}")
    return 0


def cmd_text(args) -> int:
    root = Path(args.root).expanduser()
    _, work, _ = _paths(root, args)
    path = work / "regions.json"
    if not path.exists():
        path = _page_json(root, args.ep, args.page)
    data = json.load(open(path))
    page = data if "regions" in data else next(iter(data.values()))
    for i, r in enumerate(page.get("regions", []), 1):
        print(f"{i:>3} | {(r.get('text') or '')[:40]}  =>  {(r.get('translation') or '').replace('[BR]', '/')}")
    return 0


def cmd_set_text(args) -> int:
    root = Path(args.root).expanduser()
    _, work, _ = _paths(root, args)
    path = work / "regions.json"
    if not path.exists():
        path = _page_json(root, args.ep, args.page)
    data = json.load(open(path))
    page = data if "regions" in data else next(iter(data.values()))
    regions = page.get("regions", [])
    if not (1 <= args.id <= len(regions)):
        print(f"id {args.id} out of range 1..{len(regions)}", file=sys.stderr)
        return 2
    regions[args.id - 1]["translation"] = args.text
    regions[args.id - 1]["translation_raw"] = args.text
    json.dump(data, open(path, "w"), ensure_ascii=False, indent=2)
    print(f"{path.name} id={args.id} updated")
    return 0


def cmd_qa(args) -> int:
    from .qa import scan_root

    root = Path(args.root).expanduser()
    report = scan_root(root / "original")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0 if not report["issues"] else 1


def cmd_detect(args) -> int:
    import asyncio
    from .steps.detect import detect_page

    root = Path(args.root).expanduser()
    img, out, _ = _paths(root, args)
    res = asyncio.run(detect_page(img, out, device=args.device))
    print(json.dumps({"regions": res["regions"], "out": str(out)}, ensure_ascii=False))
    return 0


def cmd_ocr(args) -> int:
    import asyncio
    from .steps.ocr import ocr_page

    root = Path(args.root).expanduser()
    img, work, _ = _paths(root, args)
    res = asyncio.run(ocr_page(img, work, device=args.device))
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_translate(args) -> int:
    import asyncio
    from .steps.translate import translate_page

    root = Path(args.root).expanduser()
    _, work, _ = _paths(root, args)
    gl = Path(args.glossary).expanduser() if args.glossary else None
    res = asyncio.run(translate_page(work, glossary=gl, base=args.base, model=args.model))
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_refine(args) -> int:
    from .steps.refine import refine_page

    root = Path(args.root).expanduser()
    img, work, _ = _paths(root, args)
    res = refine_page(img, work, iters=args.iters)
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_inpaint(args) -> int:
    import asyncio
    from .steps.inpaint import inpaint_page

    root = Path(args.root).expanduser()
    img, work, _ = _paths(root, args)
    res = asyncio.run(inpaint_page(img, work, device=args.device, size=args.size))
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_upscale(args) -> int:
    import asyncio
    from .steps.upscale import upscale_page

    root = Path(args.root).expanduser()
    img, work, _ = _paths(root, args)
    res = asyncio.run(upscale_page(img, work, ratio=args.ratio, device=args.device))
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_colorize(args) -> int:
    import asyncio
    from .steps.colorize import colorize_page

    root = Path(args.root).expanduser()
    _, work, out = _paths(root, args)
    src = out if out.exists() else _paths(root, args)[0]
    work = root / "work" / args.ep / args.page
    res = asyncio.run(colorize_page(src, work, size=args.size, device=args.device))
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_import(args) -> int:
    """把舊版（fork 格式）的翻譯 JSON 併進 work/regions.json，用 IoU 對框。"""
    import numpy as np

    root = Path(args.root).expanduser()
    if not getattr(args, "ep", None) or not getattr(args, "page", None):
        raise SystemExit("import 需要 --ep 加 --page")
    work = root / "work" / args.ep / args.page
    new_path = work / "regions.json"
    old_path = Path(args.src).expanduser() if args.src else (
        root / "original" / args.ep / "manga_translator_work" / "json" / f"{args.page}_translations.json")
    data = json.loads(new_path.read_text())
    old_data = json.loads(old_path.read_text())
    old_page = old_data if "regions" in old_data else next(iter(old_data.values()))

    def rect(r):
        pts = np.asarray(r["lines"][0], dtype=float)
        return (pts[:, 0].min(), pts[:, 1].min(), pts[:, 0].max(), pts[:, 1].max())

    old_regions = old_page.get("regions", [])
    old_rects = [rect(r) for r in old_regions]
    copied = 0
    for r in data.get("regions", []):
        rx = rect(r)
        best, best_iou = None, 0.3
        for o, orc in zip(old_regions, old_rects):
            ix0, iy0 = max(rx[0], orc[0]), max(rx[1], orc[1])
            ix1, iy1 = min(rx[2], orc[2]), min(rx[3], orc[3])
            inter = max(0.0, ix1 - ix0) * max(0.0, iy1 - iy0)
            union = (rx[2]-rx[0])*(rx[3]-rx[1]) + (orc[2]-orc[0])*(orc[3]-orc[1]) - inter
            iou = inter / union if union > 0 else 0.0
            if iou > best_iou:
                best, best_iou = o, iou
        if best:
            for k in ("text", "translation", "prob"):
                if best.get(k):
                    r[k] = best[k]
            copied += 1
    new_path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    print(json.dumps({"imported": copied, "regions": len(data.get("regions", []))}, ensure_ascii=False))
    return 0



def cmd_run(args) -> int:
    """單頁為主的完整流程；也接受資料夾、單集、全部。"""
    import asyncio

    from .steps.detect import detect_page
    from .steps.inpaint import inpaint_page
    from .steps.ocr import ocr_page
    from .steps.translate import translate_page

    root = Path(args.root).expanduser()
    targets = _iter_targets(root, args)
    if not targets:
        print("沒有符合的圖片", file=sys.stderr)
        return 2

    ok = fail = 0
    for img, work, out in targets:
        if not img.exists():
            print(f"SKIP {img}（不存在）", file=sys.stderr)
            fail += 1
            continue
        try:
            if getattr(args, "profile", "manga") == "generic":
                from .steps.generic import detect_and_ocr
                r = detect_and_ocr(img, work)
            else:
                r = asyncio.run(detect_page(img, work, device=args.device))
                asyncio.run(ocr_page(img, work, device=args.device))
            if not args.skip_translate:
                gl = Path(args.glossary).expanduser() if args.glossary else None
                src = args.source_lang or ("auto" if getattr(args, "profile", "manga") == "generic" else "ja")
                asyncio.run(translate_page(work, glossary=gl, base=args.base, model=args.model,
                                           source_lang=src))
            if args.refine:
                from .steps.refine import refine_page
                refine_page(img, work)
            asyncio.run(inpaint_page(img, work, device=args.device, size=args.inpaint_size))
            from .renderer.api import render_page
            out.parent.mkdir(parents=True, exist_ok=True)
            res = render_page(work / "inpainted.png" if (work / "inpainted.png").exists() else img,
                              work / "regions.json", out)
            ok += 1
            print(f"OK {img.name} regions={r['regions']} -> {out}")
        except Exception as exc:  # noqa: BLE001
            fail += 1
            print(f"FAIL {img}: {exc}", file=sys.stderr)

    print(json.dumps({"ok": ok, "failed": fail}, ensure_ascii=False))
    return 0 if fail == 0 else 1


def cmd_selftest(args) -> int:
    """不需要 GPU 與模型的最小驗證：排版 + 校對。"""
    import tempfile

    import numpy as np
    from PIL import Image

    from .qa import check_text
    from .renderer.api import render_page

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        Image.new("RGB", (200, 300), "white").save(td / "base.png")
        (td / "regions.json").write_text(
            '{"width":200,"height":300,"regions":[{"lines":[[[20,20],[180,20],[180,280],[20,280]]],'
            '"text":"テスト","translation":"測試翻譯內容","direction":"v","font_size":12}]}',
            encoding="utf-8")
        render_page(td / "base.png", td / "regions.json", td / "out.png")
        arr = np.array(Image.open(td / "out.png").convert("L"))[20:280, 20:180]
        dark = float((arr < 128).mean())

    qa_ok = "foreign_script" in check_text("これは", "นี่คือ")
    clean_ok = check_text("これはテストです", "這是測試") == []
    checks = {"render_dark_ratio": round(dark, 4), "qa_foreign": qa_ok, "qa_clean": clean_ok}
    ok = dark > 0.005 and qa_ok and clean_ok
    print(json.dumps({"ok": ok, **checks}, ensure_ascii=False))
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mtl", description=f"manga translate pipeline v{VERSION}")
    ap.add_argument("--root", default="~/manga",
                    help="資料根目錄（預設 ~/manga）。結構：original/epNN/NNN.png、work/、translated/")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("render", help="依翻譯 JSON 重新上字")
    _add_input(p)
    p.add_argument("--base"); p.add_argument("--json"); p.add_argument("--out")
    p.add_argument("--scale", type=float, default=1.0)
    p.add_argument("--bubble", action="store_true")
    p.add_argument("--min-size", type=int, default=8)
    p.add_argument("--max-size", type=int, default=96)
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("text", help="列出某頁的 id / 原文 / 譯文")
    _add_input(p)
    p.set_defaults(func=cmd_text)

    p = sub.add_parser("set-text", help="改某個區塊的譯文")
    _add_input(p)
    p.add_argument("--id", type=int, required=True)
    p.add_argument("text")
    p.set_defaults(func=cmd_set_text)

    p = sub.add_parser("qa", help="掃描外語殘留與未翻譯")
    p.set_defaults(func=cmd_qa)

    p = sub.add_parser("import", help="匯入舊版翻譯 JSON")
    _add_input(p)
    p.add_argument("--src")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("selftest", help="不需 GPU 的最小驗證")
    p.set_defaults(func=cmd_selftest)

    p = sub.add_parser(
        "run",
        help="完整流程（單頁／資料夾／單集／全部）",
        epilog=(
            "輸出位置：\n"
            "  --image a.png      -> <root>/translated/a.png\n"
            "  --dir inbox/       -> <root>/translated/<檔名>.png\n"
            "  --ep ep03          -> <root>/translated/ep03/<page>.png\n"
            "  --all              -> <root>/translated/ep*/<page>.png\n"
            "中間產物一律在 <root>/work/ 下。"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--image", help="單張圖片；輸出 <root>/translated/<檔名>.png")
    p.add_argument("--dir", help="資料夾內所有圖片；各自輸出到 <root>/translated/<檔名>.png")
    p.add_argument("--ep", help="集數資料夾名稱，讀 <root>/original/<ep>/*.png；輸出 <root>/translated/<ep>/")
    p.add_argument("--page", help="頁面檔名（不含副檔名），配合 --ep 只跑一頁")
    p.add_argument("--all", action="store_true", help="跑 <root>/original/ep*/ 全部集數")
    p.add_argument("--skip-translate", action="store_true", help="跳過翻譯，用既有譯文重排版")
    p.add_argument("--glossary", help="術語表 YAML")
    p.add_argument("--base", help="翻譯端點（預設 MTL_API_BASE 或 127.0.0.1:8888/v1）")
    p.add_argument("--model", help="模型名稱（預設 MTL_MODEL 或 model）")
    p.add_argument("--source-lang", choices=["ja", "en", "auto"], default=None,
                   help="來源語言；manga 預設 ja、generic 預設 auto")
    p.add_argument("--refine", action="store_true", help="DenseCRF 精煉遮罩（需 crf extra）")
    p.add_argument("--profile", choices=["manga", "generic"], default="manga")
    p.add_argument("--inpaint-size", type=int, default=2048, help="修補解析度，越小越快越模糊")
    p.add_argument("--device", default="cuda", help="cuda 或 cpu")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("detect", help="偵測文字區塊（koharu）")
    _add_input(p)
    p.add_argument("--device", default="cuda", help="cuda 或 cpu")
    p.set_defaults(func=cmd_detect)

    p = sub.add_parser("ocr", help="OCR（hayai）")
    _add_input(p)
    p.add_argument("--device", default="cuda", help="cuda 或 cpu")
    p.set_defaults(func=cmd_ocr)

    p = sub.add_parser("translate", help="翻譯（OpenAI 相容端點）")
    _add_input(p)
    p.add_argument("--glossary", help="術語表 YAML")
    p.add_argument("--base", help="翻譯端點（預設 MTL_API_BASE 或 127.0.0.1:8888/v1）")
    p.add_argument("--model", help="模型名稱（預設 MTL_MODEL 或 model）")
    p.add_argument("--source-lang", choices=["ja", "en", "auto"], default=None,
                   help="來源語言；manga 預設 ja、generic 預設 auto")
    p.set_defaults(func=cmd_translate)

    p = sub.add_parser("refine", help="遮罩精煉（DenseCRF，需 crf extra）")
    _add_input(p)
    p.add_argument("--iters", type=int, default=5)
    p.set_defaults(func=cmd_refine)

    p = sub.add_parser("inpaint", help="修補（lama_large）")
    _add_input(p)
    p.add_argument("--device", default="cuda", help="cuda 或 cpu"); p.add_argument("--size", type=int, default=2048)
    p.set_defaults(func=cmd_inpaint)

    p = sub.add_parser("upscale", help="放大（MangaJaNai）")
    _add_input(p)
    p.add_argument("--ratio", type=int, default=2); p.add_argument("--device", default="cuda")
    p.set_defaults(func=cmd_upscale)

    p = sub.add_parser("colorize", help="上色（mc2）")
    _add_input(p)
    p.add_argument("--size", type=int, default=2048); p.add_argument("--device", default="cuda")
    p.set_defaults(func=cmd_colorize)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
