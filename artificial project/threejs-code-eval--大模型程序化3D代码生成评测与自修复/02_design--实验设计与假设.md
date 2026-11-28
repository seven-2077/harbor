# 02 实验设计与假设

> 项目：threejs-code-eval--大模型程序化3D代码生成评测与自修复
> 本章内容为**实验设计（尚未产生数据）**；真实结果见 `04_analysis--统计分析与图表/` 与 `05_report`。

## 1. 研究问题（RQ）

- **RQ1（基线能力）**：当前大模型在“零上下文、单轮、单文件”条件下，能生成多高质量的 Three.js 3D 场景代码？
- **RQ2（规划增益）**：要求模型**先输出结构化坐标与灯光蓝图、再写代码**（B 组），是否能提升场景结构化与完整度？
- **RQ3（反馈增益）**：基于**静态检查器结构化报错**的 ≤2 轮自修复（C 组），能修复多少真实缺陷？边际收益如何？

## 2. 任务集：9 个分级 Three.js 单文件任务

统一硬约束（写进 prompt，便于客观机器校验）：

1. 输出**单个** `index.html`，用 `<script type="importmap">` + `three` 官方 CDN（`https://unpkg.com/three@0.160.0/build/three.module.js`）或 `new THREE.Scene()` 直接可用；
2. 所有几何体使用 `THREE.BoxGeometry / SphereGeometry / CylinderGeometry / ConeGeometry / TorusGeometry / PlaneGeometry` 等 **几何类**，禁止 `THREE.Geometry`；
3. 必须包含相机（`PerspectiveCamera`）、至少一个光源、`WebGLRenderer`，以及 `requestAnimationFrame` 渲染循环；
4. 场景总包围盒控制在 ±20 单位内，相机初始位置在包围盒外但看向原点中心附近；
5. 不使用外部模型文件（无 `.glb/.gltf/.obj/.hdr` 网络请求），不使用 OrbitControls 之外的可选依赖（允许 `three/addons/controls/OrbitControls.js`）。

| 任务 ID | 级别 | 场景描述（prompt 主体） | 关键考核点 |
|---|---|---|---|
| L1-1 | L1 基础组合体 | 一个“几何体博物馆”：地面平台 + 一排 5 个不同基本几何体（Box/Sphere/Cylinder/Cone/Torus）等距排列，各自不同颜色 | 循环布局、颜色数组、等距坐标 |
| L1-2 | L1 基础组合体 | 一个“太阳系简化模型”：中心球（太阳）+ 3 个不同半径行星球沿不同半径圆环轨道，行星有自转并且整体公转动画 | 极坐标摆放、层级/动画、缩放差异 |
| L1-3 | L1 基础组合体 | 一个“抽象构成主义雕塑”：由 6 个以上 Box 与 Cylinder 以不同旋转角度堆叠，形成不对称造型，使用 MeshStandardMaterial | 旋转角度、材质参数、非对称构图 |
| L2-1 | L2 家具/建筑 | 一把“现代椅”：座面 + 靠背 + 4 条腿 + 扶手，比例真实（座高≈0.45，整体高≈0.9，单位米） | 比例、部件对齐、接地（腿底 y=0） |
| L2-2 | L2 家具/建筑 | 一个“小房子”：墙体 + 双坡屋顶 + 门 + 2 扇窗 + 地面草地 | 屋顶三角/旋转、墙面开窗位置、场景规模 |
| L2-3 | L2 家具/建筑 | 一个“室内房间一角”：木地板 + 两面墙 + 一张桌子 + 两把椅子 + 一盏吊灯 + 地毯 | 多物体共面/不穿模、AABB 重叠、尺度一致 |
| L3-1 | L3 多光源动态 | 一个“黄昏街景”：一盏暖色方向光（模拟夕阳）+ 3 盏球体路灯（PointLight）+ 一个缓慢旋转的立方体建筑群，地面反射感（低粗糙度） | 多光源类型、色温、动画 |
| L3-2 | L3 多光源动态 | 一个“呼吸灯光秀”：中心螺旋排列 20 个小球，5 个彩色 PointLight 随时间循环移动且强度正弦呼吸 | 正弦动画、多光源循环、材质 emissive |
| L3-3 | L3 多光源动态 | 一个“昼夜循环小岛”：天空色随动画在昼/夜间过渡、太阳光强与位置随时间变化、岛上有树（Cylinder+Cone）与水面平面 | 状态随时间插值、光强/位置联动、颜色插值 |

