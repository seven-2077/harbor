# -*- coding: utf-8 -*-
"""analyze2.py —— 第二阶段统计：显著性检验、效应量、渲染代理视觉指标、成本-效果分析。

全部数据来自 results/summary_runs.csv、results/repair_rounds.csv、results/render_all.json，
不构造任何数值。输出：
  results/stats_tests.json        显著性检验 + 效应量 + 视觉代理指标通过率
  results/fig6_visual_proxy.png   静态得分 vs 渲染代理视觉指标（非背景占比 / 平均亮度）
  results/fig7_cost_effect.png    token 成本 vs 完备性得分（含帕累托前沿）
"""
import json
import os
import csv
import itertools
from collections import defaultdict

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from scipy import stats  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")

for cand in ["WenQuanYi Zen Hei", "Noto Sans CJK SC", "SimHei", "Source Han Sans SC"]:
    if any(cand in f.name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [cand]
        break
plt.rcParams["axes.unicode_minus"] = False

LEVELS = ["L1", "L2", "L3"]
GROUPS = ["A", "B", "C"]


def load():
    rows = list(csv.DictReader(open(os.path.join(RES, "summary_runs.csv"), encoding="utf-8-sig")))
    for r in rows:
        r["score"] = float(r["score"])
        r["n_pass"] = int(r["n_pass"])
        r["tokens_total"] = int(r["tokens_total"] or 0)
        r["wall_s"] = float(r["wall_s"] or 0)
    render = {x["run_id"]: x for x in json.load(open(os.path.join(RES, "render_all.json"), encoding="utf-8"))}
    rounds = list(csv.DictReader(open(os.path.join(RES, "repair_rounds.csv"), encoding="utf-8-sig")))
    return rows, render, rounds


def paired_effects(a, b):
    """配对均值差、Cohen's d(z) 与 Wilcoxon 检验。a、b 为等长配对序列。"""
    d = np.array(a, dtype=float) - np.array(b, dtype=float)
    mean_d = float(d.mean())
    sd = float(d.std(ddof=1)) if len(d) > 1 else 0.0
    dz = float(mean_d / sd) if sd > 0 else 0.0
    nz = int((d != 0).sum())
    if nz == 0:
        p = 1.0
    else:
        try:
            p = float(stats.wilcoxon(a, b, zero_method="wilcox", alternative="two-sided").pvalue)
        except ValueError:
            p = 1.0
    return {"mean_diff": round(mean_d, 3), "sd_diff": round(sd, 3),
            "cohen_dz": round(dz, 3), "n_nonzero_pairs": nz, "wilcoxon_p": round(p, 4)}


def main():
    rows, render, rounds = load()
    by_task_group = {(r["task_id"], r["group"]): r for r in rows}
    tasks = sorted({r["task_id"] for r in rows})

    # ---------------------------------------------------------- 1. 配对检验
    tests = {}
    for g1, g2 in itertools.combinations(GROUPS, 2):
        a = [by_task_group[(t, g1)]["score"] for t in tasks]
        b = [by_task_group[(t, g2)]["score"] for t in tasks]
        tests[f"{g1}_vs_{g2}"] = paired_effects(a, b)
    # C 初稿 vs A（检验“同 prompt 单次采样”的可变性）
    r0 = {r["task_id"]: float(r["score"]) for r in rounds if r["round"] == "0"}
    a_scores = [by_task_group[(t, "A")]["score"] for t in tasks]
    tests["A_vs_C_r0"] = paired_effects([r0[t] for t in tasks], a_scores)
    # C 逐轮增益。注意：未触发修复的 run 只有 round0 记录（检查器已全通过即提前结束），
    # 此类 run 采用“carry-forward”处理：其 r1/r2 视为等于 r0（分数不再变化），
    # 这样配对样本恒为 n=9，不会因为 n 变化造成轮均值不可比（原始“仅含实际修复样本”的
    # 轮均值见 stage1 的 stats.json: repair_curve，两者差异在报告中显式说明）。
    per_task_rounds = defaultdict(dict)
    for r in rounds:
        per_task_rounds[r["task_id"]][int(r["round"])] = float(r["score"])
    cur = {t: per_task_rounds[t][0] for t in tasks}
    r1c, r2c = {}, {}
    for t in tasks:
        seq = per_task_rounds[t]
        r1c[t] = seq.get(1, cur[t])
        r2c[t] = seq.get(2, r1c[t])
    tests["C_r1_vs_r0_carryforward"] = paired_effects([r1c[t] for t in tasks], [cur[t] for t in tasks])
    tests["C_r2_vs_r1_carryforward"] = paired_effects([r2c[t] for t in tasks], [r1c[t] for t in tasks])
    # 仅计真正触发修复的样本（子集检验，n=5/1）
    trig1 = [t for t in tasks if 1 in per_task_rounds[t]]
    tests["C_r1_vs_r0_repaired_only"] = paired_effects(
        [per_task_rounds[t][1] for t in trig1], [per_task_rounds[t][0] for t in trig1])
    trig2 = [t for t in tasks if 2 in per_task_rounds[t]]
    if trig2:
        tests["C_r2_vs_r1_repaired_only"] = paired_effects(
            [per_task_rounds[t][2] for t in trig2], [per_task_rounds[t][1] for t in trig2])
    carry = {"round0_mean_all": round(float(np.mean([cur[t] for t in tasks])), 3),
             "round1_mean_carryforward": round(float(np.mean([r1c[t] for t in tasks])), 3),
             "round2_mean_carryforward": round(float(np.mean([r2c[t] for t in tasks])), 3),
             "n_triggered_repair_r1": len(trig1), "n_triggered_repair_r2": len(trig2),
             "tasks_triggered": trig1}

    # Fisher 精确检验：语法通过率（27 条全通过 → 退化情形）
    syn = {g: [bool(by_task_group[(t, g)]["syntax_ok"] in (True, "True")) for t in tasks] for g in GROUPS}
    fisher = {}
    for g1, g2 in itertools.combinations(GROUPS, 2):
        tab = [[sum(syn[g1]), len(syn[g1]) - sum(syn[g1])],
               [sum(syn[g2]), len(syn[g2]) - sum(syn[g2])]]
        try:
            orr, p = stats.fisher_exact(tab)
        except ValueError:
            orr, p = float("nan"), float("nan")
        fisher[f"{g1}_vs_{g2}"] = {"table": tab, "odds_ratio": orr, "p": p}

    # ---------------------------------------------------------- 2. 渲染代理视觉指标
    # 判据（本报告自定，非论文标准）：曝光可接受 brightness_mean∈[25,185]；
    # 主体可见 nonbg_ratio≥0.10；色相丰富 distinct_hue_bins≥3；构图未贴边框 bbox_w<0.99 且 bbox_h<0.99
    vis = []
    for r in rows:
        m = render[r["run_id"]]
        crit = {
            "exposure_ok": 25 <= m["brightness_mean"] <= 185,
            "subject_visible": m["nonbg_ratio"] >= 0.10,
            "hue_variety": m["distinct_hue_bins"] >= 3,
            "framing_ok": m["bbox_w"] < 0.99 and m["bbox_h"] < 0.99,
        }
        vis.append({"run_id": r["run_id"], "group": r["group"], "task_id": r["task_id"],
                    "score": r["score"], "fps": m["fps"], "nonbg_ratio": m["nonbg_ratio"],
                    "brightness_mean": m["brightness_mean"],
                    "brightness_std": m["brightness_std"],
                    "distinct_hue_bins": m["distinct_hue_bins"],
                    "bbox_w": m["bbox_w"], "bbox_h": m["bbox_h"],
                    "load_s": m["load_s"], "fatal_errors": m["error_count"],
                    **crit})
    vis_by_group = {}
    for g in GROUPS:
        gv = [v for v in vis if v["group"] == g]
        vis_by_group[g] = {
            "n": len(gv),
            "exposure_ok_rate": round(sum(v["exposure_ok"] for v in gv) / len(gv) * 100, 2),
            "subject_visible_rate": round(sum(v["subject_visible"] for v in gv) / len(gv) * 100, 2),
            "hue_variety_rate": round(sum(v["hue_variety"] for v in gv) / len(gv) * 100, 2),
            "framing_ok_rate": round(sum(v["framing_ok"] for v in gv) / len(gv) * 100, 2),
            "mean_nonbg": round(float(np.mean([v["nonbg_ratio"] for v in gv])), 4),
            "mean_brightness": round(float(np.mean([v["brightness_mean"] for v in gv])), 1),
            "min_nonbg": round(min(v["nonbg_ratio"] for v in gv), 4),
            "fatal_errors_total": int(sum(v["fatal_errors"] for v in gv)),
            "fps_median": float(np.median([v["fps"] for v in gv])),
        }
    # 相关系数（静态得分 vs 渲染信号），Spearman 更稳健
    corr = {}
    for key in ["nonbg_ratio", "brightness_mean", "brightness_std", "distinct_hue_bins", "fps", "load_s"]:
        x = [v["score"] for v in vis]
        y = [v[key] for v in vis]
        corr[key] = {
            "pearson_r": round(float(stats.pearsonr(x, y)[0]), 3),
            "spearman_rho": round(float(stats.spearmanr(x, y)[0]), 3),
            "spearman_p": round(float(stats.spearmanr(x, y)[1]), 4),
        }

    # ---------------------------------------------------------- 3. 成本-效果
    cost = {g: {"avg_tokens": round(float(np.mean([r["tokens_total"] for r in rows if r["group"] == g])), 1),
                "avg_wall_s": round(float(np.mean([r["wall_s"] for r in rows if r["group"] == g])), 1),
                "tokens_per_point": None,
                "score_mean": round(float(np.mean([r["score"] for r in rows if r["group"] == g])), 3)}
            for g in GROUPS}
    for g in GROUPS:
        cost[g]["tokens_per_point"] = round(cost[g]["avg_tokens"] / max(cost[g]["score_mean"], 1e-9), 1)

    out = {"n_runs": len(rows),
           "repair_carryforward": carry,
           "paired_tests": tests,
           "fisher_syntax": fisher,
           "syntax_pass_rate": {g: round(sum(syn[g]) / len(syn[g]) * 100, 2) for g in GROUPS},
           "render_visual_proxy": {"criteria": "exposure 25<=brightness<=185; subject nonbg>=0.10; hue>=3; framing bbox<0.99",
                                   "by_group": vis_by_group, "per_run": vis},
           "render_corr_with_static_score": corr,
           "cost_effect": cost}
    with open(os.path.join(RES, "stats_tests.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)

    # ---------------------------------------------------------- 图 6：视觉代理散点
    from matplotlib.patches import Patch
    fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.8), dpi=160)
    colors = {"A": "#8ecae6", "B": "#ffb703", "C": "#fb8500"}
    rng = np.random.default_rng(7)  # 抖动仅用于消除重叠，不改变任何数值
    for ax, key, label, xspan, thr, thr_txt in [
            (axes[0], "nonbg_ratio", "非背景像素占比（主体可见度）", 0.055, 0.10, "可见度阈值 0.10"),
            (axes[1], "brightness_mean", "画面平均亮度（0-255）", 3.2, None, None)]:
        for k, g in enumerate(GROUPS):
            gv = [v for v in vis if v["group"] == g]
            xo = (k - 1) * (xspan * 0.55)          # 三组横向错开，避免同 x 值互相覆盖
            jx = rng.uniform(-xspan, xspan, len(gv)) + xo
            jy = rng.uniform(-2.2, 2.2, len(gv))
            ax.scatter([v[key] + j for v, j in zip(gv, jx)], [v["score"] + j for v, j in zip(gv, jy)],
                       s=52, alpha=0.88, color=colors[g], edgecolor="#333", lw=0.5, label=f"{g}组", zorder=3)
        ax.set_xlabel(label, fontsize=11)
        ax.set_ylabel("静态完备性得分", fontsize=11)
        ax.grid(ls=":", alpha=0.6)
        if thr is not None:
            ax.axvline(thr, ls="--", color="#666", lw=1.2, label=thr_txt, zorder=2)
    axes[1].axvspan(25, 185, color="#cfe8cf", alpha=0.45, zorder=0)
    handles, labels = axes[1].get_legend_handles_labels()
    handles.append(Patch(facecolor="#cfe8cf", alpha=0.75, label="曝光可接受区间 25~185"))
    axes[1].legend(handles=handles, fontsize=8.5, loc="lower left")
    axes[0].legend(fontsize=8.5, loc="lower left")
    p6 = os.path.join(RES, "fig6_visual_proxy.png")
    fig.savefig(p6)
    plt.close(fig)

    # ---------------------------------------------------------- 图 7：成本-效果
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(13.0, 4.9), dpi=160,
                                  gridspec_kw={"width_ratios": [1.35, 1]})
    for g in GROUPS:
        gv = [r for r in rows if r["group"] == g]
        ax.scatter([r["tokens_total"] for r in gv], [r["score"] for r in gv], s=64,
                   color=colors[g], edgecolor="#222", lw=0.5, alpha=0.9, label=f"{g}组", zorder=3)
        tx = float(np.mean([r["tokens_total"] for r in gv]))
        ty = float(np.mean([r["score"] for r in gv]))
        ax.scatter([tx], [ty], marker="X", s=210, color=colors[g], edgecolor="#111", lw=1.3, zorder=6)
        ax.annotate(f"{g}均值 ({tx:.0f}, {ty:.1f})", (tx, ty), textcoords="offset points",
                    xytext=(0, -16), ha="center", fontsize=8.6,
                    bbox=dict(fc="white", ec="none", alpha=0.75, pad=1.2), zorder=7)
    # 帕累托前沿：成本更低且得分不低 ⇒ 支配；此处如实只有 1 个非支配点
    pts = sorted([(r["tokens_total"], r["score"], r["run_id"], r["group"]) for r in rows])
    front, best = [], -1.0
    for x, y, rid, g in pts:
        if y > best:
            front.append((x, y, rid, g))
            best = y
    ax.scatter([f[0] for f in front], [f[1] for f in front], s=210, facecolor="none",
               edgecolor="#111", lw=2.2, zorder=8, label="非支配前沿点（成本↓ 且得分↑）")
    for x, y, rid, g in front:
        ax.annotate(f"{rid}\n({x} tokens, {y:.0f}分)", (x, y), textcoords="offset points",
                    xytext=(46, -34), fontsize=8.2, color="#111",
                    bbox=dict(fc="#fff3bf", ec="#111", lw=0.6, alpha=0.9, pad=1.6), zorder=9,
                    arrowprops=dict(arrowstyle="-", color="#111", lw=0.7))
    ax.set_xlabel("单场景 token 消耗（含全部修复轮次）", fontsize=11)
    ax.set_ylabel("静态完备性得分", fontsize=11)
    ax.set_title("成本-效果散点：最低成本满分由 A 组 L1-3_A 单独达成", fontsize=11.5)
    ax.grid(ls=":", alpha=0.6)
    ax.set_ylim(70, 106)
    ax.legend(fontsize=8.4, loc="lower right")

    xpos = np.arange(len(GROUPS))
    tok = [cost[g]["avg_tokens"] for g in GROUPS]
    tpp = [cost[g]["tokens_per_point"] for g in GROUPS]
    b1 = ax2.bar(xpos - 0.2, tok, width=0.4, color=[colors[g] for g in GROUPS], edgecolor="#222",
                 label="平均 token/场景")
    b2 = ax2.bar(xpos + 0.2, tpp, width=0.4, color=[colors[g] for g in GROUPS], alpha=0.45,
                 edgecolor="#222", hatch="//", label="每得分点 token")
    for b in list(b1) + list(b2):
        ax2.annotate(f"{b.get_height():.0f}", (b.get_x() + b.get_width() / 2, b.get_height()),
                     textcoords="offset points", xytext=(0, 3), ha="center", fontsize=8.6)
    ax2.set_xticks(xpos)
    ax2.set_xticklabels([f"{g}组\n得分{cost[g]['score_mean']:.1f}" for g in GROUPS], fontsize=9.5)
    ax2.set_ylabel("token 数", fontsize=11)
    ax2.set_title("成本效率：B 组最贵且效率最低（154.6 token/分）", fontsize=11.5)
    ax2.grid(axis="y", ls=":", alpha=0.6)
    ax2.legend(fontsize=8.4, loc="upper left")
    p7 = os.path.join(RES, "fig7_cost_effect.png")
    fig.tight_layout()
    fig.savefig(p7)
    plt.close(fig)

    print(json.dumps({k: out[k] for k in ["paired_tests", "render_visual_proxy", "cost_effect"]},
                     ensure_ascii=False, indent=1))
    print("figs:", p6, p7)


if __name__ == "__main__":
    main()
