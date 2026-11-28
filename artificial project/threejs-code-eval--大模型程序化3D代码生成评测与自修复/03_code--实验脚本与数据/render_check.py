# -*- coding: utf-8 -*-
"""render_check.py —— 用 Playwright + 无头 Chromium(SwiftShader) 真实渲染 runs/ 下的 index.html。

采集的真实信号（全部落盘，不伪造）：
  * error_count / errors        page console error + uncaught exception
  * request_failed              网络请求失败（CDN 加载失败等）
  * webgl_warnings
  * rendered                    是否成功调用 renderer.render（由 canvas 非空像素占比推断）
  * nonbg_ratio                 非背景色像素占比（判断画面是否有内容）
  * brightness_mean / brightness_std   截图灰度均值与标准差（判断是否有层次/是否全黑）
  * n_colors                    截图量化后的颜色数（判断是否过于单调）
  * distinct_hue_bins           色相直方图非零桶数
  * bbox_ink                    非背景像素包围盒占比（判断内容是否居中、是否溢出）
  * fps                         1 秒内 requestAnimationFrame 帧数（真实测帧率）

用法：
  python render_check.py            # 渲染所有 runs/*/index.html
  python render_check.py L1-1_A     # 只渲染指定 run
输出：runs/<run_id>/render.json + screenshots/<run_id>.png
"""
import json
import os
import sys
import time
from io import BytesIO

from PIL import Image
from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs")
SHOTS = os.path.join(HERE, "screenshots")
os.makedirs(SHOTS, exist_ok=True)

W, H = 900, 620

FPS_JS = """
() => new Promise(res => {
  let n = 0; const t0 = performance.now();
  function tick(){ n++; if (performance.now() - t0 < 1000) requestAnimationFrame(tick); else res(n); }
  requestAnimationFrame(tick);
})
"""

WEBGL_JS = """
() => {
  const c = document.querySelector('canvas');
  if (!c) return {has_canvas: false};
  const gl = c.getContext('webgl2') || c.getContext('webgl');
  return {has_canvas: true, w: c.width, h: c.height, has_ctx: !!gl,
          renderer: gl ? (gl.getParameter(gl.VERSION) || '') : ''};
}
"""


def analyze_png(png_bytes):
    img = Image.open(BytesIO(png_bytes)).convert("RGB")
    img = img.resize((240, 165))
    px = list(img.convert("RGB").tobytes() and img.getdata())
    n = len(px)
    # 背景色 = 四角采样众数
    corners = [img.getpixel(p) for p in [(0, 0), (239, 0), (0, 164), (239, 164)]]
    bg = max(set(corners), key=corners.count)

    def near(c, ref, tol=10):
        return all(abs(c[i] - ref[i]) <= tol for i in range(3))

    nonbg = [p for p in px if not near(p, bg)]
    gray = [0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2] for p in px]
    mean = sum(gray) / n
    # 内容区亮度：只统计非背景像素，避免"把背景刷亮"抬高整体亮度
    nonbg_idx = [i for i, p in enumerate(px) if not near(p, bg)]
    nonbg_mean = (sum(gray[i] for i in nonbg_idx) / len(nonbg_idx)) if nonbg_idx else 0.0
    std = (sum((g - mean) ** 2 for g in gray) / n) ** 0.5

    q = img.quantize(colors=64, method=Image.MEDIANCUT)
    n_colors = len(set(q.getdata()))

    import colorsys
    hue_bins = set()
    for p in nonbg[:: max(1, len(nonbg) // 3000)]:
        h, s, v = colorsys.rgb_to_hsv(p[0] / 255, p[1] / 255, p[2] / 255)
        if s > 0.18 and v > 0.15:
            hue_bins.add(int(h * 12))
    # 内容包围盒
    xs, ys = [], []
    for i, p in enumerate(px):
        if not near(p, bg):
            xs.append(i % 240)
            ys.append(i // 240)
    if xs:
        bw = (max(xs) - min(xs) + 1) / 240
        bh = (max(ys) - min(ys) + 1) / 165
        cx = (max(xs) + min(xs)) / 2 / 240
    else:
        bw = bh = cx = 0.0
    return {
        "nonbg_ratio": round(len(nonbg) / n, 4),
        "nonbg_brightness_mean": round(nonbg_mean, 1),
        "bg_color": list(bg),
        "brightness_mean": round(mean, 1),
        "brightness_std": round(std, 1),
        "n_colors": n_colors,
        "distinct_hue_bins": len(hue_bins),
        "bbox_w": round(bw, 3), "bbox_h": round(bh, 3), "bbox_cx": round(cx, 3),
    }


def render_one(browser, run_id, shot=True):
    html_path = os.path.join(RUNS, run_id, "index.html")
    if not os.path.isfile(html_path):
        return None
    errors, failed, warns = [], [], []
    ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1)
    page = ctx.new_page()
    page.on("console", lambda m: (errors.append(m.text) if m.type == "error" else
                                  (warns.append(m.text) if m.type == "warning" else None)))
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("requestfailed", lambda r: failed.append(f"{r.url.split('/')[-1]} :: {r.failure}"))
    t0 = time.time()
    try:
        page.goto("file://" + html_path, wait_until="load", timeout=45000)
        page.wait_for_timeout(3500)
        fps = page.evaluate(FPS_JS)
        glinfo = page.evaluate(WEBGL_JS)
    except Exception as e:  # noqa: BLE001
        ctx.close()
        return {"run_id": run_id, "error": f"load_failed: {e}", "errors": errors[:10],
                "request_failed": failed[:10]}
    shot_path = os.path.join(SHOTS, run_id + ".png")
    png = page.screenshot(path=shot_path) if shot else page.screenshot()
    ctx.close()
    res = {"run_id": run_id, "load_s": round(time.time() - t0, 2), "fps": fps,
           "canvas": glinfo, "error_count": len(errors), "errors": errors[:10],
           "n_request_failed": len(failed), "request_failed": failed[:10],
           "n_warn": len(warns), "warnings": warns[:6],
           "screenshot": os.path.relpath(shot_path, HERE)}
    try:
        res.update(analyze_png(png))
    except Exception as e:  # noqa: BLE001
        res["analyze_error"] = str(e)
    with open(os.path.join(RUNS, run_id, "render.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    return res


def main():
    only = sys.argv[1:] or None
    ids = only or sorted(d for d in os.listdir(RUNS)
                         if os.path.isfile(os.path.join(RUNS, d, "index.html")))
    out = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=[
            "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swallow-webgl",
            "--disable-gpu-sandbox", "--no-sandbox",
        ])
        for rid in ids:
            r = render_one(browser, rid)
            if r:
                out.append(r)
                print(f"{rid:10s} fps={r.get('fps')} nonbg={r.get('nonbg_ratio')} "
                      f"std={r.get('brightness_std')} colors={r.get('n_colors')} "
                      f"err={r.get('error_count')} reqfail={r.get('n_request_failed')} "
                      f"hue={r.get('distinct_hue_bins')}")
        browser.close()
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    with open(os.path.join(HERE, "results", "render_all.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
