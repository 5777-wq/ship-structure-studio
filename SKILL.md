---
name: ship-structure-studio
description: 内河钢质船舶结构设计与合规制图五阶段可复用工程技能——读取主尺度、型值与规范契约，完成《船舶结构设计1》静水力与总纵外力（邦戎曲线/麦卡尔法）、CCS 2026 结构构件与中横剖面模数/应力/屈曲闭环、A2/A1 原院风格 CAD（精确节点详图、严格 GB2312、1.5 mm 拓扑闭合、14 张高清切片）、三份正式 DOCX/PDF 计算书与目录真实页码回写，并内置 R1–R4 独立复核门禁。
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
    ├── references/（CCS 2026 vs 2009 差异、CAD/文档排雷手册）
    ├── scripts/
    │   ├── run_pipeline.py       统一 CLI 总控
    │   ├── calc/                 calc_design1.py / plot_design1.py / profiles_db.py / calc_structure_2026.py / calc_midship_modulus.py
    │   ├── cad/                  cad_common.py / cad_midship_struct.py / cad_basic_struct.py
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

### 阶段 3：cad — M3-V2 原院模板源码级 CAD 成图
- 脚本：cad_midship_struct.py（A2 594×420，1:50）、cad_basic_struct.py（A1 841×594，1:80）。
- 核心：10 个原院图层与线型；JH-A2 / HH-A1 图框与标题栏单元格居中；4 独立半剖 + 旁桁材开孔图 + A-A + Ⅰ–Ⅳ 1:30 精确原院详图 + 1:3 舷顶列板节点；三视图全船逐肋满铺与 3 段式线型样本规格栏。
- 红线：全文本严格 GB2312（禁用非 GB2312 字符，如短横/圆圈加号/间隔点/上标 2/3 等）；零原生 DIMENSION；标注层 0 压结构线；主结构层 ≥1.5 mm 长线段 0 悬空（吸附阈值 0.15 mm）；首尾横梁/肋板覆盖率 ≥85%（参考实船达 100%）；图形/文字碰撞 0。
- 导出：默认调用 AutoCAD accoreconsole（环境变量 ACCORE_CONSOLE 或 PATH）生成 DWG 2018 + monochrome.ctb 矢量 PDF；沙箱/无 CAD 可用 --no-autocad 仅产出 DXF 做快速校验。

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

## 6. 换船接入指南

1. **新契约**：按 schemas/ship_structure_spec.schema.json 填写主尺度、材料、肋位分区、舱室、结构几何与设计开关（或沿用 examples/ndh282_spec.json 并改数）。校核脚本对 L、B、D、Cb 等通用参数驱动，但若新船主尺度变化大，须重新核对适用规则域与肋位分布。
2. **新型值/邦戎**：替换 examples/ndh282_offsets_and_bonjean_ref.json（保持 offsets / bonjean_pdf_0_to_10 / hydrostatics_T_ref 结构），calc_design1 会重新插值 20 站并积分。
3. **新 DWG 轮廓提取**：将新船总布置/基本结构图转为 DXF 后，按 cad_source_extract.json 的键（side_hull_closed_mm、plan_half_breadth_mm、side_keel_profile_mm、frames_mm、deckhouse_side_closed_mm、nanjing_haihui_templates.frame_HH_A1/frame_JH_A2 等）提取闭合轮廓并校验端点闭合；--cad-source 可指向新文件。
4. **原院节点详图**：如换模板，按 cad_template_details_exact.json 的 midship_details_real_mm 结构（每项含 bbox_real_mm 与带 layer 的 polylines）提取 Ⅰ–Ⅴ/旁桁材/A-A，--cad-details 指向新文件。
5. **新船名/图号**：当前 CAD 脚本与文档脚本的图名/船名/图号为宁东湖 282 固化文本；换船时需在副本中替换图框回填与文件名（见 README 的换船检查表）。

## 7. 工程红线与禁止事项

- 严禁改写只读真源来“凑合规”；所有门禁必须真跑并保存报告。
- 严禁使用非 GB2312 字符绘制中文工程图（会在大字体 SHX 中显示为问号）。
- 严禁伪造/手填数值；确定性脚本必须能从输入重建全部结果。
- 严禁在脚本/文档中写死本机绝对路径；所有路径经 CLI 参数或包内 examples 相对解析。
- 交付前必须运行 verify_all 或至少 verify_calc，并保留 verify 报告。
