# -*- coding: utf-8 -*-
"""
检查器误差分析与「C12 曝光代理」离线反事实评估
输入（全部为真实实验产物，无任何人工编造）：
  results/summary_runs.csv    27 条主实验记录（静态检查得分）
  results/render_all.json     27 条真实 Playwright/Chromium 渲染指标（brightness_mean 等）
  results/visual_review.csv   人工视觉复核判级（需修 / 可用 / 轻微缺陷）
输出：
  results/blindspot_stats.json 混淆矩阵、kappa、阈值扫描结果
  results/fig12_c12_sweep.png  阈值扫描曲线（kappa / recall / precision vs 暗场阈值）
"""
import json, csv, math
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

# ---------- 中文字体 ----------
for cand in ["Noto Sans CJK SC", "Noto Sans CJK JP", "WenQuanYi Zen Hei", "Source Han Sans CN",
             "Noto Serif CJK SC", "AR PL UMing CN"]:
    if any(cand == f.name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [cand]
        break
plt.rcParams["axes.unicode_minus"] = False

BASE = "."
rows = list(csv.DictReader(open(f"{BASE}/results/summary_runs.csv", encoding="utf-8-sig")))
render = {r["run_id"]: r for r in json.load(open(f"{BASE}/results/render_all.json", encoding="utf-8"))}
review = {r["run_id"]: r for r in csv.DictReader(open(f"{BASE}/results/visual_review.csv", encoding="utf-8-sig"))}

CAT = {
    "L1-2_A": "构图/主体可见性", "L1-3_A": "曝光不足", "L2-1_B": "曝光过度/阴影生硬",
    "L2-2_B": "几何关系(穿模/未闭合)", "L2-3_A": "几何关系(穿模/悬浮)", "L2-3_B": "几何关系(穿模/悬浮)",
    "L2-3_C": "几何关系(穿模/悬浮)", "L3-1_A": "曝光不足", "L3-1_B": "曝光不足", "L3-1_C": "曝光不足",
    "L3-2_A": "构图/主体可见性", "L3-2_B": "曝光不足", "L3-2_C": "曝光不足", "L3-3_C": "构图/异物突兀",
}


def is_bad(rid):
    return review[rid]["人工判级"] == "需修"


def kappa(tp, fn, fp, tn):
    n = tp + fn + fp + tn
    po = (tp + tn) / n
    pe = ((tp + fp) * (tp + fn) + (fn + tn) * (fp + tn)) / (n * n)
    return (po - pe) / (1 - pe) if pe < 1 else 0.0


def metrics(pred, truth):
    tp = sum(1 for r in truth if pred[r] and truth[r])
    fn = sum(1 for r in truth if not pred[r] and truth[r])
    fp = sum(1 for r in truth if pred[r] and not truth[r])
    tn = sum(1 for r in truth if not pred[r] and not truth[r])
    rec = tp / (tp + fn) if tp + fn else float("nan")
    pre = tp / (tp + fp) if tp + fp else float("nan")
    spe = tn / (tn + fp) if tn + fp else float("nan")
    acc = (tp + tn) / len(truth)
    f1 = 2 * pre * rec / (pre + rec) if pre + rec else 0.0
    return dict(TP=tp, FN=fn, FP=fp, TN=tn, recall=round(rec, 4), precision=round(pre, 4),
                specificity=round(spe, 4), accuracy=round(acc, 4), f1=round(f1, 4),
                kappa=round(kappa(tp, fn, fp, tn), 4))


ids = [r["run_id"] for r in rows]
truth = {i: is_bad(i) for i in ids}
static_score = {r["run_id"]: float(r["score"]) for r in rows}
bright = {i: float(render[i]["brightness_mean"]) for i in ids}

# ---------- 1) 现有 11 项检查（阈值=满分 100）---------- 
base_pred = {i: static_score[i] < 100.0 for i in ids}
base = metrics(base_pred, truth)

# -------- 2) Bootstrap 置信区间（对 27 条有放回重采样 5000 次）-------- 
rng = np.random.default_rng(20261128)
boot = {k: [] for k in ["kappa", "recall", "precision"]}
for _ in range(5000):
    samp = rng.choice(ids, size=len(ids), replace=True)
    m = metrics({i: base_pred[i] for i in samp}, {i: truth[i] for i in samp})
    boot["kappa"].append(m["kappa"])
    boot["recall"].append(m["recall"])
    boot["precision"].append(m["precision"])
def ci(v):
    v = [x for x in v if not (isinstance(x, float) and math.isnan(x))]
    return [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)]
