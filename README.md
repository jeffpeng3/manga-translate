# mtl-manga

漫畫翻譯管線，以「頁」為單位。偵測、OCR、修補、排版在本機 GPU，翻譯走 OpenAI 相容端點。

```
detect → ocr → translate → inpaint → render
                    └ refine / upscale / colorize（選配）
```

## 安裝

```bash
uv tool install --python 3.12 "mtl-manga[gpu,crf,generic]"
mtl selftest
```

需要中文字型（`MTL_FONT` 或 `~/manga-translate/fonts/`）。

## 用法

```bash
mtl run --image page.png      # 單頁
mtl run --dir ~/inbox         # 多頁資料夾
mtl run --ep ep03             # 單集
mtl run --all                 # 全部集數
```

中間產物在 `~/manga/work/`，成品在 `~/manga/translated/`（`--root` 可改）。

改一句話：

```bash
mtl set-text --image page.png --id 6 "新譯文"
mtl render   --image page.png
```

## 元件

- 偵測：koharu-layout-highres（RF-DETR Seg 2XL）
- OCR：hayai-ocr v2.7
- 修補：lama_large（flux2-klein 選配）
- 遮罩精煉：DenseCRF（`crf-reborn`）
- 排版：HarfBuzz + FreeType + Pillow，不需要 Qt

模型放在 `~/.cache/huggingface/manga-translate/`。

## 授權

GPL-3.0。內含 hgmzhn/manga-translator-ui 的程式碼，該專案為 GPL-3.0。
