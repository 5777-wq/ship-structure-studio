---
name: ship-structure-studio
description: 内河钢质船舶结构设计与合规制图五阶段可复用工程技能——读取主尺度、型值与规范契约，完成《船舶结构设计1》静水力与总纵外力（邦戎曲线/麦卡尔法）、CCS 2026 结构构件与中横剖面模数/应力/屈曲闭环、基于 Shapely 2D 拓扑内核与 6 份原院模板提纯块库的 A2/A1 三类船型原型 CAD 制图（0.05 mm 拓扑闭环、防穿底四叶斜桨、CB/T 325 10 图层、长仿宋堆叠分式）、三份正式 DOCX/PDF 计算书与目录真实页码回写，并内置 R1–R4 独立复核门禁。
---

# ship-structure-studio — 内河钢质船舶结构设计五阶段 Skill

## 1. 适用范围与设计目标

本 Skill 将“宁东湖 282”（55 m 级内河双底双舷大舱口干散货船，A 级航区满载出港）的完整课程设计/初步设计流水线固化为**契约驱动、确定性、可换船复用**的工程技能：

- **输入**：一份主尺度/载荷/结构开关契约 JSON（见 schemas/ship_structure_spec.schema.json）、一份型值与邦戎真源 JSON；可选原院轮廓图框提取 JSON 与精确节点详图 JSON。
- **输出**：M1 设计 1 结果与 3 张工程图、M2 105 项构件规范计算 + 中横剖面模数/应力/屈曲闭环 + Excel、M3 A2 中横剖面图与 A1 基本结构图（DXF/DWG/矢量 PDF）+ 14 张高清切片、M4 三份 DOCX/PDF 正式计算书（目录页码两遍回写）、R1–R4 门禁报告。
- **定位**：既是本项目“宁东湖 282”的权威可复现资产，也是换船设计时的参数化起点。严禁把成果写成“只读固定数字”；所有结果由脚本从输入契约与真源计算生成。

## 2. 输入与参考真源

| 文件 | 作用 |
|---|---|
| examples/ndh282_spec.json | 主契约 v1.1.0-audited（主尺度、材料、肋位、分舱、载荷、设计开关） |
| examples/ndh282_offsets_and_bonjean_ref.json | 0–10 站实测型值、静水力参考表、邦戎面积参考表 |
| examples/cad_source_extract.json | 实船 1:1 闭合轮廓/舵叶/尾柱/桨/甲板室 + 原院 HH-A1/JH-A2 图框 + 1:3 舷顶列板节点 + 层线型标准 |
| examples/cad_template_details_exact.json | 原院 1:30 节点 Ⅰ–Ⅴ、旁桁材开孔图、A-A 剖面精确矢量 |
| schemas/ship_structure_spec.schema.json | 通用契约 JSON Schema（换船时校验新契约） |

## 3. 目录结构

    ship-structure-studio/
    ├── SKILL.md / README.md / requirements.txt / pyproject.toml
    ├── schemas/ship_structure_spec.schema.json
    ├── examples/  （4 份参考真源副本）
    ├── references/（CCS 2026 vs 2009 差异、CAD/文档排雷手册、全 6 模板 34 零件量化规范）
    ├── scripts/
    │   ├── run_pipeline.py       统一 CLI 总控
    │   ├── calc/                 calc_design1.py / plot_design1.py / profiles_db.py / calc_structure_2026.py / calc_midship_modulus.py
    │   ├── cad/                  cad_kernel.py（Shapely 内核与 0.05 mm 拓扑门禁）/ template_blocks.py（6 模板提纯块库）/ cad_components.py（C01–C34）/ archetypes/（3 套船型原型）/ cad_midship_struct.py / cad_basic_struct.py
    │   └── doc/                  doc_common.py / build_doc_*.py / export_pdf_toc.py
    └── reviewers/                verify_all.py + r1_design1_gate.py … r4_doc_gate.py

## 4. 五阶段 SOP（标准作业程序）

### 阶段 1：calc1 — 静水力、邦戎曲线与总纵外力
- 脚本：scripts/calc/calc_design1.py + plot_design1.py。
- 核心：20 站麦卡尔法（站 0/20 折半）、坦谷波中拱/中垂、甲板含梁拱封顶截断、尾悬体 2.8 m 显式积分、PCHIP 垂向/纵向加密、r=1.25 m 主工况 + r=2.50 m 附录对比。
- 输出：design1_results.json、figs/bonjean_20st.{png,pdf,dxf}、figs/qnm_r125_hog_sag.{png,pdf}、figs/qnm_r250_compare.{png,pdf}。
- 红线：t 与 kN 严格区分；剪力/弯矩首尾归零闭合；术语统一“邦戎曲线”。

