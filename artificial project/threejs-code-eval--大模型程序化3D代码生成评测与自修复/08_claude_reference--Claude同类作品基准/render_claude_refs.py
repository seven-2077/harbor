# -*- coding: utf-8 -*-
"""render_claude_refs.py —— 渲染「Claude 同类作品」作为参考基准（本地仓库 + 线上作品两种来源）。

来源与作者声明：
  A. 本地仓库（已 git clone 到 /root/agent_work/_ref_claude）
     - cgr-ai/terrain_world_fable        Claude Fable 5，单提示词整座岛（四季 + 昼夜）
     - Leonxlnx/halo-above-the-clouds    Claude Code (Opus 5.5)，蓝调时刻山间环形餐厅
     - soheyltaheri/modern-house-3d      Claude 3.5 Sonnet artifacts，现代别墅室内
     - mehdeh/galaxy-particle-simulator  Claude Sonnet 4.5，单提示词星系粒子
     - pulkitxm/claude-directory 的 sidi-bou-said-3d-walk
  B. 线上作品（fablelist / awesome-fable-5.2 收录，作者标注为 Claude Fable 5.2；Opus 5.5 来自 awesome-claude-opus-5.5）
     每个 url 都来自上述公开索引，索引说明「链接已人工打开核验」。

统一用同一 headless Chromium（SwiftShader）、900×620 视口、同一像素统计（render_check.analyze_png）。
单个作品失败（超时/白屏）不会中断整批，结果里记 error。
"""
import json
import os
import signal
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(PROJ, "03_code--实验脚本与数据"))
from render_check import FPS_JS, WEBGL_JS, analyze_png  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SHOTS = os.path.join(HERE, "shots")
SRC_ROOT = "/root/agent_work/_ref_claude"
PORT = 8742
BASE = f"http://127.0.0.1:{PORT}"
W, H = 900, 620
NAV_TIMEOUT, SETTLE_MS, SHOT_TIMEOUT, ALARM_S = 45000, 5000, 120000, 80
ALARM_LOCAL_S = 260

WORKS = [
    # ---- 本地仓库（模型作者公开声明）----
    {"id": "fable_terrain_island", "model": "Claude Fable 5", "task": "L3-3 昼夜循环小岛",
     "src": "local", "rel": "terrain_world_fable/index.html",
     "claim": "单提示词生成的整座岛：分形地形 + 半透明海水 + 四季配色 + 昼夜循环"},
    {"id": "opus55_halo_bluehour", "model": "Claude Code (Opus 5.5)", "task": "L3-1 黄昏/蓝调时刻街景",
     "src": "local", "rel": "halo-above-the-clouds/index.html",
     "claim": "蓝调时刻的山间环形餐厅 + 云海 + 雪山，实时光照"},
    {"id": "sonnet45_house_interior", "model": "Claude 3.5 Sonnet", "task": "L2-3 室内房间 / L2-2 小房子",
     "src": "local", "rel": "modern-house-3d/index.html",
     "claim": "现代别墅室内漫游，单文件程序化几何与光照"},
    {"id": "sonnet45_galaxy", "model": "Claude Sonnet 4.5", "task": "L3-2 呼吸灯光秀",
     "src": "local", "rel": "galaxy-particle-simulator/index.html",
     "claim": "单提示词「一个 HTML 文件里用 Three.js 生成数千粒子星系」"},
    {"id": "claude_sidi_village", "model": "Claude（claude-directory 收录）", "task": "L3-1 街景 / L2-2 建筑",
     "src": "local", "rel": "claude-directory/3d-games/sidi-bou-said-3d-walk/index.html",
     "claim": "单文件重建突尼斯蓝白小镇，第一人称漫游"},

    # ---- 线上作品（Fable 5.2 / Opus 5.5，来自公开索引）----
    {"id": "f52_sky_islands", "model": "Claude Fable 5.2", "task": "L3-3 昼夜循环小岛",
     "src": "url", "url": "https://starknightt.github.io/sky-islands",
     "claim": "浮空岛 + 瀑布 + 云海，单个 HTML 文件飞行穿越"},
    {"id": "f52_blue_hour", "model": "Claude Fable 5.2", "task": "L3-1 黄昏街景（多光源）",
     "src": "url", "url": "https://patch.gg/play/blendi/the-blue-hour",
     "claim": "装饰艺术风格夜色城市，全部由代码绘制（开源）"},
    {"id": "f52_summer_festival", "model": "Claude Fable 5.2", "task": "L3-1 街景 / L2-2 建筑",
     "src": "url", "url": "https://starknightt.github.io/summer-festival/",
     "claim": "动漫风格海边小镇夏日祭，可行走"},
    {"id": "f52_lantern_town", "model": "Claude Fable 5.2", "task": "L3-2 呼吸灯光秀 / L2-2 建筑",
     "src": "url", "url": "https://zalo.github.io/LanternTown/town/",
     "claim": "灯笼照亮的城镇广场，资产参数化定义、光照烘焙"},
    {"id": "f52_pixel_village", "model": "Claude Fable 5.2", "task": "L2-2 小房子",
     "src": "url", "url": "https://patch.gg/blendi/pixel-village",
     "claim": "海边悬崖上的像素村庄，黄昏光线下每个像素都由代码绘制"},
    {"id": "f52_light_debris", "model": "Claude Fable 5.2", "task": "L1-3 抽象构成 / L3-2 灯光",
     "src": "url", "url": "https://nkondo-ft.github.io/light-and-debris/",
     "claim": "十万枚碎片随光移动散射，位置/速度/旋转逐片计算"},
    {"id": "f52_galaxy_dive", "model": "Claude Fable 5.2", "task": "L1-2 太阳系 / L3-2 灯光",
     "src": "url", "url": "https://galaxy-dive.vercel.app",
     "claim": "飞入星系的可交互场景"},
    {"id": "f52_code_planet", "model": "Claude Fable 5.2", "task": "L1-2 太阳系 / L3-3 小岛",
     "src": "url", "url": "https://planet.tokyoaivisuals.club/",
     "claim": "不到 320KB 代码做出整颗行星：海、草甸、樱花、升空"},
    {"id": "f52_papertrails", "model": "Claude Fable 5.2", "task": "L1-1 几何体陈列",
     "src": "url", "url": "https://xikhar.github.io/papertrails/",
     "claim": "无限延伸的立体书纸世界：树/房屋/小山从地面折叠升起"},
    {"id": "f52_calibre_watch", "model": "Claude Fable 5.2", "task": "L2-1 真实比例物体",
     "src": "url", "url": "https://calibre-watch-snowy.vercel.app/",
     "claim": "无参考图，一句提示词一次生成的腕表（three.js + WebGPU）"},

    # ---- Opus 5.5（来自 awesome-claude-opus-5.5 收录）----
    {"id": "opus55_bosphore", "model": "Claude Opus 5.5", "task": "L3-1 街景 / L2-2 建筑",
     "src": "url", "url": "https://bosphore-1819.vercel.app",
     "claim": "1819 年博斯普鲁斯海峡场景（索引收录，作者标注 Opus 5.5）"},
    {"id": "opus55_let_there_be", "model": "Claude Opus 5.5", "task": "L3-2 灯光 / L1-2 天体",
     "src": "url", "url": "https://mia-ai.net/experiments/let-there-be.html",
     "claim": "「要有光」主题实验（索引收录，作者标注 Opus 5.5）"},
    {"id": "opus55_greifswald", "model": "Claude Opus 5.5", "task": "L3-1 街景",
     "src": "url", "url": "https://leichtbier.github.io/living-greifswald/",
     "claim": "可生活的格赖夫斯瓦尔德小城（索引收录）"},
]


