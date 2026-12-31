---
name: ship-structure-studio
description: 内河钢质船舶结构设计与合规制图五阶段可复用工程技能——读取主尺度、型值与规范契约，完成《船舶结构设计1》静水力与总纵外力（邦戎曲线/麦卡尔法）、CCS 2026 结构构件与中横剖面模数/应力/屈曲闭环（含 Excel COM 公式缓存持久化）、四模式 CAD 成图（推荐有原院母图时用 v6 `template_surgical` 基于 v4 原地精修引擎，另有 v5-R2 `template_topology_fixed`、v4 `template_in_place` 与默认 V3 纯代码 Shapely 兜底）、参数化 M4 嵌图裁剪、三份 DOCX/PDF 正式计算书与目录真实页码回写及手写精简版，并内置 R1–R4 + R3V6/R3V5 门禁及多版本控制器。
---

# ship-structure-studio — 内河钢质船舶结构设计五阶段 Skill（v1.5.0）

## 1. 适用范围与设计目标

本 Skill 已通过**三案例**全链路确定性复现验证（`宁东湖 282` A组基准 `55.0 m`、`宁东湖 282` B组差异化满载到港 `55.0 m`、`宁高翔 16` 船海 4 班 `62.3 m`），另有重散货（`ν=0.42`）真分支冒烟验证，并配置 GitHub Actions 三案例离线 CI（Python `3.11`/`3.13`）：

- **输入**：一份主尺度/载荷/结构开关契约 JSON（见 `schemas/ship_structure_spec.schema.json`）、一份型值与邦戎真源 JSON；可选原院轮廓图框提取 JSON 与精确节点详图 JSON。
- **输出**：M1 设计 1 结果与 3 张工程图、M2 CCS 2026 规范构件计算（A组 105 项、B组差异化 103 项、宁高翔 16 109 项）+ 中横剖面模数/应力/屈曲闭环 + Excel、M3 A2 中横剖面图与 A1 基本结构图（DXF/DWG/矢量 PDF）+ 14 张高清切片、M4 三份 DOCX/PDF 正式计算书（目录页码两遍回写）+ 3 份手写精简版、R1–R4 / R3V6 门禁报告。
- **v1.5.0 更新（2026-12-31 V12.1 终审经验全量回灌）**：
  - **计算书排版与口径收口**：`doc_common.py` 新增 `add_landscape_figure_page(...)`、`w:doNotCompressPictures` 及全节页眉页脚（`is_linked_to_previous=False`）；《设计1》3 张大图改为横放 A4 插页，补充 `∇=Δ/(ρk)` 定义、`q_max/q_min` 位置与附录 A `表A-2`/`表A-3`（动态读取 `r=2.50 m` 迭代与 20 站结果）；《结构规范》与《总纵强度》修正 `舱口宽度与船宽比 b/B`、§2.2.4.11/12 剪切条款、§2.2.5.11（`0.8σu`）vs 静置波参考值严格表述、§2.2.1.3(1)/§8.2.3.3 专门条款优先说明、实算范围限定、`P11` `s/t` 实时核算、`fx()` 统一全角 `×`；手写精简版公式顺序化（`1–6`、`6a/6b` 防右裁切）、`cm²/cm³/cm⁴` 上标归一及打印须经教师同意提示。
  - **Excel 可读性增强**：`calc_midship_modulus.py` 补充 6 项 `_PARAM_LABELS` 中文标签、Sheet3 主控判定与 Sheet4 屈曲基准快照说明（“重新复算更新”），并更新 `bending_sign` 动态说明。
  - **通用 A1 1 号坐标纸邦戎曲线生成器**：新增 `scripts/calc/build_bonjean_scheme_b.py`（全 CLI 参数化，同步输出 `841×594 mm` PNG/PDF 与 1:1 `Layout1` 视口 DXF，自动适配船长/吃水/面积比例尺并显式区分 `d_B_ref` 型值线与静水 `Ta/Tf`）。
  - **终审排雷手册**：新增 `references/v12_1_cad_and_doc_audit_playbook.md`，沉淀 `$LTSCALE=比例`、`e.set_bg_color("canvas", scale=1.15)` 防 AutoCAD 2026 `ErrorStatus=53`、遮罩尾绘制顺序、`dimdsep=46`、`set_location(..., leader=False)`、真梁拱弧 `R=(B/2)²/(2f)+f/2` 与打包 SHA-256 闭环规范（不含任何 `.dxf`/`.dwg` 或个人/本机路径）。
