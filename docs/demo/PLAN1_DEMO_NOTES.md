# Plan 1 / v4 与 v5-R2 示例说明：为何从“仅看保留率”升级为“真实拓扑重修”

> **最新推荐（v5-R2）**：v4 仅以“几何保留率 ≥95%”作为硬门禁，导致跨船拓扑硬伤（母图 94.6 m 大船的 4 跨双底、3 道水平桁、双舱口、首尾内舷误留、`±4150` 舱底内舷、`Fr46` 贯舱、旧 `0.85 m` 甲板室等）仍能通过旧门禁。正式交付与新船复用请改用 **`scripts/cad_v5/`（`--cad-mode template_topology_fixed`）+ `reviewers/r3_v5_topology_gate.py`（`R3V5`）**；成品见 [v5_midship_full.png](./v5_midship_full.png)、[v5_basic_full.png](./v5_basic_full.png) 与 [v5_topology_zooms.png](./v5_topology_zooms.png)。下方保留 v4 实测过程作为对比存档。

本轮在同院母图 `tpl_midship1.dxf`（中横剖面图，A1 1:50）+ `tpl_basic3.dxf`（基本结构图，HH-A1 1:80）上**原地无损精改**，产出“真设计院蓝图”级两张图；与 V3.2 纯代码重建形成直观对比。

## 1. 成品与对比图

| 图片 | 说明 |
|---|---|
| ![中横成品](./plan1_midship_full.png) | 中横剖面图（JH-A2，图号 `NDH282-110-04`，按 A2·1:60 出图；标题栏比例 1:60） |
| ![基本成品](./plan1_basic_full.png) | 基本结构图（HH-A1，图号 `NDH282-110-03`，1:80 零缩放） |
| ![中横母图 vs 成品](./plan1_midship_tpl_vs_ours.png) | 左原院母图（A1·1:50）｜右方案一成品（JH-A2·1:60，统一等比适配 0.885） |
| ![基本母图 vs 成品](./plan1_basic_tpl_vs_ours.png) | 左原院母图（HH-A1·1:80）｜右方案一成品（HH-A1·1:80，零缩放） |
| ![6 处特写](./plan1_zooms_verify.png) | 6 处 300 DPI 特写复核：标题/围板、#26 尺寸链、右侧详图与摘要、船尾与燃油舱、货舱纵底舱底图、三段规格表与标题栏 |

## 2. 实测硬指标（Plan 1 审计 + R3P 门禁）

| 指标 | 中横剖面图 | 基本结构图 |
|---|---|---|
| 原院母图主窗口结构几何保留率 | **99.38%**（仅删 6 条旧槽钢标注图标折线） | **99.84%**（仅货舱纵底混骨局部改造删 4 条局部竖线） |
| 旧船残词/旧数值（DXF 全库 + PDF） | 0 | 0 |
| AI 废话/代码词/乱码/缺字方框 | 0 | 0 |
| 文字互压 / 压框 / 越界 / 非图框几何越框 | 0 | 0 |
| DIMENSION 块文字异常重叠 | 0 | 0 |
| 单位笔误正则（`BL+\d{1,2}\.\d+ mm`） | 0 | 0 |
| 标题栏比例 | 1:60（按 A2） | 1:80 |

换船/自定义布局时，`examples/plan1_ndh282_config.json` 是唯一数据入口；换母图只需提供新的 `window`、`transform`、图框和映射。

## 3. 复验返修（用户 92 分 → 目标 98 分，全部已修）

