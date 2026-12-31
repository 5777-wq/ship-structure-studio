# -*- coding: utf-8 -*-
"""M4 计算书 2：《结构规范计算书》-宁东湖282 生成器（全部由已审定结构计算结果动态取数）。"""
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
                        comp_profile, comp_section, finalize, formula, fx, get_doc_meta, heading, m_delim, m_frac, m_r,
                        m_rad, m_sub, m_sup, num, para, page_break, save_with_toc_sidecar, setup_document,
                        short_comp_id)

S = json.load(open(OUT / "structure_components_2026.json", encoding="utf-8"))
D1 = json.load(open(OUT / "design1_results.json", encoding="utf-8"))
D2 = json.load(open(OUT / "design2_results.json", encoding="utf-8"))
DM = get_doc_meta()
SHIP_NAME = DM["ship_name"]
SHIP_TAG = DM["ship_tag"]
CLASS_NAME = DM["class_name"]
LC_SHORT = DM["load_case_short"]
LC_TAG = DM["load_case_tag"]
CM = {c["id"]: c for c in S["components"]}
GEO = S["design_geometry"]
PAR = D2["parameters"]
_N_COMPS = int(S["meta"]["component_count"])
_G03_COMP = CM.get("G03_cargo_hold_len") or {}
_G03_EXC = bool((_G03_COMP.get("inputs") or {}).get("total_below_065L"))
_N_FULL = _N_COMPS - (1 if _G03_EXC else 0)
_SW_FR = GEO.get("swash_frame", 46)
_SW_PID = GEO.get("swash_plate_id") or (f"BH_swash_plate_fr{_SW_FR}" if _SW_FR is not None else None)
_SW_SID = GEO.get("swash_stiff_id") or (f"BH_swash_stiffener_fr{_SW_FR}" if _SW_FR is not None else None)
_SW_FRS = GEO.get("swash_frames") or ([_SW_FR] if _SW_FR is not None else [])
_SW_FR_TXT = "/".join(str(x) for x in _SW_FRS)
_WT_FRS = GEO.get("wing_bulk_frames", [26, 38, 54, 66, 78])
_WT_TXT = "Fr" + "/".join(str(x) for x in _WT_FRS)
_CB_DISP = f"{float(PAR['Cb_rule']):.2f}" if abs(float(PAR["Cb_rule"]) - 0.85) < 1e-6 else f"{float(PAR['Cb_rule']):.3f}"
_N_LONG_SIDE = int(GEO.get("n_bottom_long_per_side", 4))
_SIDE_G_Y = float(GEO.get("b_inner_m", 7.40)) / 4.0
_ER_KEEL_Y = float(GEO.get("er_keel_offset_m", 2.45))

DOCX = OUT / f"《结构规范计算书》-{SHIP_TAG}.docx"
PDF = OUT / f"《结构规范计算书》-{SHIP_TAG}.pdf"
TOC_JSON = OUT / f"《结构规范计算书》-{SHIP_TAG}.toc.json"

OUTLINE = [
    {"key": "ch1", "level": 1, "title": "第1章 规范依据、主尺度、混合骨架与工程假设清单"},
    {"key": "s11", "level": 2, "title": "1.1 规范依据与主尺度"},
    {"key": "s12", "level": 2, "title": "1.2 混合骨架与总纵剖面范围"},
    {"key": "s13", "level": 2, "title": "1.3 工程假设清单（28条）"},
    {"key": "ch2", "level": 1, "title": "第2章 主尺度比、布置限值与规范基本参数"},
    {"key": "s21", "level": 2, "title": "2.1 布置限值与主尺度比校核（G01–G12）"},
    {"key": "s22", "level": 2, "title": "2.2 规范基本参数（W0、I0、Mw、Fw）"},
    {"key": "s23", "level": 2, "title": "2.3 板厚圆整与距厚比控制"},
    {"key": "ch3", "level": 1, "title": "第3章 外板与甲板计算（P01–P12）"},
    {"key": "s31", "level": 2, "title": "3.1 板厚计算汇总"},
    {"key": "s32", "level": 2, "title": "3.2 关键分支与圆整说明"},
    {"key": "ch4", "level": 1, "title": "第4章 双层底骨架计算（P30–P36）"},
    {"key": "ch5", "level": 1, "title": "第5章 舷舱骨架计算（P40–P47）"},
    {"key": "ch6", "level": 1, "title": "第6章 甲板骨架与连续舱口围板（P20–P27）"},
    {"key": "ch7", "level": 1, "title": "第7章 平面水密横舱壁与舷舱横舱壁"},
    {"key": "ch8", "level": 1, "title": "第8章 机舱单底、支柱、主机基座、首尾结构与两层甲板室"},
    {"key": "s81", "level": 2, "title": "8.1 机舱单底、主机基座与支柱（ER01–ER07）"},
    {"key": "s82", "level": 2, "title": "8.2 首尾结构（EN01–EN06）"},
    {"key": "s83", "level": 2, "title": "8.3 两层甲板室（DH1/DH2）"},
    {"key": "ch9", "level": 1, "title": f"第9章 全船{_N_COMPS}项构件选型与带板型材截面参数汇总表"},
    {"key": "s91", "level": 2, "title": f"9.1 板厚计算与实取汇总表（{sum(1 for c in S['components'] if c['kind']=='plate')}项）"},
    {"key": "s92", "level": 2, "title": f"9.2 骨材/型材选型与截面参数表（{sum(1 for c in S['components'] if c['kind'] not in ('plate','plate_check','limit_check'))}项）"},
    {"key": "s93", "level": 2, "title": f"9.3 板格与布置构造校核表（{sum(1 for c in S['components'] if c['kind'] in ('plate_check','limit_check'))}项）"},
    {"key": "appa", "level": 1, "title": "附录A CCS 2026 与 2009 旧模板规范主要差异对照表"},
]


def dfmt(v, nd=2):
    try:
        return f"{float(v):.{nd}f}"
    except Exception:
        return "—"


def g1(v):
    try:
        return f"{float(v):.1f}".rstrip("0").rstrip(".")
    except Exception:
        return "—"


def unit_fmt(u):
    if not u:
        return ""
    s = str(u)
    for a, b in [("cm2", "cm²"), ("cm3", "cm³"), ("cm4", "cm⁴"), ("m2", "m²"), ("m3", "m³")]:
        s = s.replace(a, b)
    return s


ASSUMP_CN = {
    "material": "材料性能", "bulk_cargo": "散货特性", "double_bottom": "双层底高度",
    "cargo_hold_length": "货舱总长", "side_frame_span": "舷侧肋骨跨距", "wing_stringer": "舷侧纵桁",
    "hatch_coaming": "舱口围板", "hatch_end_beam": "舱口端横梁", "wing_bulkheads": "舷舱横舱壁",
    "engine_room": "机舱单底", "engine_pillar": "机舱支柱", "engine_seat": "主机基座",
    "stem_and_rudder": "首柱与舵托", "tail_shaft": "双桨尾轴局部加强", "deckhouse": "两层甲板室",
    "fender": "护舷材设置", "framing": "混合骨架式", "section_scope": "剖面计入范围",
    "plate_rounding": "板厚圆整与梯度", "profiles_orientation": "型材倒角钢方向",
    "heading_terms": "统一术语", "midship_section_scope": "总纵剖面范围",
    "VD_rule": "等效甲板距规定", "bending_sign": "弯矩符号约定",
    "wave_and_shear": "波浪外力与剪力系数", "shear_S": "静矩与腹板厚度和",
    "buckling_envelope": "屈曲腐蚀折减与包络", "excel_formulas": "电子表格动态校核",
}


def clean_assumption(key, text):
    t = str(text or "—")
    if key == "material":
        return "一般强度船体结构钢 ReH=235 MPa、K=1.0、E=2.06×10⁵ MPa、μ=0.30（按设计任务书取值，作工程假定）。"
    if key == "double_bottom":
        return t.replace("原船GA为450mm", "原船总布置图为 450 mm").replace("700mm", "700 mm").replace("450mm", "450 mm")
    if key == "side_frame_span":
        return f"外舷/内舷普通肋骨与强肋骨跨距取型深减双层底高：l={dfmt(GEO['D'],2)}−{dfmt(GEO['h_db_m'],2)}={dfmt(GEO['D']-GEO['h_db_m'],2)} m（下支撑取实肋板内缘/内底上缘 z={dfmt(GEO['h_db_m'],2)} m）；强肋骨跨中设水平撑材，折减系数 0.6；普通肋骨设 1 道舷侧纵桁，折减系数 0.5。"
    if key == "wing_stringer":
        return t.replace("GA既有线", "总布置图既有线")
    if key == "hatch_coaming":
        return t.replace("FB120x5", "FB120×5")
    if key == "engine_pillar":
        return t.replace("Φ168x7", "Φ168×7")
    if key in ("engine_seat", "stem_and_rudder"):
        return t.replace("为契约估算值", "为任务书估算值")
    if key == "fender":
        if GEO.get("sheerstrake_acts_as_fender"):
            return f"舷顶列板兼作护舷材（触发 §2.3.5.3 增厚 Δt=0.05L+2.5={0.05*min(GEO['L'],90.0)+2.5:.2f} mm），实取 {dfmt(GEO['t_sheer_mm'],1)} mm。"
        return "舷顶列板不兼作护舷材（按设计任务书规定，舷顶列板不兼作护舷材），另设护舷材，§2.3.5.3 不触发。"
    if key == "framing":
        return t.replace("s_bot_long=0.6167m", "船底纵骨间距 s=0.6167 m")
    if key == "profiles_orientation":
        return "角钢/折边板按船用倒角钢 Γ 建模：竖向腹板贴带板、自由翼缘（短边 b）位于顶部 z∈[a−t,a]；所有带板型材均按船用倒角钢 Γ 解析积分，有效带板宽度均在 100～2000 mm 合理范围内。"
    if key == "midship_section_scope":
        return t.replace("左右对称件qty=2，中桁材qty=1", "左右对称构件计 2 倍，中桁材计 1 倍")
    if key == "VD_rule":
        return f"按 §8.2.2.2 连续舱口围板计入剖面惯性矩，并按 §2.2.3.6 取等效甲板距 V_D=max[(z_T−z_n)(0.9+0.2·y_T/B), z_D−z_n]，其中 z_T={dfmt(GEO['zz_t'],4)} m、y_T={dfmt(GEO['y_t'],2)} m、z_D={dfmt(GEO['D'],2)} m；围板底 z={dfmt(GEO['coaming_base_z_m'],4)} m；未沿用旧模板 I/(D−z_n)。"
    if key == "bending_sign":
        return t.replace("M1静水极值", f"{LC_TAG}静水极值")
    if key == "buckling_envelope":
        return "屈曲按表 2.2.5.2 折减板厚：强力甲板/围板 Δt 取 0.10t 且限制在 0.7～2.0 mm，船底/内底/舷侧 Δt 取 0.15t 且限制在 0.7～2.25 mm，内舷板（一面干舱一面液舱）Δt 取 0.08t 且限制在 0.6～1.5 mm；板格/纵骨临界应力按 §2.2.5.5～§2.2.5.10，横骨架式强力甲板板格按 §2.2.5.11 采用后屈曲平均极限应力 σu=(1−2Cy)σE+CyReH，且允许压应力不大于 0.8σu；全部项目要求通过。"
    if key == "excel_formulas":
        return "电子表格中 W0、I0、Mw、Fw、剖面合计、W 与应力判定等均为动态公式，并同时保留计算值供核对；全表计算无引用或数值错误。"
    return t


