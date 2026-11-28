# 01 文献与现状调研：大模型程序化 3D 代码生成与代码自修复

> 项目：threejs-code-eval--大模型程序化3D代码生成评测与自修复
> 调研日期：2026-11-28（UTC，服务器时间实测 `date -u` 输出 2026-11-28 08:17:51 UTC）
> 数据来源：**真实调用 arXiv API**（`http://export.arxiv.org/api/query`），原始 XML 与解析结果保存在
> `03_code--实验脚本与数据/raw_arxiv_*.xml`、`arxiv_raw_results.json`、`arxiv_selected.json`，脚本见
> `03_code--实验脚本与数据/arxiv_search.py`。所有下方条目的标题、作者、日期、摘要均来自 API 返回，未做人工编造。

## 1. 检索策略（可复现）

| 检索式代号 | arXiv 查询语句 | 检索条数（真实返回） | 时间排序 |
|---|---|---|---|
| Q1 | `all:"procedural 3D" AND all:"large language model"` | 4 | 提交日期降序，取前 12 |
| Q2 | `all:"scene generation" AND all:"large language model" AND all:"3D"` | 12 | 同上 |
| Q3 | `all:"self-repair" AND all:"code generation"` | 10 | 同上 |
| Q4 | `all:"program repair" AND all:"large language model" AND all:"feedback"` | 12 | 同上 |

补充：对上述结果中与主题最相关的 16 个 arXiv id 做了 `id_list` 二次精确拉取（`raw_arxiv_selected.xml`），
以获得完整摘要文本用于分析。检索限速遵守 arXiv 建议（每次请求间隔 3.5 秒）。

> 说明：Q1 仅 4 条，反映“程序化 3D + LLM”这一交叉方向的论文体量仍小；绝大多数工作集中在**扩散/布局生成**
> 而非**可直接运行的 Three.js 代码**，这正是本项目选题的空白点（见第 4 节）。

## 2. 代表性文献（8 篇，按主题分两组）

### 2.1 A 组：程序化 3D 生成 / 场景合成（LLM 驱动）

| # | 论文 | arXiv ID | 提交日期 | 核心方法 | 对本项目的启示 |
|---|---|---|---|---|---|
| L1 | **3D-GPT: Procedural 3D Modeling with Large Language Models**（作者含 Chunyi Sun 等） | 2310.12945v2 | 2023-10-19 | LLM 作为“调度者”，拆分为 conceptualization / modeling / integration 三个 agent，通过函数调用驱动 Blender 程序化建模 | **分阶段编排（先想清楚再写代码）能显著降低单次生成的语义漂移**，直接支撑本项目的 B 组设计（先出结构化蓝图再出代码） |
| L2 | **3Dify: a Framework for Procedural 3D-CG Generation Assisted by LLMs Using MCP and RAG** | 2510.04536v1 | 2025-10-06 | 用 MCP 工具协议 + RAG 检索把 LLM 输出转成可执行的 3D-CG 程序 | 说明“LLM 输出代码 + 外部工具校验”是主流落地形态；本项目用**静态检查器**充当轻量工具层 |
| L3 | **Proc3D: Procedural 3D Generation and Parametric Editing of 3D Shapes with LLMs** | 2601.12234v1 | 2026-01-18 | 提出 *procedural compact graph*（PCG），把 3D 模型编码为带参数的算法规则图，从而可编辑、可参数化 | 相比不可编辑网格，**参数化/可重跑的程序代码**才是评测与修复的合适对象；本项目产物为纯文本 `index.html`，天然可 diff、可修复 |
| L4 | **HomeWorld: A Unified Floorplan-to-Furnished Framework for Generating Controllable, Densely Interactive Whole-Home Scenes** | 2606.06390v1 | 2026-06-04 | 分层框架：300K 真实户型训练 LLM 生成户型 → 再布置家具，强调仿真可用性 | **分层（先布局后填充）** 与本项目 L2 家具/建筑任务的分级设计同构；也提示“物理一致性”是场景质量的高阶指标 |
| L5 | **MAGIC: Transition-Aware Generation of Navigable Multi-Scene Game Worlds with LLMs** | 2607.11594v1 | 2026-07-13 | 面向多场景游戏世界，要求 portal 两端坐标一致、内部可导航、跨文件连接一致 | 说明**坐标一致性/连通性**是 LLM 场景生成的典型失败点——正是本项目静态检查器可自动检测的对象（如相机位置落在场景外、Mesh 无 y=0 支撑） |
| L6 | **NaLA: A 3D Native LLM Layout Agent for High-quality 3D Scene Generation** | 2606.29395v2 | 2026-06-28 | 3D-native（直接操作 3D token/布局）的 LLM agent，而非纯文本推理 | 与本项目形成对照：native 3D 表示擅长几何质量，但**不产出可交付的 Web 代码**；Web 端可运行代码是另一条可评测赛道 |
| L7 | **STABLE: Simulation-Ready Tabletop Layout Generation via a Semantics-Physics Dual System** | 2605.16137v2 | 2026-05-15 | 语义 + 物理双系统，保证桌面布局可仿真（无穿模、可稳定放置） | 给出**无需渲染即可计算**的客观指标思路（穿模/支撑/重叠），本项目据此实现 AABB 重叠检测 |

