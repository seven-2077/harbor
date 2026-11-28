# -*- coding: utf-8 -*-
"""render_reference.py —— 把「公认参考场景」在同一个 headless Chromium 里真实渲染，
产出截图 + 与自研场景完全相同的像素指标（nonbg / 亮度 / 颜色数 / 包围盒 / fps）。

参考来源：three.js 官方 examples（技术写法的公认基准）。用 URL 直接打开，不下载改写。
用法：python render_reference.py                 # 全部
      python render_reference.py webgl_geometry_shapes
"""
import json
import os
import sys
import time

from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
                + "/03_code--实验脚本与数据")
from render_check import FPS_JS, WEBGL_JS, analyze_png  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "shots")
OUT_JSON = os.path.join(HERE, "reference_render_all.json")
W, H = 900, 620

BASE_URL = "https://threejs.org/examples/"

# 任务 → 参考场景（官方 examples 中与任务同类的最权威示例）
REFS = [
    {"task": "L1-1 几何体博物馆", "name": "webgl_geometry_shapes",
     "why": "官方「基本几何体陈列」示例：多种几何体 + 材质 + 光照的教科书写法"},
    {"task": "L1-2 太阳系简化模型", "name": "webgl_shadowmap_pointlight",
     "why": "官方点光源阴影示例：多个球体 + 多个 PointLight，最接近行星+太阳的光照结构"},
    {"task": "L1-3 抽象构成主义雕塑", "name": "webgl_lights_physical",
     "why": "官方物理光照示例：PBR 材质与多光源交互的标准呈现，构成主义雕塑的材质基准"},
    {"task": "L2-1 现代椅（真实比例）", "name": "webgl_loader_gltf",
     "why": "官方 glTF 加载示例（Khronos 标准化资产），代表「真实比例物体」的渲染基准"},
    {"task": "L2-2 小房子（双坡屋顶）", "name": "webgl_geometry_minecraft",
     "why": "官方体块建筑示例：立方体拼接出的建筑/地形，最接近「用盒子搭房子」的写法"},
    {"task": "L2-3 室内房间一角", "name": "webgl_shadowmap_viewer",
     "why": "官方阴影示例：室内级近距离物体 + 投影关系，衡量「空间感与遮蔽」的基准"},
    {"task": "L3-1 黄昏街景（多光源）", "name": "webgl_lights_sunlight",
     "why": "官方日光示例：太阳角度 + 长阴影 + 冷/暖对比，黄昏街景的光照基准"},
    {"task": "L3-2 呼吸灯光秀", "name": "webgl_points_sprites",
     "why": "官方粒子/精灵示例：大量发光点 + 叠加混合，最接近「彩色光点秀」的写法"},
    {"task": "L3-3 昼夜循环小岛", "name": "webgl_geometry_terrain",
     "why": "官方程序化地形示例：起伏地形 + 天空/雾，岛屿类场景的地形基准"},
    {"task": "（通用）天空与时间变化", "name": "webgl_shaders_sky",
     "why": "官方天空着色器示例：太阳高度驱动的天空色变，昼夜循环的色彩基准"},
]


def render_one(browser, item):
    name = item["name"]
    url = BASE_URL + name + ".html"
    errors, failed = [], []
    ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1)
    page = ctx.new_page()
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("requestfailed", lambda r: failed.append(r.url.split("/")[-1]))
    t0 = time.time()
    try:
        page.goto(url, wait_until="load", timeout=60000)
        page.wait_for_timeout(4000)
        fps = page.evaluate(FPS_JS)
        gl = page.evaluate(WEBGL_JS)
    except Exception as e:  # noqa: BLE001
        ctx.close()
        return {"name": name, "url": url, "error": f"load_failed: {e}"}
    png = page.screenshot(path=os.path.join(SHOTS, name + ".png"))
    ctx.close()
    res = {"task": item["task"], "name": name, "url": url, "why": item["why"],
           "load_s": round(time.time() - t0, 1), "fps": fps, "canvas": gl,
           "error_count": len(errors), "errors": errors[:5],
           "n_request_failed": len(failed), "request_failed": failed[:5],
           "screenshot": os.path.relpath(os.path.join(SHOTS, name + ".png"), HERE)}
    try:
        res.update(analyze_png(png))
    except Exception as e:  # noqa: BLE001
        res["analyze_error"] = str(e)
    return res


def main():
    os.makedirs(SHOTS, exist_ok=True)
    only = set(sys.argv[1:])
    items = [r for r in REFS if not only or r["name"] in only]
    out = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=[
            "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swallow-webgl",
            "--disable-gpu-sandbox", "--no-sandbox"])
        for it in items:
            r = render_one(browser, it)
            out.append(r)
            print(f"{it['name']:34s} fps={r.get('fps')} nonbg={r.get('nonbg_ratio')} "
                  f"lum={r.get('brightness_mean')} colors={r.get('n_colors')} "
                  f"err={r.get('error_count')} failed={r.get('n_request_failed')}", flush=True)
        browser.close()
    json.dump(out, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("完成", len(out), "个参考场景 →", OUT_JSON)


if __name__ == "__main__":
    main()
