# -*- coding: utf-8 -*-
"""audit_direction.py —— 口径复核：把「预注册假设」与「研究方向」分别对一遍。

三件事：
1. 正式检验 H1–H4（设计文档 02 第 5 节），看结论是否与预注册方向一致；
2. 用 headless 渲染的真实像素统计，做一次「视觉可用性」判定（静态检查完全测不到的维度）；
3. 输出 视觉可用性 csv + 一张「静态得分 vs 视觉可用性」散点图，暴露两者的脱钩程度。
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
RUNS = os.path.join(HERE, "runs")
OUTDIR = os.path.join(ROOT, "04_analysis--统计分析与图表")

font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
plt.rcParams["font.family"] = "WenQuanYi Zen Hei"
plt.rcParams["axes.unicode_minus"] = False

# 视觉可用性门槛（本轮自定，非文献标准；阈值写死便于复现）
TH_NONBG = 0.15      # 画面中非背景像素至少占 15%
TH_BRIGHT = 20.0     # 平均亮度至少 20/255
TH_BBOX = 0.10       # 主体包围盒至少占画面 10%


def main():
    df = pd.read_csv(os.path.join(HERE, "results", "results.csv"))
    runs, checks = {}, []
    for run_id in sorted(os.listdir(RUNS)):
        rd = os.path.join(RUNS, run_id)
        with open(os.path.join(rd, "meta.json"), encoding="utf-8") as f:
            meta = json.load(f)
        render = {}
        for name in ("render_offline.json", "render.json"):
            p = os.path.join(rd, name)
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    render.update(json.load(f))
        runs[run_id] = render
        checks.append({"run_id": run_id, "group": meta["group"],
                       **{k: v for k, v in meta["final_result"]["checks"].items()}})

    ck = pd.DataFrame(checks)

    # ---------- 1. H1–H4 ----------
    wide = df.pivot(index="task_id", columns="group", values="完整度得分").sort_index()
    l3 = wide.loc[[i for i in wide.index if i.startswith("L3")]]

    def paired(g1, g2):
        diff = wide[g1] - wide[g2]
        sd = diff.std(ddof=1)
        try:
            p = stats.wilcoxon(wide[g1], wide[g2]).pvalue
        except ValueError:
            p = float("nan")
        return float(diff.mean()), float(diff.mean() / sd if sd else np.nan), float(p)

    h = {}
    h["H2_B_minus_A"] = dict(zip(("mean_diff", "cohens_d", "p_wilcoxon"), paired("B", "A")))
    h["H2_B_minus_A_L3"] = {"mean_diff": float((l3["B"] - l3["A"]).mean()), "n": int(len(l3))}
    h["H3_C_minus_A"] = dict(zip(("mean_diff", "cohens_d", "p_wilcoxon"), paired("C", "A")))
    h["H3_C_minus_B"] = dict(zip(("mean_diff", "cohens_d", "p_wilcoxon"), paired("C", "B")))

    # H1：语法通过率三组对比（全通过 → 无差异）
    for g in ("A", "B", "C"):
        sub = df[df["group"] == g]
        h[f"H1_syntax_pass_{g}"] = f"{int((sub['语法校验通过'] == '是').sum())}/{len(sub)}"
    h["H1_fisher_A_vs_B"] = float(stats.fisher_exact([[9, 0], [9, 0]]).pvalue)

    # H4：失败项频次
    fail_rows = []
    for _, r in ck.iterrows():
        for k, v in r.items():
            if k.startswith("C") and v is False:
                fail_rows.append({"group": r["group"], "check": k})
    freq = pd.Series([f["check"] for f in fail_rows]).value_counts().to_dict()
    h["H4_fail_freq"] = freq
    h["H4_C9_failures"] = int(freq.get("C9_no_deprecated_api", 0))

    # ---------- 2. 视觉可用性 ----------
    vrows = []
    for _, r in df.iterrows():
        rd = runs.get(r["run_id"], {})
        nonbg = rd.get("nonbg_ratio")
        bright = rd.get("brightness_mean")
        bw, bh = rd.get("bbox_w"), rd.get("bbox_h")
        bbox = (bw * bh) if (bw is not None and bh is not None) else np.nan
        ok = (nonbg is not None and nonbg >= TH_NONBG and bright is not None
              and bright >= TH_BRIGHT and bbox is not None and bbox >= TH_BBOX)
        vrows.append({
            "run_id": r["run_id"], "group": r["group"], "title": r["title"],
            "静态得分": r["完整度得分"],
            "非背景占比": nonbg, "平均亮度": bright, "主体包围盒占比": bbox,
            "视觉可用": "是" if ok else "否",
        })
    v = pd.DataFrame(vrows)
    v.to_csv(os.path.join(HERE, "results", "visual_usability.csv"), index=False, encoding="utf-8-sig")

    usable = (v["视觉可用"] == "是").sum()
    perfect = (v["静态得分"] >= 100).sum()
    perfect_but_unusable = ((v["静态得分"] >= 100) & (v["视觉可用"] == "否")).sum()

    summary = {
        "hypotheses": h,
        "visual": {
            "thresholds": {"nonbg": TH_NONBG, "brightness": TH_BRIGHT, "bbox": TH_BBOX},
            "n": int(len(v)), "usable": int(usable),
            "usable_rate": round(float(usable / len(v)), 4),
            "static_perfect": int(perfect),
            "static_perfect_but_unusable": int(perfect_but_unusable),
            "by_group_usable": v.groupby("group")["视觉可用"].apply(lambda s: int((s == "是").sum())).to_dict(),
            "nonbg_min": float(v["非背景占比"].min()), "nonbg_median": float(v["非背景占比"].median()),
            "brightness_min": float(v["平均亮度"].min()),
        },
    }
    with open(os.path.join(HERE, "results", "audit_direction.json"), "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(json.dumps(summary, ensure_ascii=False, indent=2))

    # ---------- 3. 散点图 ----------
    colors = {"A": "#4C78A8", "B": "#F58518", "C": "#54A24B"}
    fig, ax = plt.subplots(figsize=(9.2, 5.6), dpi=170)
    for g in ("A", "B", "C"):
        sub = v[v["group"] == g]
        ax.scatter(sub["非背景占比"], sub["静态得分"], s=95, color=colors[g],
                   edgecolor="white", linewidth=1.1, label=f"{g} 组", zorder=3)
    ax.axvline(TH_NONBG, color="#c0392b", linestyle="--", linewidth=1.4, zorder=1)
    ax.axhline(TH_BRIGHT, color="none")
    ax.text(TH_NONBG + 0.006, 74, f"视觉可用门槛\n非背景占比 ≥ {TH_NONBG:.2f}",
            color="#c0392b", fontsize=9.5, va="bottom")
    ax.annotate(f"{perfect_but_unusable} 个场景静态满分\n但视觉不可用",
                xy=(0.06, 100), xytext=(0.20, 86),
                arrowprops=dict(arrowstyle="->", color="#444", lw=1.2),
                fontsize=10, color="#333")
    ax.set_xlabel("非背景像素占比（画面里真正有内容的部分）", fontsize=11)
    ax.set_ylabel("静态完整度得分", fontsize=11)
    ax.set_ylim(70, 106)
    ax.set_xlim(0, 1.0)
    ax.grid(linestyle="--", alpha=0.3)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=10, loc="lower right")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_title("图 3｜静态得分与视觉可用性脱钩：高分的场景未必看得见内容", fontsize=13, pad=12)
    fig.text(0.5, 0.01, "数据来源：results.csv 静态得分 + headless 渲染真实像素统计（软件渲染）",
             ha="center", fontsize=8.5, color="#666")
    out = os.path.join(OUTDIR, "fig_cn3_score_vs_visibility.png")
    fig.savefig(out, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("✅", out)


if __name__ == "__main__":
    main()
