# 設定檔（profile）

兩種處理方式，差在偵測器、OCR 與排版。

| profile | 偵測 | OCR | 排版 | 適用 |
|---|---|---|---|---|
| `manga`（預設） | koharu-layout-highres（RF-DETR） | hayai-ocr v2.7 | 直排＋氣泡內縮 | 日文漫畫、同人誌 |
| `generic` | RapidOCR（PP-OCR 系列 ONNX） | RapidOCR | 橫排 | 資訊圖、簡報、截圖、英文海報 |

```bash
mtl manga   run --image page.png   # 漫畫
mtl generic run --image chart.png  # 資訊圖
```

## 效果差異

| 圖片類型 | `manga` | `generic` |
|---|---|---|
| 日文漫畫對白 | 正確抓氣泡、直排、擬聲詞過濾 | 抓得到字但直排會排錯，模型也讀不了手寫體 |
| 英文資訊圖 | 0 區塊（模型沒學過 UI 字） | 60+ 區塊，文字可讀，翻譯正確 |
| 中日文簡報 | 可能漏抓小字 | 抓得到，但直排排版不適用 |
| 掃描文件 | 不建議 | 可用，速度較慢（CPU ONNX） |

## 文字顏色

`ocr` 會把原圖的文字顏色寫進 `regions.json` 的 `fg_colors`（OCR 模型的顏色估計）。
`generic` 則是從框內偏暗像素取中位數。`render` 會沿用這個顏色，白字配深底也會保留白色。

## 遮罩

`detect`／`ocr` 會直接產生 `mask.png`；手動改過 `regions.json` 的框之後用
`mask` 重建。`inpaint` 發現 `regions.json` 比 `mask.png` 新時也會自動重建，
並忽略比 `regions.json` 舊的 `mask_refined.png`。

## 其他選項

| 選項 | 預設 | 作用 |
|---|---|---|
| `--source-lang` | 依 profile（manga→ja、generic→auto） | 翻譯 prompt；`auto` 用語言偵測 |
| `--glossary` | 無 | 自帶術語表，固定譯法 |
| `--refine` | 關 | DenseCRF 收斂遮罩，字形邊緣更貼 |
| `--inpaint-size` | 2048 | 修補解析度；越小越快、越模糊 |
| `--device` | cuda | `cpu` 可跑，但很慢 |
| `--skip-translate` | 關 | 只重排版，使用既有譯文 |
| `--report` | 關 | `render` 列出字級過小或溢出的區塊 id |
| `--pad` | 0.03 | `mask` 從框往外擴的比例 |
| `--set` / `--patch` | 無 | `set-text` 批次改譯文 |
| `--fill` | auto | `inpaint` 平坦背景直接填色（auto/always/never） |
| `--box-thresh` / `--text-score` | 0.5 / 0.5 | `generic ocr` 偵測與辨識門檻 |
| `--unclip-ratio` | 1.6 | `generic ocr` 框外擴；長細字漏抓可試 2.0 |
| `region add --pad` | 6 | 新框外擴像素，蓋掉字緣殘影 |
| `--root` | `~/manga` | 資料根目錄；`original/`、`work/`、`translated/` 都在其下 |

## 輸出路徑

| 輸入 | 成品 |
|---|---|
| `--image a.png` | `<root>/translated/a.png` |
| `--dir inbox/` | `<root>/translated/<檔名>.png` |
| `--ep ep03` | `<root>/translated/ep03/<page>.png` |
| `--all` | `<root>/translated/ep*/<page>.png` |

## 什麼時候用哪個

- 日文漫畫、有氣泡與直排 → `manga`
- 英文或中文的資訊圖、簡報、社群截圖 → `generic`
- 混合（例如日文漫畫裡的英文標註）→ 先用 `manga` 跑主體，個別頁再切 `generic`
- 不確定 → 先 `mtl generic ocr --image x.png` 看抓到幾個區塊，0 就是模式不對口
