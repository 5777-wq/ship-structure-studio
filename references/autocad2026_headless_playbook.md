# AutoCAD 2026 无头（accoreconsole）出图防坑规范

> 目标：DXF → `DWG 2018` + 单页矢量 PDF（A2 594×420 / A1 841×594）稳定可复现；避免 2 KB 空白 PDF、裁剪错位、比例错误与无提示失败。  
> 对应实现：`scripts/cad_plan1/plan1_common.py::export_with_autocad()`（其他引擎按同样规范执行）。

---

## 1. 定位 accoreconsole（不写死本机路径）

按以下顺序：
1. 命令行显式 `--accore <path>`（推荐给测试/CI 用）；
2. 环境变量 `ACCORE_CONSOLE` 或 `AUTOCAD_ACCORE`；
3. `PATH` 中的 `accoreconsole.exe`；
4. `ProgramFiles / ProgramFiles(x86) / ProgramW6432` 下 `Autodesk/AutoCAD 20*/accoreconsole.exe`；
5. Windows 注册表 `HKLM/HKCU\SOFTWARE\Autodesk\AutoCAD\*\*\AcadLocation`（支持非默认安装盘符）；
6. 都找不到时给出明确异常，提示传 `--accore` 或设置 `ACCORE_CONSOLE`。

> 非常规盘符安装（如自定义软件盘）不要写进脚本或文档路径，靠第 1/2/5 条解决。

---

## 2. 每次导出必用的命令头（.scr）

```text
FILEDIA 0
CTAB Model
_UCS W
BACKGROUNDPLOT 0
LWDISPLAY 1
LTSCALE 1
PSLTSCALE 0
REGENALL
_SAVEAS 2018 "<tmp>/out.dwg"
_-PLOT Y Model DWG To PDF.pc3 "<MEDIA>" M L N W 0,0 Wm,Hm 1=S C Y <CTB/STB> Y A "<tmp>/out.pdf" N Y
_QUIT Y
```

要点：
- **`CTAB Model`**：强制切到模型空间，避免被模板/上次状态留在 paper layout 导致输出空白；
- **`_UCS W`**：世界坐标系，避免用户坐标系残留导致裁剪窗口错位；
- **窗口 = 0,0 → Wm×S, Hm×S**：A2 `29700,21000`、A1 `67280,47520`；`1=S` 为 1:50 / 1:80；
- **介质名必须带本地化单位后缀**（本机 AutoCAD 中文版为 `(594.00 x 420.00 毫米)` / `(841.00 x 594.00 毫米)`）；英文版为 `millimeters`；
- .scr 以 **GBK** 编码写出，兼容中文介质名与路径。

---

## 3. `$PSTYLEMODE` 与 ctb / stb

DXF 头变量 `$PSTYLEMODE` 决定颜色相关（CTB）还是命名（STB）打印样式：

| `$PSTYLEMODE` | 含义 | 用哪个样式 |
|---|---|---|
| `1` | 颜色相关打印样式 | `monochrome.ctb` |
| `0` | 命名打印样式 | `monochrome.stb` |

导出前用 ezdxf 读 DXF 头取 `$PSTYLEMODE`（缺省按 1 处理），切换 `.ctb`/`.stb`；错配会导致出图颜色异常或空白。

---

## 4. 纯 ASCII 临时目录（关键！）

- **症状**：工作区/输出路径包含中文或空格时，个别环境的 AutoCAD 无头打印偶发 **2 KB 空白 PDF**、裁剪偏移或直接失败；
- **做法**：
  1. 在系统 `tempfile.gettempdir()` 下建随机短名 ASCII 子目录（如 `sst_accore_<ms>_<rnd>`）；若 temp 非 ASCII，依次回退到 `%PUBLIC%` 或 `%SystemDrive%\Temp`；
  2. 把 DXF 复制为 `in.dxf`，脚本/输出统一 `out.dwg`、`out.pdf`、`run.scr`（全 ASCII）；
  3. 子进程工作目录指向该临时目录（AutoCAD 日志/临时文件不污染工作区）；
  4. 成功后把 DWG/PDF 复制回目标路径，并 **清理临时目录**（失败时保留到可诊断，或按 `keep_tmp` 参数）；
  5. 超时（默认 300 s）自动 kill 并给出日志尾部。

---

## 5. 成功判定与防空白校验（不能只看退出码）

1. `out.dwg` 存在且 `> 10 KB`；`out.pdf` 存在且 `> 8 KB`；
2. 用 PyMuPDF 打开 PDF：`page_count >= 1`，且 `len(page.get_drawings()) + len(page.get_text().strip()) >= 5`（过滤空白 2 KB PDF）；
3. 失败时汇总 accoreconsole 日志最后 20 行（解码先 UTF-16LE 再回退 GBK）；
4. 成功后 PNG 渲染：默认 250 DPI（A2 → 5848×4136；A1 → 8278×5848）；局部复核切片用 240–300 DPI。

---

## 6. 常见故障对照表

| 现象 | 根因 | 处理 |
|---|---|---|
| PDF 仅 1–2 KB / 0 图元 | `CTAB` 被留在 layout、窗口不匹配、ctb/stb 错配 | 强制 `CTAB Model` + `_UCS W` + `$PSTYLEMODE` 判断 |
| 图形整体偏移/裁剪错位 | 残留 UCS 或窗口不是 `0,0→Wm,Hm`；纸面型号与比例不一致 | `_UCS W`；确认 `Wm = paper_mm × S`，`1=S` |
| 中文介质名报错 | 编码或本机语言不匹配 | 写 ASCII 临时目录；`.scr` 用 GBK；必要时用英文版介质名 |
| `accoreconsole` 找不到 | 安装在非默认盘符/未入 PATH | 注册表查找 / `--accore` / `ACCORE_CONSOLE` |
| 导出成功但图未更新 | 目标文件被旧进程占用或复制失败 | 导出后校验目标 SHA/大小；用 staging+替换 |
| 页面空白但日志正常 | 打印样式或窗口与实体不重叠 | 加空白内容校验；复核 DXF 实体包围盒 |

---

## 7. 与本 Skill 的对接

- Plan 1 引擎：`scripts/cad_plan1/run_plan1.py --accore <path>`；无 AutoCAD 用 `--no-autocad` 只出 DXF（PDF 项审计自动跳过）；
- V3 code 引擎（兼容旧路径）：`scripts/cad/cad_common.py` / `cad_kernel.py` 仍使用旧导出方式（`WORK/autocad_tmp` + 固定 `monochrome.ctb`）；正式出图请优先使用已按本规范实现的 Plan 1 引擎，或按第 2–4 节迁移旧引擎；
- 流水线：`scripts/run_pipeline.py --cad-mode template_in_place ... --accore <path>`；
- 每次真实出图后，R3P 门禁会基于 PDF 做文字/压框/尺寸链审计并生成 10 张高分辨率局部放大切片。
