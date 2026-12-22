#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R2 门禁：独立复算 M2 结构构件、中横剖面模数/应力/屈曲与 Excel/术语红线。
不导入 calc_structure_2026 / calc_midship_modulus，独立重建公式与剖面几何。
输出 output/gates/r2_report.json；全通过退出码 0，否则 1。"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import traceback
from typing import Dict, List, Optional, Tuple

import openpyxl

import argparse

HERE = os.path.dirname(os.path.abspath(__file__))
_CLI_AP = argparse.ArgumentParser(add_help=False)
_CLI_AP.add_argument("--workspace", default=None)
_CLI_AP.add_argument("--spec", default=None)
_CLI_AP.add_argument("--offsets", default=None)
_CLI_AP.add_argument("--out-dir", default=None)
_CLI_AP.add_argument("--gate-out", default=None)
_CLI, _ = _CLI_AP.parse_known_args()

ROOT = os.path.abspath(_CLI.workspace) if _CLI.workspace else os.getcwd()
_OUT = os.path.abspath(_CLI.out_dir) if _CLI.out_dir else os.path.join(ROOT, "output")
SPEC = os.path.abspath(_CLI.spec) if _CLI.spec else os.path.join(ROOT, "work", "ndh282_spec.json")
D1 = os.path.join(_OUT, "design1_results.json")
STRUCT = os.path.join(_OUT, "structure_components_2026.json")
D2 = os.path.join(_OUT, "design2_results.json")
XLSX = os.path.join(_OUT, "结构计算及剖面模数校核_2026.xlsx")
REPORT = os.path.abspath(_CLI.gate_out) if _CLI.gate_out else os.path.join(_OUT, "gates", "r2_report.json")
REPORT_MD = os.path.join(ROOT, "work", "reports", "M2_worker_report.md")
REQUIRED_FILES = [
    os.path.join(ROOT, "scripts", "calc", "profiles_db.py"),
    os.path.join(ROOT, "scripts", "calc", "calc_structure_2026.py"),
    os.path.join(ROOT, "scripts", "calc", "calc_midship_modulus.py"),
    os.path.join(ROOT, "reviewers", "r2_structure_gate.py"),
    STRUCT, D2, XLSX,
]
SCAN_FILES = [
    os.path.join(ROOT, "scripts", "calc", "profiles_db.py"),
    os.path.join(ROOT, "scripts", "calc", "calc_structure_2026.py"),
    os.path.join(ROOT, "scripts", "calc", "calc_midship_modulus.py"),
    os.path.join(ROOT, "reviewers", "r2_structure_gate.py"),
    STRUCT, D2, XLSX, REPORT_MD,
]

REH = 235.0
E = 206000.0
MU = 0.30
PI2 = math.pi ** 2
TAU_S = REH / math.sqrt(3.0)

CHECKS: List[Dict] = []

def chk(cid, desc, ok, detail="", values=None):
    rec = {"id": cid, "desc": desc, "pass": bool(ok), "detail": detail}
    if values is not None:
        rec["values"] = values
    CHECKS.append(rec)
    return bool(ok)

def close(a, b, rtol=1e-3, atol=1e-6):
    return abs(a - b) <= max(atol, rtol * max(abs(a), abs(b), 1e-12))

def clamp(v, lo, hi):
    return max(lo, min(hi, v))

# ---------------------------------------------------------------------------
# 独立截面特性（矩形分解；不调用 profiles_db）
# ---------------------------------------------------------------------------
def ind_section(profile: Dict, plate_w_mm: float = 0.0, plate_t_mm: float = 0.0) -> Dict:
    fam = profile["family"]
    rects = []
    web_area = 0.0
    if fam in ("equal_angle", "unequal_angle", "folded_plate"):
        a = float(profile["a_mm"]) / 10.0
        b = float(profile["b_mm"]) / 10.0
        t = float(profile["t_mm"]) / 10.0
        # 船用倒角钢 Γ：竖向腹板在 z∈[0,a-t]，自由翼缘在顶部 z∈[a-t,a]
        rects.append((t, max(a - t, 0.0), 0.5 * max(a - t, 0.0)))
        rects.append((b, t, a - 0.5 * t))
        web_area = t * max(a - t, 0.0)
    elif fam == "channel":
        h = float(profile["h_mm"]) / 10.0
        b = float(profile["b_mm"]) / 10.0
        tw = float(profile["tw_mm"]) / 10.0
        tf = float(profile["tf_mm"]) / 10.0
        rects.append((b, tf, 0.5 * tf))
        rects.append((tw, max(h - 2 * tf, 0.0), 0.5 * h))
        rects.append((b, tf, h - 0.5 * tf))
        web_area = tw * max(h - 2 * tf, 0.0)
    elif fam == "flat_bar":
        h = float(profile["h_mm"]) / 10.0
        t = float(profile["t_mm"]) / 10.0
        rects.append((t, h, 0.5 * h))
        web_area = t * h
    elif fam == "built_T":
        hw = float(profile["web_h_mm"]) / 10.0
        tw = float(profile["web_t_mm"]) / 10.0
        bf = float(profile["face_b_mm"]) / 10.0
        tf = float(profile["face_t_mm"]) / 10.0
        rects.append((tw, hw, 0.5 * hw))
        rects.append((bf, tf, hw + 0.5 * tf))
        web_area = tw * hw
    else:
        raise ValueError(fam)
    tp = float(plate_t_mm) / 10.0
    bw = float(plate_w_mm) / 10.0
    allr = []
    if tp > 0 and bw > 0:
        allr.append((bw, tp, 0.5 * tp))
    for b, h, zc in rects:
        allr.append((b, h, zc + tp))
    A = sum(b * h for b, h, _ in allr)
    Mz = sum(b * h * zc for b, h, zc in allr)
    z_na = Mz / A
    I = sum(b * h * (zc - z_na) ** 2 + b * h ** 3 / 12.0 for b, h, zc in allr)
    z_top = max(zc + 0.5 * h for b, h, zc in allr)
    W_fl = I / max(z_top - z_na, 1e-12)
    W_pl = I / max(z_na, 1e-12)
    A_net = sum(b * h for b, h, _ in rects)
    return {"A_net_cm2": A_net, "A_eff_cm2": A, "z_na_cm": z_na, "I_cm4": I,
            "W_min_cm3": min(W_fl, W_pl), "W_flange_cm3": W_fl, "W_plate_cm3": W_pl,
            "a_web_cm2": web_area, "profile_height_mm": max((zc + 0.5 * h) for b, h, zc in rects) * 10.0}

def ind_pipe_allow(d: float, t: float, length_m: float) -> Dict:
    di = d - 2 * t
    A_mm2 = math.pi / 4.0 * (d ** 2 - di ** 2)
    I_mm4 = math.pi / 64.0 * (d ** 4 - di ** 4)
    A_cm2 = A_mm2 / 100.0
    r_cm = math.sqrt((I_mm4 / 1e4) / A_cm2)
    lam = length_m * 100.0 / r_cm
    if lam <= 120.0:
        sig = 119.56 - 4.9e-3 * lam ** 2
    else:
        sig = 7.056e5 / lam ** 2
    return {"A_cm2": A_cm2, "r_cm": r_cm, "lambda": lam, "allow_MPa": sig,
            "P_allow_kN": sig * A_cm2 * 0.1}

def ind_delta(t: float, cat: str) -> float:
    m = {"deck": (0.10, 0.7, 2.0), "bottom": (0.15, 0.7, 2.25),
         "coam": (0.10, 0.7, 2.0), "side": (0.15, 0.7, 2.25),
         "inner_hull": (0.08, 0.6, 1.5)}  # 表2.2.5.2 舱壁板(一干一液)
    a, lo, hi = m[cat]
    return clamp(a * t, lo, hi)

def ind_sigma_cr(sE: float) -> float:
    return sE if sE <= 0.5 * REH else REH * (1.0 - REH / (4.0 * sE))

def ind_tau_cr(tE: float) -> float:
    return tE if tE <= 0.5 * TAU_S else TAU_S * (1.0 - TAU_S / (4.0 * tE))

