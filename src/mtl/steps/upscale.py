"""放大階段：MangaJaNai（漫畫特化）。"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

DEFAULT_MODEL = "2x_MangaJaNai_1600p_V1_ESRGAN_90k.pth"


async def upscale_page(image_path: Path, work_dir: Path, ratio: int = 2,
                       model_name: str = DEFAULT_MODEL, tile_size: int = 400,
                       device: str = "cuda") -> dict:
    from mtl._vendor.upscaling.mangajanai import MangaJaNaiUpscaler

    up = MangaJaNaiUpscaler(model_name=model_name, tile_size=tile_size)
    await up.load(device)
    img = Image.open(image_path).convert("RGB")
    out = await up.upscale([img], ratio)
    await up.unload()

    dst = work_dir / "upscaled.png"
    out[0].save(dst)
    return {"out": str(dst), "size": list(out[0].size)}
