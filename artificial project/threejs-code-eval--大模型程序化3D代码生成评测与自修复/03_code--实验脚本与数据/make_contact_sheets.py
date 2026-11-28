# -*- coding: utf-8 -*-
"""make_contact_sheets.py —— 生成 27 张渲染截图的拼版（每层一张），便于逐图人工视觉复核。
标注内容：run_id / 静态得分 / FPS / 非背景占比 / 平均亮度，图下方空白用于人工标注结论。
"""
import csv
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.image as mpimg
from matplotlib import font_manager

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")
SHOT = os.path.join(HERE, "screenshots")

for cand in ["WenQuanYi Zen Hei", "Noto Sans CJK SC", "SimHei", "Source Han Sans SC"]:
    if any(cand in f.name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [cand]
        break
plt.rcParams["axes.unicode_minus"] = False

rows = {r["run_id"]: r for r in csv.DictReader(open(os.path.join(RES, "summary_runs.csv"), encoding="utf-8-sig"))}
render = {x["run_id"]: x for x in json.load(open(os.path.join(RES, "render_all.json"), encoding="utf-8"))}

for level in ["L1", "L2", "L3"]:
    tasks = [f"{level}-{i}" for i in (1, 2, 3)]
    fig, axes = plt.subplots(3, 3, figsize=(13.6, 11.2), dpi=110)
    for r, t in enumerate(tasks):
        for c, g in enumerate(["A", "B", "C"]):
            rid = f"{t}_{g}"
            ax = axes[r][c]
            ax.imshow(mpimg.imread(os.path.join(SHOT, f"{rid}.png")))
            ax.set_xticks([]); ax.set_yticks([])
            m = render[rid]
            rrow = rows[rid]
            title = (f"{rid}：{rrow['title']}\n得分 {float(rrow['score']):.1f} | FPS {m['fps']} | "
                     f"非背景 {m['nonbg_ratio']:.2f} | 亮度 {m['brightness_mean']:.1f} | 错误 {m['error_count']}")
            ax.set_title(title, fontsize=8.6, pad=3)
    fig.suptitle(f"渲染截图拼版（{level} 层，列 = A 直接生成 / B 蓝图后代码 / C 检查器自修复）", fontsize=13)
    fig.tight_layout(rect=[0, 0, 1, 0.955])
    out = os.path.join(RES, f"sheet_{level}.png")
    fig.savefig(out)
    plt.close(fig)
    print(out)