- **v1.4.1 规则同步（2026-12-27 审定回灌）**：ER02/ER04 按 §2.14.3.3 取 1.3×；新增 §2.2.5.12 横骨架普通甲板横梁刚度复核（P27）与 §2.8.4.1(1)/§2.8.4.2 舱口边甲板纵桁（含围板）定量复核（按图 2.8.4.1：b1=(B1−b)/2、b1/2=(B1−b)/4，I≥2.75Wl）；G03 在 Excel/正式书/手写版统一按“单舱满足(总长实船约束)”的 104/105 口径（calculator 的 pass_count 仍保持 105 以兼容原 CI，文档层计算 _N_FULL）；补齐 §8.2.3.3 弯扭组合豁免说明、§2.14.3.6/§2.13.2.1 构造说明；Excel 屈曲表改为真实公式（工作应力/允许应力/利用率/判定，B01 取 0.8σu），Sheet2/3 参数摘要改为 `k=v；…` 可读文本；D1/结构/总纵文档措辞同步（旧指导书→《船舶结构设计1》指导书口径、§8.2.3.2 引用、迭代/排水量误差表述、G05 显示 700~1500 mm 下限控制等）。
- **v1.4.0 新增**：6 类同班多组防撞车差异化开关（`weight_dist_mode`、`strong_frame_step_frames`、`profile_preference` 含折边板型材库、`sheerstrake_acts_as_fender` §2.3.5.3 真增厚、`bulk_stowage_factor_v_m3_t <= 0.45` 重散货真分支、`K_factor` 高强钢全链路缩放）、`--load-case` 全局工况联动（`满载出港/满载到港/空载到港` 零串词）、修复 `wing_tank_bays_fr` 4 等分免设制荡舱壁与 `P36` 面板宽回归、以及 `scripts/cad_v6/` **动态 JSON 数据绑定**、`examples/ndh282_variant_spec.json` 第三示例与三案例 CI。
- **v1.3.0 历史**：全链路多船参数化、`structural_geometry.t_deck_design_mm`、封面/船名 CLI 覆盖参数、`examples/ngx16_*.json` 第二实船示例、双船离线 CI（`v1.2.1` 已同步 V7 精修：`29500×7400` 货舱口、`4×R900/R1350`、单条对角线、`$INSUNITS=4`、零上标 `²`、`§2.2.1.1` 与主机基座 `8.5 mm` 口径）。
- **定位**：既是可复现工程基准，也是换船设计时的参数化起点。严禁把成果写成“只读固定数字”；所有结果由脚本从输入契约与真源计算生成。

## 2. 输入与参考真源

| 文件 | 作用 |
|---|---|
| examples/ndh282_spec.json | 宁东湖 282（船海 1 班 A组，55.0 m，满载出港基准）主契约 v1.1.0-audited |
| examples/ndh282_variant_spec.json | 宁东湖 282（船海 1 班 B组，55.0 m，满载到港差异化）第三示例（`trapezoid_alt` + 4 档强框 + 护舷材 + 槽钢优先 + 4 等分舷舱） |
| examples/ndh282_offsets_and_bonjean_ref.json | 宁东湖 282 0–10 站实测型值、静水力与邦戎面积参考表 |
| examples/ngx16_spec.json | 宁高翔 16（船海 4 班，62.3 m）第二实船主契约（含 `t_deck_design_mm=14.0`） |
| examples/ngx16_offsets_and_bonjean_ref.json | 宁高翔 16 0–10 站实测型值、静水力与邦戎面积参考表 |
| examples/cad_source_extract.json | 实船 1:1 闭合轮廓/舵叶/尾柱/桨/甲板室 + 原院 HH-A1/JH-A2 图框 + 1:3 舷顶列板节点 + 层线型标准 |
| examples/cad_template_details_exact.json | 原院 1:30 节点 Ⅰ–Ⅴ、旁桁材开孔图、A-A 剖面精确矢量 |
| schemas/ship_structure_spec.schema.json | 通用契约 JSON Schema（换船时校验新契约） |

