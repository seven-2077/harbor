# -*- coding: utf-8 -*-
"""checker.py —— 从 HTML 中提取 JS，真实执行 node --check，并结合 checker.js 词法统计产出 11 项检查结果。

不依赖浏览器/GPU；渲染视觉正确性不在本检查器覆盖范围内（在报告中标为未实测）。
"""
import json
import os
import re
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CHECKER_JS = os.path.join(HERE, "checker.js")


# ---------------------------------------------------------------- HTML -> JS
def extract_module_js(html):
    """提取 <script type="module"> 内容；若无则取最长的普通 <script> 块。返回 (js, 诊断信息)。"""
    blocks = []
    for m in re.finditer(r"<script([^>]*)>(.*?)</script>", html, flags=re.S | re.I):
        attrs, body = m.group(1), m.group(2)
        if re.search(r"importmap", attrs, re.I):
            continue
        if re.search(r"type\s*=\s*['\"]module['\"]", attrs, re.I):
            blocks.append(("module", body))
        elif not re.search(r"type\s*=", attrs, re.I):
            blocks.append(("classic", body))
        else:
            blocks.append(("other", body))
    if not blocks:
        return "", "no_script_block"
    modules = [b for kind, b in blocks if kind == "module"]
    if modules:
        js = "\n;\n".join(modules)
        diag = "module"
    else:
        js = max((b for _, b in blocks), key=len)
        diag = "classic_longest"
    return js, diag


def node_check(js_src, workdir=None):
    """真实运行 node --check，返回 (passed, rc, stderr_first_lines)。"""
    workdir = workdir or tempfile.mkdtemp(prefix="chk_")
    path = os.path.join(workdir, "scene_check.mjs")
    with open(path, "w", encoding="utf-8") as f:
        f.write(js_src)
    try:
        p = subprocess.run(["node", "--check", path], capture_output=True, text=True, timeout=60)
        err = "\n".join([l for l in (p.stderr or "").strip().splitlines()[:6]])
        return p.returncode == 0, p.returncode, err
    except subprocess.TimeoutExpired:
        return False, -9, "node --check timeout"
    finally:
        pass


def lexical_stats(js_src):
    """调用 checker.js 得到词法统计。"""
    with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as f:
        f.write(js_src)
        tmp = f.name
    try:
        p = subprocess.run(["node", CHECKER_JS, tmp], capture_output=True, text=True, timeout=60)
        if p.returncode != 0:
            return {"error": (p.stderr or "").strip()[:400]}
        return json.loads(p.stdout)
    finally:
        os.unlink(tmp)


# ---------------------------------------------------------------- 11 项判定
def evaluate(html, min_mesh=6, level="L1"):
    js, extract_diag = extract_module_js(html)
    ok_extract = bool(js.strip())
    syntax_ok, rc, err = node_check(js) if ok_extract else (False, -1, "no_js_extracted")
    lex = lexical_stats(js) if ok_extract else {}

    pos = lex.get("camera_position")
    look = lex.get("camera_lookat")
    c10 = bool(pos and look and len(pos) == 3 and len(look) == 3
               and (sum(v * v for v in pos) ** 0.5) >= 1.0
               and max(abs(v) for v in look) <= 5.0)

    ground_ok = lex.get("has_ground_geometry") and (
        lex.get("ground_y_hint") is None or (lex.get("ground_y_hint") or 0) <= 0.6)

    checks = {
        "C1_extract_js": ok_extract,
        "C2_syntax_node_check": bool(syntax_ok),
        "C3_renderer": lex.get("n_renderer", 0) >= 1,
        "C4_camera": lex.get("n_camera", 0) >= 1,
        "C5_light": lex.get("n_light_types", 0) >= 1,
        "C6_animate_loop": lex.get("n_requestanimationframe", 0) >= 1
                            and lex.get("n_renderer_render", 0) >= 1,
        "C7_mesh_count": lex.get("mesh_estimate", 0) >= min_mesh,
        "C8_material": lex.get("n_material_types", 0) >= 1,
        "C9_no_deprecated_api": len(lex.get("deprecated", [])) == 0,
        "C10_camera_lookat": c10,
        "C11_ground_support": bool(ground_ok),
    }
    n_pass = sum(1 for v in checks.values() if v)
    functional = [k for k in checks if k not in ("C1_extract_js", "C2_syntax_node_check")]
    if not (checks["C1_extract_js"] and checks["C2_syntax_node_check"]):
        score = 0.0
    else:
        score = round(sum(1 for k in functional if checks[k]) / len(functional) * 100, 2)

    return {
        "checks": checks,
        "n_pass": n_pass,
        "pass_ratio": round(n_pass / 11, 4),
        "completeness_score": score,
        "syntax_rc": rc,
        "syntax_error": err,
        "extract_diag": extract_diag,
        "lex": {k: lex.get(k) for k in [
            "renderer_types", "camera_types", "light_types", "n_pointlight", "n_directional",
            "material_types", "n_geometry_ctor", "n_mesh_ctor", "mesh_estimate",
            "geometry_counts", "deprecated", "n_requestanimationframe",
            "n_renderer_render", "camera_position", "camera_lookat", "code_lines_nonblank",
            "code_chars", "has_ground_geometry", "ground_y_hint", "uses_srgb_color_space",
            "n_loops", "loops_unknown_iters", "mesh_estimate_raw", "n_lights_total", "light_type_counts",
        ]},
    }


