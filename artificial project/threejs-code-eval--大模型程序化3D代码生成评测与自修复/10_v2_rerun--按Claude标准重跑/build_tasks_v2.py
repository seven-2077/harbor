# -*- coding: utf-8 -*-
"""build_tasks_v2.py —— 在 v1 的 9 个任务基础上，追加「按 Claude 作品标准」的硬约束。"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
V1 = os.path.join(os.path.dirname(HERE), "03_code--实验脚本与数据", "tasks.json")

EXTRA = """

【画面标准（本轮新增，参照 Claude Fable 5.2 / Opus 5.5 作品，必须全部满足）】
9) 取景：相机必须让**主体包围盒占画面 50% 以上**（主体不能被缩成画面中的一个小点；宁可靠近拍，也不要空旷留白）。
10) 环境层次：必须有一层**雾**（THREE.Fog 或 FogExp2）或**天空**（渐变天空球 / 天空色 + 地平线），
    禁止出现大面积纯黑或纯色空背景（背景不能被用作"底色"来糊弄亮度）。
11) 密度：同一几何体重复放置 ≥8 个时，**必须使用 THREE.InstancedMesh**（批量实例化），
    并把实例数量写进场景（例如成排的柱子、成片的树、成群的粒子）。
12) 后期：必须引入 `EffectComposer + UnrealBloomPass + OutputPass`（importmap 增加 `"three/addons/"` 映射），
    用一层轻泛光提亮暗部（bloom strength 0.35~0.9、radius 0.3~0.7、threshold 0.2~0.6）。
13) 亮度与内容：截一张 900×620 的图，**非背景像素占比应 ≥ 0.70、平均亮度 ≥ 60**；
    达标手段必须是"真的把场景铺满 + 合理的环境光/泛光"，不允许把背景刷成白色来凑亮度。

【输出纪律】只输出一个完整的 index.html（含 importmap 与 <script type="module">），不要解释文字。
"""


def main():
    v1 = json.load(open(V1, encoding="utf-8"))
    v2 = {
        "version": "2.0",
        "note": "v1 的 9 个任务 + Claude 作品标准的 5 条硬约束（取景/环境/实例化/泛光/亮度）",
        "based_on": "03_code--实验脚本与数据/tasks.json",
        "shared_constraints": v1["shared_constraints"] + EXTRA,
        "tasks": v1["tasks"],
    }
    out = os.path.join(HERE, "tasks_v2.json")
    json.dump(v2, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("✅ 写出", out, "| 任务数:", len(v2["tasks"]), "| 约束字符:", len(v2["shared_constraints"]))
    print("新增约束占:", len(EXTRA), "字符")


if __name__ == "__main__":
    main()