## 3. 目录结构

    ship-structure-studio/
    ├── SKILL.md / README.md / requirements.txt / pyproject.toml
    ├── .github/workflows/ci.yml  双船离线回归 + 零跨船泄露 + 洁净度 CI（ubuntu-latest, Python 3.11/3.13）
    ├── schemas/ship_structure_spec.schema.json
    ├── examples/  （NDH282 + NGX16 双船真源 + CAD 提取 JSON + plan1_ndh282_config.json + m4_crop_layout.json）
    ├── references/（CCS 2026 vs 2009 差异、CAD/文档排雷手册、V12.1 终审排雷手册、全 6 模板 34 零件量化规范、
    │               plan1_template_in_place_playbook.md、autocad2026_headless_playbook.md）
    ├── docs/demo/ （V3 纯代码原型图 + Plan 1 v4 成品/对比 + v5-R2 拓扑重修 + v6 原地精修成品与特写 + PLAN1_DEMO_NOTES.md）
    ├── scripts/
    │   ├── run_pipeline.py       统一 CLI 总控（--cad-mode code|template_in_place|template_topology_fixed|template_surgical）
    │   ├── version_ctl.py        通用多版本控制器（snapshot/verify/status/switch）
    │   ├── calc/                 calc_design1.py / plot_design1.py / build_bonjean_scheme_b.py（A1 1号坐标纸）/ profiles_db.py / calc_structure_2026.py / calc_midship_modulus.py（含 Excel COM 公式缓存回写）
    │   ├── cad/                  V3 纯代码兜底：cad_kernel.py（Shapely 内核与 0.05 mm 拓扑门禁）/ template_blocks.py / cad_components.py / archetypes/ / cad_midship_struct.py / cad_basic_struct.py
    │   ├── cad_plan1/            Plan 1 v4 模板原地无损精改引擎：plan1_common.py / plan1_audit.py / run_plan1.py
    │   ├── cad_v5/               v5-R2 真实拓扑重修引擎：v5_common.py / v5_targets.py / v5_midship.py / v5_basic.py / v5_plates.py / run_v5.py
    │   ├── cad_v6/               v6 原地拓扑精修引擎（推荐）：v6_midship.py / v6_basic.py / run_v6.py（语义定位全部 cad_plan1 新建实体）
    │   └── doc/                  doc_common.py / build_doc_*.py / build_handwritten_docs.py / export_pdf_toc.py / m4_crops.py / make_m4_crops.py
    └── reviewers/                verify_all.py + r1_design1_gate.py … r4_doc_gate.py + r3_plan1_gate.py（R3P，v4）+ r3_v5_topology_gate.py（R3V5，v5-R2）+ r3_v6_surgical_gate.py（R3V6，v6）

## 4. 五阶段 SOP（标准作业程序）

### 阶段 1：calc1 — 静水力、邦戎曲线与总纵外力
- 脚本：scripts/calc/calc_design1.py + plot_design1.py。
- 核心：20 站麦卡尔法（站 0/20 折半）、坦谷波中拱/中垂、甲板含梁拱封顶截断、尾悬体 2.8 m 显式积分、PCHIP 垂向/纵向加密、r=1.25 m 主工况 + r=2.50 m 附录对比。
- 输出：design1_results.json、figs/bonjean_20st.{png,pdf,dxf}、figs/qnm_r125_hog_sag.{png,pdf}、figs/qnm_r250_compare.{png,pdf}。
- 红线：t 与 kN 严格区分；剪力/弯矩首尾归零闭合；术语统一“邦戎曲线”。

### 阶段 2：calc2 — CCS 2026 构件规范计算 + 中横剖面模数闭环
- 脚本：calc_structure_2026.py → structure_components_2026.json；calc_midship_modulus.py → design2_results.json + 结构计算及剖面模数校核_2026.xlsx。
- 核心：105 项构件/限值逐项选型（W0/I0/Mw/Fw 按 2026 公式）；全船中横剖面 A、z_n、I、等效甲板距 VD、W_bottom、W_deck；静水/航行正应力与剪应力许用；9 项板格屈曲。 另含 §2.14.3.3 机舱单底实肋板 1.3×、§2.2.5.12 普通甲板横梁刚度、§2.8.4.1(1) 舱口边甲板纵桁（含围板）定量复核与 §8.2.3.3 弯扭组合豁免论证。
- 红线：W0 = aK1K2L²B（L≥50 m，不是 2009 的 LBD 形式）；VD 必须按 §8.2.2.2 用于甲板模数；内舷顶/底列板 +1 mm；人孔边距 ≥ max(0.15h,150 mm)；不允许硬编码旧模板数值。

### 阶段 3：cad — V3 三层拓扑驱动原院级 CAD 成图（Shapely 内核 + 提纯块库 + 3 套原型）
- 底座：
  - `scripts/cad/cad_kernel.py`：基于 `shapely` 提供类 AutoCAD 的 `clip_segment_to_poly` / `trim_vertical_in_poly` / `trim_horizontal_in_poly` / `offset_strip_polygon` / `fillet_polygon` / `boolean_plate` / `flanged_bracket_geom` 与 `audit_topology_strict(tol_mm=0.05)`；原生 `SIMFANG.TTF` 长仿宋 (`width=0.67`) 与 **CB/T 325 10 图层**（粗 `0.30`/细 `0.13`/标注 `0.09`/中心 `0.05`）；支持 Windows 注册表自动定位 AutoCAD 2022–2026（零本机路径硬编码）。
  - `scripts/cad/template_blocks.py` + `cad_components.py`：从 6 份南京海辉/南京泛洋原院模板（22,932 实体 + 11 块）提纯的 `B01–B10` / `C01–C34` 闭环块（含防穿底四叶斜桨、圆角平衡舵与同心圆弧底踵、`lianxi` 连续/间断箭头、板缝 `入`、布尔减 `R20` 孔折边肘板、布尔闭环 `CN-3` 纵骨切口、双向 `±45°` 剖面线 `1:3` 舷顶焊接详图、`1:20` 角隅板削斜焊缝等）。
