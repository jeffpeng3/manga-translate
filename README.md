# mtl-manga

漫畫翻譯管線，為 aarch64 + NVIDIA GB10 調整。五個階段拆開，每步都落檔，改一句話不用重跑整條流程。

```
detect → ocr → translate → inpaint → render
                      └ upscale / colorize（選配）
```

## 安裝與執行

需要中文字型（`MTL_FONT` 或 `~/manga-translate/fonts/`）。`crf-reborn` 只提供 cp312 wheel，所以指定 Python 3.12。

```bash
# 只做排版、校對
uvx --python 3.12 --from mtl-manga mtl render --ep ep01 --page 001

# 需要模型的階段
uvx --python 3.12 --from "mtl-manga[gpu,crf]" mtl detect --ep ep01 --page 001
```

## 快速開始

```bash
mkdir -p ~/kurumi/original/ep01
cp page001.png ~/kurumi/original/ep01/001.png

uvx --python 3.12 --from "mtl-manga[gpu,crf]" mtl detect    --ep ep01 --page 001
uvx --python 3.12 --from "mtl-manga[gpu,crf]" mtl ocr       --ep ep01 --page 001
uvx --from mtl-manga            mtl translate --ep ep01 --page 001
uvx --python 3.12 --from "mtl-manga[gpu,crf]" mtl inpaint   --ep ep01 --page 001
uvx --from mtl-manga            mtl render    --ep ep01 --page 001
```

改一句話：

```bash
uvx --from mtl-manga mtl set-text --ep ep01 --page 001 --id 3 "新的譯文"
uvx --from mtl-manga mtl render   --ep ep01 --page 001
```

## 元件

- 偵測：koharu-layout-highres（RF-DETR Seg 2XL）
- OCR：hayai-ocr v2.7
- 修補：lama_large（flux2-klein 選配）
- 排版：HarfBuzz + FreeType + Pillow，**不需要 Qt**
- 翻譯：OpenAI 相容端點

模型統一放在 `~/.cache/huggingface/manga-translate/`。

## 授權

GPL-3.0。本專案內含 hgmzhn/manga-translator-ui 的程式碼，該專案為 GPL-3.0。