# ---------------------------------------------------------------- 报错文本 -> 给模型的反馈
def feedback_text(result, round_no, prev_diff=""):
    """生成给 LLM 的结构化修复反馈（可定位、含上一轮 diff 摘要）。"""
    lines = [f"【第 {round_no} 轮静态检查结果】"]
    fails = [k for k, v in result["checks"].items() if not v]
    if not fails:
        lines.append("- 所有静态检查项均已通过，无需修改。")
    for k in fails:
        hint = {
            "C1_extract_js": "没有提取到 <script type=\"module\"> 中的 JS，请确保业务代码写在 type=\"module\" 的 script 内。",
            "C2_syntax_node_check": f"JS 语法错误（node --check 返回码 {result['syntax_rc']}）：\n  " +
                                    (result.get("syntax_error", "") or "").replace("\n", "\n  "),
            "C3_renderer": "缺少 new THREE.WebGLRenderer({antialias:true})，请补上并挂载到 document.body。",
            "C4_camera": "缺少 new THREE.PerspectiveCamera(...)。",
            "C5_light": "场景中没有任何光源，请至少加 AmbientLight 或 DirectionalLight。",
            "C6_animate_loop": "缺少 requestAnimationFrame 渲染循环，或循环内未调用 renderer.render(scene, camera)。",
            "C7_mesh_count": f"Mesh 数量不足：检测到 {result['lex'].get('mesh_estimate')} 个，未达任务下限。请用循环批量生成物体。",
            "C8_material": "缺少材质类（如 MeshStandardMaterial），请为每个 Mesh 指定材质。",
            "C9_no_deprecated_api": "使用了已废弃/过时 API：" + ", ".join(result['lex'].get('deprecated') or []) +
                                    "。请改用现代写法（几何类 + THREE.SRGBColorSpace + 移除 outputEncoding 等）。",
            "C10_camera_lookat": f"相机位置/朝向不合规：position={result['lex'].get('camera_position')}, "
                                 f"lookAt={result['lex'].get('camera_lookat')}；要求 |position|≥1 且 lookAt 各分量绝对值 ≤5。",
            "C11_ground_support": "未检测到位于 y≈0 的地面/支撑面（PlaneGeometry 需 rotation.x = -Math.PI/2 且 position.y=0）。",
        }[k]
        lines.append(f"- [FAIL] {k}: {hint}")
    if prev_diff:
        lines.append("\n【上一轮你做的改动摘要】\n" + prev_diff)
    lines.append("\n要求：只修改必要部分，输出**完整**的 index.html（不要 diff 片段，不要解释文字）。")
    return "\n".join(lines)


def diff_summary(old_js, new_js, max_items=12):
    """粗粒度 diff 摘要：行级差异的前若干条，用于第 2 轮反馈。"""
    import difflib
    old_lines = [l.strip() for l in old_js.splitlines() if l.strip()]
    new_lines = [l.strip() for l in new_js.splitlines() if l.strip()]
    diff = list(difflib.unified_diff(old_lines, new_lines, lineterm="", n=0))
    body = [d for d in diff if d.startswith(("+", "-")) and not d.startswith(("+++", "---"))]
    if not body:
        return "（无实质改动）"
    out = body[:max_items]
    more = "" if len(body) <= max_items else f"\n  ...（另有 {len(body)-max_items} 行差异未列出）"
    return "```diff\n" + "\n".join(out) + more + "\n```"
