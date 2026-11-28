# -*- coding: utf-8 -*-
"""refresh_v2_csv.py —— 不重渲染，直接用已保存的截图重算指标，刷新 results_v2.csv。

（渲染一次要好几分钟，指标算法升级后只需要重新分析 PNG，不必重跑浏览器。）
"""
import csv
import glob
import json
import os
import sys

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJ, "03_code--实验脚本与数据"))
from render_check import analyze_png  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs_v2")
SHOTS = os.path.join(HERE, "screenshots_v2")
OUT = os.path.join(HERE, "results_v2.csv")

KEYS = ["run_id", "task_id", "level", "group", "title", "static_score", "n_pass",
        "fps", "nonbg_ratio", "nonbg_brightness_mean", "brightness_mean", "brightness_std",
        "n_colors", "bbox_w", "bbox_h", "error_count", "n_request_failed", "mesh_estimate",
        "code_lines", "tokens", "rounds", "render_error"]


def main():
    rows = []
    for p in sorted(glob.glob(os.path.join(SHOTS, "*.png"))):
        rid = os.path.basename(p)[:-4]
        rj = os.path.join(RUNS, rid, "render_v2.json")
        if not os.path.exists(rj):
            continue
        base = json.load(open(rj, encoding="utf-8"))
        m = analyze_png(open(p, "rb").read())
        base.update(m)
        rows.append(base)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=KEYS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(f"✅ 刷新 {OUT}：{len(rows)} 行")
    miss = [r["run_id"] for r in rows if r.get("nonbg_brightness_mean") is None]
    print("缺指标的:", miss)


if __name__ == "__main__":
    main()
