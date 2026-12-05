# mtl-manga

把漫畫頁或含文字的圖片翻成中文。兩個命令群，選錯會明顯影響效果：

| 群 | 適用 | 偵測／OCR／排版 |
|---|---|---|
| `mtl manga` | 日文漫畫 | koharu 氣泡偵測 + hayai OCR + 直排 |
| `mtl generic` | 資訊圖、簡報、截圖 | RapidOCR + 橫排 |

## 安裝

```bash
uv tool install --python 3.12 "mtl-manga[gpu,crf,generic]"
mtl selftest
```

需要中文字型（`MTL_FONT` 或 `~/manga-translate/fonts/`）。

## 用法

```bash
mtl manga   run --image page.png      # 單頁（漫畫）
mtl generic run --image chart.png     # 單頁（資訊圖）
mtl manga   run --dir ~/inbox         # 多頁
mtl manga   run --ep ep03             # 單集
mtl manga   run --all                 # 全部集數
```

成品在 `~/manga/translated/`，中間產物在 `~/manga/work/`（`--root` 可改）。

改一句話（可批次）：

```bash
mtl manga set-text --image page.png --id 6 "新譯文"
mtl manga set-text --image page.png --set 3=甲 --set 5=乙
mtl manga render   --image page.png --report
```

改過框之後：`mask` → `inpaint` → `render`（`inpaint` 會自動重建過期遮罩）。

## 元件

- 漫畫：koharu-layout-highres（RF-DETR）、hayai-ocr v2.7、lama_large、HarfBuzz 直排
- 通用：RapidOCR（PP-OCR ONNX）
- 遮罩精煉：DenseCRF（`crf-reborn`）
- 排版：HarfBuzz + FreeType + Pillow，不需要 Qt

模型放在 `~/.cache/huggingface/manga-translate/`。

## 授權

GPL-3.0。內含 hgmzhn/manga-translator-ui 的程式碼，該專案為 GPL-3.0。
