"""上色階段：manga-colorization-v2（mc2）。"""
from __future__ import annotations

from pathlib import Path

from PIL import Image


async def colorize_page(image_path: Path, work_dir: Path, size: int = 2048,
                        device: str = "cuda") -> dict:
    from mtl._vendor.colorization.manga_colorization_v2 import MangaColorizationV2

    col = MangaColorizationV2()
    await col.load(device)
    img = Image.open(image_path).convert("RGB")
    out = await col.colorize(img, colorization_size=size)
    await col.unload()

    dst = work_dir / "colored.png"
    out.save(dst)
    return {"out": str(dst), "size": list(out.size)}
