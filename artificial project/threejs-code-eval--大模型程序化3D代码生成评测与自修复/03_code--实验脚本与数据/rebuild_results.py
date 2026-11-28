# -*- coding: utf-8 -*-
"""rebuild_results.py —— 对 27 个 run 的 index.html 重新做一次**真实**校验，产出 results.csv。

做的事（全部是真跑，不含任何估算/伪造）：
1. 从 index.html 提取 <script type="module"> 的 JS；
2. `node --check` 真实语法校验；
3. checker.js 词法扫描：废弃 API、Mesh 估计、光源、相机、循环；
4. 汇总 11 项静态检查 → 完整度得分；
5. 读取 render_offline.json / render.json（headless Chromium 真实渲染）中的 fps、非背景占比等渲染指标。

输出：results/results.csv（27 行 + 表头），并打印与旧 meta.json 的一致性核对结果。
"""
import csv
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from checker import evaluate  # noqa: E402

RUNS = os.path.join(HERE, "runs")
OUT = os.path.join(HERE, "results", "results.csv")

FIELDS = [
    "序号", "run_id", "task_id", "level", "group", "title", "min_mesh",
    "html_file", "html_bytes",
    "语法校验node_rc", "语法校验通过", "JS提取方式",
    "静态通过项数", "静态通过率", "完整度得分",
    "废弃API数量", "废弃API清单",
    "Mesh估计", "Mesh原始计数", "几何构造次数",
    "代码行数(非空)", "代码字符数",
    "光源总数", "光源类型",
    "有接地支撑面", "相机lookAt合规", "sRGB写法",
    "渲染_加载秒(离线)", "渲染_fps(离线)", "渲染_fps(联网)",
    "非背景像素占比", "平均亮度", "颜色数",
    "运行时错误数", "请求失败数",
    "与旧meta得分一致",
]


def load_json(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main():
    run_dirs = sorted(d for d in os.listdir(RUNS) if os.path.isdir(os.path.join(RUNS, d)))
    rows, mismatch = [], []

    for idx, run_id in enumerate(run_dirs, 1):
        rd = os.path.join(RUNS, run_id)
        meta = load_json(os.path.join(rd, "meta.json")) or {}
        html_path = os.path.join(rd, "index.html")
        with open(html_path, encoding="utf-8") as f:
            html = f.read()

        res = evaluate(html, min_mesh=int(meta.get("min_mesh", 6)), level=meta.get("level", "L1"))
        lex = res.get("lex") or {}
        dep = lex.get("deprecated") or []

        r_off = load_json(os.path.join(rd, "render_offline.json")) or {}
        r_on = load_json(os.path.join(rd, "render.json")) or {}
        canvas = (r_off.get("canvas") or r_on.get("canvas") or {})

        old_score = ((meta.get("final_result") or {}).get("completeness_score"))
        same = "-" if old_score is None else ("是" if abs(float(old_score) - res["completeness_score"]) < 0.01 else "否")
        if same == "否":
            mismatch.append((run_id, old_score, res["completeness_score"]))

        rows.append({
            "序号": idx,
            "run_id": run_id,
            "task_id": meta.get("task_id", ""),
            "level": meta.get("level", ""),
            "group": meta.get("group", ""),
            "title": meta.get("title", ""),
            "min_mesh": meta.get("min_mesh", ""),
            "html_file": f"runs/{run_id}/index.html",
            "html_bytes": len(html.encode("utf-8")),
            "语法校验node_rc": res.get("syntax_rc"),
            "语法校验通过": "是" if res["checks"]["C2_syntax_node_check"] else "否",
            "JS提取方式": res.get("extract_diag"),
            "静态通过项数": res["n_pass"],
            "静态通过率": res["pass_ratio"],
            "完整度得分": res["completeness_score"],
            "废弃API数量": len(dep),
            "废弃API清单": ";".join(dep),
            "Mesh估计": lex.get("mesh_estimate"),
            "Mesh原始计数": lex.get("mesh_estimate_raw"),
            "几何构造次数": lex.get("n_geometry_ctor"),
            "代码行数(非空)": lex.get("code_lines_nonblank"),
            "代码字符数": lex.get("code_chars"),
            "光源总数": lex.get("n_lights_total"),
            "光源类型": ";".join(lex.get("light_types") or []),
            "有接地支撑面": "是" if res["checks"]["C11_ground_support"] else "否",
            "相机lookAt合规": "是" if res["checks"]["C10_camera_lookat"] else "否",
            "sRGB写法": "是" if lex.get("uses_srgb_color_space") else "否",
            "渲染_加载秒(离线)": r_off.get("load_s"),
            "渲染_fps(离线)": r_off.get("fps"),
            "渲染_fps(联网)": r_on.get("fps"),
            "非背景像素占比": r_off.get("nonbg_ratio"),
            "平均亮度": r_off.get("brightness_mean"),
            "颜色数": r_off.get("n_colors"),
            "运行时错误数": r_off.get("error_count"),
            "请求失败数": r_off.get("n_request_failed"),
            "与旧meta得分一致": same,
        })

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    print(f"✅ 写入 {OUT}：{len(rows)} 行")
    print(f"语法校验通过: {sum(1 for r in rows if r['语法校验通过']=='是')}/{len(rows)}")
    print(f"平均完整度得分: {sum(float(r['完整度得分']) for r in rows)/len(rows):.2f}")
    print(f"与旧 meta 得分不一致: {len(mismatch)} 个 {mismatch}")
    print(f"含废弃 API 的场景: {sum(1 for r in rows if r['废弃API数量'])} 个")


if __name__ == "__main__":
    main()