- 3 套跨船型语义原型（`scripts/cad/archetypes/`）：
  - `archetype_1_hybrid.py`：纵底横舷混合骨架双壳船（默认由 `cad_midship_struct.py` / `cad_basic_struct.py` 驱动）；
  - `archetype_2_longitudinal.py`：全纵骨架多货舱大船（适配 75–120 m 级三货舱球鼻艏大船，如 2 班宁高凤 586）；
  - `archetype_3_transverse.py`：横骨架单层底单货舱船（含单桨桨窗、中/旁内龙骨、翼舱撑材与舭部 X 肘板）。
- 红线：主结构线 0.05 mm 容差零断线/零飞线、螺旋桨/舵叶与船体多边形交集面积为 0（严禁穿底）、全文本零 `?` 乱码、三视图舱壁 0.000 mm 对齐；无 AutoCAD 时加 `--no-autocad` 仅导出 DXF。

#### 3B（推荐，有原院母图时）：Plan 1 模板原地无损精改引擎
- 引擎与配置：`scripts/cad_plan1/{plan1_common,plan1_audit,run_plan1}.py` + `examples/plan1_ndh282_config.json`；图框模板取自 `examples/cad_source_extract.json` 的 `nanjing_haihui_templates`。
- 两种入口：
  - 直接：`python scripts/cad_plan1/run_plan1.py --template-midship <tpl_midship*.dxf> --template-basic <tpl_basic*.dxf> --config examples/plan1_ndh282_config.json --out-dir ./plan1_out [--accore <accoreconsole.exe>]`
  - 流水线：`python scripts/run_pipeline.py --stages cad_plan1,doc,verify --cad-mode template_in_place --template-midship ... --template-basic ... --out-dir ./studio_out`
- 引擎能力：主窗口聚类过滤（剔除远端孤块）→ 统一等比适配 / 零缩放平移（先缩放后平移，行向量矩阵）→ 逐句柄文本替换（MTEXT `width=0`、长仿宋统一切换、T 型材 `\A1;T{\H0.7x;\S…;}` 堆叠分式）→ DIMENSION 显式覆写 + `render()` + `*D` 匿名块文字位移（改插入点，不改 `text_midpoint`）→ 标签微移/下划线尾段裁齐 → 旧 paper layout 清空与未引用块可达性清理 → 正规 HH-A1/JH-A2 图框重绘（HH-A1 主要尺度上移 350 model mm、中心短线缩至 585.0）→ 可选货舱纵底混骨局部改造（`cargo_upgrade`：16 道 @1800 粗单点实肋板 + 5 道水密保留 + 4+4 根 @617 细双点纵骨 + 机舱 2 条 `中心线` y=±2450）→ AutoCAD 2026 无头 DWG/PDF 导出 + 250 DPI PNG。
- 数据驱动：`plan1_ndh282_config.json` 包含 `window/transform/sheet/frame/frame_special/replace/delete_texts/dim/dim_block_moves/label_nudges/poly_trims/geom_delete/cargo_upgrade/add_texts/add_lines/audit/review_crops` 与顶层 `blacklists/unit_error_patterns`；换船只需换母图并改配置（详见 `references/plan1_template_in_place_playbook.md`）。
- 审计：`plan1_audit.py` A01–A08（几何保留率≥95%、旧船/AI/乱码、文字互压/压框/越界、CCS key tokens、单位笔误正则如 `BL+\d{1,2}\.\d+ mm`、DIMENSION 块文字插入点碰撞、标题比例/禁写）；`reviewers/r3_plan1_gate.py`（R3P，P1.01–P1.10）追加 10 张 ≥240 DPI 切片与 `plan1_visual_checklist.json` 人工目检清单。
- AutoCAD 要点：`CTAB Model` + `_UCS W`、按 `$PSTYLEMODE` 选 `monochrome.ctb/.stb`、**纯 ASCII 随机临时目录**、导出后校验 PDF 非空白；详见 `references/autocad2026_headless_playbook.md`。

#### 3C（历史备选）：v5-R2 真实拓扑重修引擎（`--cad-mode template_topology_fixed`）
- 引擎与门禁：`scripts/cad_v5/{run_v5,v5_common,v5_targets,v5_midship,v5_basic,v5_plates}.py` + `reviewers/r3_v5_topology_gate.py`（`R3V5`，`V5.01–V5.07`）。
- 为什么取代仅看“几何保留率 ≥95%”的 v4？因为 v4 在只查保留率的前提下，允许母图大船拓扑（#51/#50 4 跨 7 纵骨与 3 道水平桁、双舱口、首尾单壳误留内舷、舱底内舷 `±4150`、旧 `0.85 m` 甲板室、`Fr46` 贯舱）蒙混过关。`v5-R2` 先由 `cad_plan1 --no-autocad` 生成样式/图框底座，再做**真实拓扑重修与语义解析**（不依赖 `cad_plan1` 新生成句柄稳定性）：
  - 中横：#51 组合肋板（0 人孔、单三角形肘板）、#50 实肋板（2 椭圆人孔 + `Φ108×4`/`Φ60×4`）、#26 水密无孔实肋板（竖向 `-10×100`）；仅保留 BL+3100 1 道舷侧纵桁；放大图 Ⅰ–Ⅴ 修正 `T225×8/140×8` / `T275×8/140×8` 与真 `t=10` 肘板；`#26` 竖链 `700+2400+2030=5130` / 总高 `6216.9` 与底链 `6×617 / 2×1850 / 1220`。
  - 基本：单一大舱口 `7400×29500 R900` + 四角 `t=18` 加厚板；舱底内舷精确 `±3700` 与旁桁材 `±1850`；删除 `±2800` 旧轴线、残框 `500/1000` 与 5 个假 `617` 标注；`Fr46` 严格限定于左右舷舱（0 贯舱）；LOA=`58800`、Fr78~99 共 22 肋位 `@500`、纵剖双底 `700` / 甲板 `5130` / 围板 `6216.9`、两层甲板室（`41740 / 44190`，`注 5` 净空 ≥400 mm）、双桨虚线投影标注。
