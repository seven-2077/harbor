# -*- coding: utf-8 -*-
"""run_jobs.py —— 并发跑 generate_v2 的任务（A/B/C 三组 × 9 任务），每项独立、可断点续跑。

用法：python run_jobs.py [--workers 4] [--groups A,B,C] [--tasks L1-1,...] [--force]
每个场景一个线程；失败不会中断其他场景，结果写 jobs_v2.json。
"""
import argparse
import json
import os
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
CODE = os.path.join(PROJ, "03_code--实验脚本与数据")
RUNS = os.path.join(HERE, "runs_v2")
sys.path.insert(0, HERE)
sys.path.insert(0, CODE)

import generate_v2 as G  # noqa: E402


def one(task, group, shared, llm, force):
    rid = f"{task['id']}_{group}"
    rd = os.path.join(RUNS, rid)
    html_path = os.path.join(rd, "index.html")
    if os.path.exists(html_path) and os.path.getsize(html_path) > 500 and not force:
        return {"rid": rid, "status": "skip"}
    os.makedirs(rd, exist_ok=True)
    stages, rounds, bp = [], [], ""
    if group == "A":
        html, stages = G.run_direct(llm, task, shared)
    elif group == "B":
        html, stages, bp = G.run_blueprint(llm, task, shared)
    else:
        html, stages = G.run_direct(llm, task, shared)
        html, more, rounds = G.run_repair(llm, task, shared, html)
        stages += more
    if not html or len(html) < 500:
        return {"rid": rid, "status": "extract_fail", "chars": len(html or "")}
    open(html_path, "w", encoding="utf-8").write(html)
    meta = {"run_id": rid, "task_id": task["id"], "level": task["level"], "group": group,
            "title": task["title"], "min_mesh": task["min_mesh"],
            "model": os.environ["AGENT_MODEL"], "temperature": 0.3,
            "blueprint_chars": len(bp), "rounds": rounds, "trace": stages,
            "tokens_total": sum((s.get("tokens_this_call_sum") or s.get("total_tokens") or 0) for s in stages)}
    json.dump(meta, open(os.path.join(rd, "meta.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    return {"rid": rid, "status": "ok", "chars": len(html), "rounds": len(rounds),
            "tokens": meta["tokens_total"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--groups", default="A,B,C")
    ap.add_argument("--tasks", default="")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()

    G.load_env()
    llm = G.get_llm()

    spec = json.load(open(G.TASKS_V2, encoding="utf-8"))
    shared = spec["shared_constraints"]
    tasks = spec["tasks"]
    if a.tasks:
        keep = a.tasks.split(",")
        tasks = [t for t in tasks if t["id"] in keep]
    groups = a.groups.split(",")
    os.makedirs(RUNS, exist_ok=True)

    jobs = [(t, g) for t in tasks for g in groups]
    print(f"共 {len(jobs)} 个场景，{a.workers} 并发", flush=True)
    results = []
    with ThreadPoolExecutor(max_workers=a.workers) as ex:
        futs = {ex.submit(one, t, g, shared, llm, a.force): (t["id"], g) for t, g in jobs}
        for f in as_completed(futs):
            tid, g = futs[f]
            try:
                r = f.result()
            except Exception as e:  # noqa: BLE001
                r = {"rid": f"{tid}_{g}", "status": "error",
                     "error": f"{type(e).__name__}: {e}", "tb": traceback.format_exc()[-400:]}
            results.append(r)
            print(f"  {r.get('rid'):10s} {r.get('status'):12s} "
                  f"chars={r.get('chars','')} rounds={r.get('rounds','')} "
                  f"tokens={r.get('tokens','')} {r.get('error','')}", flush=True)
            json.dump(results, open(os.path.join(HERE, "jobs_v2.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=2)
    ok = sum(1 for r in results if r.get("status") == "ok")
    print(f"\n完成：ok {ok} / {len(results)}")


if __name__ == "__main__":
    main()
