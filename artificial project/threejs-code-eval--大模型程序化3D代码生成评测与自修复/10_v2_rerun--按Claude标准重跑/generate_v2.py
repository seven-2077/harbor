# -*- coding: utf-8 -*-
"""generate_v2.py —— 按 v2 约束（Claude 作品标准）重新生成场景。

- A 组：一次直出
- B 组：先出结构化蓝图，再按蓝图写代码
- C 组：直出后按静态检查器反馈自修复，最多 2 轮

可断点续跑：runs_v2/<run_id>/index.html 已存在且非空则跳过。
API 凭据从 /root/agent_work/bot.py 解析到环境变量（不落盘、不打印）。
用法：python generate_v2.py [A|B|C ...] [--tasks L1-1,L2-3] [--force]
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
CODE = os.path.join(PROJ, "03_code--实验脚本与数据")
RUNS = os.path.join(HERE, "runs_v2")
sys.path.insert(0, CODE)

TASKS_V2 = os.path.join(HERE, "tasks_v2.json")


def load_env():
    src = open("/root/agent_work/bot.py", encoding="utf-8").read()

    def grab(name):
        m = re.search(rf'^{name}\s*=\s*"([^"]+)"', src, flags=re.M)
        if not m:
            raise RuntimeError(f"bot.py 里找不到 {name}")
        return m.group(1)

    os.environ["OPENAI_API_KEY"] = grab("API_KEY")
    os.environ["OPENAI_BASE_URL"] = grab("BASE_URL")
    os.environ["AGENT_MODEL"] = grab("MODEL")


def get_llm():
    """流式适配器：接口与 llm_client.chat 一致（返回 (文本, usage)）。"""
    import stream_client

    class _StreamLLM:
        def chat(self, messages, temperature=0.3, max_tokens=32000):
            return stream_client.chat_stream(messages, temperature, max_tokens)

    return _StreamLLM()


def extract_html(text):
    m = re.search(r"```(?:html)?\s*(.*?)```", text, flags=re.S | re.I)
    if m and "<" in m.group(1):
        return m.group(1).strip()
    i = text.find("<!DOCTYPE")
    if i < 0:
        i = text.lower().find("<html")
    if i >= 0:
        j = text.lower().rfind("</html>")
        end = j + 7 if j > 0 else len(text)
        return text[i:end].strip()
    return ""


def build_prompt(task, shared):
    return (f"{task['prompt']}\n\n共享约束（必须全部满足）：\n{shared}\n\n"
            f"任务最低 Mesh 数：{task['min_mesh']}。\n"
            "【输出纪律】直接输出一个完整可运行的 index.html（不要解释、不要自问自答、不要逐步推演）。\n"
            "【篇幅】代码控制在 220 行以内，紧凑写法。")


def run_direct(llm, task, shared):
    txt, usage = llm.chat([{"role": "user", "content": build_prompt(task, shared)}],
                          temperature=0.3, max_tokens=32000)
    return extract_html(txt), [{"stage": "A_direct", **usage}]


def run_blueprint(llm, task, shared):
    bp_prompt = (build_prompt(task, shared) + "\n\n【第一步：只输出结构化蓝图，不要写代码】\n"
                 "按以下格式：\nOBJECTS: name | geometry | position(x,y,z) | scale(x,y,z) | rotation(x,y,z) | color | material\n"
                 "LIGHTS: type | position | color | intensity | animated?\n"
                 "ANIMATION: 每帧更新什么\nCAMERA: position + lookAt（需满足主体占画面 ≥50%）\n"
                 "POST: 雾/天空参数、InstancedMesh 实例数、泛光参数")
    bp, u1 = llm.chat([{"role": "user", "content": bp_prompt}], temperature=0.3, max_tokens=8000)
    code_prompt = (build_prompt(task, shared) + "\n\n【第二步：严格按下面这份蓝图写完整代码，不得改动坐标】\n" + bp)
    txt, u2 = llm.chat([{"role": "user", "content": code_prompt}], temperature=0.3, max_tokens=32000)
    return extract_html(txt), [{"stage": "B_blueprint", **u1}, {"stage": "B_code", **u2}], bp


def run_repair(llm, task, shared, html, max_rounds=2):
    from checker import evaluate, feedback_text
    stages, rounds = [], []
    cur = html
    for r in range(max_rounds + 1):
        try:
            res = evaluate(cur, min_mesh=task["min_mesh"], level=task["level"])
        except Exception as e:  # noqa: BLE001
            print("  [warn] 检查器异常:", e)
            break
        rounds.append({"round": r, "score": res["completeness_score"], "n_pass": res["n_pass"],
                       "fails": [k for k, v in res["checks"].items() if not v]})
        if res["completeness_score"] >= 100 or r == max_rounds:
            break
        fb = feedback_text(res, r + 1)
        msg = (build_prompt(task, shared) + "\n\n【你上一轮写的代码（完整）】\n```html\n" + cur +
               "\n```\n\n" + fb + "\n另外本轮还要满足画面标准：主体占画面≥50%、有雾或天空、重复体用 InstancedMesh、加一层泛光。")
        txt, u = llm.chat([{"role": "user", "content": msg}], temperature=0.3, max_tokens=32000)
        stages.append({"stage": f"C_r{r+1}_repair", **u})
        new = extract_html(txt)
        if new.strip():
            cur = new
    return cur, stages, rounds


def main():
    load_env()
    import llm_client as llm  # noqa: E402  (需要先有环境变量)

    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    force = "--force" in sys.argv
    only_tasks = None
    for a in sys.argv[1:]:
        if a.startswith("--tasks="):
            only_tasks = a.split("=", 1)[1].split(",")

    spec = json.load(open(TASKS_V2, encoding="utf-8"))
    shared = spec["shared_constraints"]
    tasks = spec["tasks"]
    if only_tasks:
        tasks = [t for t in tasks if t["id"] in only_tasks]
    groups = args or ["A", "B", "C"]

    os.makedirs(RUNS, exist_ok=True)
    log = open(os.path.join(HERE, "generate_v2.log"), "a", encoding="utf-8")
    done = 0
    for task in tasks:
        for g in groups:
            rid = f"{task['id']}_{g}"
            rd = os.path.join(RUNS, rid)
            html_path = os.path.join(rd, "index.html")
            if os.path.exists(html_path) and os.path.getsize(html_path) > 500 and not force:
                print(f"[skip] {rid}")
                continue
            os.makedirs(rd, exist_ok=True)
            print(f"[gen ] {rid} ({task['title'][:18]}) …", flush=True)
            stages, rounds, bp = [], [], ""
            try:
                if g == "A":
                    html, stages = run_direct(llm, task, shared)
                elif g == "B":
                    html, stages, bp = run_blueprint(llm, task, shared)
                else:
                    html, stages = run_direct(llm, task, shared)
                    html, more, rounds = run_repair(llm, task, shared, html)
                    stages += more
            except Exception as e:  # noqa: BLE001
                print(f"[fail] {rid}: {type(e).__name__}: {e}", flush=True)
                log.write(f"{rid}\tfail\t{e}\n"); log.flush()
                continue
            if not html or len(html) < 500:
                print(f"[fail] {rid}: 提取失败 len={len(html)}", flush=True)
                log.write(f"{rid}\textract_fail\t{len(html)}\n"); log.flush()
                continue
            open(html_path, "w", encoding="utf-8").write(html)
            meta = {"run_id": rid, "task_id": task["id"], "level": task["level"], "group": g,
                    "title": task["title"], "min_mesh": task["min_mesh"],
                    "model": os.environ["AGENT_MODEL"], "temperature": 0.3,
                    "blueprint_chars": len(bp), "rounds": rounds, "trace": stages,
                    "tokens_total": sum((s.get("tokens_this_call_sum") or s.get("total_tokens") or 0) for s in stages)}
            json.dump(meta, open(os.path.join(rd, "meta.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
            log.write(f"{rid}\tok\t{len(html)} chars\ttokens={meta['tokens_total']}\n"); log.flush()
            print(f"[ok  ] {rid}: {len(html)} chars, rounds={len(rounds)}", flush=True)
            done += 1
    print("完成", done, "个场景")


if __name__ == "__main__":
    main()
