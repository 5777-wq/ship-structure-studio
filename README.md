<h1 align="center">Ship Structure Studio</h1>
<h3 align="center">《船舶结构设计》课程设计 · 结构强度与规范制图自动化 Skill</h3>

<p align="center">
  <b>适用课程：船舶结构设计课程设计（《船舶结构设计 1》总纵弯曲外力 + 《船舶结构设计 2》船体结构规范设计与总纵强度校核）</b><br/>
  主尺度/型值契约 → 20 站邦戎曲线与麦卡尔总纵外力 → CCS 2026（105 项构件 + 舯剖面模数/应力/屈曲 + 活公式 Excel）→ A2 中横剖面图 / A1 基本结构图 → 三份 DOCX/PDF 正式计算书 → R1–R4 复合验收（62 项全绿）+ 可选 R3P Plan 1 反刷分门禁（10 项）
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

## 实跑基准预览（宁东湖 282 · 55 m 级内河双底双舷散货船 · A 级航区满载出港）

> 以下全部曲线、数据表、CAD 图纸与三份正式计算书均由本 Skill 从 `examples/` 确定性一键复现，经 `reviewers/verify_all.py`（`R1` 13 项 + `R2` 29 项 + `R3` 13 项 + `R4` 7 项 = **62/62 PASS**）验证通过。

### 1. 《船舶结构设计 1》邦戎曲线与麦卡尔法载荷/剪力/弯矩曲线

- 20 站加密邦戎曲线（0–10 站对比图纸最大误差 `< 1e-13%`）+ 2.80 m 尾悬体显式积分 + 坦谷波（主工况 `r=1.25 m` / 附录对比 `r=2.50 m`）
- 静水极值：`M_s = -34,227.8 kN·m`（中垂）、`N_s = -3,202.7 kN`；波浪附加弯矩（`r=1.25 m`）：中拱 `+14,656.4` / 中垂 `-18,189.0 kN·m`

![20 站邦戎曲线](./docs/demo/bonjean_20st.png)
![载荷剪力弯矩曲线](./docs/demo/qnm_r125_hog_sag.png)

### 2. 《船舶结构设计 2》CCS 2026 规范构件与总纵强度闭环

- **105/105 构件 PASS**，活公式 Excel 5 表 130 公式零错误；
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

### 4. 双模式 CAD：Plan 1 原院模板原地无损精改（v4，用户复验返修版）

> 有原院高质量 DWG/DXF 母图时，本仓库新增 `scripts/cad_plan1/` 通用引擎：保留母图主窗口结构几何 ≥95%（实测中横 99.38% / 基本 99.84%），逐句柄替换为宁东湖 282 CCS 2026 真值并重绘正规 HH-A1/JH-A2 图框。V3.2 纯代码 Shapely 三原型保留为无母图兜底（`--cad-mode code`，默认向后兼容）。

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
| **`R4`** | 三份 DOCX/PDF 正式计算书、58/58 目录页码 0 误差、0 空白页、0 代码味泄漏 | `7 / 7 PASS` |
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
python scripts/run_pipeline.py \
  --spec examples/ndh282_spec.json \
  --offsets examples/ndh282_offsets_and_bonjean_ref.json \
  --out-dir ./smoke_out \
  --stages calc1,calc2,cad,verify_calc \
  --no-autocad
```

### Plan 1 模板原地精改（需自备原院母图 DXF）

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
5. **固化文案替换**：船名、图号、比例与分舱标注目前按“宁东湖 282”配置，换船时需同步替换图框回填文本。
6. **Plan 1 模板模式**：复制 `examples/plan1_ndh282_config.json` 与 `examples/m4_crop_layout.json` 为新船配置（改主窗口、变换、映射、尺寸、新增文本、审计 key_tokens 与裁剪框）；经 `r3_plan1_gate.py` 与 `version_ctl.py` 验收归档。
