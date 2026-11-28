# -*- coding: utf-8 -*-
"""analyze.py —— 汇总 runs/ 下所有实验产物，产出 CSV / 统计 JSON / 图表。

输出：
  results/summary_runs.csv        每个 run 一行
  results/repair_rounds.csv       自修复每轮一行（仅 C 组）
  results/stats.json              聚合统计（供报告引用）
  results/fig_*.png               图表

注意：不伪造任何数据，全部从 runs/*/meta.json 与 logs/calls.jsonl 真实读取；
缺失的 run 会被标记为 missing 而不参与聚合。
"""
import csv
import json
import os
from collections import Counter, defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs")
OUT = os.path.join(HERE, "results")
os.makedirs(OUT, exist_ok=True)

# 中文字体
for cand in ["WenQuanYi Zen Hei", "Noto Sans CJK SC", "SimHei", "Source Han Sans SC"]:
    if any(cand in f.name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [cand]
        break
plt.rcParams["axes.unicode_minus"] = False
FONT = plt.rcParams["font.sans-serif"][0]

CHECK_NAMES = {
    "C1_extract_js": "C1 提取JS",
    "C2_syntax_node_check": "C2 语法(node --check)",
    "C3_renderer": "C3 渲染器",
    "C4_camera": "C4 相机",
    "C5_light": "C5 光源",
    "C6_animate_loop": "C6 动画循环",
    "C7_mesh_count": "C7 Mesh数量",
    "C8_material": "C8 材质",
    "C9_no_deprecated_api": "C9 无废弃API",
    "C10_camera_lookat": "C10 相机朝向",
    "C11_ground_support": "C11 地面支撑",
}


def load_meta():
    rows = []
    if not os.path.isdir(RUNS):
        return rows
    for rid in sorted(os.listdir(RUNS)):
        p = os.path.join(RUNS, rid, "meta.json")
        if not os.path.isfile(p):
            continue
        with open(p, encoding="utf-8") as f:
            m = json.load(f)
        fr = m.get("final_result") or {}
        lex = fr.get("lex") or {}
        checks = fr.get("checks") or {}
        fails = [k for k, v in checks.items() if not v]
        r0 = (m.get("rounds") or [{}])[0] if m.get("rounds") else {}
        rows.append({
            "run_id": rid,
            "task_id": m.get("task_id"),
            "level": m.get("level"),
            "group": m.get("group"),
            "title": m.get("title"),
            "min_mesh": m.get("min_mesh"),
            "score": fr.get("completeness_score"),
            "n_pass": fr.get("n_pass"),
            "pass_ratio": fr.get("pass_ratio"),
            "syntax_ok": checks.get("C2_syntax_node_check"),
            "n_fail": len(fails),
            "fails": "|".join(fails),
            "mesh_estimate": lex.get("mesh_estimate"),
            "mesh_estimate_raw": lex.get("mesh_estimate_raw"),
            "n_loops": lex.get("n_loops"),
            "loops_unknown_iters": lex.get("loops_unknown_iters"),
            "code_lines": lex.get("code_lines_nonblank"),
            "code_chars": lex.get("code_chars"),
            "n_light_total": lex.get("n_lights_total"),
            "deprecated": "|".join(lex.get("deprecated") or []),
            "rounds": len(m.get("rounds") or []),
            "score_r0": r0.get("score"),
            "n_pass_r0": r0.get("n_pass"),
            "tokens_total": m.get("tokens_total"),
            "latency_total": m.get("latency_total"),
            "wall_s": m.get("wall_s"),
            "blueprint_chars": m.get("blueprint_chars"),
        })
    return rows


def fig_group_scores(rows):
    groups = sorted({r["group"] for r in rows})
    tasks = sorted({r["task_id"] for r in rows})
    data = []
    for g in groups:
        vals = [r["score"] for r in rows if r["group"] == g and r["score"] is not None]
        data.append(vals)
    fig, ax = plt.subplots(figsize=(7.2, 4.4), dpi=160)
    bp = ax.boxplot(data, labels=[f"{g}组" for g in groups], patch_artist=True,
                    medianprops=dict(color="#1b1b1b", lw=1.6))
    colors = ["#8ecae6", "#ffb703", "#fb8500", "#90be6d"]
    for patch, c in zip(bp["boxes"], colors):
        patch.set_facecolor(c)
        patch.set_alpha(0.85)
    for i, vals in enumerate(data):
        ax.scatter([i + 1] * len(vals), vals, s=42, color="#023047", zorder=3, alpha=0.8)
    ax.set_ylabel("完备性得分（0-100）", fontsize=11)
    ax.set_xlabel("生成策略组", fontsize=11)
    ax.set_title("三种生成策略的完备性得分分布（散点为单个任务）", fontsize=12.5)
    ax.grid(axis="y", ls=":", alpha=0.6)
    ax.set_ylim(-5, 105)
    fig.tight_layout()
    p = os.path.join(OUT, "fig1_group_scores.png")
    fig.savefig(p)
    plt.close(fig)
    return p


def fig_fail_heatmap(rows):
    tasks = sorted({r["task_id"] for r in rows})
    groups = sorted({r["group"] for r in rows})
    checks = list(CHECK_NAMES)
    fig, axes = plt.subplots(1, len(groups), figsize=(4.1 * len(groups), 6.4), dpi=150)
    if len(groups) == 1:
        axes = [axes]
    for ax, g in zip(axes, groups):
        mat = []
        for t in tasks:
            rr = [r for r in rows if r["group"] == g and r["task_id"] == t]
            if not rr:
                mat.append([float("nan")] * len(checks))
                continue
            f = rr[0]["fails"]
            fl = set(f.split("|")) if f else set()
            mat.append([0.0 if c in fl else 1.0 for c in checks])
        im = ax.imshow(mat, cmap="RdYlGn", vmin=0, vmax=1, aspect="auto")
        ax.set_yticks(range(len(tasks)))
        ax.set_yticklabels(tasks, fontsize=9)
        ax.set_xticks(range(len(checks)))
        ax.set_xticklabels([CHECK_NAMES[c] for c in checks], rotation=62, ha="right", fontsize=8.5)
        ax.set_title(f"{g} 组：各任务检查项通过情况", fontsize=11.5)
    fig.suptitle("11 项静态检查通过矩阵（绿=通过，红=失败）", fontsize=13)
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    p = os.path.join(OUT, "fig2_fail_matrix.png")
    fig.savefig(p)
    plt.close(fig)
    return p


def fig_fail_freq(rows):
    groups = sorted({r["group"] for r in rows})
    cnt = {g: Counter() for g in groups}
    tot = {g: 0 for g in groups}
    for r in rows:
        tot[r["group"]] += 1
        for c in (r["fails"].split("|") if r["fails"] else []):
            cnt[r["group"]][c] += 1
    checks = [c for c in CHECK_NAMES if any(cnt[g][c] for g in groups)] or list(CHECK_NAMES)
    fig, ax = plt.subplots(figsize=(9.2, 4.6), dpi=160)
    w = 0.8 / len(groups)
    for i, g in enumerate(groups):
        xs = [j + (i - (len(groups) - 1) / 2) * w for j in range(len(checks))]
        ys = [cnt[g][c] / max(tot[g], 1) * 100 for c in checks]
        ax.bar(xs, ys, width=w, label=f"{g}组（n={tot[g]}）")
    ax.set_xticks(range(len(checks)))
    ax.set_xticklabels([CHECK_NAMES[c] for c in checks], rotation=38, ha="right", fontsize=9)
    ax.set_ylabel("该检查项失败率（%）", fontsize=11)
    ax.set_title("各检查项失败率按策略组对比", fontsize=12.5)
    ax.legend(fontsize=9.5)
    ax.grid(axis="y", ls=":", alpha=0.6)
    fig.tight_layout()
    p = os.path.join(OUT, "fig3_fail_rate.png")
    fig.savefig(p)
    plt.close(fig)
    return p, {g: dict(cnt[g]) for g in groups}, tot


def fig_repair_curve(rows):
    """C 组自修复：轮次 0/1/2 的平均得分与语法通过率变化。"""
    crows = [r for r in rows if r["group"] == "C"]
    if not crows:
        return None, {}
    per_run = []
    for r in crows:
        p = os.path.join(RUNS, r["run_id"], "meta.json")
        with open(p, encoding="utf-8") as f:
            m = json.load(f)
        per_run.append(m.get("rounds") or [])
    maxr = max((len(x) - 1 for x in per_run), default=0)
    series = []
    for k in range(maxr + 1):
        vals = []
        for rr in per_run:
            if len(rr) > k and rr[k].get("score") is not None:
                vals.append(rr[k]["score"])
        series.append((k, vals))
    fig, ax = plt.subplots(figsize=(6.6, 4.3), dpi=160)
    xs = [k for k, _ in series]
    mean = [sum(v) / len(v) if v else float("nan") for _, v in series]
    ax.plot(xs, mean, "-o", color="#fb8500", lw=2.2, ms=8, label="平均完备性得分")
    for k, v in series:
        ax.scatter([k] * len(v), v, s=26, color="#8ecae6", alpha=0.75, zorder=3)
    ax.scatter([], [], s=26, color="#8ecae6", alpha=0.75, label="单次 run 得分")
    for k, m in zip(xs, mean):
        if m == m:
            dx = -16 if k == xs[-1] else 0
            ax.annotate(f"{m:.1f}", (k, m), textcoords="offset points", xytext=(dx, 13),
                        ha="center", fontsize=9, color="#8a3b00")
    ax.set_ylim(0, 116)
    ax.legend(fontsize=8.5, loc="upper left", framealpha=0.9)
    ax.set_xlabel("自修复轮次（0=初稿）", fontsize=11)
    ax.set_ylabel("完备性得分（0-100）", fontsize=11)
    ax.set_title("C 组：检查器反馈驱动的自修复收敛曲线", fontsize=12.5)
    ax.set_xticks(xs)
    ax.grid(ls=":", alpha=0.6)
    fig.tight_layout()
    p = os.path.join(OUT, "fig4_repair_curve.png")
    fig.savefig(p)
    plt.close(fig)
    return p, {f"round_{k}": (sum(v) / len(v) if v else None) for k, v in series}


def fig_tokens(rows):
    groups = sorted({r["group"] for r in rows})
    fig, ax = plt.subplots(figsize=(7.0, 4.2), dpi=160)
    data = [[r["tokens_total"] for r in rows if r["group"] == g and r["tokens_total"]] for g in groups]
    bp = ax.boxplot(data, labels=[f"{g}组" for g in groups], patch_artist=True,
                    medianprops=dict(color="#111", lw=1.5))
    for patch, c in zip(bp["boxes"], ["#8ecae6", "#ffb703", "#fb8500"]):
        patch.set_facecolor(c)
        patch.set_alpha(0.85)
    for i, v in enumerate(data):
        ax.scatter([i + 1] * len(v), v, s=36, color="#023047", zorder=3, alpha=0.8)
    ax.set_ylabel("token 总消耗", fontsize=11)
    ax.set_title("各策略组的 token 成本（含所有修复轮次）", fontsize=12.5)
    ax.grid(axis="y", ls=":", alpha=0.6)
    fig.tight_layout()
    p = os.path.join(OUT, "fig5_tokens.png")
    fig.savefig(p)
    plt.close(fig)
    return p


def compute_repair_gain(rows):
    """逐任务配对比较：C 组初稿 vs C 组终稿；以及 C 终稿 vs A 终稿。"""
    by_task = defaultdict(dict)
    for r in rows:
        by_task[r["task_id"]][r["group"]] = r
    pairs = []
    for t, d in sorted(by_task.items()):
        if "C" not in d:
            continue
        c = d["C"]
        s0, s1 = c.get("score_r0"), c.get("score")
        fixed_checks = []
        if s0 is not None and s1 is not None and s1 > s0:
            fixed_checks = "improved"
        elif s0 is not None and s1 is not None and s1 == s0:
            fixed_checks = "no_defect_or_no_gain"
        else:
            fixed_checks = "regressed"
        pairs.append({
            "task_id": t, "score_r0": s0, "score_final": s1,
            "delta": None if (s0 is None or s1 is None) else round(s1 - s0, 2),
            "status": fixed_checks,
            "A_score": (d.get("A") or {}).get("score"),
            "B_score": (d.get("B") or {}).get("score"),
            "n_pass_r0": c.get("n_pass_r0"), "n_pass_final": c.get("n_pass"),
            "extra_tokens": c.get("tokens_total"),
        })
    return pairs


def main():
    rows = load_meta()
    if not rows:
        print("runs/ 为空，先运行 batch_generate.py")
        return
    # CSV
    csv_p = os.path.join(OUT, "summary_runs.csv")
    with open(csv_p, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    # 自修复轮次 CSV
    rp = os.path.join(OUT, "repair_rounds.csv")
    with open(rp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["run_id", "task_id", "round", "score", "n_pass", "fails"])
        for r in rows:
            if r["group"] != "C":
                continue
            p = os.path.join(RUNS, r["run_id"], "meta.json")
            with open(p, encoding="utf-8") as f:
                m = json.load(f)
            for rr in (m.get("rounds") or []):
                w.writerow([r["run_id"], r["task_id"], rr.get("round"),
                            rr.get("score"), rr.get("n_pass"), "|".join(rr.get("fails") or [])])

    # 图表
    figs = {}
    figs["box"] = fig_group_scores(rows)
    figs["matrix"] = fig_fail_heatmap(rows)
    figs["freq"], freq, tot = fig_fail_freq(rows)
    figs["repair"], repair_curve = fig_repair_curve(rows)
    figs["tokens"] = fig_tokens(rows)

    # 聚合统计
    groups = sorted({r["group"] for r in rows})
    stats = {"font_used": FONT, "n_runs": len(rows), "by_group": {}, "fail_rate_by_group": freq,
             "runs_per_group": tot, "repair_curve": repair_curve,
             "repair_pairs": compute_repair_gain(rows), "figures": {k: os.path.basename(v) for k, v in figs.items() if v}}
    for g in groups:
        sub = [r for r in rows if r["group"] == g]
        sc = [r["score"] for r in sub if r["score"] is not None]
        syn = [r for r in sub if r["syntax_ok"]]
        full = [r for r in sub if r["n_fail"] == 0]
        stats["by_group"][g] = {
            "n": len(sub),
            "score_mean": round(sum(sc) / len(sc), 2) if sc else None,
            "score_min": min(sc) if sc else None,
            "score_max": max(sc) if sc else None,
            "score_zero": sum(1 for x in sc if x == 0.0),
            "syntax_pass_rate": round(len(syn) / len(sub) * 100, 2) if sub else None,
            "full_pass_rate": round(len(full) / len(sub) * 100, 2) if sub else None,
            "avg_tokens": round(sum(r["tokens_total"] or 0 for r in sub) / len(sub), 1) if sub else None,
            "avg_wall_s": round(sum(r["wall_s"] or 0 for r in sub) / len(sub), 1) if sub else None,
            "avg_code_lines": round(sum(r["code_lines"] or 0 for r in sub) / len(sub), 1) if sub else None,
        }
    # 分 level 统计
    lv = defaultdict(list)
    for r in rows:
        if r["score"] is not None:
            lv[r["level"]].append((r["group"], r["score"]))
    stats["by_level"] = {}
    for k in sorted(lv):
        d = defaultdict(list)
        for g, s in lv[k]:
            d[g].append(s)
        stats["by_level"][k] = {g: round(sum(v) / len(v), 2) for g, v in d.items()}

    with open(os.path.join(OUT, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print("已写入", OUT)
    print(json.dumps({g: stats["by_group"][g] for g in groups}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