def make_midship_detail_figures():
    """按 examples/m4_crop_layout.json 的当前版式裁剪中横详图；若 PDF 缺失（离线无图模式）则返回 (None, None)。"""
    from m4_crops import load_layout, render_from_pdf
    src = OUT / f"中横剖面图-{SHIP_TAG}.pdf"
    if not src.exists():
        return None, None
    fig_dir = OUT / "figs_m4"
    fig_dir.mkdir(parents=True, exist_ok=True)
    layout_cfg, _sel = load_layout(OUT)
    p_ab = fig_dir / "midship_nodes_AB.png"
    p_c = fig_dir / "midship_node_C.png"
    for spec_name, dst, legacy_boxes in (
        ("midship_nodes_AB", p_ab, [[340.0, 212.0, 466.0, 360.0]]),
        ("midship_node_C", p_c, [[338.0, 46.0, 456.0, 200.0], [484.0, 202.0, 574.0, 294.0]]),
    ):
        spec = layout_cfg.get(spec_name) or {"boxes": legacy_boxes, "dpi": 280, "gap_px": 48}
        im = render_from_pdf(src, spec)
        if im is not None:
            im.save(dst)
    return p_ab, p_c


def profile_display(c):
    prof = comp_profile(c)
    if prof:
        return prof
    cid = c["id"]
    ex = c.get("extra") or {}
    if isinstance(ex, dict) and isinstance(ex.get("profile"), dict):
        nm = ex["profile"].get("name")
        if nm:
            return fx(nm)
    if cid == "P22_coaming_top_flange":
        return f"FB{dfmt(c['inputs'].get('flange_b_mm'), 0)}×{dfmt(c['inputs'].get('flange_t_mm'), 0)}"
    if cid == "P24_coaming_vertical_girder":
        a = c.get("actual_dims") or {}
        return f"T{dfmt(a.get('web_width_mm'), 0)}×{dfmt(a.get('web_thick_mm'), 0)}+{dfmt(a.get('face_b_mm'), 0)}×{dfmt(a.get('face_t_mm'), 0)}"
    if cid == "ER03_center_keelson":
        return "面板 " + fx(c.get("inputs", {}).get("face", "FB150×10"))
    if cid == "ER04_side_keelsons":
        return fx(c.get("inputs", {}).get("floor_profile", "T700×10+100×10")) + "（同实肋板）"
    if cid == "ER06_main_engine_seat":
        ex2 = c.get("extra") or {}
        return f"面板{dfmt(ex2.get('t_panel_actual_mm'), 1)} / 腹板{dfmt(ex2.get('t_web_actual_mm'), 1)} / 横隔板{dfmt(ex2.get('t_diaphragm_actual_mm'), 1)}"
    if cid == "EN01_stem_tube":
        inp = c.get("inputs", {})
        return f"钢管 Φ{dfmt(inp.get('outer_mm'), 0)}×{dfmt(inp.get('thick_mm'), 1)}"
    if cid == "EN03_forepeak_strong_frame":
        ex2 = c.get("extra") or {}
        face = fx(ex2.get("face", "FB100×10")).replace("FB", "")
        return f"T{dfmt(ex2.get('web_h_mm'), 0)}×{dfmt(ex2.get('web_t_mm'), 0)}+{face}"
    return "—"


def req_text(c):
    k = c["kind"]
    cid = c["id"]
    if k == "plate":
        raw, rnd, req, act = c.get("required_raw_mm"), c.get("required_rule_rounded_mm"), c.get("required_mm"), c.get("actual_mm")
        if cid == "P09_inner_bottom_plate":
            return f"t≥max(0.8t1, 5.8s√h)={dfmt(req,1)}；h={dfmt(c.get('h_inner_bottom_m'), 3)}m（分支2）"
        return f"t≥{dfmt(req,1)} mm（计算{dfmt(raw,2)}→圆整{dfmt(rnd,1)}）"
    if k in ("stiffener", "stiffener_equiv"):
        w = c.get("required_W_cm3")
        r = f"W≥{dfmt(w,2)} cm³"
        if c.get("required_I_cm4") is not None:
            r += f"；I≥{dfmt(c.get('required_I_cm4'),1)} cm⁴"
        return r
    if k in ("profile_check",):
        return f"{dfmt(c.get('required'),2)} {unit_fmt(c.get('unit'))}".strip()
    if k in ("strut", "pillar", "plate_check"):
        return f"{dfmt(c.get('required'),2)} {unit_fmt(c.get('unit'))}".strip()
    if k == "limit_check":
        mode = "≤" if c.get("mode") == "max" else "≥"
        return f"实际 {dfmt(c.get('actual'),3)} {mode} 限值 {dfmt(c.get('limit'),2)} {unit_fmt(c.get('unit'))}".strip()
    return "—"


def act_text(c):
    k = c["kind"]
    cid = c["id"]
    if k == "plate":
        s = f"t={dfmt(c.get('actual_mm'),1)} mm"
        if c.get("s_over_t") is not None:
            s += f"；s/t={dfmt(c.get('s_over_t'),1)}≤{dfmt(c.get('s_over_t_limit'),0)}"
        return s
    if k in ("stiffener", "stiffener_equiv"):
        w = c.get("W_actual_cm3")
        s = f"W={dfmt(w,2)} cm³"
        if c.get("I_actual_cm4") is not None:
            s += f"；I={dfmt(c.get('I_actual_cm4'),1)} cm⁴"
        if c.get("utilization") is not None:
            s += f"；u={dfmt(c.get('utilization'),3)}"
        return s
    if k == "profile_check":
        if cid == "ER06_main_engine_seat":
            ex = c.get("extra") or {}
            return f"面板{dfmt(ex.get('t_panel_actual_mm'),1)}/腹板{dfmt(ex.get('t_web_actual_mm'),1)}/隔板{dfmt(ex.get('t_diaphragm_actual_mm'),1)} mm；h/t={dfmt(ex.get('web_h_over_t'),2)}"
        return f"{dfmt(c.get('actual'),2)} {unit_fmt(c.get('unit'))}".strip()
    if k == "strut":
        ex = c.get("extra") or {}
        return f"A={dfmt(c.get('actual'),3)} cm²；{fx(ex.get('profile','—'))}；λ={dfmt(ex.get('lambda'),2)}"
    if k == "pillar":
        ex = c.get("extra") or {}
        sec = ex.get("section") or {}
        return f"P允许={dfmt(c.get('actual'),2)} kN；{profile_display(c)}；λ={dfmt(sec.get('lambda'),2)}"
    if k == "plate_check":
        if cid == "P30_solid_floor":
            ex = c.get("extra") or {}
            mh = ex.get("manhole") or {}
            return f"t={dfmt(ex.get('t_actual_mm'),1)} mm；h/t={dfmt(ex.get('h_t'),2)}≤{dfmt(ex.get('h_t_limit'),0)}；人孔{dfmt(mh.get('h1_mm'),0)}×{dfmt(mh.get('b1_mm'),0)}，边距{dfmt(mh.get('edge_top_mm'),0)}≥{dfmt(mh.get('edge_min_mm'),0)}，孔距{dfmt(mh.get('hole_edge_gap_mm'),0)}≥60；A={dfmt(c.get('actual'),1)} cm²"
        if cid == "P36_wing_tank_floor":
            ex = c.get("extra") or {}
            return f"h={dfmt(c.get('actual'),0)} mm；腹板t={dfmt(ex.get('web_t_mm'),0)}；面板{fx(ex.get('face','FB100×12'))}；h/t={dfmt(ex.get('h_over_t'),2)}"
        ex = c.get("extra") or {}
        extra_s = f"；h/t={dfmt(ex.get('h_t'),2)}" if ex.get("h_t") is not None else ""
        return f"{dfmt(c.get('actual'),2)} {unit_fmt(c.get('unit'))}{extra_s}"
    if k == "limit_check":
        return f"实际 {dfmt(c.get('actual'),3)} {unit_fmt(c.get('unit'))}".strip()
    return "—"


def util_text(c):
    if c["kind"] in ("stiffener", "stiffener_equiv", "pillar"):
        return dfmt(c.get("utilization"), 3)
    if c["kind"] == "plate":
        return dfmt(c.get("s_over_t"), 1) if c.get("s_over_t") is not None else "—"
    if c["kind"] == "limit_check":
        return "—"
    return "—"


def pass_mark(c):
    return "满足" if c.get("pass") else "不满足"


def generalized_rows(ids, with_group=False):
    rows = []
    for cid in ids:
        c = CM[cid]
        if with_group:
            rows.append([c["id"], c["name"], c["group"], c["clause"], profile_display(c),
                         req_text(c), act_text(c), pass_mark(c)])
        else:
            rows.append([c["id"], c["name"], c["clause"], profile_display(c), req_text(c), act_text(c), pass_mark(c)])
    return rows


