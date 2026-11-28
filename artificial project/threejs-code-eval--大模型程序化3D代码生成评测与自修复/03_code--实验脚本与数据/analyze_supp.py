# -*- coding: utf-8 -*-
"""补充分析：缺陷类别归因、检查器盲区量化、分组人工缺陷率检验、曝光分层统计。
输出: results/supp_stats.json, results/fig10_defect_coverage.png, results/fig11_brightness_by_level.png
所有数字均由 results/ 下真实数据计算得出。
"""
import csv, json, os
import numpy as np
from scipy import stats as sps
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")

# 中文字体
for f in font_manager.findSystemFonts():
    if "wqy" in f.lower() or "zenhei" in f.lower():
        font_manager.fontManager.addfont(f)
plt.rcParams["font.family"] = ["WenQuanYi Zen Hei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False

rows = list(csv.DictReader(open(os.path.join(RES, "summary_runs.csv"), encoding="utf-8-sig")))
review = {r["run_id"]: r for r in csv.DictReader(open(os.path.join(RES, "visual_review.csv"), encoding="utf-8-sig"))}
render = {r["run_id"]: r for r in json.load(open(os.path.join(RES, "render_all.json"), encoding="utf-8"))}

# 人工缺陷主类别映射（依据 visual_review.csv 的“主要视觉缺陷”字段，人工归因）
CAT = {
    "L1-2_A": "构图/主体可见性",
    "L1-3_A": "曝光不足",
    "L2-1_B": "曝光过度/阴影生硬",
    "L2-2_B": "几何关系(穿模/未闭合)",
    "L2-3_A": "几何关系(穿模/悬浮)",
    "L2-3_B": "几何关系(穿模/悬浮)",
    "L2-3_C": "几何关系(穿模/悬浮)",
    "L3-1_A": "曝光不足",
    "L3-1_B": "曝光不足",
    "L3-1_C": "曝光不足",
    "L3-2_A": "构图/主体可见性",
    "L3-2_B": "曝光不足",
    "L3-2_C": "曝光不足",
    "L3-3_C": "构图/异物突兀",
}
def is_bad(rid):
    return review[rid]["人工判级"] == "需修"

bad_ids = [r["run_id"] for r in rows if is_bad(r["run_id"])]
assert set(bad_ids) == set(CAT), (set(bad_ids) ^ set(CAT))

# 1) 缺陷类别统计 + 11 项静态检查覆盖情况（人工判定覆盖关系）
COVER = {
    "曝光不足": "未覆盖(11项检查无光度/亮度阈值)",
    "曝光过度/阴影生硬": "未覆盖",
    "几何关系(穿模/未闭合)": "部分覆盖(C11 仅查接地, 不查物体间穿模)",
    "几何关系(穿模/悬浮)": "部分覆盖(C11 仅查接地, 不查物体间悬浮)",
    "构图/主体可见性": "未覆盖(C4/C10 仅查相机存在与朝向)",
    "构图/异物突兀": "未覆盖",
}
cat_counts = {}
for rid, c in CAT.items():
    cat_counts.setdefault(c, {"n": 0, "covered_by": COVER[c], "runs": []})
    cat_counts[c]["n"] += 1
    cat_counts[c]["runs"].append(rid)

# 2) 缺陷类别 vs 组
cat_by_group = {}
for rid, c in CAT.items():
    g = rid[-1]
    cat_by_group.setdefault(g, {}).setdefault(c, 0)
    cat_by_group[g][c] += 1

# 3) 分组人工缺陷率 Fisher 精确检验
def nd(g):
    ids = [r["run_id"] for r in rows if r["group"] == g]
    return sum(1 for i in ids if is_bad(i)), len(ids)
fisher = {}
pairs = [("A", "B"), ("A", "C"), ("B", "C")]
for a, b in pairs:
    ka, na = nd(a); kb, nb = nd(b)
    tab = [[ka, na - ka], [kb, nb - kb]]
    p = sps.fisher_exact(tab)[1]
    fisher[f"{a}_vs_{b}"] = {"defect_%s" % a: [ka, na], "defect_%s" % b: [kb, nb],
                             "rate_diff": round(ka / na - kb / nb, 4), "fisher_p": round(float(p), 4)}

# 4) 静态满分但人工仍需修（假阴性/误放行），按组
fp_ids = [r["run_id"] for r in rows if float(r["score"]) == 100.0 and is_bad(r["run_id"])]
fn_ids = [r["run_id"] for r in rows if float(r["score"]) < 100.0 and not is_bad(r["run_id"])]
tp_ids = [r["run_id"] for r in rows if float(r["score"]) < 100.0 and is_bad(r["run_id"])]
tn_ids = [r["run_id"] for r in rows if float(r["score"]) == 100.0 and not is_bad(r["run_id"])]
blind = {
    "TP": tp_ids, "FP": fp_ids, "FN": fn_ids, "TN": tn_ids,
    "FP_rate_static_full": round(len(fp_ids) / max(1, len(fp_ids) + len(tn_ids)), 4),
    "FP_cats": {c: sum(1 for i in fp_ids if CAT.get(i) == c) for c in set(CAT.values())},
}

# 5) 曝光分层统计（亮度均值）
def bright(r): return float(render[r["run_id"]]["brightness_mean"])
lv = {}
for L in ["L1", "L2", "L3"]:
    v = [bright(r) for r in rows if r["level"] == L]
    lv[L] = {"mean": round(float(np.mean(v)), 2), "sd": round(float(np.std(v, ddof=1)), 2),
             "min": round(min(v), 2), "max": round(max(v), 2),
             "n_dark_lt25": sum(1 for x in v if x < 25), "n": len(v)}
# L3 沉浸式夜景 vs 其他
l3 = [bright(r) for r in rows if r["level"] == "L3"]
l12 = [bright(r) for r in rows if r["level"] in ("L1", "L2")]
mw = sps.mannwhitneyu(l3, l12, alternative="less")
dark_tab = [[sum(1 for r in rows if bright(r) < 25 and is_bad(r["run_id"])),
            sum(1 for r in rows if bright(r) < 25 and not is_bad(r["run_id"]))],
           [sum(1 for r in rows if bright(r) >= 25 and is_bad(r["run_id"])),
            sum(1 for r in rows if bright(r) >= 25 and not is_bad(r["run_id"]))]]
dark_vs_defect = sps.fisher_exact([[sum(1 for r in rows if bright(r) < 25 and is_bad(r["run_id"])) ,
                                   sum(1 for r in rows if bright(r) < 25 and not is_bad(r["run_id"]))],
                                  [sum(1 for r in rows if bright(r) >= 25 and is_bad(r["run_id"])),
                                   sum(1 for r in rows if bright(r) >= 25 and not is_bad(r["run_id"]))]])

# 6) 检查器依赖的“网格量估计”噪声：raw vs 展开估计
mesh_noise = []
for r in rows:
    raw = float(r["mesh_estimate_raw"]); est = float(r["mesh_estimate"])
    if r["loops_unknown_iters"] == "True" or raw != est:
        mesh_noise.append({"run_id": r["run_id"], "raw": raw, "expanded": est,
                           "loops_unknown_iters": r["loops_unknown_iters"] == "True"})
mesh_noise_ratio = round(len(mesh_noise) / len(rows), 4)

# 7) C 组 token 溢价
tok = {g: float(np.mean([float(r["tokens_total"]) for r in rows if r["group"] == g])) for g in "ABC"}
tok_prem = {"B_vs_A": round(tok["B"] / tok["A"], 2), "C_vs_A": round(tok["C"] / tok["A"], 2)}

out = {
    "n_runs": len(rows),
    "human_defect_runs": len(bad_ids),
    "defect_categories": cat_counts,
    "defect_by_group": cat_by_group,
    "fisher_human_defect": fisher,
    "checker_blindspot": blind,
    "brightness_by_level": lv,
    "L3_vs_L1L2_brightness_mannwhitney": {"U": float(mw[0]), "p": float(mw[1])},
    "dark25_vs_defect_fisher": {"table": dark_tab, "p": float(dark_vs_defect[1])},
    "mesh_estimate_noise": {"n_uncertain": len(mesh_noise), "ratio": mesh_noise_ratio, "items": mesh_noise},
    "token_premium": {"mean_tokens": {g: round(tok[g], 1) for g in tok}, "ratio": tok_prem},
}
json.dump(out, open(os.path.join(RES, "supp_stats.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps({k: out[k] for k in ["fisher_human_defect", "brightness_by_level",
                                     "L3_vs_L1L2_brightness_mannwhitney", "dark25_vs_defect_fisher",
                                     "mesh_estimate_noise", "token_premium"]}, ensure_ascii=False, indent=1))
