# 模型

全部放在 `~/.cache/huggingface/manga-translate/`（可用 `MTL_HOME` 改）。
第一次執行該階段時自動下載，之後共用。

| 階段 | 模型 | 大小 | 來源 |
|---|---|---|---|
| detect | koharu-layout-highres | 178 MB | HF `mayocream/koharu-layout-highres` |
| detect | detect-20241225（備援） | 294 MB | zyddnys GitHub release |
| ocr | hayai-ocr-v2.7-supernova | 650 MB | HF `JustANormalTinkerer/...` |
| ocr | ocr_ar_48px（顏色估計/備援） | 195 MB | zyddnys GitHub release |
| inpaint | lama_large_512px | 200 MB | HF `dreMaz/AnimeMangaInpainting` |
| upscale | 2x_MangaJaNai_1600p | 34 MB | hgmzhn release |
| colorize | manga-colorization-v2 | 126 MB | zyddnys GitHub release |

## 不支援

- `waifu2x`、`esrgan` 的 ncnn 版：Linux 發佈包是 x86_64 執行檔
- `onnxruntime-gpu`：沒有 aarch64 wheel，PaddleOCR 系列只能走 CPU
