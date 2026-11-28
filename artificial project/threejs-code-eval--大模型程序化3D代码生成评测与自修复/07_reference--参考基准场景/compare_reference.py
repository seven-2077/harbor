# -*- coding: utf-8 -*-
"""compare_reference.py —— 把「官方参考场景」与「我们生成的同名任务场景」放在同一套像素指标下对比。

对比维度（全部来自真实渲染截图，同分辨率 900×620、同软渲染后端 SwiftShader）：
  非背景占比、平均亮度、亮度标准差、颜色数、内容包围盒面积、fps

输出：comparison.csv（每个任务 × 参考 / A / B / C 各一行）
"""
import json
import os

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
CODE = os.path.join(PROJ, "03_code--实验脚本与数据")

# 任务 ID → 参考场景名
TASK_TO_REF = {
    "L1-1": "webgl_geometry_shapes",
    "L1-2": "webgl_shadowmap_pointlight",
    "L1-3": "webgl_lights_physical",
    "L2-1": "webgl_loader_gltf",
    "L2-2": "webgl_geometry_minecraft",
    "L2-3": "webgl_shadowmap_viewer",
    "L3-1": "webgl_lights_sunlight",
    "L3-2": "webgl_points_sprites",
    "L3-3": "webgl_geometry_terrain",
}
SHARED_REF = "webgl_shaders_sky"


def main():
    refs = {r["name"]: r for r in json.load(open(os.path.join(HERE, "reference_render_all.json"), encoding="utf-8"))}
    df = pd.read_csv(os.path.join(CODE, "results", "results.csv"))
    rows = []
    for tid, refname in TASK_TO_REF.items():
        ref = refs[refname]
        sub = df[df["task_id"] == tid]
        for g in ("A", "B", "C"):
            r = sub[sub["group"] == g].iloc[0]
            rows.append({
                "task_id": tid, "title": r["title"], "who": f"我们-{g}组", "group": g, "run_id": r["run_id"],
                "非背景占比": r["非背景像素占比"], "平均亮度": r["平均亮度"],
                "颜色数": r["颜色数"], "fps": r["渲染_fps(离线)"],
                "静态得分": r["完整度得分"],
            })
        rows.append({
            "task_id": tid, "title": ref["task"], "who": f"参考-{refname}", "group": "REF", "run_id": refname,
            "非背景占比": ref.get("nonbg_ratio"), "平均亮度": ref.get("brightness_mean"),
            "颜色数": ref.get("n_colors"), "fps": ref.get("fps"),
            "静态得分": None,
        })
    out = pd.DataFrame(rows)
    out.to_csv(os.path.join(HERE, "comparison.csv"), index=False, encoding="utf-8-sig")

    print("=== 每个任务：参考 vs 我们（非背景占比 / 平均亮度 / fps）===")
    for tid in TASK_TO_REF:
        sub = out[out.task_id == tid]
        ref = sub[sub.group == "REF"].iloc[0]
        ours = sub[sub.group != "REF"]
        print(f"\n{tid} {ref['title'].split(' ')[-1]}")
        print(f"  参考 {ref['run_id']:32s} nonbg={ref['非背景占比']:.3f} lum={ref['平均亮度']:.1f} fps={ref['fps']}")
        for _, o in ours.iterrows():
            print(f"  {o.group}组 {o.run_id:11s} nonbg={o['非背景占比'] if pd.notna(o['非背景占比']) else float('nan'):.3f} "
                  f"lum={o['平均亮度'] if pd.notna(o['平均亮度']) else float('nan'):.1f} fps={o['fps']} 得分={o['静态得分']}")
    print("\n✅ comparison.csv 已写出：", os.path.join(HERE, "comparison.csv"))


if __name__ == "__main__":
    main()
