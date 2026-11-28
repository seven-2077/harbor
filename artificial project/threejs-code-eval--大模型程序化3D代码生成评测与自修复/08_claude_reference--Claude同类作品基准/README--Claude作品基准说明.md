# Claude 同类作品基准（Fable 5.2 / Opus 5.5 等）

> 目的：给「我们生成的 9 个场景」找**内容同类、且有作者公开署名**的 Claude 作品做对照。
> 生成时间：2026-11-28。脚本：`render_claude_refs.py`（本机渲染）、`build_ref_boards.py`（对照板）。
> 原始仓库放在 `/root/agent_work/_ref_claude/`（不进本仓库）。

## 1. 专门收录 Claude 作品的网站（本次实际访问过）

| 站点 | 是什么 | 规模/说明 |
|---|---|---|
| **fablelist.000ooo.ooo** | Claude **Fable 5.2** 作品的专门索引，链接逐个人工打开核验，12 小时更新，附提示词入口 | 258 个可打开作品 + 157 个视频；2026-11-28 更新 |
| **artifacthof.com/made-with-claude** | 「Made with Claude」名人堂：托管在作者自己站点上的 artifact，人工核验 | 非 claude.ai 托管，可直接打开 |
| **claude-directory.pulkitxm.com** （仓库 `pulkitxm/claude-directory`） | 145 个 Claude artifact 实验，分九类，含 3D 游戏与着色器 | 有 GitHub Pages 预览与 live 链接 |
| **claudeartifacts.net/tag/3d** | 按 3D 标签聚合的 Claude artifacts | 含 3D office、分子可视化等 |
| **github.com/fengyiqicoder/awesome-fable-5.2** | Fable 5.2 的 awesome 列表；`all/3d-worlds.md` 单列 **55 个 3D 世界/场景** | 每条有作者、点赞数、提示词链接 |
| **github.com/theolundqvist/frontier-games** | **Opus 5.5 / GPT-6 Astra** 游戏与影片榜，按「能不能马上玩」排序 | 127 个游戏（97 个浏览器里一点就玩） |
| **github.com/xianyu110/awesome-claude-opus-5.5** | Opus 5.5 精选 491 例（含 3D 场景、可视化） | 另有 Skilloop 站内详情与提示词 |
| **skilloop.dev/zh/ai-video/opus-5-5** | 上述清单的网页版浏览界面 | 可按案例/提示词检索 |

## 2. 已落地的 Fable 5.2 作品（作者公开预览图，非本机实测）

`shots_public/*.gif`（首帧 `*_f0.png`）+ 拼图 `board_fable52.png`，共 11 件：

| 作品 | 与我们哪类任务同类 |
|---|---|
| Papertrails（无限立体书纸世界） | L1-1 几何体陈列 |
| Pocket City（街角变手绘小城） | L2-2 小房子 / L3-1 街景 |
| The Blue Hour（装饰艺术夜色城市） | L3-1 黄昏街景 |
| Summer Festival（海边小镇夏日祭） | L3-1 街景 |
| LanternTown（灯笼城镇广场） | L3-2 灯光 / L2-2 建筑 |
| LANTERNFALL | L3-2 灯光 |
| Sky Islands（浮空岛云海） | L3-3 昼夜小岛 |
| Pixel Village（像素村庄） | L2-2 小房子 |
| Code Planet（320KB 一颗行星） | L1-2 天体 / L3-3 小岛 |
| Galaxy Dive（飞入星系） | L1-2 星系 / L3-2 灯光 |
| Calibre 5.2 watch（一次生成的腕表） | L2-1 真实比例物体 |

## 3. 本机真实渲染的 Claude 作品（同一软件渲染、同一 900×620）

| 作品 | 模型（作者声明） | fps | 非背景占比 | 平均亮度 | 备注 |
|---|---|---|---|---|---|
| terrain_world_fable（整座岛 + 四季 + 昼夜） | Claude Fable 5 | 27 | **0.987** | 149.7 | 满分可见度基准 |
| modern-house-3d（别墅室内） | Claude 3.5 Sonnet | 15 | 0.444 | 30.0 | 截图停在封面菜单 |
| galaxy-particle-simulator（粒子星系） | Claude Sonnet 4.5 | 17 | 0.114 | 5.2 | 粒子密度低、整体偏暗 |
| sidi-bou-said-3d-walk（蓝白小镇） | Claude（claude-directory 收录） | 61 | 0.659 | 234.8 | 截图停在封面页，需点击进入 |
| halo-above-the-clouds（蓝调山间餐厅） | Claude Code (Opus 5.5) | 62 | 0.007 | 7.4 | 有 1 个资源 404，画面近黑，本机未渲染成功 |

对照：我们自己的同名任务里，最好的一组是 L3-3_B（非背景 0.666、亮度 81.0）、L2-3_C（0.984、151.5）。

## 4. 线上重作品为什么没进指标表（如实记录）

`sky_islands`、`the_blue_hour`、`lantern_town`、`pixel_village` 等 Fable 5.2 作品在本机浏览器里**直接崩溃**（`Target crashed` / `Page crashed`），`LanternTown` 单页跑到 214 秒后崩；日志显示 `THREE.WebGPURenderer: WebGPU is not available, running under WebGL2 backend`。原因是容器无 GPU、走 SwiftShader 软渲染，扛不住这些带后处理/WebGPU 的重场景。

因此：
- **能进指标表的**只有第 3 节这 5 个本地仓库作品（其中 2 个截图停在封面，1 个近黑）；
- **进不了指标表的**用作者公开预览图（第 2 节）做人眼对照，**不冒充实测**。

## 5. 复现

```bash
cd 08_claude_reference--Claude同类作品基准
/root/agent_work/venv/bin/python render_claude_refs.py            # 全部（线上重作品大概率超时/崩溃，会记 error）
/root/agent_work/venv/bin/python render_claude_refs.py fable_terrain_island sonnet45_house_interior   # 只跑指定的
/root/agent_work/venv/bin/python build_ref_boards.py               # 生成两张对照板
```
