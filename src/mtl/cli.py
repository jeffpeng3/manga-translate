"""mtl 命令列入口。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

VERSION = "0.1.19"
SOURCE_DEFAULT = {"manga": "ja", "generic": "auto"}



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
    exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
    targets = []
    for ep_dir in eps:
        if getattr(args, "page", None):
            matches = [f for f in ep_dir.iterdir() if f.stem == args.page and f.suffix.lower() in exts]
        else:
            matches = sorted((f for f in ep_dir.iterdir() if f.suffix.lower() in exts), key=lambda f: f.name)
        for img in matches:
            targets.append((img, root / "work" / ep_dir.name / img.stem,
                            root / "translated" / ep_dir.name / f"{img.stem}.png"))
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
    if getattr(args, "json", None):
        js = Path(args.json).expanduser()
        work = js.parent
        base = Path(args.base).expanduser() if args.base else (work / "inpainted.png")
        if not base.exists():
            raise SystemExit("--json 模式需要 --base，或 work 目錄內有 inpainted.png")
        out = Path(args.out).expanduser() if args.out else (work / "rendered.png")
    else:
        img, work, default_out = _paths(root, args)
        js = work / "regions.json"
        base = Path(args.base).expanduser() if args.base else (work / "inpainted.png" if (work / "inpainted.png").exists() else img)
        out = Path(args.out).expanduser() if args.out else default_out
    stale_flag = Path(js).parent / "mask_stale.flag"
    if stale_flag.exists():
        print("注意：框有變動但還沒 inpaint，先跑 inpaint，否則新字會疊在舊字上",
              file=sys.stderr)
    out.parent.mkdir(parents=True, exist_ok=True)
    res = render_page(base, js, out, scale=getattr(args, "scale", 1.0), use_bubble=getattr(args, "bubble", False),
                      min_size=args.min_size, max_size=args.max_size)
    print(f"{res['regions']} regions -> {out}")
    if getattr(args, "report", False):
        bad = [d for d in res.get("detail", [])
               if d.get("overflow") or d["size"] < args.min_size]
        if bad:
            print(f"report: {len(bad)} 個區塊字級過小或溢出")
            for d in bad:
                why = "overflow" if d.get("overflow") else f"size<{args.min_size}"
                print(f"  id={d['id']} size={d['size']} {why} box={tuple(d['box'])} "
                      f"text={d['text'][:24]}")
        else:
            print("report: 全部區塊都放得下")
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
    if not path.exists():
        print(f"找不到 {path}", file=sys.stderr)
        return 2
    data = json.load(open(path))
    page = data if "regions" in data else next(iter(data.values()))
    regions = page.get("regions", [])

    edits: dict[int, str] = {}
    if getattr(args, "patch", None):
        patch = json.loads(Path(args.patch).expanduser().read_text())
        for k, v in patch.items():
            edits[int(k)] = str(v)
    for item in getattr(args, "set", None) or []:
        if "=" not in item:
            print(f"--set 格式應為 ID=TEXT：{item}", file=sys.stderr)
            return 2
        k, v = item.split("=", 1)
        edits[int(k)] = v
    if getattr(args, "id", None) is not None:
        if not args.text:
            print("--id 需要一個位置參數（譯文）", file=sys.stderr)
            return 2
        edits[args.id] = args.text
    if not edits:
        print("需要 --id 加譯文、--set ID=TEXT 或 --patch edits.json", file=sys.stderr)
        return 2

    bad = sorted(i for i in edits if not (1 <= i <= len(regions)))
    if bad:
        print(f"id {bad} out of range 1..{len(regions)}", file=sys.stderr)
        return 2
    for i, text in edits.items():
        regions[i - 1]["translation"] = text
        regions[i - 1]["translation_raw"] = text
    json.dump(data, open(path, "w"), ensure_ascii=False, indent=2)
    print(f"{path.name} updated {len(edits)} region(s): {sorted(edits)}")
    return 0


def cmd_mask(args) -> int:
    from .steps.mask import rebuild_mask

    root = Path(args.root).expanduser()
    _, work, _ = _paths(root, args)
    if not (work / "regions.json").exists():
        raise SystemExit(f"找不到 {work / 'regions.json'}（先跑 detect 或 ocr）")
    res = rebuild_mask(work, pad=getattr(args, "pad", 0.03))
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_qa(args) -> int:
    from .qa import scan_root, scan_work

    root = Path(args.root).expanduser()
    if getattr(args, "image", None) or getattr(args, "ep", None):
        _, work, _ = _paths(root, args)
        report = scan_work(root / "original", [work])
    else:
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
    if getattr(args, "profile", "manga") == "generic":
        from .steps.generic import detect_and_ocr
        res = detect_and_ocr(img, work,
                             box_thresh=getattr(args, "box_thresh", 0.5),
                             text_score=getattr(args, "text_score", 0.5),
                             unclip_ratio=getattr(args, "unclip_ratio", 1.6))
    else:
        res = asyncio.run(ocr_page(img, work, device=args.device))
    print(json.dumps(res, ensure_ascii=False))
    return 0


def cmd_translate(args) -> int:
    import asyncio
    from .steps.translate import translate_page

    root = Path(args.root).expanduser()
    _, work, _ = _paths(root, args)
    gl = Path(args.glossary).expanduser() if args.glossary else None
    src = args.source_lang or SOURCE_DEFAULT.get(getattr(args, "profile", "manga"), "ja")
    res = asyncio.run(translate_page(work, glossary=gl, base=args.base, model=args.model, source_lang=src))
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
    res = asyncio.run(inpaint_page(img, work, device=args.device, size=args.size,
                                   fill=getattr(args, "fill", "auto")))
    print(json.dumps(res, ensure_ascii=False))
    return 0


def _expand_box(box: tuple[int, int, int, int], pad: int) -> tuple[int, int, int, int]:
    if pad <= 0:
        return box
    x0, y0, x1, y1 = box
    return max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad


def _parse_box(text: str) -> tuple[int, int, int, int]:
    parts = [p for p in text.replace(" ", ",").split(",") if p.strip()]
    if len(parts) != 4:
        raise SystemExit("--box 格式：x0,y0,x1,y1")
    try:
        x0, y0, x1, y1 = (int(round(float(p))) for p in parts)
    except ValueError as exc:
        raise SystemExit(f"--box 需要四個整數：{text}") from exc
    if x1 <= x0 or y1 <= y0:
        raise SystemExit(f"--box 範圍無效：{text}")
    return x0, y0, x1, y1


def cmd_region(args) -> int:
    from .steps import regions as R

    root = Path(args.root).expanduser()
    _, work, _ = _paths(root, args)
    path, data, page = R.load_page(work)
    count = len(page.get("regions", []))
    action = getattr(args, "region_cmd", "list")

    if action == "list":
        rows = R.rows(page)
        if getattr(args, "json", False):
            print(json.dumps(rows, ensure_ascii=False))
        else:
            for row in rows:
                print(f"{row['id']:>3} {str(tuple(row['box'])):<24} {row['direction']} "
                      f"fs={row['font_size'] or 0:<5} "
                      f"{row['text'][:26]}  =>  {row['translation'][:26]}")
            print(f"({count} regions)")
        return 0

    if action == "add":
        box = _expand_box(_parse_box(args.box), getattr(args, "pad", 6))
        rid = R.add(page, box, text=args.text, translation=args.translation,
                    direction=args.direction, font_size=args.font_size)
        R.save_page(path, data)
        R.mark_mask_stale(work)
        print(f"added id={rid} box={box} -> {path}")
        return 0

    rid = args.id
    if not (1 <= rid <= count):
        print(f"id {rid} out of range 1..{count}", file=sys.stderr)
        return 2

    if action == "box":
        box = _expand_box(_parse_box(args.box), getattr(args, "pad", 6))
        R.set_box(page, rid, box)
        R.save_page(path, data)
        R.mark_mask_stale(work)
        print(f"id={rid} box={box} -> {path}")
        return 0

    if action == "delete":
        removed = R.delete(page, rid)
        R.save_page(path, data)
        R.mark_mask_stale(work)
        print(f"deleted id={rid} ({removed.get('text', '')[:20]!r})，"
              f"後面 id 往前移；剩 {count - 1} 框")
        return 0

    print(f"unknown region action: {action}", file=sys.stderr)
    return 2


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
                r = detect_and_ocr(img, work,
                                   box_thresh=getattr(args, "box_thresh", 0.5),
                                   text_score=getattr(args, "text_score", 0.5),
                                   unclip_ratio=getattr(args, "unclip_ratio", 1.6))
            else:
                r = asyncio.run(detect_page(img, work, device=args.device))
                asyncio.run(ocr_page(img, work, device=args.device))
            if not args.skip_translate:
                gl = Path(args.glossary).expanduser() if args.glossary else None
                src = args.source_lang or SOURCE_DEFAULT.get(args.profile, "ja")
                asyncio.run(translate_page(work, glossary=gl, base=args.base, model=args.model,
                                           source_lang=src))
            if getattr(args, "refine", False):
                from .steps.refine import refine_page
                refine_page(img, work)
            asyncio.run(inpaint_page(img, work, device=args.device, size=args.inpaint_size,
                                     fill=getattr(args, "fill", "auto")))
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



def _add_run_parser(group, profile: str):
    epilog = (
        "輸出位置：\n"
        "  --image a.png      -> <root>/translated/a.png\n"
        "  --dir inbox/       -> <root>/translated/<檔名>.png\n"
        "  --ep ep03          -> <root>/translated/ep03/<page>.png\n"
        "  --all              -> <root>/translated/ep*/<page>.png\n"
        "中間產物一律在 <root>/work/ 下。"
    )
    p = group.add_parser(
        "run", help="完整流程（單頁／資料夾／單集／全部）", epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--image", help="單張圖片；輸出 <root>/translated/<檔名>.png")
    p.add_argument("--dir", help="資料夾內所有圖片；各自輸出到 <root>/translated/<檔名>.png")
    p.add_argument("--ep", help="集數資料夾名稱，讀 <root>/original/<ep>/*.png")
    p.add_argument("--page", help="頁面檔名（不含副檔名），配合 --ep 只跑一頁")
    p.add_argument("--all", action="store_true", help="跑 <root>/original/ep*/ 全部集數")
    p.add_argument("--skip-translate", action="store_true", help="跳過翻譯，用既有譯文重排版")
    p.add_argument("--glossary", help="術語表 YAML")
    p.add_argument("--base", help="翻譯端點（預設 MTL_API_BASE 或 127.0.0.1:8888/v1）")
    p.add_argument("--model", help="模型名稱（預設 MTL_MODEL 或 model）")
    p.add_argument("--source-lang", choices=["ja", "en", "auto"], default=None,
                   help=f"來源語言（此模式預設 {SOURCE_DEFAULT[profile]}）")
    if profile == "manga":
        p.add_argument("--refine", action="store_true", help="DenseCRF 精煉遮罩（需 crf extra）")
    else:
        p.add_argument("--box-thresh", type=float, default=0.5, help="RapidOCR 偵測框門檻（調低抓更多）")
        p.add_argument("--text-score", type=float, default=0.5, help="RapidOCR 辨識分數門檻")
        p.add_argument("--unclip-ratio", type=float, default=1.6, help="RapidOCR 框外擴比例；長細字漏抓可試 2.0（相鄰行可能合併）")
    p.add_argument("--inpaint-size", type=int, default=2048, help="修補解析度，越小越快越模糊")
    p.add_argument("--fill", choices=["auto", "always", "never"], default="auto",
                   help="平坦背景直接填色（auto），避免 LaMa 殘影")
    p.add_argument("--device", default="cuda", help="cuda 或 cpu")
    p.set_defaults(func=cmd_run, profile=profile)
    return p


def _add_page_tools(group, profile: str):
    p = group.add_parser("render", help="依 regions.json 重新上字")
    _add_input(p)
    p.add_argument("--base"); p.add_argument("--json"); p.add_argument("--out")
    p.add_argument("--scale", type=float, default=1.0, help="底圖相對 regions.json 座標的縮放")
    p.add_argument("--min-size", type=int, default=8)
    p.add_argument("--max-size", type=int, default=96)
    p.add_argument("--report", action="store_true", help="列出字級被縮到下限或溢出的區塊")
    p.set_defaults(func=cmd_render, profile=profile)

    p = group.add_parser("text", help="列出某頁的 id / 原文 / 譯文")
    _add_input(p)
    p.set_defaults(func=cmd_text)

    p = group.add_parser("set-text", help="改譯文（單筆或批次）")
    _add_input(p)
    p.add_argument("--id", type=int, help="單一區塊 id（配合位置參數的譯文）")
    p.add_argument("--set", action="append", default=[], metavar="ID=TEXT",
                   help="批次設定，可重複：--set 3=譯文 --set 5=譯文")
    p.add_argument("--patch", help='JSON 檔：{"3": "譯文", "5": "譯文"}')
    p.add_argument("text", nargs="?", help="單一譯文（配合 --id）")
    p.set_defaults(func=cmd_set_text, profile=profile)

    p = group.add_parser("translate", help="翻譯（OpenAI 相容端點）")
    _add_input(p)
    p.add_argument("--glossary"); p.add_argument("--base"); p.add_argument("--model")
    p.add_argument("--source-lang", choices=["ja", "en", "auto"], default=None)
    p.set_defaults(func=cmd_translate, profile=profile)

    p = group.add_parser("inpaint", help="修補（lama_large）；遮罩過期會自動重建")
    _add_input(p)
    p.add_argument("--device", default="cuda"); p.add_argument("--size", type=int, default=2048)
    p.add_argument("--fill", choices=["auto", "always", "never"], default="auto",
                   help="平坦背景直接填色（auto），避免 LaMa 殘影")
    p.set_defaults(func=cmd_inpaint, profile=profile)

    p = group.add_parser("mask", help="從 regions.json 重建遮罩")
    _add_input(p)
    p.add_argument("--pad", type=float, default=0.03, help="遮罩外擴比例（相對框短邊）")
    p.set_defaults(func=cmd_mask, profile=profile)


def _add_region_tools(group, profile: str):
    g = group.add_parser("region", help="列出／新增／移動／刪除文字框")
    rs = g.add_subparsers(dest="region_cmd", required=True)

    p = rs.add_parser("list", help="列出框（id、座標、方向、字級、譯文）")
    _add_input(p)
    p.add_argument("--json", action="store_true", help="輸出 JSON")
    p.set_defaults(func=cmd_region)

    p = rs.add_parser("add", help="新增框（附加在最後，不影響既有 id）")
    _add_input(p)
    p.add_argument("--box", required=True, help="x0,y0,x1,y1")
    p.add_argument("--text", default="", help="原文（給 qa 比對）")
    p.add_argument("--translation", default="", help="譯文")
    p.add_argument("--pad", type=int, default=6, help="框外擴像素（預設 6，蓋掉字緣殘影）")
    p.add_argument("--direction", choices=["h", "v"],
                   default="h" if profile == "generic" else "v")
    p.add_argument("--font-size", type=float)
    p.set_defaults(func=cmd_region)

    p = rs.add_parser("box", help="改某個框的座標")
    _add_input(p)
    p.add_argument("--id", type=int, required=True)
    p.add_argument("--box", required=True, help="x0,y0,x1,y1")
    p.add_argument("--pad", type=int, default=6, help="框外擴像素（預設 6）")
    p.set_defaults(func=cmd_region)

    p = rs.add_parser("delete", help="刪除框（後面的 id 會往前移）")
    _add_input(p)
    p.add_argument("--id", type=int, required=True)
    p.set_defaults(func=cmd_region)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mtl", description=f"漫畫／圖片翻譯管線 v{VERSION}")
    ap.add_argument("--version", action="version", version=f"mtl {VERSION}")
    ap.add_argument("--root", default="~/manga",
                    help="資料根目錄（預設 ~/manga）。結構：original/epNN/NNN.png、work/、translated/")
    top = ap.add_subparsers(dest="group", required=True)

    # 全域工具
    p = top.add_parser("qa", help="掃描外語殘留與未翻譯（可指定單頁）")
    _add_input(p)
    p.set_defaults(func=cmd_qa)
    p = top.add_parser("selftest", help="不需 GPU 的最小驗證")
    p.set_defaults(func=cmd_selftest)
    p = top.add_parser("import", help="匯入舊版翻譯 JSON")
    _add_input(p)
    p.add_argument("--src")
    p.set_defaults(func=cmd_import)

    # 漫畫模式
    g = top.add_parser("manga", help="日文漫畫：koharu 偵測 + hayai OCR + 直排氣泡排版")
    gs = g.add_subparsers(dest="cmd", required=True)
    _add_run_parser(gs, "manga")
    p = gs.add_parser("detect", help="偵測文字區塊（koharu）")
    _add_input(p)
    p.add_argument("--device", default="cuda")
    p.set_defaults(func=cmd_detect, profile="manga")
    p = gs.add_parser("ocr", help="OCR（hayai）")
    _add_input(p)
    p.add_argument("--device", default="cuda")
    p.set_defaults(func=cmd_ocr, profile="manga")
    p = gs.add_parser("refine", help="DenseCRF 精煉遮罩（需 crf extra）")
    _add_input(p)
    p.add_argument("--iters", type=int, default=5)
    p.set_defaults(func=cmd_refine, profile="manga")
    p = gs.add_parser("upscale", help="放大（MangaJaNai）")
    _add_input(p)
    p.add_argument("--ratio", type=int, default=2); p.add_argument("--device", default="cuda")
    p.set_defaults(func=cmd_upscale, profile="manga")
    p = gs.add_parser("colorize", help="上色（mc2）")
    _add_input(p)
    p.add_argument("--size", type=int, default=2048); p.add_argument("--device", default="cuda")
    p.set_defaults(func=cmd_colorize, profile="manga")
    _add_page_tools(gs, "manga")
    _add_region_tools(gs, "manga")

    # 通用模式
    g = top.add_parser("generic", help="資訊圖／簡報／截圖：RapidOCR + 橫排")
    gs = g.add_subparsers(dest="cmd", required=True)
    _add_run_parser(gs, "generic")
    p = gs.add_parser("ocr", help="偵測＋OCR（RapidOCR）")
    _add_input(p)
    p.add_argument("--box-thresh", type=float, default=0.5, help="偵測框門檻（調低抓更多，代價是雜訊）")
    p.add_argument("--text-score", type=float, default=0.5, help="辨識分數門檻")
    p.add_argument("--unclip-ratio", type=float, default=1.6, help="框外擴比例；長細字漏抓可試 2.0（相鄰行可能合併）")
    p.set_defaults(func=cmd_ocr, profile="generic")
    _add_page_tools(gs, "generic")
    _add_region_tools(gs, "generic")

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
