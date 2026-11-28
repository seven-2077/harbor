# 参考基准场景（three.js 官方示例）

> 用途：给「我们生成的 9 个场景」各配一份**公认的、可复现的**对照物，用**同一套像素指标**比。
> 生成时间：2026-11-28。脚本：`render_reference.py`（渲染）、`compare_reference.py`（对齐比较）、`make_montage.py`（对照图）。

## 1. 为什么选 three.js 官方 examples 当基准

- **权威性**：三个 js 官方仓库 `mrdoob/three.js` 的 `examples/` 是 three.js 团队自己维护的标准写法示范，被社区与论文广泛引用；示例页 URL 稳定可复现（`https://threejs.org/examples/<name>.html`）。
- **可比性**：所有参考与我方场景都用**同一个 headless Chromium + SwiftShader + 900×620 视口**渲染，截图后跑**同一套**像素统计（`render_check.analyze_png`），不存在"换了个尺子"的问题。
- **可核验**：每个参考的 URL、fps、控制台错误、截图都落盘（`reference_render_all.json`、`shots/`）。

## 2. 任务 → 参考映射（含选它的理由）

| 我们的任务 | 参考示例 | 为什么这个算同类基准 |
|---|---|---|
| L1-1 几何体博物馆 | `webgl_geometry_shapes` | 官方"基本几何体陈列"：多种几何 + 材质 + 光照的教科书写法 |
| L1-2 太阳系简化模型 | `webgl_shadowmap_pointlight` | 官方点光源示例：多个球体 + 多个 PointLight，最接近"太阳+行星"的光照结构 |
| L1-3 抽象构成主义雕塑 | `webgl_lights_physical` | 官方 PBR 材质 + 多光源的呈现基准 |
| L2-1 现代椅（真实比例） | `webgl_loader_gltf` | 官方 glTF 加载示例，Khronos 标准化资产，真实比例物体的渲染基准 |
| L2-2 小房子（双坡屋顶） | `webgl_geometry_minecraft` | 官方体块建筑示例：立方体拼建筑，最接近"用盒子搭房子" |
| L2-3 室内房间一角 | `webgl_shadowmap_viewer` | 官方阴影示例：近距离物体 + 投影关系，衡量空间感/遮蔽 |
| L3-1 黄昏街景（多光源） | `webgl_lights_sunlight` | 官方日光示例：太阳角度 + 长阴影 + 冷暖对比 |
| L3-2 呼吸灯光秀 | `webgl_points_sprites` | 官方粒子/精灵：大量发光点 + 叠加混合 |
| L3-3 昼夜循环小岛 | `webgl_geometry_terrain` | 官方程序化地形：起伏地形 + 天空/雾 |
| （通用参考）天空与时间 | `webgl_shaders_sky` | 官方天空着色器：太阳高度驱动天色，昼夜色彩基准 |

## 3. 实测对照（同一尺子，真实渲染）

| 任务 | 参考：非背景占比 / 平均亮度 | 我们 A / B / C（非背景占比｜平均亮度） |
|---|---|---|
| L1-1 | 0.344 / 203.1 | 0.610｜37.7 ; 0.477｜26.3 ; 0.187｜29.9 |
| L1-2 | 0.296 / 17.0 | 0.051｜10.4 ; 0.063｜8.6 ; 0.119｜10.5 |
| L1-3 | 0.829 / 33.6 | 0.323｜22.3 ; 0.509｜184.4 ; 0.572｜201.3 |
| L2-1 | 0.969 / 116.1 | 0.756｜52.8 ; 0.761｜198.5 ; 0.310｜204.4 |
| L2-2 | 0.998 / 173.9 | 0.737｜134.7 ; 0.566｜118.8 ; 0.741｜121.8 |
| L2-3 | 0.430 / 57.2 | 0.806｜90.7 ; 0.867｜94.2 ; 0.984｜151.5 |
| L3-1 | 0.565 / 107.8 | 0.805｜**3.5** ; 0.638｜**6.2** ; 0.620｜**6.3** |
| L3-2 | 0.470 / 15.7 | 0.221｜14.6 ; **0.030**｜6.4 ; 0.118｜10.1 |
| L3-3 | 0.949 / 177.0 | 0.497｜81.4 ; 0.666｜81.0 ; 0.223｜22.0 |

（fps 不可直接比：官方示例普遍更重，软渲染下 4–29 fps；我方场景 13–40 fps。这一列只说明"能出画面"。）

## 4. 明确的三条边界（不许含糊）

1. **参考不是"这一题的标准答案"**：官方示例的**内容**与任务描述不同（例如 `webgl_geometry_shapes` 不是"博物馆"，`webgl_lights_sunlight` 不是"黄昏街景"）。它们是**同类问题的技术上限/写法基准**，因此**逐像素相似度（SSIM/pHash）不适用**，只能比可计算的质量维度（亮度分布、内容占比、颜色丰富度、细节量、帧率）。
2. **像素指标只描述"画面里有没有东西、亮不亮"，不描述"好不好看"**：这一点必须配人评或 VLM 打分才能闭环（见 `06_evidence` 里 Design2Code 的相关性自证要求）。
3. **软渲染**：容器无 GPU，参考与我们的 fps 都来自 SwiftShader，不代表真机。

## 5. 复现

```bash
cd 07_reference--参考基准场景
/root/agent_work/venv/bin/python render_reference.py     # 拉 10 个官方示例并渲染（需联网）
/root/agent_work/venv/bin/python compare_reference.py    # 生成 comparison.csv
/root/agent_work/venv/bin/python make_montage.py         # 生成 fig_ref_vs_ours.png 对照图
```

注意：官方示例改名/下线时 URL 会 404（本次 `webgl_lights_pointlights`、`webgl_materials_variations_standard` 已 404，已换成 `webgl_shadowmap_pointlight`、`webgl_lights_physical`）。脚本会记录 `error_count`，**渲染失败的参考不会被算进对照**。
