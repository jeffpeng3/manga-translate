# 併發

## 為什麼不能直接開多個行程

在多個行程同時初始化 CUDA 時，會撞到：

```
CUDA error: operation not permitted when stream is capturing
```

rfdetr 的 `optimize_for_inference` 會做 CUDA graph 捕捉，另一個行程同時呼叫 stream API 就會失敗。
實測 3 個行程跑 17 次，5 次整話失敗。

## 正確做法

一個行程、一個 CUDA context，worker 執行緒共用：

- 第一次推論前先 warmup，捕捉階段用 `threading.Lock` 序列化
- 之後所有 worker 共用已捕捉的 graph
- GPU 相關呼叫排隊，CPU/IO（翻譯、排版、寫檔）才真正並行

## 目前狀態

`mtl` 每個子命令只處理一頁，循序執行。要跑一整話就外部迴圈：

```bash
for p in $(ls ~/kurumi/original/ep18/*.png); do
  page=$(basename "$p" .png)
  mtl detect --ep ep18 --page "$page"
done
```

要加速就開兩個行程跑不同話，不要同一話同時跑。