- 入口：
  - `python scripts/run_pipeline.py --stages calc1,calc2,cad,doc,verify --cad-mode template_topology_fixed --template-midship path/to/tpl_midship1.dxf --template-basic path/to/tpl_basic3.dxf --out-dir ./studio_out`
  - `python scripts/cad_v5/run_v5.py --template-midship ... --template-basic ... --spec examples/ndh282_spec.json --out-dir ./v5_out`
- 文档与 Excel 协同：`calc_midship_modulus.py` 在保存后自动尝试 Excel COM（或 `PATH` 中的 `soffice`）重算并写入全部 130 个公式缓存值（补齐 `B08/B09` 剪切屈曲应力，清除内部代号）；`m4_crop_layout.json` 内置 `"v5_topology_fixed"` 裁剪预设；`doc_common.py` 与 `build_doc_design1.py` 消除寡行大白页（`design1` 第 1 章完整落在第 3 页，`structure` 19 页，`modulus` 9 页）。

#### 3D（最推荐，有原院母图时）：v6 原地拓扑精修引擎（`--cad-mode template_surgical`）
- 引擎与门禁：`scripts/cad_v6/{v6_midship,v6_basic,run_v6}.py` + `reviewers/r3_v6_surgical_gate.py`（`R3V6`，`V6.01–V6.06`）。
- 为什么优于 `v5-R2` 重绘路线？`v5-R2` 依赖区域清空与代码重画外板/甲板室，容易丢掉原院船厂细部（跑道形人孔、折角减重孔、双层甲板室与细箭头）。`v6` 直接在 `cad_plan1`（v4）输出上做原地手术式精修，**零区域清空、零重画外轮廓**，保留 95%+ 原院矢量细节（基本图 PDF 矢量图元 `26,878`），并通过语义定位解析全部 `cad_plan1` 新建实体（标题栏留白、右上 7 行摘要、主要尺度表、备注 4/5 与右侧 4 条说明）：
  - 中横：#50/#51/#26 双底改为 2 跨（`1850+1850`），复用原院真实跑道形人孔与弯趾减重孔；仅留 BL+3100 单道舷侧纵桁；`#26` 底链 `610+6×617 / 1220+1850+1850`、竖链 `700+2400+2030=5130 / 6130`；删重 `385A9`、保留 `#51` 底引线、`380×500` 居中缩小、放大图 Ⅱ/Ⅲ/Ⅳ 规格统一为 `T225×8/140×8` / `T275×8/140×8`。
  - 基本：单一大舱口精确 `7400×29500` + 四角同心 `4×R900` / `4×R1350` 加厚板 `t=18`（`R800=0`）、单条 `细实线` 对角线与随动引线、旁桁材 `±1850`；`Fr46` 严格限定左右舷舱（0 贯舱）；删除首尾单壳误留内舷行、残框 `500/1000`、假 `617` 标注与旧轴线；规范化 `@500` 与 `700×10 @1800`；两图统一 `$INSUNITS=4` 与零 `²` 上标（同步 `§2.2.1.1` 与主机基座 `8.5 mm` 口径）；标题栏留白。
- 入口：
  - `python scripts/run_pipeline.py --stages calc1,calc2,cad,doc,verify --cad-mode template_surgical --template-midship path/to/tpl_midship1.dxf --template-basic path/to/tpl_basic3.dxf --out-dir ./studio_out`
  - `python scripts/cad_v6/run_v6.py --template-midship ... --template-basic ... --spec examples/ndh282_spec.json --out-dir ./v6_out`

