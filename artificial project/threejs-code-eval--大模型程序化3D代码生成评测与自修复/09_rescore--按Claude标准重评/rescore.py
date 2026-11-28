# -*- coding: utf-8 -*-
"""rescore.py —— 按「Claude 作品（Fable 5.2 / Opus 5.5）+ 官方示例」的画面锚点，重评我们 27 个场景。

三件事：
1. 锚点：每个任务取参考作品（07 官方示例 + 08 Claude 同题作品）的**非背景占比与平均亮度中位数**；
   参考级 = 两项都 ≥ 锚点；合格级 = 两项都 ≥ 0.6×锚点；不合格 = 其余。
2. 技法：扫描我们每个 HTML 是否用了参考作品里高频出现的技法（色调映射 / 雾 / 阴影 / 实例化 / 后期泛光 / 自发光），
   并统计 27 个场景的覆盖率。
3. 输出 rescore.csv + 两张中文图（档位分布、技法覆盖对比）。
"""
import json
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
CODE = os.path.join(PROJ, "03_code--实验脚本与数据")
REF07 = os.path.join(PROJ, "07_reference--参考基准场景", "reference_render_all.json")
REF08 = os.path.join(PROJ, "08_claude_reference--Claude同类作品基准", "claude_refs_render.json")

font_manager.fontManager.addfont("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc")
plt.rcParams["font.family"] = "WenQuanYi Zen Hei"
plt.rcParams["axes.unicode_minus"] = False

# 任务 → 参考作品（name 对应 07 的 name / 08 的 id）
ANCHOR_SOURCES = {
    "L1-1": [("07", "webgl_geometry_shapes")],
    "L1-2": [("07", "webgl_shadowmap_pointlight"), ("08", "sonnet45_galaxy")],
    "L1-3": [("07", "webgl_lights_physical")],
    "L2-1": [("07", "webgl_loader_gltf")],
    "L2-2": [("07", "webgl_geometry_minecraft"), ("08", "sonnet45_house_interior")],
    "L2-3": [("07", "webgl_shadowmap_viewer"), ("08", "sonnet45_house_interior")],
    "L3-1": [("07", "webgl_lights_sunlight"), ("08", "claude_sidi_village")],
    "L3-2": [("07", "webgl_points_sprites"), ("08", "sonnet45_galaxy")],
    "L3-3": [("07", "webgl_geometry_terrain"), ("08", "fable_terrain_island")],
}

TECHNIQUES = {
    "色调映射(ACES)": r"ACESFilmicToneMapping",
    "雾/天空": r"THREE\.Fog|FogExp2|Sky\(",
    "阴影": r"shadowMap",
    "实例化": r"InstancedMesh",
    "后期泛光": r"UnrealBloomPass|EffectComposer",
    "自发光": r"emissive",
    "曝光调节": r"toneMappingExposure",
}


def load_refs():
    refs = {}
    for r in json.load(open(REF07, encoding="utf-8")):
        refs[("07", r["name"])] = (r.get("nonbg_ratio"), r.get("brightness_mean"))
    for r in json.load(open(REF08, encoding="utf-8")):
        refs[("08", r["id"])] = (r.get("nonbg_ratio"), r.get("brightness_mean"))
    return refs


def anchors(refs):
    out = {}
    for task, srcs in ANCHOR_SOURCES.items():
        vals = [refs[s] for s in srcs if refs.get(s) and None not in refs.get(s)]
        if not vals:
            continue
        out[task] = {
            "nonbg": float(np.median([v[0] for v in vals])),
            "lum": float(np.median([v[1] for v in vals])),
            "n_refs": len(vals),
            "used": [s[1] for s in srcs if refs.get(s) and None not in refs.get(s)],
        }
    return out


def grade(nonbg, lum, a):
    if nonbg is None or lum is None:
        return "无数据"
    if nonbg >= a["nonbg"] and lum >= a["lum"]:
        return "参考级"
    if nonbg >= 0.6 * a["nonbg"] and lum >= 0.6 * a["lum"]:
        return "合格"
    return "不合格"


def scan_tech(path):
    html = open(path, encoding="utf-8", errors="ignore").read()
    return {k: bool(re.search(v, html)) for k, v in TECHNIQUES.items()}


