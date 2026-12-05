---
name: manga-translate
description: 把漫畫頁翻成中文，以「頁」為單位。偵測、OCR、修補、排版全在本機 GPU，翻譯走 OpenAI 相容端點（本機 vLLM 或任何相容服務）。支援單頁、多頁資料夾、單集、多集。當使用者要翻譯漫畫、改某頁某句、或重建已翻譯頁面時使用。
---

# manga-translate

一次處理一頁：偵測文字 → OCR → 翻譯 → 修補 → 排版。
批量只是把同一頁流程重複，工具本身以單頁為主。

## 安裝

```bash
uv tool install --python 3.12 "mtl-manga[gpu,crf,generic]"
mtl selftest
```

`crf-reborn` 只有 cp312 wheel，所以必須指定 Python 3.12。`generic` extra 只有用 `--profile generic` 時才需要。
換版本時加 `--refresh` 讓索引快取更新。

需要中文字型：`MTL_FONT=/path/font.ttc`，或放在 `~/manga-translate/fonts/`。

## 單頁（主要用法）

```bash
mtl run --image ~/inbox/page.png
```

成品：`~/manga/translated/page.png`
中間產物：`~/manga/work/_/page/`（`regions.json`、`mask.png`、`bubble.png`、`inpainted.png`）

## 多頁：同一個資料夾

```bash
mtl run --dir ~/inbox
```

每張圖各自輸出到 `translated/<檔名>.png`。

## 單集

```
~/manga/original/ep03/001.png … 018.png
```

```bash
mtl run --ep ep03
```

不給 `--page` 就整集跑；只跑一頁：`mtl run --ep ep03 --page 007`。

## 多集

```bash
mtl run --all
```

依 `original/ep*/` 的順序逐集逐頁處理。輸出在 `translated/epNN/`。

## 分步執行

需要中途檢查或只重跑某一步時，把流程拆開：

```bash
mtl detect    --image page.png    # 框 + 遮罩 + 氣泡
mtl refine    --image page.png    # 選配：DenseCRF 收斂遮罩
mtl ocr       --image page.png
mtl translate --image page.png
mtl inpaint   --image page.png
mtl render    --image page.png
```

`--ep/--page` 與 `--image` 可互換，資料根目錄用 `--root`（預設 `~/manga`）。

## 改一句話

```bash
mtl text     --image page.png
mtl set-text --image page.png --id 6 "新的譯文"
mtl render   --image page.png
```

不需要重跑偵測、OCR 或修補，通常兩三秒。

## 兩種 profile

| profile | 適用 | 排版 |
|---|---|---|
| `manga`（預設） | 日文漫畫 | 直排＋氣泡 |
| `generic` | 資訊圖、簡報、截圖（英／中） | 橫排 |

```bash
mtl run --image chart.png --profile generic
```

完整比較與選項表見 `reference/profiles.md`。

## 翻譯端點

預設 `http://127.0.0.1:8888/v1`、模型 `model`：

```bash
MTL_API_BASE=http://127.0.0.1:8888/v1 MTL_MODEL=model mtl run --image page.png

來源語言預設依 profile 決定（`manga`→日文、`generic`→自動偵測），也可指定：

```bash
mtl run --image page.png --profile generic --source-lang en
```
```

不想翻譯只跑排版：`mtl run --image page.png --skip-translate`（需要先有譯文）。

## 術語表

作品特有隱語模型不會自己懂，給一份 YAML：

```bash
mtl run --image page.png --glossary my-terms.yaml
```

```yaml
Item:
  - original: "原文詞"
    translation: "固定譯法"
```

人名一律保留日文原文，這條已寫在 system prompt。

## 校對

```bash
mtl qa
```

掃描外語字元、拉丁碎片、漏翻（日文照抄），有問題回傳非 0 並列出檔案與 id。

## 排版

- 直排自動分欄，欄序由右而左；`[BR]` 強制換欄
- 有 `bubble.png` 時逐欄掃描氣泡寬度，字只會落在氣泡內
- 沒有氣泡遮罩的方框會往內找白色內緣，並按框裁切
- 框太小會縮字（最低 3px），寧可小也不溢出

## 自我檢查

```bash
mtl selftest
# {"ok": true, "render_dark_ratio": 0.0399, "qa_foreign": true, "qa_clean": true}
```

不需要 GPU 或模型。端到端檢查：`bash scripts/integration.sh ep03 007`。

## 常見問題

| 症狀 | 原因 | 處理 |
|---|---|---|
| 整頁沒翻 | 端點不通或格式錯 | 看 `mtl translate` 錯誤 |
| 出現泰文／俄文 | 模型崩壞 | `mtl qa` 找出後 `set-text` 改掉 |
| 字太小 | 框太窄 | 縮短譯文，或先 `upscale` |
| 找不到字型 | 沒裝 CJK 字型 | 設 `MTL_FONT` |

## 不要做的事

- 不要為了改一個字重跑整條流程
- 不要直接改 `translated/*.png`
- 手動翻譯要寫進 `regions.json`
