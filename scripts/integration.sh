#!/usr/bin/env bash
# 端到端整合測試：detect → ocr → translate → inpaint → render
# 用法：bash scripts/integration.sh [ep] [page]
#   需要 GPU 與翻譯端點；沒有 CUDA 會直接跳過（exit 77）。
#   只驗證不需要翻譯的階段：MTL_SKIP_TRANSLATE=1
set -u
set -o pipefail

EP=${1:-ep18}
PAGE=${2:-002}
MTL=${MTL:-mtl}
ROOT=${MTL_ROOT:-$HOME/kurumi}

skip_translate=${MTL_SKIP_TRANSLATE:-0}

fail() { echo "FAIL: $*" >&2; exit 1; }

# CUDA 檢查（用執行工具本身）
if ! "$MTL" --help >/dev/null 2>&1; then
  fail "$MTL 不存在；先 uv tool install 'mtl-manga[gpu,crf]'"
fi
mtl_bin=$(command -v "$MTL" || true)
py=$(sed -n '1s/^#!//p' "$mtl_bin" 2>/dev/null)
if [ -z "$py" ] || ! "$py" -c "import torch; raise SystemExit(0 if torch.cuda.is_available() else 3)" 2>/dev/null; then
  echo "SKIP: no CUDA available"; exit 77
fi

steps=(detect ocr)
[ "$skip_translate" = "1" ] || steps+=(translate)
steps+=(inpaint render)

for step in "${steps[@]}"; do
  echo "== $step"
  if ! "$MTL" "$step" --ep "$EP" --page "$PAGE" 2>&1 | tail -2; then
    fail "$step 失敗"
  fi
done

work="$ROOT/work/$EP/$PAGE"
out="$ROOT/translated/$EP/$PAGE.png"
for f in regions.json mask.png bubble.png inpainted.png; do
  [ -f "$work/$f" ] || fail "缺少 $work/$f"
done
[ -f "$out" ] || fail "缺少輸出 $out"

regions=$(python3 -c "import json,sys;print(len(json.load(open('$work/regions.json'))['regions']))")
translated=$(python3 -c "import json;d=json.load(open('$work/regions.json'));print(sum(1 for r in d['regions'] if (r.get('translation') or '').strip()))")

echo "OK $EP/$PAGE regions=$regions translated=$translated out=$out"
