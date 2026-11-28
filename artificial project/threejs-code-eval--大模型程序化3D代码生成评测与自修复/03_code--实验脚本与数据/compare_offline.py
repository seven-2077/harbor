# -*- coding: utf-8 -*-
"""compare_offline.py —— 在线渲染 (render_all.json) 与离线渲染 (render_offline_all.json) 一致性比对。

比对指标：nonbg_ratio / brightness_mean / distinct_hue_bins / error_count / fps
判据：离线渲染 0 语法类错误、0 外部请求失败/被拦截；画面代理指标与在线版接近
（|Δnonbg| ≤ 0.05、|Δbrightness| ≤ 8）视为「同一画面」，从而证明 CDN 依赖可被本地化替代。
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "results")

on = {r["run_id"]: r for r in json.load(open(os.path.join(RES, "render_all.json"), encoding="utf-8"))}
off = {r["run_id"]: r for r in json.load(open(os.path.join(RES, "render_offline_all.json"), encoding="utf-8"))}

rows = []
for rid in sorted(off):
    o, f = on.get(rid, {}), off[rid]
    rows.append({
        "run_id": rid,
        "online_fps": o.get("fps"), "offline_fps": f.get("fps"),
        "online_nonbg": o.get("nonbg_ratio"), "offline_nonbg": f.get("nonbg_ratio"),
        "d_nonbg": round(abs((o.get("nonbg_ratio") or 0) - (f.get("nonbg_ratio") or 0)), 4),
        "online_bright": o.get("brightness_mean"), "offline_bright": f.get("brightness_mean"),
        "d_bright": round(abs((o.get("brightness_mean") or 0) - (f.get("brightness_mean") or 0)), 2),
        "online_hue": o.get("distinct_hue_bins"), "offline_hue": f.get("distinct_hue_bins"),
        "offline_err": f.get("error_count"), "offline_reqfail": f.get("n_request_failed"),
        "offline_blocked": f.get("n_network_blocked"),
    })

summary = {
    "n": len(rows),
    "n_offline_zero_error": sum(1 for r in rows if r["offline_err"] == 0),
    "n_offline_zero_reqfail": sum(1 for r in rows if r["offline_reqfail"] == 0),
    "n_offline_zero_blocked": sum(1 for r in rows if r["offline_blocked"] == 0),
    "n_same_picture": sum(1 for r in rows if r["d_nonbg"] <= 0.05 and r["d_bright"] <= 8),
    "max_d_nonbg": max(r["d_nonbg"] for r in rows),
    "max_d_bright": max(r["d_bright"] for r in rows),
    "mean_online_fps": round(sum(r["online_fps"] for r in rows if r["online_fps"] is not None) / len(rows), 1),
    "mean_offline_fps": round(sum(r["offline_fps"] for r in rows if r["offline_fps"] is not None) / len(rows), 1),
    "rows": rows,
}
json.dump(summary, open(os.path.join(RES, "offline_vs_online.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, ensure_ascii=False, indent=1))
bad = [r["run_id"] for r in rows if r["offline_err"] or r["offline_reqfail"] or r["offline_blocked"]]
print("异常 run:", bad)