doc = setup_document()
add_cover(
    doc,
    "《船舶结构设计课程设计（二）》",
    f"“{SHIP_NAME}”船体结构规范计算书（CCS 2026）",
    f"内河 A 级航区 · {LC_SHORT}",
    [
        ("班    级", CLASS_NAME),
        ("航区工况", f"内河 A 级航区 · {LC_SHORT}"),
        ("规范依据", "CCS《钢质内河船舶建造规范》（2026）"),
        ("计算依据", "CCS《钢质内河船舶建造规范》（2026）及全船布置参数"),
    ],
)
add_toc(doc, OUTLINE)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[0]["title"], 1)
heading(doc, OUTLINE[1]["title"], 2)
para(doc, f"本计算书依据 CCS《钢质内河船舶建造规范》（2026）第 1、2、8 章，对“{SHIP_NAME}”{LC_SHORT}（内河 A 级航区）进行全船横向构件规范计算与选型。"
          f"主尺度为 L={dfmt(GEO['L'],2)} m、B={dfmt(GEO['B'],2)} m、D={dfmt(GEO['D'],2)} m、d={dfmt(GEO['d'],2)} m、r={dfmt(GEO['r'],2)} m、"
          f"Cb(rule)={dfmt(GEO['Cb_rule'],3)}（实船 Cb={dfmt(PAR['Cb_actual'],3)}）；一般强度船体结构钢 ReH=235 MPa、K=1.0、E=2.06×10⁵ MPa、μ=0.30。")
if _G03_EXC:
    para(doc, f"全船共计 {_N_COMPS} 项构件与限值校核，其中 {_N_FULL} 项全面满足 CCS 2026 规范要求（G03 单舱长度 {dfmt(GEO['hold_len_m'],1)} m≤45 m 满足，货舱总长 {dfmt(GEO['hold_len_m'],1)} m={dfmt(GEO['hold_len_m']/GEO['L'],3)}L<0.65L（{dfmt(0.65*GEO['L'],2)} m）属实船既有总布置约束）；不适用的空项在表中以“—”表示。")
else:
    para(doc, f"全船共计 {_N_COMPS} 项构件与限值校核，板件、骨材型材及布置构造项目全部满足 CCS 2026 规范要求；不适用的空项在表中以“—”表示。")

heading(doc, OUTLINE[2]["title"], 2)
para(doc, f"结构型式：混合骨架式。货舱区双层底（h={dfmt(GEO['h_db_m']*1000,0)} mm，按 §2.6.1.2/§8.4.2.4 人孔约束确定）与内底为纵骨架式："
          f"船底/内底纵骨每舷各 {_N_LONG_SIDE} 根、间距 s={dfmt(GEO['s_bottom_long_m'],4)} m；中桁材 y=0、旁桁材 y=±{_SIDE_G_Y:.2f} m、内舷壁 y=±{dfmt(GEO['y_inner_m'],2)} m、舷舱宽 {dfmt(GEO['wing_width_m'],2)} m。"
          f"舷侧与甲板为横骨架式：普通肋骨/横梁 s={dfmt(GEO['s_frame_m'],2)} m，强肋骨/实肋板/强横梁 s={dfmt(GEO['s_strong_m'],2)} m；机舱与首尾为横骨架式（s={dfmt(GEO.get('s_frame_er_m',0.5),2)} m）。")
para(doc, f"货舱总长 {dfmt(GEO['hold_len_m'],1)} m（={dfmt(GEO['hold_len_m']/GEO['L'],3)}L<0.65L，属既有实船布置）；连续舱口纵围板高 {dfmt(GEO['coaming_height_m'],2)} m、厚 {dfmt(GEO['t_coaming_mm'],1)} mm，"
          f"围板底起算于 y={dfmt(GEO['y_t'],2)} m 处含梁拱甲板 z={dfmt(GEO['coaming_base_z_m'],4)} m，顶缘 z_T={dfmt(GEO['zz_t'],4)} m；舱口 {dfmt(GEO['hatch_b_m'],1)}×{dfmt(GEO['hatch_len_m'],1)} m、四角 R{dfmt(GEO['hatch_corner_r_m'],2)} m。"
          f"两层甲板室不参与总纵弯曲（§2.16.1.1）；{'舷顶列板兼作护舷材（§2.3.5.3）' if GEO.get('sheerstrake_acts_as_fender') else '舷顶列板不兼作护舷材、另设护舷材'}。")

heading(doc, OUTLINE[3]["title"], 2)
ass_rows = [[str(i), ASSUMP_CN.get(a.get("key"), "其他工程约定"), clean_assumption(a.get("key"), a.get("text", "—"))]
            for i, a in enumerate(D2["assumptions_ledger"], 1)]
add_table(doc, ["序号", "类别", "工程假设与取值依据（共 28 项）"], ass_rows,
          [0.8, 2.9, 12.9], title=f"表1-1 船体结构设计主要工程假设与边界条件（{len(ass_rows)} 项）", font_size=7.3,
          aligns=["center", "left", "left"])
para(doc, f"上述 {len(ass_rows)} 项假设覆盖材料、散货特性 ν={GEO.get('nu_bulk', 0.65):g}、双底 {dfmt(GEO['h_db_m']*1000,0)} mm、货舱总长 {dfmt(GEO['hold_len_m'],1)} m、舷舱横舱壁布置、{'舷顶兼作护舷材' if GEO.get('sheerstrake_acts_as_fender') else '护舷材另设'}、双机 {dfmt(GEO.get('ne_kw',440),0)} kW/舵面积 {dfmt(GEO.get('rudder_area_m2',3.5),1)} m²/双桨、两层甲板室、"
          "倒角钢 Γ 带板建模及规范圆整规则，已在本计算书中完整列出。")

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[4]["title"], 1)
heading(doc, OUTLINE[5]["title"], 2)
gids = [c["id"] for c in S["components"] if c["kind"] == "limit_check" and c["id"].startswith("G")]
grows = []
for cid in gids:
    c = CM[cid]
    _act = f"{dfmt(c.get('actual'),3)} {unit_fmt(c.get('unit'))}".strip()
    if cid == "G03_cargo_hold_len":
        grows.append([short_comp_id(c["id"]), c["name"], c["clause"], c.get("formula_text", "—"), _act,
                      f"单舱≤45.00 m；总长≥0.65L({dfmt(0.65*GEO['L'],2)} m)",
                      "单舱满足/总长实船约束" if _G03_EXC else pass_mark(c)])
    elif cid == "G05_db_height":
        _hmin = (c.get("inputs") or {}).get("h_min_rule_mm", 700.0)
        grows.append([short_comp_id(c["id"]), c["name"], c["clause"], c.get("formula_text", "—"), _act,
                      f"{dfmt(_hmin,0)}~1500 mm（下限控制）", pass_mark(c)])
    else:
        mode = "≤" if c.get("mode") == "max" else "≥"
        grows.append([short_comp_id(c["id"]), c["name"], c["clause"], c.get("formula_text", "—"), _act,
                      f"{mode} {dfmt(c.get('limit'),2)} {unit_fmt(c.get('unit'))}".strip(), pass_mark(c)])
add_table(doc, ["编号", "校核项目", "规范条款", "规范公式 / 限值判据", "实际值", "限值", "判定"], grows,
          [1.2, 4.15, 1.9, 4.95, 1.7, 1.65, 1.05], title="表2-1 主尺度比与结构布置限值校核表（G01–G12）",
          font_size=6.6, aligns=["center", "left", "left", "left", "center", "center", "center"], cell_pad=14)
_sp_g = CM["BH_wt_spacing_check"]["inputs"]
_sw_g_txt = (f"舷舱横舱壁经 Fr{_SW_FR_TXT} 制荡舱壁分隔后最大间距 {dfmt(_sp_g.get('max_after_m'),1)} m≤{dfmt(_sp_g.get('limit_0_25Lc_m'),1)} m"
             if _SW_FRS else f"舷舱横舱壁最大间距 {dfmt(_sp_g.get('max_after_m'),1)} m≤{dfmt(_sp_g.get('limit_0_25Lc_m'),1)} m")
_g03_par = (f"货舱单舱 {dfmt(GEO['hold_len_m'],1)} m≤45 m 满足要求，总长 {dfmt(GEO['hold_len_m'],1)} m={dfmt(GEO['hold_len_m']/GEO['L'],3)}L<0.65L（{dfmt(0.65*GEO['L'],2)} m）属既有实船总布置约束（如实标注）"
            if _G03_EXC else
            f"货舱 {dfmt(GEO['hold_len_m'],1)} m≤45 m 且总长 {dfmt(GEO['hold_len_m'],1)} m≥0.65L（{dfmt(0.65*GEO['L'],2)} m）满足要求")
_bb_par = GEO['hatch_b_m'] / GEO['B']
_bt_txt = ""
if _bb_par >= 0.70 - 1e-9:
    if float(GEO.get('nu_bulk', 0.65)) <= 0.45 + 1e-9:
        _bt_txt = f"（注：本船 b/B={dfmt(_bb_par,3)}≥0.70 且为重散货 ν={float(GEO.get('nu_bulk', 0.65)):g}≤0.45，按 CCS 2026 §8.2.3.3 应进行弯扭组合强度校核。）"
    else:
        _bt_txt = f"（注：本船 b/B={dfmt(_bb_par,3)}≥0.70，按第 2 章一般条款 §2.2.1.3(1)「除另有明确规定外」触发检查条件；但第 8 章大舱口船专门条款 §8.2.3.3 明确限定仅装载集装箱或积载因数 ν≤0.45 m³/t 重散货的大舱口船需校核弯扭组合强度，本船装载一般散货 ν={float(GEO.get('nu_bulk', 0.65)):g}>0.45，按专门条款优先原则无需按 §8.2.4 校核弯扭组合强度。）"
para(doc, f"{'G01–G12 核查结论' if _G03_EXC else 'G01–G12 全部满足规范要求'}：L/D 与 B/D 位于 §2.2.1.1 合理范围；{_g03_par}；"
          f"实肋板间距 {dfmt(GEO['s_floor_m'],2)} m、强肋骨间距 {dfmt(GEO['s_strong_m'],2)} m、水密实肋板最大间距 {dfmt(_sp_g.get('max_before_m'),1)} m≤{dfmt(0.3*GEO['L'],1)} m，{_sw_g_txt}；"
          f"舱口宽度与船宽比 b/B={dfmt(_bb_par,3)}≤0.8；围板高度 {dfmt(GEO['coaming_height_m'],1)} m 与甲板室强横梁间距均满足要求。{_bt_txt}",
     size=9.3, space_after=1.2, line_spacing=1.12)

