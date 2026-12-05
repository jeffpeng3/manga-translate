---
name: manga-translate
description: 把漫畫頁或含文字的圖片翻成中文。兩種模式各自成一個命令群：manga（日文漫畫：偵測氣泡、直排、擬聲詞過濾）與 generic（資訊圖／簡報／截圖：橫排文字）。翻譯走 OpenAI 相容端點，其餘全在本機 GPU。當使用者要翻譯圖片、改某頁某句、或重建已翻譯頁面時使用。
---

# manga-translate

一次處理一頁。批量只是重複同一頁流程。

兩個命令群，選錯會明顯影響效果：

| 群 | 適用 | 偵測／OCR／排版 |
|---|---|---|
| `mtl manga` | 日文漫畫、同人誌 | koharu 氣泡偵測 + hayai OCR + 直排＋氣泡內縮 |
| `mtl generic` | 資訊圖、簡報、截圖、英文海報 | RapidOCR + 橫排 |

## 安裝

```bash
uv tool install --python 3.12 "mtl-manga[gpu,crf,generic]"
mtl selftest
```

`crf-reborn` 只有 cp312 wheel，必須指定 Python 3.12。
字型：`MTL_FONT=/path/font.ttc`，或放在 `~/manga-translate/fonts/`。

## 單頁

```bash
mtl manga   run --image page.png     # 漫畫
mtl generic run --image chart.png    # 資訊圖
```

成品 `<root>/translated/<檔名>.png`，中間產物 `<root>/work/_/<檔名>/`。

## 多頁（資料夾）

```bash
mtl manga run --dir ~/inbox
```

## 單集

```bash
mtl manga run --ep ep03              # 整集
mtl manga run --ep ep03 --page 007   # 只跑一頁
```

## 多集

```bash
mtl manga run --all
```

讀 `<root>/original/ep*/`，輸出 `<root>/translated/ep*/`。支援 png/jpg/webp/bmp。

## 分步執行

```bash
mtl manga detect    --image page.png   # 框 + 遮罩 + 氣泡
mtl manga refine    --image page.png   # 選配：DenseCRF 收斂遮罩
mtl manga ocr       --image page.png
mtl manga translate --image page.png
mtl manga mask      --image page.png   # 改過框之後重建遮罩
mtl manga inpaint   --image page.png
mtl manga render    --image page.png --report
```

`generic` 只有 `ocr`（含偵測）、`translate`、`mask`、`inpaint`、`render`、`region`，沒有 `detect`、`refine`、`upscale`、`colorize`。
`region` 兩群都有：`list`、`add`、`box`、`delete`。
`--ep/--page` 與 `--image` 可互換，`--root` 改資料根目錄。

## 改一句話

```bash
mtl manga text     --image page.png
mtl manga set-text --image page.png --id 6 "新的譯文"
mtl manga render   --image page.png
```

一次改多句（省掉多次 python）：

```bash
mtl manga set-text --image page.png --set 3=第一句 --set 5=第二句
mtl manga set-text --image page.png --patch edits.json
```

`edits.json` 格式：`{"3": "第一句", "5": "第二句"}`。

## 補漏抓的文字（不要用 python 改 JSON）

OCR 偶爾漏行（淺色細字、長句）。用 `region` 補，既有 id 不變：

```bash
mtl generic region list --image page.png          # id、座標、方向、字級、譯文
mtl generic region add  --image page.png --box 70,157,985,190 \
    --text "原文" --translation "譯文"             # 回傳新 id，附加在最後
mtl generic region box  --image page.png --id 7 --box 1140,960,1245,999
mtl generic region delete --image page.png --id 7
```

`--box` 是 `x0,y0,x1,y1`，預設會往外擴 6px（`--pad 0` 關閉），蓋掉字緣殘影。

## 改框或改遮罩（既有譯文）

固定三步，不要重跑偵測或翻譯：

```bash
mtl manga region box --image page.png --id 7 --box 1140,960,1245,999
mtl manga inpaint    --image page.png  # regions 較新，會自動重建遮罩
mtl manga render     --image page.png  # 重新上字
```

`inpaint` 預設 `--fill auto`：四周背景均勻的框直接填背景色，避免 LaMa 在細字上留殘影；
全部平坦時不載入模型。要完全交給 LaMa 用 `--fill never`，強制填色用 `--fill always`。

修補殘影：加大遮罩再修一次，例如 `mtl manga mask --image page.png --pad 0.08`
（`--pad` 相對於框的短邊），然後 `inpaint`、`render`。

`--ep ep03 --page 007` 與 `--image page.png` 可互換。
`inpaint` 會比較 `regions.json` 與 `mask.png` 的修改時間；過期就自動重建，
並忽略比 `regions.json` 舊的 `mask_refined.png`。改框後 `render` 會提醒先 `inpaint`
（`mask_stale.flag`），`inpaint` 完成後自動清除。

## 檢查排版

```bash
mtl manga render --image page.png --report
```

會列出字級被縮到 `--min-size` 以下或仍然溢出的區塊 id，不用看圖猜。
拉丁文字優先斷在空白，不會把 `flash` 切成 `flas/h`；`tk/s`、`85.2` 也視為單字。
ASCII 文字用較窄的字寬估算，不會明明放得下還換行。

## 翻譯端點

預設 `http://127.0.0.1:8888/v1`、模型 `model`：

```bash
MTL_API_BASE=http://127.0.0.1:8888/v1 MTL_MODEL=model mtl manga run --image page.png
```

來源語言：`manga` 預設日文、`generic` 預設自動偵測，可用 `--source-lang ja|en|auto` 覆寫。
不翻譯只重排版：`--skip-translate`。

## 術語表

```bash
mtl manga run --image page.png --glossary my-terms.yaml
```

```yaml
Item:
  - original: "原文詞"
    translation: "固定譯法"
```

人名一律保留日文原文，已寫在 system prompt。

## 文字顏色

`ocr` 會把原圖文字顏色寫進 `regions.json` 的 `fg_colors`，`render` 沿用。
深底白字會保留白色；`generic` 從框內偏暗像素取中位數。

## 校對與檢查

```bash
mtl qa          # 外語字元、拉丁碎片、漏翻；有問題回傳非 0
mtl qa --image page.png          # 只檢查這一頁
mtl qa --ep ep03 --page 007      # 只檢查指定頁
mtl selftest    # 不需 GPU 的排版／校對驗證
```

端到端：`bash scripts/integration.sh ep03 001`（`MTL_PROFILE=generic` 切模式）。

## 常見問題

| 症狀 | 原因 | 處理 |
|---|---|---|
| 0 個區塊 | 模式不對 | 漫畫用 `manga`，資訊圖用 `generic` |
| 直排文字排成橫的 | 用到 `generic` | 換 `mtl manga` |
| 整頁沒翻 | 端點不通或格式錯 | 看 `translate` 錯誤 |
| 出現泰文／俄文 | 模型崩壞 | `mtl qa` 找出後 `set-text` |
| 字太小 | 框太窄 | `render --report` 找 id，再縮短譯文或先 `upscale` |
| 修補有殘影 | 背景平坦但走了 LaMa | 預設 `--fill auto` 已處理；仍有殘影就 `mask --pad 0.08` 後 `inpaint` |
| 漏抓一行 | 淺色細字、長句 | `region add` 補框；或 `ocr --unclip-ratio 2.0` 重抓（相鄰行可能合併） |

## 不要做的事

- 不要為了改一個字重跑整條流程
- 不要直接改 `translated/*.png`
- 不要用 python 編輯 `regions.json`；用 `set-text` 與 `region`
