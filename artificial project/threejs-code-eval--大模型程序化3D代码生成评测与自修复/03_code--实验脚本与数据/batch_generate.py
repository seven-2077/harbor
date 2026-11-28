# -*- coding: utf-8 -*-
"""batch_generate.py —— 真实调用 LLM 批量生成 9 个任务 × 3 组对照（A/B/C）的 Three.js 单文件场景。

组别定义：
  A 直接生成（direct）：一次提示词 → HTML
  B 先蓝图后代码（blueprint）：第一次调用产出结构化蓝图（物体清单/坐标/动画），第二次调用据蓝图写代码
  C 静态检查器驱动自修复（self-repair）：先同 A 生成初稿，跑 checker.py，若存在 FAIL 则带着结构化反馈最多修 2 轮

所有产物落盘到 runs/<run_id>/，全过程 token 用量写入 logs/calls.jsonl（不含任何密钥）。
"""
import json
import os
import re
import sys
import time
import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import checker  # noqa: E402
from llm_client import chat, MODEL  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
RUNS_DIR = os.path.join(HERE, "runs")
LOGS_DIR = os.path.join(HERE, "logs")
MAX_REPAIR_ROUNDS = 2
TEMPERATURE = 0.3


# ------------------------------------------------------------------ 工具
def extract_html(text):
    """从模型输出中稳健提取 HTML 全文。"""
    if not text:
        return ""
    m = re.search(r"```(?:html|HTML)?\s*\n(.*?)```", text, flags=re.S)
    if m:
        body = m.group(1)
    else:
        body = text
    i = body.lower().find("<!doctype")
    if i < 0:
        i = body.lower().find("<html")
    if i > 0:
        body = body[i:]
    j = body.lower().rfind("</html>")
    if j >= 0:
        body = body[: j + len("</html>")]
    return body.strip()


def save_run(run_id, html, meta):
    d = os.path.join(RUNS_DIR, run_id)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    return d


_call_log_path = os.path.join(LOGS_DIR, "calls.jsonl")


