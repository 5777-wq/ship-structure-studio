# Plan 1 · 原院模板原地无损精改（template-in-place）实操手册

> 适用：手上有同院高质量 DWG/DXF 母图（如南京海辉 `tpl_midship1.dxf` / `tpl_basic3.dxf`）、希望产出“真设计院蓝图”级 CAD 的场景。  
> 结论先行：**有母图时优先走 `v5-R2` 真实拓扑重修引擎（`--cad-mode template_topology_fixed`，先由 Plan 1 生成样式/图框底座，再按本船拓扑重绘关键剖面与舱底/舱口/甲板室并跑 `R3V5`）**；不要仅靠“几何保留率 ≥95%”验收，否则会把母图大船的 4 跨双底、双舱口、多余水平桁与单壳内舷行一并带进成品。无母图时退回 `scripts/cad/` 的 Shapely 原型兜底。

---

## 1. 为什么方案一效果碾压纯代码 / 为什么不推荐三类捷径

| 做法 | 问题 | 本 Skill 的处理 |
|---|---|---|
| V3.2 纯代码重画（Shapely 原型） | 圆弧、尾型、引线、局部详图都是“示意图感”，缺少原院 110+ 细引线、34 个标准零件、114 根优雅引线等设计院质感 | 保留为**无母图兜底**（`--cad-mode code`，默认向后兼容） |
| 按长度粗暴过滤 GA 图元 | 容易把船壳/舱壁/舵桨切成断棍、蝴蝶结桨、空壳图 | 禁止“按长度硬筛”；只做**主窗口连通聚类过滤**，剔除远端孤块 |
| 无监督通宵重写 / 拍脑袋补数 | 坐标、标注、旧船残留无法自证；看似 0 碰撞实则删空结构 | 每一步对比原模板，硬门禁量测几何保留率、黑名单、压字/压框/越界、单位正则、局部 300 DPI 目检 |
| 未经验证就覆盖 `output/` | 回滚困难，版本混杂 | 必须 `version_ctl.py snapshot` + `verify` + `switch`，带着原版快照与 SHA-256 才允许切换 |

---

## 2. 目录与数据流

```text
scripts/cad_plan1/
├── plan1_common.py     # 通用引擎：窗口识别/过滤、缩放平移、逐句柄替换、尺寸覆写、块文字微移、图框重绘、舱底混骨、AutoCAD 导出
├── plan1_audit.py      # 8 项硬审计（A01–A08）
├── run_plan1.py        # CLI 总控（构建两图 → AutoCAD 导出/PNG → 审计）
└── profiles/           # 可选：为不同船写 profile 模块后用脚本导出 config JSON（本仓库以数据配置为主）
examples/
├── plan1_ndh282_config.json   # 宁东湖 282 的窗口/变换/映射/尺寸/新增文字/审计 key_tokens/review_crops
└── m4_crop_layout.json        # M4 嵌图裁剪布局（v4_template_in_place / v3_code 两套，可扩展）
reviewers/
└── r3_plan1_gate.py     # R3P 反刷分门禁（P1.01–P1.10）
scripts/version_ctl.py   # 通用多版本控制器（snapshot/verify/status/switch）
```

所有业务数值不写死在引擎里：**由契约/审定 JSON 派生 V 字典 → 导出到 config JSON → 引擎按句柄执行**。引擎本身只认识“配置 + 母图 + cad_source 图框模板”。

---

## 3. `plan1_ndh282_config.json` 字段速查

| 字段 | 含义 |
|---|---|
| `drawings.<kind>.window` | 主图窗口 `[x0,y0,x1,y1]`（母图坐标）；缺省时引擎用最大实体聚类自动识别 |
| `transform` | `{k, tx, ty}`：`new = k*old_rel + (tx,ty)`；中横为等比适配 `k=0.885`（JH-A2，标称 1:60），基本为 `k=1.0`（HH-A1 1:80） |
| `sheet` | 图幅 `paper_mm`、`scale`、图框键（`frame_JH_A2`/`frame_HH_A1`）、打印介质名、输出文件名 |
| `frame` / `frame_special` | 图号、图名、比例、船名、主要尺度值；`primary_title_shift_model`（HH-A1 主要尺度上移 350）、`center_tick_trim_y`（中心短线缩到 585.0） |
| `replace` / `delete_texts` / `dim` | 逐句柄替换文本与尺寸显示；未知句柄会被记入 `missing` 并阻断 |
| `dim_block_moves` | 尺寸块文字位移 `{handle:[dx,dy]}`；改 `*D` 匿名块内 MTEXT 插入点才生效 |
| `label_nudges` | 文字实体微移（防压线/列间挤压） |
| `poly_trims` | LWPOLYLINE 顶点 x 上限裁齐（如旧标签下划线尾段） |
| `geom_delete` | 旧标注图标句柄（如旧槽钢截面小折线） |
| `cargo_upgrade` | 货舱内底区纵底混骨改造参数：区界、水密肋位、实肋板 @1800、4+4 根 @617 细双点纵骨、机舱中心线 y=±2450 |
| `add_texts` / `add_lines` | 审计后新增内容（摘要、垂向分档行、注记、舱名、引线等），坐标为模型空间 mm |
| `audit` | `inner_border_paper/model`、`key_tokens`（CCS 2026 关键规格/模数）、`must_contain`（比例）、`forbidden_text` |
| `review_crops` | R3P 门禁自动生成的局部放大切片（名称、纸面 mm 框、dpi） |
| 顶层 `blacklists` / `unit_error_patterns` | 旧船/AI/乱码黑名单与单位笔误正则 |

