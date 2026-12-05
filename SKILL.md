---
name: manga-translate
description: 把一整部漫畫逐頁翻譯成中文。用 koharu 偵測、hayai OCR、lama/flux 修補、HarfBuzz 排版，全程本機 GPU；翻譯走 OpenAI 相容端點（本機 vLLM 或任何相容服務）。當使用者要求批次翻譯漫畫、校對單頁文字、或重建已翻譯頁面時使用。
---

# manga-translate

## 什麼時候用

- 使用者要把一個資料夾裡的漫畫頁翻成中文
- 已經翻過，但要改某一句、只重畫某一頁
- 要檢查譯文裡有沒有外語殘留、漏翻

## 前置

```
~/.cache/huggingface/manga-translate/    模型（自動下載）
~/manga/original/epNN/NNN.png           原圖
~/manga/work/epNN/NNN/                  中間產物
~/manga/translated/epNN/NNN.png         成品
```

需要中文字型。放在 `~/manga-translate/fonts/` 或設 `MTL_FONT=/path/to/font.ttc`，否則排版階段會找不到字型。

`crf-reborn` 只有 cp312 的 wheel，所以 `uvx` 要指定 Python：

```bash
uvx --python 3.12 --from "mtl-manga[gpu,crf]" mtl detect ...
```

## 安裝方式

**一次安裝，之後直接跑 `mtl`**。不要每次用 `uvx`，那會重新解析依賴：

```bash
uv tool install --python 3.12 "mtl-manga[gpu,crf]"
mtl selftest
mtl detect --ep ep18 --page 002
```

實測安裝 1.4 秒（快取命中），之後每次呼叫 0.3 秒。

只有換版本時要重裝，加 `--refresh` 讓索引快取更新：

```bash
uv tool install --refresh --python 3.12 "mtl-manga[gpu,crf]"
```

`uv tool list` 看成裝了什麼，`uv tool uninstall mtl-manga` 移除。

## 單張圖片

沒有 `epNN/NNN.png` 結構時，用 `--image` 指到單一檔案，中間產物會放在 `work/_/<檔名>/`，成品是 `translated/<檔名>.png`：

```bash
mtl detect    --image ~/inbox/page.png
mtl ocr       --image ~/inbox/page.png
mtl translate --image ~/inbox/page.png
mtl inpaint   --image ~/inbox/page.png
mtl render    --image ~/inbox/page.png
```

## 五個階段

依序跑，每一步都落檔，可以單獨重跑：

```bash
mtl detect    --ep ep18 --page 002   # 框 + 遮罩
mtl ocr       --ep ep18 --page 002   # 文字
mtl translate --ep ep18 --page 002   # 譯文
mtl refine    --ep ep18 --page 002   # 選配：DenseCRF 收斂遮罩（需 crf extra）
mtl inpaint   --ep ep18 --page 002   # 修補底圖（有 mask_refined.png 會優先使用）
mtl render    --ep ep18 --page 002   # 上字
```

跳過不需要的階段是常態。例如只換底圖、不動文字：

```bash
mtl render --ep ep18 --page 002
```

## 改一個字

```bash
mtl text     --ep ep18 --page 002
mtl set-text --ep ep18 --page 002 --id 6 "新的譯文"
mtl render   --ep ep18 --page 002
```

`set-text` 只寫 `work/.../regions.json`，`render` 只重畫，兩三秒。不要因為改一個字重跑 detect 或 translate。

## 翻譯端點

預設 `http://127.0.0.1:8888/v1`，模型名稱 `model`。要換：

```bash
MTL_API_BASE=http://127.0.0.1:8888/v1 MTL_MODEL=model mtl translate ...
```

關掉思考對品質與速度都有幫助，`translate` 已預設送 `chat_template_kwargs.enable_thinking=false`。

## 術語表

人名一律保留日文原文，這條寫在 system prompt 裡。

作品特有的隱語模型不會自己懂，用 `--glossary` 指一份自己的 YAML：

```bash
mtl translate --ep ep01 --page 001 --glossary my-terms.yaml
```

格式：

```yaml
Item:
  - original: "原文詞"
    translation: "固定譯法"
```


## 自我檢查

```bash
uvx --python 3.12 --from mtl-manga mtl selftest
# {"ok": true, "render_dark_ratio": 0.0399, "qa_foreign": true, "qa_clean": true}
```

不需要 GPU 或模型，驗證排版與校對邏輯。

## 端到端整合測試

```bash
bash scripts/integration.sh ep18 002                 # 五階段（需 GPU 與翻譯端點）
MTL_SKIP_TRANSLATE=1 bash scripts/integration.sh ep18 002   # 略過翻譯
```

沒有 CUDA 會回 exit 77 並印 `SKIP`。

## 校對

```bash
mtl qa    # 掃描外語字元、拉丁碎片、漏翻（日文照抄）
```

有問題會回傳非 0，輸出 JSON 列出檔案、id、問題類型。修完再 `qa` 一次。

## 氣泡內縮

`detect` 會輸出一份 `bubble.png` 氣泡遮罩，`render` 會用它把文字限制在氣泡內（含 8% 內縮）。沒有遮罩時退回文字框。

## 匯入舊成果

```bash
mtl import --ep ep18 --page 002
```

把舊版 `manga_translator_work/json/*_translations.json` 的譯文，用框重疊率併進新的 `work/regions.json`。重跑 `detect` 不會蓋掉既有的 OCR 與譯文。

## 排版規則

- 直排自動分欄，欄序由右而左；`[BR]` 視為強制換欄
- 字級用二分搜尋，選能塞進框的最大值
- 框太小塞不下時會用最小字級硬塞，可能溢出；這時應該縮短譯文，而不是繼續縮字

## 常見問題

| 症狀 | 原因 | 處理 |
|---|---|---|
| 文字溢出框外 | 譯文比日文長，框不夠 | 縮短譯文；或先 `upscale` 再排 |
| 整頁沒翻 | 端點不通或 JSON 格式錯 | 看 `mtl translate` 的錯誤訊息 |
| 出現泰文／俄文 | 模型崩壞 | `mtl qa` 抓出來，改掉後 `render` |
| 偵測漏掉密集小字 | 門檻太高 | 換頁面重跑，或調 `--detect-size` |

## 不要做的事

- 不要為了改一個字重跑整條管線
- 不要直接改 `translated/*.png`
- 不要把手動翻譯寫進 PNG，寫進 `regions.json`
