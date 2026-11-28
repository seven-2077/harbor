# -*- coding: utf-8 -*-
"""patch_offline.py —— 将 runs/*/index.html 的 CDN importmap 改为本地 vendor 路径，
生成 index_offline.html（原始 index.html 保留不动，用于对照），实现离线可复现。

映射：
  https://unpkg.com/three@0.160.0/build/three.module.js   -> ../../vendor/three.module.js
  https://unpkg.com/three@0.160.0/examples/jsm/           -> ../../vendor/addons/

用法：python patch_offline.py
输出：runs/<run_id>/index_offline.html + results/offline_patch.json
"""
import json
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(HERE, "runs")
VENDOR = os.path.join(HERE, "vendor")
RES = os.path.join(HERE, "results")

CDN_THREE = "https://unpkg.com/three@0.160.0/build/three.module.js"
CDN_ADDONS = "https://unpkg.com/three@0.160.0/examples/jsm/"


def patch(text):
    """把 importmap 内 CDN 地址替换为本地相对路径；其余内容一字不改。"""
    n = 0
    text, c1 = re.subn(re.escape(CDN_THREE), "../../vendor/three.module.js", text)
    text, c2 = re.subn(re.escape(CDN_ADDONS), "../../vendor/addons/", text)
    n = c1 + c2
    return text, n


def main():
    assert os.path.exists(os.path.join(VENDOR, "three.module.js"))
    assert os.path.exists(os.path.join(VENDOR, "addons", "controls", "OrbitControls.js")), \
        "缺少 vendor/addons/controls/OrbitControls.js"
    out = []
    for rid in sorted(os.listdir(RUNS)):
        d = os.path.join(RUNS, rid)
        src = os.path.join(d, "index.html")
        if not os.path.isfile(src):
            continue
        raw = open(src, encoding="utf-8").read()
        new, n = patch(raw)
        dst = os.path.join(d, "index_offline.html")
        open(dst, "w", encoding="utf-8").write(new)
        out.append({"run_id": rid, "replacements": n,
                    "still_cdn": ("unpkg.com" in new),
                    "bytes": len(new)})
        print(rid, "replacements=", n, "still_cdn=", "unpkg.com" in new)
    os.makedirs(RES, exist_ok=True)
    json.dump({"n_runs": len(out), "cdn_fully_removed": all(not o["still_cdn"] for o in out),
               "runs": out}, open(os.path.join(RES, "offline_patch.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("总 runs =", len(out), " 全部去 CDN =", all(not o["still_cdn"] for o in out))


if __name__ == "__main__":
    main()