### 2.2 B 组：代码自修复 / 反馈驱动修复

| # | 论文 | arXiv ID | 提交日期 | 核心结论 | 对本项目的启示 |
|---|---|---|---|---|---|
| L8 | **Is Self-Repair a Silver Bullet for Code Generation?** | 2306.09896v5 | 2023-06-16 | 系统性评估自修复：**仅靠“模型自己看自己的代码”收益有限**；带外部反馈（单测/执行结果）时收益明显 | 本项目 C 组不采用“自由反思”，而是**把静态检查器的结构化报错文本喂回模型**，属于“外部反馈”范式 |
| L9 | **How Many Tries Does It Take? Iterative Self-Repair in LLM Code Generation Across Model Scales and Benchmarks** | 2604.10508v1 | 2026-04-12 | 迭代自修复的**边际收益递减**，轮次过多会引入回归 | 因此本项目 C 组**上限硬性设为 2 轮**，与文献结论一致，避免无限循环 |
| L10 | **DebugRepair: Enhancing LLM-Based APR via Self-Directed Debugging** | 2604.19305v1 | 2026-04-21 | 仅给异常栈（outcome-level）不足以定位根因，需要**中间运行时状态** | 本项目检查器除“报错”外还输出**可定位的行号/对象名/数量统计**，等价于提供中间状态 |
| L11 | **PracRepair: LLM-Empowered Automated Program Repair Inspired by Human-Like Debugging Practices** | 2606.17612v1 | 2026-06-16 | 静态/检索上下文 + 粗粒度验证结果利用不足，需利用**失败执行动态**与补丁验证动态 | 提示第 2 轮修复应附上**上一轮改了什么、剩余错误是什么**（本项目已实现 diff 摘要） |
| L12 | **Validation Evidence in LLM Repair Agents: How Much of What Passes Actually Tests the Bug?** | 2607.28871v1 | 2026-07-30 | “通过了检查”不等于“真的对”，验证证据强度需分级 | 本项目因此**不把语法通过当作质量通过**，另设完整度评分（相机/光照/材质/动画/Mesh 数），并在报告中明确“语法通过 ≠ 视觉正确” |
| L13 | **Compilation Is Not Correctness: Scan-by-Scan Evaluation of LLM-Generated PLC Programs** | 2610.28675v1 | 2026-10-19 | 编译通过 ≠ 语义正确，需逐层扫描评测 | 直接支撑本项目“`node --check` 通过率”与“完整度得分”**分离报告**的设计 |
| L14 | **TaPR: Test-Aware Policy Refinement for Feedback-Conditioned Code Generation** | 2608.00494v1 | 2026-08-01 | 把执行反馈转成**逐轮稠密奖励**（per-turn test-pass-ratio）才能真实评估自修复能力 | 本项目把“每轮检查器通过项数/总项数”记录为 `pass_ratio`，即稠密奖励的轻量版 |

## 3. 与本项目的关系：评测空白点

综述上述 14 篇：

1. **生成侧**（L1–L7）几乎全部走“结构化中间表示 / 布局 / 扩散”路线，产物多为 3D 资产或场景文件，
   **极少以“单文件、可直接在浏览器打开的 Three.js HTML”作为一等交付物**。
2. **修复侧**（L8–L14）的主流结论是：外部工具反馈有效、轮次收益递减、编译通过≠正确。
   但这些结论主要在 Python/HumanEval/LiveCodeBench 上得到，**缺少 WebGL/Three.js 这类“有运行时但难断言”的图形代码验证**。
3. 因此本项目把两者拼起来做一件事：
   **在 Three.js 单文件场景这一“可静态检查但难以自动断言视觉正确”的领域，测量 A/B/C 三种生成策略与 2 轮静态反馈自修复的真实收益。**

## 4. 由文献导出的研究假设（进入实验设计）

- **H1（语法层）**：三种策略的 `node --check` 语法通过率差异不显著——因为现代 LLM 已极少写出真正的语法错误（对应 L8/L13：编译层太容易）。
- **H2（蓝图效应）**：B 组（先出坐标/灯光蓝图再写代码）在**完整度得分**上显著高于 A 组，尤其在 L3 多光源动态场景，因为蓝图强制模型显式规划光照与动画。
- **H3（修复效应）**：C 组经过 ≤2 轮静态反馈修复后，完整度得分应高于同任务的 A 组，且**第 1 轮增益 > 第 2 轮增益**（边际递减，对应 L9）。
- **H4（废弃 API）**：仍会观测到 `outputEncoding` / `THREE.Geometry` 这类**过时 API 残留**，且这部分错误最容易被静态检查器捕获、被自修复消除（对应 L10：可定位报错修复效率最高）。

## 5. 局限与引用说明

- 检索窗口为 2023-10 至 2026-11（覆盖“近两年 + 领域奠基作”）；Q1 仅 4 条，样本量小，综述结论不代表全领域。
- 上述论文的**方法细节**来自 arXiv 摘要（真实拉取），未逐篇精读全文；涉及具体数值的结论均标注为“摘要所述”。
- 本项目为评测工作，**未使用上述论文的代码/数据**，仅借鉴其方法学设计。