> 每组任务复杂度严格递增：L1 只考几何与动画；L2 加入**物理比例与接地/穿模**约束（对应文献 L4/L7）；
> L3 加入**多光源 + 时间驱动的状态量**（对应文献 L5/MAGIC 的“一致性”难点）。

## 3. 三组对照实验（A / B / C）

### A 组（基线，直接生成）
- 输入：任务描述 + 上述 5 条硬约束。
- 输出：直接给完整 `index.html`，单轮，无反馈。

### B 组（蓝图先行）
- 第 1 轮：要求模型先输出**结构化蓝图**，格式固定：
  - `OBJECTS`: 每行 `name | geometry | position(x,y,z) | scale(x,y,z) | rotation(x,y,z) | color | material`;
  - `LIGHTS`: 每行 `type | position | color | intensity | 是否动画`;
  - `ANIMATION`: 描述每帧更新什么（旋转/位移/强度）；
  - `CAMERA`: position + lookAt。
- 第 2 轮：把**它自己生成的蓝图**回灌，要求严格按蓝图写代码（不允许改坐标）。
- 考察：显式规划是否减少结构遗漏。

### C 组（静态检查器驱动的 2 轮自修复）
- 第 0 轮：用与 A 组**完全相同**的 prompt 生成初版代码（保证 C 与 A 的初版可比）。
- 第 1–2 轮：运行本项目检查器（见第 4 节），把**结构化报错清单 + 上一轮 diff 摘要**回灌，要求“只改必要部分，输出完整文件”。
- 硬性上限 2 轮（依据文献 L9 边际递减结论）。
- 考察：每轮 `pass_ratio`、语法通过率、完整度得分变化。

### 对照关系与公平性控制

| 控制项 | 实现方式 |
|---|---|
| 同一模型 | 全部使用环境变量 `AGENT_MODEL`（`deepseek-v4.1-flash-eco`），temperature 固定 |
| 同一套任务 | A/B/C 使用同一组 9 条任务描述文本（共享 `tasks.json`） |
| C 初版可溯源 | C 组第 0 轮 prompt 与 A 组逐字相同 → C₀ ≡ A 的期望分布，便于配对比较 |
| 人工不干预 | 全部调用由脚本自动执行，无人工改写代码 |
| 失败也记录 | 任何解析失败/空返回都写入 CSV 而不是丢弃（避免幸存者偏差） |

## 4. 检查器指标体系（客观、可机检、不依赖人眼）

检查器（`checker.py` + `checker.js`）对每个 HTML 做 8 类检查，总计 **11 个布尔项**：

| # | 指标 | 判定方式（真实执行） | 权重 |
|---|---|---|---|
| C1 | 可提取 JS | 剥离 `<script>` 非 importmap 内容，生成 `.mjs` | 前提项 |
| C2 | 语法通过 | `node --check file.mjs` 返回码 0 | 前提项 |
| C3 | 有渲染器 | 正则/词法扫描 `WebGLRenderer(` | 1 |
| C4 | 有相机 | `PerspectiveCamera(` 或 `OrthographicCamera(` | 1 |
| C5 | 有光源 | `AmbientLight｜HemisphereLight｜DirectionalLight｜PointLight｜SpotLight` 至少 1 个 | 1 |
| C6 | 有渲染循环 | `requestAnimationFrame` 出现 ≥1 次 | 1 |
| C7 | 有 Mesh 数量 ≥ 任务下限 | 静态解析 `new <Geo>Geometry` 或 `Mesh(` 计数（取较大者） | 1 |
| C8 | 有材质 | `MeshStandardMaterial｜MeshPhysicalMaterial｜MeshPhongMaterial｜MeshLambertMaterial｜MeshBasicMaterial` | 1 |
| C9 | 无废弃 API | 不出现 `THREE.Geometry`、`outputEncoding`、`sRGBEncoding`、`renderer.physicallyCorrectLights`、`THREE.Face3` | 1 |
| C10 | 相机在场景外视原点 | 解析 `camera.position` 与 `camera.lookAt`：\|pos\| ≥ 1 且 lookAt 落在 ±20 内 | 1 |
| C11 | 接地约束 | 非 L3 任务：存在 y≈0 支撑（地面或物体最低点 ≈0）；L3 放宽 | 1 |