def logged_chat(run_id, stage, messages, max_tokens):
    t0 = time.time()
    txt, usage = chat(messages, temperature=TEMPERATURE, max_tokens=max_tokens)
    dt = round(time.time() - t0, 2)
    rec = {
        "ts": datetime.datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "run_id": run_id, "stage": stage, "model": MODEL,
        "temperature": TEMPERATURE, "latency_s": dt,
        "prompt_tokens": usage.get("prompt_tokens"),
        "completion_tokens": usage.get("completion_tokens"),
        "total_tokens": usage.get("total_tokens"),
        "out_chars": len(txt or ""),
    }
    os.makedirs(LOGS_DIR, exist_ok=True)
    with open(_call_log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(f"    [{stage}] {dt}s, out={len(txt or '')}chars, tokens={usage.get('total_tokens')}")
    return txt, usage, dt


BP_SYSTEM = (
    "你是资深 Three.js 场景规划师。你的任务是**只写蓝图，不写代码**。"
    "输出严格的 Markdown 结构，便于后续转成代码。"
)
BP_USER_TMPL = """任务描述：
{prompt}

硬性约束（后续写代码时必须遵守）：
{shared}

请输出蓝图，必须包含以下小节，用列表逐条给出可执行的数值：
1. 场景尺度与坐标系：单位、世界范围、地面 y 值。
2. 物体清单表：编号 | 名称 | 几何体类名(THREE.XXXGeometry) | 三个尺寸参数 | position(x,y,z) | rotation(若有) | 材质类名+颜色(hex)+metalness+roughness。数量必须满足任务要求的 Mesh 数量。
3. 光源清单：类型 | 颜色 | intensity | position | 是否投影。
4. 相机：类型、fov、position、lookAt。
5. 动画与交互：逐条列出每帧要更新的对象与公式（例如 planet.position.x = R*Math.cos(t*speed)）。
6. 渲染设置：renderer 参数、toneMapping、resize 处理。
只输出蓝图文本，不要输出任何 HTML 或 JS 代码。"""

CODE_SYSTEM = (
    "你是精通 Three.js(r160) 的前端工程师。你只输出代码，不输出任何解释。"
    "严格按照给定蓝图实现，蓝图中的坐标/尺寸/颜色必须真实写进代码。"
)
CODE_USER_TMPL = """请根据下面的蓝图与硬性约束，写出完整的单文件 index.html。

【任务描述】
{prompt}

【蓝图】
{blueprint}

【硬性约束】
{shared}

输出要求：只输出一个 ```html 代码块，内容为完整可直接运行的 index.html，不要任何解释文字。"""

DIRECT_SYSTEM = (
    "你是精通 Three.js(r160) 的前端工程师。你只输出代码，不输出任何解释。"
)
DIRECT_USER_TMPL = """{prompt}

{shared}

输出要求：只输出一个 ```html 代码块，内容为完整可直接运行的 index.html，不要任何解释文字。"""

REPAIR_SYSTEM = (
    "你是 Three.js 调试专家。你会收到静态检查器的失败项与上一轮改动摘要，"
    "需要做出最小必要修改并输出完整的 index.html。只输出代码，不要解释。"
)
REPAIR_USER_TMPL = """你上一轮生成的 index.html 未通过静态检查。

【任务描述】
{prompt}

【硬性约束】
{shared}

【上一轮完整代码】
```html
{prev_html}
```

{feedback}

输出要求：只输出一个 ```html 代码块，内容为完整的 index.html。"""


# ------------------------------------------------------------------ 三种流程
def gen_A(task, shared, run_id):
    msg = [{"role": "system", "content": DIRECT_SYSTEM},
           {"role": "user", "content": DIRECT_USER_TMPL.format(prompt=task["prompt"], shared=shared)}]
    txt, usage, dt = logged_chat(run_id, "A_direct", msg, 32000)
    html = extract_html(txt)
    r = checker.evaluate(html, min_mesh=task["min_mesh"], level=task["level"]) if html else None
    return {"html": html, "final_result": r, "rounds": [],
            "tokens_total": usage.get("total_tokens") or 0, "latency_total": dt,
            "trace": [{"stage": "A_direct", "tokens": usage.get("total_tokens"), "latency_s": dt}]}


def gen_B(task, shared, run_id):
    msg1 = [{"role": "system", "content": BP_SYSTEM},
            {"role": "user", "content": BP_USER_TMPL.format(prompt=task["prompt"], shared=shared)}]
    bp, u1, d1 = logged_chat(run_id, "B_blueprint", msg1, 12000)
    msg2 = [{"role": "system", "content": CODE_SYSTEM},
            {"role": "user", "content": CODE_USER_TMPL.format(prompt=task["prompt"], blueprint=bp, shared=shared)}]
    txt2, u2, d2 = logged_chat(run_id, "B_code", msg2, 32000)
    html = extract_html(txt2)
    r = checker.evaluate(html, min_mesh=task["min_mesh"], level=task["level"]) if html else None
    tok = (u1.get("total_tokens") or 0) + (u2.get("total_tokens") or 0)
    return {"html": html, "blueprint": bp, "final_result": r, "rounds": [],
            "tokens_total": tok, "latency_total": d1 + d2,
            "trace": [{"stage": "B_blueprint", "tokens": u1.get("total_tokens"), "latency_s": d1},
                      {"stage": "B_code", "tokens": u2.get("total_tokens"), "latency_s": d2}]}


def gen_C(task, shared, run_id):
    msg = [{"role": "system", "content": DIRECT_SYSTEM},
           {"role": "user", "content": DIRECT_USER_TMPL.format(prompt=task["prompt"], shared=shared)}]
    txt, usage, dt = logged_chat(run_id, "C_r0_initial", msg, 32000)
    html = extract_html(txt)
    tok = usage.get("total_tokens") or 0
    lat = dt
    trace = [{"stage": "C_r0_initial", "tokens": usage.get("total_tokens"), "latency_s": dt}]
    r0 = checker.evaluate(html, min_mesh=task["min_mesh"], level=task["level"]) if html else None
    rounds = [{"round": 0, "score": (r0 or {}).get("completeness_score"),
               "n_pass": (r0 or {}).get("n_pass"),
               "fails": [k for k, v in (r0 or {}).get("checks", {}).items() if not v]}]

    prev_html = html
    cur = r0
    for rd in range(1, MAX_REPAIR_ROUNDS + 1):
        fails = [k for k, v in (cur or {}).get("checks", {}).items() if not v]
        if not fails:
            break
        prev_js, _ = checker.extract_module_js(prev_html)
        fb = checker.feedback_text(cur, rd)
        msg = [{"role": "system", "content": REPAIR_SYSTEM},
               {"role": "user", "content": REPAIR_USER_TMPL.format(
                   prompt=task["prompt"], shared=shared, prev_html=prev_html, feedback=fb)}]
        txt_r, u_r, d_r = logged_chat(run_id, f"C_r{rd}_repair", msg, 32000)
        new_html = extract_html(txt_r)
        tok += u_r.get("total_tokens") or 0
        lat += d_r
        trace.append({"stage": f"C_r{rd}_repair", "tokens": u_r.get("total_tokens"), "latency_s": d_r})
        if not new_html.strip():
            rounds.append({"round": rd, "score": None, "n_pass": 0, "fails": ["EMPTY_OUTPUT"]})
            break
        new_r = checker.evaluate(new_html, min_mesh=task["min_mesh"], level=task["level"])
        new_js, _ = checker.extract_module_js(new_html)
        rounds.append({"round": rd,
                       "score": new_r["completeness_score"], "n_pass": new_r["n_pass"],
                       "fails": [k for k, v in new_r["checks"].items() if not v],
                       "diff": checker.diff_summary(prev_js, new_js, max_items=10)})
        prev_html = new_html
        cur = new_r
    return {"html": prev_html, "final_result": cur, "rounds": rounds,
            "tokens_total": tok, "latency_total": lat, "trace": trace}


GENERATORS = {"A": gen_A, "B": gen_B, "C": gen_C}


def main(only_groups=None, only_tasks=None):
    tasks_cfg = json.load(open(os.path.join(HERE, "tasks.json"), encoding="utf-8"))
    shared = tasks_cfg["shared_constraints"]
    tasks = tasks_cfg["tasks"]
    if only_tasks:
        tasks = [t for t in tasks if t["id"] in only_tasks]
    groups = only_groups or ["A", "B", "C"]

    os.makedirs(RUNS_DIR, exist_ok=True)
    manifest = []
    for task in tasks:
        for g in groups:
            run_id = f"{task['id']}_{g}"
            print(f"\n=== {run_id} ({task['title']}) ===")
            t0 = time.time()
            try:
                out = GENERATORS[g](task, shared, run_id)
            except Exception as e:  # noqa: BLE001
                print(f"  [ERROR] {run_id}: {type(e).__name__}: {e}")
                manifest.append({"run_id": run_id, "status": "error", "error": str(e)[:300]})
                continue
            wall = round(time.time() - t0, 1)
            d = save_run(run_id, out["html"], {
                "run_id": run_id, "task_id": task["id"], "level": task["level"],
                "group": g, "title": task["title"], "min_mesh": task["min_mesh"],
                "model": MODEL, "temperature": TEMPERATURE,
                "final_result": out["final_result"], "rounds": out["rounds"],
                "tokens_total": out["tokens_total"], "latency_total": out["latency_total"],
                "wall_s": wall, "trace": out["trace"],
                "blueprint_chars": len(out.get("blueprint") or ""),
            })
            fr = out["final_result"] or {}
            print(f"  -> score={fr.get('completeness_score')} n_pass={fr.get('n_pass')} "
                  f"mesh_est={((fr.get('lex') or {}).get('mesh_estimate'))} tokens={out['tokens_total']}")
            manifest.append({"run_id": run_id, "status": "ok",
                             "score": fr.get("completeness_score"), "n_pass": fr.get("n_pass")})
            with open(os.path.join(LOGS_DIR, "manifest.json"), "w", encoding="utf-8") as f:
                json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("\n完成。runs/ 与 logs/ 已写入。")


if __name__ == "__main__":
    og = None
    ot = None
    args = sys.argv[1:]
    for i, a in enumerate(args):
        if a == "--groups":
            og = [x.strip() for x in args[i + 1].split(",")]
        if a == "--tasks":
            ot = [x.strip() for x in args[i + 1].split(",")]
    main(og, ot)
