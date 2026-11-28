# -*- coding: utf-8 -*-
"""analyze_final.py —— 汇总三组实验的全部统计证据，输出 results/final_stats.json 与 fig9。

严格只读既有原始产物（summary_runs.csv / render_all.json / repair_rounds.csv / visual_review.csv），
不臆造任何数值。所有区间由 bootstrap 重采样计算。
"""
import csv
import json
import os
import random
from collections import Counter, defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager
from scipy import stats as sps

for cand in ["WenQuanYi Zen Hei", "Noto Sans CJK SC", "SimHei"]:
    if any(cand in f.name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [cand]
        break
plt.rcParams["axes.unicode_minus"] = False

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
random.seed(20240601)
np.random.seed(20240601)

rows = list(csv.DictReader(open(os.path.join(RES, "summary_runs.csv"), encoding="utf-8-sig")))
render = {x["run_id"]: x for x in json.load(open(os.path.join(RES, "render_all.json"), encoding="utf-8"))}
rev = {r["run_id"]: r for r in csv.DictReader(open(os.path.join(RES, "visual_review.csv"), encoding="utf-8-sig"))}
repair = list(csv.DictReader(open(os.path.join(RES, "repair_rounds.csv"), encoding="utf-8-sig")))

# ---------- 基础整理 ----------
for r in rows:
    r["score"] = float(r["score"])
    r["n_pass"] = int(r["n_pass"])
    r["tokens"] = int(r["tokens_total"])
    r["wall"] = float(r["wall_s"])
    r["fails"] = [x for x in r["fails"].split("|") if x]
    v = render[r["run_id"]]
    r["fps"] = v["fps"]
    r["nonbg"] = v["nonbg_ratio"]
    r["bright"] = v["brightness_mean"]
    r["hue"] = v["distinct_hue_bins"]
    r["err"] = v["error_count"]


def boot_ci(xs, fn=np.mean, n=5000, lo=2.5, hi=97.5):
    xs = np.asarray(xs, dtype=float)
    if len(xs) < 2:
        return [round(float(fn(xs)), 3)] * 2
    idx = np.random.randint(0, len(xs), size=(n, len(xs)))
    vals = np.array([fn(xs[i]) for i in idx])
    return [round(float(np.percentile(vals, lo)), 3), round(float(np.percentile(vals, hi)), 3)]


def agg(sub, key, nd=2):
    vals = [s[key] for s in sub]
    return {"mean": round(float(np.mean(vals)), nd), "sd": round(float(np.std(vals, ddof=1)), nd) if len(vals) > 1 else 0.0,
            "min": round(float(min(vals)), nd), "max": round(float(max(vals)), nd), "ci95": boot_ci(vals)}


out = {"n_runs": len(rows)}

# ---------- 1. 分组 × 指标 ----------
by_group = {}
for g in "ABC":
    sub = [r for r in rows if r["group"] == g]
    by_group[g] = {
        "n": len(sub),
        "score": agg(sub, "score"),
        "n_pass": agg(sub, "n_pass"),
        "tokens": agg(sub, "tokens", 0),
        "wall_s": agg(sub, "wall", 1),
        "fps": agg(sub, "fps", 1),
        "nonbg": agg(sub, "nonbg", 3),
        "bright": agg(sub, "bright", 1),
        "hue": agg(sub, "hue", 2),
        "full_pass_rate": round(100 * sum(1 for s in sub if s["n_pass"] == 11) / len(sub), 2),
        "syntax_pass_rate": round(100 * sum(1 for s in sub if s["syntax_ok"] == "True") / len(sub), 2),
        "render_error_total": sum(s["err"] for s in sub),
        "tokens_per_score_point": round(sum(s["tokens"] for s in sub) / sum(s["score"] for s in sub), 1),
    }
out["by_group"] = by_group

# ---------- 2. 分层 × 分组得分 ----------
lvl = {}
for lv in ["L1", "L2", "L3"]:
    lvl[lv] = {}
    for g in "ABC":
        sub = [r for r in rows if r["level"] == lv and r["group"] == g]
        lvl[lv][g] = round(float(np.mean([s["score"] for s in sub])), 2)
    lvl[lv]["mean"] = round(float(np.mean([r["score"] for r in rows if r["level"] == lv])), 2)
out["by_level_score"] = lvl

# ---------- 3. 失败项频次（最终轮）与 C 组逐轮 ----------
fail_final = defaultdict(Counter)
for r in rows:
    for f in r["fails"]:
        fail_final[r["group"]][f] += 1
out["fail_count_final"] = {g: dict(c) for g, c in sorted(fail_final.items())}

round_fail = defaultdict(Counter)
round_score = defaultdict(list)
ctrace = {}
for x in repair:
    key = (x["run_id"], int(x["round"]))
    round_score[int(x["round"])].append(float(x["score"]))
    for f in [y for y in x["fails"].split("|") if y]:
        round_fail[int(x["round"])][f] += 1
    ctrace.setdefault(x["run_id"], []).append(
        {"round": int(x["round"]), "score": float(x["score"]), "n_pass": int(x["n_pass"]),
         "fails": [y for y in x["fails"].split("|") if y]})
out["c_round"] = {
    "mean_score_by_round": {k: round(float(np.mean(v)), 2) for k, v in sorted(round_score.items())},
    "fail_count_by_round": {k: dict(v) for k, v in sorted(round_fail.items())},
    "per_task_trace": ctrace,
}

# ---------- 4. 检查器 vs 人工 ----------
lab = []
for r in rows:
    rv = rev[r["run_id"]]
    grade = rv["人工判级"]
    human_defect = 0 if (grade.startswith("可用") or grade == "轻微缺陷") else 1
    lab.append({"run_id": r["run_id"], "group": r["group"], "level": r["level"],
                "score": r["score"], "bright": r["bright"], "nonbg": r["nonbg"], "fps": r["fps"],
                "human_defect": human_defect, "grade": grade, "note": rv["主要视觉缺陷"]})

static_full = [x["score"] >= 99.99 for x in lab]
human_bad = [bool(x["human_defect"]) for x in lab]
tp = sum(1 for s, h in zip(static_full, human_bad) if not s and h)          # 检查器判坏 + 人工判坏
fn = sum(1 for s, h in zip(static_full, human_bad) if not s and not h)
fp = sum(1 for s, h in zip(static_full, human_bad) if s and h)
tn = sum(1 for s, h in zip(static_full, human_bad) if s and not h)
n = len(lab)
po = (tp + tn) / n
pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / (n ** 2)
kappa = (po - pe) / (1 - pe)
out["checker_vs_human"] = {
    "n": n,
    "confusion": {"检查器未满分_人工需修(TP)": tp, "检查器满分_人工需修(FN,漏检)": fp,
                  "检查器未满分_人工可用(FP,误报)": fn, "检查器满分_人工可用(TN)": tn},
    "agreement": round(po, 3),
    "kappa": round(kappa, 3),
    "checker_recall_on_defect": round(tp / (tp + fp), 3),
    "checker_precision": round(tp / (tp + fn), 3) if (tp + fn) else None,
    "miss_rate": round(fp / (fp + tn), 3),
    "human_defect_total": tp + fp,
}
# 亮度 / 非背景占比与人工缺陷的相关（point-biserial）
pb = {}
for key in ["bright", "nonbg", "score", "fps"]:
    xs = np.array([x[key] for x in lab], dtype=float)
    ys = np.array([x["human_defect"] for x in lab], dtype=float)
    r_pb = float(np.corrcoef(xs, ys)[0, 1])
    rho, p = sps.spearmanr(xs, ys)
    pb[key] = {"point_biserial_r": round(r_pb, 3), "spearman_rho": round(float(rho), 3), "p": round(float(p), 4)}
out["visual_vs_defect"] = pb
# 极暗/过曝样本
out["exposure_extremes"] = {
    "dark_below_25": sorted([x["run_id"] for x in lab if x["bright"] < 25]),
    "over_bright_above_185": sorted([x["run_id"] for x in lab if x["bright"] > 185]),
}
out["human_defect_by_group"] = {g: [sum(x["human_defect"] for x in lab if x["group"] == g), 9] for g in "ABC"}
out["human_defect_by_level"] = {lv: [sum(x["human_defect"] for x in lab if x["level"] == lv), 9] for lv in ["L1", "L2", "L3"]}

# ---------- 5. 假设检验汇总（真实运行 scipy） ----------
idx = {r["task_id"]: r for r in rows}
tasks = sorted({r["task_id"] for r in rows})
pair = {g: {r["task_id"]: r for r in rows if r["group"] == g} for g in "ABC"}


def paired(a, b, key="score"):
    A = np.array([pair[a][t][key] for t in tasks], dtype=float)
    B = np.array([pair[b][t][key] for t in tasks], dtype=float)
    d = A - B
    nz = d[d != 0]
    p = float(sps.wilcoxon(nz).pvalue) if len(nz) >= 1 else 1.0
    dz = float(np.mean(d) / np.std(d, ddof=1)) if np.std(d, ddof=1) > 0 else 0.0
    return {"mean_diff": round(float(np.mean(d)), 3), "sd_diff": round(float(np.std(d, ddof=1)), 3),
            "cohen_dz": round(dz, 3), "n_nonzero": int(len(nz)), "wilcoxon_p": round(p, 4)}


out["paired"] = {"A_vs_B": paired("A", "B"), "A_vs_C": paired("A", "C"), "B_vs_C": paired("B", "C")}

# C 组逐轮（进阶式携带：未触发修复的任务沿用前轮分数）
r0 = {t: float(pair["C"][t]["score_r0"] or pair["C"][t]["score"]) for t in tasks}
final = {t: float(pair["C"][t]["score"]) for t in tasks}
step1 = {}
for t in tasks:
    seq = ctrace.get(f"{t}_C", [])
    step1[t] = seq[0]["score"]
    for s in seq:
        step1[t] = s["score"] if s["round"] == 1 else step1[t]
    if len(seq) == 1:      # 未触发修复，沿用第 0 轮
        step1[t] = seq[0]["score"]
d1 = np.array([step1[t] - r0[t] for t in tasks])
d2 = np.array([final[t] - step1[t] for t in tasks])
nz1 = d1[d1 != 0]
nz2 = d2[d2 != 0]
out["c_round_gain"] = {
    "r0_mean": round(float(np.mean([r0[t] for t in tasks])), 2),
    "r1_mean": round(float(np.mean([step1[t] for t in tasks])), 2),
    "r2_mean": round(float(np.mean([final[t] for t in tasks])), 2),
    "gain_r1": {"mean": round(float(d1.mean()), 3), "n_triggered": int((d1 != 0).sum()),
                "wilcoxon_p": round(float(sps.wilcoxon(nz1).pvalue), 4) if len(nz1) > 1 else 1.0},
    "gain_r2": {"mean": round(float(d2.mean()), 3), "n_triggered": int((d2 != 0).sum()),
                "wilcoxon_p": round(float(sps.wilcoxon(nz2).pvalue), 4) if len(nz2) > 1 else 1.0},
    "first_round_share": round(float(max(d1.max(), 0) / max(d1.max() + d2.max(), 1e-9)), 3),
}

# 语法通过率 Fisher（三组均 100%，记录实际计算值）
tab = [[sum(1 for s in rows if s["group"] == a and s["syntax_ok"] == "True"),
        sum(1 for s in rows if s["group"] == a and s["syntax_ok"] != "True")] for a in "AC"]
orr, p = sps.fisher_exact(tab)
out["fisher_syntax_AC"] = {"table": tab, "odds_ratio": None if np.isnan(orr) else round(float(orr), 3), "p": round(float(p), 4)}

# ---------- 6. 成本 ----------
out["cost"] = {g: {"tokens_total": sum(r["tokens"] for r in rows if r["group"] == g),
                   "wall_total_s": round(sum(r["wall"] for r in rows if r["group"] == g), 1),
                   "score_per_1k_tokens": round(sum(r["score"] for r in rows if r["group"] == g) /
                                                (sum(r["tokens"] for r in rows if r["group"] == g) / 1000), 2)}
               for g in "ABC"}
out["cost"]["grand_total_tokens"] = sum(r["tokens"] for r in rows)
out["cost"]["grand_total_wall_s"] = round(sum(r["wall"] for r in rows), 1)

json.dump(out, open(os.path.join(RES, "final_stats.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps({k: out[k] for k in ["checker_vs_human", "visual_vs_defect", "paired", "c_round_gain"]},
                 ensure_ascii=False, indent=2))

# ---------- 图 9：静态得分 vs 亮度，标注人工缺陷 ----------
fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.9), dpi=150, gridspec_kw={"width_ratios": [1.15, 1]})
ax = axes[0]
colors = {"A": "#4C72B0", "B": "#DD8452", "C": "#55A868"}
for x in lab:
    ax.scatter(x["score"], x["bright"], s=74 if x["human_defect"] else 58,
               marker="X" if x["human_defect"] else "o",
               c=colors[x["group"]], edgecolors="k" if x["human_defect"] else "none",
               linewidths=0.8, alpha=0.85, zorder=3)
