#!/usr/bin/env bash
# run_remaining.sh —— 断点续跑：跳过已有有效 meta.json 的 run
cd "$(dirname "$0")"
PY=/root/agent_work/venv/bin/python
ALL_TASKS="L1-1 L1-2 L1-3 L2-1 L2-2 L2-3 L3-1 L3-2 L3-3"
for t in $ALL_TASKS; do
  for g in A B C; do
    rid="${t}_${g}"
    if $PY - "$rid" <<'EOF'
import json, os, sys
rid = sys.argv[1]
p = os.path.join("runs", rid, "meta.json")
if not os.path.isfile(p):
    sys.exit(1)
d = json.load(open(p, encoding="utf-8"))
fr = d.get("final_result") or {}
if not fr.get("completeness_score") and fr.get("completeness_score") != 0:
    sys.exit(1)
html_len = len(open(os.path.join("runs", rid, "index.html"), encoding="utf-8").read())
# 明确失败的重跑：HTML 过短 或 分数为 0 且通过项<=1
if html_len < 1500 or (fr.get("completeness_score", 0) == 0 and (fr.get("n_pass") or 0) <= 1):
    sys.exit(1)
sys.exit(0)
EOF
    then
      echo "[skip] $rid 已完成"
      continue
    fi
    echo "[run ] $rid"
    $PY -u batch_generate.py --tasks "$t" --groups "$g" >> logs/batch_all.log 2>&1
  done
done
echo "[done] 全部 run 处理完毕"
