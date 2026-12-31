<h1 align="center">Ship Structure Studio</h1>
<h3 align="center">《船舶结构设计》课程设计 · 结构强度与规范制图自动化 Skill</h3>

<p align="center">
  <b>适用课程：船舶结构设计课程设计（《船舶结构设计 1》总纵弯曲外力 + 《船舶结构设计 2》船体结构规范设计与总纵强度校核）</b><br/>
  主尺度/型值契约 → 20 站邦戎曲线与麦卡尔总纵外力 → CCS 2026（含护舷材/重散货/材料系数真分支与多组防撞车开关；三案例验证：宁东湖 282 A组 105 项 / B组差异化 103 项 / 宁高翔 16 109 项 + 舯剖面模数/应力/屈曲 + 活公式 Excel）→ A2 中横剖面图 / A1 基本结构图（`v6` 动态 JSON 数据绑定）→ 三份 DOCX/PDF 正式计算书 + 手写精简版 → R1–R4 + R3V6 复合验收（55 项全绿）+ GitHub Actions 三案例离线 CI
</p>

<p align="center">
  <b>Version: v1.5.0</b>（2026-12-31 V12.1 终审回灌：横放 A4 大图插页与全节页眉页脚、通用 A1 1 号坐标纸邦戎曲线生成器 `build_bonjean_scheme_b.py`、附录 A `表A-2/A-3`、屈曲 `0.8σu` 与 §2.2.1.3(1)/§8.2.3.3 严谨表述、公式 `6a/6b` 防裁切、Excel 参数标签可读化及 `v12_1_cad_and_doc_audit_playbook.md` 排雷手册；继承 v1.4.1 规则与 v1.4.0 多组防撞车开关及三案例离线 CI）
</p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-PolyForm_Noncommercial_1.0.0-blue.svg" alt="License: PolyForm Noncommercial 1.0.0"/></a>
</p>

---

## 适用课程与系列区分