print("缺陷类别:", {k: v["n"] for k, v in cat_counts.items()})
print("FP(静态满分但需修) =", len(fp_ids), fp_ids)

# ---- 图10：缺陷类别数量 + 检查器覆盖状态 ----
cats = sorted(cat_counts, key=lambda c: -cat_counts[c]["n"])
fig, ax = plt.subplots(figsize=(8.6, 4.4), dpi=170)
colors = ["#c0392b" if "未覆盖" in cat_counts[c]["covered_by"] else "#e67e22" for c in cats]
bars = ax.barh(range(len(cats)), [cat_counts[c]["n"] for c in cats], color=colors)
ax.set_yticks(range(len(cats)))
ax.set_yticklabels([c + "\n(" + cat_counts[c]["covered_by"].split("(")[0] + ")" for c in cats], fontsize=9)
ax.invert_yaxis()
for b, c in zip(bars, cats):
    ax.text(b.get_width() + 0.08, b.get_y() + b.get_height() / 2, str(cat_counts[c]["n"]), va="center", fontsize=10)
ax.set_xlabel("需修 run 数（共 %d/27）" % len(bad_ids))
ax.set_title("图10 人工判定缺陷类别分布与 11 项静态检查的覆盖状态", fontsize=12)
ax.set_xlim(0, max(cat_counts[c]["n"] for c in cats) + 1.2)
ax.grid(axis="x", ls=":", alpha=.5)
fig.tight_layout()
fig.savefig(os.path.join(RES, "fig10_defect_coverage.png"))
print("saved fig10")