def main():
    refs = load_refs()
    a = anchors(refs)
    print("=== 任务锚点（参考作品中位数）===")
    for t, v in a.items():
        print(f"{t}: 非背景≥{v['nonbg']:.3f} 亮度≥{v['lum']:.1f}（用了 {v['n_refs']} 个参考: {', '.join(v['used'])}）")

    df = pd.read_csv(os.path.join(CODE, "results", "results.csv"))
    rows = []
    for _, r in df.iterrows():
        tech = scan_tech(os.path.join(CODE, r["html_file"]))
        an = a.get(r["task_id"])
        g = grade(r["非背景像素占比"], r["平均亮度"], an) if an else "无锚点"
        rows.append({
            "run_id": r["run_id"], "task_id": r["task_id"], "level": r["level"], "group": r["group"],
            "title": r["title"], "静态得分": r["完整度得分"],
            "非背景占比": r["非背景像素占比"], "平均亮度": r["平均亮度"],
            "锚点_非背景": an["nonbg"] if an else None, "锚点_亮度": an["lum"] if an else None,
            "画面档位": g, **{f"技法_{k}": v for k, v in tech.items()},
        })
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(HERE, "rescore.csv"), index=False, encoding="utf-8-sig")

    print("\n=== 画面档位分布 ===")
    print(out["画面档位"].value_counts().to_string())
    print("\n按组：")
    print(pd.crosstab(out["group"], out["画面档位"]).to_string())
    print("\n=== 技法覆盖率（27 个场景中使用的数量）===")
    for k in TECHNIQUES:
        n = int(out[f"技法_{k}"].sum())
        print(f"  {k:14s} {n:2d}/27")

    # 图 1：档位 × 组
    order = ["参考级", "合格", "不合格", "无数据"]
    fig, ax = plt.subplots(figsize=(8.6, 5.0), dpi=170)
    ct = pd.crosstab(out["group"], out["画面档位"]).reindex(columns=[o for o in order if o in out["画面档位"].unique()], fill_value=0)
    colors = {"参考级": "#2e7d32", "合格": "#f9a825", "不合格": "#c62828", "无数据": "#9e9e9e"}
    bottom = np.zeros(len(ct))
    for col in ct.columns:
        ax.bar([f"{g} 组" for g in ct.index], ct[col], bottom=bottom, label=col,
               color=colors.get(col, "#888"), edgecolor="white")
        for i, v in enumerate(ct[col]):
            if v:
                ax.text(i, bottom[i] + v / 2, str(v), ha="center", va="center", color="white", fontsize=11)
        bottom += ct[col].values
    ax.set_ylabel("场景数", fontsize=11)
    ax.set_title("图 4｜按 Claude 作品画面锚点重评：27 个场景的档位分布", fontsize=13, pad=12)
    ax.legend(frameon=False, fontsize=10, ncol=3, loc="upper center", bbox_to_anchor=(0.5, -0.12))
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    p1 = os.path.join(HERE, "fig_cn4_grade_by_group.png")
    fig.savefig(p1, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("✅", p1)

    # 图 2：技法的参考 vs 我们
    ref_tech = {"色调映射(ACES)": 4, "雾/天空": 3, "阴影": 3, "实例化": 2, "后期泛光": 1, "自发光": 2, "曝光调节": 1}
    n_ref = 5
    ours = [int(out[f"技法_{k}"].sum()) / len(out) * 100 for k in TECHNIQUES]
    refs_pct = [ref_tech[k] / n_ref * 100 for k in TECHNIQUES]
    x = np.arange(len(TECHNIQUES))
    fig, ax = plt.subplots(figsize=(9.4, 5.2), dpi=170)
    ax.bar(x - 0.2, refs_pct, 0.4, label="Claude 参考作品（5 件中占比）", color="#5c6bc0")
    ax.bar(x + 0.2, ours, 0.4, label="我们 27 个场景（占比）", color="#ef6c00")
    ax.set_xticks(x)
    ax.set_xticklabels(list(TECHNIQUES), fontsize=10.5, rotation=12)
    ax.set_ylabel("使用该技法的比例（%）", fontsize=11)
    ax.set_ylim(0, 105)
    ax.set_title("图 5｜技法差距：参考作品高频用法 vs 我们", fontsize=13, pad=12)
    ax.legend(frameon=False, fontsize=10)
    ax.grid(axis="y", linestyle="--", alpha=0.3)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    p2 = os.path.join(HERE, "fig_cn5_technique_gap.png")
    fig.savefig(p2, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("✅", p2)

    json.dump({"anchors": a, "grades": out["画面档位"].value_counts().to_dict()},
              open(os.path.join(HERE, "rescore_meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