本技能专用于 **《船舶结构设计》课程设计（船体结构规范设计、总纵弯曲外力与结构图方向）**，与姊妹仓库 **《船舶设计原理》课程设计（[`ship-design-studio`](https://github.com/5777-wq/ship-design-studio)）** 相互独立、定位互补：

| 课程 / 技能定位 | 仓库 | 核心覆盖内容 |
|---|---|---|
| **《船舶结构设计》课程设计（本仓库）** | **`ship-structure-studio`** | 《船舶结构设计 1》（邦戎曲线、静水/坦谷波麦卡尔法总纵载荷·剪力·弯矩）+ 《船舶结构设计 2》（**CCS《钢质内河船舶建造规范》（2026）** 105 项构件计算、全船中横剖面模数 `W0/I0/VD`/正应力/剪应力/屈曲校核、**A2 中横剖面图 & A1 基本结构图**、三份正式计算书） |
| 《船舶设计原理》课程设计（姊妹仓库） | `ship-design-studio` | 船舶总体/初步设计：主尺度要素闭合、2×2 Lackenby 型线改造、静水力与初稳性、总体版型线图/总布置图/典型横剖面图、总体设计报告 |

> **选型提示**：任务书给的是已定型船（型线图、总布置图、静水力/稳性资料），要求算总纵弯曲外力、按规范算船体构件尺寸、校核总纵强度并画中横剖面图与基本结构图，请用**本仓库**；如果任务书是从零定主尺度、画型线图与总布置图，请用姊妹仓库 `ship-design-studio`。

---

## 一句话安装（发给支持本地技能的桌面 Agent）

```text
帮我安装这个技能：https://github.com/5777-wq/ship-structure-studio
```

---

## 三案例实测基准对照（v1.4.0 · A 级航区）

> 以下全部数值均由本仓库 `examples/` 真源通过 `scripts/run_pipeline.py` 确定性复现，无硬编码假数。其中 `宁东湖 282（B组）` 经全产物扫描 **`0`** 命中 `"满载出港"`；`宁高翔 16` 经跨船泄露扫描 **`0`** 命中 `"宁东湖" / "NDH282"` 及邦戎错别字。

| 指标 | 宁东湖 282（A组·基准） | 宁东湖 282（B组·差异化） | 宁高翔 16（船海 4 班） |
|---|---|---|---|
| 工况 / 纵向重量分布 | 满载出港 / `default` | **满载到港 / `trapezoid_alt`** | 满载出港 / `default` |
| 主尺度 `LPP × B × D × d` (m) | `55.00 × 9.84 × 5.13 × 4.51` | `55.00 × 9.84 × 5.13 × 4.51` | `62.30 × 11.68 × 5.41 × 4.72` |
| 排水量 `Δ` (t) | `2,138.86` | **`2,118.81`** | `2,926.27` |
| 0–10 站邦戎最大相对误差 | `1.63e-14%` | `1.63e-14%` | `1.16e-14%` |
| 静水浮态 `Tf / Ta` (m) | `4.3950 / 4.6378` | **`4.4556 / 4.5166`** | `4.5088 / 4.8970` |
| 静水极值 `M_s` (kN·m) / `N_s` (kN) | `-34,227.77 / -3,202.73` | **`-34,318.44 / -3,194.12`** | `-49,121.99 / -3,661.22` |
| 静水首端闭合误差 `N / M` | `0.00000% / 0.00065%` | `0.00000% / 0.01451%` | `0.00000% / 0.01160%` |
| `r=1.25 m` 波浪幅值 中拱 / 中垂 (kN·m) | `14,656.4 / 18,189.0` | **`14,941.6 / 18,238.8`** | `23,522.2 / 27,311.2` |
| CCS 2026 `W0` (cm²·m) / `I0` (cm²·m²) | `1,804.97 / 2,421.82` | `1,804.97 / 2,421.82` | `2,692.92 / 4,296.26` |
| CCS 2026 `Mw` (kN·m) / `Fw` 中段·包络 (kN) | `10,887.74 / 560.82 · 801.17` | `10,887.74 / 560.82 · 801.17` | `16,223.92 / 726.65 · 1,038.07` |
| 双底高 / 强框间距 / 围板高 (m) | `0.70 / 1.80 / 1.00` | **`0.75 / 2.40 / 1.10`** | `0.75 / 1.80 / 1.00` |
| 舷顶兼作护舷材 / `t_sheer` / `t_deck` (mm) | `否 / 11.0 / 12.0` | **`是 (§2.3.5.3) / 16.0 / 12.0`** | `否 / 13.0 / 14.0` |
| 型材偏好 & 船底纵骨 / 内底纵骨 / 外普通肋骨 | `default`：`L110×70×7 / L125×80×7 / L125×80×8` | **`channel_first`：`[16a / [18a / [14b`** | `default`：`L110×70×7 / L110×70×8 / L140×90×8` |
| 强肋骨规格 `P42` | `T275×8.0+140×8.0` | **`T350×8.0+120×8.0`** | `T300×8.0+140×8.0` |
| 全船舯剖面 `A` (cm²) / `z_n` (m) / `I` (cm²·m²) | `4,807.56 / 2.0163 / 18,523.97` | **`5,108.10 / 2.0403 / 20,023.28`** | `5,532.85 / 2.1158 / 24,153.02` |
| 等效甲板距 `V_D` (m) | `4.0965` | **`4.1706`** | `4.2748` |
| `W_bottom / W_deck(V_D)` (cm²·m) | `9,187.33 / 4,521.93` | **`9,814.08 / 4,801.08`** | `11,415.59 / 5,650.06` |
| 航行正应力 甲板 / 船底 (MPa, `[σ]=157`) | `99.77 / 49.11` | **`94.16 / 46.06`** | `115.66 / 57.24` |
| 航行剪应力 `τ_max` (MPa, `[τ]=91`) | `27.22` | **`26.97`** | `30.11` |
| 强力甲板屈曲比值 `B01` | `0.9268` | **`0.8527`** | `0.9706` |
| 构件校核 / 舷舱横壁 & 制荡舱壁 | `105/105 PASS`（`Fr46`） | **`103/103 PASS`（`Fr26/39/52/65/78`，无须制荡）** | `109/109 PASS`（`Fr40/56/72`） |
| 验收结论 | `R1–R4 + R3V6` **`55/55 PASS`** | `verify_calc` **`6/6 PASS`** + `"满载出港"` 泄露 `0` | `verify_calc` **`6/6 PASS`** + 跨船泄露 `0` |

### 同班多组防撞车差异化能力（v1.4.0 新增）

同一母型船、同班多组使用时，可通过契约 JSON（详见 `SKILL.md §6B`）与 `--load-case` 自由组合 **6 类合规工程开关**，所有数值与 `v6` CAD 标注均自动联动重算：

1. **装载工况与消耗品**（`project.load_case` / `--load-case`）：支持 `满载出港 / 满载到港 / 空载到港`，正文/表格/Excel/DXF 全局联动零串词；
2. **空船纵向重量分布模式**（`design_switches.weight_dist_mode`）：`default` vs `trapezoid_alt`（改变静水与波浪弯矩/剪力极值）；
3. **结构布置参数**：双底高 `db_height_design_mm`、强框步距 `strong_frame_step_frames`（`3/4` 等）、舱口围板高 `hatch_coaming_height_m`、舷舱横壁分跨 `wing_tank_bays_fr`（4 等分 ≤0.25L 时自动免设制荡舱壁）；
4. **舷顶列板兼作护舷材**（`sheerstrake_acts_as_fender`）：真触发 CCS 2026 §2.3.5.3（`Δt = 0.05·min(L,90) + 2.5` mm，55 m 船由 `11` 升至 `16 mm`）；
5. **型材偏好库**（`profile_preference`）：`default / angle_first / equal_angle_first / channel_first / folded_first`（内置船用折边板型材 `FL80×50×6`–`FL200×120×16`）；
6. **重散货与高强钢真分支**：`bulk_stowage_factor_v_m3_t <= 0.45` 时触发 `800 mm` 双底、`s≤2.1 m`、`1.15·t_bottom`、`5.2s√h+1` 与内舷骨材独立加强（`ν=0.42` 冒烟验证：`105/105 PASS`、`P30 t=12.0 mm`、`P41→L160×100×10`、`P43→T375×8.0+160×8.0`）；`material.K_factor` 全链路缩放 `W0`、`75/100/120/175√K` 及许用应力 `137/157/80/91 ÷ K`。

同时，`scripts/cad_v6/` 现支持 **动态 JSON 数据绑定**：只要同母型变体传入 `--spec`（自动挂载 `structure_components_2026.json` 与 `design2_results.json`），中横与基本结构图 DXF 会自动同步双底高、实肋板间距、围板高、护舷材板厚、型材规格、剖面模数摘要、工况名称与制荡舱壁有无（基准 NDH282 `R3V6 6/6 PASS` 完全保持）。

## 实跑基准预览（宁东湖 282 · 55 m 级内河双底双舷散货船 · A 级航区满载出港）

> 以下全部曲线、数据表、CAD 图纸与三份正式计算书均由本 Skill 从 `examples/` 确定性一键复现，经 `reviewers/verify_all.py`（`R1` 13 项 + `R2` 29 项 + `R3` 13 项 + `R4` 7 项 = **62/62 PASS**）验证通过。

### 1. 《船舶结构设计 1》邦戎曲线与麦卡尔法载荷/剪力/弯矩曲线

- 20 站加密邦戎曲线（0–10 站对比图纸最大误差 `< 1e-13%`）+ 2.80 m 尾悬体显式积分 + 坦谷波（主工况 `r=1.25 m` / 附录对比 `r=2.50 m`）
- 静水极值：`M_s = -34,227.8 kN·m`（中垂）、`N_s = -3,202.7 kN`；波浪附加弯矩（`r=1.25 m`）：中拱 `+14,656.4` / 中垂 `-18,189.0 kN·m`

![20 站邦戎曲线](./docs/demo/bonjean_20st.png)
![载荷剪力弯矩曲线](./docs/demo/qnm_r125_hog_sag.png)

### 2. 《船舶结构设计 2》CCS 2026 规范构件与总纵强度闭环

- **105/105 构件 PASS**（报告正文 G03 按“单舱满足/总长实船约束”的 104/105 口径；JSON/CI 的 pass_count 保持 105），活公式 Excel 5 表（225 公式）零错误；
- 规范最小要求：`W0 = 1,804.97 cm²·m`，`I0 = 2,421.82 cm²·m²`，`Mw_CCS = 10,887.74 kN·m`；
- 实船全船舯剖面：`A = 4,807.56 cm²`，`z_n = 2.016 m`，`I = 18,523.97 cm²·m²`，等效甲板距 `V_D = 4.096 m`，`W_bottom = 9,187.33 cm²·m`，`W_deck(V_D) = 4,521.93 cm²·m`；
- 静水/航行正应力与剪应力、9 项板格屈曲全部闭合通过。

### 3. V3 三层拓扑驱动 CAD 引擎（Shapely 内核 + 6 模板提纯块库 + 3 套语义原型）

新版 CAD 引擎（`scripts/cad/`）采用 **三层架构** 彻底解决传统 `ezdxf` 盲画坐标导致的断线、飞线与穿船底问题：

1. **Shapely 2D CAD 几何与 0.05 mm 拓扑内核**（`scripts/cad/cad_kernel.py`）：提供类 AutoCAD 的 `TRIM / CLIP / OFFSET / FILLET / 布尔挖孔 (boolean_plate)` 与 `0.05 mm` 级图论断线/穿底硬门禁，严格遵循 **CB/T 325 10 图层**（粗 `0.30` / 细 `0.13` / 标注 `0.09` / 中心 `0.05`）与 **`SIMFANG.TTF` 长仿宋 (`width=0.67`)** 原生 `MTEXT` 堆叠分式。
2. **6 份原院模板提纯洁净矢量块库**（`scripts/cad/template_blocks.py` + `scripts/cad/cad_components.py`）：解剖南京海辉与南京泛洋共 6 份模板（22,932 实体 + 11 类原生块），封装 `C01–C34` / `B01–B10` 洁净块（含防穿底四叶斜桨总成、圆角平衡舵与同心圆弧底踵、`lianxi` 连续/间断箭头、板缝 `入` 符号、带 `R20` 孔折边肘板、布尔闭环 `CN-3` 纵骨切口、双向 `±45°` 剖面线 `1:3` 舷顶焊接详图、`1:20` 角隅板削斜焊缝等）。
3. **3 套整图级跨船型语义原型脚本**（`scripts/cad/archetypes/`）：
   - `archetype_1_hybrid.py` — **纵底横舷混合骨架双壳船**（默认驱动宁东湖 282 A2 `1:50` + A1 `1:80`，适配 50–65 m 级双壳散货船）；
   - `archetype_2_longitudinal.py` — **全纵骨架多货舱大船**（适配 75–120 m 级三货舱球鼻艏大船，含 `FR47 1000×550` 通行孔、`Φ420`/`R200` 孔、`CN-3`、嵌图 `1:20` 焊缝与右侧 3 层上建甲板平面含驾驶室翼桥）；
   - `archetype_3_transverse.py` — **横骨架单层底单货舱船**（含中/旁内龙骨、翼舱水平撑材、舭部 X 肘板、单桨桨窗与底踵）。

![中横剖面图 A2 1:50 (V3)](./docs/demo/midship_full.png)
![基本结构图 A1 1:80 (V3)](./docs/demo/basic_full.png)
![尾部四叶斜桨+圆角平衡舵+底踵+甲板室 340 DPI 特写](./docs/demo/basic_stern_prop_zoom.png)
![原型 2 全纵骨架大船典型横剖面图](./docs/demo/arch2_midship_full.png)
![原型 2 全纵骨架大船基本结构图](./docs/demo/arch2_basic_full.png)
![原型 3 横骨架单层底横剖面图](./docs/demo/arch3_midship_full.png)

### 4. 四模式 CAD：v6 原地拓扑精修（推荐）、v5-R2、v4 与 V3.2

> **当前推荐路线（有原院母图时）**：使用 **`scripts/cad_v6/`（`--cad-mode template_surgical`）+ `reviewers/r3_v6_surgical_gate.py`（`R3V6`）**。`v6` 直接在 `cad_plan1`（v4）输出上做原地手术式精修，**零区域清空、零重画外轮廓**，保留 95%+ 原院跑道形人孔、弯趾减重孔、双层甲板室、细箭头与原生 `DIMENSION` 样式（基本图 PDF 矢量图元 `27,030`），并通过语义定位解析全部 `cad_plan1` 新建实体；**v1.2.1（V7 精修同步）** 已将货舱口精确修正为 `29500×7400`（四角同心 `4×R900 / 4×R1350`、`R800=0`、单条 `细实线` 对角线及随动引线）、统一 `$INSUNITS=4` 并消除全图上标 `²`，同步修正 `§2.2.1.1` 与主机基座 `8.5 mm` 口径；同时保留 `v5-R2`（`template_topology_fixed`）、`v4`（`template_in_place`）与 `V3.2` 纯代码 Shapely 三原型（`code`，默认兜底）。

![中横剖面图（v6 原地精修）](./docs/demo/v6_midship_full.png)
![基本结构图（v6 原地精修）](./docs/demo/v6_basic_full.png)
![v6 六处关键精修 300 DPI 特写](./docs/demo/v6_zooms_verify.png)

#### 历史备选：v5-R2 真实拓扑重修

> **重要经验**：仅有原院母图且只靠“几何保留率 ≥95%”门禁（v4）并不能拦住跨船拓扑硬伤（例如把母图 94.6 m 大船的 4 跨双底、3 道水平桁、双舱口、首尾内舷行、旧 `0.85 m` 甲板室或 `±4150` 舱底内舷直接留下来）。`scripts/cad_v5/`（`--cad-mode template_topology_fixed`）+ `reviewers/r3_v5_topology_gate.py`（`R3V5`）作为历史备选保留，新项目有原院母图时优先使用上述 `v6`。

![中横剖面图（v5-R2 拓扑重修）](./docs/demo/v5_midship_full.png)
![基本结构图（v5-R2 拓扑重修）](./docs/demo/v5_basic_full.png)
![v5-R2 六处关键拓扑重修特写](./docs/demo/v5_topology_zooms.png)

- **`v5-R2` 关键修正**：
  - **中横**：#51 组合肋板（0 人孔、单三角形肘板）、#50 实肋板（2 椭圆人孔 + `Φ108×4`/`Φ60×4`）、#26 水密无孔实肋板（竖向 `-10×100`）；仅保留 BL+3100 1 道舷侧纵桁；修正放大图 Ⅰ–Ⅴ 的 `T225×8/140×8`、`T275×8/140×8` 与真 `t=10` 肘板；`#26` 竖链 `700+2400+2030=5130` / `6216.9` 与底链 `6×617 / 2×1850 / 1220`。
  - **基本**：单一大舱口 `7400×29500 R900` + 四角 `t=18` 加厚板；舱底内舷精确 `±3700`、旁桁材 `±1850`；删 `±2800` 旧轴线、残框 `500/1000` 与假 `617` 尺寸；`Fr46` 仅限舷舱（0 贯舱）；LOA `58800`、22 肋位 `@500`、纵剖双底 `700` / 甲板 `5130` / 围板 `6216.9`、两层甲板室（`41740/44190`）与双桨虚线投影。
- **Excel 与文档 P1 修复及学术排版升级**：`calc_midship_modulus.py` 补齐 `B08/B09` 剪切屈曲应力、清除内部路径并经 Excel COM 持久化全部 130 个公式缓存值；三份计算书采用 Word 原生 OMML 公式（Cambria Math 真分式/根号/积分/求和、右对齐 `(X-Y)` 编号）、无框点线制表位目录、经典三线表、真下标与工程短编号，消除寡行大白页（`design1` 10 页、`structure` 19 页、`modulus` 9 页）、补全 `表5-3`/`表A-1` `Tf`/`Ta`、同步 `v5-R2` 嵌图；新增 `build_handwritten_docs.py` 自动生成 7 页 `手写精简版/`（3 份 DOCX/PDF + `00_手写抄写指南.txt`，可通过 `--no-handwritten` 跳过）。

#### 历史参考：Plan 1 原院模板原地无损精改（v4）

![中横剖面图（Plan 1 v4）](./docs/demo/plan1_midship_full.png)
![基本结构图（Plan 1 v4）](./docs/demo/plan1_basic_full.png)
![中横：原院母图 vs 成品](./docs/demo/plan1_midship_tpl_vs_ours.png)
![基本：原院母图 vs 成品](./docs/demo/plan1_basic_tpl_vs_ours.png)
![6 处 300 DPI 特写复核](./docs/demo/plan1_zooms_verify.png)

- **中横**（JH-A2，NDH282-110-04）：母图为 A1·1:50，无法物理装入 A2 内框；按用户确认/复验按 **A2·1:60** 出图（统一等比适配 0.885，标题栏比例 1:60）；#26 竖向链 `700+1200+1200+1000+1030=5130`（+1000=6130）、底部链重排为 `610 / 1220+1850+1850=4920`、A-A `308.5`、右上 6 行模数摘要放大 1.8 mm、压线文字微移与下划线尾段裁齐；旧槽钢图标与旧 `*D` 块已清。
- **基本**（HH-A1，NDH282-110-03，1:80 零缩放）：7 个规范舱室名（补“货舱”删“锚链舱”）；货舱口 7400×29500 R900；三段规格表 CCS 2026 全替换；舱底货舱纵底混骨局部改造（16 道 @1800 粗单点实肋板 + 5 道水密 + 4+4 根 @617 细双点纵骨；机舱 2 条 `中心线` y=±2450）；主要尺度标题上移、中心短线缩短、删除底部微缩标尺、`双桨双舵 y=±2450` 移到舱外留白并引线指向；单位 `BL+5130 mm` 由正则锁定。
- **门禁**：`reviewers/r3_plan1_gate.py`（P1.01–P1.10）提供 R3P 反刷分门禁：几何保留率 ≥95%、旧船/AI/乱码黑名单、文字互压/压框/越界、CCS key tokens、单位笔误正则、DIMENSION 块文字碰撞、标题比例/禁写、10 张 ≥240 DPI 特写 + 人工目检清单；`verify_all.py --plan1-midship-template ... --plan1-basic-template ...` 自动追加 R3P。
- **版本控制**：`scripts/version_ctl.py`（snapshot / verify / status / switch）：任何 `output/` 切换必须先有注册快照并 SHA-256 校验，staging + 逐文件替换 + 失败自动回滚。
- **避坑必读**：[Plan 1 原地精改实操手册](./references/plan1_template_in_place_playbook.md)、[AutoCAD 2026 无头出图防坑规范](./references/autocad2026_headless_playbook.md)、[示例说明与三种捷径避坑](./docs/demo/PLAN1_DEMO_NOTES.md)。

### 5. 三份正式计算书与独立复核门禁


| 门禁 | 校验范围 | 实测结果 |
|---|---|---|
| **`R1`** | 邦戎 0–10 站对照、静水/波浪平衡与剪力弯矩闭合、术语“邦戎曲线” | `13 / 13 PASS` |
| **`R2`** | CCS 2026 105 项构件、舯剖面模数/`V_D`/应力/9 项屈曲、活公式 Excel 零错 | `29 / 29 PASS` |
| **`R3`** | A2/A1 图幅、零 `DIMENSION`、严格 GB2312、1.5 mm 拓扑 0 悬空、首尾 100% 满铺、14 张切片 | `13 / 13 PASS` |
| **`R3V6`（推荐）** | `v6` 原地拓扑精修：2 跨双底、`#26` 竖/底链、`385A9` 去重、`380×500` 居中、单一大舱口、`Fr46` 0 贯舱、单壳去内舷、PDF 图幅与矢量丰富度 | `6 / 6 PASS` |
| **`R3V5`（备选）** | `v5-R2` 真实拓扑重修：#51/#50/#26 三种双底拓扑、单一大舱口、`±3700/±1850`、`Fr46` 0 贯舱、两层甲板室、黑名单 0、两图 PDF 0 非预期重叠 | `7 / 7 PASS` |
| **`R4`** | 三份 DOCX/PDF 正式计算书、58/58 目录页码 0 误差、0 寡行大白页、0 代码味泄漏 | `7 / 7 PASS` |
| **`R3P`（可选）** | Plan 1 模板原地精改：几何保留率≥95%、旧船/AI/乱码、压字/压框/越界、单位正则、DIMENSION 碰撞、CCS 关键规格与模数、标题比例、10 张特写+人工目检清单 | `10 / 10 PASS`（v4） |

---

## 环境安装与一键运行

要求 Python 3.10+（已用 Python 3.13 验证）：

```bash
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

- **AutoCAD（可选）**：用于真实 `DWG 2018` + `monochrome.ctb` 矢量 PDF 导出，将 `accoreconsole` 加入 `PATH` 或设置环境变量 `ACCORE_CONSOLE`；无 AutoCAD 时加 `--no-autocad` 仅导出 DXF。
- **Microsoft Word（可选）**：Windows 安装 Word + `pywin32` 用于两遍目录真值页码回写并导出 PDF；无 Word 时加 `--no-word`。

### 快速离线沙箱复现（无需 AutoCAD / Word）

```bash
# 宁东湖 282（船海 1 班，L=55.0 m）
python scripts/run_pipeline.py \
  --spec examples/ndh282_spec.json \
  --offsets examples/ndh282_offsets_and_bonjean_ref.json \
  --out-dir ./smoke_ndh282 \
  --stages calc1,calc2,cad,doc,verify_calc \
  --cad-mode code --no-autocad --no-word

# 宁高翔 16（船海 4 班，L=62.3 m）+ 封面信息 CLI 覆盖
python scripts/run_pipeline.py \
  --spec examples/ngx16_spec.json \
  --offsets examples/ngx16_offsets_and_bonjean_ref.json \
  --out-dir ./smoke_ngx16 \
  --stages calc1,calc2,cad,doc,verify_calc \
  --cad-mode code --no-autocad --no-word \
  --ship-name "宁高翔 16" \
  --class-name "船海 4 班" \
  --author "姓名" \
  --student-id "20230001" \
  --advisor "指导教师" \
  --date "2026 年 12 月"
```

### 封面与船名 CLI 覆盖参数（v1.3.0）

| 参数 | 环境变量 | 作用 |
|---|---|---|
| `--ship-name` | `SHIP_STUDIO_SHIP_NAME` | 覆盖契约中的船名（同步影响文件名、图框、DOCX 封面与页眉） |
| `--class-name` | `SHIP_STUDIO_CLASS_NAME` | 覆盖班级名称 |
| `--author` | `SHIP_STUDIO_AUTHOR` | 正式与手写版计算书封面姓名 |
| `--student-id` | `SHIP_STUDIO_STUDENT_ID` | 正式与手写版计算书学号 |
| `--advisor` | `SHIP_STUDIO_ADVISOR` | 正式计算书封面指导教师及图框审核栏 |
| `--date` | `SHIP_STUDIO_DATE` | 封面编制日期（默认 `"2026 年 12 月"`） |

### GitHub Actions 离线 CI（`.github/workflows/ci.yml`）

仓库内置双船离线回归工作流，在 `ubuntu-latest` / Python `3.11` 与 `3.13` 矩阵上自动执行：
1. `宁东湖 282`（`L=55.0 m`）五阶段离线复现，断言 `verify_calc.passed == True` 且 `105/105` 构件全通过；
2. `宁高翔 16`（`L=62.3 m`）五阶段离线复现（带自定义封面参数），断言 `verify_calc.passed == True`、两张 V3 DXF（>500 实体）与 6 份 DOCX 均存在、且全部 `.json/.docx/.xlsx/.dxf/.txt` 零 `"宁东湖" / "NDH282"` 跨船泄露及零邦戎错别字；
3. 仓库洁净度扫描（零追踪 `.dxf/.dwg`、零本机路径硬编码、零邦戎术语错别字）。

### v6 原地拓扑精修模式（有原院母图 DXF 时最推荐）

```bash
python scripts/run_pipeline.py \
  --spec examples/ndh282_spec.json \
  --offsets examples/ndh282_offsets_and_bonjean_ref.json \
  --out-dir ./studio_v6_out \
  --stages calc1,calc2,cad,doc,verify \
  --cad-mode template_surgical \
  --template-midship path/to/tpl_midship1.dxf \
  --template-basic path/to/tpl_basic3.dxf
```

### v5-R2 真实拓扑重修模式（备选）

```bash
python scripts/run_pipeline.py \
  --spec examples/ndh282_spec.json \
  --offsets examples/ndh282_offsets_and_bonjean_ref.json \
  --out-dir ./studio_v5_out \
  --stages calc1,calc2,cad,doc,verify \
  --cad-mode template_topology_fixed \
  --template-midship path/to/tpl_midship1.dxf \
  --template-basic path/to/tpl_basic3.dxf
```

### Plan 1 模板原地精改（v4 历史模式，需自备原院母图 DXF）

```bash
# 单独运行 Plan 1 引擎（构建两张图 → AutoCAD 导出 DWG/PDF → 250 DPI PNG → A01–A08 审计）
python scripts/cad_plan1/run_plan1.py \
  --template-midship path/to/tpl_midship1.dxf \
  --template-basic path/to/tpl_basic3.dxf \
  --config examples/plan1_ndh282_config.json \
  --out-dir ./plan1_out --accore "<accoreconsole.exe>"

# 流水线模板模式（自动生成 M4 嵌图/文档 + R3P 门禁）
python scripts/run_pipeline.py --stages cad_plan1,doc,verify --cad-mode template_in_place \
  --template-midship path/to/tpl_midship1.dxf --template-basic path/to/tpl_basic3.dxf \
  --out-dir ./studio_out
```

### 全流程运行（计算 + CAD + 文档 + R1–R4 复合门禁）

```bash
python scripts/run_pipeline.py \
  --spec examples/ndh282_spec.json \
  --offsets examples/ndh282_offsets_and_bonjean_ref.json \
  --out-dir ./studio_out \
  --stages calc1,calc2,cad,doc,verify
```

---

## 换船接入清单

1. **新船契约**：参照 `schemas/ship_structure_spec.schema.json` 修改主尺度、肋距分区、分舱、重量重心与结构开关；
2. **新型值与邦戎真源**：替换 `examples/ndh282_offsets_and_bonjean_ref.json`；若航区或规范版本变化，须复核波高与 `Cb` 截断规则；
3. **实船 CAD 外轮廓与图框**：从新船总布置/型线 DWG 提取闭合矢量写入新的 `cad_source_extract.json` 并通过 `--cad-source` 指定；
4. **原院详图模板**：如需替换节点样图，通过 `--cad-details` 指定新的 `cad_template_details_exact.json`；
5. **固化文案替换**：船名、班级、姓名、学号、指导教师与日期现已支持 CLI 一键覆盖（`--ship-name` / `--class-name` / `--author` / `--student-id` / `--advisor` / `--date`）；多跨舷舱超过 `0.25×L_hold` 时 `calc_bulkheads()` 自动循环折半插入多道制荡舱壁（例如 `宁高翔 16` 的 `Fr40/56/72`）；若强力甲板屈曲 `B01` 需加厚，可在契约 `structural_geometry.t_deck_design_mm` 中指定设计板厚。
6. **Plan 1 模板模式**：复制 `examples/plan1_ndh282_config.json` 与 `examples/m4_crop_layout.json` 为新船配置（改主窗口、变换、映射、尺寸、新增文本、审计 key_tokens 与裁剪框）；经 `r3_plan1_gate.py` 与 `version_ctl.py` 验收归档。

---

## 许可证（License）

本仓库采用 **`PolyForm Noncommercial License 1.0.0`**（<https://polyformproject.org/licenses/noncommercial/1.0.0>，与姊妹仓库 [`ship-design-studio`](https://github.com/5777-wq/ship-design-studio) 保持一致）：

- 欢迎**个人学习、高校教学、非营利机构及学术研究**免费使用、修改与分发（须保留版权声明与本协议）；
- **未经作者另行授权，禁止用于任何商业用途**。

完整条款请见 [LICENSE](./LICENSE)。