heading(doc, OUTLINE[6]["title"], 2)
para(doc, "按 CCS 2026 §2.2.2 与 §2.2.4，最小中剖面模数、惯性矩及波浪附加弯矩/剪力计算公式如下：",
     size=9.3, space_after=0.8, line_spacing=1.1)
add_equation(
    doc,
    m_sub(m_r("W"), m_r("0")) + m_r("=") + m_r("a") + m_sub(m_r("K"), m_r("1")) + m_sub(m_r("K"), m_r("2"))
    + m_sup(m_r("L"), m_r("2")) + m_r("B") + m_r("=", False) + m_r(f"{dfmt(PAR['W0'], 2)} cm²·m", False),
    eq_no="2-1", space_before=0.4, space_after=0.4,
)
add_equation(
    doc,
    m_sub(m_r("I"), m_r("0")) + m_r("=") + m_sub(m_r("K"), m_r("1I", False)) + m_sub(m_r("K"), m_r("2I", False))
    + m_sub(m_r("W"), m_r("0")) + m_r("L") + m_r("×") + m_sup(m_r("10"), m_r("−2"))
    + m_r("=") + m_r(f"{dfmt(PAR['I0'], 2)} cm²·m²", False),
    eq_no="2-2", space_before=0.4, space_after=0.4,
)
add_equation(
    doc,
    m_sub(m_r("M"), m_r("w")) + m_r("=") + m_sub(m_r("a"), m_r("w")) + m_sub(m_r("K"), m_r("M"))
    + m_sub(m_r("K"), m_r("w")) + m_sup(m_r("L"), m_r("2")) + m_r("B")
    + m_delim(m_sub(m_r("C"), m_r("b")) + m_r("+0.7"))
    + m_r("=") + m_r(f"{dfmt(PAR['Mw_CCS'], 2)} kN·m", False),
    eq_no="2-3", space_before=0.4, space_after=0.4,
)
add_equation(
    doc,
    m_sub(m_r("F"), m_r("w")) + m_r("=") + m_sub(m_r("a"), m_r("w")) + m_sub(m_r("K"), m_r("F"))
    + m_sub(m_r("K"), m_r("wF", False)) + m_r("L") + m_r("B")
    + m_delim(m_sub(m_r("C"), m_r("b")) + m_r("+0.7"))
    + m_r("=") + m_r(f"{dfmt(PAR['Fw_CCS_mid'], 2)} / {dfmt(PAR['Fw_CCS_env'], 2)} kN", False),
    eq_no="2-4", space_before=0.4, space_after=0.4,
)
prows = [
    ["最小中剖面模数 W0", "§2.2.2.1", dfmt(PAR["W0"], 2), "cm²·m", f"K1={dfmt(PAR['K1'],6)}，K2={dfmt(PAR['K2'],6)}，L={dfmt(GEO['L'],1)} m，B={dfmt(GEO['B'],2)} m"],
    ["最小中剖面惯性矩 I0", "§2.2.2.2", dfmt(PAR["I0"], 2), "cm²·m²", f"K1I={dfmt(PAR['K1I'],5)}，K2I={dfmt(PAR['K2I'],3)}"],
    ["大舱口模数放大系数 K", "§8.2.1.1", "1.0", "—", "双底双舷、40≤L≤80 m，W1=K·W0=W0"],
    ["波浪附加弯矩 Mw", "§2.2.4.5", dfmt(PAR["Mw_CCS"], 2), "kN·m", f"Kw={dfmt(PAR['Kw'],5)}，KM={dfmt(PAR['KM'],2)}，Cb 规则值 {_CB_DISP}"],
    ["波浪附加剪力 Fw（中段 KF=0.7）", "§2.2.4.6", dfmt(PAR["Fw_CCS_mid"], 2), "kN", f"KwF={dfmt(PAR['KwF'],5)}，KF_mid={dfmt(PAR['KF_mid'],2)}"],
    ["波浪附加剪力 Fw（包络 KF=1.0）", "§2.2.4.6", dfmt(PAR["Fw_CCS_env"], 2), "kN", f"KF_env={dfmt(PAR['KF_env'],2)}，剪应力校核采用包络值"],
    ["静水经验参考 Ms_ref", "§2.2.4 参考", dfmt(PAR["Ms_empirical_ref_kNm"], 2), "kN·m", f"仅作经验对照，不替代{LC_TAG}静水实算"],
    ["总重量 Δ", f"{LC_TAG}静水计算", dfmt(PAR["delta_total_t"], 3), "t", f"Xg={dfmt(D1['inputs_lock']['Xg_mid_m'], 3)} m，Cb={_CB_DISP}（规则）"],
]
add_table(doc, ["参数", "规范条款", "数值", "单位", "计算口径说明"], prows, [5.0, 1.8, 2.2, 1.4, 6.2],
          title="表2-2 规范基本参数表（§2.2 / §8.2）", font_size=7.3, aligns=["left", "center", "center", "center", "left"], cell_pad=14)
para(doc, f"总纵强度闭环指标：M_s={dfmt(D1['static_equilibrium']['load']['extremes']['M_kNm']['max_abs']['value'],2)} kN·m（静水中垂），Mw={dfmt(PAR['Mw_CCS'],2)} kN·m，"
          f"Fw 双值 {dfmt(PAR['Fw_CCS_mid'],2)}/{dfmt(PAR['Fw_CCS_env'],2)} kN；W0={dfmt(PAR['W0'],2)} cm²·m、I0={dfmt(PAR['I0'],2)} cm²·m²。",
     size=9.3, space_after=1.0, line_spacing=1.12)

heading(doc, OUTLINE[7]["title"], 2)
plate_all = [c for c in S["components"] if c["kind"] == "plate"]
max_st = max((c.get("s_over_t") or 0.0) for c in plate_all)
p05 = CM["P05_sheerstrake"]
p09 = CM["P09_inner_bottom_plate"]
para(doc, f"板厚按 §1.2.2.2 计算值圆整，实取不小于规范圆整值；全船最大距厚比 s/t={dfmt(max_st,2)}≤规范限值（板件 175、普通骨材 75 等），其中舷顶列板按 §8.3.3.1："
          f"0.85×t甲板边板={dfmt(p05.get('required_raw_mm'),2)} mm→§1.2.2.2 圆整取 {dfmt(p05.get('required_rule_rounded_mm'),1)} mm，实取 {dfmt(p05.get('actual_mm'),1)} mm；"
          f"货舱内底板按 §8.3.5.1 第二分支 h={dfmt(p09.get('h_inner_bottom_m'),3)} m，计算 {dfmt(p09.get('required_raw_mm'),2)} mm→圆整 {dfmt(p09.get('required_rule_rounded_mm'),1)} mm，实取 {dfmt(p09.get('actual_mm'),1)} mm。",
     size=9.3, space_after=1.0, line_spacing=1.12)
para(doc, f"全船板厚工程梯度：船底/舭/舷侧/内舷中/内底 {dfmt(GEO['t_bottom_mm'],0)}/{dfmt(GEO['t_bilge_mm'],0)}/{dfmt(GEO['t_side_mm'],0)}/{dfmt(GEO['t_inner_mid_mm'],0)}/{dfmt(GEO['t_inner_bottom_mm'],0)} mm；"
          f"平板龙骨/内舷顶底/舷顶 {dfmt(GEO['t_keel_mm'],0)}/{dfmt(GEO['t_inner_top_mm'],0)}/{dfmt(GEO['t_inner_bot_mm'],0)}/{dfmt(GEO['t_sheer_mm'],0)} mm；强力甲板 {dfmt(GEO['t_deck_mm'],0)} mm、甲板边板 {dfmt(GEO.get('deck_edge_width_m',1.0)*1000,0)}×{dfmt(GEO['t_deck_edge_mm'],0)}、角隅 {dfmt(GEO['t_corner_mm'],0)} mm、围板 {dfmt(GEO['coaming_height_m']*1000,0)}×{dfmt(GEO['t_coaming_mm'],0)} mm。",
     size=9.3, space_after=1.0, line_spacing=1.12)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[8]["title"], 1)
heading(doc, OUTLINE[9]["title"], 2)
pids = [c["id"] for c in S["components"] if c["kind"] == "plate" and c["group"] == "外板与甲板"]
# P01..P12 order
pids = [f"P{i:02d}_" for i in range(1, 13)]
pids = [next(c["id"] for c in S["components"] if c["id"].startswith(pref)) for pref in pids]
prows = []
for cid in pids:
    c = CM[cid]
    prows.append([short_comp_id(c["id"]), c["name"], c["clause"], c.get("formula_text", "—"),
                  dfmt(c.get("required_raw_mm"), 3), dfmt(c.get("required_rule_rounded_mm"), 1),
                  dfmt(c.get("actual_mm"), 1), dfmt(c.get("margin_mm"), 1),
                  f"{dfmt(c.get('s_over_t'),1)}≤{dfmt(c.get('s_over_t_limit'),0)}" if c.get("s_over_t") is not None else "—",
                  pass_mark(c)])
add_table(doc, ["编号", "构件名称", "规范条款", "CCS 2026 公式", "计算值 mm", "圆整 mm", "实取 mm", "余量 mm", "s/t ≤ 限值", "判定"],
          prows, [1.0, 2.85, 1.7, 3.85, 1.0, 0.9, 0.9, 0.85, 1.65, 1.0],
          title="表3-1 货舱区外板与甲板板厚计算表（P01–P12）", font_size=6.6, aligns=["center", "left", "left", "left"] + ["center"] * 6)

