# -*- coding: utf-8 -*-
"""build_ref_boards.py —— 把参考作品拼成对照板：①Fable 5.2 作品墙；②Claude 作品 vs 我们的同名任务。"""
import json
import os

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
PUB = os.path.join(HERE, "shots_public")
OUR_SHOTS = os.path.join(os.path.dirname(HERE), "03_code--实验脚本与数据", "screenshots_offline")


def gif_to_png(gif, png):
    im = Image.open(gif)
    im.seek(0)
    im.convert("RGB").save(png)


def board_fable():
    idx = json.load(open(os.path.join(PUB, "_index.json"), encoding="utf-8"))
    cols, w, h = 4, 320, 220
    rows = (len(idx) + cols - 1) // cols
    pad, lab = 10, 26
    canvas = Image.new("RGB", (cols * (w + pad) + pad, rows * (h + lab + pad) + pad + 42), "white")
    d = ImageDraw.Draw(canvas)
    f_t = ImageFont.truetype(FONT, 22)
    f_s = ImageFont.truetype(FONT, 14)
    d.text((pad, 10), "Claude Fable 5.2 作品墙（作者公开预览，非本机实测）", font=f_t, fill="#111")
    for i, it in enumerate(idx):
        r, c = divmod(i, cols)
        x = pad + c * (w + pad)
        y = 46 + r * (h + lab + pad)
        png = it["file"].replace(".gif", "_f0.png")
        if not os.path.exists(os.path.join(HERE, png)):
            try:
                gif_to_png(os.path.join(HERE, it["file"]), os.path.join(HERE, png))
            except Exception:  # noqa: BLE001
                continue
        img = Image.open(os.path.join(HERE, png)).convert("RGB")
        img.thumbnail((w, h))
        canvas.paste(img, (x, y + lab))
        d.rectangle([x, y + lab, x + w - 1, y + lab + h - 1], outline="#ccc")
        title = it["title"][:34]
        d.text((x, y + 6), title, font=f_s, fill="#222")
    out = os.path.join(HERE, "board_fable52.png")
    canvas.save(out)
    print("✅", out, canvas.size)


PAIRS = [
    ("参考：Claude Fable 5 · 单提示词海岛", "shots/fable_terrain_island.png",
     "我们：L3-3_A 昼夜循环小岛", os.path.join(OUR_SHOTS, "L3-3_A.png")),
    ("参考：Claude 3.5 Sonnet · 别墅室内", "shots/sonnet45_house_interior.png",
     "我们：L2-3_C 室内房间一角", os.path.join(OUR_SHOTS, "L2-3_C.png")),
    ("参考：Claude Sonnet 4.5 · 星系粒子", "shots/sonnet45_galaxy.png",
     "我们：L3-2_A 呼吸灯光秀", os.path.join(OUR_SHOTS, "L3-2_A.png")),
    ("参考：Claude · 蓝白小镇漫游", "shots/claude_sidi_village.png",
     "我们：L3-1_A 黄昏街景", os.path.join(OUR_SHOTS, "L3-1_A.png")),
]


def board_vs():
    w, h, pad, lab = 620, 420, 14, 30
    canvas = Image.new("RGB", (2 * (w + pad) + pad, len(PAIRS) * (h + lab + pad) + pad + 42), "white")
    d = ImageDraw.Draw(canvas)
    f_t = ImageFont.truetype(FONT, 22)
    f_s = ImageFont.truetype(FONT, 15)
    d.text((pad, 10), "Claude 同类作品 vs 我们生成（同一软件渲染、同一 900×620 视口）", font=f_t, fill="#111")
    for i, (lbl_r, path_r, lbl_o, path_o) in enumerate(PAIRS):
        y = 46 + i * (h + lab + pad)
        for j, (lbl, p) in enumerate([(lbl_r, os.path.join(HERE, path_r)), (lbl_o, path_o)]):
            x = pad + j * (w + pad)
            if os.path.exists(p):
                img = Image.open(p).convert("RGB").resize((w, h))
            else:
                img = Image.new("RGB", (w, h), "#eee")
            canvas.paste(img, (x, y + lab))
            d.rectangle([x, y + lab, x + w - 1, y + lab + h - 1], outline="#bbb")
            d.text((x + 3, y + 7), lbl, font=f_s, fill="#333")
    out = os.path.join(HERE, "board_claude_vs_ours.png")
    canvas.save(out)
    print("✅", out, canvas.size)


if __name__ == "__main__":
    board_fable()
    board_vs()