### 阶段 4：doc — 三份正式计算书、手写精简版与 PDF 目录回写
- 脚本：build_doc_design1.py / build_doc_structure.py / build_doc_modulus.py + export_pdf_toc.py（Windows Word COM）+ build_handwritten_docs.py（`手写精简版/`，可用 `--no-handwritten` 跳过）。
- 排版规范：高校工科标准样式——Word 原生 OMML 公式（Cambria Math 真分式/根号/积分/求和、右对齐 `(X-Y)` 编号）、无框点线制表位目录（两遍导出回写真实页码，误差 0）、经典三线表（顶底 1.5 pt 黑线、表头下 0.75 pt 黑线、无竖线）、行内真下标与工程短编号；同步产出 7 页 `手写精简版/`（3 份 DOCX/PDF + `00_手写抄写指南.txt`）。
- 核心：动态读取 M1/M2 JSON 与 M3/M4 插图；A4、页眉页脚 PAGE 域。
- M4 嵌图参数化：`scripts/doc/make_m4_crops.py` + `examples/m4_crop_layout.json`（`v6_v4_surgical` / `v5_topology_fixed` / `v4_template_in_place` / `v3_code` 四套纸面裁剪框，可用 `--crop-layout auto|v6_v4_surgical|v5_topology_fixed|v4_template_in_place|v3_code`）；`build_doc_structure.py` 不再硬编码旧版详图坐标；doc 阶段自动先生成 4 张嵌图（midship_nodes_AB / midship_node_C / midship_crop_cargo / basic_full）。
- 红线：正文/表格/图题零内部代号/源码键名泄漏；单位上标规范；--no-word 可跳过 Word COM 仅保留 DOCX 与目录占位。

### 阶段 5：verify — 独立复核门禁
- 单阶段自检：run_pipeline.py 的 verify_calc 聚合关键数值并写入 verify_calc.json。
- 完整门禁：reviewers/verify_all.py 依次运行 r1–r4 门禁并输出聚合 verify_report.json；任一失败退出码非 0。`--cad-mode template_surgical` 时自动以 **R3V6**（`r3_v6_surgical_gate.py`，`V6.01–V6.06`）验证 v6 原地精修与 PDF 矢量丰富度；`--cad-mode template_topology_fixed` 时自动以 **R3V5**（`r3_v5_topology_gate.py`，`V5.01–V5.07`）验证真实拓扑与两图 PDF 零非预期重叠；`template_in_place` 模式下提供 `--plan1-midship-template` 与 `--plan1-basic-template` 时自动追加 **R3P**（`r3_plan1_gate.py`，P1.01–P1.10）。
- 版本控制：任何 `output/` 切换前必须先用 `python scripts/version_ctl.py snapshot <id> --from output --include ...` 登记快照并 `verify`；`switch <id>` 只接受已注册且 SHA-256 校验通过的快照（staging + 逐文件替换 + 自动备份 + 失败回滚），严禁未归档直接覆盖。

## 5. 一键运行

    python scripts/run_pipeline.py \
      --spec examples/ndh282_spec.json \
      --offsets examples/ndh282_offsets_and_bonjean_ref.json \
      --out-dir ./studio_out \
      --stages calc1,calc2,cad,doc,verify \
      --no-autocad --no-word

沙箱端到端复现（不调用 AutoCAD/Word，含第二实船与封面覆盖参数）：

    python scripts/run_pipeline.py \
      --spec examples/ngx16_spec.json \
      --offsets examples/ngx16_offsets_and_bonjean_ref.json \
      --out-dir ./smoke_ngx16 \
      --stages calc1,calc2,cad,doc,verify_calc \
      --cad-mode code --no-autocad --no-word \
      --ship-name "宁高翔 16" --class-name "船海 4 班" \
      --author "姓名" --student-id "20230001" --advisor "指导教师" --date "2026 年 12 月" \
      --load-case "满载到港工况"

> `--load-case` 会注入环境变量 `SHIP_STUDIO_LOAD_CASE`，同步更新 `design1_results.json`、三份正式计算书、手写精简版、Excel `Sheet1!A2:A3` 及 `v6` 基本结构图备注，确保非出港工况零 `"满载出港"` 串词。

## 5A. 三案例验证基准对照（v1.4.0）

