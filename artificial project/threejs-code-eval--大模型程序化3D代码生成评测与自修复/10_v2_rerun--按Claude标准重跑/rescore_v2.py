# -*- coding: utf-8 -*-
"""rescore_v2.py —— 双门槛判档 + v1/v2 对照（内容区亮度 + 主体包围盒，堵住"刷白背景"漏洞）。

门槛（锚点 = 参考作品指标中位数）：
  参考级：非背景占比 ≥ 锚点 且 内容区亮度 ≥ 锚点 且 主体包围盒面积 ≥ 0.50
  合格  ：三项都 ≥ 锚点的 60%（包围盒 ≥ 0.30）
  其余  ：不合格
"""
import glob
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
CODE = os.path.join(PROJ, "03_code--实验脚本与数据")
sys.path.insert(0, os.path.join(PROJ, "09_rescore--按Claude标准重评"))
sys.path.insert(0, CODE)

font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
plt.rcParams["font.family"] = "WenQuanYi Zen Hei"
plt.rcParams["axes.unicode_minus"] = False

REFS = os.path.join(HERE, "refs_v2.json")


def load_refs():
    d = json.load(open(REFS, encoding="utf-8"))
    out = {}
    for k, v in d.items():
        src, name = k.split("|", 1)
        out[(src, name)] = (v["nonbg_ratio"], v["nonbg_brightness_mean"],
                            (v.get("bbox_w") or 0) * (v.get("bbox_h") or 0))
    return out


def anchors():
    from rescore import ANCHOR_SOURCES  # noqa: E402
    refs = load_refs()
    out = {}
    for task, srcs in ANCHOR_SOURCES.items():
        vals = [refs[s] for s in srcs if s in refs and refs[s][1]]
        if not vals:
            continue
        out[task] = {"nonbg": float(np.median([v[0] for v in vals])),
                     "bright": float(np.median([v[1] for v in vals])),
                     "n": len(vals),
                     "used": [s[1] for s in srcs if s in refs and refs[s][1]]}
    return out


def grade(nonbg, bright, bbox, a):
    if None in (nonbg, bright, bbox) or a is None:
        return "无数据"
    if nonbg >= a["nonbg"] and bright >= a["bright"] and bbox >= 0.50:
        return "参考级"
    if nonbg >= 0.6 * a["nonbg"] and bright >= 0.6 * a["bright"] and bbox >= 0.30:
        return "合格"
    return "不合格"


