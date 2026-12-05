#!/usr/bin/env bash
# 端到端整合測試：完整流程 + 產物檢查
# 用法：bash scripts/integration.sh [ep] [page]
#   MTL_PROFILE=manga|generic（預設 manga）
#   沒有 CUDA 會直接跳過（exit 77）
#   只驗證不需要翻譯的階段：MTL_SKIP_TRANSLATE=1
set -u
set -o pipefail

EP=${1:-ep03}
PAGE=${2:-001}
PROFILE=${MTL_PROFILE:-manga}
MTL=${MTL:-mtl}
ROOT=${MTL_ROOT:-$HOME/manga}
skip_translate=${MTL_SKIP_TRANSLATE:-0}

fail() { echo "FAIL: $*" >&2; exit 1; }

"$MTL" --help >/dev/null 2>&1 || fail "$MTL 不存在；先 uv tool install 'mtl-manga[gpu,crf,generic]'"

mtl_bin=$(command -v "$MTL" || true)
py=$(sed -n '1s/^#!//p' "$mtl_bin" 2>/dev/null)
if [ -z "$py" ] || ! "$py" -c "import torch; raise SystemExit(0 if torch.cuda.is_available() else 3)" 2>/dev/null; then
  echo "SKIP: no CUDA available"; exit 77
fi

if [ "$skip_translate" = "1" ]; then
  args=(--ep "$EP" --page "$PAGE" --skip-translate)
else
  args=(--ep "$EP" --page "$PAGE")
fi

echo "== $PROFILE run $EP/$PAGE"
"$MTL" --root "$ROOT" "$PROFILE" run "${args[@]}" 2>&1 | tail -2 || fail "run 失敗"

work="$ROOT/work/$EP/$PAGE"
out="$ROOT/translated/$EP/$PAGE.png"
[ -f "$work/regions.json" ] || fail "缺少 regions.json"
[ -f "$work/inpainted.png" ] || fail "缺少 inpainted.png"
[ -f "$out" ] || fail "缺少輸出 $out"

regions=$(python3 -c "import json;print(len(json.load(open('$work/regions.json'))['regions']))")
translated=$(python3 -c "import json;d=json.load(open('$work/regions.json'));print(sum(1 for r in d['regions'] if (r.get('translation') or '').strip()))")
colored=$(python3 -c "import json;d=json.load(open('$work/regions.json'));print(sum(1 for r in d['regions'] if r.get('fg_colors')))")

[ "$regions" -gt 0 ] || fail "0 區塊（模型不對口？試試 MTL_PROFILE=generic）"

echo "OK $PROFILE $EP/$PAGE regions=$regions translated=$translated colored=$colored out=$out"
