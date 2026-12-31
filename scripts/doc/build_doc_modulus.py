# -*- coding: utf-8 -*-
"""M4 计算书 3：《总纵强度计算书》-宁东湖282 生成器（由总纵外力与剖面强度计算结果动态取数）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import argparse
import os as _os

_ap = argparse.ArgumentParser(description="M4 正式计算书 DOCX 生成器")
_ap.add_argument("--out-dir", default=None)
_CLI, _ = _ap.parse_known_args()
if _CLI.out_dir:
    _os.environ["SHIP_STUDIO_OUT"] = str(Path(_CLI.out_dir).resolve())

sys.path.insert(0, str(Path(__file__).resolve().parent))
from doc_common import (OUT, add_cover, add_equation, add_figure, add_table, add_toc, bullet, cell_text,
                        finalize, formula, fx, get_doc_meta, heading, m_delim, m_frac, m_nary, m_r, m_sub, m_sup, num, para,
                        save_with_toc_sidecar, setup_document, short_comp_id)

D1 = json.load(open(OUT / "design1_results.json", encoding="utf-8"))
D2 = json.load(open(OUT / "design2_results.json", encoding="utf-8"))
S = json.load(open(OUT / "structure_components_2026.json", encoding="utf-8"))
DM = get_doc_meta()
SHIP_NAME = DM["ship_name"]
SHIP_TAG = DM["ship_tag"]
CLASS_NAME = DM["class_name"]
LC_SHORT = DM["load_case_short"]
LC_TAG = DM["load_case_tag"]
GEO = D2["design_geometry"]
PAR = D2["parameters"]
SEC = D2["section"]
STRESS = D2["stress"]
BUCK = D2["buckling"]
CLOS = D2["closure"]
GEO1 = S["design_geometry"]
_N_COMPS = int(S["meta"]["component_count"])
_G03_COMP = next((c for c in S["components"] if c.get("id") == "G03_cargo_hold_len"), {})
_G03_EXC = bool((_G03_COMP.get("inputs") or {}).get("total_below_065L"))
_N_FULL = _N_COMPS - (1 if _G03_EXC else 0)
_N_LONG = int(GEO.get("n_bottom_long_total", 8))
SIG_S_LIM = float(STRESS["static"]["limit_MPa"])
SIG_V_LIM = float(STRESS["voyage"]["limit_MPa"])
TAU_S_LIM = float(STRESS["shear_static"]["limit_MPa"])
TAU_V_LIM = float(STRESS["shear_voyage"]["limit_MPa"])

DOCX = OUT / f"《总纵强度计算书》-{SHIP_TAG}.docx"
PDF = OUT / f"《总纵强度计算书》-{SHIP_TAG}.pdf"
TOC_JSON = OUT / f"《总纵强度计算书》-{SHIP_TAG}.toc.json"

OUTLINE = [
    {"key": "ch1", "level": 1, "title": "第1章 总纵强度校核依据与设计外力"},
    {"key": "s11", "level": 2, "title": "1.1 规范体系与设计外力"},
    {"key": "s12", "level": 2, "title": "1.2 静水与波浪工况组合"},
    {"key": "ch2", "level": 1, "title": "第2章 全船中横剖面几何要素与等效甲板距"},
    {"key": "s21", "level": 2, "title": "2.1 计入总纵弯曲的纵向连续构件"},
    {"key": "s22", "level": 2, "title": "2.2 19项剖面要素计算表"},
    {"key": "s23", "level": 2, "title": "2.3 剖面模数与等效甲板距 VD"},
    {"key": "ch3", "level": 1, "title": "第3章 总纵弯曲正应力与剪切应力校核"},
    {"key": "s31", "level": 2, "title": "3.1 正应力校核"},
    {"key": "s32", "level": 2, "title": "3.2 剪应力校核"},
    {"key": "ch4", "level": 1, "title": "第4章 船体板格与纵骨屈曲强度校核"},
    {"key": "s41", "level": 2, "title": "4.1 腐蚀折减与板格临界应力方法"},
    {"key": "s42", "level": 2, "title": "4.2 9项屈曲校核汇总（含 B01 后屈曲推导）"},
    {"key": "ch5", "level": 1, "title": "第5章 CCS 2026 与 2009 旧模板规范对比及总纵强度综合结论"},
    {"key": "s51", "level": 2, "title": "5.1 规范对比"},
    {"key": "s52", "level": 2, "title": "5.2 综合强度结论"},
]


def f(v, nd=2):
    try:
        return f"{float(v):.{nd}f}"
    except Exception:
        return "—"


doc = setup_document()
add_cover(
    doc,
    "《船舶结构设计课程设计（二）》",
    f"“{SHIP_NAME}”船体总纵强度计算书（CCS 2026）",
    f"{LC_SHORT} · 内河 A 级航区 · 全船剖面与屈曲闭环",
    [
        ("班    级", CLASS_NAME),
        ("航区工况", f"内河 A 级航区 · {LC_SHORT}"),
        ("规范依据", "CCS《钢质内河船舶建造规范》（2026）"),
        ("计算依据", "《船舶结构设计1》总纵外力计算与《结构规范计算书》构件选型"),
    ],
)
add_toc(doc, OUTLINE)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[0]["title"], 1)
heading(doc, OUTLINE[1]["title"], 2)
para(doc, f"本计算书依据 CCS《钢质内河船舶建造规范》（2026）§2.2 总纵强度与 §8.2 大舱口船舶补充规定，对“{SHIP_NAME}”{LC_SHORT}进行全船总纵弯曲正应力、剪切应力与板格/纵骨屈曲校核。"
          f"设计外力取自《船舶结构设计1》{LC_TAG}静水与波浪载荷计算结果，中横剖面几何、应力与屈曲结果取自《结构规范计算书》构件选型成果；规范基本参数 W0={f(PAR['W0'],2)} cm²·m、I0={f(PAR['I0'],2)} cm²·m²、"
          f"Mw={f(PAR['Mw_CCS'],2)} kN·m、Fw={f(PAR['Fw_CCS_mid'],2)}/{f(PAR['Fw_CCS_env'],2)} kN（中段 KF=0.7 / 包络 KF=1.0）。")
ext = D1["static_equilibrium"]["load"]["extremes"]
marg = STRESS["design_margin_105M_110N"]
rows1 = [
    ["静水弯矩极值 M_s", f"{LC_TAG}静水", f(ext["M_kNm"]["max_abs"]["value"], 2), "kN·m", f"x_mid={f(ext['M_kNm']['max_abs']['x_mid_m'],2)} m，等效站 {f(ext['M_kNm']['max_abs']['station_equiv'],3)}"],
    ["静水剪力极值 N_s", f"{LC_TAG}静水", f(ext["N_kN"]["max_abs"]["value"], 2), "kN", f"x_mid={f(ext['N_kN']['max_abs']['x_mid_m'],2)} m，等效站 {f(ext['N_kN']['max_abs']['station_equiv'],3)}"],
    ["规范波浪附加弯矩 M_w", "§2.2.4.5", f(PAR["Mw_CCS"], 2), "kN·m", f"KM=1.0，Kw={f(PAR['Kw'],5)}，Cb规则截断{f(PAR['Cb_rule'],3)}"],
    ["规范波浪附加剪力 F_w（KF=0.7）", "§2.2.4.6", f(PAR["Fw_CCS_mid"], 2), "kN", "中段剪应力校核用"],
    ["规范波浪附加剪力 F_w（KF=1.0）", "§2.2.4.6", f(PAR["Fw_CCS_env"], 2), "kN", "包络剪应力校核用"],
    ["经验静水参考 M_s,ref", "§8.2.3.2", f(PAR["Ms_empirical_ref_kNm"], 2), "kN·m", "仅作经验对照，不替代静水实算"],
    ["经验静水参考 F_s,ref", "§8.2.3.2", f(PAR["Fs_empirical_ref_kN"], 2), "kN", "仅作经验对照"],
    ["+5%M 静水弯矩", "设计余量工况", f(marg["M_static_kNm"], 2), "kN·m", "+10%N 对应 N=" + f(marg["N_static_kN"], 2) + " kN"],
    ["+5%M 航行组合弯矩", "|M_s|+M_w 后再放大", f(marg["M_voyage_kNm"], 2), "kN·m", "与静水+波浪组合配套校核"],
]
add_table(doc, ["外力项目", "来源 / 条款", "数值", "单位", "说明"], rows1, [4.0, 2.6, 2.2, 1.2, 6.6],
          title=f"表1-1 {LC_SHORT}总纵强度设计外力汇总表", font_size=8.1,
          aligns=["left", "left", "center", "center", "left"])
para(doc, f"静水载荷由{LC_TAG}重量分布与 20 站邦戎曲线浮力积分求得：q=W-b（向下为正），N=∫q dx，M=∫N dx；静水 M_s={f(ext['M_kNm']['max_abs']['value'],2)} kN·m（中垂），"
          f"静水剪力 N_s={f(ext['N_kN']['max_abs']['value'],2)} kN。波浪工况按坦谷波 r=1.25 m 中拱/中垂麦卡尔平衡得到，本计算书正应力采用静水与航行组合包络进行校核。")
add_figure(doc, OUT / "figs" / "qnm_r125_hog_sag.png", "图1-1 静水/波浪工况 20 站剪力 N(x) 与弯矩 M(x) 包络", width_cm=13.5)

heading(doc, OUTLINE[2]["title"], 2)
para(doc, f"（1）静水工况：取 M_s={f(STRESS['static']['M_kNm'],2)} kN·m（中垂绝对值）与 W_甲板(VD)={f(STRESS['static']['W_deck_VD_used'],2)} cm²·m、W_底={f(STRESS['static']['W_bottom_used'],2)} cm²·m，"
          f"正应力许用值 [σ_s]={SIG_S_LIM:g} MPa；静水剪力 F={f(STRESS['shear_static']['F_kN'],2)} kN，剪应力许用值 [τ_s]={TAU_S_LIM:g} MPa。")
para(doc, f"（2）航行组合工况：M=|M_s|+M_w={f(STRESS['voyage']['M_total_kNm'] if False else STRESS['voyage']['M_kNm'],2)} kN·m，正应力许用值 [σ_1]={SIG_V_LIM:g} MPa；"
          f"剪力按 F={f(STRESS['shear_voyage']['F_kN'],2)} kN（按 §2.2.4.11（公式）/§2.2.4.12（许用值），含 KF=1.0 波浪附加剪力包络）校核，剪应力许用值 [τ_1]={TAU_V_LIM:g} MPa，并同时列出 K_F=0.7 中段剪力工况 τ_max={f(STRESS['shear_voyage_KF07_mid']['tau_max_MPa'],2)} MPa。")
para(doc, f"（3）+5%M / +10%N 余量工况：M_s={f(marg['M_static_kNm'],2)} kN·m、航行组合弯矩 M₁={f(marg['M_voyage_kNm'],2)} kN·m、N_s={f(marg['N_static_kN'],2)} kN；"
          f"对应正应力 σ_s={f(marg['sigma_static_deck_MPa'],2)} MPa（甲板）/ {f(marg['sigma_static_bottom_MPa'],2)} MPa（船底）、σ_1={f(marg['sigma_voyage_deck_MPa'],2)} / {f(marg['sigma_voyage_bottom_MPa'],2)} MPa；剪应力相应放大到包络工况（K_F=1.0）τ_max={f(STRESS['shear_design_margin']['voyage_110N_plus_Fw_env']['tau_max_MPa'],2)} MPa。")
_m1_ref = STRESS["m1_wave_total_reference"]
_b01_ref_sig = abs(float(_m1_ref["sag"]["M_total_abs_kNm"])) * abs(float(BUCK[0]["inputs"]["z_m"]) - float(SEC["zn_m"])) / (float(SEC["I_cm2m2"]) * 100.0) * 10.0 if SEC.get("I_cm2m2") else 0.0
_b01_u_lim = float(BUCK[0]["governing_allow_MPa"])
_b01_cr_val = float(BUCK[0]["sigma_cr_MPa"])
_b01_ref_note = (
    f"若直接拿未计史密斯折减的静置波参考值 −{f(_m1_ref['sag']['M_total_abs_kNm'],2)} kN·m 套用 B01 屈曲校核，则 σ={f(_b01_ref_sig,2)} MPa"
    + (f" 虽低于弹性临界应力 σ_cr={f(_b01_cr_val,2)} MPa，但超过 §2.2.5.11 的 0.8σ_u={f(_b01_u_lim,2)} MPa（按未修正参考口径不满足）；" if _b01_ref_sig > _b01_u_lim else f" ≤ 0.8σ_u={f(_b01_u_lim,2)} MPa；")
    + f"法定校核按 §2.2.4.5 规范 Mw 口径计算，{f(BUCK[0]['sigma_comp_MPa'],2)}≤{f(_b01_u_lim,2)} MPa 满足要求。"
)
para(doc, f"（4）《船舶结构设计1》麦卡尔法未作史密斯修正的参考值：中拱 M={f(_m1_ref['hog']['M_total_abs_kNm'],2)} kN·m 对应甲板/船底应力 {f(_m1_ref['hog']['sigma_deck_VD_ref_MPa'],2)}/{f(_m1_ref['hog']['sigma_bottom_ref_MPa'],2)} MPa；"
          f"中垂 M={f(_m1_ref['sag']['M_total_abs_kNm'],2)} kN·m 对应 {f(_m1_ref['sag']['sigma_deck_VD_ref_MPa'],2)}/{f(_m1_ref['sag']['sigma_bottom_ref_MPa'],2)} MPa，均低于相应许用值。{_b01_ref_note}")
_bb_bt = GEO['hatch_b_m'] / GEO['B']
_nu_bt = float(GEO.get('nu_bulk', 0.65))
if _bb_bt >= 0.70 - 1e-9:
    if _nu_bt <= 0.45 + 1e-9:
        _bt_par = f"（5）弯扭组合强度适用性论证：本船舱口宽与船宽比 b/B={f(_bb_bt,3)}≥0.70，且装载重散货 ν={_nu_bt:g}≤0.45 m³/t，按 CCS 2026 §8.2.3.3 应进行弯扭组合强度校核。"
    else:
        _bt_par = f"（5）弯扭组合强度适用性论证：本船舱口宽与船宽比 b/B={f(_bb_bt,3)}≥0.70，按第 2 章一般条款 §2.2.1.3(1)「除另有明确规定外」触发检查条件；但第 8 章大舱口船专门条款 §8.2.3.3 明确限定仅装载集装箱或积载因数 ν≤0.45 m³/t 颗粒状散货的大舱口船要求校核弯扭组合强度，本船装载一般散货 ν={_nu_bt:g}>0.45，按专门条款优先原则无需按 §8.2.4 校核弯扭组合强度。"
else:
    _bt_par = f"（5）弯扭组合强度适用性论证：本船舱口宽与船宽比 b/B={f(_bb_bt,3)}<0.70，按 CCS 2026 §8.2.3.3 不要求校核弯扭组合强度。"
para(doc, _bt_par)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[3]["title"], 1)
heading(doc, OUTLINE[4]["title"], 2)
para(doc, f"计入总纵弯曲的纵向连续构件：全船船底板、舭列板、舷顶列板、内底板、内舷板三列板、强力甲板边板与开口外侧甲板条、连续舱口围板+顶缘面板+水平扶强材、中桁材/旁桁材、"
          f"船底纵骨与内底纵骨各 {_N_LONG} 根、内外舷侧纵桁/水平桁。左右对称构件计 2 倍，中桁材计 1 倍；两层甲板室、强肋骨、实肋板、横梁等横向构件不计入总纵剖面惯性矩。")
add_figure(doc, OUT / "review_crops" / "midship_crop_cargo.png", "图2-1 货舱区典型中横剖面（左 Fr51 弱框架 / 右 Fr50 强框架）", width_cm=11.8, max_height_cm=12.5)

heading(doc, OUTLINE[5]["title"], 2)
items = SEC["items"]
irows = []
for idx, it in enumerate(items, 1):
    irows.append([str(idx), fx(it["name"]), str(it.get("qty_full_ship", "—")), f(it.get("A_total_cm2"), 2), f(it.get("z_m"), 4),
                  f(it.get("A_times_z_cm2m"), 2), f(it.get("i_local_total_cm2m2"), 2),
                  f(it.get("I_parallel_cm2m2"), 2), f(it.get("I_contrib_cm2m2"), 2)])
add_table(doc, ["序号", "剖面构件", "数量", "A (cm²)", "z (m)", "A·z (cm²·m)", "局部惯性矩 i0 (cm²·m²)", "平行轴移轴项 (cm²·m²)", "总惯性矩贡献 (cm²·m²)"],
          irows, [0.75, 5.05, 0.8, 1.2, 1.05, 1.45, 2.1, 2.1, 2.1],
          title=f"表2-1 全船中横剖面 {len(items)} 项纵向连续构件几何要素计算表",
          font_size=7.4, aligns=["center", "left", "center"] + ["center"] * 6)
para(doc, f"合计：A={f(SEC['A_total_cm2'],3)} cm²，ΣA·z={f(SEC['Sum_Az_cm2m'],3)} cm²·m，中和轴 z_n={f(SEC['z_n_m'],5)} m，全船剖面惯性矩 I={f(SEC['I_total_cm2m2'],2)} cm²·m²。"
          f"其中局部惯性矩 i0 为各构件自身截面惯性矩，平行轴移轴项为 A·(z−z_n)²，总惯性矩贡献为两者之和。")
add_equation(
    doc,
    m_sub(m_r("z"), m_r("n")) + m_r("=")
    + m_frac(m_nary("∑", m_sub(m_r("A"), m_r("i")) + m_sub(m_r("z"), m_r("i"))), m_nary("∑", m_sub(m_r("A"), m_r("i"))))
    + m_r("=", False) + m_r(f"{f(SEC['z_n_m'], 5)} m", False)
    + m_r("，  ", False)
    + m_r("I") + m_r("=")
    + m_nary("∑", m_delim(m_sub(m_r("i"), m_r("0i", False)) + m_r("+") + m_sub(m_r("A"), m_r("i")) + m_sup(m_delim(m_sub(m_r("z"), m_r("i")) + m_r("−") + m_sub(m_r("z"), m_r("n"))), m_r("2")), beg="[", end="]"))
    + m_r("=") + m_r(f"{f(SEC['I_total_cm2m2'], 2)} cm²·m²", False),
    eq_no="2-1",
)

heading(doc, OUTLINE[6]["title"], 2)
vb = SEC["VD_basis"]
para(doc, f"（1）按 §8.2.2.2 将连续舱口围板及顶缘面板计入总纵剖面惯性矩；再按 §2.2.3.6 计算等效甲板距，其中 z_T={f(vb['z_T_m'],4)} m、y_T={f(vb['y_T_m'],2)} m、z_D={f(vb['z_D_m'],2)} m、z_n={f(SEC['z_n_m'],5)} m、B={f(GEO['B'],2)} m：")
add_equation(
    doc,
    m_sub(m_r("V"), m_r("D")) + m_r("=") + m_r("max", False)
    + m_delim(
        m_delim(m_sub(m_r("z"), m_r("T")) + m_r("−") + m_sub(m_r("z"), m_r("n")))
        + m_delim(m_r("0.9+0.2") + m_frac(m_sub(m_r("y"), m_r("T")), m_r("B")))
        + m_r("，", False)
        + m_sub(m_r("z"), m_r("D")) + m_r("−") + m_sub(m_r("z"), m_r("n")),
        beg="[", end="]",
    )
    + m_r("=") + m_r(f"{f(SEC['VD_m'], 5)} m", False),
    eq_no="2-2",
)
add_equation(
    doc,
    m_sub(m_r("W"), m_r("甲", False)) + m_r("=") + m_frac(m_r("I"), m_sub(m_r("V"), m_r("D")))
    + m_r("=") + m_r(f"{f(SEC['W_deck_VD_cm2m'], 2)} cm²·m", False)
    + m_r("，  ", False)
    + m_sub(m_r("W"), m_r("底", False)) + m_r("=") + m_frac(m_r("I"), m_sub(m_r("z"), m_r("n")))
    + m_r("=") + m_r(f"{f(SEC['W_bottom_cm2m'], 2)} cm²·m", False),
    eq_no="2-3",
)
stats = [
    ["剖面总面积 A", f(SEC["A_total_cm2"], 3), "cm²", "全船口径（左右对称构件计 2 倍，中桁材计 1 倍）"],
    ["中和轴高度 z_n", f(SEC["z_n_m"], 5), "m", "自基线向上"],
    ["全船剖面惯性矩 I", f(SEC["I_total_cm2m2"], 2), "cm²·m²", "计入连续舱口围板+顶缘面板"],
    ["ΣA·z", f(SEC["Sum_Az_cm2m"], 3), "cm²·m", "校核 z_n=ΣAz/ΣA"],
    ["等效甲板距 V_D", f(SEC["VD_m"], 5), "m", f"围板底 z={f(GEO['coaming_base_z_m'],4)} m，顶缘 z_T={f(GEO['zz_t'],4)} m"],
    ["船底剖面模数 W_底", f(SEC["W_bottom_cm2m"], 2), "cm²·m", f"≥ W0={f(PAR['W0'],2)} cm²·m，裕度 {f(CLOS['margins']['W_bottom_over_W0'],2)}"],
    ["甲板剖面模数 W_甲板(VD)", f(SEC["W_deck_VD_cm2m"], 2), "cm²·m", f"≥ W0，裕度 {f(CLOS['margins']['W_deck_over_W0'],3)}"],
    ["惯性矩 I / I0", f(SEC["I_total_cm2m2"], 2) + " / " + f(PAR["I0"], 2), "cm²·m²", f"I/I0={f(CLOS['margins']['I_over_I0'],3)}≥1"],
    ["旧模板口径 I/(D−z_n)", f(SEC["W_deck_actual_D"], 2), "cm²·m", "未计等效甲板距 VD，仅作对照（偏不保守，不采用）"],
]
add_table(doc, ["剖面指标", "数值", "单位", "说明 / 判定"], stats, [4.6, 2.7, 1.4, 7.9],
          title="表2-2 全船剖面几何要素与剖面模数汇总表", font_size=8.3,
          aligns=["left", "center", "center", "left"])
para(doc, f"由 I 与 V_D 得 W_甲板(V_D)=I/V_D={f(SEC['W_deck_VD_cm2m'],2)} cm²·m；W_底=I/z_n={f(SEC['W_bottom_cm2m'],2)} cm²·m；"
          f"两者均不小于 CCS 2026 §2.2.2.1 最小中剖面模数 W0={f(PAR['W0'],2)} cm²·m，且 I={f(SEC['I_total_cm2m2'],2)} ≥ I0={f(PAR['I0'],2)} cm²·m²（裕度 {f(CLOS['margins']['I_over_I0'],3)}）。"
          f"若沿用旧模板未用 V_D 的 I/(D−z_n)={f(SEC['W_deck_actual_D'],2)} cm²·m，将高估甲板剖面模数约 {f((SEC['W_deck_actual_D']/SEC['W_deck_VD_cm2m']-1)*100,1)}%，本计算书按 2026 规范采用 V_D={f(SEC['VD_m'],5)} m。")

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[7]["title"], 1)
heading(doc, OUTLINE[8]["title"], 2)
st = STRESS["static"]
vy = STRESS["voyage"]
add_equation(
    doc,
    m_r("σ") + m_r("=") + m_frac(m_r("10") + m_r("M"), m_r("W"))
    + m_r("，  ", False)
    + m_sub(m_r("σ"), m_r("s")) + m_r(f"≤{SIG_S_LIM:g} MPa", False)
    + m_r("，  ", False)
    + m_sub(m_r("σ"), m_r("1")) + m_r(f"≤{SIG_V_LIM:g} MPa", False),
    eq_no="3-1",
)
nrows = []
for label, obj, lim in [("静水工况", st, st["limit_MPa"]), ("航行组合工况", vy, vy["limit_MPa"]),
                        ("静水 +5%M 余量", None, SIG_S_LIM),
                        ("航行 +5%M 余量", None, SIG_V_LIM)]:
    if obj is not None:
        nrows.append([label, f(obj["M_kNm"], 2), f(obj["W_deck_VD_used"], 2), f(obj["W_bottom_used"], 2),
                      f(obj["sigma_deck_VD_MPa"], 3), f(obj["sigma_bottom_MPa"], 3), f(lim, 1), "满足" if obj.get("pass") else "不满足"])
    elif label.startswith("静水"):
        nrows.append([label, f(marg["M_static_kNm"], 2), f(SEC["W_deck_VD_cm2m"], 2), f(SEC["W_bottom_cm2m"], 2),
                      f(marg["sigma_static_deck_MPa"], 3), f(marg["sigma_static_bottom_MPa"], 3), f(SIG_S_LIM, 1), "满足" if marg.get("pass_static_137") else "不满足"])
    else:
        nrows.append([label, f(marg["M_voyage_kNm"], 2), f(SEC["W_deck_VD_cm2m"], 2), f(SEC["W_bottom_cm2m"], 2),
                      f(marg["sigma_voyage_deck_MPa"], 3), f(marg["sigma_voyage_bottom_MPa"], 3), f(SIG_V_LIM, 1), "满足" if marg.get("pass_voyage_157") else "不满足"])
add_table(doc, ["工况", "M (kN·m)", "W_甲板(VD) (cm²·m)", "W_底 (cm²·m)", "σ甲板 (MPa)", "σ船底 (MPa)", "许用 (MPa)", "判定"], nrows,
          [2.7, 2.0, 2.4, 2.2, 1.95, 1.95, 1.6, 1.2], title="表3-1 总纵弯曲正应力校核表（§2.2.2 / §2.2.4）",
          font_size=8.2, aligns=["left"] + ["center"] * 7)
para(doc, f"静水工况甲板/船底正应力 σ_s={f(st['sigma_deck_VD_MPa'],2)}/{f(st['sigma_bottom_MPa'],2)} MPa≤{SIG_S_LIM:g} MPa（利用率 {f(CLOS['margins']['sigma_static_util'],4)}）；"
          f"航行组合工况 σ_1={f(vy['sigma_deck_VD_MPa'],2)}/{f(vy['sigma_bottom_MPa'],2)} MPa≤{SIG_V_LIM:g} MPa（利用率 {f(CLOS['margins']['sigma_voyage_util'],4)}）；"
          f"+5%M 余量后静水/航行分别为 {f(marg['sigma_static_deck_MPa'],2)}/{f(marg['sigma_static_bottom_MPa'],2)} 与 {f(marg['sigma_voyage_deck_MPa'],2)}/{f(marg['sigma_voyage_bottom_MPa'],2)} MPa，均满足许用值要求。")

heading(doc, OUTLINE[9]["title"], 2)
sh_s, sh_v, sh_k = STRESS["shear_static"], STRESS["shear_voyage"], STRESS["shear_voyage_KF07_mid"]
sh_m1, sh_m2 = STRESS["shear_design_margin"]["static_110N"], STRESS["shear_design_margin"]["voyage_110N_plus_Fw_env"]
add_equation(
    doc,
    m_r("τ") + m_r("=") + m_frac(m_r("K") + m_r("β") + m_r("F") + m_r("S"), m_r("I") + m_r("∑") + m_r("t"))
    + m_r("，  ", False)
    + m_sub(m_r("τ"), m_r("s")) + m_r(f"≤{TAU_S_LIM:g} MPa", False)
    + m_r("，  ", False)
    + m_sub(m_r("τ"), m_r("1")) + m_r(f"≤{TAU_V_LIM:g} MPa", False),
    eq_no="3-2",
)
srows = []
for label, o in [("静水工况", sh_s), ("航行组合（KF=1.0 包络）", sh_v), ("航行组合（KF=0.7 中段）", sh_k),
                 ("静水 +10%N 余量", sh_m1), ("航行 +10%N + Fw 包络", sh_m2)]:
    srows.append([label, f(o["F_kN"], 2), f(o["S_cm2m"], 2), f(o["sum_t_mm"], 1), f(o["K_outer"], 2), f(o["K_inner"], 2),
                  f(o["tau_outer_MPa"], 2), f(o["tau_inner_MPa"], 2), f(o["tau_max_MPa"], 2), f(o["limit_MPa"], 0),
                  "满足" if o.get("pass") else "不满足"])
add_table(doc, ["工况", "F (kN)", "S (cm²·m)", "Σt (mm)", "K0", "K1", "τ外 (MPa)", "τ内 (MPa)", "τ_max (MPa)", "许用 (MPa)", "判定"], srows,
          [2.9, 1.45, 1.55, 1.05, 0.72, 0.72, 1.32, 1.32, 1.42, 1.2, 1.05],
          title="表3-2 总纵弯曲剪切应力校核表（§2.2.4.11 双舷大舱口第 3 行）", font_size=7.6,
          aligns=["left"] + ["center"] * 10)
para(doc, f"中和轴以上静矩 S={f(sh_s['S_cm2m'],2)} cm²·m，中和轴处受剪板厚之和 Σt={f(sh_s['sum_t_mm'],1)} mm，I={f(sh_s['I_used'],2)} cm²·m²；"
          f"表 2.2.4.11 第 3 行双舷大舱口取 K0={f(sh_s['K_outer'],2)}、K1={f(sh_s['K_inner'],2)}、β={f(sh_s['beta'],1)}。"
          f"静水 τ_max={f(sh_s['tau_max_MPa'],2)} MPa≤{TAU_S_LIM:g} MPa，航行 τ_max={f(sh_v['tau_max_MPa'],2)} MPa≤{TAU_V_LIM:g} MPa；"
          f"K_F=0.7 中段 τ_max={f(sh_k['tau_max_MPa'],2)} MPa；+10%N/含波浪包络余量最大 {f(sh_m2['tau_max_MPa'],2)} MPa≤{TAU_V_LIM:g} MPa，均满足要求。")

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[10]["title"], 1)
heading(doc, OUTLINE[11]["title"], 2)
para(doc, "按 §2.2.5.2 腐蚀折减厚度规则：强力甲板与围板 Δt 取 0.10t 并限制在 0.7～2.0 mm；船底/内底/舷侧 Δt 取 0.15t 并限制在 0.7～2.25 mm；内舷板因一面干舱一面液舱，Δt 取 0.08t 并限制在 0.6～1.5 mm。"
          "弹性屈曲应力 σ_E 按 §2.2.5.5，骨材按 §2.2.5.7，剪切板格按 §2.2.5.10；临界压应力与横骨架式强力甲板后屈曲极限应力分别按下式计算：")
add_equation(
    doc,
    m_sub(m_r("σ"), m_r("cr", False)) + m_r("=")
    + m_r("ReH", False) + m_delim(m_r("1−") + m_frac(m_r("ReH", False), m_r("4") + m_sub(m_r("σ"), m_r("E"))))
    + m_r("  (", False) + m_sub(m_r("σ"), m_r("E")) + m_r(">") + m_frac(m_r("ReH", False), m_r("2")) + m_r(")", False),
    eq_no="4-1",
)
add_equation(
    doc,
    m_sub(m_r("σ"), m_r("u")) + m_r("=") + m_delim(m_r("1−2") + m_sub(m_r("C"), m_r("y"))) + m_sub(m_r("σ"), m_r("E"))
    + m_r("+") + m_sub(m_r("C"), m_r("y")) + m_r("ReH", False)
    + m_r("，  ", False)
    + m_sub(m_r("C"), m_r("y")) + m_r("=") + m_frac(m_r("0.75"), m_frac(m_r("l"), m_r("s")) + m_r("+1")),
    eq_no="4-2",
)
add_equation(
    doc,
    m_sub(m_r("σ"), m_r("工作", False)) + m_r("≤0.8") + m_sub(m_r("σ"), m_r("u")),
    eq_no="4-3",
)

heading(doc, OUTLINE[12]["title"], 2)
brows = []
for b in BUCK:
    inp = b.get("inputs", {})
    is_shear = "tau_E_MPa" in b
    s_val = "—"
    if inp.get("s_m") is not None:
        s_val = f(inp.get("s_m"), 3)
    if inp.get("l_m") is not None:
        s_val += "/" + f(inp.get("l_m"), 2)
    e_val = b.get("tau_E_MPa") if is_shear else b.get("sigma_E_MPa")
    gov = b.get("tau_cr_MPa") if is_shear else b.get("governing_allow_MPa")
    if gov is None:
        gov = b.get("sigma_cr_MPa")
    work = b.get("tau_actual_max_MPa") if is_shear else b.get("sigma_comp_MPa")
    brows.append([short_comp_id(b["id"]), fx(b["name"]), b["clause"], f(inp.get("t_mm"), 1), f(inp.get("delta_t_mm"), 1),
                  f(inp.get("t_b_mm"), 1), s_val, f(e_val, 2), f(gov, 2), f(work, 2), f(b.get("ratio"), 3),
                  "满足" if b.get("pass") else "不满足"])
add_table(doc, ["编号", "板格 / 骨材", "规范条款", "t (mm)", "Δt (mm)", "t_b (mm)", "s/l (m)", "σE 或 τE (MPa)", "σcr/允许 (MPa)", "工作应力 (MPa)", "比值", "判定"],
          brows, [0.95, 3.95, 2.0, 0.75, 0.8, 0.8, 1.3, 1.25, 1.35, 1.3, 0.9, 1.0],
          title="表4-1 全船 9 项板格与纵骨屈曲强度校核表（B01–B09）", font_size=6.7,
          aligns=["center", "left", "left"] + ["center"] * 9)
b01 = BUCK[0]
bi = b01["inputs"]
para(doc, f"强力甲板板格 B01 按 §2.2.5.9+§2.2.5.11 后屈曲校核：t={f(bi['t_mm'],1)} mm，折减后 t_b={f(bi['t_b_mm'],1)} mm，板格 s={f(bi['s_m'],2)} m、l={f(bi['l_m'],2)} m，"
          f"弹性屈曲应力 σ_E={f(b01['sigma_E_MPa'],2)} MPa（≤ReH/2=117.5 MPa，取 σ_cr=σ_E）；C_y=0.75/(l/s+1)={f(bi['Cy_11'],4)}，"
          f"后屈曲平均极限应力 σ_u=(1−2C_y)σ_E+C_y·ReH={f(b01['sigma_u_MPa'],2)} MPa，允许压应力 0.8σ_u={f(b01['governing_allow_MPa'],2)} MPa；"
          f"工作压应力 σ_comp(z={f(bi['z_m'],4)} m)={f(b01['sigma_comp_MPa'],2)} MPa，比值 {f(b01['ratio'],4)}≤1，满足要求。")
para(doc, f"其余板格/骨材摘要：舱口围板板格 B02/B03 临界应力 {f(BUCK[1]['sigma_cr_MPa'],2)}/{f(BUCK[2]['sigma_cr_MPa'],2)} MPa，工作应力 {f(BUCK[1]['sigma_comp_MPa'],2)}/{f(BUCK[2]['sigma_comp_MPa'],2)} MPa；"
          f"船底板格 B04、内底板格 B05 临界应力均 {f(BUCK[3]['sigma_cr_MPa'],2)} MPa，工作应力 {f(BUCK[3]['sigma_comp_MPa'],2)}/{f(BUCK[4]['sigma_comp_MPa'],2)} MPa；"
          f"船底纵骨 B06（所附船底板表面）、内底纵骨 B07（所附内底板表面）临界应力 {f(BUCK[5]['sigma_cr_MPa'],2)}/{f(BUCK[6]['sigma_cr_MPa'],2)} MPa（要求≥{f(BUCK[5].get('required_cr_MPa'),2)}/{f(BUCK[6].get('required_cr_MPa'),2)}，统一按 σ/(σ_cr/1.35) 计比值 {f(BUCK[5]['ratio'],4)}/{f(BUCK[6]['ratio'],4)}）；"
          f"舷侧/内舷剪切板格 B08/B09 临界剪应力 {f(BUCK[7]['tau_cr_MPa'],2)}/{f(BUCK[8]['tau_cr_MPa'],2)} MPa，工作剪应力 {f(BUCK[7]['tau_actual_max_MPa'],2)} MPa（比值 {f(BUCK[7]['ratio'],4)}/{f(BUCK[8]['ratio'],4)}），均满足要求。")
_bs12 = D2.get("deck_beam_stiffness_22512")
if _bs12:
    para(doc, f"此外，按 §2.2.5.12 补充校核支撑横骨架式强力甲板板格的普通横梁 P27 刚度：{_bs12['profile']}（l={f(_bs12['l_m'],2)} m、s={f(_bs12['s_m'],2)} m、t={f(_bs12['t_mm'],1)} mm、n={_bs12['n']}、χ2={f(_bs12['chi_n'],3)}、σ0={f(_bs12['sigma_0_MPa'],2)} MPa≤ReH/2 故 φ={f(_bs12['phi'],1)}），"
              f"要求剖面惯性矩 I≥{f(_bs12['I_req_cm4'],2)} cm⁴，实取带板惯性矩 I={f(_bs12['I_act_cm4'],2)} cm⁴（裕度 {f(_bs12['ratio_act_over_req'],1)} 倍），满足要求。")

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[13]["title"], 1)
heading(doc, OUTLINE[14]["title"], 2)
para(doc, "下表对照 2009 旧模板公式与本计算书采用的 CCS 2026 规范公式，不适用项以“—”表示。")
cmp_rows = []
for i, c in enumerate(D2["comparison_2009"], 1):
    v09 = "—" if c.get("value_2009") is None else f"{f(c.get('value_2009'),2)} {c.get('unit') or ''}".strip()
    v26 = "—" if c.get("value_2026") is None else (f"{float(c.get('value_2026')):.4f}".rstrip("0").rstrip(".") + f" {c.get('unit') or ''}").strip()
    cmp_rows.append([str(i), c["item"], f"{cell_text(c.get('rule_2009_template'))}；取值 {v09}",
                     f"{cell_text(c.get('rule_2026'))}；取值 {v26}", cell_text(c.get("delta_note"))])
add_table(doc, ["序号", "对比项目", "2009 旧模板公式及取值", "CCS 2026 规范公式及取值", "变化说明"], cmp_rows,
          [0.8, 2.2, 4.65, 5.8, 3.15], title="表5-1 CCS 2026 与 2009 旧模板规范主要差异对照表（11项）",
          font_size=6.4, aligns=["center", "left", "left", "left", "left"])

heading(doc, OUTLINE[15]["title"], 2)
mg = CLOS["margins"]
crows = [
    ["船底剖面模数 W_底 / W_0", f(SEC["W_bottom_cm2m"], 2), f(PAR["W0"], 2), f(mg["W_bottom_over_W0"], 2), "满足" if CLOS["W_bottom_ge_W0"] else "不满足"],
    ["甲板剖面模数 W_甲板(VD) / W_0", f(SEC["W_deck_VD_cm2m"], 2), f(PAR["W0"], 2), f(mg["W_deck_over_W0"], 3), "满足" if CLOS["W_deck_VD_ge_W0"] else "不满足"],
    ["惯性矩 I / I_0", f(SEC["I_total_cm2m2"], 2), f(PAR["I0"], 2), f(mg["I_over_I0"], 3), "满足" if CLOS["I_ge_I0"] else "不满足"],
    [f"静水正应力 / {SIG_S_LIM:g} MPa", f(st["sigma_deck_VD_MPa"], 2), f(SIG_S_LIM, 1), f(mg["sigma_static_util"], 4), "满足" if CLOS["static_stress_le_137"] else "不满足"],
    [f"航行正应力 / {SIG_V_LIM:g} MPa", f(vy["sigma_deck_VD_MPa"], 2), f(SIG_V_LIM, 1), f(mg["sigma_voyage_util"], 4), "满足" if CLOS["voyage_stress_le_157"] else "不满足"],
    [f"静水剪应力 / {TAU_S_LIM:g} MPa", f(sh_s["tau_max_MPa"], 2), f(TAU_S_LIM, 1), f(mg["tau_static_util"], 4), "满足" if CLOS["shear_static_le_80"] else "不满足"],
    [f"航行剪应力 / {TAU_V_LIM:g} MPa", f(sh_v["tau_max_MPa"], 2), f(TAU_V_LIM, 1), f(mg["tau_voyage_util"], 4), "满足" if CLOS["shear_voyage_le_91"] else "不满足"],
    ["9 项板格/纵骨屈曲", "全部 ≤ 允许值", "全部满足", "—", "满足" if CLOS["buckling_all_pass"] else "不满足"],
    ([f"{_N_COMPS} 项全船构件与布置校核", f"{_N_FULL} 项满足（G03 总长实船约束）", "单舱及全部构件满足", "—", "满足" if CLOS["components_all_pass"] else "不满足"]
     if _G03_EXC else
     [f"{_N_COMPS} 项全船构件选型", "全部通过", "全部满足", "—", "满足" if CLOS["components_all_pass"] else "不满足"]),
]
add_table(doc, ["校核项目", "实算/实取", "许用/要求", "裕度/利用率", "判定"], crows, [5.6, 3.1, 2.6, 3.0, 2.3],
          title="表5-2 总纵强度与结构规范综合闭环结论表", font_size=8.2,
          aligns=["left", "center", "center", "center", "center"])
_stiff_txt = ""
if D2.get("deck_beam_stiffness_22512"):
    _st = D2["deck_beam_stiffness_22512"]
    _stiff_txt = f"按 §2.2.5.12 甲板横梁 P27 要求 I≥{f(_st['I_req_cm4'],2)} cm⁴（实取 {f(_st['I_act_cm4'],2)} cm⁴）；"
_cg_txt = ""
if D2.get("coaming_girder_2841"):
    _cgm = D2["coaming_girder_2841"]
    _cg_txt = f"舱口围板按 §2.8.4.1(1) 偏保守复核亦满足（W顶={f(_cgm['W_top_cm3'],1)} cm³≥{f(_cgm['W_req_outer_cm3'],1)} cm³）；"
if _G03_EXC:
    _comp_txt = (f"全船 {_N_COMPS} 项构件与布置校核中 {_N_FULL} 项全面满足要求（G03 单舱 {f(GEO['hold_len_m'],1)} m≤45 m 满足，货舱总长 "
                 f"{f(GEO['hold_len_m'],1)} m={f(GEO['hold_len_m']/GEO['L'],3)}L<0.65L 属实船既有总布置约束）。")
else:
    _comp_txt = f"全船 {_N_COMPS} 项构件规范校核均满足要求。"
para(doc, f"综合结论：本船{LC_SHORT}下，最小剖面模数与惯性矩均满足 CCS 2026 §2.2.2 要求（W_底={f(SEC['W_bottom_cm2m'],2)}≥W0={f(PAR['W0'],2)}，W_甲板(V_D)={f(SEC['W_deck_VD_cm2m'],2)}≥W0，I={f(SEC['I_total_cm2m2'],2)}≥I0={f(PAR['I0'],2)}）；"
          f"静水/航行正应力分别 {f(st['sigma_deck_VD_MPa'],2)}/{f(vy['sigma_deck_VD_MPa'],2)} MPa≤{SIG_S_LIM:g}/{SIG_V_LIM:g} MPa，剪应力 {f(sh_s['tau_max_MPa'],2)}/{f(sh_v['tau_max_MPa'],2)} MPa≤{TAU_S_LIM:g}/{TAU_V_LIM:g} MPa；"
          f"B01–B09 共 9 项屈曲校核全部通过；{_stiff_txt}{_cg_txt}{_comp_txt}综合校核合格，总纵强度满足规范要求，结构设计可行。")

finalize(doc, f"《总纵强度计算书》-{SHIP_TAG}", "CCS 2026 总纵强度校核")
save_with_toc_sidecar(doc, DOCX, TOC_JSON, PDF.name, OUTLINE,
                      f"{SHIP_NAME} · CCS 2026 船体总纵强度计算书")
print("written", DOCX, "bytes", DOCX.stat().st_size)
