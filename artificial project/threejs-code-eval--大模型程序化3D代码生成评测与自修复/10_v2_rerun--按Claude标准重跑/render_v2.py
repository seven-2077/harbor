# -*- coding: utf-8 -*-
"""render_v2.py —— 对 v2 生成的场景做真实渲染 + 静态检查，指标与 v1 完全一致。

- 渲染：headless Chromium（SwiftShader）、900×620、允许联网（importmap 从 CDN 取 three）
- 指标：render_check.analyze_png（非背景占比/亮度/颜色数/包围盒）+ FPS_JS
- 静态：checker.evaluate（11 项 + node --check）
输出：runs_v2/<rid>/render_v2.json、screenshots_v2/<rid>.png、results_v2.csv
"""
import csv
import json
import os
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
CODE = os.path.join(PROJ, "03_code--实验脚本与数据")
sys.path.insert(0, CODE)
from render_check import FPS_JS, WEBGL_JS, analyze_png  # noqa: E402
from checker import evaluate  # noqa: E402

RUNS = os.path.join(HERE, "runs_v2")
SHOTS = os.path.join(HERE, "screenshots_v2")
PORT = 8753
BASE = f"http://127.0.0.1:{PORT}"
W, H = 900, 620


def start_server():
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT),
                             "--bind", "127.0.0.1", "--directory", HERE],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"{BASE}/", timeout=2)
            return proc
        except Exception:  # noqa: BLE001
            time.sleep(0.3)
    proc.kill()
    raise RuntimeError("静态服务器启动失败")


def render_one(browser, rid):
    html_path = os.path.join(RUNS, rid, "index.html")
    html = open(html_path, encoding="utf-8").read()
    meta = json.load(open(os.path.join(RUNS, rid, "meta.json"), encoding="utf-8"))

    # 静态检查（真实 node --check）
    try:
        st = evaluate(html, min_mesh=int(meta.get("min_mesh", 6)), level=meta.get("level", "L1"))
    except Exception as e:  # noqa: BLE001
        st = {"error": str(e)}

    errors, failed = [], []
    ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1)
    page = ctx.new_page()
    page.set_default_timeout(60000)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("requestfailed", lambda r: failed.append(r.url.split("/")[-1][:60]))
    t0 = time.time()
    try:
        page.goto(f"{BASE}/runs_v2/{rid}/index.html", wait_until="load", timeout=60000)
        page.wait_for_timeout(4500)
        fps = page.evaluate(FPS_JS)
        gl = page.evaluate(WEBGL_JS)
        png = page.screenshot(path=os.path.join(SHOTS, rid + ".png"), timeout=60000)
    except Exception as e:  # noqa: BLE001
        ctx.close()
        return {"run_id": rid, "task_id": meta["task_id"], "group": meta["group"],
                "title": meta["title"], "render_error": f"{type(e).__name__}: {e}",
                "static_score": st.get("completeness_score"), "checks": st.get("checks")}
    ctx.close()
    res = {"run_id": rid, "task_id": meta["task_id"], "level": meta.get("level"),
           "group": meta["group"], "title": meta["title"],
           "load_s": round(time.time() - t0, 1), "fps": fps, "canvas": gl,
           "error_count": len(errors), "errors": errors[:5],
           "n_request_failed": len(failed), "request_failed": failed[:5],
           "static_score": st.get("completeness_score"), "checks": st.get("checks"),
           "n_pass": st.get("n_pass"), "deprecated": (st.get("lex") or {}).get("deprecated"),
           "mesh_estimate": (st.get("lex") or {}).get("mesh_estimate"),
           "code_lines": (st.get("lex") or {}).get("code_lines_nonblank"),
           "tokens": meta.get("tokens_total"), "rounds": len(meta.get("rounds") or [])}
    try:
        res.update(analyze_png(png))
    except Exception as e:  # noqa: BLE001
        res["analyze_error"] = str(e)
    json.dump(res, open(os.path.join(RUNS, rid, "render_v2.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    return res


def main():
    os.makedirs(SHOTS, exist_ok=True)
    only = set(sys.argv[1:])
    ids = sorted(d for d in os.listdir(RUNS)
                 if os.path.isdir(os.path.join(RUNS, d))
                 and os.path.exists(os.path.join(RUNS, d, "index.html")) and os.path.exists(os.path.join(RUNS, d, "meta.json")))
    if only:
        ids = [i for i in ids if i in only]
    srv = start_server()
    out = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=[
                "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swallow-webgl",
                "--disable-gpu-sandbox", "--no-sandbox"])
            for rid in ids:
                r = render_one(browser, rid)
                out.append(r)
                print(f"{rid:10s} static={r.get('static_score')} fps={r.get('fps')} "
                      f"nonbg={r.get('nonbg_ratio')} lum={r.get('brightness_mean')} "
                      f"err={r.get('error_count')} {r.get('render_error','')[:40]}", flush=True)
            browser.close()
    finally:
        srv.kill()

    if out:
        keys = ["run_id", "task_id", "level", "group", "title", "static_score", "n_pass",
                "fps", "nonbg_ratio", "brightness_mean", "brightness_std", "n_colors",
                "bbox_w", "bbox_h", "error_count", "n_request_failed", "mesh_estimate",
                "code_lines", "tokens", "rounds", "render_error"]
        with open(os.path.join(HERE, "results_v2.csv"), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            w.writerows(out)
    print("完成", len(out), "个渲染")


if __name__ == "__main__":
    main()
