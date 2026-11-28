# -*- coding: utf-8 -*-
"""render_offline.py —— 用本地 vendor 版 Three.js（index_offline.html）真实重渲染，
并通过**本地静态服务 + 主动阻断一切外部网络请求**，证明渲染完全离线、可复现。

为什么需要本地 HTTP 服务：
  ES module（import * as THREE from '...'）在 file:// 协议下会因 CORS（origin 'null'）
  被浏览器拒绝加载本地模块文件；这是浏览器安全策略，不是代码缺陷。
  因此离线验证以 http://127.0.0.1:<port> 提供静态文件，同时 route 拦截并 abort
  所有 *非 127.0.0.1* 的请求 —— 若代码仍隐含 CDN 依赖，则必然加载失败。

输出：runs/<rid>/render_offline.json + screenshots_offline/<rid>.png
      results/render_offline_all.json
用法：python render_offline.py [run_id ...]
"""
import json
import os
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

from render_check import FPS_JS, WEBGL_JS, analyze_png, HERE

RUNS = os.path.join(HERE, "runs")
SHOTS = os.path.join(HERE, "screenshots_offline")
os.makedirs(SHOTS, exist_ok=True)
RES = os.path.join(HERE, "results")
W, H = 900, 620
PORT = 8731
BASE = f"http://127.0.0.1:{PORT}"


def start_server():
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT),
                             "--bind", "127.0.0.1", "--directory", HERE],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"{BASE}/vendor/three.module.js", timeout=2)
            return proc
        except Exception:  # noqa: BLE001
            time.sleep(0.3)
    proc.kill()
    raise RuntimeError("本地静态服务器启动失败")


def render_one(browser, run_id):
    rel = f"runs/{run_id}/index_offline.html"
    if not os.path.isfile(os.path.join(HERE, rel)):
        return None
    errors, failed, warns, blocked = [], [], [], []
    ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1)

    def guard(route):
        url = route.request.url
        if url.startswith(BASE):
            route.continue_()
        else:
            blocked.append(url)
            route.abort()

    ctx.route("http://**", guard)
    ctx.route("https://**", guard)
    page = ctx.new_page()
    page.on("console", lambda m: (errors.append(m.text) if m.type == "error" else
                                  (warns.append(m.text) if m.type == "warning" else None)))
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("requestfailed", lambda r: failed.append(f"{r.url.split('/')[-1]} :: {r.failure}"))
    t0 = time.time()
    try:
        page.goto(f"{BASE}/{rel}", wait_until="load", timeout=45000)
        page.wait_for_timeout(3500)
        fps = page.evaluate(FPS_JS)
        glinfo = page.evaluate(WEBGL_JS)
    except Exception as e:  # noqa: BLE001
        ctx.close()
        return {"run_id": run_id, "error": f"load_failed: {e}", "errors": errors[:10]}
    shot_path = os.path.join(SHOTS, run_id + ".png")
    png = page.screenshot(path=shot_path)
    ctx.close()
    res = {"run_id": run_id, "load_s": round(time.time() - t0, 2), "fps": fps,
           "canvas": glinfo, "error_count": len(errors), "errors": errors[:10],
           "n_request_failed": len(failed), "request_failed": failed[:10],
           "n_network_blocked": len(blocked), "network_blocked": blocked[:10],
           "n_warn": len(warns), "warnings": warns[:6],
           "served_via": "http://127.0.0.1 (local static, 外部请求全部 abort)",
           "screenshot": os.path.relpath(shot_path, HERE)}
    try:
        res.update(analyze_png(png))
    except Exception as e:  # noqa: BLE001
        res["analyze_error"] = str(e)
    json.dump(res, open(os.path.join(RUNS, run_id, "render_offline.json"), "w",
                        encoding="utf-8"), ensure_ascii=False, indent=2)
    return res


def main():
    only = sys.argv[1:] or None
    ids = only or sorted(d for d in os.listdir(RUNS)
                         if os.path.isfile(os.path.join(RUNS, d, "index_offline.html")))
    srv = start_server()
    out = []
    try:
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
                          f"std={r.get('brightness_std')} hue={r.get('distinct_hue_bins')} "
                          f"err={r.get('error_count')} failed={r.get('n_request_failed')} "
                          f"blocked={r.get('n_network_blocked')}", flush=True)
            browser.close()
    finally:
        srv.kill()
    json.dump(out, open(os.path.join(RES, "render_offline_all.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print("完成", len(out), "个离线渲染")


if __name__ == "__main__":
    main()