### 阶段 2：calc2 — CCS 2026 构件规范计算 + 中横剖面模数闭环
- 脚本：calc_structure_2026.py → structure_components_2026.json；calc_midship_modulus.py → design2_results.json + 结构计算及剖面模数校核_2026.xlsx。
- 核心：105 项构件/限值逐项选型（W0/I0/Mw/Fw 按 2026 公式）；全船中横剖面 A、z_n、I、等效甲板距 VD、W_bottom、W_deck；静水/航行正应力与剪应力许用；9 项板格屈曲。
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

### 阶段 4：doc — 三份正式计算书与 PDF 目录回写
- 脚本：build_doc_design1.py / build_doc_structure.py / build_doc_modulus.py + export_pdf_toc.py（Windows Word COM）。
- 核心：动态读取 M1/M2 JSON 与 M3/M4 插图；A4、页眉页脚 PAGE 域、目录两遍回写真实页码（误差 0）。
- 红线：正文/表格/图题零内部代号/源码键名泄漏；单位上标规范；--no-word 可跳过 Word COM 仅保留 DOCX 与目录占位。

### 阶段 5：verify — 独立复核门禁
- 单阶段自检：run_pipeline.py 的 verify_calc 聚合关键数值并写入 verify_calc.json。
- 完整门禁：reviewers/verify_all.py 依次运行 r1–r4 门禁并输出聚合 verify_report.json；任一失败退出码非 0。

## 5. 一键运行

    python scripts/run_pipeline.py \
      --spec examples/ndh282_spec.json \
      --offsets examples/ndh282_offsets_and_bonjean_ref.json \
      --out-dir ./studio_out \
      --stages calc1,calc2,cad,doc,verify \
      --no-autocad --no-word

沙箱端到端复现（不调用 AutoCAD/Word）：

    python scripts/run_pipeline.py \
      --spec examples/ndh282_spec.json \
      --offsets examples/ndh282_offsets_and_bonjean_ref.json \
      --out-dir ./smoke_out \
      --stages calc1,calc2,cad,verify_calc \
      --no-autocad

## 6. 换船接入指南（适配 2 班 / 3 班 / 4 班及任意内河新船）

1. **选定船型原型**：根据新船骨架型式与货舱数，从 `scripts/cad/archetypes/` 选择最匹配的原型（混合骨架双壳 → 原型 1；75–120 m 全纵骨架多货舱大船如 2 班宁高凤 586 → 原型 2；横骨架单层底 → 原型 3）。
2. **新契约**：按 `schemas/ship_structure_spec.schema.json` 填写主尺度、材料、肋距分区、舱室、结构几何与设计开关（校核脚本由主尺度与载荷参数驱动）。
3. **新型值/邦戎**：替换 `examples/ndh282_offsets_and_bonjean_ref.json`（保持 `offsets / bonjean_pdf_0_to_10 / hydrostatics_T_ref` 结构），`calc_design1` 自动 20 站插值与麦卡尔法平衡积分。
4. **新 DWG 轮廓提取**：将新船总布置/型线 DWG 转为 DXF 后，提取闭合外轮廓写入新的 `cad_source_extract.json` 并经 `--cad-source` 传入；`cad_kernel.py` 自动按船长/型深选择标准图幅比例并裁剪全部内部构件贴死外板。
5. **原院详图与图框回填**：如需替换局部详图，通过 `--cad-details` 指定新的 `cad_template_details_exact.json`；同步更新船名、图号、班级与指导教师即可整套出图出书。

## 7. 工程红线与禁止事项

- 严禁改写只读真源来“凑合规”；所有门禁必须真跑并保存报告。
- 严禁使用非 GB2312 字符绘制中文工程图（会在大字体 SHX 中显示为问号）。
- 严禁伪造/手填数值；确定性脚本必须能从输入重建全部结果。
- 严禁在脚本/文档中写死本机绝对路径；所有路径经 CLI 参数或包内 examples 相对解析。
- 交付前必须运行 verify_all 或至少 verify_calc，并保留 verify 报告。