---

## 4. 七步 SOP

1. **选母图并定主窗口**：确认母图来源与版本（`tpl_midship1` / `tpl_basic3`）；如窗口未知，让引擎自动聚类或指定 `window`。
2. **设定版式**：算出 `k/tx/ty`，确保内容在目标图框内框内且避开标题栏、主要尺度表；中横母图为 A1 1:50 无法原样装入 A2，需统一等比适配（本船 `k=0.885`，标题栏按 A2·1:60 标注）。
3. **生成/核对映射**：所有板厚、型材、人孔、肋距、模数从审定 JSON 派生；导出 config JSON；写清哪些句柄删除、哪些微移。
4. **构建**：`python scripts/cad_plan1/run_plan1.py --template-midship ... --template-basic ... --config examples/plan1_ndh282_config.json --out-dir ./plan1_out [--accore ...]`。
5. **AutoCAD 真实出图**：DWG/PDF + 250 DPI PNG；无 AutoCAD 时仅 DXF，审计自动跳过 PDF 项。
6. **硬审计与 R3P 门禁**：A01–A08 + P1.01–P1.10 + 10 张高分辨率切片 + 人工目检清单。
7. **归档并切换**：`version_ctl.py snapshot`（含 CAD+M4 文档）→ `verify` → `switch --dry-run` → `switch`；建议先 `doc` 阶段重生成 M4 嵌图与计算书再快照整套版本。

---

## 5. 两轮实战排坑清单（初版 + 用户 92 分复验返修）

### 5.1 几何与变换
- **只保留主窗口**：母图 DXF 中常残留远端孤块（如 44 个 `lianxi` 块引用、旧 `lianxide da`、空 MTEXT、RAY）。按实体中心聚类/窗口过滤；不要按“长度”删图元。
- **矩阵顺序**：ezdxf 行向量约定 `v' = v * M`；正确写法 `Matrix44.scale(k) @ Matrix44.translate(tx-k*x0, ty-k*y0)`（先缩放后平移）。写反会把平移也缩放，内容整体飞出图框。
- **缩放后 DIMENSION 必须显式覆写**：`<>` 自动测量会随缩放变化；所有尺寸 `dxf.text` 显式赋值并 `render()`。

### 5.2 文字/尺寸/块
- **MTEXT 自动换行**：旧值短（`[16`、`L6X195/65`），新规格长（`T275×8/140×8`）。替换后置 `dxf.width=0.0`，并把 T 型材换成原院堆叠分式 `\A1;T{\H0.7x;\S275×8/140×8;}`；一套表列会立刻清爽。
- **样式缺字**：旧 `hztxt` 样式不保证有 `×`/`Φ`；被替换文字统一切到 `长仿宋`（`SIMFANG.TTF`/`simfang.ttf`），与 Summary 文本一致。
- **旧槽钢图标**：`[36a`/`[36` 前的 `[` 是 3 条 `标注` 层折线，不是文字；标签换成 FB/L 型材后必须一并删除，否则出现“方框/压字”。
- **尺寸文字移动**：`dxf.text_midpoint + dimtype|128 + render()` 会被重算回原位置；正确做法是修改渲染后的 `*D…` 匿名块内 MTEXT/TEXT 的插入点（`dim_block_moves`）。需要隐藏某跨就把该尺寸 `text` 设为单个空格，`render()` 后块内不再生成文字。
- **尺寸链自洽**：
  - #26 竖向：`700 + 1200 + 1200 + 1000 + 1030 = 5130`，`+1000(围板) = 6130`；`5130` 总尺寸原与 `1200` 同点重叠，须左移；
  - #26 底部：按半宽 `B/2=4920 = 1220 + 1850 + 1850` 重排，隐藏多余两跨文字（不要 4×1850），`610` 作为 1220 的半档；
  - `617/2 = 308.5`（不是 308.3）。