# ---------------------------------------------------------------------------
# 独立重建全船中横剖面
# ---------------------------------------------------------------------------
def build_items_ind(g: Dict) -> List[Dict]:
    L = g["L"]; B = g["B"]; D = g["D"]; R = g["R_bilge_m"]; hdb = g["h_db_m"]
    t_b = g["t_bottom_mm"] / 1000.0; t_k = g["t_keel_mm"] / 1000.0
    t_s = g["t_side_mm"] / 1000.0; t_sh = g["t_sheer_mm"] / 1000.0
    t_ib = g["t_inner_bottom_mm"] / 1000.0; t_im = g["t_inner_mid_mm"] / 1000.0
    t_it = g["t_inner_top_mm"] / 1000.0; t_ibm = g["t_inner_bot_mm"] / 1000.0
    t_d = g["t_deck_mm"] / 1000.0; t_de = g["t_deck_edge_mm"] / 1000.0
    t_c = g["t_coaming_mm"] / 1000.0; cam = g["camber"]; halfB = B / 2.0
    items = []
    def add(iid, qty, A, z, Il=0.0, z0=None, z1=None):
        items.append({"id": iid, "qty": qty, "A": A, "z": z, "Il": Il, "z0": z0, "z1": z1})
    # bottom flat
    add("bottom_flat", 1, (B - 2 * R) * t_b * 1e4, 0.0)
    add("keel_extra", 1, g["keel_width_m"] * (t_k - t_b) * 1e4, 0.0)
    arc_len = math.pi * R / 2.0
    A_arc = 2 * arc_len * t_b * 1e4
    add("bilge_arc", 2, A_arc, R - 2 * R / math.pi, A_arc * R * R * (0.5 - (2 / math.pi) ** 2))
    zlo = R; zhi = D - 0.80; h = zhi - zlo
    add("side_shell", 2, 2 * h * t_s * 1e4, (zlo + zhi) / 2, 2 * (t_s * h ** 3 / 12) * 1e4, zlo, zhi)
    hs = D - zhi
    add("sheerstrake", 2, 2 * hs * t_sh * 1e4, (zhi + D) / 2, 2 * (t_sh * hs ** 3 / 12) * 1e4, zhi, D)
    add("inner_bottom", 1, g["b_inner_m"] * t_ib * 1e4, hdb)
    hb = 0.2 * D; ht = 0.15 * D
    z1 = hdb + hb; z2 = D - ht
    for iid, za, zb, tt in [("inner_hull_bot", hdb, z1, t_ibm),
                            ("inner_hull_mid", z1, z2, t_im),
                            ("inner_hull_top", z2, D, t_it)]:
        hh = zb - za
        add(iid, 2, 2 * hh * tt * 1e4, (za + zb) / 2, 2 * (tt * hh ** 3 / 12) * 1e4, za, zb)
    # cambered deck strips (numeric integration)
    def cstrip(y0, y1, tt, qty=2):
        n = 200; dy = (y1 - y0) / n
        ar = 0.0; mom = 0.0
        for i in range(n):
            y = y0 + (i + 0.5) * dy
            z = D + cam - cam * (y / halfB) ** 2
            ar += tt * dy; mom += tt * dy * z
        zb = mom / ar; var = 0.0
        for i in range(n):
            y = y0 + (i + 0.5) * dy
            z = D + cam - cam * (y / halfB) ** 2
            var += tt * dy * (z - zb) ** 2
        return qty * ar * 1e4, zb, qty * var * 1e4
    w_strip = g["deck_strip_width_m"]; w_edge = g["deck_edge_width_m"]
    y0 = g["y_inner_m"]; ysp = y0 + (w_strip - w_edge); y1 = y0 + w_strip
    A, z, Il = cstrip(y0, ysp, t_d); add("deck_strip_inner", 2, A, z, Il)
    A, z, Il = cstrip(ysp, y1, t_de); add("deck_edge", 2, A, z, Il)
    fb = g["coaming_flange_mm"][0] / 1000.0; ft = g["coaming_flange_mm"][1] / 1000.0
    hcp = g["coaming_height_m"] - ft
    z_cb = g["coaming_base_z_m"]
    add("coaming_plate", 2, 2 * hcp * t_c * 1e4, z_cb + hcp / 2, 2 * (t_c * hcp ** 3 / 12) * 1e4, z_cb, z_cb + hcp)
    add("coaming_flange", 2, 2 * fb * ft * 1e4, z_cb + hcp + ft / 2)
    add("coaming_hstiff", 2, 2 * 0.12 * 0.005 * 1e4, z_cb + 0.5)
    # hatch-end beam? not longitudinal continuous; excluded
    add("center_girder", 1, hdb * t_k * 1e4, hdb / 2, (t_k * hdb ** 3 / 12) * 1e4, 0.0, hdb)
    add("side_girders", 2, 2 * hdb * t_b * 1e4, hdb / 2, 2 * (t_b * hdb ** 3 / 12) * 1e4, 0.0, hdb)
    # longitudinals: independent area/centroid/inertia from profile
    pb = g["bottom_long_profile"]
    sb = ind_section(pb, 0, 0)
    add("bottom_longitudinals", 8, 8 * sb["A_net_cm2"], t_b + sb["z_na_cm"] / 100.0,
        8 * sb["I_cm4"] * 1e-4)
    pi = g["inner_bottom_long_profile"]
    si = ind_section(pi, 0, 0)
    add("inner_bottom_longitudinals", 8, 8 * si["A_net_cm2"], hdb - si["z_na_cm"] / 100.0,
        8 * si["I_cm4"] * 1e-4)
    ps = g["strong_frame_profile"]
    ss = ind_section(ps, 0, 0)
    add("side_stringers", 4, 4 * ss["A_net_cm2"], 3.10, 4 * ss["I_cm4"] * 1e-4, 3.10, 3.10)
    return items

def ind_props(items):
    A = sum(i["A"] for i in items)
    zn = sum(i["A"] * i["z"] for i in items) / A
    I = sum(i["Il"] + i["A"] * (i["z"] - zn) ** 2 for i in items)
    return A, zn, I

def S_above_ind(items, zn):
    S = 0.0
    for i in items:
        z0, z1 = i["z0"], i["z1"]
        if z0 is not None and z1 is not None and z1 > z0 + 1e-9 and z0 < zn < z1:
            S += (i["A"] / (z1 - z0)) * 0.5 * (z1 - zn) ** 2
        elif i["z"] > zn:
            S += i["A"] * (i["z"] - zn)
    return S