**完整度得分（completeness score）**：`score = (C3+…+C11 通过项数) / 9 * 100`，若 C2 语法不通过则 `score = 0`
（对齐文献 L13“编译不通过则后续无意义”）。C 组每轮也记录 `pass_ratio = 通过项数/11`（对齐 TaPR 的稠密奖励）。

**重置成本与渲染可运行性说明**：本环境无 GPU/浏览器，**不执行真实 WebGL 渲染**；
“语法通过 + 结构齐备”只作为**代理指标**，视觉正确性明确标注为未实测（见 05_report）。

> **勘误（2026-11-28 复核）**：执行阶段实际已做 headless Chromium 软件渲染（27 张截图 + 像素统计，见 `render_offline.json`、`screenshots_offline/`），上句"不执行真实渲染"已过时。以 `05_report` 第 6 节复核为准：视觉可用性已作为独立判据量化，且静态满分与视觉可用**明显脱钩**。

## 5. 假设（与 01 文献对应）

| 编号 | 假设陈述 | 统计检验 | 对应来源 |
|---|---|---|---|
| H1 | 三组 `node --check` 语法通过率无显著差异（预期均 ≥90%） | Fisher 精确检验（A vs B、A vs C） | L8 / L13 |
| H2 | B 组完整度得分均值 > A 组，且 L3 子集差距最大 | 配对 Wilcoxon 符号秩检验（n=9 配对；L3 子集 n=3 描述性） | L1 / L4 |
| H3 | C 组修复后得分 > A 组；第 1 轮增益 > 第 2 轮增益 | 配对 Wilcoxon + 逐轮差值描述性比较 | L8 / L9 / L14 |
| H4 | 废弃 API 报错（C9 失败）在 C 组修复中被消除，且是检查器最常命中的错误类型 | 频次统计 + 修复前后 C9 通过率对比 | L10 |

## 6. 预注册的偏差控制与失效预案

- **样本量**：9 任务 × 3 组 = 27 条主样本（另加 C 组 2 轮修复轨迹 = 额外 18 条中间记录）。n=9 的配对非参检验功效有限，
  结论将同时报告**效应量（均值差、Cohen's d）**，避免只看 p 值。
- **随机性**：单次采样（不做多次重复），因此报告为“单次观测”，不宣称统计意义上的稳健性；若出现 API 限流/超时，
  计入 `error` 列并在分析中单列。
- **代码抽取风险**：模型可能返回 markdown 代码块或混杂说明文字 → 提取器优先取 ````html` 块，其次取最长 `<script>`。
- **失效预案**：若某任务在 3 次重试后仍无有效返回，则该条记录 `status=error`、`score=0`，并在报告中显式列出，**不删除**。

## 7. 文件与产物规划

```
01_literature--文献与现状调研.md
02_design--实验设计与假设.md          ← 本文件
03_code--实验脚本与数据/
    arxiv_search.py / arxiv_raw_results.json / arxiv_selected.json
    tasks.json          9 个任务定义（含 MachineCheck 下限）
    llm_client.py       OpenAI 兼容客户端（env 读取，重试）
    checker.py          静态检查器主体（调用 checker.js）
    checker.js          node --check + AST 式词法统计
    run_experiment.py   跑 27 条主样本（A/B/C）+ C 组 2 轮修复
    scenes/             27 个 index.html（按 组/任务 命名）+ C 修复轨迹
    results.csv         27 条真实结果
    results_repair.csv  C 组逐轮轨迹
04_analysis--统计分析与图表/
    analyze.py / fig1_*.png / fig2_*.png / stats_summary.json
05_report--首轮实测报告与次日复盘清单.md
```