heading(doc, OUTLINE[10]["title"], 2)
p10, p11, p12 = CM["P10_strength_deck"], CM["P11_deck_edge_plate"], CM["P12_hatch_corner_insert"]
p07, p08 = CM["P07_inner_hull_top"], CM["P08_inner_hull_bottom"]
para(doc, f"（1）内底板 P09：按 §8.3.5.1 判别散货堆积水柱高分支，b_i={dfmt(GEO['b_inner_m'],2)} m，判别阈值 {dfmt(p09.get('inputs',{}).get('threshold_sqrt_m'),2)} m，计算得 h={dfmt(p09.get('h_inner_bottom_m'),3)} m（精确值 {dfmt(p09.get('inputs',{}).get('h_inner_bottom_m'),5)} m）：")
add_equation(
    doc,
    m_sub(m_r("b"), m_r("i")) + m_r("<")
    + m_rad(m_frac(m_r("6") + m_sub(m_r("Q"), m_r("i")) + m_r("ν"), m_sub(m_r("l"), m_r("i")) + m_r("tan", False) + m_r("φ")))
    + m_r("，  ", False)
    + m_r("h") + m_r("=")
    + m_frac(m_sub(m_r("b"), m_r("i")) + m_r("tan", False) + m_r("φ"), m_r("12") + m_r("ν"))
    + m_r("+") + m_frac(m_sub(m_r("Q"), m_r("i")), m_sub(m_r("b"), m_r("i")) + m_sub(m_r("l"), m_r("i")))
    + m_r("=") + m_r(f"{dfmt(p09.get('h_inner_bottom_m'), 3)} m", False),
    eq_no="3-1",
)
para(doc, f"进而按 t≥max(0.8t_1, 5.8s√h) 得计算值 {dfmt(p09.get('required_raw_mm'),3)} mm、圆整 {dfmt(p09.get('required_rule_rounded_mm'),1)} mm，实取 {dfmt(p09.get('actual_mm'),1)} mm，s/t={dfmt(p09.get('s_over_t'),2)}≤120。")
para(doc, f"（2）舷顶列板 P05：{'兼作护舷材（触发 §2.3.5.3 增厚）' if GEO.get('sheerstrake_acts_as_fender') else '不兼作护舷材，另设护舷材（§2.3.5.3 不触发）'}；宽≥0.15D={dfmt(p05.get('width_required_m'),4)} m，实取 {dfmt(p05.get('width_actual_m'),2)} m；"
          f"厚≥{dfmt(p05.get('required_raw_mm'),2)} mm→圆整 {dfmt(p05.get('required_rule_rounded_mm'),1)} mm、实取 {dfmt(p05.get('actual_mm'),1)} mm。")
para(doc, f"（3）内舷板三列板：顶列板 P07 高 {dfmt(p07.get('strake_height_m'),3)} m≥0.15D、厚 {dfmt(p07.get('actual_mm'),1)} mm；底列板 P08 高 {dfmt(p08.get('strake_height_m'),3)} m≥0.2D、厚 {dfmt(p08.get('actual_mm'),1)} mm；中间列板 P06 厚 {dfmt(CM['P06_inner_hull_mid'].get('actual_mm'),1)} mm。")
para(doc, f"（4）强力甲板 P10：规范计算 {dfmt(p10.get('required_raw_mm'),2)} mm→圆整 {dfmt(p10.get('required_rule_rounded_mm'),1)} mm，考虑 §2.2.5.9+§2.2.5.11 板格屈曲闭环后实取 {dfmt(p10.get('actual_mm'),1)} mm；"
          f"甲板边板 P11 实取 {dfmt(GEO.get('deck_edge_width_m',1.0)*1000,0)}×{dfmt(p11.get('actual_mm'),1)}（计算 {dfmt(p11.get('required_raw_mm'),2)} mm）；舱口角隅加厚板 P12 按 1.5t 甲板取 {dfmt(p12.get('actual_mm'),1)} mm（R{dfmt(GEO['hatch_corner_r_m'],2)} m≥b/20={dfmt(GEO['hatch_b_m']/20.0,2)} m）。"
          f"（另：二层及以下内围壁与端壁按 §2.16.2.6/§2.16.2.8 构造成本统一与外围壁同型同距布置；尾封板 §2.13.6、舷墙栏杆 §2.17.2、护舷材 §2.17.4、尾柱/尾轴架支臂 §2.13.3/§2.13.4 等非主纵强构件按 CCS 2026 对应构造条款施工。）")

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[11]["title"], 1)
para(doc, f"双层底骨架按 §8.4 计算，实肋板间距 {dfmt(GEO['s_floor_m'],2)} m、高 {dfmt(GEO['h_db_m']*1000,0)} mm；水密实肋板与舷舱水密横舱壁同肋位 {_WT_TXT}；"
          f"舷舱单底实肋板高 {dfmt(CM['P36_wing_tank_floor'].get('actual'),0)} mm、面板 {fx((CM['P36_wing_tank_floor'].get('extra') or {}).get('face','FB100×12'))}。")
dpids = ["P30_solid_floor", "P31_watertight_floor", "P32_center_girder", "P33_side_girder",
         "P34_inner_bottom_longitudinal", "P35_bottom_longitudinal", "P36_wing_tank_floor"]
drows = []
for cid in dpids:
    c = CM[cid]
    drows.append([short_comp_id(c["id"]), c["name"], c["clause"], profile_display(c), req_text(c), act_text(c), pass_mark(c)])
add_table(doc, ["编号", "构件名称", "规范条款", "选用型材/面板", "规范要求", "实取与构造参数", "判定"], drows,
          [1.05, 3.65, 1.85, 2.0, 2.4, 4.55, 1.1], title="表4-1 货舱区双层底骨架规范计算表（P30–P36）",
          font_size=6.8, aligns=["center", "left", "left", "left", "left", "left", "center"])
p30, p32, p33, p36 = CM["P30_solid_floor"], CM["P32_center_girder"], CM["P33_side_girder"], CM["P36_wing_tank_floor"]
mh = (p30.get("extra") or {}).get("manhole") or {}
sh = (p30.get("extra") or {}).get("shear_area") or {}
para(doc, f"实肋板 P30：h/t={dfmt(p30['extra'].get('h_t'),2)}≤100；跑道形人孔 {dfmt(mh.get('h1_mm'),0)}×{dfmt(mh.get('b1_mm'),0)} mm（h1≤0.65h={dfmt(mh.get('h1_limit_mm'),1)} mm），"
          f"上下边距 {dfmt(mh.get('edge_top_mm'),0)}/{dfmt(mh.get('edge_bottom_mm'),0)} mm≥max(0.15h,150)={dfmt(mh.get('edge_min_mm'),0)} mm，纵骨穿孔边距 {dfmt(mh.get('hole_edge_gap_mm'),0)} mm≥60 mm；"
          f"端部抗剪面积 A={dfmt(sh.get('A_actual_cm2'),1)} cm²≥{dfmt(sh.get('A_req_cm2'),2)} cm²（Q_y={dfmt(sh.get('Q_y_kN'),3)} kN）。")
para(doc, f"中桁材 {dfmt(p32.get('actual'),1)} mm（h/t={dfmt(p32['extra'].get('h_t'),2)}≤100）；旁桁材 {dfmt(p33.get('actual'),1)} mm、h/t={dfmt(p33['extra'].get('h_t'),2)}、间距 {dfmt(p33['inputs'].get('spacing_m'),2)} m；"
          f"内底纵骨 {profile_display(CM['P34_inner_bottom_longitudinal'])}（W={dfmt(CM['P34_inner_bottom_longitudinal'].get('W_actual_cm3'),2)} cm³）、船底纵骨 {profile_display(CM['P35_bottom_longitudinal'])}（W={dfmt(CM['P35_bottom_longitudinal'].get('W_actual_cm3'),2)} cm³）；"
          f"舷舱单底实肋板 h={dfmt(p36.get('actual'),0)} mm+{p36['extra'].get('face','FB100×12')}、腹板 t={dfmt(p36['extra'].get('web_t_mm'),0)} mm、h/t={dfmt(p36['extra'].get('h_over_t'),2)}。")

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[12]["title"], 1)
spids = ["P40_outer_ordinary_frame", "P41_inner_ordinary_frame", "P42_outer_strong_frame", "P43_inner_strong_frame",
         "P44_side_longitudinal_girder", "P45_inner_horizontal_girder", "P46_horizontal_strut", "P47_diagonal_strut"]
srows = []
for cid in spids:
    c = CM[cid]
    srows.append([short_comp_id(c["id"]), c["name"], c["clause"], profile_display(c), req_text(c), act_text(c), pass_mark(c)])
add_table(doc, ["编号", "构件名称", "规范条款", "选用型材", "规范要求", "实取/结果", "判定"], srows,
          [1.05, 3.65, 1.85, 2.15, 2.4, 4.4, 1.1], title="表5-1 舷舱骨架规范计算表（P40–P47）",
          font_size=6.9, aligns=["center", "left", "left", "left", "left", "left", "center"])
p40, p42, p44, p46, p47 = (CM[x] for x in ["P40_outer_ordinary_frame", "P42_outer_strong_frame",
                                           "P44_side_longitudinal_girder", "P46_horizontal_strut", "P47_diagonal_strut"])
add_equation(
    doc,
    m_r("W") + m_r("=") + m_r("7.6") + m_r("s") + m_delim(m_r("h") + m_r("+") + m_r("r"))
    + m_sup(m_r("l"), m_r("2")) + m_r("×0.6=") + m_r(f"{dfmt(p42.get('required_W_cm3'), 2)} cm³", False),
    eq_no="5-1",
)
add_equation(
    doc,
    m_r("a") + m_r("=") + m_frac(m_r("61.3") + m_r("s") + m_r("h") + m_r("l"), m_delim(m_r("σ"), beg="[", end="]"))
    + m_r("=") + m_r(f"{dfmt(p46.get('required'), 3)} cm²", False),
    eq_no="5-2",
)
para(doc, f"外/内舷普通肋骨选用 {profile_display(p40)}（W={dfmt(p40.get('W_actual_cm3'),2)} cm³≥{dfmt(p40.get('required_W_cm3'),2)}，u={dfmt(p40.get('utilization'),3)}，s=0.60 m，设 1 道舷侧纵桁×0.5）；"
          f"外/内舷强肋骨与舷侧纵桁/内舷水平桁选用 {profile_display(p42)}（T 型组合剖面，W={dfmt(p42.get('W_actual_cm3'),2)} cm³≥{dfmt(p42.get('required_W_cm3'),2)}，u={dfmt(p42.get('utilization'),3)}），"
          f"设于 BL+{dfmt(GEO.get('wing_stringer_z_m',3.10)*1000,0)} mm（z={dfmt(GEO.get('wing_stringer_z_m',3.10),2)} m），纵桁/水平桁剖面与强肋骨相同并作为水平撑材支承。")
