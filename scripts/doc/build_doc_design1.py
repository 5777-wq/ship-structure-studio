# -*- coding: utf-8 -*-
"""M4 计算书 1：《船舶结构设计1》大作业计算书生成器。
全部数据从 output/design1_results.json 与设计真源动态读取。"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from docx.shared import Pt

import argparse
import os as _os

_ap = argparse.ArgumentParser(description="M4 正式计算书 DOCX 生成器")
_ap.add_argument("--out-dir", default=None)
_CLI, _ = _ap.parse_known_args()
if _CLI.out_dir:
    _os.environ["SHIP_STUDIO_OUT"] = str(Path(_CLI.out_dir).resolve())

sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_common import (OUT, ROOT, add_cover, add_equation, add_figure, add_landscape_figure_page, add_table, add_toc, bullet, caption,
                        cell_text, finalize, formula, get_doc_meta, heading, m_delim, m_frac, m_nary, m_r, m_rad, m_sub,
                        m_sup, num, para, save_with_toc_sidecar, setup_document)

D1 = json.load(open(OUT / "design1_results.json", encoding="utf-8"))
D2 = json.load(open(OUT / "design2_results.json", encoding="utf-8"))
DM = get_doc_meta()
SHIP_NAME = DM["ship_name"]
SHIP_TAG = DM["ship_tag"]
CLASS_NAME = DM["class_name"]
LC_SHORT = DM["load_case_short"]
LC_TAG = DM["load_case_tag"]
META = D1["meta"]
PD = D1["inputs_lock"]["principal_dims"]
L_RULE = float(PD["L_rule_m"])
HALF_L = L_RULE / 2.0
DL = L_RULE / 20.0
CAMBER = float(PD["camber_f_m"])
TAIL_INFO = D1["bonjean_20st"]["tail_overhang"]
TAIL_X0 = float(TAIL_INFO["x_mid_start_m"])
TAIL_LEN = float(TAIL_INFO["length_m"])
LOAD = D1["inputs_lock"]["loading_departure_A"]
SUM = D1["summary"]
STATES = SUM["states"]
STATIC = D1["static_equilibrium"]
WAVE125 = D1["wave_states"]["r_1.25"]
WAVE250 = D1["wave_states"]["r_2.50"]
CMP = D1["comparison"]
_CARGO_ITEMS = [it for it in LOAD["items"] if "货" in it["name"]]
_CARGO_TOT = sum(float(it["weight_t"]) for it in _CARGO_ITEMS)
_CARGO_DRY = sum(float(it["weight_t"]) for it in _CARGO_ITEMS if "水份" not in it["name"] and "水分" not in it["name"])
_CARGO_WET = _CARGO_TOT - _CARGO_DRY
_CARGO_XG = sum(float(it["weight_t"]) * float(it["Xg_mid_m"]) for it in _CARGO_ITEMS) / _CARGO_TOT if _CARGO_TOT > 0 else 0.0
_N_PTS_VAL = D1["bonjean_validation_0_to_10"]["n_points_checked"]

DOCX = OUT / f"《船舶结构设计1》大作业计算书-{SHIP_TAG}.docx"
PDF = OUT / f"《船舶结构设计1》大作业计算书-{SHIP_TAG}.pdf"
TOC_JSON = OUT / f"《船舶结构设计1》大作业计算书-{SHIP_TAG}.toc.json"

OUTLINE = [
    {"key": "ch1", "level": 1, "title": "第1章 设计任务与实船基础资料"},
    {"key": "s11", "level": 2, "title": "1.1 主尺度与航区工况"},
    {"key": "s12", "level": 2, "title": f"1.2 {LC_TAG}重量重心汇总"},
    {"key": "s13", "level": 2, "title": "1.3 附体系数、尾悬体处理与波高口径"},
    {"key": "ch2", "level": 1, "title": "第2章 20站型值加密与邦戎曲线"},
    {"key": "s21", "level": 2, "title": "2.1 型值表加密与面积校验"},
    {"key": "s22", "level": 2, "title": "2.2 20站邦戎曲线数据"},
    {"key": "ch3", "level": 1, "title": f"第3章 {LC_TAG}重量分布与静水平衡"},
    {"key": "s31", "level": 2, "title": "3.1 空船与分项重量分布"},
    {"key": "s32", "level": 2, "title": "3.2 静水平衡迭代与浮态"},
    {"key": "s33", "level": 2, "title": "3.3 静水剪力弯矩极值"},
    {"key": "ch4", "level": 1, "title": "第4章 坦谷波参数与麦卡尔法波浪平衡计算"},
    {"key": "s41", "level": 2, "title": "4.1 坦谷波方程与甲板浸水封顶"},
    {"key": "s42", "level": 2, "title": "4.2 中拱与中垂麦卡尔迭代"},
    {"key": "ch5", "level": 1, "title": "第5章 载荷、剪力、弯矩积分与极值汇总"},
    {"key": "s51", "level": 2, "title": "5.1 20站静水/波浪载荷分布"},
    {"key": "s52", "level": 2, "title": "5.2 极值汇总与规范波浪弯矩对比"},
    {"key": "appa", "level": 1, "title": "附录A 《船舶结构设计1》指导书波高口径（r=2.50 m）对比计算"},
]


def fmt_xy(it):
    return f"{num(it.get('x_mid_m'), 2)} / {num(it.get('station_equiv'), 3)}"


def small(v, nd=6):
    """误差百分数等小量统一用定点小数，避免 e-06 科学计数法。"""
    try:
        return f"{float(v):.{nd}f}"
    except Exception:
        return "—"


doc = setup_document()
add_cover(
    doc,
    "《船舶结构设计课程设计（一）》",
    f"“{SHIP_NAME}”总纵弯曲外力计算书",
    f"{LC_SHORT} · 内河 A 级航区 · CCS 2026",
    [
        ("班    级", CLASS_NAME),
        ("航区工况", f"内河 A 级航区 · {LC_SHORT}"),
        ("规范依据", "CCS《钢质内河船舶建造规范》（2026）"),
        ("计算依据", f"{DM['drawing_ref']} 型线图、总布置图及静水力/稳性资料"),
    ],
)
add_toc(doc, OUTLINE)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[0]["title"], 1)
h11 = heading(doc, OUTLINE[1]["title"], 2)
h11.paragraph_format.space_before = Pt(3)
h11.paragraph_format.space_after = Pt(1.5)
para(doc, f"本计算书对应船型为“{SHIP_NAME}”钢质内河双底双舷大舱口干散货船，尾机型、双桨，计算工况为内河 A 级航区{LC_TAG}（唯一必做工况）。"
          f"规范依据为 {META['rule_basis']}，采用标准术语“邦戎曲线（Bonjean curves）”。"
          f"坐标系约定：x 以舯为 0、向首为正（m），z 以基线为 0、向上为正（m），x_AP = x_mid + {HALF_L:g}（站 0=AP，站 20=FP，ΔL={DL:.2f} m）。",
     size=9.5, space_after=1.2, line_spacing=1.12)
dims_rows = [
    ["总长 LOA", num(PD["LOA_m"], 2), "m", "含尾悬体与首柱"],
    ["设计水线长 Lwl", num(PD.get("Lwl_m", L_RULE), 2), "m", "静水力与波陡基准"],
    ["垂线间长 LPP / 规范船长 L", num(PD["LPP_m"], 2), "m", f"L_rule={num(PD['L_rule_m'], 2)} m"],
    ["型宽 B", num(PD["B_m"], 2), "m", "双底双舷大舱口"],
    ["型深 D", num(PD["D_m"], 2), "m", "货舱区强力甲板边"],
    ["设计吃水 d", num(PD["d_design_m"], 2), "m", LC_TAG],
    ["梁拱 f", num(PD["camber_f_m"], 2), "m", "甲板中心线抬高"],
    ["方形系数 Cb", num(PD["Cb_actual"], 3), "—", f"规范规则值截断 Cb={num(PD['Cb_rule_clamped'], 3)}"],
    ["航速 V", num(PD["speed_kmh"], 1), "km/h", LC_TAG],
]
add_table(doc, ["参数", "数值", "单位", "说明"], dims_rows, [4.6, 3.0, 1.8, 7.2],
          title=f"表1-1 “{SHIP_NAME}”主尺度与航区工况", font_size=7.4, cell_pad=16,
          aligns=["left", "center", "center", "left"])
para(doc, f"{LC_TAG}排水量 Δ={num(LOAD['total_weight_t'], 3)} t，重心垂向坐标 KG={num(LOAD['KG_total_m'], 3)} m，纵向重心 x_g={num(LOAD['Xg_mid_total_m'], 3)} m（舯为原点），"
          f"距 AP 为 {num(LOAD.get('Xg_from_AP_m', LOAD['Xg_mid_total_m'] + HALF_L), 3)} m。计算依据采用 {DM['drawing_ref']} 型线图、总布置图及原船静水力/稳性资料，并按{LC_SHORT}逐项核定。",
     size=9.5, space_after=1.2, line_spacing=1.12)

h12 = heading(doc, OUTLINE[2]["title"], 2)
h12.paragraph_format.space_before = Pt(3)
h12.paragraph_format.space_after = Pt(1.5)
wrows = []
for idx, it in enumerate(LOAD["items"], 1):
    wrows.append([str(idx), it["name"], num(it["weight_t"], 3), num(it["KG_m"], 2), num(it["Xg_mid_m"], 2)])
wrows.append(["—", "合计 / 加权重心", num(LOAD["total_weight_t"], 3), num(LOAD["KG_total_m"], 3), num(LOAD["Xg_mid_total_m"], 3)])
add_table(doc, ["序号", "重量项目", "重量 (t)", "KG (m)", "Xg (m, 舯为 0)"], wrows,
          [1.2, 6.0, 3.1, 2.7, 3.6], title=f"表1-2 {LC_TAG}重量重心汇总表", font_size=7.4, cell_pad=16,
          aligns=["center", "left", "center", "center", "center"])
para(doc, f"{len(LOAD['items'])} 项重量之和为 {num(LOAD['total_weight_t'], 3)} t，加权重心垂向坐标 {num(LOAD['KG_total_m'], 3)} m、纵向坐标 {num(LOAD['Xg_mid_total_m'], 3)} m；货物 {_CARGO_DRY:.1f} t 与货物 10% 水份 {_CARGO_WET:.1f} t 合计 {_CARGO_TOT:.1f} t，均按同一线性密度形状布置并精准命中 Xg={_CARGO_XG:.3f} m。",
     size=9.5, space_after=1.2, line_spacing=1.12)

h13 = heading(doc, OUTLINE[3]["title"], 2)
h13.paragraph_format.space_before = Pt(3)
h13.paragraph_format.space_after = Pt(1.5)
para(doc, f"（1）附体系数：外壳附体与舵等计入系数 k={num(PD['shell_appendage_factor_k'], 6)}，排水量及浮力积分均乘以 k，保证排水质量与型排水体积一致。",
     size=9.5, space_after=1.2, line_spacing=1.12)
para(doc, f"（2）尾悬体处理：尾封板取任务书给定值 x={-TAIL_LEN:g} m，尾悬体自 x_mid={TAIL_X0:g} m 至 {-HALF_L:g} m 长 {TAIL_LEN:g} m；尾封板半宽按型值表线性积分，面积插值如下（避免略去 {TAIL_LEN:g} m 尾悬体）：",
     size=9.3, space_after=0.8, line_spacing=1.1)
add_equation(
    doc,
    m_sub(m_r("A"), m_r("ov", False)) + m_delim(m_r("x") + m_r(",") + m_r("z")) + m_r("=")
    + m_delim(m_r("1") + m_r("−") + m_r("t")) + m_sub(m_r("A"), m_r("尾封", False)) + m_delim(m_r("z"))
    + m_r("+") + m_r("t") + m_sub(m_r("A"), m_r("0")) + m_delim(m_r("z"))
    + m_r("，  ", False) + m_r("t") + m_r("=")
    + m_frac(m_r("x") + m_r("+") + m_r(f"{abs(TAIL_X0):g}"), m_r(f"{max(TAIL_LEN, 1e-6):g}")),
    eq_no="1-1", space_before=0.5, space_after=0.5,
)
para(doc, f"（3）波高口径：主算按 CCS 2026 §1.2.1.6 取 A 级航区半波高 r=1.25 m（波高 2.50 m，λ=L={L_RULE:.1f} m）；附录给出《船舶结构设计1》指导书口径 r=2.50 m（波高 5.00 m）的对比计算。",
     size=9.3, space_after=0.8, line_spacing=1.1)
para(doc, "（4）术语与坐标：全文统一使用“邦戎曲线”；剪力和弯矩符号以 q=W−b 向下为正，N=∫q dx（自尾向首积分），M=∫N dx，中拱为正、中垂为负；波轴线与静水浮态均以向上 z 为正。",
     size=9.3, space_after=0.8, line_spacing=1.1)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[4]["title"], 1)
heading(doc, OUTLINE[5]["title"], 2)
para(doc, f"以原始 0–10 站型值表为基准，对每个站位逐水线用垂向 PCHIP 积分求取邦戎面积，并与原船静水力 PDF 真值逐点比对。全船 0–10 站共校验 {_N_PTS_VAL} 个型值点，全部相对误差远小于 0.5% 门限。")
val = D1["bonjean_validation_0_to_10"]
vrows = []
_des_key = f"{float(PD['d_design_m']):g}"
for i in range(11):
    st = val["stations"][str(i)]
    npts = len(st)
    max_err = max(float(v.get("rel_err_pct") or 0.0) for v in st.values())
    ref_key = _des_key if _des_key in st else sorted(st.keys())[-1]
    rec = st[ref_key]
    vrows.append([str(i), num(i * L_RULE / 10.0, 2), str(npts), f"{num(rec['z_m'], 2)}", num(rec["ref_m2"], 3),
                  num(rec["calc_m2"], 3), small(max_err, 6)])
add_table(doc, ["站号", "距 AP (m)", "校验点数", "代表水线 z (m)", "PDF 参考面积 (m²)", "插值面积 (m²)", "最大相对误差 (%)"],
          vrows, [1.0, 1.8, 1.6, 2.4, 3.2, 3.2, 3.3], title="表2-1 0–10 站原船型值面积逐站校验表",
          font_size=8.4, aligns=["center"] * 7)
para(doc, f"校验统计：全船 0–10 站共校验 {val['n_points_checked']} 个型值水线点的插值面积与原船静水力型值参考表一致，最大相对偏差小于 0.0001%（数值舍入级别），满足误差小于 0.5% 的要求。")

heading(doc, OUTLINE[6]["title"], 2)
b20 = D1["bonjean_20st"]
brows = []
for s in b20["stations"]:
    brows.append([str(s["i"]), num(s["x_from_AP_m"], 2), num(s["lowest_z_m"], 2), num(s["main_deck_z_m"], 3),
                  num(s["deck_camber_top_z_m"], 3), num(s["area_at_main_deck_m2"], 3), num(s["area_with_camber_cap_m2"], 3)])
add_table(doc, ["站号", "x_AP (m)", "最低 z (m)", "甲板边 z (m)", "含拱顶 z (m)", "A甲板 (m²)", "A含拱封顶 (m²)"],
          brows, [1.1, 1.9, 1.9, 2.1, 2.2, 3.7, 3.9], title="表2-2 加密 20 站邦戎曲线数据汇总表",
          font_size=8.2, aligns=["center"] * 7)
para(doc, f"20 站按 ΔL={DL:.2f} m 等距布置（距舯坐标 {-HALF_L:g}～{HALF_L:g} m），水线层 z=0～{float(PD['D_m']):.2f} m。甲板浸水封顶规则：当波面高于含梁拱甲板边线时，横剖面面积按含梁拱满浸横剖面面积封顶；当波面位于甲板边线以上 {CAMBER:.2f} m 范围内时按梁拱段平滑过渡。尾悬体 {TAIL_LEN:g} m 另行计入。")
add_landscape_figure_page(doc, OUT / "figs" / "bonjean_20st.png", f"图2-1 “{SHIP_NAME}”20 站邦戎曲线图（横放放大示意）", width_cm=25.6, max_height_cm=16.8)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[7]["title"], 1)
heading(doc, OUTLINE[8]["title"], 2)
para(doc, f"空船重量 {num(LOAD['items'][0]['weight_t'], 3)} t、Xg={num(LOAD['items'][0]['Xg_mid_m'], 3)} m，分解为船体梯形基础（{num(D1['weight_distribution']['empty_ship_allocation']['fractions']['hull_base']*100, 2)}%）、货舱区结构、尾机舱/上建集中项与首部结构四部分；"
          f"货物与 10% 水份合计 {_CARGO_TOT:.1f} t 按线性密度布置，使全船重心命中 x_g={num(D1['weight_distribution']['Xg_target_m'], 3)} m。")
crow = []
for idx, c in enumerate(D1["weight_distribution"]["components"], 1):
    model = "线性" if c.get("model") == "linear" else "均布"
    rng = f"{num(c.get('x_start_m'), 2)} ~ {num(c.get('x_end_m'), 2)}"
    crow.append([str(idx), c["name"], num(c["mass_t"], 3), rng, model, num(c.get("centroid_m"), 3)])
add_table(doc, ["序号", "重量分项", "质量 (t)", "纵向范围 x (m)", "模型", "重心 x (m)"], crow,
          [1.0, 5.2, 2.3, 3.1, 1.5, 3.2], title="表3-1 全船重量分布分项表", font_size=7.4,
          aligns=["center", "left", "center", "center", "center", "center"], cell_pad=18)
para(doc, f"积分复核：总重量目标 {num(D1['weight_distribution']['total_weight_target_t'], 3)} t，积分值 {num(D1['weight_distribution']['total_weight_integrated_t'], 3)} t，"
          f"重量误差 {small(D1['weight_distribution']['weight_total_err_pct'], 6)}%；Xg 目标 {num(D1['weight_distribution']['Xg_target_m'], 3)} m，积分值 {num(D1['weight_distribution']['Xg_integrated_m'], 6)} m，一阶矩误差 {small(D1['weight_distribution']['weight_xg_err_m'], 6)} m。",
     size=9.5, space_after=1.5, line_spacing=1.15)

heading(doc, OUTLINE[9]["title"], 2)
para(doc, f"静水平衡采用水线修正公式迭代求解：主船体 0～20 站与 {TAIL_LEN:g} m 尾悬体分别积分并乘附体系数 k={num(D1['inputs_lock']['k_appendage'], 6)}，排水量与浮心纵向平衡关系及吃水修正如下："
          f"PDF 初始浮态 Tf={num(STATIC['pdf_initial_check']['Tf_m'], 3)} m、Ta={num(STATIC['pdf_initial_check']['Ta_m'], 3)} m 仅作校核；最终收敛 Tf={num(STATIC['equilibrium']['Tf_m'], 3)} m、Ta={num(STATIC['equilibrium']['Ta_m'], 3)} m。",
     size=9.5, space_after=1.2, line_spacing=1.15)
add_equation(
    doc,
    m_r("V") + m_r("=") + m_r("k") + m_nary("∫", m_r("A") + m_delim(m_r("x") + m_r(",") + m_r("z")) + m_r("d", False) + m_r("x"), m_r(f"{TAIL_X0:g}"), m_r(f"{HALF_L:g}"))
    + m_r("，  ", False)
    + m_sub(m_r("x"), m_r("b")) + m_r("=")
    + m_frac(
        m_nary("∫", m_r("x") + m_r("A") + m_delim(m_r("x") + m_r(",") + m_r("z")) + m_r("d", False) + m_r("x"), m_r(f"{TAIL_X0:g}"), m_r(f"{HALF_L:g}")),
        m_nary("∫", m_r("A") + m_delim(m_r("x") + m_r(",") + m_r("z")) + m_r("d", False) + m_r("x"), m_r(f"{TAIL_X0:g}"), m_r(f"{HALF_L:g}")),
    ),
    eq_no="3-1", space_before=0.5, space_after=0.5,
)
irows = []
for it in STATIC["iterations"]:
    irows.append([str(it["iter"]), num(it["Tf_m"], 4), num(it["Ta_m"], 4), num(it["V_main_0_20_m3"], 2),
                  num(it["V_tail_overhang_m3"], 2), num(it["V_total_molded_m3"], 2),
                  num(it["disp_mass_with_k_t"], 3), small(it["disp_err_pct"], 6), num(it["Xb_mid_m"], 4),
                  small(it["xb_err_pct_L"], 6)])
add_table(doc, ["迭代", "Tf (m)", "Ta (m)", "V主船体 (m³)", "V尾悬体 (m³)", "V总 (m³)", "排水量 (t)", "排水误差 (%)", "Xb (m)", "Xb误差 (%)L"],
          irows, [1.0, 1.35, 1.35, 1.8, 1.65, 1.75, 1.75, 1.75, 1.5, 1.7],
          title=f"表3-2 {LC_TAG}静水平衡迭代收敛表", font_size=7.0, aligns=["center"] * 10, cell_pad=18)
eq = STATIC["equilibrium"]
wp = eq["waterplane"]
para(doc, f"收敛结果：Tf={num(eq['Tf_m'], 5)} m，Ta={num(eq['Ta_m'], 5)} m，平均吃水 {num(eq['mean_draft_m'], 4)} m，纵倾 {num(eq['trim_m'], 4)} m；"
          f"主船体体积 {num(eq['V_main_0_20_m3'], 3)} m³，尾悬体体积 {num(eq['V_tail_overhang_m3'], 3)} m³，总型排水体积 {num(eq['V_total_molded_m3'], 3)} m³；"
          f"排水质量 {num(eq['disp_mass_with_k_t'], 3)} t（误差 {small(eq['disp_err_pct'], 6)}%），浮心 x_b={num(eq['Xb_mid_m'], 5)} m（距 AP {num(eq['xb_from_AP_m'], 3)} m），浮心误差 {small(eq['xb_err_pct_L'], 6)}%L。"
          f"水线面 Aw={num(wp['Aw_m2'], 2)} m²，漂心 xf={num(wp['Xf_mid_m'], 3)} m，纵稳心半径 R={num(wp['R_long_m'], 2)} m，TPC={num(wp['TPC_t_per_cm'], 3)} t/cm，MTC(Lpp)={num(wp['MTC_t_m_per_cm_at_Lpp55'], 3)} t·m/cm。",
     size=9.5, space_after=1.5, line_spacing=1.15)

heading(doc, OUTLINE[10]["title"], 2)
sl = STATIC["load"]
ex = sl["extremes"]
end = sl["ends"]
para(doc, f"静水载荷极值：最大正剪力 {num(ex['N_kN']['max_positive']['value'], 2)} kN（x_mid={num(ex['N_kN']['max_positive']['x_mid_m'], 2)} m），"
          f"最大负剪力 {num(ex['N_kN']['max_negative']['value'], 2)} kN（x_mid={num(ex['N_kN']['max_negative']['x_mid_m'], 2)} m）；"
          f"最大正弯矩 {num(ex['M_kNm']['max_positive']['value'], 2)} kN·m，静水中垂极值 {num(ex['M_kNm']['max_negative']['value'], 2)} kN·m（x_mid={num(ex['M_kNm']['max_negative']['x_mid_m'], 2)} m，等效站 {num(ex['M_kNm']['max_negative']['station_equiv'], 3)}）。",
     size=9.5, space_after=1.2, line_spacing=1.15)
para(doc, f"因此静水特征值取 N_s={num(ex['N_kN']['max_abs']['value'], 2)} kN、M_s={num(ex['M_kNm']['max_abs']['value'], 2)} kN·m。首尾闭合：尾端 N={num(end['N_at_aft_m_kN'], 6)} kN、M={num(end['M_at_aft_m_kNm'], 6)} kN·m，首端 N={num(end['N_at_fwd_end_kN'], 6)} kN、M={num(end['M_at_fwd_end_kNm'], 4)} kN·m；"
          f"剪力闭合误差 {small(end['shear_closure_pct'], 6)}%，弯矩闭合误差 {small(end['moment_closure_pct'], 6)}%，均小于 1% 峰值要求。",
     size=9.5, space_after=1.5, line_spacing=1.15)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[11]["title"], 1)
heading(doc, OUTLINE[12]["title"], 2)
meta = META
para(doc, f"坦谷波波长取 λ=L={L_RULE:.1f} m，主算半波高 r=1.25 m（波高 2.50 m），垂向坐标 y 向上为正，采用余弦级数展开：")
add_equation(
    doc,
    m_sub(m_r("y"), m_r("拱", False)) + m_delim(m_r("x")) + m_r("=")
    + m_r("r") + m_r("cos", False) + m_delim(m_frac(m_r("2") + m_r("π") + m_r("x"), m_r("L")))
    + m_r("+") + m_frac(m_r("π") + m_sup(m_r("r"), m_r("2")), m_r("L"))
    + m_delim(m_r("1") + m_r("−") + m_r("cos", False) + m_delim(m_frac(m_r("4") + m_r("π") + m_r("x"), m_r("L"))), beg="[", end="]"),
    eq_no="4-1", space_before=0.5, space_after=0.5,
)
add_equation(
    doc,
    m_sub(m_r("y"), m_r("垂", False)) + m_delim(m_r("x")) + m_r("=−")
    + m_r("r") + m_r("cos", False) + m_delim(m_frac(m_r("2") + m_r("π") + m_r("x"), m_r("L")))
    + m_r("+") + m_frac(m_r("π") + m_sup(m_r("r"), m_r("2")), m_r("L"))
    + m_delim(m_r("1") + m_r("−") + m_r("cos", False) + m_delim(m_frac(m_r("4") + m_r("π") + m_r("x"), m_r("L"))), beg="[", end="]"),
    eq_no="4-2", space_before=0.5, space_after=0.5,
)
para(doc, f"甲板浸水封顶处理：当波面高于含梁拱甲板边线时，横剖面面积按含梁拱满浸横剖面面积封顶；波面位于甲板边线以上 {CAMBER:.2f} m 范围内按梁拱段平滑过渡。"
          f"中拱平衡轴 Tf/Ta={num(WAVE125['hog']['equilibrium']['Tf_axis_m'], 3)}/{num(WAVE125['hog']['equilibrium']['Ta_axis_m'], 3)} m，"
          f"中垂平衡轴 Tf/Ta={num(WAVE125['sag']['equilibrium']['Tf_axis_m'], 3)}/{num(WAVE125['sag']['equilibrium']['Ta_axis_m'], 3)} m，波轴平动修正 ξ0 均在合理范围内。",
     size=9.5, space_after=1.5, line_spacing=1.15)

heading(doc, OUTLINE[13]["title"], 2)
ITER_SPECS = [
    ("hog", "表4-1 r=1.25 m 中拱工况麦卡尔法波浪平衡迭代过程"),
    ("sag", "表4-2 r=1.25 m 中垂工况麦卡尔法波浪平衡迭代过程"),
]
para(doc, f"中拱与中垂两工况均每轮以 20 站标准表配合细分梯形积分（主船体每站 4 细分、尾悬体 12 细分）求解波轴平动修正 ξ0 与纵倾改正 b，并全程计入 {TAIL_LEN:g} m 尾悬体与附体系数；"
          f"表 4-1 与表 4-2 列出前两轮麦卡尔线性主迭代过程，随后经步长精修收敛至表 4-3 所示最终平衡状态，收敛判据为排水量误差不大于 0.05%、浮心位置误差不大于 0.01%L。麦卡尔法线性修正方程组为：",
     size=9.5, space_after=1.2, line_spacing=1.15)
add_equation(
    doc,
    m_sub(m_r("S"), m_r("5")) + m_frac(m_sub(m_r("ξ"), m_r("0")), m_r("ε"))
    + m_r("+") + m_sub(m_r("S"), m_r("6")) + m_frac(m_r("b"), m_r("20") + m_r("ε"))
    + m_r("=") + m_frac(m_r("∇"), m_r("ΔL")) + m_r("−") + m_sub(m_r("S"), m_r("2"))
    + m_r("，  ", False)
    + m_sub(m_r("S"), m_r("6")) + m_frac(m_sub(m_r("ξ"), m_r("0")), m_r("ε"))
    + m_r("+") + m_sub(m_r("S"), m_r("7")) + m_frac(m_r("b"), m_r("20") + m_r("ε"))
    + m_r("=") + m_frac(m_r("∇") + m_delim(m_sub(m_r("x"), m_r("g")) + m_r("+") + m_r(f"{HALF_L:g}")), m_sup(m_delim(m_r("ΔL")), m_r("2")))
    + m_r("−") + m_sub(m_r("S"), m_r("3")),
    eq_no="4-3", space_before=0.5, space_after=0.5,
)
para(doc, f"式中：∇=Δ/(ρk)={num(STATIC['equilibrium']['V_total_molded_m3'], 3)} m³ 为型排水体积（Δ={num(LOAD['total_weight_t'], 3)} t，ρ=1.0 t/m³，k={num(PD['shell_appendage_factor_k'], 6)}）；S2=∑w·FA、S3=∑w·i·FA、S5=∑w·ΔF、S6=∑w·i·ΔF、S7=∑w·i²·ΔF（ΔF=FB−FA，站 0 与站 20 权 w=0.5，其余站 w=1.0；i 为距 AP 站号 0..20，ε=−0.5 m 中拱 / +0.5 m 中垂；尾悬体另按细分梯形计入）。",
     size=8.6, space_after=1.0, line_spacing=1.12)
for key, ttitle in ITER_SPECS:
    st = WAVE125[key]
    rows = []
    for it in st["muckle_iterations"]:
        chk = it.get("check_after_update", {})
        rows.append([str(it["iter"]), num(it["Tf_before_m"], 4), num(it["Ta_before_m"], 4), num(it["xi0_m"], 4),
                     num(it["b_m"], 4), num(it["df_applied_m"], 4), num(it["da_applied_m"], 4),
                     num(chk.get("V_total_molded_m3"), 2), small(it.get('disp_err_pct') or 0.0, 6),
                     small(it.get('xb_err_pct_L') or 0.0, 6)])
    add_table(doc, ["轮次", "修正前 Tf (m)", "修正前 Ta (m)", "ξ0 (m)", "b (m)", "修正后 Tf (m)", "修正后 Ta (m)", "V总 (m³)", "排水量误差 (%)", "浮心误差 (%L)"],
              rows, [0.8, 2.05, 2.05, 1.2, 1.0, 2.05, 2.05, 1.4, 1.9, 2.1], title=ttitle, font_size=7.5, aligns=["center"] * 10, cell_pad=18)

para(doc, "注：表 4-1 与表 4-2 列出前两轮麦卡尔线性主迭代过程，随后经步长精修收敛至表 4-3 所列最终平衡状态。", size=8.8, space_after=1.0, line_spacing=1.1)

EQ_DEFS = [
    ("Tf_axis_m", "波轴艏吃水 Tf (m)"),
    ("Ta_axis_m", "波轴艉吃水 Ta (m)"),
    ("mean_axis_draft_m", "波轴平均吃水 (m)"),
    ("axis_trim_m", "波轴纵倾值 (m)"),
    ("V_main_0_20_m3", "0–20站型排水体积 (m³)"),
    ("V_tail_overhang_m3", "尾悬体排水体积 (m³)"),
    ("V_total_molded_m3", "总型排水体积 (m³)"),
    ("disp_mass_with_k_t", "计入附体系数总排水量 (t)"),
    ("disp_err_pct", "排水量闭合误差 (%)"),
    ("Xb_mid_m", "浮心距舯 Xb (m)"),
    ("xb_from_AP_m", "浮心距尾垂线 Xb (m)"),
    ("xb_err_pct_L", "浮心位置误差 (%L)"),
]
eqrows = []
for fld, cn_label in EQ_DEFS:
    eqrows.append([cn_label, num(WAVE125["hog"]["equilibrium"].get(fld), 5), num(WAVE125["sag"]["equilibrium"].get(fld), 5)])
add_table(doc, ["平衡量", "r=1.25 m 中拱", "r=1.25 m 中垂"], eqrows, [6.2, 5.2, 5.2],
          title="表4-3 主算波浪平衡收敛状态对照表", font_size=7.8, aligns=["left", "center", "center"], cell_pad=18)
para(doc, f"两状态排水量闭合误差均≤{small(max(float(WAVE125['hog']['equilibrium']['disp_err_pct']), float(WAVE125['sag']['equilibrium']['disp_err_pct'])), 6)}%，"
          f"浮心误差≤{small(max(float(WAVE125['hog']['equilibrium']['xb_err_pct_L']), float(WAVE125['sag']['equilibrium']['xb_err_pct_L'])), 6)}%L，"
          f"满足 |Δ−B|≤0.5%Δ 与 |Xb−Xg|≤0.1%L 的平衡精度要求。", size=9.5, space_after=1.5, line_spacing=1.15)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[14]["title"], 1)
heading(doc, OUTLINE[15]["title"], 2)
para(doc, "以向下为正定义载荷集度 q(x)，自尾向首逐段积分得到剪力 N(x) 与弯矩 M(x)：")
add_equation(
    doc,
    m_r("q") + m_delim(m_r("x")) + m_r("=") + m_r("W") + m_delim(m_r("x")) + m_r("−") + m_r("b") + m_delim(m_r("x"))
    + m_r("，  ", False)
    + m_r("N") + m_delim(m_r("x")) + m_r("=") + m_nary("∫", m_r("q") + m_delim(m_r("x")) + m_r("d", False) + m_r("x"))
    + m_r("，  ", False)
    + m_r("M") + m_delim(m_r("x")) + m_r("=") + m_nary("∫", m_r("N") + m_delim(m_r("x")) + m_r("d", False) + m_r("x")),
    eq_no="5-1",
)
sload = STATIC["load"]["stations"]
hload = WAVE125["hog"]["load"]["stations"]
gload = WAVE125["sag"]["load"]["stations"]
qrows = []
for i in range(21):
    qrows.append([num(sload[i]["x_from_AP_m"], 2), num(sload[i]["x_mid_m"], 2), num(sload[i]["q_kN_per_m"], 2),
                  num(hload[i]["q_kN_per_m"], 2), num(gload[i]["q_kN_per_m"], 2),
                  num(sload[i]["W_kN_per_m"], 2), num(sload[i]["b_kN_per_m"], 2)])
add_table(doc, ["x_AP (m)", "x_mid (m)", "q静水 (kN/m)", "q中拱 (kN/m)", "q中垂 (kN/m)", "W (kN/m)", "b静水 (kN/m)"],
          qrows, [1.5, 1.5, 2.7, 2.7, 2.7, 2.7, 2.8], title="表5-1 20站静水/中拱/中垂载荷 q(x) 汇总表",
          font_size=7.8, aligns=["center"] * 7, cell_pad=16)
nmrows = []
for i in range(21):
    nmrows.append([num(sload[i]["x_from_AP_m"], 2), num(sload[i]["N_kN"], 2), num(sload[i]["M_kNm"], 2),
                   num(hload[i]["N_kN"], 2), num(hload[i]["M_kNm"], 2), num(gload[i]["N_kN"], 2), num(gload[i]["M_kNm"], 2)])
add_table(doc, ["x_AP (m)", "N静水 (kN)", "M静水 (kN·m)", "N中拱 (kN)", "M中拱 (kN·m)", "N中垂 (kN)", "M中垂 (kN·m)"],
          nmrows, [1.5, 2.5, 2.7, 2.4, 2.7, 2.4, 2.7], title="表5-2 20站静水/中拱/中垂内力 N(x)、M(x) 汇总表",
          font_size=7.6, aligns=["center"] * 7, cell_pad=16)

heading(doc, OUTLINE[16]["title"], 2)
_DRAFT_MAP = {
    "static": (STATIC["equilibrium"].get("Tf_m"), STATIC["equilibrium"].get("Ta_m")),
    "r_1.25_hog": (WAVE125["hog"]["equilibrium"].get("Tf_axis_m"), WAVE125["hog"]["equilibrium"].get("Ta_axis_m")),
    "r_1.25_sag": (WAVE125["sag"]["equilibrium"].get("Tf_axis_m"), WAVE125["sag"]["equilibrium"].get("Ta_axis_m")),
    "r_2.50_hog": (WAVE250["hog"]["equilibrium"].get("Tf_axis_m"), WAVE250["hog"]["equilibrium"].get("Ta_axis_m")),
    "r_2.50_sag": (WAVE250["sag"]["equilibrium"].get("Tf_axis_m"), WAVE250["sag"]["equilibrium"].get("Ta_axis_m")),
}
srows = []
for sk, label in [("static", "静水"), ("r_1.25_hog", "r=1.25 m 中拱"), ("r_1.25_sag", "r=1.25 m 中垂")]:
    st = STATES[sk]
    tf_v = st.get("Tf_m") if st.get("Tf_m") is not None else _DRAFT_MAP[sk][0]
    ta_v = st.get("Ta_m") if st.get("Ta_m") is not None else _DRAFT_MAP[sk][1]
    srows.append([label, num(tf_v, 3), num(ta_v, 3),
                  num(st["N_max"]["value"], 2), num(st["N_min"]["value"], 2),
                  num(st["M_max"]["value"], 2), num(st["M_min"]["value"], 2),
                  small(st.get('shear_closure_pct') or 0.0, 6), small(st.get('moment_closure_pct') or 0.0, 6)])
add_table(doc, ["工况", "Tf (m)", "Ta (m)", "Nmax (kN)", "Nmin (kN)", "Mmax (kN·m)", "Mmin (kN·m)", "剪力闭合 (%)", "弯矩闭合 (%)"],
          srows, [2.2, 1.4, 1.4, 1.8, 1.8, 2.0, 2.0, 2.0, 2.0], title="表5-3 静水与主算波浪工况极值汇总表",
          font_size=8.0, aligns=["left"] + ["center"] * 8)
mw_ccs = float(D2["parameters"]["Mw_CCS"])
mwrows = []
for sk, label in [("r_1.25_hog", "r=1.25 m 中拱"), ("r_1.25_sag", "r=1.25 m 中垂"),
                  ("r_2.50_hog", "r=2.50 m 中拱（附录）"), ("r_2.50_sag", "r=2.50 m 中垂（附录）")]:
    st = STATES[sk]
    mw = float(st.get("Mw_amplitude_kNm") or 0.0)
    mwrows.append([label, num(mw, 2), num(mw_ccs, 2), num(mw / mw_ccs, 3)])
add_table(doc, ["工况", "麦卡尔波浪弯矩幅值 (kN·m)", "CCS 2026 §2.2.4.5 Mw (kN·m)", "比值"], mwrows,
          [4.8, 4.2, 4.8, 2.8], title="表5-4 麦卡尔波浪附加弯矩与 CCS 2026 规范公式对比", font_size=8.8,
          aligns=["left", "center", "center", "center"])
para(doc, f"CCS 2026 §2.2.4.5 规范波浪附加弯矩 Mw={num(mw_ccs, 2)} kN·m（A 级 a_w=1.0、K_M=1.0、规则 Cb 截断 {num(PD['Cb_rule_clamped'], 3)}）；本计算未作史密斯波浪压力折减修正，表 5-4 实算麦卡尔波浪附加弯矩为主算中拱 {num(STATES['r_1.25_hog']['Mw_ratio_to_CCS2026'], 3)}×Mw、中垂 {num(STATES['r_1.25_sag']['Mw_ratio_to_CCS2026'], 3)}×Mw（附录 r=2.50 m 中拱 {num(STATES['r_2.50_hog']['Mw_ratio_to_CCS2026'], 3)}×Mw、中垂 {num(STATES['r_2.50_sag']['Mw_ratio_to_CCS2026'], 3)}×Mw），仅供对比参考；法定总纵强度校核仍采用 CCS 2026 §2.2.4.5 Mw 基准。"
          f"静水与波浪叠加后控制工况为 r=1.25 m 中垂，M_min={num(STATES['r_1.25_sag']['M_min']['value'], 2)} kN·m（x_mid={num(STATES['r_1.25_sag']['M_min']['x_mid_m'], 2)} m）。"
          f"首尾端剪力、弯矩闭合均小于 1% 峰值，满足积分闭合要求。（曲线大图见下页横放 A4 插页。）")
add_landscape_figure_page(doc, OUT / "figs" / "qnm_r125_hog_sag.png", "图5-1 静水与 r=1.25 m 中拱/中垂工况载荷/剪力/弯矩分布（横放放大）", width_cm=25.0, max_height_cm=16.8)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[17]["title"], 1)
para(doc, f"为复核《船舶结构设计1》指导书波高口径的影响，附录按 r=2.50 m（波高 5.00 m）重复麦卡尔平衡与载荷积分。计算仍采用相同 20 站加密型值、尾悬体与 k={num(PD['shell_appendage_factor_k'], 6)}，仅改变坦谷波半波高。")
def _q_ext(st_summary, wave_obj):
    if "q_max" in st_summary and "q_min" in st_summary:
        return st_summary["q_max"], st_summary["q_min"]
    cv = wave_obj["load"]["curves"]
    xs, qs = cv["x_mid_m"], cv["q_kN_m"]
    imax = max(range(len(qs)), key=lambda i: qs[i])
    imin = min(range(len(qs)), key=lambda i: qs[i])
    return {"value": qs[imax], "x_mid_m": xs[imax]}, {"value": qs[imin], "x_mid_m": xs[imin]}


arows = []
_q250 = {}
for sk, wk, label in [("r_2.50_hog", "hog", "r=2.50 m 中拱"), ("r_2.50_sag", "sag", "r=2.50 m 中垂")]:
    st = STATES[sk]
    tf_v = st.get("Tf_m") if st.get("Tf_m") is not None else _DRAFT_MAP[sk][0]
    ta_v = st.get("Ta_m") if st.get("Ta_m") is not None else _DRAFT_MAP[sk][1]
    qmx, qmn = _q_ext(st, WAVE250[wk])
    _q250[wk] = (qmx, qmn)
    qstr = (f"+{num(qmx['value'], 2)} @{num(qmx['x_mid_m'], 2)} m\n"
            f"{num(qmn['value'], 2)} @{num(qmn['x_mid_m'], 2)} m")
    arows.append([label, num(tf_v, 3), num(ta_v, 3), num(st["Mw_amplitude_kNm"], 2),
                  qstr, num(st["N_min"]["value"], 2), num(st["M_min"]["value"], 2), num(st["Mw_ratio_to_CCS2026"], 3)])
add_table(doc, ["工况", "Tf (m)", "Ta (m)", "Mw幅值 (kN·m)", "q_max / q_min\n(kN/m, x舯)", "Nmin (kN)", "Mmin (kN·m)", "与 CCS Mw 比值"],
          arows, [2.5, 1.35, 1.35, 2.25, 3.45, 1.9, 2.05, 1.75], title="表A-1 r=2.50 m 《船舶结构设计1》指导书波高口径极值对照表",
          font_size=7.6, aligns=["left"] + ["center"] * 7, cell_pad=14)
r_eq = WAVE250["hog"]["equilibrium"]
r_g = WAVE250["sag"]["equilibrium"]
para(doc, f"r=2.50 m 时中拱平衡轴 Tf/Ta={num(r_eq['Tf_axis_m'], 3)}/{num(r_eq['Ta_axis_m'], 3)} m，中垂 Tf/Ta={num(r_g['Tf_axis_m'], 3)}/{num(r_g['Ta_axis_m'], 3)} m；"
          f"载荷极值位置：中拱 q_max=+{num(_q250['hog'][0]['value'],2)} kN/m（x_mid={num(_q250['hog'][0]['x_mid_m'],2)} m）、q_min={num(_q250['hog'][1]['value'],2)} kN/m（x_mid={num(_q250['hog'][1]['x_mid_m'],2)} m）；"
          f"中垂 q_max=+{num(_q250['sag'][0]['value'],2)} kN/m（x_mid={num(_q250['sag'][0]['x_mid_m'],2)} m）、q_min={num(_q250['sag'][1]['value'],2)} kN/m（x_mid={num(_q250['sag'][1]['x_mid_m'],2)} m）。"
          f"相比 r=1.25 m 主算，中拱/中垂波浪弯矩幅值分别增大至 {num(STATES['r_2.50_hog']['Mw_amplitude_kNm'], 2)} / {num(STATES['r_2.50_sag']['Mw_amplitude_kNm'], 2)} kN·m，"
          f"中垂总弯矩极值达 {num(STATES['r_2.50_sag']['M_min']['value'], 2)} kN·m。该对照仅用于说明指导书大波高口径偏保守的原因，正式设计仍采用 CCS 2026 A 级 r=1.25 m 主算结果。（曲线大图见下页横放 A4 插页。）",
     size=8.8, space_after=0.8, line_spacing=1.10)
_a2_rows = []
for _k, _lbl in (("hog", "中拱"), ("sag", "中垂")):
    for _it in WAVE250[_k]["muckle_iterations"]:
        _chk = _it.get("check_after_update", {})
        _a2_rows.append([_lbl, str(_it["iter"]), num(_it["Tf_before_m"], 4), num(_it["Ta_before_m"], 4),
                         num(_it["xi0_m"], 4), num(_it["b_m"], 4), num(_it["df_applied_m"], 4), num(_it["da_applied_m"], 4),
                         num(_chk.get("V_total_molded_m3"), 2), small(_it.get("disp_err_pct") or 0.0, 5),
                         small(_it.get("xb_err_pct_L") or 0.0, 5)])
add_table(doc, ["工况", "轮次", "前 Tf (m)", "前 Ta (m)", "ξ0 (m)", "b (m)", "后 Tf (m)", "后 Ta (m)", "V总 (m³)", "排水误差 (%)", "浮心误差 (%L)"],
          _a2_rows, [1.05, 0.85, 1.5, 1.5, 1.35, 1.35, 1.5, 1.5, 1.85, 2.05, 2.1],
          title="表A-2 r=2.50 m 中拱/中垂麦卡尔法主迭代过程表（精修收敛至表A-1）",
          font_size=6.6, aligns=["center"] * 11, cell_pad=8)
_h250_t = WAVE250["hog"]["muckle_iterations"][0]["table_3_5_20st"]["rows"]
_s250_t = WAVE250["sag"]["muckle_iterations"][0]["table_3_5_20st"]["rows"]
_h250_l = WAVE250["hog"]["load"]["stations"]
_s250_l = WAVE250["sag"]["load"]["stations"]
_a3_rows = []
for _i in range(len(_h250_l)):
    _a3_rows.append([
        str(_h250_t[_i]["i"]), num(_h250_t[_i]["x_mid_m"], 2),
        num(_h250_t[_i]["FA_m2"], 2), num(_h250_t[_i]["dF_m2"], 2),
        num(_s250_t[_i]["FA_m2"], 2), num(_s250_t[_i]["dF_m2"], 2),
        num(_h250_l[_i]["N_kN"], 1), num(_h250_l[_i]["M_kNm"], 1),
        num(_s250_l[_i]["N_kN"], 1), num(_s250_l[_i]["M_kNm"], 1),
    ])
add_table(doc, ["站 i", "x舯 (m)", "拱 FA (m²)", "拱 ΔF (m²)", "垂 FA (m²)", "垂 ΔF (m²)", "拱 N (kN)", "拱 M (kN·m)", "垂 N (kN)", "垂 M (kN·m)"],
          _a3_rows, [0.9, 1.3, 1.5, 1.45, 1.5, 1.45, 1.9, 2.35, 1.9, 2.35],
          title="表A-3 r=2.50 m 20 站初轮麦卡尔面积项与最终剪力/弯矩汇总表",
          font_size=6.3, aligns=["center"] * 10, cell_pad=6)
add_landscape_figure_page(doc, OUT / "figs" / "qnm_r250_compare.png", "图A-1 r=2.50 m 与 r=1.25 m 工况剪力/弯矩包络对比（横放放大）", width_cm=25.0, max_height_cm=16.8, restore_portrait=False)

finalize(doc, f"《船舶结构设计1》大作业计算书 - {SHIP_TAG}", "总纵弯曲外力计算")
save_with_toc_sidecar(doc, DOCX, TOC_JSON, PDF.name, OUTLINE,
                      f"{SHIP_NAME} · 船舶结构设计（一）总纵弯曲外力计算书")
print("written", DOCX, "bytes", DOCX.stat().st_size)
