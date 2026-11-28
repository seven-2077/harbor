# 评估指标文献库（原始资料索引）

> 目的：为「LLM 生成 Three.js 场景该怎么评分」收集**可直接引用的评测方法**。
> 本文件只做**资料登记与原句摘录**，不含任何评分方案设计（方案待老板确认后再写）。
> 采集时间：2026-11-28。所有条目均通过 arXiv API 真实检索 + PDF 原文抽取（`raw_pdf/`、`raw_text/`），摘录可回原文核对。

## 0. 采集方式（可复现）

- 检索：arXiv API（8 组检索式 + 5 组补充检索 + 标题检索 + `id_list` 精确核验），原始 XML 在 `raw/`
- 全文：`curl https://arxiv.org/pdf/<id>` → `raw_pdf/` → `pypdf` 抽取纯文本 → `raw_text/`
  （PDF 原件共 145MB，不进 git，已移到 `/root/agent_work/_pdf_cache/threejs-eval/` 并单独同步到云盘；仓库里只保留 `raw_text/*.txt` 抽取文本，可全文检索）
- 摘录：按锚词抓上下文，落到 `excerpts_metrics_raw.json`（52 条）与 `arxiv_key_abstracts.json`
- **核验过的坑**：凭记忆写的 arXiv ID 有 4 个是错的（2305.20062 实际是图文检索、2403.11623 是抓取姿态、2407.00956 是表格数据集、2402.03300 是 DeepSeekMath）。下列结论全部以 API 返回的真实标题为准。

## 1. 最贴合本项目的一档：Three.js / 3D 世界代码评测

### E1. WorldBench: Evaluating LLMs on Three.js Voxel World Generation
- arXiv `2610.10622`（2026-10-07，24 页）
- 为什么要它：**唯一直接对「LLM 写出的 Three.js 世界」做自动评分的 benchmark**，和我们同赛道。
- 核心做法（原文摘录）：
  > "Existing judges take one view of the output: a vision-language model scores a few rendered snapshots, or a language model reads the source. On worlds written by five frontier models we find that the two views disagree on 32% of required items, mostly code that no frame shows, and that fixed views miss small close-up contents."
  > "the judge explores the running world, controlling its clock, orbiting it…"
- **评分阶梯（5 个测试，共 280 分，固定上限）**：
  | 测试 | 测什么 | 证据形式 | 上限 |
  |---|---|---|---|
  | WC001 | 是不是体素岛：网格上的立方体、被容器包住的水、悬空于虚空 | 代码判定（每项给概率 + 原文引用）+ 逐帧找视觉 bug | 40 |
  | WC002 | 10 个 biome 是否都存在且按要求的邻接/高度排列 | biome 只有其布局代码真的在源码里才算数；读整份源码得到邻接与高度，再用固定规则打分 | 20 |
  | WC003 | 每个 biome 是否含应有内容（山峰、仙人掌、红树…）且不含别处的东西 | 逐项：**代码引用核验 + 巡视到的 biome 截图**；两者不一致时回代码复搜 | 100 |
  | WC004 | 物理与运动：水在槽里、东西会掉、河流会流、粒子漂移 | 逐项：代码引用 + 帧；运动只有当 burst 的像素真的变了才算 | 100 |
  | WC005 | 昼夜与季节：太阳轨道、变暗、色调、季节循环 | 代码探测；变化**由像素测量**（亮度、帧差、色度） | 20 |
- 可直接借的三条设计原则：①分数上限固定、按测试分配权重；②每条判定必须给**可核验的代码引用**；③时间/季节这类状态用**像素测量**代替视觉模型主观判断（"in the reference world the visual judge described the four season frames as 'visuals remain identical'; their measured chromaticity shift from spring is 0.019, 0.035 and 0.024, and the measurement decides"）。
- 另有一个可复用的反例实验：**删掉某个特性后分数应下降**（removal test）。代码版判官对 5 个被删特性中的 4 个仍给满分（"code-only judging gives full credit to four of five removed features, because their code remains in the file"），他们的判官把"仍被判给分"从 5.44 压到 3.55（满分 7.11）。