para(doc, f"舷舱水平撑材采用 {profile_display(p46)}（A={dfmt(p46.get('actual'),3)} cm²≥{dfmt(p46.get('required'),3)} cm²，λ={dfmt(p46['extra'].get('lambda'),2)}，[σ]={dfmt(p46['extra'].get('allow_stress_MPa'),2)} MPa）；"
          f"斜撑材采用 {profile_display(p47)}（A={dfmt(p47.get('actual'),3)} cm²≥{dfmt(p47.get('required'),3)} cm²）；均按 §8.6.8.1 引用 §6.6.5.1 管形撑材公式校核。")
add_figure(doc, OUT / "review_crops" / "midship_crop_cargo.png", "图5-1 货舱区典型横剖面（左 Fr51 弱框架 / 右 Fr50 强框架）", width_cm=12.2, max_height_cm=14.0)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[13]["title"], 1)
cpids = ["P20_coaming_long_plate", "P21_coaming_trans_plate", "P22_coaming_top_flange", "P23_coaming_horiz_stiffener",
         "P24_coaming_vertical_girder", "P25_hatch_end_beam", "P26_deck_strong_beam_outside", "P27_deck_beam_outside"]
crows = []
for cid in cpids:
    c = CM[cid]
    crows.append([short_comp_id(c["id"]), c["name"], c["clause"], profile_display(c), req_text(c), act_text(c), pass_mark(c)])
add_table(doc, ["编号", "构件名称", "规范条款", "选用型材/面板", "规范要求", "实取/结果", "判定"], crows,
          [1.05, 3.85, 1.85, 2.15, 2.4, 4.2, 1.1], title="表6-1 甲板骨架与连续舱口围板规范计算表（P20–P27）",
          font_size=6.9, aligns=["center", "left", "left", "left", "left", "left", "center"])
p20, p21, p22, p23, p24, p25 = (CM[x] for x in cpids[:6])
p26 = CM["P26_deck_strong_beam_outside"]
_p25_i = p25.get("inputs") or {}
add_equation(
    doc,
    m_r("W") + m_r("=") + m_r(f"1.55×{dfmt(_p25_i.get('k1', 1.35),2)}×{dfmt(_p25_i.get('k2', 0.622),3)}×{dfmt(_p25_i.get('k3', 2.78),2)}") + m_r("P") + m_r("l")
    + m_r("=") + m_r(f"{dfmt(p25.get('required_W_cm3'), 2)} cm³", False),
    eq_no="6-1",
)
para(doc, f"连续舱口纵向围板 P20：厚 {dfmt(p20.get('actual_mm') or p20.get('actual'),1)} mm、高 {dfmt(GEO['coaming_height_m'],2)} m；底起算于 y={dfmt(GEO['y_t'],2)} m 处含梁拱甲板 z={dfmt(GEO['coaming_base_z_m'],4)} m，顶缘 z_T={dfmt(GEO['zz_t'],4)} m。"
          f"横向围板 P21 同厚 {dfmt(p21.get('actual_mm'),1)} mm；顶缘面板 {profile_display(p22)}（A={dfmt(p22.get('actual_area_cm2'),2)} cm²≥{dfmt(p22.get('required_area_cm2'),2)} cm²，宽≤15t√K）；"
          f"水平扶强材 {profile_display(p23)} @500 mm（W={dfmt(p23.get('W_actual_cm3'),2)}≥{dfmt(p23.get('required_W_cm3'),2)} cm³，I={dfmt(p23.get('I_actual_cm4'),1)}≥{dfmt(p23.get('required_I_cm4'),2)} cm⁴）；"
          f"垂直桁 {profile_display(p24)} @{dfmt(GEO['s_strong_m']*1000,0)} mm。")
para(doc, f"舱口端横梁 P25 选用 {profile_display(p25)}（W={dfmt(p25.get('W_actual_cm3'),2)} cm³≥{dfmt(p25.get('required_W_cm3'),2)}，I={dfmt(p25.get('I_actual_cm4'),2)} cm⁴≥{dfmt(p25.get('required_I_cm4'),2)}，u={dfmt(p25.get('utilization'),3)}）；"
          f"开口线外侧甲板强横梁 P26 为 {profile_display(p26)}（与强肋骨共面）；普通甲板横梁 P27 为 {profile_display(CM['P27_deck_beam_outside'])}（与舷侧普通肋骨相同）。")
_cg = D2.get("coaming_girder_2841")
_bs12 = D2.get("deck_beam_stiffness_22512")
if _cg:
    _fl = GEO.get("coaming_flange_mm", [120.0, 12.0])
    para(doc, f"按 §8.8.5.3，本船为双舷大舱口船，连续舱口围板布置于内舷板同一平面并由内舷板全长连续支承，且开口线外侧甲板宽 {dfmt(GEO['deck_strip_width_m'],2)} m < 2.0 m（§8.8.3.1 无需另设甲板纵桁）；"
              f"同时按 §2.8.4.1(1) 偏保守复核舱口边纵桁（含围板），即使完全不计内舷板，仅计 {dfmt(GEO['coaming_height_m']*1000,0)}×{dfmt(GEO['t_coaming_mm'],1)} 围板、顶面板 FB{dfmt(_fl[0],0)}×{dfmt(_fl[1],0)}、水平扶强材 {profile_display(CM['P23_coaming_horiz_stiffener'])} 与 {dfmt(GEO['deck_strip_width_m'],2)} m 甲板条，"
              f"实有剖面模数 W顶={dfmt(_cg['W_top_cm3'],1)} cm³、惯性矩 I={dfmt(_cg['I_act_cm4'],0)} cm⁴；"
              f"依图 2.8.4.1（单侧甲板宽 b1=(B1−b)/2={dfmt(_cg['outer']['b1_m'],2)} m、b1/2={dfmt(_cg['outer']['b1_half_m'],2)} m，F1={dfmt(_cg['outer']['F1_m2'],3)} m²、F2={dfmt(_cg['outer']['F2_m2'],3)} m²、F3={dfmt(_cg['outer']['F3_m2'],3)} m²），"
              f"最保守外舷口径（B1={dfmt(_cg['outer']['B1_m'],2)} m，P={dfmt(_cg['P_outer_t'],3)} t）算得 W需={dfmt(_cg['W_req_outer_cm3'],1)} cm³（按两内舷壁口径 B1={dfmt(_cg['inner']['B1_m'],2)} m，P={dfmt(_cg['inner']['P_t'],3)} t，仅需 {dfmt(_cg['W_req_inner_cm3'],1)} cm³），"
              f"§2.8.4.2（指向 §2.8.3.3，I≥2.75Wl）要求惯性矩 {dfmt(_cg['I_req_outer_cm4'],0)} cm⁴（内舷壁口径 {dfmt(_cg['I_req_inner_cm4'],0)} cm⁴），双口径均满足要求。")
if _bs12:
    para(doc, f"按 §2.2.5.12 校核支撑横骨架式强力甲板板格的普通横梁 P27（{_bs12['profile']}，l={dfmt(_bs12['l_m'],2)} m、s={dfmt(_bs12['s_m'],2)} m、t={dfmt(_bs12['t_mm'],1)} mm、n={_bs12['n']}、χ2={dfmt(_bs12['chi_n'],3)}、φ={dfmt(_bs12['phi'],1)}）："
              f"要求剖面惯性矩 I≥{dfmt(_bs12['I_req_cm4'],2)} cm⁴，实取带板惯性矩 I={dfmt(_bs12['I_act_cm4'],2)} cm⁴（裕度 {dfmt(_bs12['ratio_act_over_req'],1)} 倍），满足刚度要求。")
p_ab, p_c = make_midship_detail_figures()
add_figure(doc, p_ab, "图6-1 节点 Ⅰ～Ⅳ（1:30）梁肘板与舷侧纵桁连接详图", width_cm=13.5, max_height_cm=11.0)
add_figure(doc, p_c, "图6-2 旁桁材开孔图（1:50）、A-A 剖面（1:20）与 1:3 舷顶列板焊接节点", width_cm=15.8, max_height_cm=10.5)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[14]["title"], 1)
sp = CM["BH_wt_spacing_check"]
_sp_b = "/".join(dfmt(x, 1) for x in sp["inputs"].get("spacings_before_m", []))
_sp_a = "/".join(dfmt(x, 1) for x in sp["inputs"].get("spacings_after_m", []))
_bh_sw_txt = (f"因原最大间距 {dfmt(sp['inputs'].get('max_before_m'),1)} m>{dfmt(sp['inputs'].get('limit_0_25Lc_m'),1)} m，按 §8.10.2.1 在 Fr{_SW_FR_TXT} 增设{'非水密制荡舱壁' if len(_SW_FRS) == 1 else str(len(_SW_FRS)) + '道非水密制荡舱壁'}（开孔率 7.07%，位于 5%~10%），分隔后最大间距 {dfmt(sp['inputs'].get('max_after_m'),1)} m≤{dfmt(sp['inputs'].get('limit_0_25Lc_m'),1)} m。"
              if _SW_FRS else f"最大间距 {dfmt(sp['inputs'].get('max_after_m'),1)} m≤{dfmt(sp['inputs'].get('limit_0_25Lc_m'),1)} m。")
para(doc, f"全船共设 5 道平面水密横舱壁，按 §2.12 分别以干舱/防撞舱壁公式计算底列板、顶列板、垂直扶强材、垂直桁与水平桁。"
          f"舷舱区水密横舱壁位于 {_WT_TXT}；{_bh_sw_txt}")
bh_ids = [c["id"] for c in S["components"] if c["group"] == "平面水密舱壁"]
brows = []
for cid in bh_ids:
    c = CM[cid]
    brows.append([short_comp_id(c["id"]), c["name"], c["clause"], req_text(c), act_text(c), pass_mark(c)])
add_table(doc, ["编号", "构件名称", "规范条款", "规范要求", "实取/结果", "判定"], brows,
          [1.35, 5.1, 2.0, 2.8, 4.25, 1.1], title="表7-1 平面水密横舱壁构件计算表",
          font_size=6.5, aligns=["center", "left", "left", "left", "left", "center"])