- **压线微移**：新规格比旧值长会导致贴引线/贴邻列。用真实 PDF span 边界定量微移（如值列 `+220..+350`、`350×12+FB100×12` `+700`、`L125×80×8` `(+100,+220)`、`308.5` `(+450,-50)`）。
- **下划线尾段**：`#50 Ⅳ 详见放大图` 下划线 LWPOLYLINE 比文字多出约 3 mm，裁齐 x 上限即可消除“无主小标尺杠”。
- **摘要字号/间距**：JH-A2 右上 6 行摘要 1.8 mm、起点 y=408.4 mm、行距 2.63 mm；首行缩短避免超右框；与“主要尺度”表头保留约 2 mm 间距。
- **HH-A1 表头压字**：`主要尺度` 标题上移 350 model mm（4.375 mm 纸面），并把图框中心短线 `[420.5, 594→579]` 缩到 585.0（内框 584 外侧），否则短线穿过标题。
- **单位笔误**：`BL+5.13 mm` 应为 `BL+5130 mm`（与 `BL+3100 mm` 统一）；由 A06 正则 `BL\+\d{1,2}\.\d+\s*mm` 检出。

### 5.3 块清理（ezdxf 1.4 实测）
- `BlocksSection.purge()` 在 ezdxf 1.4 **不存在**；一次 `delete_block` 也可能因嵌套孤块引用而漏删（如 `degdfgdsfgdsf` 被未引用块 `dfgdsfgsfg` 引用，进而被清空失败）。
- 正确做法：**从 ModelSpace 可达性反向裁剪**——从 DIMENSION 的 `*D` 块、INSERT 递归收集可达块；仅保留可达块 + 2 个布局记录；删除其余块并允许二次清理。
- 旧 paper layout（`JH-A2`/`HH-A1` 含旧图号）必须清空实体，否则全库黑名单扫描必挂。

### 5.4 审计与目检
- **PDF 抽不到所有尺寸字**：矢量化的 `308.5` / `R200`、堆叠分式 `T275×8/140×8` 可能被拆行或抽取不到。PDF 文本检查只是辅助，必须 300 DPI 局部放大目检 + 人工清单（R3P `plan1_visual_checklist.json`）。
- **# 与与xx相似**：模板标题的 `#` 与数字/“与 52相似” bbox 会有少量重叠，属原院版式，应**显式豁免**而非放宽全局阈值。
- **框外文字**：JH-A2/A1 左侧登记栏（x<25 mm）是图框自带，豁免；但内容必须全部在内框 25..584 / 25..831 内且非图框几何不越框。
- **旋转/列偏移后检查**：改任何映射后都重跑 A01–A08；不要只看 PDF 文本，必要时跑 R3P 生成 10 张切片逐张看。

---

## 6. 审计与门禁

- `plan1_audit.py` → `plan1_audit_report.json`：
  - A01 几何保留率（母图主窗口结构几何 ≥95%；本模型 99.38% / 99.84%，删的分别是 6 条旧槽钢图标线 / 4 条货舱内底竖线局部）；
  - A02 旧船残词与旧数值模式（DXF 全库 + PDF）==0；A03 AI 废话/乱码/缺字 ==0；
  - A04 文字互压/压框/越界/非图框几何越界 ==0；
  - A05 CCS 2026 关键板厚/型材/模数 token 全命中；A06 单位笔误正则 ==0；
  - A07 DIMENSION 块文字插入点异常接近（<0.45×字高）==0；A08 标题比例（1:60/1:80）正确且无禁写文字。
- `reviewers/r3_plan1_gate.py` → `gates/r3p_report.json`：P1.01–P1.10，额外生成 10 张 ≥240 DPI 切片与 `plan1_review_crops/plan1_visual_checklist.json`。
- `reviewers/verify_all.py --plan1-midship-template ... --plan1-basic-template ... --plan1-config ...` 会把 R3P 追加进 R1–R4 复合门禁。

---

## 7. 版本控制器（`scripts/version_ctl.py`）

```bash
# 生成并登记版本快照（含 CAD 与 M4 文档/嵌图）
python scripts/version_ctl.py snapshot v4 --from output --include "*.dxf" --include "*.dwg" --include "*.pdf" --include "*.png" --label "v4 template-in-place"
# 校验所有版本哈希
python scripts/version_ctl.py verify
# 查看 active 与目标是否一致
python scripts/version_ctl.py status
# 预演切换 / 正式切换（自动备份被覆盖件；失败逐个回滚）
python scripts/version_ctl.py switch v4 --dry-run
python scripts/version_ctl.py switch v4
```

硬约束：**严禁未归档直接覆盖目标目录**；`switch` 仅接受已在 registry 且 SHA-256 校验通过的快照，先 staging、逐文件 `os.replace`、切换后全量复核，失败自动回滚。

---

## 8. 换新船复用步骤

1. 准备母图 `tpl_midship*.dxf`、`tpl_basic*.dxf`，确认与目标船结构体系（双底双舷/纵底横舷等）接近；
2. 从新船契约与审定 JSON 派生 V 字典，复制 `plan1_ndh282_config.json` 生成新 config（修改 `window/transform/sheet/frame/replace/dim/cargo_upgrade/add_texts/audit`）；
3. 对照母图跑 `run_plan1.py` + `r3_plan1_gate.py`，复制 `examples/m4_crop_layout.json` 增加新布局；
4. 更新 `references/` 中的船型差异与 `docs/demo/` 示例；
5. 用 `version_ctl.py` 登记新版本，人工验图通过后再切换。