### E2. WebUIProof: Benchmarking WebUI Code Generators with UI-Agent Execution Harness
- arXiv `2610.02617`（2026-10-02，43 页）
- 为什么要它：同样抱怨"能编译、看着像、但一交互就崩"，提供**可执行交互测试**的评分。
- 核心做法：
  > "outputs may compile and look plausible yet fail under user interaction, and prior benchmarks largely rely on free-form prompts with static checks (build success, screenshots) that miss functional correctness."
  > "an execution-oriented benchmark that provides structured specifications and dense, executable interaction tests … a UI-agent harness that runs executable interaction tests in a headless browser"
- 复合奖励的拆分（对我们"该怎么加权"有直接参考）：
  > "r(c, p) = αv rv(I(c)) + αu ru(s(c), T(p)) + αm rm(c)"，其中 `rv` 打渲染截图、`ru` 是交互测试通过率、`rm` 是常见失败模式的轻量惩罚/加分；权重示例 αv=0.6、αu=0.3、αm=0.1。
- 关键结论：单信号奖励不够（"single-signal rewards are insufficient"）。

### E3. VoxelCodeBench: Benchmarking 3D World Modeling Through Code Generation
- arXiv `2604.02580`（2026-04-02，19 页）
- 为什么要它：把"代码能跑"与"场景符合描述"分开，并给出**五维人工评分表**。
- 核心做法：
  > "The execution success metric verifies that generated code runs without syntax or runtime errors, while API compliance detection identifies common violations such as invalid parameters and constraint violations."
  > "annotators evaluate five key aspects: whether any visible 3D object is present (Has Object), whether objects are accurately placed at specified coordinates (Position Correctness), whether specified materials and colors are correctly applied (Material Correctness), whether the generated geometry aligns with the specification (Shape Correctness), and the overall aesthetic quality on a 0–10 scale (Visual Quality)."
- 他们把 `Shape Correctness` 当主成功指标、`Visual Quality` 当次要指标——这正好对应我们"结构分 vs 视觉分"该怎么排序的问题。

### E4. SceneEval: Evaluating Semantic Coherence in Text-Conditioned 3D Indoor Scene Synthesis
- arXiv `2503.14756`（2025，WACV 2026，24 页）
- 为什么要它：把"用户明说的要求"和"没说但必须成立的物理常识"分成两套指标——我们缺的正是后者。
- 原文：
  > "fine-grained metrics for explicit user requirements—including object counts, attributes, and spatial relationships—and complementary metrics for implicit expectations such as support, collisions, and navigability."
- 注意：他们的 support / collision / navigability 是在**场景图/几何体上**算的，不是静态读源码——我们现有的 C11「接地」是文本推断，精度不可比。

## 2. 代码/图表转视觉成果：多级指标怎么分层

### E5. Design2Code: Benchmarking Multimodal Code Generation for Automated Front-End Engineering
- arXiv `2403.03163`（2024-03-05，19 页）
- 为什么要它：**把"渲染出来的图"和参考图逐元素比对**，是目前最成熟的"代码→像素→打分"流水线。
- 指标分层（原文）：
  > "Low-level Element Matching Metrics like CLIP…" + "Block-Match: … total sizes of all matched blocks divided by the total sizes of all blocks"
  > "comprehensive set of dimensions, including bounding box matches, text content, position, and color of all matched visual elements"
  > "High-level Visual Similarity … similarity of their CLIP (Radford et al., 2021) embedding … CLIP-ViT-B/32 after resizing screenshots to squares … mask all detected text boxes"
- 人工评估的优先级设定也值得抄：`content > layout > style`。

### E6. ChartMimic（`2406.09961`，ICLR 2025）与 ChartMaster（`2508.17608`）
- 为什么要它：同样"生成代码画图"，给了**低层像素/结构 + 高层判定**的组合，并且明确说了 CLIP 不可靠：
  > "Although CLIP Score … is widely used for assessing image similarity, in our preliminary experiments, it has struggled to distinguish variations in types and other critical elements in charts, resulting in a low correlation with human evaluation results. Therefore, we use only GPT-4o Score as our high-level evaluation metric."
- 对我们：**不要盲目上 CLIP**——同域细粒度判别它可能无效，ChartMimic 的实测就是反例。