- **比例**：中横标题栏 1:50 → **1:60**（A2 出图；统一等比适配 0.885，母图为 A1 1:50）。
- **#26 竖向链**：`5130` 与下段 `1200` 同点重叠 → `5130` 左移 700 model；可见链 `700 + 1200 + 1200 + 1000 + 1030 = 5130`，`+1000(围板) = 6130`。
- **#26 底部横向链**：不再 4×1850；重排为 `610 / 1220 + 1850 + 1850 = 4920 = B/2`，隐藏多余两跨文字；`1220` 左移 372 避开 ←B 剖切箭头；A/B 字母不压数字。
- **A-A**：`308.3 → 308.5`（617/2），右移 450 / 下移 50 避开竖线。
- **压线微移**：`#50` 右下 `350×12+FB100×12` 右移 700；`#51` 左上 `L125×80×8` 右移 100 / 上移 220；`#50 Ⅳ 详见放大图` 下划线 `37CD5` 尾端裁齐（消除游离小标尺杠）。
- **摘要**：右上 6 行 CCS 2026 剖面模数摘要字号 1.6→**1.8 mm**，起点 y=408.4 mm、行距 2.63 mm，与“主要尺度”表头拉开间距、不越右框。
- **基本图**：`主要尺度` 标题上移 350 model mm 且图框中心短线缩短至 585.0；删除底部微缩肋位标尺；`双桨双舵 y=±2450` 移至舱底图上方留白并加细引线指向中心线；顶部注 4 的 `BL+5.13 mm` → **`BL+5130 mm`**；货舱顶 2 个小尺寸核对为 `1000 / 500`（围板高 1000、水平扶强材半高/间距 500）。

## 4. 为什么不能走“纯代码盲画 / 粗暴长度过滤 / 无监督通宵重写”

1. **纯代码从零拼**（V3.2 Shapely 原型）：轮廓与拓扑能闭环，但缺少原院 114 根细腻引线、44 处焊接符号块、34 个标准零件（带 R20 孔折边肘板、人孔、斜桨、舭部圆弧）与长仿宋堆叠分式的“设计院手感”；视觉上仍像示意图。保留为无母图兜底（`--cad-mode code`）。
2. **按长度硬筛实船 GA 图元**：为了“去杂乱”一刀切，结果把船壳、舱壁、舵桨切成断棍/蝴蝶结桨/空舱壳；且看似干净，实则丢掉结构。正确做法是按**主窗口聚类**过滤远端孤块。
3. **无监督通宵重写**：没有逐阶段人眼复核与硬门禁时，极易“删空原结构换 0 碰撞”“把 #26 水密舱壁误替成 #51 复制品”，越修越偏。必须先锁几何保留率、黑名单、压字/压框/越界、单位正则，再多轮 300 DPI 特写目检。
4. **本仓库的工程纪律**：默认 code 模式向后兼容；有母图时用 `--cad-mode template_in_place`；新增/修改须通过 `r3_plan1_gate.py`（P1.01–P1.10）并在 `version_ctl.py` 留快照后方可切换 `output/`。

## 5. 复现命令

```bash
# Plan 1 引擎（需自备母图 DXF；从 output 构建 + 审计 + 门禁）
python scripts/cad_plan1/run_plan1.py \
  --template-midship path/to/tpl_midship1.dxf \
  --template-basic path/to/tpl_basic3.dxf \
  --config examples/plan1_ndh282_config.json \
  --out-dir ./plan1_out --accore <accoreconsole.exe 可选>

# 流水线集成（模板模式 + 文档 + 自动 M4 裁剪）
python scripts/run_pipeline.py --stages cad_plan1,doc,verify \
  --cad-mode template_in_place \
  --template-midship path/to/tpl_midship1.dxf \
  --template-basic path/to/tpl_basic3.dxf \
  --out-dir ./studio_out

# 反刷分 R3P 门禁（10 张高分辨率特写 + 人工目检清单）
python reviewers/r3_plan1_gate.py --out-dir ./plan1_out \
  --template-midship path/to/tpl_midship1.dxf \
  --template-basic path/to/tpl_basic3.dxf

# 版本快照 / 切换（先归档校验，再切换）
python scripts/version_ctl.py snapshot v4 --from output --include "*.dxf" --include "*.dwg" --include "*.pdf"
python scripts/version_ctl.py switch v4 --dry-run
```

更多细节：
- [Plan 1 原地精改实操手册](../../references/plan1_template_in_place_playbook.md)
- [AutoCAD 2026 无头出图防坑规范](../../references/autocad2026_headless_playbook.md)