base_ci = {k: ci(boot[k]) for k in boot}

# ---------------- 3) 按缺陷类别的检出率（人工判定 -> 11 项检查）--------------
# 某类别「被静态检查命中」= 该 run 得分 < 100
cat_detect = {}
for rid, c in CAT.items():
    d = cat_detect.setdefault(c, {"n": 0, "detected": 0, "runs": []})
    d["n"] += 1
    d["runs"].append(rid)
    if static_score[rid] < 100:
        d["detected"] += 1
for c, d in cat_detect.items():
    d["detect_rate"] = round(d["detected"] / d["n"], 4)

# ---------- 4) C12 曝光代理：暗场阈值扫描 ----------
# 规则：pred = (静态分<100) OR (brightness < T_dark) OR (brightness > T_bright)
T_BRIGHT = 185.0     # 依据 design 中 25<=bright<=185 的既有关卡定义
grid = list(range(15, 51))          # 暗场阈值 15..50 (每 1)
sweep = []
for T in grid:
    pred = {i: (static_score[i] < 100.0) or (bright[i] < T) or (bright[i] > T_BRIGHT) for i in ids}
    m = metrics(pred, truth)
    m["T_dark"] = T
    sweep.append(m)

# 只用「曝光」单独作为预测器（不含静态检查）的判别能力
sweep_bright_only = []
for T in grid:
    pred = {i: (bright[i] < T) or (bright[i] > T_BRIGHT) for i in ids}
    m = metrics(pred, truth)
    m["T_dark"] = T
    sweep_bright_only.append(m)

best = max(sweep, key=lambda m: m["kappa"])
best_bo = max(sweep_bright_only, key=lambda m: m["kappa"])

# 选定 T=25（与既有关卡下限一致）作为报告主口径
sel = [m for m in sweep if m["T_dark"] == 25][0]
sel_pred = {i: (static_score[i] < 100.0) or (bright[i] < 25) or (bright[i] > T_BRIGHT) for i in ids}
new_fp = sorted([i for i in ids if sel_pred[i] and not truth[i] and not base_pred[i]])
new_fn = sorted([i for i in ids if not sel_pred[i] and truth[i] and base_pred[i]])
still_fn = sorted([i for i in ids if not sel_pred[i] and truth[i]])

# 新增误报的合理归因：这些是「主题本身为深色」的合法场景
def _fp_reason(i):
    b = bright[i]
    if b < 25:
        if i in ("L1-2_B", "L1-2_C"):
            return f"亮度{b:.1f}<25，但为太空黑底设定，人工判可用（像素代理无法识别'场景本意'）"
        return f"亮度{b:.1f}<25，但人工判可用（暗色调主题设计）"
    if b > T_BRIGHT:
        if i in ("L1-3_C", "L2-1_C"):
            return f"亮度{b:.1f}>185，但为白天/浅色背景正常曝光，人工判可用（像素代理无法区分'高调场景'与'过曝'）"
        return f"亮度{b:.1f}>185，但人工判可用"
    return f"亮度{b:.1f} 未越界（由静态检查新增误报）"
added_fp_reason = {i: _fp_reason(i) for i in new_fp}

# ---------- 5) 检出上限：还有哪些缺陷本质上无法被任何静态/像素单帧代理检出 ----------
# 只需「多物体空间关系」与「构图语义」，两者都需要几何 AABB 推理或语义理解
uncoverable = [i for i in ids if truth[i] and CAT[i] in ("几何关系(穿模/悬浮)", "几何关系(穿模/未闭合)",
                                                          "构图/主体可见性", "构图/异物突兀")]