### E7. VisEval: A Benchmark for Data Visualization in the Era of LLMs
- arXiv `2407.00981`（2024-07-01，19 页）
- 为什么要它：把"合法/可读/质量"拆成可自动检查的维度，并用 `pass rate` 汇总。
  > "a comprehensive automated evaluation methodology covering multiple dimensions, including validity, legality, and readability"
  > "we ascertain the 'Pass Rate' as the ratio of valid or legal results to the total number of queries, excluding the readability score"
- 报告口径：`Invalid Rate / Illegal Rate / Pass Rate / Readability Score / Quality Score` 五项并列。

### E8. LayoutGPT（`2305.15393`）与 SceneCraft（`2403.01248`）
- LayoutGPT：布局层用 `Precision / Recall / Accuracy`（物体与关系），图像层用 `CLIP Sim.`、`FID`，另有 `out-of-bound rate`（"percentage of scenes with furniture exceeding the floor plan boundary"）+ 用户研究作参考。
- SceneCraft：`CLIP score`、`constraint passing score`（他们报 88.9 vs 基线 5.6）、成对人工偏好（10 组两两对比，维度为 text fidelity / composition & constraint agreement）。

### E9. GT23D-Bench（`2412.09997`）
- "10 metrics"覆盖 text-3D 对齐与 3D 视觉质量，指标名包含 `CC`（纹理边界清晰度）、`DR`（纹理细节）、`Shape-C`（碎片检测）、`RA`（感知真实感）、`Mv-consis`（多视角一致性）、`GQ`（整体保真度）等，并声称与人类判断相关性更高。
- 对我们：说明"3D 视觉质量"在纯几何/程序生成里也能做成可计算指标，不必只靠人眼。

## 3. 自修复与判官可靠性（决定"要不要给 C 组满分"）

### E10. Is Self-Repair a Silver Bullet for Code Generation?（`2306.09896`）
> "when the cost of carrying out repair is taken into account, performance gains are often modest, vary a lot between subsets"
- 对我们：C 组必须同时报**成本**（我们已有 token/墙钟），且不能把"修到通过"当"能力更强"。

### E11. TaPR: Test-Aware Policy Refinement（`2608.00494`）
> "transforms execution feedback into a dense per-turn test-pass-ratio reward"
- 对我们：中间轮的 `pass_ratio` 可当作稠密分（我们已有的 `repair_rounds.csv` 正是这个形态）。

### E12. LLM-as-a-Judge 的可靠性证据
- `2502.06193` "Can LLMs Replace Human Evaluators? An Empirical Study of LLM-as-a-Judge in Software Engineering"
- `2507.10535` CodeJudgeBench
- 用途：如果我们打算用 VLM 打"美观分"，必须先引这两篇来说明可靠性边界，否则评审会挑这一点。

## 4. 补充摘录（第二轮抽取，补齐公式级细节）

### 4.1 SceneEval 的隐式指标完整清单
> "further incorporates metrics for implicit expectations, including **collisions, support, accessibility, out-of-bounds, and navigability**, offering a holistic view of physical plausibility."

即：碰撞、支撑、可达性、越界、可导航五项，都是在几何/场景图上算，不靠读源码。

### 4.2 GT23D-Bench 的 10 项指标（按原文图 1 列名）
- Text-3D Alignment：`Text Consistency`（多层级文本一致性）、`GA`（结构对齐 / Structural alignment）
- 3D Visual Quality：`CC`（边缘清晰度）、`DR`（纹理细节）、`Shape-C`（碎片检测）、`RA`（感知真实感）、`Mv-consis`（多视角一致性）、`GQ`（整体保真度）
- `DR` 的做法是把渲染视图反演回扩散模型噪声再重建，用 **Canny 边缘密度** `Ced(·)` 量化细节丰富度——即"细节"是算出来的，不是人打分的。
- `Mv-consis` 的做法：取某视角深度图投影成点云，再重投影到 180° 目标视角，与原目标视图做视觉相似度——用**几何一致性**代替主观判断。

### 4.3 VisEval 的三层检查器分工
> "the validity checker executes the code and verifies its capability to generate visualizations… the legality checker deconstructs the visualization to extract information such as chart type and data… the assessment of readability is the most challenging and complex part… We leverage the power of GPT-4V(ISION)"

