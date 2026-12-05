# 階段與檔案

```
original/epNN/NNN.png        原圖（不動）
work/epNN/NNN/
  regions.json               框、遮罩幾何、原文、譯文、文字顏色（唯一真相）
  mask.png                   文字抹除遮罩（改框後用 mask 重建）
  mask_refined.png           選配 DenseCRF 遮罩（比 regions.json 舊就忽略）
  mask.png                   文字抹除遮罩
  inpainted.png              修補後底圖
  upscaled.png               放大後底圖（選配）
  colored.png                上色結果（選配）
translated/epNN/NNN.png      成品
```

`regions.json` 是整個流程的中心。`set-text` 改它，`render` 讀它，`qa` 掃它。

## 為什麼要拆開

- 換一句話只要 0.3 秒，不用重跑偵測與 OCR
- 修補圖可以換（lama ↔ flux）而不動文字
- 出錯時知道是哪一步

## 各階段的輸入輸出

| 階段 | 讀 | 寫 |
|---|---|---|
| detect | 原圖 | regions.json（框）、mask.png |
| ocr | 原圖 + 框 | regions.json（text） |
| translate | regions.json（text） | regions.json（translation） |
| inpaint | 原圖 + mask | inpainted.png |
| upscale | 原圖 | upscaled.png |
| colorize | 成品或原圖 | colored.png |
| render | 底圖 + regions.json | translated/*.png |