| 指标 | 宁东湖 282（A组·基准） | 宁东湖 282（B组·差异化） | 宁高翔 16（62.3 m） |
|---|---|---|---|
| 工况 / 重量分布 | 满载出港 / `default` | 满载到港 / `trapezoid_alt` | 满载出港 / `default` |
| 排水量 `Δ` (t) / 静水 `Tf / Ta` (m) | `2,138.86` / `4.3950 / 4.6378` | `2,118.81` / `4.4556 / 4.5166` | `2,926.27` / `4.5088 / 4.8970` |
| `M_s` (kN·m) / `N_s` (kN) | `-34,227.77 / -3,202.73` | `-34,318.44 / -3,194.12` | `-49,121.99 / -3,661.22` |
| `W0` / `I0` / `Mw_CCS` | `1,804.97 / 2,421.82 / 10,887.74` | `1,804.97 / 2,421.82 / 10,887.74` | `2,692.92 / 4,296.26 / 16,223.92` |
| 双底高 / 强框间距 / 围板高 (m) | `0.70 / 1.80 / 1.00` | `0.75 / 2.40 / 1.10` | `0.75 / 1.80 / 1.00` |
| 护舷材 / `t_sheer` / `t_deck` (mm) | `否 / 11 / 12` | `是 / 16 / 12` | `否 / 13 / 14` |
| 纵骨 `P35 / P34` & 外肋骨 `P40` | `L110×70×7 / L125×80×7 / L125×80×8` | `[16a / [18a / [14b` | `L110×70×7 / L110×70×8 / L140×90×8` |
| `A` / `z_n` / `I` | `4,807.56 / 2.0163 / 18,523.97` | `5,108.10 / 2.0403 / 20,023.28` | `5,532.85 / 2.1158 / 24,153.02` |
| `V_D` / `W_bottom` / `W_deck(V_D)` | `4.0965 / 9,187.33 / 4,521.93` | `4.1706 / 9,814.08 / 4,801.08` | `4.2748 / 11,415.59 / 5,650.06` |
| 航行 `σ` 甲/底 / `τ` / `B01` | `99.77 / 49.11 / 27.22 / 0.9268` | `94.16 / 46.06 / 26.97 / 0.8527` | `115.66 / 57.24 / 30.11 / 0.9706` |
| 构件数 / 制荡舱壁 / 门禁 | `105/105` / `Fr46` / `55/55 PASS` | `103/103` / `无须(Fr26/39/52/65/78)` / `verify_calc 6/6` + `0` 串词 | `109/109` / `Fr40/56/72` / `verify_calc 6/6` + `0` 泄露 |

### Plan 1 模板原地精改（有原院母图 DXF 时推荐）

    python scripts/cad_plan1/run_plan1.py \
      --template-midship path/to/tpl_midship1.dxf \
      --template-basic path/to/tpl_basic3.dxf \
      --config examples/plan1_ndh282_config.json \
      --out-dir ./plan1_out --accore "<accoreconsole.exe>"

    python scripts/run_pipeline.py --stages cad_plan1,doc,verify --cad-mode template_in_place \
      --template-midship path/to/tpl_midship1.dxf --template-basic path/to/tpl_basic3.dxf \
      --out-dir ./studio_out

    python reviewers/r3_plan1_gate.py --out-dir ./plan1_out \
      --template-midship path/to/tpl_midship1.dxf --template-basic path/to/tpl_basic3.dxf

## 5B. 多版本控制与交付红线（`scripts/version_ctl.py`）

    python scripts/version_ctl.py snapshot v4 --from output --include "*.dxf" --include "*.dwg" --include "*.pdf" --include "*.png" --label "v4"
    python scripts/version_ctl.py verify
    python scripts/version_ctl.py status
    python scripts/version_ctl.py switch v4 --dry-run
    python scripts/version_ctl.py switch v4

- 只有通过哈希校验的注册快照才能替换 `output/`；切换前自动备份被覆盖文件，切换后复核目标哈希，异常逐文件回滚。
- 快照应同时覆盖 CAD 6 件、250 DPI PNG、M4 计算书与嵌图，做到 CAD + M4 原子切换。
- 交付红线：严禁未归档直接覆盖 `output/`；严禁把本机路径写进脚本/文档；所有新增必须提供可复跑门禁报告。

## 6. 换船接入指南（适配 2 班 / 3 班 / 4 班及任意内河新船）

1. **选定船型原型**：根据新船骨架型式与货舱数，从 `scripts/cad/archetypes/` 选择最匹配的原型（混合骨架双壳 → 原型 1；75–120 m 全纵骨架多货舱大船如 2 班宁高凤 586 → 原型 2；横骨架单层底 → 原型 3）。
2. **新契约**：按 `schemas/ship_structure_spec.schema.json` 填写主尺度、材料、肋距分区、舱室、结构几何与设计开关（校核脚本由主尺度与载荷参数驱动）。
3. **新型值/邦戎**：替换 `examples/ndh282_offsets_and_bonjean_ref.json`（保持 `offsets / bonjean_pdf_0_to_10 / hydrostatics_T_ref` 结构），`calc_design1` 自动 20 站插值与麦卡尔法平衡积分。
4. **新 DWG 轮廓提取**：将新船总布置/型线 DWG 转为 DXF 后，提取闭合外轮廓写入新的 `cad_source_extract.json` 并经 `--cad-source` 传入；`cad_kernel.py` 自动按船长/型深选择标准图幅比例并裁剪全部内部构件贴死外板。
5. **原院详图与图框回填**：如需替换局部详图，通过 `--cad-details` 指定新的 `cad_template_details_exact.json`；同步更新船名、图号、班级与指导教师即可整套出图出书。
6. **有母图时走 Plan 1**：准备新船母图 `tpl_midship*.dxf` / `tpl_basic*.dxf`，复制 `examples/plan1_ndh282_config.json` 为新船配置（改 `window/transform/sheet/frame/replace/dim/cargo_upgrade/add_texts/audit/review_crops`），在 `examples/m4_crop_layout.json` 增加新布局；用 `run_plan1.py` + `r3_plan1_gate.py` 验证后经 `version_ctl.py` 登记。