即：**能跑通（validity，规则）→ 合法（legality，规则）→ 可读（readability，GPT-4V 判定）**。可读性因为"要综合考虑布局、尺度、颜色"，他们放弃了规则化。

### 4.5 WebUIProof 的交互测试组织方式
> "structured specifications and dense, executable interaction tests … a UI-agent harness that runs executable interaction tests in a headless browser using an iterative plan–act–observe loop: it locates DOM elements, performs actions, observes resulting UI/DOM changes, and checks the specified assertions."

即：**结构化需求 → 可执行交互断言 → headless 里 loop（找元素、执行动作、观察 DOM/画面变化、核对断言）**。仓库 `github.com/yunyuntsai/webuiproof-benchmark`。他们特别指出即使页面能渲染，交互类要求也经常失败，3D 交互模拟界面尤甚。

### 4.6 人工评估协议（可直接照抄的三种）
| 论文 | 规模 | 协议 |
|---|---|---|
| Design2Code `2403.03163` | 100 例 × 每题 **5 位评注者**，多数票 | Prolific 招募，$16/h，限美国、历史问卷 2500+ 且通过率 98%；共 60 人；判定优先级 **content > layout > style** |
| SceneCraft `2403.01248` | 10 组两两对比，共 **22 份回答** | 三个维度：文本忠实度、构图与约束一致性、整体美感；左右顺序随机 |
| VoxelCodeBench `2604.02580` | 五维逐项 + 观感 0–10 | 自建标注界面；`Has Object / Position Correctness / Material Correctness / Shape Correctness / Visual Quality` |

**最关键的一条**：Design2Code 验证了自动指标与人评的一致性——"simulated win rates vs human annotated 'win + tie' rates … **Pearson r = 0.975, Kendall τ = 0.931**"。也就是说"自动分能否替代人评"这件事**必须自证**，不能默认。

### 4.4 WorldBench 的"变异测试"（判断分数是否真的敏感）

做法：在一份世界文件里人为删掉/停用某特性，再让判官重评，正确结果应全部归零。

| 判官类型 | 5 个被删特性中仍被给分的 | 仍给的点数（满分 7.11） |
|---|---|---|
| 只看代码 | 4 / 5 | 5.44 |
| 只看截图 | 1 / 5 | 1.67 |
| 他们的（代码引用 + 巡视帧） | 4 / 5 | 3.55 |

同时记录了判官自身的噪声：**32 个未改动的条目里有 7 个前后判定翻转**（"7 of 32 items we did not touch changed verdict between the original run and this one"）。


## 5. 收集状态（第二轮后更新）

| 项目 | 状态 | 备注 |
|---|---|---|
| SceneEval 指标公式 | 部分 | 五项隐式指标已确认（collision/support/accessibility/out-of-bounds/navigability）；仍缺逐项阈值与聚合 |
| GT23D 10 指标定义 | 部分 | 指标名 + DR / Mv-consis / Text Consistency / GA 机制已抽到；其余计算式未取 |
| VisEval readability | 已补 | 确认用 GPT-4V 判、未规则化 |
| WorldBench 变异测试 | 已补 | 表 5 数据 + 判官噪声（7/32 翻转）；脚本在 `KrishBakshi/worldbench` |
| WebUIProof 交互断言 | 已补 | spec → 可执行断言 → plan-act-observe；仓库 `yunyuntsai/webuiproof-benchmark` |
| 人工评估协议 | 已补 | 见 4.6：5 人/题多数票（Design2Code）、10 组对偶 22 份回答（SceneCraft）、五维量表（VoxelCodeBench） |
| 自动指标与人评一致性 | 已补 | Design2Code 自证 r=0.975 / τ=0.931 |

## 6. 目前**没有**找到的东西（如实记录）

- 没有任何论文给出「Three.js 代码的通用质量分」；WorldBench 也只针对**一个体素岛开场场景**，权重（40/20/100/100/20）是作者为那个场景设计的，**不可直接搬到我们的 9 任务梯度**。
- 没有现成的中文场景（如"黄昏街景""室内房间一角"）的自动评分基准；最接近的是 SceneEval（室内，但评的是布局而非可运行代码）。
- 没有针对"单文件 HTML + importmap + CDN"这一形态的健壮性评测（离线可用性、CDN 失败降级）——只有 WebUIProof 提到 headless 执行。
