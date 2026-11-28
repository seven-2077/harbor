# -*- coding: utf-8 -*-
"""refs_recompute.py —— 用新指标（内容区亮度 + 主体包围盒）重算所有参考截图的指标，
保证锚点与我们的场景用同一口径（此前只有全图亮度，会被"刷白背景"抬高）。
"""
import glob
import json
import os
import sys

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJ, "03_code--实验脚本与数据"))
from render_check import analyze_png  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "refs_v2.json")


def main():
    refs = {}
    for path in glob.glob(os.path.join(PROJ, "07_reference--参考基准场景", "shots", "*.png")):
        name = os.path.basename(path)[:-4]
        refs[("07", name)] = analyze_png(open(path, "rb").read())
    for path in glob.glob(os.path.join(PROJ, "08_claude_reference--Claude同类作品基准", "shots", "*.png")):
        name = os.path.basename(path)[:-4]
        refs[("08", name)] = analyze_png(open(path, "rb").read())
    json.dump({f"{k[0]}|{k[1]}": v for k, v in refs.items()}, open(OUT, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    for k, v in refs.items():
        print(f"{k[0]} {k[1]:34s} nonbg={v['nonbg_ratio']:.3f} 全图亮度={v['brightness_mean']:.1f} "
              f"内容区亮度={v['nonbg_brightness_mean']:.1f} 主体bbox面积={(v['bbox_w'] or 0) * (v['bbox_h'] or 0):.2f}")
    print("\n✅", OUT)


if __name__ == "__main__":
    main()