ax.axhspan(25, 185, color="#cfe8cf", alpha=0.45, zorder=0)
ax.axhline(25, ls=":", c="gray", lw=1)
ax.axhline(185, ls=":", c="gray", lw=1)
ax.set_xlim(70, 104)
ax.set_xlabel("静态检查器完整度得分")
ax.set_ylabel("截图平均亮度（0–255）")
ax.set_title("静态满分 ≠ 视觉可用：得分与亮度分布")
ax.text(70.6, 27, "经验可用曝光带 25–185", fontsize=8, color="#2f6b2f")
from matplotlib.lines import Line2D
legend_items = [Line2D([], [], marker="o", ls="", c=colors[g], label=f"{g} 组·人工判可用") for g in "ABC"]
legend_items += [Line2D([], [], marker="X", ls="", c="#777", markeredgecolor="k", label="人工判需修（缺陷）")]
ax.legend(handles=legend_items, fontsize=8, loc="lower right", framealpha=0.92)
ax.grid(alpha=0.25)

ax = axes[1]
cats = ["检查器漏检\n(满分但需修)", "检查器命中\n(未满分且需修)", "误报\n(未满分但可用)", "一致通过"]
vals = [fp, tp, fn, tn]
bars = ax.bar(range(4), vals, color=["#C44E52", "#55A868", "#DD8452", "#4C72B0"], width=0.62)
for i, v in enumerate(vals):
    ax.text(i, v + 0.5, f"{v}（{v / n:.0%}）", ha="center", fontsize=9)
ax.set_xticks(range(4)); ax.set_xticklabels(cats, fontsize=8.5)
ax.set_ylim(0, max(vals) + 4.5)
ax.set_ylabel("场景数（n=27）")
ax.set_title(f"检查器缺陷召回率 {tp / (tp + fp):.1%}；κ={kappa:.2f}")
ax.grid(axis="y", alpha=0.25)

fig.tight_layout()
fig.savefig(os.path.join(RES, "fig9_score_vs_brightness.png"))
print("saved fig9")