def v1_metrics():
    cache = os.path.join(HERE, "v1_shots_metrics.json")
    if os.path.exists(cache):
        return json.load(open(cache, encoding="utf-8"))
    from render_check import analyze_png
    out = {}
    for p in glob.glob(os.path.join(CODE, "screenshots_offline", "*.png")):
        rid = os.path.basename(p)[:-4]
        m = analyze_png(open(p, "rb").read())
        out[rid] = {"nonbg": m["nonbg_ratio"], "bright": m["nonbg_brightness_mean"],
                    "bbox": (m.get("bbox_w") or 0) * (m.get("bbox_h") or 0)}
    json.dump(out, open(cache, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return out


def main():
    a = anchors()
    print("=== 双门槛锚点（参考作品中位数）===")
    for t, v in a.items():
        print(f"{t}: 非背景≥{v['nonbg']:.3f} 内容区亮度≥{v['bright']:.1f}（{', '.join(v['used'])}）")

    v2 = pd.read_csv(os.path.join(HERE, "results_v2.csv"))
    rows = []
    for _, r in v2.iterrows():
        bbox = (r.get("bbox_w") or 0) * (r.get("bbox_h") or 0)
        rows.append({"run_id": r["run_id"], "task_id": r["task_id"], "group": r["group"],
                     "title": r["title"], "静态得分": r["static_score"],
                     "非背景占比": r.get("nonbg_ratio"), "内容区亮度": r.get("nonbg_brightness_mean"),
                     "主体bbox面积": round(float(bbox), 2), "fps": r.get("fps"),
                     "画面档位": grade(r.get("nonbg_ratio"), r.get("nonbg_brightness_mean"),
                                     bbox, a.get(r["task_id"]))})
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(HERE, "rescore_v2.csv"), index=False, encoding="utf-8-sig")

    print("\n=== v2 档位 ===")
    print(out["画面档位"].value_counts().to_string())
    print(pd.crosstab(out["group"], out["画面档位"]).to_string())

    v1m = v1_metrics()
    v1rows = [{"run_id": k, "v1_nonbg": v["nonbg"], "v1_bright": v["bright"], "v1_bbox": v["bbox"]}
              for k, v in v1m.items()]
    m = out.merge(pd.DataFrame(v1rows), on="run_id", how="left")
    m["v1_档位"] = [grade(r["v1_nonbg"], r["v1_bright"], r["v1_bbox"], a.get(r["task_id"]))
                    if pd.notna(r.get("v1_nonbg")) else "无数据" for _, r in m.iterrows()]
    m.to_csv(os.path.join(HERE, "v1_vs_v2.csv"), index=False, encoding="utf-8-sig")

    print("\n=== v1 → v2 ===")
    print(m[["run_id", "v1_nonbg", "非背景占比", "v1_bright", "内容区亮度", "v1_档位", "画面档位"]]
          .round(2).to_string(index=False))
    print("\n均值：非背景 v1 %.3f → v2 %.3f｜内容区亮度 v1 %.1f → v2 %.1f" % (
        m["v1_nonbg"].mean(), m["非背景占比"].mean(), m["v1_bright"].mean(), m["内容区亮度"].mean()))
    print("\nv1 档位：", m["v1_档位"].value_counts().to_dict())
    print("v2 档位：", m["画面档位"].value_counts().to_dict())

    fig, ax = plt.subplots(figsize=(9.2, 5.6), dpi=170)
    for _, r in m.iterrows():
        ax.annotate("", xy=(r["非背景占比"], r["内容区亮度"]),
                    xytext=(r["v1_nonbg"], r["v1_bright"]),
                    arrowprops=dict(arrowstyle="->", color="#bbb", lw=1))
    ax.scatter(m["v1_nonbg"], m["v1_bright"], s=75, color="#c62828", label="v1（旧约束）", zorder=3)
    ax.scatter(m["非背景占比"], m["内容区亮度"], s=75, color="#2e7d32",
               label="v2（Claude 标准约束）", zorder=3)
    ax.set_xlabel("非背景像素占比", fontsize=11)
    ax.set_ylabel("内容区亮度（只算非背景像素）", fontsize=11)
    ax.set_title("图 6｜27 个场景：加 Claude 标准约束前后，画面往右上走了多少", fontsize=13, pad=12)
    ax.grid(linestyle="--", alpha=0.3)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=10, loc="lower right")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    p = os.path.join(HERE, "fig_cn6_v1_vs_v2.png")
    fig.savefig(p, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("✅", p)

    order = ["参考级", "合格", "不合格", "无数据"]
    ct = pd.crosstab(out["group"], out["画面档位"]).reindex(
        columns=[o for o in order if o in out["画面档位"].unique()], fill_value=0)
    colors = {"参考级": "#2e7d32", "合格": "#f9a825", "不合格": "#c62828", "无数据": "#9e9e9e"}
    fig, ax = plt.subplots(figsize=(7.8, 4.8), dpi=170)
    bottom = np.zeros(len(ct))
    for col in ct.columns:
        ax.bar(ct.index, ct[col], bottom=bottom, color=colors.get(col, "#888"),
               edgecolor="white", label=col)
        for i, v in enumerate(ct[col]):
            if v:
                ax.text(i, bottom[i] + v / 2, str(v), ha="center", va="center",
                        color="white", fontsize=11)
        bottom += ct[col].values
    ax.set_ylabel("场景数", fontsize=11)
    ax.set_title("图 7｜v2 三组档位（双门槛：内容占比 + 内容区亮度 + 取景）", fontsize=12.5, pad=12)
    ax.legend(frameon=False, fontsize=10, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.13))
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    p2 = os.path.join(HERE, "fig_cn7_v2_grades.png")
    fig.savefig(p2, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("✅", p2)


if __name__ == "__main__":
    main()