def main():
    try:
        # ---------- 1. 文件存在 ----------
        missing = [p for p in REQUIRED_FILES if not os.path.exists(p)]
        chk("R2.01_files_exist", "M2要求脚本/JSON/Excel均存在", len(missing) == 0,
            f"missing={missing}")
        if missing:
            raise RuntimeError("required files missing")
        spec = json.load(open(SPEC, encoding="utf-8"))
        d1 = json.load(open(D1, encoding="utf-8"))
        struct = json.load(open(STRUCT, encoding="utf-8"))
        d2 = json.load(open(D2, encoding="utf-8"))
        g = d2["design_geometry"]
        prm = d2["parameters"]

        # ---------- 2. 独立复算核心规范参数 ----------
        L = float(spec["principal_dims"]["L_rule_m"]); B = float(spec["principal_dims"]["B_m"])
        D = float(spec["principal_dims"]["D_m"]); d = float(spec["principal_dims"]["d_design_m"])
        r = 1.25; a = 1.0; Cb = clamp(float(spec["principal_dims"]["Cb_actual"]), 0.6, 0.85)
        K1 = (8195.0 - 50.4 * L + 0.27 * L * L) * 1e-5
        K2 = 2.369 - 2.787 * Cb + 1.345 * Cb * Cb
        W0 = a * K1 * K2 * L * L * B
        K1I = min((1053.0 + 32.8 * L - 0.138 * L * L) * 1e-3, 3.0)
        I0 = K1I * 1.0 * W0 * L * 1e-2
        Kw = (36.9 * L / D - 1.02 * (B / D) * L - 6.33 * L + 2420.0) * 1e-4
        Mw = 1.0 * 1.0 * Kw * L * L * B * (Cb + 0.7)
        KwF = (0.753 * L * L / D - 1.67 * (B / D) * L + 0.0517 * L * L - 57.7 * L + 12300.0) * 1e-4
        Fw_mid = 1.0 * 0.7 * KwF * L * B * (Cb + 0.7)
        Fw_env = 1.0 * 1.0 * KwF * L * B * (Cb + 0.7)
        ok_p = (close(W0, prm["W0"], 1e-6) and close(I0, prm["I0"], 1e-6)
                and close(Mw, prm["Mw_CCS"], 1e-6)
                and close(Fw_mid, prm["Fw_CCS_mid"], 1e-6)
                and close(Fw_env, prm["Fw_CCS_env"], 1e-6))
        chk("R2.02_core_params", "独立复算 W0/I0/Mw/Fw（§2.2.2.1/2.2.2.2/2.2.4.5/2.2.4.6）", ok_p,
            "W0=%.4f I0=%.4f Mw=%.3f Fw_mid=%.3f Fw_env=%.3f" % (W0, I0, Mw, Fw_mid, Fw_env),
            {"W0": W0, "I0": I0, "Kw": Kw, "Mw": Mw, "KwF": KwF, "Fw_mid": Fw_mid, "Fw_env": Fw_env,
             "K1": K1, "K2": K2, "K1I": K1I})

        # h_inner_bottom 独立分支
        Qi = 1617.0; bi = 7.40; li = 31.20; nu = 0.65; phi = math.radians(37.0)
        thresh = math.sqrt(6.0 * Qi * nu / (li * math.tan(phi)))
        h_inner = bi * math.tan(phi) / (12.0 * nu) + Qi / (bi * li) if bi < thresh else \
            Qi / (bi * li) + bi * math.tan(phi) / (8.0 * nu)
        chk("R2.03_h_inner_bottom", "独立复算§8.3.5.1内底计算水柱高 h", close(h_inner, 7.71855, 1e-4),
            f"threshold=sqrt(6Qν/(l tanφ))={thresh:.4f}m > b_i=7.40m → 第二分支 h={h_inner:.5f}m",
            {"threshold_m": thresh, "h_inner_m": h_inner})

        comps = struct["components"]
        cmap = {c["id"]: c for c in comps}
        # 关键红线复算
        P30 = cmap["P30_solid_floor"]; mh = P30["extra"]["manhole"]
        ok_man = (mh["h1_mm"] <= 0.65 * 700.0 and mh["edge_top_mm"] >= max(0.15 * 700.0, 150.0)
                  and mh["edge_bottom_mm"] >= max(0.15 * 700.0, 150.0)
                  and mh["h1_mm"] * 3.0 >= mh["b1_mm"] and mh["hole_edge_gap_mm"] >= 60.0)
        chk("R2.04_manhole", "实肋板人孔§8.4.2.4（h1≤0.65h、上下边距≥150mm、纵骨孔间距≥60mm）",
            ok_man, f"h1={mh['h1_mm']}≤455, edge={mh['edge_top_mm']:.0f}≥150, gap={mh['hole_edge_gap_mm']}≥60",
            mh)
        t_side = cmap["P04_side_plate"]["actual_mm"]; t_deck = cmap["P10_strength_deck"]["actual_mm"]
        t_it = cmap["P07_inner_hull_top"]["actual_mm"]; t_ib = cmap["P08_inner_hull_bottom"]["actual_mm"]
        ok_inner = (t_it >= t_side + 1.0 - 1e-9 and t_ib >= t_side + 1.0 - 1e-9
                    and t_it >= 0.85 * t_deck - 1e-9)
        chk("R2.05_inner_strakes", "内舷板顶/底列板§8.3.4.2/8.3.4.3（厚≥舷侧板+1mm）", ok_inner,
            f"t_side={t_side}, top={t_it}, bottom={t_ib}, 0.85t_deck={0.85*t_deck:.2f}",
            {"t_side": t_side, "t_inner_top": t_it, "t_inner_bottom": t_ib})
        # 强肋骨 7.6 s(h+r)l² ×0.6
        h_db = g["h_db_m"]; l_fr = D - h_db; s_sf = g["s_strong_m"]
        h_sf = d - (h_db + D) / 2.0
        W_sf_ind = 7.6 * s_sf * (h_sf + r) * l_fr ** 2 * 0.6
        W_sf_act = cmap["P42_outer_strong_frame"]["W_actual_cm3"]
        W_sf_inner = cmap["P43_inner_strong_frame"]["W_actual_cm3"]
        ok_sf = (close(W_sf_ind, cmap["P42_outer_strong_frame"]["required_W_cm3"], 1e-5)
                 and W_sf_act >= W_sf_ind - 1e-9 and W_sf_inner >= W_sf_act - 1e-9)
        chk("R2.06_strong_frame", "强肋骨§8.6.3.2 W=7.6s(h+r)l²×0.6(水平撑材)及内舷≥外舷", ok_sf,
            f"W_req={W_sf_ind:.3f}，外舷实取={W_sf_act:.3f}，内舷实取={W_sf_inner:.3f}",
            {"W_req": W_sf_ind, "W_outer": W_sf_act, "W_inner": W_sf_inner, "l_m": l_fr, "h_m": h_sf})
        # 撑材 6.6.5.1
        P46 = cmap["P46_horizontal_strut"]
        h_strut = max(D + 1.0 - 3.10, 2.0); l_strut = 1.22
        pipe_name = P46["extra"]["profile"]
        import re as _re
        nums = [float(x) for x in _re.findall(r"[\d.]+", pipe_name)]
        d_pipe, t_pipe = nums[0], nums[1]
        prop_p = ind_pipe_allow(d_pipe, t_pipe, l_strut)
        a_strut_req = 61.3 * s_sf * h_strut * l_fr / (119.56 - 4.9e-3 * (l_strut * 100.0 / prop_p["r_cm"]) ** 2)
        A_pipe_ind = math.pi / 4.0 * (d_pipe ** 2 - (d_pipe - 2 * t_pipe) ** 2) / 100.0
        P47 = cmap["P47_diagonal_strut"]
        diag_name = P47["extra"]["profile"]
        dnums = [float(x) for x in _re.findall(r"[\d.]+", diag_name)]
        dd, td = dnums[0], dnums[1]
        A_diag_ind = math.pi / 4.0 * (dd ** 2 - (dd - 2 * td) ** 2) / 100.0
        ok_strut = (A_pipe_ind + 1e-9 >= a_strut_req
                    and A_diag_ind + 1e-9 >= 0.5 * a_strut_req
                    and close(P47["actual"], A_diag_ind, 1e-4))
        chk("R2.07_strut", "舷舱水平撑材§8.6.8.1→§6.6.5.1 a=61.3shl/[σ]及斜撑≥0.5a", ok_strut,
            f"a_req={a_strut_req:.3f}cm²，水平Φ{d_pipe:g}×{t_pipe:g} A={A_pipe_ind:.3f}cm²；斜撑Φ{dd:g}×{td:g} A={A_diag_ind:.3f}cm²≥0.5a",
            {"a_req_cm2": a_strut_req, "A_horizontal_cm2": A_pipe_ind, "A_diagonal_cm2": A_diag_ind,
             "h_m": h_strut, "l_m": l_fr})
        # 舱口围板 §8.8.5
        t_coam = cmap["P20_coaming_long_plate"]["actual_mm"]
        t_coam_tr = cmap["P21_coaming_trans_plate"]["actual_mm"]
        A_fl = cmap["P22_coaming_top_flange"]["actual_area_cm2"]
        A_fl_req = 0.12 * (1000.0 * t_coam / 100.0)
        flange_b, flange_t = [float(x) for x in g["coaming_flange_mm"]]
        z_cb_expected = D + g["camber"] * (1.0 - (g["y_t"] / (B / 2.0)) ** 2)
        ok_geom_coam = (close(g["coaming_base_z_m"], z_cb_expected, 1e-6)
                        and close(g["zz_t"], z_cb_expected + g["coaming_height_m"], 1e-6))
        ok_coam = (t_coam >= 0.1 * L + 2.5 - 1e-9 and t_coam >= t_deck - 1e-9
                   and t_coam_tr >= 0.8 * t_coam - 1e-9 and t_coam_tr >= t_deck - 1e-9
                   and A_fl >= A_fl_req - 1e-9 and flange_b <= 15.0 * flange_t + 1e-9
                   and close(A_fl, flange_b * flange_t / 100.0, 1e-6)
                   and cmap["P20_coaming_long_plate"]["inputs"]["h_coaming_m"] * 1000 <= 1500.0
                   and ok_geom_coam)
        chk("R2.08_coaming", "舱口围板§8.8.5+含梁拱甲板起算（t≥0.1L+2.5且≥t甲板；横≥0.8纵；面板≥0.12A且宽≤15t）",
            ok_coam, f"t纵={t_coam}, t横={t_coam_tr}, A面板={A_fl}≥{A_fl_req:.2f}cm², {flange_b:.0f}≤{15*flange_t:.0f}; 围板底z={g['coaming_base_z_m']:.4f}, 顶缘zT={g['zz_t']:.4f}",
            {"t_long": t_coam, "t_trans": t_coam_tr, "A_flange": A_fl, "A_flange_req": A_fl_req,
             "flange_b": flange_b, "flange_t": flange_t, "coaming_base_z_m": g["coaming_base_z_m"],
             "zz_t": g["zz_t"]})
        # 舱口端横梁复算
        P25 = cmap["P25_hatch_end_beam"]
        i25 = P25["inputs"]
        F1 = (0.85 / 2.0) * (7.40 / 2.0); F2 = 0.0; F3 = (29.5 / 2.0) * (7.40 / 2.0)
        P_end = 2.0 * ((F1 + F2) * 1.45 * 0.50 + F3 * 0.25)
        W_end = 1.55 * 1.35 * 0.622 * 2.78 * P_end * 7.40
        I_end = 3.0 * W_end * 7.40
        ok_end = (close(W_end, P25["required_W_cm3"], 1e-5)
                  and P25["W_actual_cm3"] >= W_end - 1e-9
                  and P25["I_actual_cm4"] >= I_end - 1e-9)
        chk("R2.09_hatch_end_beam", "舱口端横梁§2.8.6.1(1)/2.8.6.2 W与I独立复算", ok_end,
            f"P={P_end:.3f}t, W_req={W_end:.2f}, W_act={P25['W_actual_cm3']:.2f}, I_req={I_end:.0f}, I_act={P25['I_actual_cm4']:.0f}",
            {"P_t": P_end, "W_req": W_end, "I_req": I_end})
        # 舷舱横舱壁间距 & Fr46
        bc = cmap["BH_wt_spacing_check"]
        sp_after = [round((b2 - a1) * 0.60, 3) for a1, b2 in zip([26, 38, 46, 54, 66], [38, 46, 54, 66, 78])]
        ok_ws = (bc["pass"] and bc["inputs"]["added_nontight_frame"] == 46
                 and bc["inputs"]["spacings_after_m"] == sp_after
                 and close(bc["inputs"]["sum_after_m"], 31.2, 1e-6)
                 and close(sum(sp_after), 31.2, 1e-6)
                 and 0.25 * 31.2 <= 7.8 + 1e-9 and max(sp_after) <= 0.25 * 31.2 + 1e-9)
        chk("R2.10_wing_bulkhead_spacing", "舷舱横舱壁§8.10.2.1：9.6m>7.8m时Fr46增设非水密舱壁，分隔后[7.2,4.8,4.8,7.2,7.2]和=31.2m",
            ok_ws, f"watertight Fr26/38/54/66/78 + Fr46制荡舱壁；spacings_after={bc['inputs']['spacings_after_m']}, sum={bc['inputs']['sum_after_m']}",
            bc["inputs"])

        # ---------- 3. 全构件逐项校验 ----------
        comp_fail = []
        n_comp = 0
        for c in comps:
            n_comp += 1
            cid = c["id"]; k = c.get("kind")
            if not c.get("pass"):
                comp_fail.append(f"{cid}: pass flag false")
                continue
            if k == "plate":
                req = c.get("required_mm"); act = c.get("actual_mm")
                if act is None or req is None or act + 1e-9 < req:
                    comp_fail.append(f"{cid}: actual {act} < required {req}")
                if c.get("s_m") is not None:
                    st = c["actual_mm"] and c["s_m"] * 1000.0 / c["actual_mm"]
                    if st > c.get("s_over_t_limit", 1e9) + 1e-6:
                        comp_fail.append(f"{cid}: s/t={st} > limit")
                ex = c.get("extra") or {}
                if "h_t" in ex and ex["h_t"] > 75.0 + 1e-6 and not ex.get("stiffened"):
                    comp_fail.append(f"{cid}: h/t={ex['h_t']}>75")
                if "h_over_t_full" in c:
                    if c.get("h_over_t_panel", 999) > 75.0 + 1e-6 or c.get("horizontal_stiffener_spacing_m", 999) > 0.5 + 1e-9:
                        comp_fail.append(f"{cid}: coaming panel h/t/stiffener spacing")
                if "width_pass" in c and not c["width_pass"]:
                    comp_fail.append(f"{cid}: width fail")
                if "opening_pass" in c and not c["opening_pass"]:
                    comp_fail.append(f"{cid}: opening ratio fail")
            elif k == "stiffener":
                act = c["actual"]; prof = act["profile"]; sec_j = act["section"]
                p = prof
                if not (100.0 - 1e-9 <= c["plate_width_mm"] <= 2000.0 + 1e-9):
                    comp_fail.append(f"{cid}: plate_width_mm={c['plate_width_mm']} out of [100,2000]")
                sec_i = ind_section(p, c["plate_width_mm"], c["plate_thick_mm"])
                if not close(sec_i["W_min_cm3"], c["W_actual_cm3"], 1e-3):
                    comp_fail.append(f"{cid}: independent W {sec_i['W_min_cm3']:.3f} != JSON {c['W_actual_cm3']}")
                if not close(sec_i["I_cm4"], c["I_actual_cm4"], 2e-3):
                    comp_fail.append(f"{cid}: independent I {sec_i['I_cm4']:.1f} != JSON {c['I_actual_cm4']}")
                if sec_i["W_min_cm3"] + 1e-6 < c["required_W_cm3"]:
                    comp_fail.append(f"{cid}: W actual < required")
                if c.get("required_I_cm4") is not None and sec_i["I_cm4"] + 1e-6 < c["required_I_cm4"]:
                    comp_fail.append(f"{cid}: I actual < required")
                a_req = 0.154 * c["required_W_cm3"] / c["span_m"]
                if sec_i["a_web_cm2"] + 1e-6 < a_req:
                    comp_fail.append(f"{cid}: a_web {sec_i['a_web_cm2']:.3f}<{a_req:.3f}")
                ht = sec_i["profile_height_mm"] / (float(p.get("t_mm", p.get("tw_mm", p.get("web_t_mm", 1.0)))))
                if ht > 75.0 + 1e-6:
                    comp_fail.append(f"{cid}: h/t {ht} > 75")
            elif k == "strut":
                if c["actual"] + 1e-9 < c["required"]:
                    comp_fail.append(f"{cid}: strut area < required")
            elif k == "pillar":
                if c["actual"] + 1e-9 < c["required"]:
                    comp_fail.append(f"{cid}: pillar P_allow < P_req")
                p = c["extra"]["profile"]
                pr_ind = ind_pipe_allow(p["outer_mm"], p["thick_mm"], c["inputs"]["length_m"])
                if pr_ind["P_allow_kN"] + 1e-6 < c["required"]:
                    comp_fail.append(f"{cid}: independent pipe P {pr_ind['P_allow_kN']:.2f} < {c['required']}")
            elif k == "stiffener_equiv":
                if c["W_actual_cm3"] + 1e-9 < c["required_W_cm3"]:
                    comp_fail.append(f"{cid}: equiv W fail")
            elif k == "profile_check":
                if cid == "P24_coaming_vertical_girder":
                    ed = c.get("actual_dims", {})
                    inp = c.get("inputs", {})
                    ok24 = (ed.get("web_width_mm", 0) + 1e-9 >= inp.get("web_width_min_mm", 1e9)
                            and ed.get("web_thick_mm", 0) + 1e-9 >= inp.get("web_t_min_mm", 1e9)
                            and ed.get("face_t_mm", 0) + 1e-9 >= ed.get("web_thick_mm", 1e9)
                            and ed.get("face_b_mm", 0) + 1e-9 >= 10.0 * ed.get("face_t_mm", 1e9))
                    if not ok24:
                        comp_fail.append(f"{cid}: dims fail")
                elif cid == "P36_wing_tank_floor":
                    inp = c.get("inputs", {})
                    if not (inp.get("face_t_mm", 0) + 1e-9 >= inp.get("web_t_mm", 1e9)
                            and inp.get("face_b_mm", 0) <= 20.0 * inp.get("face_t_mm", 1e9) + 1e-9
                            and inp.get("web_t_mm", 0) + 1e-9 >= inp.get("t_bottom_mm", 1e9)):
                        comp_fail.append(f"{cid}: §8.6.6.3 face_t>=web_t or §1.2.2.3 fail")
                else:
                    req = c.get("required"); act = c.get("actual")
                    if isinstance(req, (int, float)) and isinstance(act, (int, float)) and act + 1e-9 < req:
                        comp_fail.append(f"{cid}: {act} < {req}")
            elif k in ("plate_check", "limit_check"):
                if k == "limit_check":
                    if c.get("mode") == "max" and c["actual"] > c["limit"] + 1e-9:
                        comp_fail.append(f"{cid}: {c['actual']} > {c['limit']}")
            else:
                comp_fail.append(f"{cid}: unknown kind {k}")
        # 硬红线：所有带板构件有效带板宽 100 mm <= b <= 2000 mm
        pw_all = []
        for c in comps:
            if c.get("plate_width_mm") is not None:
                pw_all.append((c["id"], c["plate_width_mm"]))
            act = c.get("actual")
            if isinstance(act, dict) and isinstance(act.get("section"), dict):
                v = act["section"].get("plate_width_mm")
                if v is not None:
                    pw_all.append((c["id"], v))
            ex = c.get("extra") if isinstance(c.get("extra"), dict) else {}
            if isinstance(ex.get("section"), dict) and ex["section"].get("plate_width_mm") is not None:
                pw_all.append((c["id"], ex["section"]["plate_width_mm"]))
            if ex.get("plate_width_mm") is not None:
                pw_all.append((c["id"], ex["plate_width_mm"]))
        pw_bad = [(i, w) for i, w in pw_all if not (100.0 - 1e-9 <= float(w) <= 2000.0 + 1e-9)]
        if pw_bad:
            comp_fail.extend([f"{i}: plate_width {w} mm out of [100,2000]" for i, w in pw_bad[:10]])
        chk("R2.11_components_100pct", f"全构件合格率100%（共{n_comp}项：实取≥规范值、s/t、h/t、a_web、带板宽100~2000mm）",
            len(comp_fail) == 0 and n_comp == struct["meta"]["component_count"],
            (f"failed={comp_fail[:8]}" if comp_fail else f"{n_comp}/{n_comp} PASS"),
            {"component_count": n_comp, "fail_count": len(comp_fail)})

        # ---------- 3b. 审核打回项专项独立复算（Round 1 缺陷 #1/#2/#3/#4） ----------
        # #1 倒角钢 Γ 方向（L125x80x8 + 600x10 应约 111.79 cm³，而非 L 型 43.69）
        p_ang = {"name": "L125x80x8", "family": "unequal_angle", "a_mm": 125, "b_mm": 80,
                 "t_mm": 8, "rolled": True}
        sec_ang = ind_section(p_ang, 600.0, 10.0)
        ok_ang = (close(sec_ang["W_min_cm3"], 111.7926, 2e-3)
                  and close(sec_ang["I_cm4"], 1246.6054, 2e-3))
        chk("R2.23_angle_gamma_orientation", "缺陷#1：船用倒角钢Γ截面方向独立复算（L125×80×8+600×10→W≈111.79cm³）",
            ok_ang, f"W={sec_ang['W_min_cm3']:.3f} cm³ (期望111.793)，I={sec_ang['I_cm4']:.1f} cm⁴，z_na={sec_ang['z_na_cm']:.3f}cm",
            {"W_min_cm3": sec_ang["W_min_cm3"], "I_cm4": sec_ang["I_cm4"], "z_na_cm": sec_ang["z_na_cm"]})

        # #3 §2.8.1.1 甲板横梁 W=5cshl² 与 §2.8.1.2 I≥3Wl
        beam_cases = [
            ("ER07_deck_beam", 1.45, 0.50, 0.50, B / 2.0),
            ("DH1_deck_beam", 1.0, S_DH if False else 0.60, 0.35, 6.40 / 2.0),
            ("DH2_deck_beam", 1.0, 0.60, 0.20, 5.00 / 2.0),
        ]
        beam_bad = []
        beam_vals = {}
        for bid, c_b, s_b, h_b, l_b in beam_cases:
            Wb_exp = 5.0 * c_b * s_b * h_b * l_b * l_b
            Ib_exp = 3.0 * Wb_exp * l_b
            cc = cmap[bid]
            prof_b = cc["actual"]["profile"]
            sec_b = ind_section(prof_b, cc["plate_width_mm"], cc["plate_thick_mm"])
            beam_vals[bid] = {"W_expected": round(Wb_exp, 4), "I_expected": round(Ib_exp, 4),
                              "W_actual": round(sec_b["W_min_cm3"], 3), "I_actual": round(sec_b["I_cm4"], 3),
                              "W_req_json": cc.get("required_W_cm3"), "I_req_json": cc.get("required_I_cm4")}
            if not (close(cc.get("required_W_cm3"), Wb_exp, 1e-3, 0.01)
                    and close(cc.get("required_I_cm4"), Ib_exp, 1e-3, 0.02)
                    and sec_b["W_min_cm3"] + 1e-6 >= Wb_exp
                    and sec_b["I_cm4"] + 1e-6 >= Ib_exp
                    and 100.0 <= cc["plate_width_mm"] <= 2000.0):
                beam_bad.append(bid)
        chk("R2.24_deck_beam_factor5_I", "缺陷#3：§2.8.1.1甲板横梁W=5cshl²且§2.8.1.2 I≥3Wl（ER07/DH1/DH2）",
            len(beam_bad) == 0, f"failed={beam_bad}; {beam_vals}", beam_vals)

        # #4a/4b 机舱单底实肋板与支柱（§2.5.2.2 / §2.11.2.1）
        l_er_ind = B
        l1_er_ind = 10.0
        ratio_ind = clamp(l1_er_ind / l_er_ind, 1.1, 1.7)
        K_er_ind = 2.0 * (ratio_ind - 1.1) + 3.5
        f_er_ind = 1.0
        W_er_ind = K_er_ind * 0.50 * (f_er_ind * d + r) * l_er_ind ** 2
        cc_er = cmap["ER02_floor"]
        sec_er = ind_section(cc_er["actual"]["profile"], cc_er["plate_width_mm"], cc_er["plate_thick_mm"])
        ok_er = (close(cc_er["required_W_cm3"], W_er_ind, 1e-4)
                 and sec_er["W_min_cm3"] + 1e-6 >= W_er_ind
                 and 100.0 <= cc_er["plate_width_mm"] <= 2000.0)
        chk("R2.25_engine_floor_rule", "缺陷#4b：§2.5.2.2机舱单底实肋板 W=K s(fd+r)l²，a=2.0,b=3.5,l=B=9.84m",
            ok_er, f"l={l_er_ind:.2f}, l1/l={l1_er_ind/l_er_ind:.4f}→{ratio_ind:.2f}, K={K_er_ind:.2f}, W_req={W_er_ind:.2f}, W_act={sec_er['W_min_cm3']:.1f}, 带板宽={cc_er['plate_width_mm']}mm",
            {"l_m": l_er_ind, "ratio": ratio_ind, "K": K_er_ind, "W_req": W_er_ind,
             "W_actual": sec_er["W_min_cm3"], "plate_width_mm": cc_er["plate_width_mm"]})
        # 4a 支柱 k=0.5(1+d0/h)
        h_deck_ind = 0.50; c_deck_ind = 1.45; d0_ind = 0.6 * d
        k_p_ind = 0.5 * (1.0 + d0_ind / h_deck_ind)
        P_p_ind = 9.81 * k_p_ind * c_deck_ind * 2.50 * 4.92 * h_deck_ind
        cc_p = cmap["ER05_pillar"]
        prof_p = cc_p["extra"]["profile"]
        pipe_p = ind_pipe_allow(prof_p["outer_mm"], prof_p["thick_mm"], cc_p["inputs"]["length_m"])
        ok_p = (close(cc_p["inputs"]["k"], k_p_ind, 2e-3)
                and close(cc_p["required"], P_p_ind, 2e-3)
                and pipe_p["P_allow_kN"] + 1e-6 >= P_p_ind)
        chk("R2.26_pillar_k_rule", "缺陷#4a：§2.11.2.1机舱支柱 k=0.5(1+d0/h)=3.206并重选管校验",
            ok_p, f"k={k_p_ind:.4f}, P_req={P_p_ind:.3f}kN, P_allow={pipe_p['P_allow_kN']:.2f}kN({prof_p['name']})",
            {"k": k_p_ind, "P_req": P_p_ind, "P_allow": pipe_p["P_allow_kN"], "profile": prof_p["name"]})
        # 4c 舷舱单底实肋板面板厚>=腹板厚
        cc_wf = cmap["P36_wing_tank_floor"]; iwf = cc_wf["inputs"]
        ok_wf = (iwf["face_t_mm"] + 1e-9 >= iwf["web_t_mm"] and
                 iwf["face_b_mm"] <= 20.0 * iwf["face_t_mm"] + 1e-9 and
                 iwf["web_t_mm"] + 1e-9 >= iwf["t_bottom_mm"] and
                 cc_wf["actual"] + 1e-9 >= cc_wf["required"])
        chk("R2.27_wing_floor_face", "缺陷#4c：§8.6.6.3舷舱单底实肋板上缘面板厚≥腹板厚且§1.2.2.3宽≤20t",
            ok_wf, f"web_t={iwf['web_t_mm']}, face={iwf['face_b_mm']}×{iwf['face_t_mm']}, t_bottom={iwf['t_bottom_mm']}",
            {"web_t_mm": iwf["web_t_mm"], "face_t_mm": iwf["face_t_mm"], "face_b_mm": iwf["face_b_mm"]})
        # 5a 板厚工程梯度（非一刀切12-13mm）
        grad = {k: g[k] for k in ["t_bottom_mm", "t_bilge_mm", "t_side_mm", "t_sheer_mm",
                                  "t_inner_mid_mm", "t_inner_top_mm", "t_inner_bot_mm",
                                  "t_inner_bottom_mm", "t_keel_mm", "t_deck_mm",
                                  "t_deck_edge_mm", "t_corner_mm", "t_coaming_mm"]}
        ok_grad = (max(grad["t_bottom_mm"], grad["t_bilge_mm"], grad["t_side_mm"],
                       grad["t_inner_mid_mm"], grad["t_inner_bottom_mm"]) <= 10.0 + 1e-9
                   and grad["t_keel_mm"] <= 11.0 + 1e-9
                   and grad["t_inner_top_mm"] <= 11.0 + 1e-9 and grad["t_inner_bot_mm"] <= 11.0 + 1e-9
                   and grad["t_deck_mm"] <= 12.0 + 1e-9
                   and grad["t_corner_mm"] >= 1.5 * grad["t_deck_mm"] - 1e-9
                   and grad["t_coaming_mm"] + 1e-9 >= grad["t_deck_mm"])
        chk("R2.28_plate_gradient", "缺陷#5a：55m船合理板厚梯度（船底/舭/舷/内舷中/内底=10mm，龙骨/内舷顶底=11mm，甲板≤12mm且角隅=1.5t、围板≥t甲板）",
            ok_grad, f"{grad}", grad)

        # ---------- 4. 独立重建剖面并复算 VD/W ----------
        items_i = build_items_ind(g)
        A_i, zn_i, I_i = ind_props(items_i)
        zT = g["zz_t"]; yT = g["y_t"]
        VD_i = max((zT - zn_i) * (0.9 + 0.2 * yT / B), D - zn_i)
        Wb_i = I_i / zn_i; Wd_i = I_i / VD_i
        secj = d2["section"]
        ok_sec = (close(A_i, secj["A_total_cm2"], 2e-3) and close(zn_i, secj["z_n_m"], 2e-3)
                  and close(I_i, secj["I_total_cm2m2"], 2e-3) and close(VD_i, secj["VD_m"], 1e-5)
                  and close(Wb_i, secj["W_bottom_cm2m"], 2e-3)
                  and close(Wd_i, secj["W_deck_VD_cm2m"], 2e-3))
        chk("R2.12_section_independent", "独立重建全船中横剖面（全船值）复算 A/zn/I/VD/W",
            ok_sec, f"A={A_i:.2f}, zn={zn_i:.5f}, I={I_i:.2f}, VD={VD_i:.5f}, Wb={Wb_i:.1f}, Wd={Wd_i:.1f}",
            {"A_cm2": A_i, "zn_m": zn_i, "I_cm2m2": I_i, "VD_m": VD_i,
             "W_bottom_cm2m": Wb_i, "W_deck_VD_cm2m": Wd_i})
        chk("R2.13_modulus_closure", "总纵模数闭环 W_bottom≥W0、W_deck(VD)≥W0、I≥I0",
            Wb_i >= W0 - 1e-6 and Wd_i >= W0 - 1e-6 and I_i >= I0 - 1e-6,
            f"W_bottom/W0={Wb_i/W0:.3f}, W_deck/W0={Wd_i/W0:.3f}, I/I0={I_i/I0:.3f}",
            {"W0": W0, "I0": I0})
        # 剖面项合计闭合
        chk("R2.14_section_item_sum", "全船剖面明细与汇总闭合（qty_full_ship、ΣA、ΣAz、ΣI）",
            close(sum(it["A_total_cm2"] for it in secj["items"]), secj["A_total_cm2"], 1e-3)
            and close(sum(it["A_total_cm2"] * it["z_m"] for it in secj["items"]), secj["Sum_Az_cm2m"], 1e-3)
            and close(sum(it["I_contrib_cm2m2"] for it in secj["items"]), secj["I_total_cm2m2"], 1e-3),
            f"items={len(secj['items'])}")

        # ---------- 5. 应力/剪应力独立复算 ----------
        ext = d1["static_equilibrium"]["load"]["extremes"]
        Ms = abs(ext["M_kNm"]["max_abs"]["value"]); Ns = abs(ext["N_kN"]["max_abs"]["value"])
        Mv = Ms + Mw
        sig_s_deck = 10.0 * Ms / Wd_i; sig_s_bot = 10.0 * Ms / Wb_i
        sig_v_deck = 10.0 * Mv / Wd_i; sig_v_bot = 10.0 * Mv / Wb_i
        ok_sig = (max(sig_s_deck, sig_s_bot) <= 137.0 + 1e-9 and max(sig_v_deck, sig_v_bot) <= 157.0 + 1e-9)
        chk("R2.15_normal_stress", "§2.2.4.7–10 码头/航行正应力≤137/157 MPa（VD与船底）", ok_sig,
            f"σs={sig_s_deck:.2f}/{sig_s_bot:.2f}, σ1={sig_v_deck:.2f}/{sig_v_bot:.2f} MPa",
            {"sigma_s_deck": sig_s_deck, "sigma_s_bottom": sig_s_bot,
             "sigma_v_deck": sig_v_deck, "sigma_v_bottom": sig_v_bot, "M_s": Ms, "M_voy": Mv})
        S_i = S_above_ind(items_i, zn_i)
        sum_t = 2.0 * g["t_side_mm"] + 2.0 * g["t_inner_mid_mm"]
        def tau(F, K):
            return K * 1.0 * F * S_i / (I_i * sum_t)
        tau_s_out, tau_s_in = tau(Ns, 0.84), tau(Ns, 1.20)
        tau_v_out, tau_v_in = tau(Ns + Fw_env, 0.84), tau(Ns + Fw_env, 1.20)
        tau_vd_out, tau_vd_in = tau(1.10 * Ns + Fw_env, 0.84), tau(1.10 * Ns + Fw_env, 1.20)
        ok_tau = (max(tau_s_out, tau_s_in) <= 80.0 + 1e-9 and max(tau_v_out, tau_v_in) <= 91.0 + 1e-9
                  and max(tau_vd_out, tau_vd_in) <= 91.0 + 1e-9)
        ok_tau_cmp = (close(max(tau_s_out, tau_s_in), max(d2["stress"]["shear_static"]["tau_outer_MPa"], d2["stress"]["shear_static"]["tau_inner_MPa"]), 1e-3)
                      and close(max(tau_v_out, tau_v_in), max(d2["stress"]["shear_voyage"]["tau_outer_MPa"], d2["stress"]["shear_voyage"]["tau_inner_MPa"]), 1e-3))
        chk("R2.16_shear_stress", "§2.2.4.11/12 剪应力≤80/91 MPa（双舷大舱口 K0=0.84,K1=1.2,β=1.0）",
            ok_tau and ok_tau_cmp,
            f"S={S_i:.1f} cm²·m, Σt={sum_t:.1f}mm；τs={max(tau_s_out,tau_s_in):.2f} MPa, τ1={max(tau_v_out,tau_v_in):.2f}, τ1(+10%N)={max(tau_vd_out,tau_vd_in):.2f}",
            {"S_cm2m": S_i, "sum_t_mm": sum_t, "tau_static_max": max(tau_s_out, tau_s_in),
             "tau_voyage_max": max(tau_v_out, tau_v_in), "tau_voyage_design110N": max(tau_vd_out, tau_vd_in),
             "K_outer": 0.84, "K_inner": 1.20, "beta": 1.0})

        # ---------- 6. 屈曲独立复算 ----------
        buck_fail = []
        bmap = {b["id"]: b for b in d2["buckling"]}
        t_dk = g["t_deck_mm"]; dt = ind_delta(t_dk, "deck"); tb = t_dk - dt
        s_b01 = 0.6; l_b01 = g["deck_strip_width_m"]
        sE = (1 + (s_b01 / l_b01) ** 2) ** 2 * 2.1 / 2.1 * 1.0 * (PI2 * E / (12 * (1 - MU ** 2))) * (tb / s_b01) ** 2 * 1e-6
        scr = ind_sigma_cr(sE)
        Cy11 = 0.75 / (l_b01 / s_b01 + 1.0)
        sigma_u_ind = (1.0 - 2.0 * Cy11) * sE + Cy11 * REH
        allow_b01 = 0.8 * sigma_u_ind if sE < REH else scr
        b01j = bmap["B01_strength_deck_panel"]
        z_b01_ind = g["coaming_base_z_m"]  # 12mm甲板内带最高点 y=3.70m 含梁拱甲板
        sc = 10.0 * Mv * (z_b01_ind - zn_i) / I_i
        b01_errs = []
        if not (allow_b01 + 1e-9 >= sc):
            b01_errs.append(f"allow={allow_b01:.3f}<comp={sc:.3f}")
        if not close(sE, b01j["sigma_E_MPa"], 2e-3):
            b01_errs.append(f"sE {sE:.3f}!={b01j['sigma_E_MPa']}")
        if not close(allow_b01, b01j.get("allowable_11_MPa"), 2e-3):
            b01_errs.append(f"allow {allow_b01:.3f}!={b01j.get('allowable_11_MPa')}")
        if abs(b01j["inputs"]["z_m"] - z_b01_ind) > 5.1e-5:
            b01_errs.append(f"z {b01j['inputs']['z_m']}!={z_b01_ind:.6f}")
        if not b01j.get("pass", False):
            b01_errs.append("json_pass=False")
        ok_b01 = len(b01_errs) == 0
        if not ok_b01:
            buck_fail.append("B01(" + "; ".join(b01_errs) + ")")
        t_c = g["t_coaming_mm"]; dtc = ind_delta(t_c, "coam"); tbc = t_c - dtc
        z_cb_i = g["coaming_base_z_m"]; z_t_i = g["zz_t"]
        for idx, (za, zb) in enumerate([(z_cb_i, z_cb_i + 0.5), (z_cb_i + 0.5, z_t_i)], start=1):
            psi = clamp((za - zn_i) / (zb - zn_i), 0.0, 1.0)
            cy = 8.4 / (psi + 1.1)
            sE2 = cy * (PI2 * E / (12 * (1 - MU ** 2))) * (tbc / 0.5) ** 2 * 1e-6
            scr2 = ind_sigma_cr(sE2)
            sc2 = 10.0 * Mv * (zb - zn_i) / I_i
            bid = f"B0{1+idx}_coaming_panel_{idx}"
            if not (scr2 >= sc2 and close(sE2, bmap[bid]["sigma_E_MPa"], 2e-3)):
                buck_fail.append(bid)
        for bid, t_key, zloc, cat in [("B04_bottom_panel", "t_bottom_mm", 0.0, "bottom"),
                                      ("B05_inner_bottom_panel", "t_inner_bottom_mm", h_db, "bottom")]:
            tt = g[t_key]; dtb = ind_delta(tt, cat); tbb = tt - dtb
            sE3 = (8.4 / 2.1) * (PI2 * E / (12 * (1 - MU ** 2))) * (tbb / g["s_bottom_long_m"]) ** 2 * 1e-6
            scr3 = ind_sigma_cr(sE3)
            sc3 = 10.0 * Mv * abs(zloc - zn_i) / I_i
            if not (scr3 >= sc3 and close(sE3, bmap[bid]["sigma_E_MPa"], 2e-3)):
                buck_fail.append(bid)
        for bid, prof_key, zloc, t_key, l_key in [
            ("B06_bottom_longitudinal", "bottom_long_profile", 0.0, "t_bottom_mm", "s_bottom_long_m"),
            ("B07_inner_bottom_longitudinal", "inner_bottom_long_profile", h_db, "t_inner_bottom_mm", "s_bottom_long_m")]:
            prof = g[prof_key]; s_loc = g[l_key]
            sec_l = ind_section(prof, 0.5 * s_loc * 1000.0, g[t_key])
            sE4 = PI2 * E * sec_l["I_cm4"] / ((g["s_floor_m"] ** 2) * (sec_l["A_net_cm2"] + 10.0 * s_loc * g[t_key])) * 1e-4
            scr4 = ind_sigma_cr(sE4)
            sc4 = 10.0 * Mv * abs(zloc - zn_i) / I_i
            if not (scr4 >= 1.35 * sc4 and close(sE4, bmap[bid]["sigma_E_MPa"], 3e-3)):
                buck_fail.append(bid)
        # shear panel buckling
        for bid, t_key, hpanel, cat_s in [("B08_side_shear_panel", "t_side_mm", 3.10 - g["R_bilge_m"], "side"),
                                          ("B09_inner_hull_shear_panel", "t_inner_mid_mm", 3.10 - h_db, "inner_hull")]:
            tt = g[t_key]; dtb = ind_delta(tt, cat_s); tbb = tt - dtb
            cy = 5.34 + 4.0 * (g["s_frame_m"] / hpanel) ** 2
            tE = cy * (PI2 * E / (12 * (1 - MU ** 2))) * (tbb / g["s_frame_m"]) ** 2 * 1e-6
            tcr = ind_tau_cr(tE)
            if not close(tE, bmap[bid]["tau_E_MPa"], 2e-3):
                buck_fail.append(bid)
            if bid == "B08_side_shear_panel" and tcr < max(tau_s_out, tau_v_out):
                buck_fail.append(bid + "_tau")
            if bid == "B09_inner_hull_shear_panel" and tcr < max(tau_s_in, tau_v_in):
                buck_fail.append(bid + "_tau")
        all_bpass = all(b["pass"] for b in d2["buckling"])
        chk("R2.17_buckling", "§2.2.5 屈曲强度全部PASS（甲板/围板/船底/内底板格、纵骨、舷侧剪切）",
            len(buck_fail) == 0 and all_bpass,
            (f"failed={buck_fail}" if buck_fail else f"{len(d2['buckling'])}/{len(d2['buckling'])} PASS"),
            {"n_buckling": len(d2["buckling"]), "all_json_pass": all_bpass})

        # ---------- 7. Excel 校验（真动态公式/精确引用/零错误） ----------
        wb = openpyxl.load_workbook(XLSX, data_only=False)
        expected_sheets = ["1_总览与规范参数", "2_外板与甲板", "3_骨架与舱壁上建",
                           "4_中横剖面模数与应力屈曲", "5_2026与2009规范对比"]
        sheets_ok = wb.sheetnames == expected_sheets
        n_form = 0; err_tokens = []; all_text = []
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for cell in row:
                    v = cell.value
                    if v is None:
                        continue
                    sv = str(v); all_text.append(sv)
                    if sv.startswith("="):
                        n_form += 1
                    for tok in ("#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A"):
                        if tok in sv:
                            err_tokens.append((ws.title, cell.coordinate, tok))
        no_debug = "示例" not in " ".join(all_text)
        ws1 = wb["1_总览与规范参数"]; ws4 = wb["4_中横剖面模数与应力屈曲"]
        n_items = len(secj["items"]); last_item = 4 + n_items
        tot_row = last_item + 1; zn_row = tot_row + 2; I_row = zn_row + 1
        VD_row = zn_row + 2; Wb_row = zn_row + 3; Wd_row = zn_row + 4
        W0_row = zn_row + 5; I0_row = zn_row + 6
        st_title = I0_row + 6; st_hdr = st_title + 1
        # 7.1 Sheet4 明细 F/H/I 与合计/中和轴/W 全部真公式
        form_errs = []
        for rr in range(5, last_item + 1):
            exp = {f"F{rr}": f"=D{rr}*E{rr}", f"H{rr}": f"=D{rr}*(E{rr}-B{zn_row})^2",
                   f"I{rr}": f"=G{rr}+H{rr}"}
            for coord, f in exp.items():
                if ws4[coord].value != f:
                    form_errs.append(f"{coord}={ws4[coord].value!r}≠{f!r}")
        for col in ("D", "F", "G", "H", "I"):
            if ws4[f"{col}{tot_row}"].value != f"=SUM({col}5:{col}{last_item})":
                form_errs.append(f"{col}{tot_row} SUM")
        exact4 = {
            f"B{zn_row}": f"=F{tot_row}/D{tot_row}",
            f"B{I_row}": f"=I{tot_row}",
            f"B{Wb_row}": f"=B{I_row}/B{zn_row}",
            f"B{Wd_row}": f"=B{I_row}/B{VD_row}",
        }
        for coord, f in exact4.items():
            if ws4[coord].value != f:
                form_errs.append(f"{coord}={ws4[coord].value!r}≠{f!r}")
        # 7.2 Sheet4 应力表 D/F 真公式（8行：4正应力+4剪应力）
        stress_rows_exp = [st_hdr + 1 + i for i in range(8)]
        for rr in stress_rows_exp:
            dv = ws4.cell(row=rr, column=4).value
            fv = ws4.cell(row=rr, column=6).value
            cv = ws4.cell(row=rr, column=3).value
            if not (isinstance(dv, str) and dv.startswith("=") and isinstance(fv, str) and fv.startswith("=IF(")):
                form_errs.append(f"stress row {rr} D/F not formula")
            if not (isinstance(cv, str) and cv.startswith("=")):
                form_errs.append(f"stress row {rr} C not ref formula")
        # 7.3 Sheet1 结果区33..48全部跨表公式且行号精准
        s4ref = "'4_中横剖面模数与应力屈曲'!"
        exp_s1 = {
            33: f"={s4ref}B{zn_row}", 34: f"={s4ref}D{tot_row}", 35: f"={s4ref}I{tot_row}",
            36: f"={s4ref}B{VD_row}", 37: f"={s4ref}B{Wb_row}", 38: f"={s4ref}B{Wd_row}",
            39: "=B23", 40: "=B25",
            41: f"={s4ref}D{stress_rows_exp[0]}", 42: f"={s4ref}D{stress_rows_exp[1]}",
            43: f"={s4ref}D{stress_rows_exp[2]}", 44: f"={s4ref}D{stress_rows_exp[3]}",
            45: f"={s4ref}D{stress_rows_exp[4]}", 46: f"={s4ref}D{stress_rows_exp[5]}",
            47: f"={s4ref}D{stress_rows_exp[6]}", 48: f"={s4ref}D{stress_rows_exp[7]}",
        }
        for row, f in exp_s1.items():
            if ws1[f"B{row}"].value != f:
                form_errs.append(f"S1 B{row}={ws1[f'B{row}'].value!r}≠{f!r}")
        # 7.4 Sheet1 汇总 B52 精准引用 Sheet2/3 计数单元格（不得用范围COUNTA多算标题行）
        n_plate = sum(1 for c in comps if c["kind"] == "plate")
        n_other = len(comps) - n_plate
        cnt2_row = 4 + n_plate + 1
        cnt3_row = 4 + n_other + 1
        exp_b52 = f"='2_外板与甲板'!B{cnt2_row}+'3_骨架与舱壁上建'!B{cnt3_row}"
        if ws1["B52"].value != exp_b52:
            form_errs.append(f"B52={ws1['B52'].value!r}≠{exp_b52!r}")
        if "COUNTA" in str(ws1["B52"].value) or "COUNTA" in str(ws1["A52"].value):
            form_errs.append("B52 still uses COUNTA range")
        for coord in ("B53", "B54", "B55", "B56"):
            if not (isinstance(ws1[coord].value, str) and ws1[coord].value.startswith("=")):
                form_errs.append(f"S1 {coord} not formula")
        # 7.5 静态数值闭合（明细D/E/G、VD/W0/I0）
        num_errs = []
        for idx, it in enumerate(secj["items"]):
            rr = 5 + idx
            for col, key in (("D", "A_total_cm2"), ("E", "z_m"), ("G", "i_local_total_cm2m2")):
                v = ws4[f"{col}{rr}"].value
                if not isinstance(v, (int, float)) or not close(float(v), float(it[key]), 1e-3, 1e-6):
                    num_errs.append(f"ws4 {col}{rr}")
        if not (isinstance(ws4[f"B{VD_row}"].value, (int, float)) and close(float(ws4[f"B{VD_row}"].value), VD_i, 1e-4)):
            num_errs.append("VD cell")
        if not (isinstance(ws4[f"B{W0_row}"].value, (int, float)) and close(float(ws4[f"B{W0_row}"].value), W0, 1e-6)):
            num_errs.append("W0 cell")
        if not (isinstance(ws4[f"B{I0_row}"].value, (int, float)) and close(float(ws4[f"B{I0_row}"].value), I0, 1e-6)):
            num_errs.append("I0 cell")
        def count_rows(ws):
            cnt = 0; r = 5
            while True:
                v = ws.cell(row=r, column=1).value
                if v is None or "构件数" in str(v):
                    break
                cnt += 1; r += 1
            return cnt
        cnt2 = count_rows(wb["2_外板与甲板"]); cnt3 = count_rows(wb["3_骨架与舱壁上建"])
        cnt5 = count_rows(wb["5_2026与2009规范对比"])
        excel_ok = (sheets_ok and n_form >= 100 and len(err_tokens) == 0 and no_debug
                    and len(form_errs) == 0 and len(num_errs) == 0
                    and cnt2 == n_plate and cnt3 == n_other and cnt5 >= 8)
        chk("R2.18_excel", "Excel有效：5 Sheet、≥100个真动态公式、跨表精准引用、无示例调试字/错误值、表行数一致",
            excel_ok,
            f"sheets_ok={sheets_ok}, formulas={n_form}, errs={err_tokens[:3]}, form_errs={form_errs[:3]}, num_errs={num_errs[:3]}, no_debug={no_debug}, rows2={cnt2}/{n_plate}, rows3={cnt3}/{n_other}, rows5={cnt5}",
            {"formulas": n_form, "sheet2_rows": cnt2, "sheet3_rows": cnt3, "sheet5_rows": cnt5,
             "formula_errors": len(form_errs), "numeric_errors": len(num_errs)})

        # ---------- 8. 术语与防串单扫描 ----------
        scan_hits = {}
        pats = ["\u90a6\u7ed2", "HH" + "4675", "94" + "." + "60", "118" + "." + "6"]
        for f in SCAN_FILES:
            if not os.path.exists(f):
                continue
            if f.endswith(".xlsx"):
                wb2 = openpyxl.load_workbook(f, data_only=False)
                txt = " ".join(str(c.value) for ws in wb2.worksheets for row in ws.iter_rows()
                               for c in row if c.value is not None)
            else:
                txt = open(f, encoding="utf-8", errors="ignore").read()
            hits = {p: txt.count(p) for p in pats if txt.count(p)}
            if hits:
                scan_hits[os.path.relpath(f, ROOT)] = hits
        chk("R2.19_terminology_scan", "M2全部脚本/JSON/Excel/报告：术语错别字=0且无2009模板船号/尺度串",
            len(scan_hits) == 0, f"hit_files={ {k: sum(v.values()) for k, v in scan_hits.items()} }",
            {"scanned_files": [os.path.relpath(f, ROOT) for f in SCAN_FILES if os.path.exists(f)]})
        # 必须出现规范术语“邦戎”
        term_ok = all(("邦戎" in open(f, encoding="utf-8", errors="ignore").read())
                      for f in [STRUCT, D2] if f.endswith(".json"))
        chk("R2.20_terminology_present", "结果JSON使用正确术语“邦戎（Bonjean）曲线”", term_ok)

        # ---------- 9. assumptions_ledger 完整性 ----------
        led = " ".join(x.get("text", "") for x in d2.get("assumptions_ledger", []))
        need = ["ReH=235", "ν=0.65", "700mm", "450mm", "31.2", "Fr46", "护舷材", "440", "3.5", "双桨"]
        miss = [k for k in need if k not in led]
        chk("R2.21_assumptions_ledger", "assumptions_ledger显式覆盖材料/散货/双底700vs450/货舱长/舷舱横壁/护舷材/Ne/舵面积/双桨",
            len(miss) == 0 and len(d2.get("assumptions_ledger", [])) >= 20,
            f"ledger_items={len(d2.get('assumptions_ledger', []))}, missing={miss}")

        # ---------- 10. 与M1静水极值接入 & JSON closure ----------
        chk("R2.22_m1_link", "直接接入M1静水弯矩/剪力极值并形成总纵闭环",
            close(Ms, 34227.7694, 1e-4) and close(Ns, 3202.7291, 1e-4)
            and d2["closure"]["overall_pass"],
            f"M_s={Ms:.4f} kN·m, N_s={Ns:.4f} kN, closure={d2['closure']['overall_pass']}")

        # ---------- 11. R2.29 过时硬编码文案清理校验 ----------
        stale_patterns = ["84cm²", "zT=6.13m", "之和48mm", "舷顶列板按§8.3.3.1取12mm"]
        stale_hits = []
        def _scan_stale(label, text):
            for pat in stale_patterns:
                if pat in text:
                    stale_hits.append(f"{label}:{pat}")
        # JSON 全量
        _scan_stale("design2_results.json", json.dumps(d2, ensure_ascii=False))
        _scan_stale("structure_components_2026.json", json.dumps(struct, ensure_ascii=False))
        # M2 报告：排除 §12 历史修复对照表
        if os.path.exists(REPORT_MD):
            rpt_txt = open(REPORT_MD, encoding="utf-8").read()
            rpt_main = rpt_txt.split("## 12.")[0] if "## 12." in rpt_txt else rpt_txt
            _scan_stale("M2_worker_report.md(§12前)", rpt_main)
        else:
            stale_hits.append("M2_worker_report.md:missing")
        # Excel 全部 Sheet4/5 单元格扫描 + Sheet4 明细名称逐项与JSON一致
        ws4b = wb["4_中横剖面模数与应力屈曲"]; ws5b = wb["5_2026与2009规范对比"]
        xl_hits = []
        for wsx in (ws4b, ws5b):
            for rowx in wsx.iter_rows():
                for cellx in rowx:
                    if isinstance(cellx.value, str):
                        _scan_stale(f"xlsx:{wsx.title}!{cellx.coordinate}", cellx.value)
                        if "84cm²" in cellx.value:
                            xl_hits.append(cellx.coordinate)
        sheet4_name_errs = []
        for idx, it in enumerate(secj["items"]):
            rr = 5 + idx
            if str(ws4b[f"A{rr}"].value) != it["id"] or str(ws4b[f"B{rr}"].value) != it["name"]:
                sheet4_name_errs.append(f"row{rr}")
        # section.items 名称/备注板厚文字必须与 design_geometry 实际厚度一致
        thick_map = {
            "bottom_flat": g["t_bottom_mm"], "keel_extra": g["t_keel_mm"],
            "bilge_arc": g["t_bilge_mm"], "side_shell": g["t_side_mm"],
            "sheerstrake": g["t_sheer_mm"], "inner_bottom": g["t_inner_bottom_mm"],
            "inner_hull_bot": g["t_inner_bot_mm"], "inner_hull_mid": g["t_inner_mid_mm"],
            "inner_hull_top": g["t_inner_top_mm"], "deck_strip_inner": g["t_deck_mm"],
            "deck_edge": g["t_deck_edge_mm"], "coaming_plate": g["t_coaming_mm"],
            "center_girder": g["t_keel_mm"], "side_girders": g["t_bottom_mm"],
        }
        thick_errs = []
        for it in secj["items"]:
            exp_t = thick_map.get(it["id"])
            if exp_t is None:
                continue
            txt = f"{it.get('name','')} {it.get('note','')}"
            vals = [float(x) for x in re.findall(r"(?:t\s*[=＝]\s*|厚\s*)([0-9]+(?:\.[0-9]+)?)\s*mm", txt)]
            if not vals:
                thick_errs.append(f"{it['id']}: no thickness text")
            for v in vals:
                if abs(v - float(exp_t)) > 1e-6:
                    thick_errs.append(f"{it['id']}: text {v:g}mm != geo {exp_t:g}mm")
        # Sheet5 实肋板人孔端部抗剪面积必须动态=70.0cm²（不是84）
        A_floor_act = g["h_db_m"] * 1000.0 * g["t_bottom_mm"] / 100.0
        exp_shear_txt = f"{A_floor_act:.1f}cm²"
        found_shear = False
        for rowx in ws5b.iter_rows():
            vals = [str(c.value) for c in rowx if c.value is not None]
            if any("实肋板人孔" in v for v in vals):
                if any(exp_shear_txt in v for v in vals):
                    found_shear = True
        # 假设清单动态参数核对
        st_led = {a["key"]: a["text"] for a in struct.get("assumptions_ledger", [])}
        d2_led = {a["key"]: a["text"] for a in d2.get("assumptions_ledger", [])}
        sum_t_exp = 2.0 * g["t_side_mm"] + 2.0 * g["t_inner_mid_mm"]
        ass_errs = []
        if f"取{g['t_sheer_mm']:g}mm" not in st_led.get("plate_rounding", ""):
            ass_errs.append("plate_rounding sheer")
        if f"zT={g['zz_t']:.4f}m" not in d2_led.get("VD_rule", ""):
            ass_errs.append("VD_rule zT")
        if f"之和{sum_t_exp:g}mm" not in d2_led.get("shear_S", ""):
            ass_errs.append("shear_S sum_t")
        be = d2_led.get("buckling_envelope", "")
        if "0.08t" not in be or "§2.2.5.11" not in be:
            ass_errs.append("buckling_envelope 0.08t/§2.2.5.11")
        ok29 = (len(stale_hits) == 0 and len(thick_errs) == 0 and len(sheet4_name_errs) == 0
                and found_shear and len(ass_errs) == 0)
        chk("R2.29_no_stale_text", "R2.29 过时硬编码文案清零：剖面明细板厚文字=geo、Excel Sheet4/5动态同步、报告正文无旧串数、假设动态值一致",
            ok29,
            f"stale={stale_hits[:5]}, thick_errs={thick_errs[:5]}, sheet4_name={sheet4_name_errs[:3]}, shear_text_found={found_shear}({exp_shear_txt}), ass_errs={ass_errs}",
            {"stale_hits": stale_hits[:10], "thick_errs": thick_errs[:10],
             "sheet4_name_errs": sheet4_name_errs[:10], "found_shear_text": found_shear,
             "expected_shear_text": exp_shear_txt, "ass_errs": ass_errs})


    except Exception as exc:
        chk("R2.99_gate_exception", "门禁执行无异常", False, f"{exc}\n{traceback.format_exc()[-1500:]}")

    overall = all(c["pass"] for c in CHECKS) and len(CHECKS) > 0
    failures = [c["id"] for c in CHECKS if not c["pass"]]
    report = {
        "meta": {
            "schema": "r2_report_v1",
            "gate": "R2_structure_gate",
            "milestone": "M2",
            "generated_by": "reviewers/r2_structure_gate.py",
            "rule_basis": "CCS《钢质内河船舶建造规范》（2026）第1篇第1/2/8章（引用6.6.5.1）",
            "scope": "独立复算+全构件100%+总纵剖面/应力/屈曲闭环+Excel+术语防串单",
        },
        "overall_pass": bool(overall),
        "summary": {"total_checks": len(CHECKS), "passed": sum(1 for c in CHECKS if c["pass"]),
                    "failed": len(failures), "failures": failures},
        "checks": CHECKS,
    }
    os.makedirs(os.path.dirname(REPORT), exist_ok=True)
    with open(REPORT, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"[R2 GATE] {'PASS' if overall else 'FAIL'}  checks={len(CHECKS)} passed={report['summary']['passed']} failed={len(failures)}")
    for c in CHECKS:
        print(("  PASS " if c["pass"] else "  FAIL ") + c["id"] + " — " + c["detail"][:240])
    print("report ->", os.path.relpath(REPORT, ROOT))
    sys.exit(0 if overall else 1)

if __name__ == "__main__":
    main()