uncoverable_note = {
    "几何关系(穿模/悬浮)": "需物体级 AABB / 支撑关系推理，单帧像素无法判定",
    "几何关系(穿模/未闭合)": "需 mesh 闭合性/法线朝向检测，当前检查器仅查接地",
    "构图/主体可见性": "需「主体」语义定义（哪个物体是主体）+ 占比阈值",
    "构图/异物突兀": "需语义合理性判断（不明结构），静态检查无法定义",
}

out = {
    "n_runs": len(ids),
    "human_defect_total": sum(truth.values()),
    "static_11_checks": dict(base, ci95_kappa=base_ci["kappa"],
                             ci95_recall=base_ci["recall"], ci95_precision=base_ci["precision"]),
    "confusion_ids": {
        "TP": sorted([i for i in ids if base_pred[i] and truth[i]]),
        "FN": sorted([i for i in ids if not base_pred[i] and truth[i]]),
        "FP": sorted([i for i in ids if base_pred[i] and not truth[i]]),
        "TN": sorted([i for i in ids if not base_pred[i] and not truth[i]]),
    },
    "category_detect_rate": cat_detect,
    "c12_sweep": {"rule": "static_score<100 OR brightness<T_dark OR brightness>T_bright(185)",
                  "best_by_kappa": best, "selected_T25": sel,
                  "new_FP": new_fp, "new_FP_reason": added_fp_reason,
                  "still_missed_defects": still_fn,
                  "still_missed_n": len(still_fn),
                  "recall_ceiling_reason": uncoverable_note},
    "bright_only_sweep_best": best_bo,
    "sweep_grid": grid,
}

json.dump(out, open(f"{BASE}/results/blindspot_stats.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)

# ---------- 图12 ----------
fig, ax1 = plt.subplots(figsize=(9.4, 6.0), dpi=160)
ax1.plot(grid, [m["kappa"] for m in sweep], color="#2b6fb8", lw=2.0,
         label="11 项检查 + C12 曝光代理（合并 κ）")
ax1.plot(grid, [m["recall"] for m in sweep], color="#d1495b", lw=1.6, ls="--",
         label="合并规则 召回率 (recall)")
ax1.plot(grid, [m["kappa"] for m in sweep_bright_only], color="#7a5195", lw=1.4, ls=":",
         label="仅 C12 曝光代理（κ）")
ax1.axhline(base["kappa"], color="#888888", lw=1.2, ls="-.",
            label=f"现状 11 项检查 κ={base['kappa']:.3f}")
ax1.axvline(25, color="#e08b1f", lw=1.2, alpha=0.8)
ax1.annotate(f"T=25\nκ={sel['kappa']:.3f}\nrecall={sel['recall']:.3f}",
             xy=(25, sel["kappa"]), xytext=(32, max(0.30, sel["kappa"])),
             fontsize=9, color="#e08b1f",
             arrowprops=dict(arrowstyle="->", color="#e08b1f", lw=1.0))
ax1.set_xlabel("C12 暗场阈值 T_dark（亮度均值 < T 判为欠曝缺陷）")
ax1.set_ylabel("κ / 召回率")
ax1.set_ylim(-0.05, 1.0)
ax1.grid(alpha=0.25)
ax1.set_title("图12 加入 C12 曝光代理后的检查器一致性扫描（离线反事实，n=27）", fontsize=12)
ax1.legend(fontsize=8.6, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2, framealpha=0.95)
fig.subplots_adjust(left=0.10, right=0.98, top=0.90, bottom=0.22)
fig.savefig(f"{BASE}/results/fig12_c12_sweep.png")
print(json.dumps({k: out[k] for k in ["static_11_checks", "c12_sweep", "bright_only_sweep_best",
                                      "category_detect_rate"]}, ensure_ascii=False, indent=1))
