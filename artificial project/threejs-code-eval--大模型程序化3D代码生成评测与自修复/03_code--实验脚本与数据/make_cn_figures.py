# -*- coding: utf-8 -*-
"""make_cn_figures.py —— 生成 2 张中文对比图表（数据全部来自 results.csv / meta.json 真实结果）。

图 1：各难度层 × 三组的完整度得分均值（95% CI 误差棒）
图 2：11 项静态检查项 × 三组的通过率热力图
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CSV = os.path.join(HERE, "results", "results.csv")
RUNS = os.path.join(HERE, "runs")
OUTDIR = os.path.join(ROOT, "04_analysis--统计分析与图表")

FONT_PATH = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
font_manager.fontManager.addfont(FONT_PATH)
plt.rcParams["font.family"] = "WenQuanYi Zen Hei"
plt.rcParams["axes.unicode_minus"] = False

GROUP_CN = {"A": "A 组｜直出", "B": "B 组｜结构化蓝图", "C": "C 组｜自修复闭环"}
LEVEL_CN = {"L1": "L1 基础几何", "L2": "L2 真实比例物体", "L3": "L3 综合多要素"}

CHECK_CN = {
    "C1_extract_js": "C1 提取 JS",
    "C2_syntax_node_check": "C2 语法(node --check)",
    "C3_renderer": "C3 渲染器",
    "C4_camera": "C4 相机",
    "C5_light": "C5 光源",
    "C6_animate_loop": "C6 渲染循环",
    "C7_mesh_count": "C7 网格数量达标",
    "C8_material": "C8 材质",
    "C9_no_deprecated_api": "C9 无废弃 API",
    "C10_camera_lookat": "C10 相机朝向",
    "C11_ground_support": "C11 接地支撑",
}


def ci95(values):
    """t 分布 95% 置信区间半宽；n=1 时返回 0。"""
    values = np.asarray(values, dtype=float)
    if len(values) < 2:
        return 0.0
    se = values.std(ddof=1) / np.sqrt(len(values))
    return float(stats.t.ppf(0.975, len(values) - 1) * se)


def load_checks():
    """从各 run 的 meta.json 读取 11 项检查结果（与 results.csv 已核对得分一致）。"""
    data = {}
    for run_id in sorted(os.listdir(RUNS)):
        p = os.path.join(RUNS, run_id, "meta.json")
        if not os.path.exists(p):
            continue
        with open(p, encoding="utf-8") as f:
            meta = json.load(f)
        checks = ((meta.get("final_result") or {}).get("checks")) or {}
        data[run_id] = {"group": meta.get("group"), "checks": checks}
    return data


def fig1_scores(df):
    levels = ["L1", "L2", "L3"]
    groups = ["A", "B", "C"]
    colors = {"A": "#4C78A8", "B": "#F58518", "C": "#54A24B"}
    x = np.arange(len(levels))
    w = 0.26
    fig, ax = plt.subplots(figsize=(9.2, 5.6), dpi=170)

    for i, g in enumerate(groups):
        means, errs, ns = [], [], []
        for lv in levels:
            v = df[(df["level"] == lv) & (df["group"] == g)]["完整度得分"].values
            means.append(v.mean() if len(v) else np.nan)
            errs.append(ci95(v))
            ns.append(len(v))
        pos = x + (i - 1) * w
        bars = ax.bar(pos, means, w, label=GROUP_CN[g], color=colors[g],
                      edgecolor="white", linewidth=0.8, yerr=errs, capsize=4,
                      error_kw={"elinewidth": 1.2, "ecolor": "#444"})
        for p, m, e, n in zip(pos, means, errs, ns):
            ax.text(p, min(m + e + 1.2, 103.5), f"{m:.1f}", ha="center", va="bottom",
                    fontsize=9.5, color="#222")
            ax.text(p, 2.5, f"n={n}", ha="center", va="bottom", fontsize=8, color="white")

    ax.set_xticks(x)
    ax.set_xticklabels([LEVEL_CN[l] for l in levels], fontsize=11)
    ax.set_ylabel("静态完整度得分（0–100）", fontsize=11)
    ax.set_ylim(0, 108)
    ax.set_title("图 1｜三组模式在各难度层的完整度得分对比（均值 ± 95% CI，每格 n=3）",
                 fontsize=13, pad=12)
    ax.grid(axis="y", linestyle="--", alpha=0.35)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=10, ncol=3, loc="lower center",
              bbox_to_anchor=(0.5, -0.24))
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.text(0.5, 0.015, "数据来源：results.csv（27 个真实场景，node --check + 11 项静态检查）；"
                         "视觉质量未实测，见报告", ha="center", fontsize=8.5, color="#666")

    out = os.path.join(OUTDIR, "fig_cn1_score_by_level_group.png")
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("✅", out)


def fig2_checks(df, checks_data):
    groups = ["A", "B", "C"]
    keys = list(CHECK_CN.keys())
    mat = np.zeros((len(keys), len(groups)))
    for j, g in enumerate(groups):
        ids = [r for r, v in checks_data.items() if v["group"] == g]
        for i, k in enumerate(keys):
            passed = sum(1 for r in ids if checks_data[r]["checks"].get(k))
            mat[i, j] = passed / len(ids) * 100 if ids else np.nan

    fig, ax = plt.subplots(figsize=(7.6, 6.6), dpi=170)
    im = ax.imshow(mat, cmap="RdYlGn", vmin=40, vmax=100, aspect="auto")
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([GROUP_CN[g] for g in groups], fontsize=10.5)
    ax.set_yticks(range(len(keys)))
    ax.set_yticklabels([CHECK_CN[k] for k in keys], fontsize=10)
    for i in range(len(keys)):
        for j in range(len(groups)):
            v = mat[i, j]
            ax.text(j, i, f"{v:.0f}%", ha="center", va="center", fontsize=11,
                    fontweight="bold",
                    color="white" if v >= 88 else "#1a1a1a")
    cb = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.03)
    cb.set_label("通过率（%，每格 n=9）", fontsize=10)
    ax.set_title("图 2｜11 项静态检查在各组中的通过率", fontsize=13, pad=12)
    ax.set_xticks(np.arange(-0.5, len(groups), 1), minor=True)
    ax.set_yticks(np.arange(-0.5, len(keys), 1), minor=True)
    ax.grid(which="minor", color="white", linewidth=2)
    ax.tick_params(which="minor", length=0)
    fig.text(0.5, 0.01, "数据来源：27 个 run 的 meta.json 检查明细（与 results.csv 得分逐一核对一致）",
             ha="center", fontsize=8.5, color="#666")

    out = os.path.join(OUTDIR, "fig_cn2_check_passrate_heatmap.png")
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("✅", out)


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    df = pd.read_csv(CSV)
    checks_data = load_checks()
    print(f"读取 {len(df)} 条结果 / {len(checks_data)} 个 meta")
    fig1_scores(df)
    fig2_checks(df, checks_data)


if __name__ == "__main__":
    main()