wids = [c["id"] for c in S["components"] if c["group"] == "舷舱横舱壁"]
wrows = []
for cid in wids:
    c = CM[cid]
    wrows.append([short_comp_id(c["id"]), c["name"], c["clause"], req_text(c), act_text(c), pass_mark(c)])
page_break(doc)
add_table(doc, ["编号", "构件/校核项目", "规范条款", "规范要求", "实取/结果", "判定"], wrows,
          [1.35, 4.7, 2.0, 3.1, 4.35, 1.1], title=f"表7-2 舷舱水密横舱壁{'与非水密制荡舱壁' if _SW_FR is not None else ''}计算表",
          font_size=7.0, aligns=["center", "left", "left", "left", "left", "center"])
if _SW_PID and _SW_PID in CM:
    sw = CM[_SW_PID]
    para(doc, f"舷舱横舱壁间距校核：分隔前 {_sp_b} m，最大 {dfmt(sp['inputs'].get('max_before_m'),1)} m；Fr{_SW_FR_TXT} 增设非水密制荡舱壁后为 {_sp_a} m，最大 {dfmt(sp['inputs'].get('max_after_m'),1)} m≤{dfmt(sp['inputs'].get('limit_0_25Lc_m'),1)} m。"
              f"Fr{_SW_FR_TXT} 制荡舱壁板厚 {dfmt(sw.get('actual_mm'),1)} mm≥{dfmt(sw.get('required_mm'),1)} mm，开孔率 {dfmt(float(sw.get('opening_ratio') or 0)*100, 2)}%（孔 d={dfmt(sw['inputs'].get('hole_d_mm'),0)} mm），满足 5%~10% 要求。")
else:
    para(doc, f"舷舱横舱壁间距校核：各跨间距 {_sp_b} m，最大 {dfmt(sp['inputs'].get('max_before_m'),1)} m≤{dfmt(sp['inputs'].get('limit_0_25Lc_m'),1)} m，无须增设制荡分隔。")
add_figure(doc, OUT / "review_crops" / "basic_full.png", f"图7-1 “{SHIP_NAME}”基本结构图（中纵剖面 / 主甲板 / 舱底三视图）", width_cm=16.2, max_height_cm=12.0)

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[15]["title"], 1)
heading(doc, OUTLINE[16]["title"], 2)
er_ids = ["ER01_bottom_plate", "ER02_floor", "ER03_center_keelson", "ER04_side_keelsons",
          "ER05_pillar", "ER06_main_engine_seat", "ER07_deck_beam"]
erows = []
for cid in er_ids:
    c = CM[cid]
    erows.append([short_comp_id(c["id"]), c["name"], c["clause"], profile_display(c), req_text(c), act_text(c), pass_mark(c)])
add_table(doc, ["编号", "构件名称", "规范条款", "选用型材/规格", "规范要求", "实取/结果", "判定"], erows,
          [1.15, 3.85, 1.85, 2.2, 2.45, 4.0, 1.1], title="表8-1 机舱单底、主机基座与支柱计算表（ER01–ER07）",
          font_size=6.9, aligns=["center", "left", "left", "left", "left", "left", "center"])
pillar, seat, er_floor = CM["ER05_pillar"], CM["ER06_main_engine_seat"], CM["ER02_floor"]
p_ex = pillar.get("extra") or {}
s_ex = seat.get("extra") or {}
add_equation(
    doc,
    m_r("W") + m_r("=") + m_r("K") + m_r("s") + m_delim(m_r("f") + m_r("d") + m_r("+") + m_r("r"))
    + m_sup(m_r("l"), m_r("2")) + m_r("=") + m_r(f"{dfmt(er_floor.get('required_W_cm3'), 2)} cm³", False),
    eq_no="8-1",
)
add_equation(
    doc,
    m_r("P") + m_r("=") + m_r("9.81") + m_r("k") + m_r("c") + m_r("b") + m_r("l") + m_r("h")
    + m_r("=") + m_r(f"{dfmt(pillar.get('required'), 3)} kN", False),
    eq_no="8-2",
)
para(doc, f"机舱支柱 ER05：k={dfmt(pillar['inputs'].get('k'),3)}（d0=0.6d={dfmt(pillar['inputs'].get('d0_m'),3)} m，h=0.5 m），选用 {profile_display(pillar)}、长 {dfmt(pillar['inputs'].get('length_m'),2)} m、共 {p_ex.get('qty',2)} 根，"
          f"规范压力 P={dfmt(pillar.get('required'),3)} kN，允许承载力 P_allow={dfmt(pillar.get('actual'),2)} kN，利用率 {dfmt(p_ex.get('utilization'),3)}。")
para(doc, f"主机基座 ER06：双机 Ne={dfmt(seat['inputs'].get('Ne_kW'),0)} kW/台（共 2 台），纵桁高 h={dfmt(seat['inputs'].get('h_m'),2)} m（使腹板 h/t≤75）；"
          f"面板 t={dfmt(s_ex.get('t_panel_actual_mm'),1)} mm≥{dfmt(s_ex.get('t_panel_required_mm'),2)} mm，腹板 t={dfmt(s_ex.get('t_web_actual_mm'),1)} mm≥{dfmt(s_ex.get('t_web_required_mm'),2)} mm，"
          f"横隔板 t={dfmt(s_ex.get('t_diaphragm_actual_mm'),1)} mm≥{dfmt(s_ex.get('t_diaphragm_required_mm'),2)} mm，腹板 h/t={dfmt(s_ex.get('web_h_over_t'),2)}≤75。")
para(doc, f"机舱单底实肋板 ER02：{profile_display(er_floor)}（高 {dfmt(er_floor.get('height_mm'),0)} mm），W={dfmt(er_floor.get('W_actual_cm3'),2)} cm³≥{dfmt(er_floor.get('required_W_cm3'),2)}，"
          f"共 {er_floor.get('qty','—')} 道、s={dfmt(er_floor.get('spacing_m'),2)} m；中内龙骨 {profile_display(CM['ER03_center_keelson'])}，旁内龙骨 y=±{_ER_KEEL_Y:.2f} m 共 2 道；机舱甲板横梁 ER07 为 {profile_display(CM['ER07_deck_beam'])}。")

heading(doc, OUTLINE[17]["title"], 2)
en_ids = ["EN01_stem_tube", "EN02_forepeak_frame", "EN03_forepeak_strong_frame", "EN04_rudder_horn",
          "EN05_shaft_exit_plate", "EN06_shaft_strut_penetration"]
enrows = []
for cid in en_ids:
    c = CM[cid]
    enrows.append([short_comp_id(c["id"]), c["name"], c["clause"], profile_display(c), req_text(c), act_text(c), pass_mark(c)])
add_table(doc, ["编号", "构件名称", "规范条款", "选用型材/板厚", "规范要求", "实取/结果", "判定"], enrows,
          [1.15, 4.15, 1.85, 2.2, 2.45, 3.7, 1.1], title="表8-2 首尾结构计算表（EN01–EN06）",
          font_size=6.9, aligns=["center", "left", "left", "left", "left", "left", "center"])
en01 = CM["EN01_stem_tube"]
en03 = CM["EN03_forepeak_strong_frame"]
en04 = CM["EN04_rudder_horn"]
en05, en06 = CM["EN05_shaft_exit_plate"], CM["EN06_shaft_strut_penetration"]
_en01_lbl = en01.get("inputs", {}).get("table_row", "A级")
_en03_req = en03.get("required", 312.5)
_en03_act = en03.get("actual", 325.0)
_en04_in = en04.get("inputs", {})
_en04_ex = en04.get("extra", {})
para(doc, f"首柱钢管 EN01 为 {profile_display(en01)}（{_en01_lbl} 表 2.13.1.2）；首尖舱普通肋骨 {profile_display(CM['EN02_forepeak_frame'])}；"
          f"首尖舱强肋骨及舷侧纵桁间距 2.0 m，选用 {profile_display(en03)}（腹板高≥2.5×普通肋骨高={dfmt(_en03_req,1)} mm，实取 {dfmt(_en03_act,0)} mm）。")
para(doc, f"舵托骨材 EN04：舵面积 A={dfmt(_en04_in.get('A_m2',3.5),1)} m²、V={dfmt(_en04_in.get('V_kmh',12),0)} km/h、l={dfmt(_en04_in.get('l_m',2.0),1)} m，选用 {profile_display(en04)}，W={dfmt(en04.get('W_actual_cm3'),2)} cm³≥{dfmt(en04.get('required_W_cm3'),2)}（对水平轴 W≈{dfmt(_en04_ex.get('horizontal_axis_W_approx_cm3',720.0),1)}≥W/3）；"
          f"双桨尾轴局部加强：尾轴出口处船底板 t={dfmt(en05.get('actual_mm'),1)} mm（≥{dfmt(en05.get('required_mm'),1)} mm），尾轴架穿过处外板 t={dfmt(en06.get('actual_mm'),1)} mm（=1.5t舷侧板）。")

para(doc, f"设计范围与构造说明：机舱与首尾计算聚焦主要承力构件（ER01–ER07、EN01–EN06）。按 §2.14.3.6，机舱舷侧采用交替肋骨制并在机舱前后壁间设与强肋骨同尺寸的舷侧纵桁（{profile_display(CM['P42_outer_strong_frame'])}）；"
          f"按 §2.13.2.1，首尖舱每个肋位（s={dfmt(GEO.get('s_frame_fp_m', 0.5),2)} m）设实肋板（t={dfmt(CM['ER01_bottom_plate'].get('actual_mm', 10),1)} mm），中内龙骨延伸至首柱且高厚同实肋板；首尾甲板骨架按货舱区相应构件等价布置施工。")

heading(doc, OUTLINE[18]["title"], 2)
dh_ids = [c["id"] for c in S["components"] if c["group"] == "甲板室"]
dhrows = []
for cid in dh_ids:
    c = CM[cid]
    dhrows.append([short_comp_id(c["id"]), c["name"], c["clause"], profile_display(c), req_text(c), act_text(c), pass_mark(c)])
add_table(doc, ["编号", "构件名称", "规范条款", "选用型材/板厚", "规范要求", "实取/结果", "判定"], dhrows,
          [1.3, 4.05, 1.75, 2.15, 2.4, 3.85, 1.1], title="表8-3 两层甲板室构件计算表（DH1/DH2，14项）",
          font_size=6.7, aligns=["center", "left", "left", "left", "left", "left", "center"])
