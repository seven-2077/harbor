# -*- coding: utf-8 -*-
"""make_montage.py —— 把「参考场景」与「我们生成」的同名任务截图拼成对照图（中文标注）。"""
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
RUN_SHOTS = os.path.join(PROJ, "03_code--实验脚本与数据", "screenshots_offline")
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"

PAIRS = [
    ("L1-1 几何体博物馆", "webgl_geometry_shapes", "L1-1_B"),
    ("L2-2 小房子", "webgl_geometry_minecraft", "L2-2_A"),
    ("L3-1 黄昏街景（多光源）", "webgl_lights_sunlight", "L3-1_A"),
    ("L3-3 昼夜循环小岛", "webgl_geometry_terrain", "L3-3_A"),
]

W, H = 640, 440          # 单格
PAD, LABEL, ROOM = 16, 34, 40


def main():
    cols, rows = 2, len(PAIRS)
    canvas = Image.new("RGB", (cols * W + PAD * 3, rows * (H + LABEL + ROOM) + PAD * (rows + 1) + 40), "white")
    d = ImageDraw.Draw(canvas)
    f_big = ImageFont.truetype(FONT, 24)
    f_mid = ImageFont.truetype(FONT, 19)
    f_small = ImageFont.truetype(FONT, 16)

    d.text((PAD, 8), "参考基准（three.js 官方示例） vs 我们生成的同名任务", font=f_big, fill="#111")

    for i, (task, refname, run_id) in enumerate(PAIRS):
        y = 40 + PAD + i * (H + LABEL + ROOM)
        for j, (path, label) in enumerate([
            (os.path.join(HERE, "shots", refname + ".png"), f"参考：{refname}"),
            (os.path.join(RUN_SHOTS, run_id + ".png"), f"我们：{run_id}"),
        ]):
            x = PAD + j * (W + PAD)
            if os.path.exists(path):
                img = Image.open(path).convert("RGB").resize((W, H))
            else:
                img = Image.new("RGB", (W, H), "#eee")
            canvas.paste(img, (x, y + LABEL))
            d.rectangle([x, y + LABEL, x + W - 1, y + LABEL + H - 1], outline="#bbb")
            d.text((x + 4, y + 6), label, font=f_small, fill="#333")
        d.text((PAD, y + LABEL + H + 6), task, font=f_mid, fill="#000")

    out = os.path.join(HERE, "fig_ref_vs_ours.png")
    canvas.save(out, quality=95)
    print("✅", out, canvas.size)


if __name__ == "__main__":
    main()