def start_server():
    proc = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT),
                             "--bind", "127.0.0.1", "--directory", SRC_ROOT],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            urllib.request.urlopen(f"{BASE}/", timeout=2)
            return proc
        except Exception:  # noqa: BLE001
            time.sleep(0.3)
    proc.kill()
    raise RuntimeError("静态服务器启动失败")


def target_url(w):
    return f"{BASE}/{w['rel']}" if w["src"] == "local" else w["url"]


def render_one(browser, w):
    if w["src"] == "local" and not os.path.exists(os.path.join(SRC_ROOT, w["rel"])):
        return {**w, "error": "file_missing"}
    errors, failed = [], []
    ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1)
    page = ctx.new_page()
    page.set_default_timeout(NAV_TIMEOUT)
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("requestfailed", lambda r: failed.append(r.url.split("/")[-1][:60]))
    t0 = time.time()
    try:
        page.goto(target_url(w), wait_until="domcontentloaded", timeout=NAV_TIMEOUT)
        page.wait_for_timeout(SETTLE_MS)
        fps = page.evaluate(FPS_JS)
        gl = page.evaluate(WEBGL_JS)
    except Exception as e:  # noqa: BLE001
        ctx.close()
        return {**w, "error": f"load_failed: {e}", "errors": errors[:5]}
    shot = os.path.join(SHOTS, w["id"] + ".png")
    try:
        png = page.screenshot(path=shot, timeout=SHOT_TIMEOUT, animations="disabled")
    except Exception as e:  # noqa: BLE001
        ctx.close()
        return {**w, "error": f"screenshot_failed: {e}", "fps": fps,
                "error_count": len(errors), "errors": errors[:5]}
    ctx.close()
    res = {**w, "url_used": target_url(w), "load_s": round(time.time() - t0, 1),
           "fps": fps, "canvas": gl, "error_count": len(errors), "errors": errors[:5],
           "n_request_failed": len(failed), "request_failed": failed[:5],
           "screenshot": os.path.relpath(shot, HERE)}
    try:
        res.update(analyze_png(png))
    except Exception as e:  # noqa: BLE001
        res["analyze_error"] = str(e)
    return res


def main():
    os.makedirs(SHOTS, exist_ok=True)
    only = set(sys.argv[1:])
    items = [w for w in WORKS if not only or w["id"] in only]
    srv = start_server()
    out = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=[
                "--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swallow-webgl",
                "--disable-gpu-sandbox", "--no-sandbox"])
            def _alarm(signum, frame):
                raise TimeoutError(f"per-item watchdog {ALARM_S}s")

            signal.signal(signal.SIGALRM, _alarm)
            for w in items:
                limit = ALARM_LOCAL_S if w["src"] == "local" else ALARM_S
                signal.alarm(limit)
                try:
                    r = render_one(browser, w)
                except TimeoutError:
                    r = {**w, "error": f"timeout_{limit}s（页面过重或死循环）"}
                except Exception as e:  # noqa: BLE001
                    r = {**w, "error": f"exception: {type(e).__name__}: {e}"}
                finally:
                    signal.alarm(0)
                out.append(r)
                print(f"{w['id']:24s} fps={r.get('fps')} nonbg={r.get('nonbg_ratio')} "
                      f"lum={r.get('brightness_mean')} colors={r.get('n_colors')} "
                      f"err={r.get('error_count')} fail={r.get('n_request_failed')} {r.get('error','')}",
                      flush=True)
                json.dump(out, open(os.path.join(HERE, "claude_refs_render.json"), "w",
                                    encoding="utf-8"), ensure_ascii=False, indent=2)
            browser.close()
    finally:
        srv.kill()
    print("完成", len(out), "个 Claude 作品渲染")


if __name__ == "__main__":
    main()