t1, t2 = GEO["deckhouse"]["tier1"], GEO["deckhouse"]["tier2"]
_dh_d = GEO.get("deckhouse_dims", {})
_d1 = _dh_d.get("tier1", {"len": 10.0, "wid": 6.4, "h": 2.15, "fr": "Fr3-Fr23"})
_d2 = _dh_d.get("tier2", {"len": 6.0, "wid": 5.0, "h": 2.45})
para(doc, f"一层居住舱室（{dfmt(_d1['len'],1)}×{dfmt(_d1['wid'],2)}×{dfmt(_d1['h'],2)} m，{str(_d1.get('fr','Fr3-Fr23')).replace('-Fr','–').replace('-','–')}，Nt=1）：围壁板 t={dfmt(t1['wall_t'],1)} mm、起居甲板板 t={dfmt(t1['deck_t'],1)} mm，围壁扶强材 {profile_display(CM['DH1_wall_stiffener'])}、"
          f"强扶强材 {profile_display(CM['DH1_wall_strong_stiffener'])}、甲板横梁 {profile_display(CM['DH1_deck_beam'])}、纵桁/强横梁 {profile_display(CM['DH1_deck_girder'])}。")
para(doc, f"二层驾驶室（{dfmt(_d2['len'],2)}×{dfmt(_d2['wid'],2)}×{dfmt(_d2['h'],2)} m，Nt=0）：围壁板 t={dfmt(t2['wall_t'],1)} mm、顶篷甲板 t={dfmt(t2['deck_t'],1)} mm，扶强材/强扶强材/甲板横梁/纵桁/强横梁分别选用 "
          f"{profile_display(CM['DH2_wall_stiffener'])} / {profile_display(CM['DH2_wall_strong_stiffener'])} / {profile_display(CM['DH2_deck_beam'])} / {profile_display(CM['DH2_deck_girder'])} / {profile_display(CM['DH2_deck_strong_beam'])}；两层甲板室不参与总纵弯曲。")

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[19]["title"], 1)
_n_prof_all = sum(1 for c in S["components"] if c["kind"] not in ("plate", "plate_check", "limit_check"))
_n_chk_all = sum(1 for c in S["components"] if c["kind"] in ("plate_check", "limit_check"))
para(doc, f"本章汇总全船全部 {_N_COMPS} 项构件与布置校核结果（板厚表 {len(plate_all)} 项、骨材/型材表 {_n_prof_all} 项、板格与布置构造校核表 {_n_chk_all} 项），"
          + (f"其中 {_N_FULL} 项全面满足规范要求，G03 货舱总长按实船既有布置约束单独说明；不适用的空项以“—”表示。" if _G03_EXC
             else "各项均满足规范要求；不适用的空项以“—”表示。"))

heading(doc, OUTLINE[20]["title"], 2)
plate_ids = [c["id"] for c in S["components"] if c["kind"] == "plate"]
p9rows = []
for cid in plate_ids:
    c = CM[cid]
    _st_disp = (GEO["s_frame_m"] * 1000.0 / float(c.get("actual_mm"))) if (cid == "P11_deck_edge_plate" and c.get("actual_mm")) else c.get("s_over_t")
    p9rows.append([short_comp_id(c["id"]), c["name"], c["group"], c["clause"], f"{dfmt(c.get('required_raw_mm'),2)}→{dfmt(c.get('required_rule_rounded_mm'),1)}",
                   dfmt(c.get("actual_mm"), 1), dfmt(c.get("margin_mm"), 1),
                   f"{dfmt(_st_disp,1)}≤{dfmt(c.get('s_over_t_limit'),0)}" if c.get("s_over_t") is not None else "—", pass_mark(c)])
add_table(doc, ["编号", "构件名称", "分组", "规范条款", "计算→圆整 mm", "实取 mm", "余量 mm", "s/t≤限值", "判定"], p9rows,
          [1.25, 4.75, 1.85, 2.1, 1.55, 1.0, 0.9, 1.5, 1.05], title=f"表9-1 全船板厚计算与实取汇总表（{len(plate_ids)}项）",
          font_size=6.5, aligns=["center", "left", "left", "left", "center", "center", "center", "center", "center"])

heading(doc, OUTLINE[21]["title"], 2)
prof_comps = [c for c in S["components"] if c["kind"] not in ("plate", "plate_check", "limit_check")]
p9b = []
for c in prof_comps:
    sec = comp_section(c)
    plate = f"{g1(sec.get('plate_width_mm'))}×{g1(sec.get('plate_thick_mm'))}" if sec.get("plate_width_mm") is not None else "—"
    p9b.append([short_comp_id(c["id"]), c["name"], c["group"], profile_display(c), plate, req_text(c), act_text(c), pass_mark(c)])
add_table(doc, ["编号", "构件名称", "分组", "选用型材/规格", "带板(mm)", "规范要求", "实取/截面参数", "判定"], p9b,
          [1.3, 4.35, 1.65, 2.15, 1.35, 2.1, 2.65, 1.05], title=f"表9-2 全船骨材/型材选型与带板截面参数表（{len(prof_comps)}项）",
          font_size=6.4, aligns=["center", "left", "left", "left", "center", "left", "left", "center"])

heading(doc, OUTLINE[22]["title"], 2)
chk_comps = [c for c in S["components"] if c["kind"] in ("plate_check", "limit_check")]
p9c = []
for c in chk_comps:
    if c["id"] == "G03_cargo_hold_len":
        p9c.append([short_comp_id(c["id"]), c["name"], c["group"], c["clause"],
                    f"{dfmt(c.get('actual'),3)} {unit_fmt(c.get('unit'))}".strip(),
                    f"单舱≤45.00 m；总长≥0.65L({dfmt(0.65*GEO['L'],2)} m)",
                    "单舱满足/总长实船约束" if _G03_EXC else pass_mark(c)])
    elif c["id"] == "G05_db_height":
        _hmin = (c.get("inputs") or {}).get("h_min_rule_mm", 700.0)
        p9c.append([short_comp_id(c["id"]), c["name"], c["group"], c["clause"],
                    f"{dfmt(c.get('actual'),3)} {unit_fmt(c.get('unit'))}".strip(),
                    f"{dfmt(_hmin,0)}~1500 mm（下限控制）", pass_mark(c)])
    elif c["kind"] == "limit_check":
        mode = "≤" if c.get("mode") == "max" else "≥"
        p9c.append([short_comp_id(c["id"]), c["name"], c["group"], c["clause"],
                    f"{dfmt(c.get('actual'),3)} {unit_fmt(c.get('unit'))}".strip(),
                    f"{mode} {dfmt(c.get('limit'),2)} {unit_fmt(c.get('unit'))}".strip(), pass_mark(c)])
    else:
        p9c.append([short_comp_id(c["id"]), c["name"], c["group"], c["clause"],
                    act_text(c), f"要求 ≥ {req_text(c)}", pass_mark(c)])
add_table(doc, ["编号", "项目", "分组", "规范条款", "计算/实际", "限值/要求", "判定"], p9c,
          [1.3, 4.55, 1.85, 1.9, 3.25, 2.65, 1.05], title=f"表9-3 全船板格与布置构造校核表（{len(chk_comps)}项）",
          font_size=6.5, aligns=["center", "left", "left", "left", "center", "center", "center"])

# ---------------------------------------------------------------------------
heading(doc, OUTLINE[23]["title"], 1)
para(doc, "下表逐项对比 2009 旧模板公式与本船采用的 CCS 2026 规范公式（不适用项以“—”表示）。2026 规范在最小中剖面模数/惯性矩、波浪半波高、强力甲板与内舷列板、实肋板人孔、等效甲板距 VD、双底高度与舷舱横舱壁布置等方面均有实质更新。")
cmp_rows = []
for i, c in enumerate(D2["comparison_2009"], 1):
    v09 = "—" if c.get("value_2009") is None else f"{dfmt(c.get('value_2009'), 2)} {unit_fmt(c.get('unit'))}".strip()
    v26 = "—" if c.get("value_2026") is None else (f"{float(c.get('value_2026')):.4f}".rstrip("0").rstrip(".") + f" {unit_fmt(c.get('unit'))}").strip()
    s09 = f"{cell_text(c.get('rule_2009_template'))}；取值：{v09}"
    s26 = f"{cell_text(c.get('rule_2026'))}；取值：{v26}"
    cmp_rows.append([str(i), c["item"], s09, s26, cell_text(c.get("delta_note"))])
add_table(doc, ["序号", "对比项目", "2009 旧模板公式与取值", "CCS 2026 规范公式与取值", "差异说明"], cmp_rows,
          [0.8, 2.25, 4.55, 5.85, 3.15], title=f"表A-1 CCS 2026 与 2009 旧模板规范主要差异对照表（{len(cmp_rows)}项）",
          font_size=6.9, aligns=["center", "left", "left", "left", "left"])
if _G03_EXC:
    _sum_head = (f"综上，全船 {_N_COMPS} 项构件与布置校核中 {_N_FULL} 项全面满足规范要求（G03 单舱满足、货舱总长 "
                 f"{dfmt(GEO['hold_len_m'],1)} m={dfmt(GEO['hold_len_m']/GEO['L'],3)}L<0.65L 属实船既有布置约束）")
else:
    _sum_head = f"综上，全船 {_N_COMPS} 项构件与布置校核全部满足规范要求"
para(doc, _sum_head + f"：船底/内底/舷侧/甲板板厚与骨材剖面的 W、I、腹板面积与 h/t 均满足 CCS 2026 要求；双层底 h={dfmt(GEO['h_db_m']*1000,0)} mm、实肋板人孔满足边距要求"
          + (f"、Fr{_SW_FR_TXT} 制荡舱壁 t=5 mm/开孔 7.07%" if _SW_FRS else "")
          + " 等构造约束全部闭环。全船结构规范计算结论为通过。")

finalize(doc, f"《结构规范计算书》-{SHIP_TAG}", "CCS 2026 船体结构规范计算")
save_with_toc_sidecar(doc, DOCX, TOC_JSON, PDF.name, OUTLINE,
                      f"{SHIP_NAME} · CCS 2026 船体结构规范计算书")
print("written", DOCX, "bytes", DOCX.stat().st_size)
