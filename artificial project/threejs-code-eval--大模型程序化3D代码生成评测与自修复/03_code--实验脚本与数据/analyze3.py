# -*- coding: utf-8 -*-
"""analyze3.py —— 人工视觉复核 vs 静态检查器的一致性分析（Cohen's kappa / 混淆矩阵 / 分组缺陷率）。
输入：results/visual_review.csv（人工判级）、results/summary_runs.csv、results/render_all.json
输出：results/visual_consistency.json、results/fig8_static_vs_human.png
"""
import csv
import json
import os
from collections import Counter

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager

for cand in ["WenQuanYi Zen Hei", "Noto Sans CJK SC", "SimHei"]:
    if any(cand in f.name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [cand]
        break
plt.rcParams["axes.unicode_minus"] = False

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")

rows = {r["run_id"]: r for r in csv.DictReader(open(os.path.join(RES, "summary_runs.csv"), encoding="utf-8-sig"))}
rev = list(csv.DictReader(open(os.path.join(RES, "visual_review.csv"), encoding="utf-8-sig")))
render = {x["run_id"]: x for x in json.load(open(os.path.join(RES, "render_all.json"), encoding="utf-8"))}

# 人工标签：需修=1（视觉不可用/明显缺陷），否则 0
for r in rev:
    r["human_defect"] = 0 if r["人工判级"].startswith("可用") or r["人工判级"] == "轻微缺陷" else 1
    r["static_full"] = 1 if float(rows[r["run_id"]]["score"]) >= 99.99 else 0
    r["group"] = r["run_id"].split("_")[1]
    r["level"] = r["run_id"].split("-")[0].split("_")[0]

n = len(rev)
a = sum(1 for r in rev if r["static_full"] and not r["human_defect"])   # 都判“好”
b = sum(1 for r in rev if r["static_full"] and r["human_defect"])       # 静态满分但人工判缺陷
c = sum(1 for r in rev if (not r["static_full"]) and not r["human_defect"])
d = sum(1 for r in rev if (not r["static_full"]) and r["human_defect"])
po = (a + d) / n
pe = ((a + b) * (a + c) + (c + d) * (b + d)) / (n * n)
kappa = (po - pe) / (1 - pe) if pe != 1 else float("nan")

def rate(field, value, key="human_defect"):
    sub = [r for r in rev if r[field] == value]
    return sum(r[key] for r in sub) / len(sub), len(sub)

group_defect = {g: rate("group", g) for g in "ABC"}
level_defect = {lv: rate("level", lv) for lv in ["L1", "L2", "L3"]}
# 分组×层次：缺陷计数（满分 3）
cell = {}
for lv in ["L1", "L2", "L3"]:
    for g in "ABC":
        sub = [r for r in rev if r["level"] == lv and r["group"] == g]
        cell[f"{lv}_{g}"] = [sum(r["human_defect"] for r in sub), len(sub)]

# 视觉指标与人工缺陷的相关性（point-biserial 近似：用 Spearman 秩相关代替）
def spearman(x, y):
    rx = np.argsort(np.argsort(x))
    ry = np.argsort(np.argsort(y))
    return float(np.corrcoef(rx, ry)[0, 1])

metrics = {
    "brightness_mean": [render[r["run_id"]]["brightness_mean"] for r in rev],
    "nonbg_ratio": [render[r["run_id"]]["nonbg_ratio"] for r in rev],
    "static_score": [float(rows[r["run_id"]]["score"]) for r in rev],
}
human = [r["human_defect"] for r in rev]
corr = {k: round(spearman(v, human), 3) for k, v in metrics.items()}

out = {
    "n": n,
    "static_full_pass": {"count": a + b, "ratio": round((a + b) / n, 3)},
    "human_no_defect": {"count": a + c, "ratio": round((a + c) / n, 3)},
    "confusion": {"static_full_and_ok": a, "static_full_but_defect": b, "static_not_full_and_ok": c, "both_bad": d},
    "agreement": round(po, 3), "kappa": round(kappa, 3),
    "miss_rate_of_checker": round(b / (a + b), 3),   # 静态满分中仍有视觉缺陷的比例（漏检率）
    "group_defect_rate": {g: [round(v[0], 3), v[1]] for g, v in group_defect.items()},
    "level_defect_rate": {lv: [round(v[0], 3), v[1]] for lv, v in level_defect.items()},
    "cell_defect_count_of_3": {k: v[0] for k, v in cell.items()},
    "spearman_with_human_defect": corr,
}
json.dump(out, open(os.path.join(RES, "visual_consistency.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print(json.dumps(out, ensure_ascii=False, indent=2))

# ---- 图 8：混淆矩阵 + 分组/层次人工缺陷率 ----
fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.9), dpi=150, gridspec_kw={"width_ratios": [1, 1.35]})
ax = axes[0]
cm = np.array([[a, b], [c, d]])
im = ax.imshow(cm, cmap="Blues", vmin=0)
for (i, j), v in np.ndenumerate(cm):
    ax.text(j, i, str(v), ha="center", va="center", fontsize=15,
            color="white" if v > cm.max() * 0.6 else "#1a1a1a")
ax.set_xticks([0, 1]); ax.set_yticks([0, 1])
ax.set_xticklabels(["人工：可用", "人工：需修"])
ax.set_yticklabels(["检查器：满分", "检查器：未满分"])
ax.set_xlabel(f"一致性 {po:.2f} / κ={kappa:.2f}（n={n}）")
ax.set_title("静态检查器 vs 人工视觉判定（混淆矩阵）")

ax = axes[1]
labels, avals = [], []
for lv in ["L1", "L2", "L3"]:
    for g in "ABC":
        labels.append(f"{lv}-{g}")
        avals.append(cell[f"{lv}_{g}"][0])
x = np.arange(len(labels))
bars = ax.bar(x, avals, color=["#4C72B0", "#DD8452", "#55A868"] * 3, width=0.68)
for xi, v in zip(x, avals):
    ax.text(xi, v + 0.12, f"{v}/3", ha="center", fontsize=9)
ax.set_xticks(x); ax.set_xticklabels(labels, fontsize=9)
ax.set_ylim(0, 4.0); ax.set_ylabel("人工判定“需修”的场景数（满分 3）")
ax.axhline(1.5, ls="--", c="gray", lw=1)
ax.set_title("人工视觉缺陷分布：分层 × 实验组")
from matplotlib.patches import Patch
ax.legend(handles=[Patch(color="#4C72B0", label="A 直接生成"),
                   Patch(color="#DD8452", label="B 蓝图后代码"),
                   Patch(color="#55A868", label="C 检查器自修复")],
          fontsize=8, loc="upper left", framealpha=0.9)
ax.grid(axis="y", alpha=0.3)

fig.tight_layout()
fig.savefig(os.path.join(RES, "fig8_static_vs_human.png"))
print("saved fig8")
