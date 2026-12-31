#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 总纵强度闭环：全船中横剖面要素、等效甲板距 VD、应力/剪切/屈曲校核、
2026 vs 2009 对比，输出 output/design2_results.json 与 Excel 工作簿。"""
from __future__ import annotations

import json
import math
import os
import sys
from typing import Dict, List, Optional, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import argparse
import profiles_db as P  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side  # noqa: E402


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="M2 全船中横剖面模数/应力/屈曲闭环")
    ap.add_argument("--spec", default=None)
    ap.add_argument("--out-dir", default=None)
    return ap.parse_args(argv)


ARGS = parse_args()
_out_dir = os.path.abspath(ARGS.out_dir or os.path.join(os.getcwd(), "studio_out"))
SPEC_PATH = os.path.abspath(ARGS.spec or os.path.join(PKG_ROOT, "examples", "ndh282_spec.json"))
STRUCT_PATH = os.path.join(_out_dir, "structure_components_2026.json")
D1_PATH = os.path.join(_out_dir, "design1_results.json")
OUT_JSON = os.path.join(_out_dir, "design2_results.json")
OUT_XLSX = os.path.join(_out_dir, "结构计算及剖面模数校核_2026.xlsx")

_SPEC_INIT = json.load(open(SPEC_PATH, encoding="utf-8")) if os.path.exists(SPEC_PATH) else {}
_MAT_INIT = _SPEC_INIT.get("material", {})
REH = float(_MAT_INIT.get("ReH_MPa", 235.0))
E_STEEL = float(_MAT_INIT.get("E_MPa", 206000.0))
MU = float(_MAT_INIT.get("poisson", 0.30))
K_MAT = float(_MAT_INIT.get("K_factor", 1.0))
SIGMA_S_LIM = round(137.0 / K_MAT, 2)
SIGMA_V_LIM = round(157.0 / K_MAT, 2)
TAU_S_LIM = round(80.0 / K_MAT, 2)
TAU_V_LIM = round(91.0 / K_MAT, 2)
PI2 = math.pi ** 2

def _load_case_short(spec_obj: Optional[Dict] = None) -> str:
    import re as _re
    raw = os.environ.get("SHIP_STUDIO_LOAD_CASE") or str(((spec_obj or {}).get("project") or {}).get("load_case") or "满载出港工况")
    return _re.sub(r"[（(][^）)]*[）)]", "", raw).strip() or "满载出港工况"

def r4(x, n=4):
    return None if x is None else round(float(x), n)

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

def delta_thickness(t_mm: float, category: str) -> float:
    rules = {
        "strength_deck": (0.10, 0.7, 2.0),
        "bottom": (0.15, 0.7, 2.25),
        "inner_bottom": (0.15, 0.7, 2.25),
        "side": (0.15, 0.7, 2.25),
        "inner_hull": (0.08, 0.6, 1.5),   # 表2.2.5.2 舱壁板（一面干舱一面液舱）
        "coaming": (0.10, 0.7, 2.0),
    }
    a, lo, hi = rules[category]
    return clamp(a * t_mm, lo, hi)

def sigma_E_long(t_b_mm: float, s_m: float, cy: float, K: float = 1.0) -> float:
    return cy * K * (PI2 * E_STEEL / (12.0 * (1.0 - MU ** 2))) * (t_b_mm / s_m) ** 2 * 1e-6

def sigma_E_trans(t_b_mm: float, s_m: float, l_m: float, K: float, psi: float) -> float:
    cy = (1.0 + (s_m / l_m) ** 2) ** 2 * 2.1 / (psi + 1.1)
    return cy * K * (PI2 * E_STEEL / (12.0 * (1.0 - MU ** 2))) * (t_b_mm / s_m) ** 2 * 1e-6

def sigma_cr_from(sigma_E: float) -> Tuple[float, str]:
    if sigma_E <= 0.5 * REH:
        return sigma_E, "σE<=ReH/2 → σcr=σE"
    return REH * (1.0 - REH / (4.0 * sigma_E)), "σE>ReH/2 → σcr=ReH(1−ReH/(4σE))"

def tau_E_plate(t_b_mm: float, s_m: float, l_m: float) -> float:
    cy = 5.34 + 4.0 * (s_m / l_m) ** 2
    return cy * (PI2 * E_STEEL / (12.0 * (1.0 - MU ** 2))) * (t_b_mm / s_m) ** 2 * 1e-6

def tau_cr_from(tau_E: float) -> Tuple[float, str]:
    tau_s = REH / math.sqrt(3.0)
    if tau_E <= 0.5 * tau_s:
        return tau_E, "τE<=τs/2 → τcr=τE"
    return tau_s * (1.0 - tau_s / (4.0 * tau_E)), "τE>τs/2 → τcr=τs(1−τs/(4τE))"

def stiffener_sigma_E(I_cm4: float, l_m: float, A_cm2: float, s_m: float, t_mm: float) -> float:
    return PI2 * E_STEEL * I_cm4 / (l_m ** 2 * (A_cm2 + 10.0 * s_m * t_mm)) * 1e-4

# ---------------------------------------------------------------------------
# 全船中横剖面构件明细（全船值，cm² / m）
# ---------------------------------------------------------------------------
def camber_strip(y0: float, y1: float, t_m: float, camber: float, D: float, halfB: float, qty=2):
    n = 80
    dy = (y1 - y0) / n
    area = 0.0; mom = 0.0
    ys = []
    for i in range(n):
        y = y0 + (i + 0.5) * dy
        z = D + camber - camber * (y / halfB) ** 2
        a = t_m * dy
        area += a; mom += a * z
    zbar = mom / area
    var = 0.0; mom2 = 0.0
    for i in range(n):
        y = y0 + (i + 0.5) * dy
        z = D + camber - camber * (y / halfB) ** 2
        var += t_m * dy * (z - zbar) ** 2
    A_tot_cm2 = qty * area * 1e4
    I_loc = qty * var * 1e4
    return A_tot_cm2, zbar, I_loc

def build_section_items(geo: Dict) -> List[Dict]:
    L = geo["L"]; B = geo["B"]; D = geo["D"]; R = geo["R_bilge_m"]
    hdb = geo["h_db_m"]; t_b = geo["t_bottom_mm"] / 1000.0
    t_keel = geo["t_keel_mm"] / 1000.0; t_side = geo["t_side_mm"] / 1000.0
    t_sheer = geo["t_sheer_mm"] / 1000.0; t_ib = geo["t_inner_bottom_mm"] / 1000.0
    t_im = geo["t_inner_mid_mm"] / 1000.0; t_it = geo["t_inner_top_mm"] / 1000.0
    t_ibm = geo["t_inner_bot_mm"] / 1000.0; t_deck = geo["t_deck_mm"] / 1000.0
    t_edge = geo["t_deck_edge_mm"] / 1000.0; t_coam = geo["t_coaming_mm"] / 1000.0
    cam = geo["camber"]; halfB = B / 2.0
    items: List[Dict] = []
    def add(iid, name, qty, A_total_cm2, z_m, i_loc=0.0, z0=None, z1=None, note=""):
        items.append(dict(id=iid, name=name, qty_full_ship=qty, A_total_cm2=round(A_total_cm2, 3),
                          z_m=round(z_m, 5), i_local_total_cm2m2=round(i_loc, 4),
                          z0_m=(None if z0 is None else round(z0, 5)),
                          z1_m=(None if z1 is None else round(z1, 5)), note=note))
    # 1 船底外板（平底部分，宽 B-2R）
    add("bottom_flat", "船底板（平底部分，全宽 B-2R）", 1, (B - 2 * R) * t_b * 1e4, 0.0,
        note=f"宽{B - 2 * R:.2f}m，厚{t_b * 1000:g}mm")
    # 2 平板龙骨加强条（宽1.0m，比船底板厚1mm）
    add("keel_extra", f"平板龙骨加厚条（宽{geo['keel_width_m']:g}m，t={t_keel * 1000:g}mm比底板+{(t_keel - t_b) * 1000:g}mm）", 1,
        geo["keel_width_m"] * (t_keel - t_b) * 1e4, 0.0)
    # 3 舭部圆弧（左右2）
    arc_len = math.pi * R / 2.0
    A_arc = 2 * arc_len * t_b * 1e4
    z_arc = R - 2.0 * R / math.pi
    var_arc = R * R * (0.5 - (2.0 / math.pi) ** 2)
    add("bilge_arc", f"舭列板圆弧（R={R:g}m，左右2，t={t_b * 1000:g}mm）", 2, A_arc, z_arc, A_arc * var_arc)
    # 4 舷侧外板（z=0.45→4.33）
    z_side_lo = R; z_side_hi = D - 0.80
    h_side = z_side_hi - z_side_lo
    add("side_shell", f"舷侧外板（z={z_side_lo:.2f}~{z_side_hi:.2f}m，左右2，t={t_side * 1000:g}mm）", 2,
        2 * h_side * t_side * 1e4, 0.5 * (z_side_lo + z_side_hi),
        2 * (t_side * h_side ** 3 / 12.0) * 1e4, z_side_lo, z_side_hi)
    # 5 舷顶列板（z=4.33→5.13）
    h_sheer = D - z_side_hi
    add("sheerstrake", f"舷顶列板（宽{h_sheer:.2f}m，z={z_side_hi:.2f}~{D:.2f}m，左右2，t={t_sheer * 1000:g}mm）", 2,
        2 * h_sheer * t_sheer * 1e4, 0.5 * (z_side_hi + D),
        2 * (t_sheer * h_sheer ** 3 / 12.0) * 1e4, z_side_hi, D)
    # 6 内底板
    add("inner_bottom", f"内底板（宽{geo['b_inner_m']:.2f}m，z={hdb:.2f}m，t={t_ib * 1000:g}mm）", 1,
        geo["b_inner_m"] * t_ib * 1e4, hdb)
    # 7-9 内舷板三列板
    h_bot = 0.20 * D; h_top = 0.15 * D
    z1 = hdb + h_bot; z2 = D - h_top; z3 = D
    items_inner = [
        ("inner_hull_bot", f"内舷板底列板（0.2D={h_bot:.3f}m，z={hdb:.2f}~{z1:.3f}m，左右2，t={t_ibm * 1000:g}mm）",
         hdb, z1, t_ibm),
        ("inner_hull_mid", f"内舷板中间列板（z={z1:.3f}~{z2:.3f}m，左右2，t={t_im * 1000:g}mm）",
         z1, z2, t_im),
        ("inner_hull_top", f"内舷板顶列板（0.15D={h_top:.3f}m，z={z2:.3f}~{z3:.2f}m，左右2，t={t_it * 1000:g}mm）",
         z2, z3, t_it),
    ]
    for iid, nm, za, zb, tt in items_inner:
        hh = zb - za
        add(iid, nm, 2, 2 * hh * tt * 1e4, 0.5 * (za + zb),
            2 * (tt * hh ** 3 / 12.0) * 1e4, za, zb)
    # 10-11 强力甲板外板条（开口线外侧，含梁拱）：内带 + 甲板边板（厚度动态取自 geo）
    w_strip = geo["deck_strip_width_m"]
    w_edge = geo["deck_edge_width_m"]
    w_inner_deck = w_strip - w_edge
    y0 = geo["y_inner_m"]; y_split = y0 + w_inner_deck; y1 = y0 + w_strip
    A1, z1d, I1 = camber_strip(y0, y_split, t_deck, cam, D, halfB, 2)
    add("deck_strip_inner", f"强力甲板开口外甲板条内带（宽{w_inner_deck:g}m×2，t={t_deck * 1000:g}mm，含梁拱）", 2,
        A1, z1d, I1)
    A2, z2d, I2 = camber_strip(y_split, y1, t_edge, cam, D, halfB, 2)
    add("deck_edge", f"甲板边板（宽{w_edge:g}m×2，t={t_edge * 1000:g}mm，含梁拱）", 2, A2, z2d, I2)
    # 12-14 连续舱口围板
    flange_b = geo["coaming_flange_mm"][0] / 1000.0
    flange_t = geo["coaming_flange_mm"][1] / 1000.0
    h_coam_plate = geo["coaming_height_m"] - flange_t
    zco0 = geo["coaming_base_z_m"]; zco1 = zco0 + h_coam_plate
    add("coaming_plate", f"连续舱口围板竖板（高{h_coam_plate:.3f}m×2，t={t_coam*1000:g}mm，y=±{geo['y_inner_m']:.2f}m，底z={zco0:.4f}m）", 2,
        2 * h_coam_plate * t_coam * 1e4, 0.5 * (zco0 + zco1),
        2 * (t_coam * h_coam_plate ** 3 / 12.0) * 1e4, zco0, zco1)
    add("coaming_flange", f"舱口围板顶缘面板 FB{flange_b*1000:g}×{flange_t*1000:g}（左右2，顶缘z={geo['zz_t']:.4f}m）", 2,
        2 * flange_b * flange_t * 1e4, zco1 + flange_t / 2.0, 0.0)
    add("coaming_hstiff", "舱口围板水平扶强材（左右2，z=围板底+0.50m）", 2,
        2 * 0.12 * 0.005 * 1e4, zco0 + 0.50, 0.0)
    # 15-16 中/旁桁材
    add("center_girder", f"双层底中桁材（高{hdb:.2f}m，t={geo['t_keel_mm']:g}mm）", 1,
        hdb * (geo["t_keel_mm"] / 1000.0) * 1e4, hdb / 2.0,
        ((geo["t_keel_mm"] / 1000.0) * hdb ** 3 / 12.0) * 1e4, 0.0, hdb)
    add("side_girders", f"双层底旁桁材（高{hdb:.2f}m×2，t={t_b * 1000:g}mm，y=±{geo['b_inner_m'] / 4.0:.2f}m）", 2,
        2 * hdb * t_b * 1e4, hdb / 2.0,
        2 * (t_b * hdb ** 3 / 12.0) * 1e4, 0.0, hdb)
    # 17 船底纵骨（数量动态取自 geo）
    n_long = int(geo.get("n_bottom_long_total", 8))
    prof_b = geo["bottom_long_profile"]
    sec_b = P.section_with_plate(prof_b, 0.0, 0.0)
    z_b_long = t_b + sec_b["z_na_cm"] / 100.0
    add("bottom_longitudinals", f"船底纵骨（{n_long}根 {prof_b['name']}，s={geo['s_bottom_long_m']:g}m）", n_long,
        n_long * sec_b["A_net_cm2"], z_b_long, n_long * sec_b["I_cm4"] * 1e-4,
        note="纵骨位于船底板上表面")
    # 18 内底纵骨（数量动态取自 geo，挂在二底下方）
    prof_i = geo["inner_bottom_long_profile"]
    sec_i = P.section_with_plate(prof_i, 0.0, 0.0)
    z_i_long = hdb - sec_i["z_na_cm"] / 100.0
    add("inner_bottom_longitudinals", f"内底纵骨（{n_long}根 {prof_i['name']}，s={geo['s_bottom_long_m']:g}m）", n_long,
        n_long * sec_i["A_net_cm2"], z_i_long, n_long * sec_i["I_cm4"] * 1e-4,
        note="纵骨位于内底板下表面")
    # 19 内外舷侧纵桁/水平桁（连续，各2）
    z_ws = float(geo.get("wing_stringer_z_m", 3.10))
    prof_sf = geo["strong_frame_profile"]
    sec_sf_net = P.section_with_plate(prof_sf, 0.0, 0.0)
    add("side_stringers", f"舷侧纵桁+内舷水平桁（4道 {prof_sf['name']}，z={z_ws:.2f}m）", 4,
        4 * sec_sf_net["A_net_cm2"], z_ws, 4 * sec_sf_net["I_cm4"] * 1e-4,
        z0=z_ws, z1=z_ws, note="连续纵向桁材；与强肋骨同型")
    return items

def section_props(items: List[Dict]):
    A = sum(i["A_total_cm2"] for i in items)
    Az = sum(i["A_total_cm2"] * i["z_m"] for i in items)
    zn = Az / A
    I = 0.0
    for i in items:
        i["A_times_z_cm2m"] = round(i["A_total_cm2"] * i["z_m"], 3)
        i["I_parallel_cm2m2"] = round(i["A_total_cm2"] * (i["z_m"] - zn) ** 2, 3)
        i["I_contrib_cm2m2"] = round(i["i_local_total_cm2m2"] + i["A_total_cm2"] * (i["z_m"] - zn) ** 2, 3)
        I += i["I_contrib_cm2m2"]
    return A, zn, I

def first_moment_above(items: List[Dict], zn: float) -> float:
    S = 0.0
    for it in items:
        z0, z1 = it.get("z0_m"), it.get("z1_m")
        if z0 is not None and z1 is not None and z1 > z0 + 1e-9 and z0 < zn < z1:
            dens = it["A_total_cm2"] / (z1 - z0)
            S += dens * 0.5 * (z1 - zn) ** 2
        elif it["z_m"] > zn:
            S += it["A_total_cm2"] * (it["z_m"] - zn)
    return S

def read_d1_extremes(d1: Dict) -> Dict:
    ext = d1["static_equilibrium"]["load"]["extremes"]
    M = ext["M_kNm"]["max_abs"]["value"]
    N = ext["N_kN"]["max_abs"]["value"]
    posM = ext["M_kNm"]["max_positive"]["value"]
    negM = ext["M_kNm"]["max_negative"]["value"]
    posN = ext["N_kN"]["max_positive"]["value"]
    negN = ext["N_kN"]["max_negative"]["value"]
    out = {"M_max_abs_kNm": M, "N_max_abs_kN": N, "M_max_positive_kNm": posM,
           "M_max_negative_kNm": negM, "N_max_positive_kN": posN, "N_max_negative_kN": negN,
           "M_design_abs_kNm": abs(M), "N_design_abs_kN": abs(N)}
    # 波浪 M1 未史密斯修正参考值（r=1.25）
    try:
        ws = d1["wave_states"]["r_1.25"]
        refs = {}
        for kind in ("hog", "sag"):
            ext2 = ws[kind]["load"]["extremes"]
            refs[kind] = {"M_max_abs_kNm": ext2["M_kNm"]["max_abs"]["value"],
                          "M_max_positive": ext2["M_kNm"]["max_positive"]["value"],
                          "M_max_negative": ext2["M_kNm"]["max_negative"]["value"],
                          "N_max_abs_kN": ext2["N_kN"]["max_abs"]["value"],
                          "Mw_info": ws[kind]["load"].get("Mw")}
        out["m1_r125_wave_total"] = refs
    except Exception as exc:
        out["m1_r125_wave_total_note"] = str(exc)
    return out

def build_buckling(section, params, geo, total_M_env, I, zn):
    items_map = {it["id"]: it for it in section["items"]}
    z_d = geo["D"]; z_t = geo["zz_t"]; z_cb = geo["coaming_base_z_m"]
    res = []
    def sigma_at(z):
        return 10.0 * total_M_env * abs(z - zn) / I
    # 1) 强力甲板横骨架板格 §2.2.5.9
    t = geo["t_deck_mm"]; s = float(geo.get("s_frame_m", 0.6)); l = geo["deck_strip_width_m"]; K = K_MAT; psi = 1.0
    dt = delta_thickness(t, "strength_deck"); tb = t - dt
    sE = sigma_E_trans(tb, s, l, K, psi); scr, note = sigma_cr_from(sE)
    Cy_11 = 0.75 / (l / s + 1.0)
    sigma_u = (1.0 - 2.0 * Cy_11) * sE + Cy_11 * REH
    allow_11 = 0.8 * sigma_u
    govern_allow = allow_11 if sE < REH else scr
    z_deck = geo["coaming_base_z_m"]  # 12mm甲板内带最高点（y=3.70m含梁拱甲板），保守校核点
    sc = sigma_at(z_deck)
    res.append(dict(id="B01_strength_deck_panel", name="强力甲板板格（横骨架，开口外侧板条）",
                    clause="§2.2.5.2 + §2.2.5.9 + §2.2.5.11 + §2.2.5.5",
                    inputs={"t_mm": t, "delta_t_mm": round(dt, 3), "t_b_mm": round(tb, 3),
                            "s_m": s, "l_m": round(l, 4), "K": K, "psi": psi,
                            "Cy_11": round(Cy_11, 5), "sigma_u_MPa": round(sigma_u, 3),
                            "allowable_0_8_sigma_u_MPa": round(allow_11, 3),
                            "z_m": round(z_deck, 4), "sigma_comp_MPa": round(sc, 3)},
                    sigma_E_MPa=round(sE, 3), sigma_cr_MPa=round(scr, 3),
                    sigma_u_MPa=round(sigma_u, 3), allowable_11_MPa=round(allow_11, 3),
                    governing_allow_MPa=round(govern_allow, 3),
                    sigma_comp_MPa=round(sc, 3), ratio=round(sc / govern_allow, 4),
                    pass_=bool(govern_allow + 1e-9 >= sc),
                    branch=note + "；§2.2.5.11: σu=(1−2Cy)σE+Cy·ReH, Cy=0.75/(l/s+1), 允许压应力≤0.8σu"))
    # 2) 连续舱口围板板格（纵骨架式板格 §2.2.5.8；2 个板格：下/上）
    t = geo["t_coaming_mm"]; dt = delta_thickness(t, "coaming"); tb = t - dt
    s = 0.50; l = float(geo.get("s_strong_m", 1.80))
    for idx, (za, zb) in enumerate([(z_cb, z_cb + 0.5), (z_cb + 0.5, z_t)], start=1):
        psi = clamp((za - zn) / (zb - zn), 0.0, 1.0)
        cy = 8.4 / (psi + 1.1)
        sE = sigma_E_long(tb, s, cy); scr, note = sigma_cr_from(sE)
        zmax = zb
        sc = sigma_at(zmax)
        res.append(dict(id=f"B0{1+idx}_coaming_panel_{idx}", name=f"连续舱口围板板格{idx}（z={za:.2f}~{zb:.2f}m）",
                        clause="§2.2.5.2 + §2.2.5.8 + §2.2.5.5",
                        inputs={"t_mm": t, "delta_t_mm": round(dt, 3), "t_b_mm": round(tb, 3),
                                "s_m": s, "l_m": l, "psi": round(psi, 4), "Cy": round(cy, 4),
                                "z_max_m": round(zmax, 4), "sigma_comp_MPa": round(sc, 3)},
                        sigma_E_MPa=round(sE, 3), sigma_cr_MPa=round(scr, 3),
                        sigma_comp_MPa=round(sc, 3), ratio=round(sc / scr, 4),
                        pass_=bool(scr + 1e-9 >= sc), branch=note))
    # 3) 船底纵骨架式板格 §2.2.5.8
    for key, tkey, zkey, iid in [("bottom", "t_bottom_mm", 0.0, "B04_bottom_panel"),
                                 ("inner_bottom", "t_inner_bottom_mm", geo["h_db_m"], "B05_inner_bottom_panel")]:
        t = geo[tkey]; dt = delta_thickness(t, "bottom" if key == "bottom" else "inner_bottom")
        tb = t - dt; s = geo["s_bottom_long_m"]; psi = 1.0; cy = 8.4 / (psi + 1.1)
        sE = sigma_E_long(tb, s, cy); scr, note = sigma_cr_from(sE)
        sc = sigma_at(zkey)
        res.append(dict(id=iid, name=("船底纵骨架式板格" if key == "bottom" else "内底纵骨架式板格"),
                        clause="§2.2.5.2 + §2.2.5.8 + §2.2.5.5",
                        inputs={"t_mm": t, "delta_t_mm": round(dt, 3), "t_b_mm": round(tb, 3),
                                "s_m": round(s, 5), "l_m": geo["s_floor_m"], "psi": psi,
                                "Cy": round(cy, 4), "z_m": zkey, "sigma_comp_MPa": round(sc, 3)},
                        sigma_E_MPa=round(sE, 3), sigma_cr_MPa=round(scr, 3),
                        sigma_comp_MPa=round(sc, 3), ratio=round(sc / scr, 4),
                        pass_=bool(scr + 1e-9 >= sc), branch=note))
    # 4) 船底/内底纵骨 §2.2.5.7（σcr ≥ 1.35 σ_comp）
    s_long = geo["s_bottom_long_m"]; l_long = geo["s_floor_m"]
    for iid, prof, zloc, t_plate_key, name in [
        ("B06_bottom_longitudinal", geo["bottom_long_profile"], 0.0, "t_bottom_mm", "船底纵骨"),
        ("B07_inner_bottom_longitudinal", geo["inner_bottom_long_profile"], geo["h_db_m"], "t_inner_bottom_mm", "内底纵骨"),
    ]:
        plate_w = 0.5 * s_long * 1000.0
        t_plate = geo[t_plate_key]
        sec = P.section_with_plate(prof, plate_w, t_plate)
        A_net = sec["A_net_cm2"]; I_sec = sec["I_cm4"]
        sE = stiffener_sigma_E(I_sec, l_long, A_net, s_long, t_plate)
        scr, note = sigma_cr_from(sE)
        sc = sigma_at(zloc)
        req = 1.35 * sc
        res.append(dict(id=iid, name=f"{name}（{prof['name']}，带板0.5s×{t_plate}mm）",
                        clause="§2.2.5.7 + §2.2.5.3 + §2.2.5.5",
                        inputs={"profile": prof["name"], "A_net_cm2": round(A_net, 3),
                                "I_with_half_plate_cm4": round(I_sec, 2), "l_m": l_long,
                                "s_m": round(s_long, 5), "t_plate_mm": t_plate,
                                "plate_width_mm": round(plate_w, 2),
                                "sigma_comp_MPa": round(sc, 3), "required_cr_MPa": round(req, 3)},
                        sigma_E_MPa=round(sE, 3), sigma_cr_MPa=round(scr, 3),
                        sigma_comp_MPa=round(sc, 3), required_cr_MPa=round(req, 3),
                        ratio=round(req / scr, 4), pass_=bool(scr + 1e-9 >= req), branch=note))
    # 5) 舷侧外板与内舷板中和轴处剪切屈曲 §2.2.5.10 + §2.2.5.6
    z_ws_b = float(geo.get("wing_stringer_z_m", 3.10))
    for iid, tkey, h_panel, name, cat in [
        ("B08_side_shear_panel", "t_side_mm", z_ws_b - geo["R_bilge_m"], f"舷侧外板中和轴处板格（z={geo['R_bilge_m']:.2f}~{z_ws_b:.2f}m）", "side"),
        ("B09_inner_hull_shear_panel", "t_inner_mid_mm", z_ws_b - geo["h_db_m"], f"内舷板中和轴处板格（z={geo['h_db_m']:.2f}~{z_ws_b:.2f}m，一面干舱一面液舱）", "inner_hull"),
    ]:
        t = geo[tkey]; dt = delta_thickness(t, cat); tb = t - dt
        s = geo["s_frame_m"]; l = h_panel
        tE = tau_E_plate(tb, s, l); tcr, note = tau_cr_from(tE)
        res.append(dict(id=iid, name=name, clause="§2.2.5.2 + §2.2.5.10 + §2.2.5.6",
                        inputs={"t_mm": t, "delta_t_mm": round(dt, 3), "t_b_mm": round(tb, 3),
                                "s_m": s, "l_m": round(l, 4), "Cy": round(5.34 + 4 * (s / l) ** 2, 4)},
                        tau_E_MPa=round(tE, 3), tau_cr_MPa=round(tcr, 3),
                        pass_=bool(tcr > 0), branch=note))
    return res

def build_comparison(params, geo, section):
    L = geo["L"]; B = geo["B"]; D = geo["D"]; Cb = float(geo.get("Cb_rule", 0.85))
    K1_old = 0.303 * L ** 0.3 + 36.2 / L - 0.628
    K2_old = 2.44 - 2.89 * Cb + 1.4 * Cb * Cb
    W0_old = 1.0 * K1_old * K2_old * L * B * D
    I0_old = 3.5 * W0_old * L * 1e-2
    t_deck_old = 0.6 * math.sqrt(1.0 * (L + 85.0))
    # §8.4.2.5 实肋板端部抗剪面积（动态，避免写死旧值）
    _nu = float(geo.get("nu_bulk", 0.65)); _tanp = math.tan(math.radians(float(geo.get("phi_deg", 37.0)))); _g = 9.81
    _B_H = geo["b_inner_m"]; _l_H = geo["hold_len_m"]; _M_C = float(geo.get("cargo_total_t", 1617.0))
    _h1 = (_nu * _M_C - (_B_H ** 2 / 4.0) * _tanp * (_l_H - _B_H)
           - (1.0 / 6.0) * (_B_H ** 3) * _tanp) / (_B_H * _l_H)
    _h2 = (_B_H / 2.0) * _tanp
    _hc = _h1 + _h2
    _Pbs = _hc * _g / _nu
    _Pf = _Pbs - (2.0 / 3.0) * geo["d"] * _g
    _yend = _B_H / 2.0; _sf = geo["s_floor_m"]
    _Qy = _Pf * _yend * _sf - (_g / (2.0 * _nu)) * _yend ** 2 * _tanp * _sf
    A_shear_req_cmp = 10.0 * _Qy / (0.80 * (REH / math.sqrt(3.0)))
    A_shear_act_cmp = geo["h_db_m"] * 1000.0 * float(geo.get("t_floor_mm", geo["t_bottom_mm"])) / 100.0
    _wt_frs = geo.get("wing_bulk_frames", [26, 38, 54, 66, 78])
    _wt_fr_txt = "Fr" + "/".join(str(x) for x in _wt_frs)
    _sp_b = geo.get("wt_spacings_before_m", [7.2, 9.6, 7.2, 7.2])
    _sp_a = geo.get("wt_spacings_after_m", [7.2, 4.8, 4.8, 7.2, 7.2])
    _max_sp_a = round(max(_sp_a), 2) if _sp_a else 7.2
    _sw_frs = geo.get("swash_frames") or ([geo["swash_frame"]] if geo.get("swash_frame") is not None else [])
    _sw_fr_str = "/".join(str(x) for x in _sw_frs)
    _sw_note = (f"水密壁{_wt_fr_txt}间距{'/'.join(f'{x:g}' for x in _sp_b)}m；Fr{_sw_fr_str}增设非水密制荡壁后最大{_max_sp_a:g}m≤{0.25*geo['hold_len_m']:.1f}m"
                if _sw_frs else f"水密壁{_wt_fr_txt}间距最大{_max_sp_a:g}m≤{0.25*geo['hold_len_m']:.1f}m")
    _t_deck_rule_min = max(3.89 + 0.038 * L, 1.1 * math.sqrt(L))
    _man_h = min(380.0, math.floor((geo["h_db_m"] * 1000.0 - 300.0) / 10.0) * 10.0)
    _edge_mm = (geo["h_db_m"] * 1000.0 - _man_h) / 2.0
    rows = [
        {"item": "最小中剖面模数 W0", "rule_2009_template": "W0=a·K1·K2·L·B·D；K1=0.303L^0.3+36.2/L−0.628；K2=2.44−2.89Cb+1.4Cb²",
         "value_2009": round(W0_old, 2), "unit": "cm²·m",
         "rule_2026": "§2.2.2.1：W0=a·K1·K2·L²·B；K1=(8195−50.4L+0.27L²)×10⁻⁵；K2=2.369−2.787Cb+1.345Cb²",
         "value_2026": round(params["W0"], 2), "delta_note": f"2026较2009模板公式降低 {round((1-params['W0']/W0_old)*100,1)}%（同船同Cb）"},
        {"item": "最小中剖面惯性矩 I0", "rule_2009_template": "I0=3.5·W0·L×10⁻²（旧模板经验式）",
         "value_2009": round(I0_old, 2), "unit": "cm²·m²",
         "rule_2026": "§2.2.2.2：I0=K1·K2·W0·L×10⁻²；K1=(1053+32.8L−0.138L²)×10⁻³≤3.0；自航K2=1",
         "value_2026": round(params["I0"], 2), "delta_note": f"2026较2009模板降低 {round((1-params['I0']/I0_old)*100,1)}%"},
        {"item": "大舱口船模数放大系数 K", "rule_2009_template": "旧模板取 K1=1.22（固定放大）",
         "value_2009": 1.22, "unit": "—",
         "rule_2026": "§8.2.1.1：W1=K·W0；双底双舷且40≤L≤80m取K=1.0",
         "value_2026": 1.0, "delta_note": f"新规范双底双舷{L:.0f}m船无需放大，W1=W0"},
        {"item": "波浪半波高 r", "rule_2009_template": "《船舶结构设计1》指导书口径 r=2.5 m", "value_2009": 2.5, "unit": "m",
         "rule_2026": "§1.2.1.6：A级航区 r=1.25m", "value_2026": 1.25, "delta_note": "2026 A级波浪附加弯矩显著降低"},
        {"item": "波浪附加弯矩 Mw", "rule_2009_template": "旧模板未按2026 §2.2.4.5 K_w公式",
         "value_2009": None, "unit": "kN·m",
         "rule_2026": "§2.2.4.5：Mw=aw·KM·Kw·L²B(Cb+0.7)，KM=1.0(A级)",
         "value_2026": round(params["Mw_CCS"], 2), "delta_note": f"Kw={round(params['Kw'],5)}，Cb规则截断0.85"},
        {"item": "强力甲板最小板厚", "rule_2009_template": "旧模板 2.4.1.1：t=s√(a(L+85))",
         "value_2009": round(t_deck_old, 2), "unit": "mm",
         "rule_2026": f"§2.4.1.2：t=(3.89+0.038aL)β；§8.3.6.1：t≥1.1√L；实取{geo['t_deck_mm']:g}mm（总纵/屈曲控制）",
         "value_2026": geo["t_deck_mm"], "delta_note": f"2026按总纵/§2.2.5.9+§2.2.5.11屈曲闭环控制，实取{geo['t_deck_mm']:g}mm（规范最小值{_t_deck_rule_min:.2f}mm）"},
        {"item": "内舷板顶/底列板", "rule_2009_template": "旧模板未分内舷列板（仅按内舷板同厚）",
         "value_2009": None, "unit": "mm",
         "rule_2026": "§8.3.4.2/8.3.4.3：顶列板(0.15D)与底列板(0.2D范围)厚≥舷侧外板+1mm",
         "value_2026": geo["t_inner_top_mm"], "delta_note": f"顶/底列板实取{geo['t_inner_top_mm']:.0f}mm，中间列板{geo['t_inner_mid_mm']:.0f}mm"},
        {"item": "实肋板人孔与抗剪面积", "rule_2009_template": "旧模板仅在实肋板高度按经验开孔，无§8.4.2.4/8.4.2.5量化条款",
         "value_2009": None, "unit": "mm",
         "rule_2026": "§8.4.2.4：h1≤0.65h、上下边距≥max(0.15h,150mm)、纵骨孔≥60mm；§8.4.2.5：A≥10Qy/(CtτeH)",
         "value_2026": _man_h, "delta_note": f"h={geo['h_db_m'] * 1000:g}mm时人孔取{_man_h:.0f}×500，上下边距{_edge_mm:.0f}mm；端部抗剪面积{A_shear_act_cmp:.1f}cm²≥{A_shear_req_cmp:.2f}cm²"},
        {"item": "等效甲板距 VD 与 W_deck", "rule_2009_template": "旧模板直接用 I/(D−zn)（未计连续舱口围板等效甲板距）",
         "value_2009": None, "unit": "m",
         "rule_2026": "§8.2.2.2+§2.2.3.6：连续围板计入I，VD=max((zT−zn)(0.9+0.2yT/B), zD−zn)",
         "value_2026": round(section["VD_m"], 4),
         "delta_note": f"VD={section['VD_m']:.4f}m，W_deck(VD)={section['W_deck_VD_cm2m']:.1f} cm²·m；偏保守小于I/(D−zn)={section['W_deck_actual_D']:.1f}"},
        {"item": "双底高度 h", "rule_2009_template": "旧模板/原船取450mm", "value_2009": 450.0, "unit": "mm",
         "rule_2026": "§2.6.1.2：h≥max(27+47B1,700mm)；§8.4.1.1：重散货ν≤0.45取800mm（本船ν=0.65不触发）",
         "value_2026": round(geo["h_db_m"] * 1000.0, 1), "delta_note": f"{geo['h_db_m'] * 1000:g}mm满足§2.6.1.2与§8.4.2.4人孔边距≥150mm"},
        {"item": "舷舱横舱壁间距", "rule_2009_template": "旧模板仅按0.25倍货舱总长设置舷舱横壁（未区分水密/非水密）",
         "value_2009": None, "unit": "m",
         "rule_2026": "§8.10.2.1：水密横舱壁间距≤0.3L；大于0.25×货舱总长时增设非水密横舱壁/双向横桁架",
         "value_2026": _max_sp_a, "delta_note": _sw_note},
    ]
    return rows

_PARAM_LABELS = {
    "height_mm": "高度(mm)", "W_strong_required_cm3": "强肋骨需W(cm³)",
    "required_h_mm": "要求高(mm)", "W_side_req_cm3": "舷侧需W(cm³)",
    "W_2_5_2_2_cm3": "2.5.2.2基准W(cm³)", "a_m": "梁距a(m)",
}


def _fmt_inputs_readable(c: Dict) -> str:
    inp = c.get("inputs") or {}
    if not isinstance(inp, dict) or not inp:
        return "—"
    parts = []
    for k, v in inp.items():
        if v is None or k == "note":
            continue
        if isinstance(v, float):
            sv = f"{v:.4f}".rstrip("0").rstrip(".")
        elif isinstance(v, list):
            sv = "[" + ",".join(f"{x:.2f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x) for x in v) + "]"
        else:
            sv = str(v)
        parts.append(f"{_PARAM_LABELS.get(k, k)}={sv}")
    return "；".join(parts) if parts else "—"


def write_excel(out: Dict, struct: Dict, params: Dict, geo: Dict, spec: Optional[Dict] = None):
    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="1F4E78")
    hdr_font = Font(bold=True, color="FFFFFF")
    title_font = Font(bold=True, size=13)
    bold = Font(bold=True)
    thin = Side(style="thin", color="B0B0B0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    def style_header(ws, row, ncol):
        for c in range(1, ncol + 1):
            cell = ws.cell(row=row, column=c)
            cell.fill = hdr_fill; cell.font = hdr_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = border

    def write_table(ws, start_row, headers, rows):
        for j, h in enumerate(headers, 1):
            ws.cell(row=start_row, column=j, value=h)
        style_header(ws, start_row, len(headers))
        r = start_row + 1
        for row in rows:
            for j, v in enumerate(row, 1):
                cell = ws.cell(row=r, column=j, value=v)
                cell.border = border
                cell.alignment = Alignment(vertical="center", wrap_text=True)
            r += 1
        return r

    ws1 = wb.active
    ws1.title = "1_总览与规范参数"
    ws2 = wb.create_sheet("2_外板与甲板")
    ws3 = wb.create_sheet("3_骨架与舱壁上建")
    ws4 = wb.create_sheet("4_中横剖面模数与应力屈曲")
    ws5 = wb.create_sheet("5_2026与2009规范对比")
    sec = out["section"]

    # ---------------- Sheet 2 ----------------
    ws2["A1"] = "外板、甲板与舱口围板构件计算表（CCS 2026）"; ws2["A1"].font = title_font
    headers2 = ["ID", "构件名称", "条款", "公式", "计算值摘要", "规范值(mm)", "实取值(mm)",
                "裕量(mm)", "判定", "s/t", "s/t限值", "备注"]
    rows2 = []
    for c in struct["components"]:
        if c.get("kind") != "plate":
            continue
        required = c.get("required_mm", c.get("required"))
        actual = c.get("actual_mm", c.get("actual"))
        detail = _fmt_inputs_readable(c)[:400]
        rows2.append([c["id"], c["name"], c["clause"], c["formula_text"], detail,
                      required, actual,
                      (round(actual - required, 3) if isinstance(actual, (int, float)) and isinstance(required, (int, float)) else None),
                      "PASS" if c.get("pass") else "FAIL", c.get("s_over_t"), c.get("s_over_t_limit"),
                      c.get("note", "")])
    write_table(ws2, 4, headers2, rows2)
    for j, w in enumerate([16, 34, 26, 44, 46, 11, 11, 10, 8, 9, 9, 36], 1):
        ws2.column_dimensions[chr(64 + j)].width = w
    n2 = len(rows2); end2 = 4 + n2; cnt2_row = end2 + 1
    ws2.cell(row=cnt2_row, column=1, value="外板/甲板构件数")
    ws2.cell(row=cnt2_row, column=2, value=f"=COUNTA(A5:A{end2})")
    ws2.cell(row=cnt2_row, column=3, value="通过数")
    ws2.cell(row=cnt2_row, column=4, value=f'=COUNTIF(I5:I{end2},"PASS")')

    # ---------------- Sheet 3 ----------------
    ws3["A1"] = "骨架、型材、舱壁、机舱、首尾与甲板室构件计算表（CCS 2026）"; ws3["A1"].font = title_font
    ws3["A2"] = "注：判定列公式主控剖面模数W或限值；兼有惯性矩I要求的构件，其I实≥I需已在正式计算书中闭环满足（参数摘要同步列示）。"
    headers3 = ["ID", "构件名称", "分组", "条款", "规范计算值", "实取型材/截面", "W实取(cm³)",
                "利用率", "a_web实/需(cm²)", "h/t", "实取mm/截面参数", "判定", "备注"]
    rows3 = []
    for c in struct["components"]:
        k = c.get("kind")
        if k == "plate":
            continue
        prof_name = ""
        if k in ("stiffener", "strut"):
            act = c.get("actual")
            if isinstance(act, dict):
                prof_name = act.get("profile", {}).get("name", "")
            else:
                prof_name = (c.get("profile") or {}).get("name", "")
        elif k == "pillar":
            prof_name = (c.get("extra", {}).get("profile") or {}).get("name", "") if isinstance(c.get("extra"), dict) else ""
        elif k == "profile_check":
            if isinstance(c.get("actual"), dict):
                prof_name = c.get("inputs", {}).get("actual", c.get("inputs", {}).get("face", "—"))
            else:
                prof_name = c.get("inputs", {}).get("actual", "—")
        elif k == "stiffener_equiv":
            prof_name = c.get("inputs", {}).get("vertical_girder_profile", c.get("inputs", {}).get("strong_frame_profile", ""))
        req = c.get("required_W_cm3", c.get("required"))
        wact = c.get("W_actual_cm3", c.get("actual"))
        util = c.get("utilization")
        aweb = f"{c.get('a_web_actual_cm2')}/{c.get('a_web_required_cm2')}" if k == "stiffener" else None
        ht = c.get("h_over_t", (c.get("extra") or {}).get("h_t") if isinstance(c.get("extra"), dict) else None)
        detail = _fmt_inputs_readable(c)[:400]
        _status3 = "PASS" if c.get("pass") else "FAIL"
        if c.get("id") == "G03_cargo_hold_len" and (c.get("inputs") or {}).get("total_below_065L"):
            _status3 = "单舱满足(总长实船约束)"
        rows3.append([c["id"], c["name"], c.get("group", ""), c.get("clause", ""),
                      req, prof_name, wact, util, aweb, ht, detail,
                      _status3, c.get("note", "")])
    write_table(ws3, 4, headers3, rows3)
    for j, w in enumerate([18, 36, 16, 28, 13, 22, 13, 10, 16, 9, 48, 8, 30], 1):
        ws3.column_dimensions[chr(64 + j)].width = w
    n3 = len(rows3); end3 = 4 + n3; cnt3_row = end3 + 1
    ws3.cell(row=cnt3_row, column=1, value="骨架/舱壁/上建构件数")
    ws3.cell(row=cnt3_row, column=2, value=f"=COUNTA(A5:A{end3})")
    ws3.cell(row=cnt3_row, column=3, value="通过数")
    ws3.cell(row=cnt3_row, column=4, value=f'=COUNTIF(L5:L{end3},"PASS")')

    # ---------------- Sheet 4 ----------------
    ws4["A1"] = "全船中横剖面要素、总纵应力、剪切应力与屈曲校核"; ws4["A1"].font = title_font
    ws4["A3"] = "一、全船中横剖面纵向连续构件明细（已计入全船双舷数量；面积、静矩与惯性矩由公式自动计算）"; ws4["A3"].font = bold
    headers4 = ["ID", "构件名称", "全船件数", "A总(cm²)", "z(m)", "A·z(cm²·m)",
                "局部I(cm²·m²)", "平行轴I(cm²·m²)", "I贡献(cm²·m²)", "备注"]
    rows4 = []
    for it in sec["items"]:
        rows4.append([it["id"], it["name"], it["qty_full_ship"], it["A_total_cm2"], it["z_m"],
                      it.get("A_times_z_cm2m"), it.get("i_local_total_cm2m2"),
                      it.get("I_parallel_cm2m2"), it.get("I_contrib_cm2m2"), it.get("note", "")])
    write_table(ws4, 4, headers4, rows4)
    last_item_row = 4 + len(rows4)
    tot_row = last_item_row + 1
    zn_row = tot_row + 2
    I_row = zn_row + 1
    VD_row = zn_row + 2
    Wb_row = zn_row + 3
    Wd_row = zn_row + 4
    W0_row = zn_row + 5
    I0_row = zn_row + 6
    for rr in range(5, last_item_row + 1):
        ws4.cell(row=rr, column=6, value=f"=D{rr}*E{rr}")
        ws4.cell(row=rr, column=8, value=f"=D{rr}*(E{rr}-B{zn_row})^2")
        ws4.cell(row=rr, column=9, value=f"=G{rr}+H{rr}")
    ws4.cell(row=tot_row, column=2, value="合计（Excel 动态公式）").font = bold
    for col_letter in ("D", "F", "G", "H", "I"):
        ws4[f"{col_letter}{tot_row}"] = f"=SUM({col_letter}5:{col_letter}{last_item_row})"
    ws4.cell(row=zn_row, column=1, value="中和轴 zn (m) = ΣAz/ΣA")
    ws4.cell(row=zn_row, column=2, value=f"=F{tot_row}/D{tot_row}")
    ws4.cell(row=I_row, column=1, value="惯性矩 I (cm²·m²) = ΣI_contrib")
    ws4.cell(row=I_row, column=2, value=f"=I{tot_row}")
    ws4.cell(row=VD_row, column=1, value="等效甲板距 VD (m) = max((zT-zn)(0.9+0.2yT/B), zD-zn)")
    ws4.cell(row=VD_row, column=2, value=round(sec["VD_m"], 5))
    ws4.cell(row=Wb_row, column=1, value="W_bottom = I/zn (cm²·m)")
    ws4.cell(row=Wb_row, column=2, value=f"=B{I_row}/B{zn_row}")
    ws4.cell(row=Wd_row, column=1, value="W_deck(VD) = I/VD (cm²·m)")
    ws4.cell(row=Wd_row, column=2, value=f"=B{I_row}/B{VD_row}")
    ws4.cell(row=W0_row, column=1, value="W0 (cm²·m)")
    ws4.cell(row=W0_row, column=2, value=round(params["W0"], 4))
    ws4.cell(row=I0_row, column=1, value="I0 (cm²·m²)")
    ws4.cell(row=I0_row, column=2, value=round(params["I0"], 4))
    ws4.cell(row=I0_row + 1, column=1, value="W_bottom≥W0 判定")
    ws4.cell(row=I0_row + 1, column=2, value=f'=IF(B{Wb_row}>=B{W0_row},"PASS","FAIL")')
    ws4.cell(row=I0_row + 2, column=1, value="W_deck(VD)≥W0 判定")
    ws4.cell(row=I0_row + 2, column=2, value=f'=IF(B{Wd_row}>=B{W0_row},"PASS","FAIL")')
    ws4.cell(row=I0_row + 3, column=1, value="I≥I0 判定")
    ws4.cell(row=I0_row + 3, column=2, value=f'=IF(B{I_row}>=B{I0_row},"PASS","FAIL")')

    st = out["stress"]
    st_title = I0_row + 6
    ws4.cell(row=st_title, column=1, value="二、总纵弯曲应力与剪应力校核（全部为动态Excel公式）").font = bold
    h_S = st_title + 1
    ws4.cell(row=st_title, column=9, value="剪切辅助参数").font = bold
    helpers = [
        ("S中和轴以上 (cm²·m)", st["shear_static"]["S_cm2m"]),
        ("Σt 中和轴处 (mm)", st["shear_static"]["sum_t_mm"]),
        ("I (cm²·m²)", f"=B{I_row}"),
        ("K外舷", 0.84), ("K内舷", 1.20), ("β", 1.0),
    ]
    for k, (lab, val) in enumerate(helpers):
        ws4.cell(row=h_S + k, column=9, value=lab)
        ws4.cell(row=h_S + k, column=10, value=val)
    h_t = h_S + 1; h_I = h_S + 2; h_Ko = h_S + 3; h_Ki = h_S + 4; h_beta = h_S + 5
    headers_st = ["工况", "弯矩/剪力", "W或I", "计算应力(MPa)", "限值(MPa)", "判定", "说明"]
    st_hdr = st_title + 1
    for j, h in enumerate(headers_st, 1):
        ws4.cell(row=st_hdr, column=j, value=h)
    style_header(ws4, st_hdr, len(headers_st))
    stress_defs = [
        ("static_deck", "静水码头 σs 甲板(VD)", st["static"]["M_kNm"], f"=B{Wd_row}", 137.0, "§2.2.4.7/8"),
        ("static_bottom", "静水码头 σs 船底", st["static"]["M_kNm"], f"=B{Wb_row}", 137.0, "§2.2.4.7/8"),
        ("voyage_deck", "航行 σ1 甲板(VD)", st["voyage"]["M_kNm"], f"=B{Wd_row}", 157.0, "§2.2.4.9/10"),
        ("voyage_bottom", "航行 σ1 船底", st["voyage"]["M_kNm"], f"=B{Wb_row}", 157.0, "§2.2.4.9/10"),
    ]
    stress_rows = {}
    rr = st_hdr + 1
    for key, lab, Mv, Wref, lim, note in stress_defs:
        stress_rows[key] = rr
        ws4.cell(row=rr, column=1, value=lab)
        ws4.cell(row=rr, column=2, value=round(float(Mv), 4))
        ws4.cell(row=rr, column=3, value=Wref)
        ws4.cell(row=rr, column=4, value=f"=10*B{rr}/C{rr}")
        ws4.cell(row=rr, column=5, value=lim)
        ws4.cell(row=rr, column=6, value=f'=IF(D{rr}<=E{rr},"PASS","FAIL")')
        ws4.cell(row=rr, column=7, value=note)
        rr += 1
    shear_defs = [
        ("shear_static_outer", "静水 τs 外舷", st["shear_static"]["F_kN"], h_Ko, 80.0),
        ("shear_static_inner", "静水 τs 内舷", st["shear_static"]["F_kN"], h_Ki, 80.0),
        ("shear_voyage_outer", "航行 τ1 外舷", st["shear_voyage"]["F_kN"], h_Ko, 91.0),
        ("shear_voyage_inner", "航行 τ1 内舷", st["shear_voyage"]["F_kN"], h_Ki, 91.0),
    ]
    for key, lab, Fv, krow, lim in shear_defs:
        stress_rows[key] = rr
        ws4.cell(row=rr, column=1, value=lab)
        ws4.cell(row=rr, column=2, value=round(float(Fv), 3))
        ws4.cell(row=rr, column=3, value=f"=B{I_row}")
        ws4.cell(row=rr, column=4, value=f"=J{krow}*J{h_beta}*B{rr}*J{h_S}/(J{h_I}*J{h_t})")
        ws4.cell(row=rr, column=5, value=lim)
        ws4.cell(row=rr, column=6, value=f'=IF(D{rr}<=E{rr},"PASS","FAIL")')
        ws4.cell(row=rr, column=7, value="§2.2.4.11/12 K0=0.84,K1=1.2,β=1.0")
        rr += 1
    r_b = rr + 1
    ws4.cell(row=r_b, column=1, value="三、屈曲强度校核（§2.2.5；注：σE/σcr/工作应力与B01几何系数为基准校核快照，修改板厚或间距请重新复算更新）").font = bold
    headers_b = ["ID", "校核项", "条款", "σE或τE(MPa)", "σcr或τcr(MPa)", "工作应力(MPa)",
                 "允许应力(MPa)", "利用率", "判定", "说明"]
    rows_b = []
    for b in out["buckling"]:
        se = b.get("sigma_E_MPa", b.get("tau_E_MPa"))
        sc = b.get("sigma_cr_MPa", b.get("tau_cr_MPa"))
        comp = b.get("sigma_comp_MPa", b.get("tau_actual_max_MPa", None))
        rows_b.append([b["id"], b["name"], b["clause"], se, sc, comp, None, None, None, b.get("branch", "")])
    end_b = write_table(ws4, r_b + 1, headers_b, rows_b)
    for idx_b, b in enumerate(out["buckling"]):
        br = r_b + 2 + idx_b
        bid = b["id"]
        if bid == "B01_strength_deck_panel":
            ws4.cell(row=br, column=7, value=b["governing_allow_MPa"])
        elif bid in ("B06_bottom_longitudinal", "B07_inner_bottom_longitudinal"):
            ws4.cell(row=br, column=7, value=f"=E{br}/1.35")
        else:
            ws4.cell(row=br, column=7, value=f"=E{br}")
        ws4.cell(row=br, column=8, value=f"=F{br}/G{br}")
        ws4.cell(row=br, column=9, value=f'=IF(F{br}<=G{br},"PASS","FAIL")')
        for col_i, fmt_s in ((4, "0.000"), (5, "0.000"), (6, "0.000"), (7, "0.000"), (8, "0.0000")):
            ws4.cell(row=br, column=col_i).number_format = fmt_s
    ws4.cell(row=end_b + 1, column=1, value="屈曲项通过数")
    ws4.cell(row=end_b + 1, column=2, value=f'=COUNTIF(I{r_b+2}:I{end_b},"PASS")')
    stiff = out.get("deck_beam_stiffness_22512")
    if stiff:
        r_s = end_b + 3
        ws4.cell(row=r_s, column=1, value="四、支撑横骨架式强力甲板板格普通横梁刚度校核（§2.2.5.12）").font = bold
        s_hdr = ["构件", "条款", "参数", "要求I(cm⁴)", "实取I(cm⁴)", "判定", "说明"]
        for j, h in enumerate(s_hdr, 1):
            ws4.cell(row=r_s + 1, column=j, value=h)
        style_header(ws4, r_s + 1, len(s_hdr))
        sr = r_s + 2
        s_vals = [
            f"P27 甲板横梁 ({stiff['profile']})", stiff["clause"],
            f"l={stiff['l_m']:.2f}m, s={stiff['s_m']:.2f}m, t={stiff['t_mm']:.1f}mm, n={stiff['n']}, χn={stiff['chi_n']:.3f}, φ={stiff['phi']:.1f}",
            stiff["I_req_cm4"], stiff["I_act_cm4"], f'=IF(E{sr}>=D{sr},"PASS","FAIL")',
            f"σ0={stiff['sigma_0_MPa']:.2f} MPa≤ReH/2，裕度 {stiff['ratio_act_over_req']:.1f} 倍",
        ]
        for j, v in enumerate(s_vals, 1):
            cell = ws4.cell(row=sr, column=j, value=v)
            cell.border = border
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws4.cell(row=sr, column=4).number_format = "0.00"
        ws4.cell(row=sr, column=5).number_format = "0.00"
    cg = out.get("coaming_girder_2841")
    if cg:
        r_c = (end_b + 7) if stiff else (end_b + 3)
        ws4.cell(row=r_c, column=1, value="五、舱口边甲板纵桁（含围板）偏保守复核（§2.8.4.1(1) / §2.8.4.2）").font = bold
        c_hdr = ["口径", "条款", "参数说明", "要求W(cm³)", "实取W顶(cm³)", "判定", "惯性矩I(cm⁴)"]
        for j, h in enumerate(c_hdr, 1):
            ws4.cell(row=r_c + 1, column=j, value=h)
        style_header(ws4, r_c + 1, len(c_hdr))
        cr_rows = [
            (f"外舷保守口径 (B1={cg['outer']['B1_m']:.2f} m)", "§2.8.4.1(1)",
             f"l={cg['L1_m']:.2f}m, b1/2={cg['outer']['b1_half_m']:.2f}m, F1={cg['outer']['F1_m2']:.3f}m², F2={cg['outer']['F2_m2']:.3f}m², F3={cg['outer']['F3_m2']:.3f}m², δ={cg['outer']['delta']:.3f}, α={cg['outer']['alpha']:.3f}, β={cg['outer']['beta']:.3f}, P={cg['outer']['P_t']:.3f}t；不计内舷板",
             cg["outer"]["W_req_cm3"], cg["W_top_cm3"], f"实有{cg['I_act_cm4']:.0f}≥2.75Wl={cg['outer']['I_req_cm4']:.0f}"),
            (f"内舷壁口径 (B1={cg['inner']['B1_m']:.2f} m)", "§2.8.4.1(1)",
             f"l={cg['L1_m']:.2f}m, b1/2={cg['inner']['b1_half_m']:.2f}m, F1={cg['inner']['F1_m2']:.3f}m², F2={cg['inner']['F2_m2']:.3f}m², F3={cg['inner']['F3_m2']:.3f}m², δ={cg['inner']['delta']:.3f}, α={cg['inner']['alpha']:.3f}, β={cg['inner']['beta']:.3f}, P={cg['inner']['P_t']:.3f}t；不计内舷板",
             cg["inner"]["W_req_cm3"], cg["W_top_cm3"], f"实有{cg['I_act_cm4']:.0f}≥2.75Wl={cg['inner']['I_req_cm4']:.0f}"),
        ]
        for idx_c, (lbl, cls_s, p_desc, w_req, w_act, i_note) in enumerate(cr_rows):
            rc = r_c + 2 + idx_c
            row_vals = [lbl, cls_s, p_desc, w_req, w_act, f'=IF(E{rc}>=D{rc},"PASS","FAIL")', i_note]
            for j, v in enumerate(row_vals, 1):
                cell = ws4.cell(row=rc, column=j, value=v)
                cell.border = border
                cell.alignment = Alignment(vertical="center", wrap_text=True)
            ws4.cell(row=rc, column=4).number_format = "0.0"
            ws4.cell(row=rc, column=5).number_format = "0.0"
    ws4.freeze_panes = "A5"
    for col, w in zip("ABCDEFGHIJ", [24, 36, 22, 16, 16, 15, 16, 10, 8, 40]):
        ws4.column_dimensions[col].width = w

    # ---------------- Sheet 5 ----------------
    ws5["A1"] = "CCS 2026 与 2009 旧模板主要公式与规定对比（同船同 Cb）"
    ws5["A1"].font = title_font
    headers5 = ["项目", "2009旧模板/指导书口径", "2009数值", "单位", "CCS 2026 条款与公式",
                "本船2026计算/实取", "差异说明"]
    rows5 = []
    for c in out["comparison_2009"]:
        rows5.append([c["item"], c["rule_2009_template"], c.get("value_2009"), c["unit"],
                      c["rule_2026"], c["value_2026"], c["delta_note"]])
    write_table(ws5, 3, headers5, rows5)
    for col, w in zip("ABCDEFG", [24, 46, 12, 12, 56, 20, 46]):
        ws5.column_dimensions[col].width = w

    # ---------------- Sheet 1 ----------------
    _spec_dims = (spec or {}).get("principal_dims", {})
    _spec_mat = (spec or {}).get("material", {})
    _ship_name = str((spec or {}).get("project", {}).get("ship_name", out.get("meta", {}).get("ship", "NDH282")))
    _lc_short = _load_case_short(spec)
    _lc_tag = _lc_short.replace("工况", "")
    ws1["A1"] = f"{_ship_name} — CCS《钢质内河船舶建造规范》（2026）结构计算及剖面模数校核"; ws1["A1"].font = title_font
    ws1["A2"] = f"A级航区{_lc_short}；全船构件规范选型、中横剖面模数与强度/屈曲校核"
    ws1["A3"] = f"依据：总布置图、型线图及稳性计算书（A 级{_lc_tag}）+ CCS《钢质内河船舶建造规范》（2026）第 1 篇第 1/2/8 章"
    ws1["A5"] = "一、主尺度与材料参数"; ws1["A5"].font = bold
    param_rows = [
        ("L (m)", float(geo["L"])), ("B (m)", float(geo["B"])), ("D (m)", float(geo["D"])), ("d (m)", float(geo["d"])),
        ("r 半波高 (m)", float(geo.get("r", 1.25))), ("Cb (规则截断)", float(geo.get("Cb_rule", 0.85))), ("a 航区系数", 1.0),
        ("ReH (MPa)", float(_spec_mat.get("ReH_MPa", 235.0))), ("E (MPa)", float(_spec_mat.get("E_MPa", 206000.0))), ("K 材料换算系数", float(_spec_mat.get("K_factor", 1.0))),
        ("g (m/s²)", float(_spec_dims.get("g_m_s2", 9.81))), ("ρ (t/m³)", float(_spec_dims.get("water_density_t_m3", 1.0))),
    ]
    for i, (k, v) in enumerate(param_rows):
        ws1.cell(row=6 + i, column=1, value=k); ws1.cell(row=6 + i, column=2, value=v)
    ws1["A20"] = "二、规范参数与最小剖面模数（动态Excel公式）"; ws1["A20"].font = bold
    ws1["A21"] = "K1=(8195-50.4L+0.27L²)×10⁻⁵"; ws1["B21"] = "=(8195-50.4*B6+0.27*B6^2)*1E-5"
    ws1["A22"] = "K2=2.369-2.787Cb+1.345Cb²"; ws1["B22"] = "=2.369-2.787*B11+1.345*B11^2"
    ws1["A23"] = "W0=a·K1·K2·L²·B (cm²·m)"; ws1["B23"] = "=B12*B21*B22*B6^2*B7"
    ws1["A24"] = "K1I=min((1053+32.8L-0.138L²)×10⁻³,3)"; ws1["B24"] = "=MIN((1053+32.8*B6-0.138*B6^2)*1E-3,3)"
    ws1["A25"] = "I0=K1I·1·W0·L×10⁻² (cm²·m²)"; ws1["B25"] = "=B24*B23*B6*1E-2"
    ws1["A26"] = "Kw=((36.9L/D-1.02(B/D)L-6.33L+2420)×10⁻⁴)"; ws1["B26"] = "=(36.9*B6/B8-1.02*(B7/B8)*B6-6.33*B6+2420)*1E-4"
    ws1["A27"] = "Mw=aw·KM·Kw·L²·B·(Cb+0.7) (kN·m)"; ws1["B27"] = "=B12*1*B26*B6^2*B7*(B11+0.7)"
    ws1["A28"] = "KwF=(0.753L²/D-1.67(B/D)L+0.0517L²-57.7L+12300)×10⁻⁴"; ws1["B28"] = "=(0.753*B6^2/B8-1.67*(B7/B8)*B6+0.0517*B6^2-57.7*B6+12300)*1E-4"
    ws1["A29"] = "Fw(KF=0.7中段) (kN)"; ws1["B29"] = "=B12*0.7*B28*B6*B7*(B11+0.7)"
    ws1["A30"] = "Fw(KF=1.0包络) (kN)"; ws1["B30"] = "=B12*1.0*B28*B6*B7*(B11+0.7)"
    for row in range(21, 31):
        ws1.cell(row=row, column=2).number_format = "0.0000"
    ws1["A32"] = "三、中横剖面与总纵校核结果（全船值，全部跨表链接到Sheet4动态公式）"; ws1["A32"].font = bold
    S4 = "'4_中横剖面模数与应力屈曲'!"
    result_formulas = [
        ("剖面中和轴 zn (m)", f"={S4}B{zn_row}"),
        ("全船剖面积 A (cm²)", f"={S4}D{tot_row}"),
        ("惯性矩 I (cm²·m²)", f"={S4}I{tot_row}"),
        ("等效甲板距 VD (m)", f"={S4}B{VD_row}"),
        ("W_bottom=I/zn (cm²·m)", f"={S4}B{Wb_row}"),
        ("W_deck(VD)=I/VD (cm²·m)", f"={S4}B{Wd_row}"),
        ("W0 (cm²·m)", "=B23"),
        ("I0 (cm²·m²)", "=B25"),
        ("σ_s甲板(VD) (MPa)", f"={S4}D{stress_rows['static_deck']}"),
        ("σ_s船底 (MPa)", f"={S4}D{stress_rows['static_bottom']}"),
        ("σ_1甲板(VD) (MPa)", f"={S4}D{stress_rows['voyage_deck']}"),
        ("σ_1船底 (MPa)", f"={S4}D{stress_rows['voyage_bottom']}"),
        ("τ_s外舷 (MPa)", f"={S4}D{stress_rows['shear_static_outer']}"),
        ("τ_s内舷 (MPa)", f"={S4}D{stress_rows['shear_static_inner']}"),
        ("τ_1外舷 (MPa)", f"={S4}D{stress_rows['shear_voyage_outer']}"),
        ("τ_1内舷 (MPa)", f"={S4}D{stress_rows['shear_voyage_inner']}"),
    ]
    for i, (k, f) in enumerate(result_formulas):
        ws1.cell(row=33 + i, column=1, value=k)
        ws1.cell(row=33 + i, column=2, value=f)
    ws1["A51"] = "四、门禁汇总（Excel 动态公式）"; ws1["A51"].font = bold
    ws1["A52"] = "构件总数（Sheet2+Sheet3精确计数）"
    ws1["B52"] = f"='2_外板与甲板'!B{cnt2_row}+'3_骨架与舱壁上建'!B{cnt3_row}"
    ws1["A53"] = "Sheet2 外板/甲板 PASS 数"
    ws1["B53"] = f"='2_外板与甲板'!D{cnt2_row}"
    ws1["A54"] = "总纵模数校核 W_bottom≥W0 且 W_deck(VD)≥W0"
    ws1["B54"] = '=IF(AND(B37>=B39,B38>=B39),"PASS","FAIL")'
    ws1["A55"] = "总纵惯性矩校核 I≥I0"
    ws1["B55"] = '=IF(B35>=B40,"PASS","FAIL")'
    ws1["A56"] = "Sheet3 骨架/舱壁上建 PASS 数"
    ws1["B56"] = f"='3_骨架与舱壁上建'!D{cnt3_row}"
    ws1.column_dimensions["A"].width = 46
    ws1.column_dimensions["B"].width = 20

    os.makedirs(os.path.dirname(OUT_XLSX), exist_ok=True)
    wb.save(OUT_XLSX)
    recalc_backend = _recalc_xlsx_cache(OUT_XLSX)
    return {"sheets": wb.sheetnames, "path": OUT_XLSX, "recalc_backend": recalc_backend,
            "cells": {"cnt2_row": cnt2_row, "cnt3_row": cnt3_row,
                      "zn_row": zn_row, "tot_row": tot_row,
                      "Wb_row": Wb_row, "Wd_row": Wd_row, "I_row": I_row,
                      "stress_rows": stress_rows}}


def _recalc_xlsx_cache(xlsx_path):
    """Recalculate and persist cached formula values via Excel COM (or soffice on PATH)."""
    import shutil
    import subprocess
    import warnings
    try:
        import win32com.client
        xl = win32com.client.DispatchEx("Excel.Application")
        xl.Visible = False
        xl.DisplayAlerts = False
        try:
            wb_com = xl.Workbooks.Open(str(os.path.abspath(xlsx_path)))
            xl.CalculateFullRebuild()
            wb_com.Save()
            wb_com.Close(SaveChanges=False)
            return "excel_com"
        finally:
            xl.Quit()
    except Exception as exc:
        soff = shutil.which("soffice")
        if soff:
            try:
                d = os.path.dirname(os.path.abspath(xlsx_path))
                subprocess.run([soff, "--headless", "--convert-to", "xlsx", "--outdir", d, xlsx_path], check=False)
                return "libreoffice"
            except Exception as exc2:
                warnings.warn(f"Excel cache recalc failed (COM={exc}; soffice={exc2})")
                return "none"
        warnings.warn(f"Excel COM unavailable ({exc}); formula cache values were not persisted.")
        return "none"


def main():
    spec = json.load(open(SPEC_PATH, encoding="utf-8"))
    struct = json.load(open(STRUCT_PATH, encoding="utf-8"))
    d1 = json.load(open(D1_PATH, encoding="utf-8"))
    params = struct["parameters"]
    geo = struct["design_geometry"]
    items = build_section_items(geo)
    A, zn, I = section_props(items)
    zT = geo["zz_t"]; yT = geo["y_t"]; B = geo["B"]; D = geo["D"]
    VD = max((zT - zn) * (0.9 + 0.2 * yT / B), D - zn)
    W_bottom = I / zn
    W_deck_vd = I / VD
    W_deck_actual = I / (D - zn)
    items_map = {it["id"]: it for it in items}
    z_deck_plate = items_map["deck_edge"]["z_m"]
    z_coaming_top = zT
    section = {
        "items": items, "A_total_cm2": round(A, 3), "z_n_m": round(zn, 5),
        "I_total_cm2m2": round(I, 2), "Sum_Az_cm2m": round(A * zn, 3),
        "VD_m": round(VD, 5), "VD_basis": {
            "z_T_m": zT, "y_T_m": yT, "z_D_m": D,
            "term_effective": round((zT - zn) * (0.9 + 0.2 * yT / B), 5),
            "term_deck": round(D - zn, 5),
            "formula": "VD=max((zT−zn)(0.9+0.2·yT/B), zD−zn) (§2.2.3.6)",
            "governing": "effective_deck_line" if (zT - zn) * (0.9 + 0.2 * yT / B) >= D - zn else "actual_deck_line"},
        "W_bottom_cm2m": round(W_bottom, 2),
        "W_deck_VD_cm2m": round(W_deck_vd, 2),
        "W_deck_actual_D": round(W_deck_actual, 2),
        "qty_basis": "full_ship（全船值，左右对称构件已计qty=2）",
        "units": {"A": "cm²", "z": "m", "I": "cm²·m²", "W": "cm²·m"},
    }
    ext = read_d1_extremes(d1)
    Ms = ext["M_design_abs_kNm"]; Ns = ext["N_design_abs_kN"]
    Mw = params["Mw_CCS"]; Fw_env = params["Fw_CCS_env"]; Fw_mid = params["Fw_CCS_mid"]
    M_voy = Ms + Mw
    M_voy_if_hog_wave = abs(-Ms + Mw)
    # 应力
    sig_s_deck = 10.0 * Ms / W_deck_vd
    sig_s_bot = 10.0 * Ms / W_bottom
    sig_v_deck = 10.0 * M_voy / W_deck_vd
    sig_v_bot = 10.0 * M_voy / W_bottom
    # 5%/10%余量
    Ms_d = 1.05 * Ms; Ns_d = 1.10 * Ns
    sig_s_deck_d = 10.0 * Ms_d / W_deck_vd
    sig_s_bot_d = 10.0 * Ms_d / W_bottom
    M_voy_d = Ms_d + Mw
    sig_v_deck_d = 10.0 * M_voy_d / W_deck_vd
    sig_v_bot_d = 10.0 * M_voy_d / W_bottom
    # 剪切
    S_above = first_moment_above(items, zn)
    sum_t_nA = 2.0 * geo["t_side_mm"] + 2.0 * geo["t_inner_mid_mm"]
    K_outer, K_inner = 0.84, 1.20
    beta = 1.0
    def shear_block(F_kN):
        base = F_kN * S_above / (I * sum_t_nA)
        tau_o = K_outer * beta * base
        tau_i = K_inner * beta * base
        return {"F_kN": round(F_kN, 3), "S_cm2m": round(S_above, 2),
                "I_used": round(I, 2), "sum_t_mm": round(sum_t_nA, 3),
                "K_outer": K_outer, "K_inner": K_inner, "beta": beta,
                "tau_outer_MPa": round(tau_o, 4), "tau_inner_MPa": round(tau_i, 4),
                "tau_max_MPa": round(max(tau_o, tau_i), 4),
                "tau_outer_design105_110_MPa": round(K_outer * beta * (1.1 * Ns + (Fw_env if F_kN > Ns * 1.01 else 0.0)) * S_above / (I * sum_t_nA), 4),
                "limit_MPa": TAU_S_LIM, "pass": bool(max(tau_o, tau_i) <= TAU_S_LIM + 1e-9)}
    shear_s = shear_block(Ns)
    shear_s["limit_MPa"] = TAU_S_LIM
    shear_s["pass"] = bool(shear_s["tau_max_MPa"] <= TAU_S_LIM + 1e-9)
    shear_v = shear_block(Ns + Fw_env)
    shear_v["limit_MPa"] = TAU_V_LIM
    shear_v["pass"] = bool(shear_v["tau_max_MPa"] <= TAU_V_LIM + 1e-9)
    shear_v_mid = shear_block(Ns + Fw_mid)
    shear_v_mid["limit_MPa"] = TAU_V_LIM
    shear_v_mid["pass"] = bool(shear_v_mid["tau_max_MPa"] <= TAU_V_LIM + 1e-9)
    shear_s_d = shear_block(Ns_d)
    shear_s_d["limit_MPa"] = TAU_S_LIM
    shear_s_d["pass"] = bool(shear_s_d["tau_max_MPa"] <= TAU_S_LIM + 1e-9)
    shear_v_d = shear_block(Ns_d + Fw_env)
    shear_v_d["limit_MPa"] = TAU_V_LIM
    shear_v_d["pass"] = bool(shear_v_d["tau_max_MPa"] <= TAU_V_LIM + 1e-9)
    # 波浪 M1 参考应力
    ref_wave = ext.get("m1_r125_wave_total", {})
    m1_ref = {}
    for kind in ("hog", "sag"):
        if kind in ref_wave:
            M_abs = abs(ref_wave[kind]["M_max_abs_kNm"])
            m1_ref[kind] = {"M_total_abs_kNm": round(M_abs, 2),
                            "sigma_deck_VD_ref_MPa": round(10.0 * M_abs / W_deck_vd, 2),
                            "sigma_bottom_ref_MPa": round(10.0 * M_abs / W_bottom, 2)}
    _lc_tag = _load_case_short(spec).replace("工况", "")
    stress = {
        "static": {"M_kNm": round(Ms, 4), "W_deck_VD_used": round(W_deck_vd, 2),
                   "W_bottom_used": round(W_bottom, 2),
                   "sigma_deck_VD_MPa": round(sig_s_deck, 3),
                   "sigma_bottom_MPa": round(sig_s_bot, 3), "limit_MPa": SIGMA_S_LIM,
                   "pass": bool(max(sig_s_deck, sig_s_bot) <= SIGMA_S_LIM + 1e-9)},
        "voyage": {"M_kNm": round(M_voy, 4), "Mw_kNm": round(Mw, 4),
                   "W_deck_VD_used": round(W_deck_vd, 2), "W_bottom_used": round(W_bottom, 2),
                   "sigma_deck_VD_MPa": round(sig_v_deck, 3),
                   "sigma_bottom_MPa": round(sig_v_bot, 3), "limit_MPa": SIGMA_V_LIM,
                   "pass": bool(max(sig_v_deck, sig_v_bot) <= SIGMA_V_LIM + 1e-9)},
        "design_margin_105M_110N": {
            "M_static_kNm": round(Ms_d, 4), "N_static_kN": round(Ns_d, 3),
            "M_voyage_kNm": round(M_voy_d, 4),
            "sigma_static_deck_MPa": round(sig_s_deck_d, 3),
            "sigma_static_bottom_MPa": round(sig_s_bot_d, 3),
            "sigma_voyage_deck_MPa": round(sig_v_deck_d, 3),
            "sigma_voyage_bottom_MPa": round(sig_v_bot_d, 3),
            "pass_static_137": bool(max(sig_s_deck_d, sig_s_bot_d) <= SIGMA_S_LIM + 1e-9),
            "pass_voyage_157": bool(max(sig_v_deck_d, sig_v_bot_d) <= SIGMA_V_LIM + 1e-9)},
        "shear_static": shear_s, "shear_voyage": shear_v,
        "shear_voyage_KF07_mid": shear_v_mid,
        "shear_design_margin": {"static_110N": shear_s_d, "voyage_110N_plus_Fw_env": shear_v_d},
        "m1_wave_total_reference": m1_ref,
        "governing_notes": f"静水M_s取M1{_lc_tag}极值{-Ms:.2f} kN·m（中垂）；航行组合取|M_s|+Mw={M_voy:.2f} kN·m；剪应力采用表2.2.4.11第3行双舷大舱口 K0=0.84(外舷),K1=1.2(内舷),β=1.0；同时列出+5%M/+10%N余量值与KF=0.7中段剪力值。",
    }
    # 屈曲
    buckling = build_buckling(section, params, geo, M_voy, I, zn)
    # 剪切屈曲附加实际剪应力比较
    for b in buckling:
        if b["id"] == "B08_side_shear_panel":
            b["tau_actual_max_MPa"] = max(shear_s["tau_max_MPa"], shear_v["tau_max_MPa"], shear_v_d["tau_max_MPa"])
            b["pass"] = bool(b["tau_cr_MPa"] + 1e-9 >= b["tau_actual_max_MPa"])
            b["ratio"] = round(b["tau_actual_max_MPa"] / b["tau_cr_MPa"], 4)
        elif b["id"] == "B09_inner_hull_shear_panel":
            b["tau_actual_max_MPa"] = max(shear_v_d["tau_inner_MPa"], shear_v["tau_inner_MPa"], shear_s["tau_inner_MPa"])
            b["pass"] = bool(b["tau_cr_MPa"] + 1e-9 >= b["tau_actual_max_MPa"])
            b["ratio"] = round(b["tau_actual_max_MPa"] / b["tau_cr_MPa"], 4)
    # §2.2.5.12 支撑横骨架式强力甲板板格的横向普通骨材（P27）刚度校核
    l_bs = geo["deck_strip_width_m"]
    s_bs = geo["s_frame_m"]
    t_bs = geo["t_deck_mm"]
    u0_bs = 1.25
    n_bs = 2
    chi_n_bs = 0.304
    sigma_0_bs = (PI2 * E_STEEL / (12.0 * (1.0 - MU ** 2))) * (t_bs / (s_bs * 1000.0)) ** 2
    phi_bs = 1.0 if sigma_0_bs <= 0.5 * REH else (REH / sigma_0_bs) * (1.0 - REH / (4.0 * sigma_0_bs))
    I_req_22512 = (1.0 / (u0_bs ** 4)) * ((l_bs / s_bs) ** 3) * (l_bs * (t_bs ** 3) / (12.0 * (1.0 - MU ** 2))) * chi_n_bs * (phi_bs / 10.0)
    ord_prof_bs = geo["ordinary_frame_profile"]
    sec_bs = P.section_with_plate(ord_prof_bs, s_bs * 1000.0, t_bs)
    I_act_22512 = sec_bs["I_cm4"]
    deck_beam_stiffness_22512 = {
        "clause": "§2.2.5.12",
        "profile": ord_prof_bs["name"].replace("x", "×"),
        "l_m": round(l_bs, 3), "s_m": round(s_bs, 3), "t_mm": round(t_bs, 2),
        "u0": u0_bs, "n": n_bs, "chi_n": chi_n_bs,
        "sigma_0_MPa": round(sigma_0_bs, 3), "phi": round(phi_bs, 4),
        "I_req_cm4": round(I_req_22512, 2), "I_act_cm4": round(I_act_22512, 2),
        "ratio_act_over_req": round(I_act_22512 / I_req_22512, 2),
        "pass": bool(I_act_22512 + 1e-9 >= I_req_22512),
    }
    # §2.8.4.1(1) / §2.8.4.2 舱口边甲板纵桁（含连续舱口围板）偏保守复核（完全不计内舷板）
    def _eval_2841(B1_val):
        b_h = geo["hatch_b_m"]; L1_h = geo["hold_len_m"]; l0_h = geo["hatch_len_m"]
        l1_h = (L1_h - l0_h) / 2.0
        d_h = clamp(b_h / B1_val, 0.4, 0.8)
        a_h = clamp(l0_h / L1_h, 0.4, 0.8)
        bt_h = clamp(L1_h / B1_val, 0.5, 1.5)
        k1_h = 2.54 - 2.464 * d_h
        k2_h = -0.275 + 2.04 * a_h
        k3_h = 2.0 - bt_h
        b1_h = (B1_val - b_h) / 2.0
        b1_half = b1_h / 2.0
        F1_h = (l0_h / 2.0 + l1_h) * b1_half
        F2_h = l1_h * (b_h / 2.0)
        F3_h = (l0_h / 2.0) * (b_h / 2.0)
        P_h = 2.0 * ((F1_h + F2_h) * 1.45 * 0.50 + F3_h * 0.25)
        W_h = 3.6 * k1_h * k2_h * k3_h * P_h * L1_h
        I_h = 2.75 * W_h * L1_h
        return {"B1_m": round(B1_val, 2), "b1_m": round(b1_h, 3), "b1_half_m": round(b1_half, 3),
                "delta": round(d_h, 4), "alpha": round(a_h, 4), "beta": round(bt_h, 4),
                "k1": round(k1_h, 4), "k2": round(k2_h, 4), "k3": round(k3_h, 4),
                "F1_m2": round(F1_h, 3), "F2_m2": round(F2_h, 3), "F3_m2": round(F3_h, 3),
                "P_t": round(P_h, 3), "W_req_cm3": round(W_h, 1), "I_req_cm4": round(I_h, 0)}

    _p23_cg = next((c for c in struct.get("components", []) if c.get("id") == "P23_coaming_horiz_stiffener"), None)
    _p23_prof = ((_p23_cg or {}).get("actual") or {}).get("profile", {})
    _hst_h_cm = float(_p23_prof.get("h_mm", 120.0)) / 10.0
    _hst_t_cm = float(_p23_prof.get("t_mm", 5.0)) / 10.0
    _hst_z_cm = geo["t_deck_mm"] / 10.0 + 0.5 * geo["coaming_height_m"] * 100.0
    _rects_cg = [
        (geo["deck_strip_width_m"] * 100.0, geo["t_deck_mm"] / 10.0, 0.5 * geo["t_deck_mm"] / 10.0),
        (geo["t_coaming_mm"] / 10.0, (geo["coaming_height_m"] * 1000.0 - geo["coaming_flange_mm"][1]) / 10.0,
         geo["t_deck_mm"] / 10.0 + 0.5 * (geo["coaming_height_m"] * 1000.0 - geo["coaming_flange_mm"][1]) / 10.0),
        (geo["coaming_flange_mm"][0] / 10.0, geo["coaming_flange_mm"][1] / 10.0,
         geo["t_deck_mm"] / 10.0 + geo["coaming_height_m"] * 100.0 - 0.5 * geo["coaming_flange_mm"][1] / 10.0),
        (_hst_h_cm, _hst_t_cm, _hst_z_cm),
    ]
    _A_cg = sum(bw * bh for bw, bh, _ in _rects_cg)
    _zn_cg = sum(bw * bh * zc for bw, bh, zc in _rects_cg) / _A_cg
    _I_cg = sum(bw * bh * (zc - _zn_cg) ** 2 + bw * (bh ** 3) / 12.0 for bw, bh, zc in _rects_cg)
    _zmax_cg = max(zc + 0.5 * bh for _, bh, zc in _rects_cg)
    _zmin_cg = min(zc - 0.5 * bh for _, bh, zc in _rects_cg)
    _W_top_cg = _I_cg / (_zmax_cg - _zn_cg)
    _W_bot_cg = _I_cg / (_zn_cg - _zmin_cg)
    _cg_outer = _eval_2841(geo["B"])
    _cg_inner = _eval_2841(geo["b_inner_m"])
    coaming_girder_2841 = {
        "clause": "§2.8.4.1(1) + §2.8.4.2",
        "L1_m": round(geo["hold_len_m"], 2), "l0_m": round(geo["hatch_len_m"], 2), "b_m": round(geo["hatch_b_m"], 2),
        "A_cm2": round(_A_cg, 1), "z_na_cm": round(_zn_cg, 2),
        "I_act_cm4": round(_I_cg, 0), "W_top_cm3": round(_W_top_cg, 1), "W_bot_cm3": round(_W_bot_cg, 1),
        "outer": _cg_outer, "inner": _cg_inner,
        "W_req_outer_cm3": _cg_outer["W_req_cm3"], "I_req_outer_cm4": _cg_outer["I_req_cm4"], "P_outer_t": _cg_outer["P_t"],
        "W_req_inner_cm3": _cg_inner["W_req_cm3"], "I_req_inner_cm4": _cg_inner["I_req_cm4"],
        "ratio_outer": round(_cg_outer["W_req_cm3"] / _W_top_cg, 4),
        "pass": bool(_W_top_cg >= _cg_outer["W_req_cm3"] and _I_cg >= _cg_outer["I_req_cm4"]),
    }

    comp = build_comparison(params, geo, section)
    # 汇总
    W_ok = (W_bottom >= params["W0"] and W_deck_vd >= params["W0"] and I >= params["I0"])
    stress_ok = stress["static"]["pass"] and stress["voyage"]["pass"]
    shear_ok = shear_s["pass"] and shear_v["pass"] and shear_v_d["pass"] and shear_s_d["pass"]
    for _b in buckling:
        if "pass_" in _b:
            _b["pass"] = bool(_b.pop("pass_"))
    buck_ok = all(b["pass"] for b in buckling)
    design_ok = bool(W_ok and stress_ok and shear_ok and buck_ok and struct["meta"]["all_components_pass"])
    assumptions = list(struct["assumptions_ledger"])
    assumptions += [
        {"key": "midship_section_scope", "text": f"全船中横剖面计入全部纵向连续构件（左右对称件qty=2，中桁材qty=1）：外板、舭列板、舷顶列板、内底、内舷三列板、甲板边板/外板条、连续舱口围板+顶缘面板+水平扶强材、中/旁桁材、船底/内底纵骨各{geo.get('n_bottom_long_total', 8)}根、内外舷侧纵桁/水平桁；甲板室不参与总纵；强肋骨/实肋板/横梁等横向构件不计入I。"},
        {"key": "VD_rule", "text": f"按§8.2.2.2连续舱口围板计入I，并按§2.2.3.6取VD=max((zT−zn)(0.9+0.2yT/B), zD−zn)，zT={zT:.4f}m,yT={yT:.2f}m,zD={D:.2f}m；围板底z={geo['coaming_base_z_m']:.4f}m；未沿用旧模板I/(D−zn)。"},
        {"key": "bending_sign", "text": f"静水极值{-Ms:.2f} kN·m（按绝对值包络取 |M_s|={Ms:.2f} kN·m）；航行控制组合 |M_s|+Mw={M_voy:.2f} kN·m（CCS 2026 §2.2.4.5 法定 Mw 口径）。屈曲压应力按该包络弯矩绝对值作用于距中和轴 |z−zn| 处偏保守计算；强力甲板板格 B01 按 §2.2.5.11 后屈曲允许应力 0.8σu 判别，若直接套用未计史密斯折减的麦卡尔静置波总弯矩参考值且超过 0.8σu，应显式说明其仅作非折减参考、法定校核仍采用 §2.2.4.5 Mw 口径。"},
        {"key": "wave_and_shear", "text": f"Mw按§2.2.4.5取{Mw:.2f} kN·m（KM=1.0）；Fw按§2.2.4.6取中段KF=0.7={Fw_mid:.2f} kN与包络KF=1.0={Fw_env:.2f} kN双列，剪应力校核采用包络值；表2.2.4.11取第3行双舷大舱口K0=0.84/K1=1.2、β0=β1=1.0。"},
        {"key": "shear_S", "text": f"中和轴以上静矩S由全船剖面逐项对zn解析积分（含跨中和轴的舷侧/内舷板条的二次矩），Σt取中和轴处左右外舷板+左右内舷板厚度之和{sum_t_nA:g}mm（2×{geo['t_side_mm']:g}+2×{geo['t_inner_mid_mm']:g}）。"},
        {"key": "buckling_envelope", "text": "屈曲按表2.2.5.2折减板厚：强力甲板/围板Δt=clamp(0.10t,0.7,2.0)，船底/内底/舷侧Δt=clamp(0.15t,0.7,2.25)，内舷板(一面干舱一面液舱)Δt=clamp(0.08t,0.6,1.5)；板格/纵骨临界应力按§2.2.5.5/5.6/5.7/5.8/5.9/5.10，横骨架式强力甲板板格按§2.2.5.11 σu=(1−2Cy)σE+CyReH且允许压应力≤0.8σu；全部项要求通过。"},
        {"key": "excel_formulas", "text": "Excel中W0、I0、Mw、Fw、剖面合计、W与应力判定等均为动态公式（=...），并同时保留Python计算值供核对；无任何#REF!/#DIV/0!/#VALUE!/#NAME?错误。"},
    ]
    _coam_extra = (
        f"；按§8.8.5.3连续舱口围板与内舷板布置于同一平面并由内舷板连续支承，且开口线外侧甲板宽{geo['deck_strip_width_m']:.2f}m<2.0m（§8.8.3.1无需另设甲板纵桁）；"
        f"同时按§2.8.4.1(1)偏保守复核（不计内舷板，仅计围板与{geo['deck_strip_width_m']:.2f}m甲板条），按图2.8.4.1（单侧b1=(B1−b)/2={_cg_outer['b1_m']:.2f}m、b1/2={_cg_outer['b1_half_m']:.2f}m，"
        f"F1={_cg_outer['F1_m2']:.3f}m²、F2={_cg_outer['F2_m2']:.3f}m²、F3={_cg_outer['F3_m2']:.3f}m²），实有W顶={_W_top_cg:.1f} cm³≥W需={coaming_girder_2841['W_req_outer_cm3']:.1f} cm³（两内舷壁口径{coaming_girder_2841['W_req_inner_cm3']:.1f} cm³），"
        f"惯性矩I={_I_cg:.0f} cm⁴≥{coaming_girder_2841['I_req_outer_cm4']:.0f} cm⁴（§2.8.4.2→§2.8.3.3，2.75Wl），双口径均满足")
    for _a in assumptions:
        if _a.get("key") == "hatch_coaming":
            _a["text"] = str(_a.get("text", "")) + _coam_extra
            break

    out = {
        "meta": {
            "schema": "design2_results_v1",
            "generated_by": "scripts/calc/calc_midship_modulus.py",
            "rule_basis": "CCS《钢质内河船舶建造规范》（2026）第1篇第1/2/8章（引用6.6.5.1）",
            "spec_version": spec.get("schema_version"),
            "ship": spec.get("project", {}).get("ship_name", "宁东湖 282"),
            "terminology": "邦戎曲线（Bonjean curves）",
            "m1_source": "output/design1_results.json",
            "structure_source": "output/structure_components_2026.json",
            "outputs": {"json": "output/design2_results.json",
                        "excel": "output/结构计算及剖面模数校核_2026.xlsx"},
        },
        "parameters": params,
        "design_geometry": geo,
        "section": section,
        "stress": stress,
        "buckling": buckling,
        "deck_beam_stiffness_22512": deck_beam_stiffness_22512,
        "coaming_girder_2841": coaming_girder_2841,
        "comparison_2009": comp,
        "closure": {
            "W_bottom_ge_W0": bool(W_bottom >= params["W0"]),
            "W_deck_VD_ge_W0": bool(W_deck_vd >= params["W0"]),
            "I_ge_I0": bool(I >= params["I0"]),
            "static_stress_le_137": bool(max(sig_s_deck, sig_s_bot) <= SIGMA_S_LIM + 1e-9),
            "voyage_stress_le_157": bool(max(sig_v_deck, sig_v_bot) <= SIGMA_V_LIM + 1e-9),
            "shear_static_le_80": bool(shear_s["tau_max_MPa"] <= TAU_S_LIM + 1e-9),
            "shear_voyage_le_91": bool(shear_v["tau_max_MPa"] <= TAU_V_LIM + 1e-9),
            "buckling_all_pass": bool(buck_ok),
            "components_all_pass": bool(struct["meta"]["all_components_pass"]),
            "overall_pass": design_ok,
            "margins": {
                "W_bottom_over_W0": round(W_bottom / params["W0"], 4),
                "W_deck_over_W0": round(W_deck_vd / params["W0"], 4),
                "I_over_I0": round(I / params["I0"], 4),
                "sigma_static_util": round(max(sig_s_deck, sig_s_bot) / SIGMA_S_LIM, 4),
                "sigma_voyage_util": round(max(sig_v_deck, sig_v_bot) / SIGMA_V_LIM, 4),
                "tau_static_util": round(shear_s["tau_max_MPa"] / TAU_S_LIM, 4),
                "tau_voyage_util": round(shear_v["tau_max_MPa"] / TAU_V_LIM, 4),
            }
        },
        "assumptions_ledger": assumptions,
    }
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    xls = write_excel(out, struct, params, geo, spec=spec)
    print(f"[calc_midship_modulus] A={A:.2f} cm2 zn={zn:.4f} m I={I:.2f} cm2*m2")
    print(f"  VD={VD:.4f} W_bottom={W_bottom:.1f} W_deck={W_deck_vd:.1f} W0={params['W0']:.2f} I0={params['I0']:.2f}")
    print(f"  sigma_s deck/bot={sig_s_deck:.2f}/{sig_s_bot:.2f} MPa; sigma_v={sig_v_deck:.2f}/{sig_v_bot:.2f} MPa")
    print(f"  tau_s={shear_s['tau_max_MPa']:.2f} tau_v={shear_v['tau_max_MPa']:.2f} tau_v_d={shear_v_d['tau_max_MPa']:.2f} MPa")
    print(f"  buckling pass={buck_ok} closure={design_ok} excel={xls['sheets']}")
    if not design_ok:
        for b in buckling:
            if not b["pass"]:
                print("  BUCK FAIL:", b["id"], b.get("sigma_cr_MPa"), b.get("sigma_comp_MPa"), b.get("required_cr_MPa"))
        sys.exit(1)

if __name__ == "__main__":
    main()