# ---- 图11：按任务级别的亮度分布与曝光安全带 ----
task_ids = [r["task_id"] for r in rows if r["group"] == "A"]
min_b = min(bright(r) for r in rows)
fig, ax = plt.subplots(figsize=(9.2, 4.8), dpi=170)
ax.axhspan(25, 185, color="#2ecc71", alpha=.10, zorder=0)
ax.axhline(25, color="#7f8c8d", ls="--", lw=1, zorder=1)
ax.axhline(185, color="#7f8c8d", ls="--", lw=1, zorder=1)
for i, g in enumerate("ABC"):
    xs, ys = [], []
    for j, r in enumerate(rows):
        if r["group"] == g:
            xs.append(task_ids.index(r["task_id"]) + (i - 1) * 0.26)
            ys.append(max(bright(r), min_b / 1.3))
    ax.scatter(xs, ys, s=52, marker=["o", "s", "^"][i], label=f"{g} 组", alpha=.9,
               color=["#1f77b4", "#2ca02c", "#d62728"][i], edgecolor="k", linewidth=.4, zorder=3)
ax.set_xlim(-0.6, len(task_ids) - 0.25)
ax.set_ylim(min_b / 1.6, 300)
ax.set_yscale("log")
ax.set_yticks([5, 10, 25, 50, 100, 185, 250])
ax.set_yticklabels(["5", "10", "25", "50", "100", "185", "250"])
ax.set_xticks(range(len(task_ids)))
ax.set_xticklabels(task_ids, rotation=40, fontsize=8)
ax.set_ylabel("渲染平均亮度（0~255，对数轴）")
ax.set_title("图11 27 个 run 的平均亮度分布（按任务对齐；绿色带 = 经验曝光安全区 25~185）", fontsize=11)
ax.text(len(task_ids) - 0.3, 27.5, "下限 25（欠曝警戒）→", fontsize=8, color="#555", ha="right")
ax.text(len(task_ids) - 0.3, 200, "上限 185（过曝警戒）→", fontsize=8, color="#555", ha="right")
ax.legend(fontsize=8, loc="upper left", bbox_to_anchor=(0.0, 1.0), framealpha=.9)
ax.grid(axis="y", ls=":", alpha=.4, zorder=0)
fig.tight_layout()
fig.savefig(os.path.join(RES, "fig11_brightness_by_level.png"))
print("saved fig11")