## 6B. 同班多组防撞车差异化配置指南（v1.4.0）

当同一班级多组同学基于同一艘母型船（如 `宁东湖 282`）提交各自独立方案时，请复制 `examples/ndh282_variant_spec.json` 并按下列 **6 类合规杠杆** 分组配置（`schemas/ship_structure_spec.schema.json` 已全部收录并校验）：

| # | 差异化维度 | 契约 JSON 字段 / CLI 参数 | 物理与规范效应（CCS 2026） |
|---|---|---|---|
| 1 | 装载工况与消耗品 | `project.load_case` 或 `--load-case`；`loading_departure_A.items` | 支持 `满载出港 / 满载到港 / 空载到港`；改变排水量、`Tf/Ta` 与纵倾；全局同步 DOCX/Excel/DXF 零串词 |
| 2 | 空船纵向重量分布 | `design_switches.weight_dist_mode`：`default` / `trapezoid_alt` | 调整空船梯形基础密度比（`1.20` vs `1.05`）与货舱集中占比，合法改变静水/波浪 `M_s`、`N_s`、`Mw` |
| 3 | 骨架布置与分舱 | `structural_geometry.db_height_design_mm`、`strong_frame_step_frames`（2–5）、`hatch_coaming_height_m`、`t_deck_design_mm`、顶层 `wing_tank_bays_fr` | 双底高/强框间距/围板高联动模数与构件；4 等分舷舱（每跨 `≤0.25L`）自动免设非水密制荡舱壁 |
| 4 | 舷顶列板兼作护舷材 | `structural_geometry.sheerstrake_acts_as_fender`：`true` / `false` | 触发 §2.3.5.3 增厚 `Δt = 0.05·min(L,90) + 2.5` mm（55 m 船 `11→16 mm`），提高 `A/I/W_deck` |
| 5 | 型材优选偏好 | `design_switches.profile_preference`：`default / angle_first / equal_angle_first / channel_first / folded_first` | 从 `profiles_db.py` 选型（新增船用折边板 `FL80×50×6`–`FL200×120×16`），改变纵骨/肋骨/扶强材型号 |
| 6 | 货种密度与钢材牌号 | `design_switches.bulk_stowage_factor_v_m3_t`、`material.K_factor` / `ReH_MPa` | `ν≤0.45` 触发重散货真分支（`800 mm` 双底、`s≤2.1 m`、`1.15·t_bottom`、`5.2s√h+1`、内舷骨材独立加强）；`K` 缩放 `W0`、`√K` 长细比与 `137/157/80/91÷K` 许用应力 |

- **v6 手术 CAD 动态数据绑定**：`scripts/cad_v6/{v6_midship.py, v6_basic.py, run_v6.py}` 在传入 `--spec` 后自动挂载 `structure_components_2026.json` 与 `design2_results.json`，动态刷新双底高、实肋板间距、围板高、护舷材板厚、型材规格、模数摘要、工况名与制荡舱壁标注（如 B 组基本结构图自动输出 `Fr26/39/52/65/78`、`无须制荡舱壁`、`@2400`、`满载到港`；中横输出 `750`、`16（兼护舷材）`、`[16a/[18a`、`T350×8/120×8`、`A=5108.10`）。
- **重散货冒烟实测（`ν=0.42`）**：`105/105 PASS`、`verify_calc 6/6 PASS`、`G05=800 mm`、`G07 s≤2.1 m`、`P08 5.2s√h+1=7.88 mm`、`P30 t=12.0 mm`、`P41→L160×100×10 (same_as_outer=False)`、`P43→T375×8.0+160×8.0 (same_as_outer_strong=False)`。

## 7. 工程红线与禁止事项

- 严禁改写只读真源来“凑合规”；所有门禁必须真跑并保存报告。
- 严禁使用非 GB2312 字符绘制中文工程图（会在大字体 SHX 中显示为问号）。
- 严禁伪造/手填数值；确定性脚本必须能从输入重建全部结果。
- 严禁在脚本/文档中写死本机绝对路径；所有路径经 CLI 参数或包内 examples 相对解析。
- 交付前必须运行 verify_all 或至少 verify_calc，并保留 verify 报告。
- Plan 1 模式必须跑 `plan1_audit`(A01–A08) 与 `r3_plan1_gate.py`(P1.01–P1.10)，并逐张目视 `plan1_review_crops/` 与 `plan1_visual_checklist.json`；PDF 文本抽不到的矢量尺寸字（如 308.5 / R200）必须靠 300 DPI 特写复核。
- 图纸比例必须与真实打印图幅一致（如中横按 A2·1:60 出图则标题栏写 1:60）；所有规格/板厚/模数从审定 JSON 派生，单位用词（`BL+5130 mm` 而非 `BL+5.13 mm`）由审计正则拦截。
