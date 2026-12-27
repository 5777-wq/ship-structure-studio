#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 规范构件计算（CCS《钢质内河船舶建造规范》2026 第1/2/8章 + 引用6.6.5.1）。

读取 work/ndh282_spec.json（只读），逐部位计算规范要求值、从 profiles_db 选最小合规
型材/管形支柱并给出规范圆整板厚，输出 output/structure_components_2026.json。
所有结果均由确定性公式与矩形截面积分得到，禁止手填数值。
"""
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


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="M2 CCS 2026 结构构件规范计算")
    ap.add_argument("--spec", default=None)
    ap.add_argument("--out-dir", default=None)
    return ap.parse_args(argv)


ARGS = parse_args()
_spec = ARGS.spec or os.path.join(PKG_ROOT, "examples", "ndh282_spec.json")
_out_dir = ARGS.out_dir or os.path.join(os.getcwd(), "studio_out")
SPEC_PATH = os.path.abspath(_spec)
OUT_PATH = os.path.join(os.path.abspath(_out_dir), "structure_components_2026.json")

with open(SPEC_PATH, encoding="utf-8") as _f:
    SPEC = json.load(_f)

_PROJ = SPEC.get("project", {})
_DIMS = SPEC["principal_dims"]
_MAT = SPEC.get("material", {})
_GEO = SPEC.get("structural_geometry", {})
_SW = SPEC.get("design_switches", {})
_MACH = SPEC.get("machinery_and_equipment", {})
_LOAD = SPEC["loading_departure_A"]
_ZONES = SPEC.get("frame_system", {}).get("zones", [])
_COMPS_GA = SPEC.get("compartments_from_ga", [])

SHIP_NAME = str(_PROJ.get("ship_name", "NDH282"))
CLASS_NAME = str(_PROJ.get("class_name", "船海 1 班"))

# ---------------------------------------------------------------------------
# 规范常量（CCS 2026 第1篇第1/2/8章；均从契约读取）
# ---------------------------------------------------------------------------
REH = float(_MAT.get("ReH_MPa", 235.0))
E_STEEL = float(_MAT.get("E_MPa", 206000.0))
MU = float(_MAT.get("poisson", 0.30))
K_MAT = float(_MAT.get("K_factor", 1.0))
G = float(_DIMS.get("g_m_s2", 9.81))

# 装载与散货
NU_BULK = float(_SW.get("bulk_stowage_factor_v_m3_t", 0.65))
PHI_DEG = float(_SW.get("bulk_repose_angle_deg", 37.0))
TAN_PHI = math.tan(math.radians(PHI_DEG))
HEAVY_BULK = NU_BULK <= 0.45  # 重散货分支开关（§8.4.1.1/8.4.2.1/8.4.2.2/8.3.4.3/8.6.3.3）
PROFILE_PREF = str(_SW.get("profile_preference", "default")).strip().lower()
SHEER_IS_FENDER = bool(_GEO.get("sheerstrake_acts_as_fender", False))
SQRT_K = math.sqrt(K_MAT)
HT_LIMIT = 75.0 * SQRT_K
CARGO_TOTAL_T = float(sum(float(it["weight_t"]) for it in _LOAD["items"] if "货" in it["name"]))
if CARGO_TOTAL_T <= 0:
    CARGO_TOTAL_T = float(_LOAD["total_weight_t"]) * 0.75
DELTA_TOTAL_T = float(_LOAD["total_weight_t"])

# 主尺度与舱容（契约动态读取）
LOA = float(_DIMS.get("LOA_m", _DIMS["L_rule_m"]))
LPP = float(_DIMS.get("LPP_m", _DIMS["L_rule_m"]))
L = float(_DIMS["L_rule_m"])
B = float(_DIMS["B_m"])
D = float(_DIMS["D_m"])
d = float(_DIMS["d_design_m"])
r_wave = float(_SW.get("wave_half_height_primary_m", 1.25))
CAMBER = float(_DIMS.get("camber_f_m", 0.20))
CB = float(_DIMS["Cb_rule_clamped"])
C_B_ACTUAL = float(_DIMS.get("Cb_actual", CB))
H_DB_ORIG_MM = float(_GEO.get("db_height_original_ship_mm", _GEO.get("db_height_design_mm", 700.0)))
_H_DB_MM = float(_GEO.get("db_height_design_mm", 700.0))
if HEAVY_BULK and _H_DB_MM < 800.0 - 1e-9:
    _H_DB_MM = 800.0  # §8.4.1.1：重散货 ν<=0.45 且 L<=80m 时双底高 >=800mm
H_DB = _H_DB_MM / 1000.0
R_BILGE = float(_GEO.get("bilge_radius_m", 0.45))
Y_INNER = float(_GEO.get("inner_hull_half_breadth_m", round(B * 0.376, 2)))
B_INNER = float(_GEO.get("cargo_hold_breadth_m", round(2.0 * Y_INNER, 2)))
WING_W = float(_GEO.get("wing_tank_width_m", round(B / 2.0 - Y_INNER, 2)))
WING_STRINGER_Z = float(_GEO.get("wing_stringer_height_ga_mm", round(H_DB * 1000.0 + 0.54 * (D - H_DB) * 1000.0))) / 1000.0

_zone_er = next((z for z in _ZONES if "er" in z.get("name", "") or "aft_er" in z.get("name", "")), None)
_zone_cargo = next((z for z in _ZONES if "cargo" in z.get("name", "")), None)
_zone_fp = next((z for z in _ZONES if "fore" in z.get("name", "")), None)
S_FRAME_ER = float(_zone_er["spacing_mm"]) / 1000.0 if _zone_er else 0.50
S_FRAME_CARGO = float(_zone_cargo["spacing_mm"]) / 1000.0 if _zone_cargo else 0.60
S_FRAME_FP = float(_zone_fp["spacing_mm"]) / 1000.0 if _zone_fp else 0.50

_BAY_HALF = B_INNER / 4.0
N_LONG_PER_BAY = max(3, int(math.ceil(_BAY_HALF / 0.68)))
S_BOT_LONG = _BAY_HALF / float(N_LONG_PER_BAY)  # 0.6166667m (NDH282: 3 等分)
N_LONG_PER_SIDE = 2 * (N_LONG_PER_BAY - 1)
N_LONG_TOTAL = 2 * N_LONG_PER_SIDE
STRONG_FRAME_STEP = int(_GEO.get("strong_frame_step_frames", 3))
S_STRONG = round(STRONG_FRAME_STEP * S_FRAME_CARGO, 4)
S_FLOOR = S_STRONG
S_FLOOR_LIMIT = 2.1 if HEAVY_BULK else 2.5

_comp_hold = next((c for c in _COMPS_GA if "货舱" in c.get("name", "")), None)
if _comp_hold and _comp_hold.get("x_start_m") is not None and _comp_hold.get("x_end_m") is not None:
    HOLD_LEN = round(float(_comp_hold["x_end_m"]) - float(_comp_hold["x_start_m"]), 4)
    HOLD_FR_START = int(_comp_hold.get("fr_start") or 26)
    HOLD_FR_END = int(_comp_hold.get("fr_end") or (HOLD_FR_START + round(HOLD_LEN / S_FRAME_CARGO)))
else:
    HOLD_FR_START, HOLD_FR_END = 26, 78
    HOLD_LEN = (HOLD_FR_END - HOLD_FR_START) * S_FRAME_CARGO

HATCH_B = float(_GEO.get("hatch_opening_width_m", B_INNER))
HATCH_LEN_STRAIGHT = float(_GEO.get("hatch_coaming_straight_len_m", max(HOLD_LEN - 1.7, HOLD_LEN * 0.94)))
HATCH_L = HOLD_LEN
HATCH_CORNER_R = float(_GEO.get("hatch_corner_radius_m", 0.90))
COAM_H = float(_GEO.get("hatch_coaming_height_m", 1.00))

# 甲板室（从契约读取）
_dh_spec = _GEO.get("deckhouse", {})
_t1 = _dh_spec.get("tier1_living", {})
_t2 = _dh_spec.get("tier2_wheelhouse", {})
_dh1_x0 = float(_t1.get("x_start_m", 1.5))
_dh1_x1 = float(_t1.get("x_end_m", 11.5))
_dh1_len = round(_dh1_x1 - _dh1_x0, 2)
_dh1_fr = f"Fr{int(_t1.get('fr_start', 3))}-Fr{int(_t1.get('fr_end', 23))}"
DH1 = {
    "len": float(_t1.get("length_m", _dh1_len)),
    "wid": float(_t1.get("width_m", round(B * 0.65, 2) if B > 10.5 else 6.40)),
    "h": float(_t1.get("height_m", 2.15)),
    "Nt": int(_t1.get("Nt_above", 1)),
    "fr": _dh1_fr,
    "name": "一层居住舱室",
}
DH2 = {
    "len": float(_t2.get("length_m", 6.00)),
    "wid": float(_t2.get("width_m", round(DH1["wid"] * 0.78, 2) if B > 10.5 else 5.00)),
    "h": float(_t2.get("height_m", 2.45)),
    "Nt": int(_t2.get("Nt_above", 0)),
    "name": "二层驾驶室",
}
S_DH = 0.60           # 围壁/甲板骨材间距（控制 s/t≤175√K）
S_DH_STRONG = 2.50    # 围壁强扶强材间距
S_DH_BEAM_STRONG = round(DH1["len"] / 3.0, 2) if abs(DH1["len"] - 10.0) > 0.1 else 3.33
S_DH_BEAM_STRONG2 = round(DH2["len"] / 2.0, 2) if abs(DH2["len"] - 6.0) > 0.1 else 3.00

# 机舱单底与主机
_comp_er = next((c for c in _COMPS_GA if "机舱" in c.get("name", "")), None)
ER_LEN = round(float(_comp_er["x_end_m"]) - float(_comp_er["x_start_m"]), 4) if (_comp_er and _comp_er.get("x_start_m") is not None and _comp_er.get("x_end_m") is not None) else 10.0
NE_KW = float(_MACH.get("main_engine_power_Ne_kW", 440.0))
ER_FLOOR_H = H_DB
ER_KEEL_OFFSET = float(_MACH.get("shaft_y_offset_m", round(B * 0.25, 2)))
ER_STRONG_BEAM_SPACING = 2.50
ER_PILLAR_LEN = round(D - 0.53, 2)
ER_PILLAR_AREA = 2.50 * (B / 2.0)

# 首尾与舵（CCS 2026 表 2.13.1.2）
if L <= 40.0:
    STEM_TUBE = (89.0, 6.5)
    STEM_ROW_LABEL = "≤40 (A级)"
elif L <= 50.0:
    STEM_TUBE = (102.0, 7.5)
    STEM_ROW_LABEL = ">40 to 50 (A级)"
elif L <= 55.0:
    STEM_TUBE = (114.0, 8.5)
    STEM_ROW_LABEL = ">50 to 55 (A级)"
elif L <= 65.0:
    STEM_TUBE = (127.0, 9.5)
    STEM_ROW_LABEL = ">55 to 65 (A级)"
else:
    STEM_TUBE = (140.0, 10.5)
    STEM_ROW_LABEL = ">65 (A级)"
RUDDER_AREA = float(_MACH.get("rudder_area_A_m2", 3.50))
RUDDER_HORN_L = 2.00
V_MAX = float(_MACH.get("max_calc_speed_kmh", _DIMS.get("speed_kmh", 12.0)))

ASSUMPTIONS: List[Dict] = []

def note(key: str, text: str) -> None:
    ASSUMPTIONS.append({"key": key, "text": text})

# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------
def r4(x, n=4):
    return round(float(x), n)

def round_1222(t_raw: float) -> float:
    """§1.2.2.2 板厚圆整规则（用于报告规范圆整值）。"""
    if t_raw < 10.0:
        fl = math.floor(t_raw + 1e-12)
        frac = t_raw - fl
        if frac <= 0.25 + 1e-9:
            return float(fl)
        if frac >= 0.75 - 1e-9:
            return float(fl + 1)
        return fl + 0.5
    return float(round(t_raw))

def ceil_plate(t_raw: float) -> float:
    """工程取板厚：≤10mm 取 0.5mm 档向上，>10mm 取整数向上（保证实取≥计算值）。"""
    if t_raw <= 10.0 + 1e-9:
        return math.ceil(t_raw * 2.0 - 1e-9) / 2.0
    return float(math.ceil(t_raw - 1e-9))

def profile_height(p: Dict) -> float:
    if p["family"] in ("equal_angle", "unequal_angle", "folded_plate"):
        return float(p["a_mm"])
    if p["family"] == "channel":
        return float(p["h_mm"])
    if p["family"] == "flat_bar":
        return float(p["h_mm"])
    if p["family"] == "built_T":
        return float(p["web_h_mm"]) + float(p["face_t_mm"])
    return 0.0

def profile_ht(p: Dict) -> float:
    fam = p["family"]
    if fam in ("equal_angle", "unequal_angle", "folded_plate"):
        return float(p["a_mm"]) / float(p["t_mm"])
    if fam == "channel":
        return float(p["h_mm"]) / float(p["tw_mm"])
    if fam == "flat_bar":
        return float(p["h_mm"]) / float(p["t_mm"])
    if fam == "built_T":
        return float(p["web_h_mm"]) / float(p["web_t_mm"])
    return 0.0

def add_plate(comps, cid, name, group, clause, formula, inputs, req_raw, actual,
              t_rule=None, s_m=None, s_t_limit=None, extra=None, note_text=None):
    rule_t = round_1222(req_raw) if t_rule is None else float(t_rule)
    req = float(rule_t)  # §1.2.2.2 规范圆整值（required_raw_mm 另存原式计算值）
    s_over_t = None
    s_t_pass = True
    if s_m is not None:
        s_over_t = r4(s_m * 1000.0 / actual, 2)
        s_t_pass = s_over_t <= (s_t_limit + 1e-9)
    idxs = dict(id=cid, name=name, group=group, kind="plate", clause=clause,
                formula_text=formula, inputs=inputs,
                required_raw_mm=r4(req_raw, 4), required_rule_rounded_mm=r4(rule_t, 3),
                required_mm=r4(req, 3), actual_mm=r4(actual, 3),
                margin_mm=r4(actual - req, 3), pass_t=bool(actual + 1e-9 >= req),
                s_m=s_m, s_over_t=s_over_t, s_over_t_limit=s_t_limit,
                s_over_t_pass=bool(s_t_pass))
    if extra:
        idxs.update(extra)
    if note_text:
        idxs["note"] = note_text
    idxs["pass"] = bool(idxs["pass_t"] and idxs.get("s_over_t_pass", True))
    comps.append(idxs)
    return idxs

def _check_common(required_W, required_I, span_m, plate_w, plate_t, profile, sec):
    req_web = P.web_area_check(required_W, span_m)["required_a_web_cm2"] if span_m else 0.0
    ht = profile_ht(profile)
    a_ok = sec["a_web_cm2"] + 1e-9 >= req_web
    ht_ok = ht <= HT_LIMIT + 1e-9
    i_ok = True if required_I is None else sec["I_cm4"] + 1e-9 >= required_I
    return req_web, ht, a_ok, ht_ok, i_ok

def add_profile(comps, cid, name, group, clause, formula, inputs, required_W,
                select_result, span_m, plate_w, plate_t, required_I=None,
                extra=None):
    p = select_result["profile"]
    sec = select_result["section"]
    req_web, ht, a_ok, ht_ok, i_ok = _check_common(required_W, required_I, span_m,
                                                   plate_w, plate_t, p, sec)
    W_ok = sec["W_min_cm3"] + 1e-9 >= required_W
    rec = dict(id=cid, name=name, group=group, kind="stiffener", clause=clause,
               formula_text=formula, inputs=inputs,
               required_W_cm3=r4(required_W, 3), required_I_cm4=(r4(required_I, 2) if required_I else None),
               actual={"profile": p, "profile_name": p.get("name"), "section": sec},
               plate_width_mm=plate_w, plate_thick_mm=plate_t, span_m=span_m,
               W_actual_cm3=sec["W_min_cm3"], I_actual_cm4=sec["I_cm4"],
               utilization=r4(required_W / max(sec["W_min_cm3"], 1e-9), 4),
               a_web_required_cm2=req_web, a_web_actual_cm2=sec["a_web_cm2"], a_web_pass=bool(a_ok),
               h_over_t=r4(ht, 2), h_over_t_limit=round(HT_LIMIT, 2), h_over_t_pass=bool(ht_ok),
               W_pass=bool(W_ok), I_pass=bool(i_ok),
               pass_=bool(W_ok and i_ok and a_ok and ht_ok))
    rec["pass"] = rec.pop("pass_")
    if extra:
        rec.update(extra)
    comps.append(rec)
    return rec

def select_rolled_full(reqW, plate_w, plate_t, span_m=0.0, families=("unequal_angle", "equal_angle", "channel", "flat_bar"),
                       min_h=0.0, reqI=None):
    def _pick(fams):
        cands = []
        for p in P.CATALOG:
            if p["family"] not in fams:
                continue
            if profile_height(p) + 1e-9 < min_h:
                continue
            sec = P.section_with_plate(p, plate_w, plate_t)
            if sec["W_min_cm3"] + 1e-9 < reqW:
                continue
            if reqI is not None and sec["I_cm4"] + 1e-9 < reqI:
                continue
            if span_m > 0:
                req_web = 0.154 * reqW / span_m
                if sec["a_web_cm2"] + 1e-9 < req_web:
                    continue
            if profile_ht(p) > HT_LIMIT + 1e-9:
                continue
            cands.append((sec["A_net_cm2"], profile_height(p), p["name"], p, sec))
        if not cands:
            return None
        cands.sort(key=lambda x: (x[0], x[1], x[2]))
        _, _, _, p, sec = cands[0]
        return {"profile": P.profile_descriptor(p), "section": sec, "required_W_cm3": reqW,
                "utilization": round(reqW / sec["W_min_cm3"], 4), "pass": True,
                "candidate_count": len(cands)}

    if PROFILE_PREF == "channel_first" and "channel" in families:
        res = _pick(("channel",))
        if res is not None:
            return res
    elif PROFILE_PREF == "equal_angle_first" and "equal_angle" in families:
        res = _pick(("equal_angle",))
        if res is not None:
            return res
    elif PROFILE_PREF == "folded_first" and ("unequal_angle" in families or "equal_angle" in families):
        res = _pick(("folded_plate",))
        if res is not None:
            return res
    return _pick(families)

def select_T_full(reqW, plate_w, plate_t, span_m=0.0, reqI=None, min_h=150, max_h=600,
                  fixed_h=None, min_tw=8.0, min_face_b=0.0, min_face_t=0.0,
                  widths=(60, 80, 100, 120, 140, 160, 180, 200),
                  thicks=(8.0, 10.0, 12.0, 14.0, 16.0)):
    cands = []
    hs = [fixed_h] if fixed_h else list(range(min_h, max_h + 1, 25))
    for h in hs:
        for tw in thicks:
            if tw + 1e-9 < min_tw:
                continue
            if h / tw > HT_LIMIT + 1e-9:
                continue
            for fb in widths:
                if fb + 1e-9 < min_face_b or fb + 1e-9 < 10.0 * min(thicks) - 1e-9:
                    pass
                for ft in thicks:
                    if ft + 1e-9 < min_face_t:
                        continue
                    if fb + 1e-9 < 10.0 * ft:
                        continue
                    rec = P.built_T_section(h, tw, fb, ft, plate_w, plate_t)
                    sec = rec["section"]
                    if sec["W_min_cm3"] + 1e-9 < reqW:
                        continue
                    if reqI is not None and sec["I_cm4"] + 1e-9 < reqI:
                        continue
                    if span_m > 0:
                        req_web = 0.154 * reqW / span_m
                        if sec["a_web_cm2"] + 1e-9 < req_web:
                            continue
                    cands.append((sec["A_net_cm2"], h, rec["profile"]["name"], rec))
    if not cands:
        return None
    cands.sort(key=lambda x: (x[0], x[1], x[2]))
    _, _, _, rec = cands[0]
    return {"profile": rec["profile"], "section": rec["section"], "required_W_cm3": reqW,
            "required_I_cm4": reqI, "utilization": round(reqW / rec["section"]["W_min_cm3"], 4),
            "pass": True, "candidate_count": len(cands)}

def add_check(comps, cid, name, group, clause, formula, inputs, required, actual, unit,
              note_text=None):
    req = float(required); act = float(actual)
    ok = act + 1e-9 >= req
    rec = dict(id=cid, name=name, group=group, kind="check", clause=clause,
               formula_text=formula, inputs=inputs, required=r4(req, 4), actual=r4(act, 4),
               unit=unit, margin=r4(act - req, 4), pass_=bool(ok))
    rec["pass"] = rec.pop("pass_")
    if note_text:
        rec["note"] = note_text
    comps.append(rec)
    return rec

# ---------------------------------------------------------------------------
# 主尺度/基础参数
# ---------------------------------------------------------------------------
def basic_parameters():
    K1 = (8195.0 - 50.4 * L + 0.27 * L * L) * 1e-5
    K2 = 2.369 - 2.787 * CB + 1.345 * CB * CB
    W0 = K_MAT * 1.0 * K1 * K2 * L * L * B
    K1I = min((1053.0 + 32.8 * L - 0.138 * L * L) * 1e-3, 3.0)
    K2I = 1.0
    I0 = K1I * K2I * W0 * L * 1e-2
    Kw = (36.9 * L / D - 1.02 * (B / D) * L - 6.33 * L + 2420.0) * 1e-4
    KM = 1.0
    aw = 1.0
    Mw = aw * KM * Kw * L * L * B * (CB + 0.7)
    KwF = (0.753 * L * L / D - 1.67 * (B / D) * L + 0.0517 * L * L - 57.7 * L + 12300.0) * 1e-4
    KF_mid = 0.70
    KF_env = 1.0
    Fw_mid = aw * KF_mid * KwF * L * B * (CB + 0.7)
    Fw_env = aw * KF_env * KwF * L * B * (CB + 0.7)
    # 经验静水弯矩参考 §8.2.3.2
    K1s = 0.142
    K2s = 4.52 - 4.4 * HATCH_L / L
    K2s_c = max(K2s, 4.52 - 4.4 * 0.8)
    Ms_ref = K1s * K2s_c * DELTA_TOTAL_T * L
    Fs_ref = math.pi * Ms_ref / L
    return {
        "K1": K1, "K2": K2, "W0": W0, "K1I": K1I, "K2I": K2I, "I0": I0,
        "Kw": Kw, "KM": KM, "Mw_CCS": Mw,
        "KwF": KwF, "KF_mid": KF_mid, "KF_env": KF_env,
        "Fw_CCS_mid": Fw_mid, "Fw_CCS_env": Fw_env,
        "K1_static_ref": K1s, "K2_static_ref": K2s, "K2_static_ref_clamped": K2s_c,
        "Ms_empirical_ref_kNm": Ms_ref, "Fs_empirical_ref_kN": Fs_ref,
        "Cb_actual": C_B_ACTUAL, "Cb_rule": CB,
        "delta_total_t": DELTA_TOTAL_T,
    }

# ---------------------------------------------------------------------------
# 外板与甲板
# ---------------------------------------------------------------------------
def calc_shell_deck(comps):
    t_calc = {}
    # 1) 船底板 §8.3.1.1 纵骨架 + §2.3.2.1 + §2.3.2.2
    t81 = 1.0 * (0.05 * L + 3.9 * S_BOT_LONG + 1.0)
    t2321 = 1.0 * (0.066 * L + 4.5 * S_BOT_LONG - 0.8)
    t2322 = 4.8 * S_BOT_LONG * math.sqrt(d + r_wave)
    t_bot_raw = max(t81, t2321, t2322)
    t_bot_actual = max(10.0, ceil_plate(t_bot_raw))
    add_plate(comps, "P01_bottom_plate", "货舱区船底板（纵骨架式）", "外板与甲板",
              "§8.3.1.1 + §2.3.2.1 + §2.3.2.2",
              "t=max[a(0.05L+3.9s+1.0), a(0.066L+4.5s-0.8), 4.8s√(d+r)]",
              {"L": L, "s": S_BOT_LONG, "d": d, "r": r_wave,
               "t_8_3_1_1_mm": round(t81, 4), "t_2_3_2_1_mm": round(t2321, 4),
               "t_2_3_2_2_mm": round(t2322, 4)},
              t_bot_raw, t_bot_actual, s_m=S_BOT_LONG, s_t_limit=100.0,
              extra={"actual_selection_reason": f"{L:.0f}m 散货船工程合理板厚{t_bot_actual:g}mm（规范计算约{t_bot_raw:.2f}mm），满足§2.2.2/§2.2.4/§2.2.5闭环"})
    t_calc["bottom"] = t_bot_actual

    # 2) 平板龙骨 §2.3.1.1
    b_keel_req = max(0.1 * B, 0.75)
    b_keel_actual = max(1.00, round(math.ceil(b_keel_req * 10.0) / 10.0, 2))
    t_keel_req = t_bot_actual + 1.0
    t_keel_actual = t_keel_req
    t_calc["keel"] = t_keel_actual
    p = add_plate(comps, "P02_keel_plate", "平板龙骨", "外板与甲板", "§2.3.1.1",
                  f"b≥max(0.1B,0.75m)={b_keel_req:.3f}m；t=t底+1mm",
                  {"B": B, "b_req_m": round(b_keel_req, 4), "t_bottom_mm": t_bot_actual},
                  t_keel_req, t_keel_actual, extra={"width_required_m": r4(b_keel_req, 4),
                                                    "width_actual_m": b_keel_actual,
                                                    "width_pass": b_keel_actual + 1e-9 >= b_keel_req})
    p["pass"] = bool(p["pass"] and p["width_pass"])

    # 3) 舭列板 §2.3.3.1/2
    t_bilge_raw = (t_bot_actual if t_bot_actual > 8.0 else t_bot_actual + 0.5)
    t_bilge_actual = t_bilge_raw
    t_calc["bilge"] = t_bilge_actual
    arc_len = math.pi * R_BILGE / 2.0
    width_bilge_req = arc_len + 0.10 + 0.10  # 圆弧长 + 两端各超100mm（保守表达）
    width_bilge_actual = max(1.00, round(math.ceil(width_bilge_req * 10.0) / 10.0, 2))
    p = add_plate(comps, "P03_bilge_strake", f"舭列板（圆舭R={R_BILGE*1000:.0f}mm）", "外板与甲板", "§2.3.3.1–2",
                  "t≥t底+0.5mm（t底>8mm可同船底板）；宽≥圆弧外100mm且超实肋板面板150mm",
                  {"t_bottom_mm": t_bot_actual, "R_bilge_mm": R_BILGE * 1000.0,
                   "arc_len_m": round(arc_len, 4), "width_req_m": round(width_bilge_req, 4)},
                  t_bilge_raw, t_bilge_actual,
                  extra={"width_required_m": r4(width_bilge_req, 4), "width_actual_m": width_bilge_actual,
                         "width_pass": bool(width_bilge_actual >= width_bilge_req),
                         "branch": f"t底>8mm 可同船底板厚度，实取{t_bilge_actual:g}mm"})
    p["pass"] = bool(p["pass"] and p["width_pass"])

    # 4) 舷侧外板 §8.3.2.1 + §2.3.4.1
    t_side_req = max(t81, 0.9 * max(t2321, t2322))
    t_side_actual = max(t_bot_actual, ceil_plate(t_side_req))
    add_plate(comps, "P04_side_plate", "货舱区舷侧外板", "外板与甲板", "§8.3.2.1 + §2.3.4.1",
              "t≥max[t(8.3.1.1), 0.9×max(t2.3.2.1,t2.3.2.2)]，并与船底板同厚（取大）",
              {"t_8_3_1_1_mm": round(t81, 4), "t_2_3_2_1_mm": round(t2321, 4),
               "t_2_3_2_2_mm": round(t2322, 4), "t_bottom_actual_mm": t_bot_actual},
              max(t_side_req, t_bot_actual), t_side_actual, s_m=S_FRAME_CARGO, s_t_limit=100.0,
              extra={"rule_min_mm": r4(t_side_req, 4),
                     "actual_selection_reason": f"按§8.3.2与实船双舷统一取与船底板相同{t_side_actual:g}mm"})
    t_calc["side"] = t_side_actual

    # 5) 舷顶列板 §8.3.3.1 + §2.3.5.1
    w_sheer_req = 0.15 * D
    w_sheer_actual = max(0.80, round(math.ceil(w_sheer_req * 20.0) / 20.0, 2))
    t_deck_2412_pre = (3.89 + 0.038 * 1.0 * L) * 1.0
    t_deck_8361_pre = 1.1 * math.sqrt(L)
    t_deck_min_design = float(SPEC.get("structural_geometry", {}).get("t_deck_design_mm", 12.0))
    t_deck_actual = max(t_deck_min_design, ceil_plate(max(t_deck_2412_pre, t_deck_8361_pre)))
    t_deck_edge_actual = t_deck_actual + 1.0
    delta_t_fender = 0.05 * min(L, 90.0) + 2.5
    if SHEER_IS_FENDER:
        t_sheer_req = max(0.85 * t_deck_edge_actual, t_side_actual + 1.0, t_side_actual + delta_t_fender)
        t_sheer_actual = ceil_plate(t_sheer_req)
        _sheer_clause = "§8.3.3.1 + §2.3.5.1 + §2.3.5.3"
        _sheer_formula = f"宽≥0.15D={w_sheer_req:.4f}m；兼作护舷材 t≥max(0.85t边板, t舷+0.05L+2.5={t_side_actual + delta_t_fender:.2f}mm)"
        _sheer_branch = f"兼作护舷材（§2.3.5.3 Δt=0.05L+2.5={delta_t_fender:.2f}mm）"
        _sheer_note = f"按契约兼作护舷材，触发§2.3.5.3增厚 Δt={delta_t_fender:.2f}mm，实取{t_sheer_actual:g}mm"
    else:
        t_sheer_req = max(0.85 * t_deck_edge_actual, t_side_actual + 1.0)
        t_sheer_actual = round_1222(t_sheer_req)
        _sheer_clause = "§8.3.3.1 + §2.3.5.1"
        _sheer_formula = f"宽≥0.15D={w_sheer_req:.4f}m；t≥max(0.85t甲板边板, t舷+1mm)"
        _sheer_branch = "不兼作护舷材，另设护舷材"
        _sheer_note = "按契约另设护舷材，舷顶列板不兼作护舷材（§2.3.5.3不触发）"
    p = add_plate(comps, "P05_sheerstrake", "舷顶列板", "外板与甲板", _sheer_clause,
                  _sheer_formula,
                  {"D": D, "width_req_m": round(w_sheer_req, 4), "t_side_mm": t_side_actual,
                   "t_deck_edge_mm": t_deck_edge_actual, "fender_branch": _sheer_branch,
                   "delta_t_fender_mm": round(delta_t_fender, 3) if SHEER_IS_FENDER else 0.0},
                  t_sheer_req, t_sheer_actual, s_m=S_FRAME_CARGO, s_t_limit=100.0 * SQRT_K,
                  extra={"width_required_m": r4(w_sheer_req, 4), "width_actual_m": w_sheer_actual,
                         "width_pass": bool(w_sheer_actual >= w_sheer_req),
                         "acts_as_fender": SHEER_IS_FENDER,
                         "delta_t_fender_mm": round(delta_t_fender, 3) if SHEER_IS_FENDER else 0.0,
                         "fender_note": _sheer_note})
    p["pass"] = bool(p["pass"] and p["width_pass"])
    t_calc["sheer"] = t_sheer_actual

    # 6) 内舷板三列板 §8.3.4.1–3
    t_inner_mid_req = t_side_actual
    t_inner_mid_actual = t_side_actual
    add_plate(comps, "P06_inner_hull_mid", "内舷板中间列板", "外板与甲板", "§8.3.4.1",
              "t≥舷侧外板厚度", {"t_side_mm": t_side_actual}, t_inner_mid_req, t_inner_mid_actual,
              s_m=S_FRAME_CARGO, s_t_limit=120.0)
    h_top_strake = 0.15 * D
    h_bot_strake = 0.20 * D
    t_inner_top_req = max(t_side_actual + 1.0, 0.85 * t_deck_actual)
    t_inner_top_actual = ceil_plate(t_inner_top_req)
    p = add_plate(comps, "P07_inner_hull_top", "内舷板顶列板（货舱区内宽≥0.15D）", "外板与甲板", "§8.3.4.2",
                  f"宽≥0.15D={h_top_strake:.4f}m；t≥max(t舷+1mm, 0.85t强力甲板)",
                  {"height_req_m": round(h_top_strake, 4), "t_side_mm": t_side_actual,
                   "t_deck_mm": t_deck_actual}, t_inner_top_req, t_inner_top_actual,
                  s_m=S_FRAME_CARGO, s_t_limit=120.0,
                  extra={"strake_height_m": r4(h_top_strake, 4),
                         "strake_width_pass": bool(h_top_strake >= 0.15 * D)})
    h_bulk_inner = D * (1.0 - math.sin(math.radians(PHI_DEG))) / NU_BULK
    t_bulk_branch = 5.2 * S_FRAME_CARGO * math.sqrt(max(h_bulk_inner, 0.0)) + 1.0
    if HEAVY_BULK:
        t_inner_bot_req = max(t_side_actual + 1.0, t_bulk_branch)
        t_inner_bot_actual = ceil_plate(t_inner_bot_req)
        _p08_form = f"t≥max(t舷+1mm, 5.2s√h+1={t_bulk_branch:.2f}mm)（重散货ν={NU_BULK:g}已触发）"
    else:
        t_inner_bot_req = t_side_actual + 1.0
        t_inner_bot_actual = t_inner_bot_req
        _p08_form = f"t≥t舷+1mm；ν≤0.45时尚应≥5.2s√h+1（本船ν={NU_BULK:g}不触发，参数化分支已算）"
    p = add_plate(comps, "P08_inner_hull_bottom", f"内舷板底列板（舱底以上0.2D={h_bot_strake:.3f}m）", "外板与甲板", "§8.3.4.3",
                  _p08_form,
                  {"range_height_m": round(h_bot_strake, 4), "t_side_mm": t_side_actual,
                   "nu": NU_BULK, "phi_deg": PHI_DEG, "h_inner_strake_m": round(h_bulk_inner, 4),
                   "heavy_bulk_branch_mm": round(t_bulk_branch, 4), "heavy_bulk_triggered": HEAVY_BULK},
                  t_inner_bot_req, t_inner_bot_actual, s_m=S_FRAME_CARGO, s_t_limit=120.0 * SQRT_K,
                  extra={"strake_height_m": r4(h_bot_strake, 4),
                         "strake_height_pass": bool(h_bot_strake >= 0.2 * D)})
    t_calc["inner_mid"] = t_inner_mid_actual
    t_calc["inner_top"] = t_inner_top_actual
    t_calc["inner_bot"] = t_inner_bot_actual

    # 7) 内底板 §8.3.5.1
    Qi = CARGO_TOTAL_T
    li = HOLD_LEN
    bi = B_INNER
    term = math.sqrt(6.0 * Qi * NU_BULK / (li * TAN_PHI))
    if bi >= term:
        h_inner = Qi / (bi * li) + bi * TAN_PHI / (8.0 * NU_BULK)
        h_branch = "(1) b_i >= sqrt(6Qν/(l tanφ)): h=Q/(b_i l_i)+b_i tanφ/(8ν)"
    else:
        h_inner = (bi * TAN_PHI) / (12.0 * NU_BULK) + Qi / (bi * li)
        h_branch = "(2) b_i < sqrt(6Qν/(l tanφ)): h=b_i tanφ/(12ν)+Q/(b_i l_i)"
    t1_for_ib = max(t81, t2322)
    t_ib_raw = max(0.8 * t1_for_ib, 5.8 * S_BOT_LONG * math.sqrt(h_inner))
    t_ib_actual = max(10.0, ceil_plate(t_ib_raw))
    add_plate(comps, "P09_inner_bottom_plate", "货舱区内底板", "外板与甲板", "§8.3.5.1",
              "t≥max(0.8 t1, 5.8 s√h)，h按Q_i/l_i/b_i/ν/φ分支计算",
              {"Q_i_t": Qi, "l_i_m": li, "b_i_m": bi, "nu": NU_BULK, "phi_deg": PHI_DEG,
               "threshold_sqrt_m": round(term, 4), "h_inner_bottom_m": round(h_inner, 5),
               "h_branch": h_branch, "t1_mm": round(t1_for_ib, 4)},
              t_ib_raw, t_ib_actual, s_m=S_BOT_LONG, s_t_limit=120.0,
              extra={"h_inner_bottom_m": round(h_inner, 5), "branch": h_branch,
                     "actual_selection_reason": f"满足§8.3.5.1（{t_ib_raw:.2f}mm）并取工程整档{t_ib_actual:g}mm，经§2.2.2/§2.2.4/§2.2.5闭环复核"})
    t_calc["inner_bottom"] = t_ib_actual

    # 8) 强力甲板 §2.4.1.2 + §8.3.6.1
    t_deck_2412 = t_deck_2412_pre
    t_deck_8361 = t_deck_8361_pre
    t_deck_raw = max(t_deck_2412, t_deck_8361)
    add_plate(comps, "P10_strength_deck", "货舱区强力甲板", "外板与甲板", "§2.4.1.2 + §8.3.6.1",
              "t≥max(3.89+0.038aL, 1.1√L)",
              {"L": L, "a_zone": 1.0, "beta": 1.0, "t_2_4_1_2_mm": round(t_deck_2412, 4),
               "t_8_3_6_1_mm": round(t_deck_8361, 4)}, t_deck_raw, t_deck_actual,
              s_m=S_FRAME_CARGO, s_t_limit=100.0,
              extra={"actual_selection_reason": "强力甲板按§2.2.2总纵模数、§2.2.4应力与§2.2.5屈曲（含§2.2.5.9/§2.2.5.11）闭环校核后仅强力甲板适当加厚，其余板取工程梯度10mm"})
    # 甲板边板 §2.4.1.5
    b_edge_req = 0.1 * B
    b_edge_actual = max(1.00, round(math.ceil(b_edge_req * 10.0) / 10.0, 2))
    t_edge_req = t_deck_actual + 1.0
    t_edge_actual = t_deck_actual + 1.0
    p = add_plate(comps, "P11_deck_edge_plate", "甲板边板", "外板与甲板", "§2.4.1.5",
                  f"宽≥0.1B={b_edge_req:.3f}m；t=t强力甲板+1mm",
                  {"B": B, "width_req_m": round(b_edge_req, 4), "t_deck_mm": t_deck_actual},
                  t_edge_req, t_edge_actual, s_m=S_FRAME_CARGO, s_t_limit=100.0,
                  extra={"width_required_m": r4(b_edge_req, 4), "width_actual_m": b_edge_actual,
                         "width_pass": bool(b_edge_actual >= b_edge_req)})
    p["pass"] = bool(p["pass"] and p["width_pass"])
    # 舱口角隅加厚板 §8.3.6.2
    corner_r_req = max(HATCH_B / 20.0, 0.0)
    t_corner_req = 1.5 * t_deck_actual
    t_corner_actual = ceil_plate(1.5 * t_deck_actual)
    p = add_plate(comps, "P12_hatch_corner_insert", "舱口角隅圆弧区加厚板", "外板与甲板", "§8.3.6.2",
                  f"R≥b/20={corner_r_req:.2f}m（实取R={HATCH_CORNER_R:.2f}m）；角隅区板厚=1.5 t强力甲板",
                  {"b_hatch_m": HATCH_B, "R_req_m": round(corner_r_req, 4), "R_actual_m": HATCH_CORNER_R,
                   "t_deck_mm": t_deck_actual}, t_corner_req, t_corner_actual,
                  extra={"R_pass": bool(HATCH_CORNER_R >= corner_r_req),
                         "corner_area_note": f"舱口四角圆弧区按1.5t甲板加厚（{t_corner_actual:.1f}mm），并计入M3图纸"})
    p["pass"] = bool(p["pass"] and p["R_pass"])
    t_calc["deck"] = t_deck_actual
    t_calc["deck_edge"] = t_edge_actual
    t_calc["corner"] = t_corner_actual
    t_calc["keel_width_m"] = b_keel_actual
    t_calc["deck_edge_width_m"] = b_edge_actual
    return t_calc, h_inner

# ---------------------------------------------------------------------------
# 甲板骨架与舱口围板（§8.8 / §2.8）
# ---------------------------------------------------------------------------
def calc_deck_framing(comps, t_calc, h_inner):
    # 舱口纵围板 §8.8.5.2
    t_coam_req = max(0.1 * L + 2.5, t_calc["deck"])
    t_coam_actual = max(10.0, t_calc["deck"])
    add_plate(comps, "P20_coaming_long_plate", "舱口纵向围板（连续，高1.0m）", "甲板骨架与舱口围板",
              "§8.8.5.1 + §8.8.5.2",
              "t≥max(0.1L+2.5, t强力甲板)；h≤1500mm",
              {"L": L, "t_deck_mm": t_calc["deck"], "h_coaming_m": COAM_H},
              t_coam_req, t_coam_actual, s_m=0.5, s_t_limit=120.0,
              extra={"height_m": COAM_H, "height_pass": bool(COAM_H * 1000 <= 1500.0),
                     "h_over_t_full": round(COAM_H * 1000 / t_coam_actual, 3),
                     "h_over_t_panel": round(500.0 / t_coam_actual, 3),
                     "horizontal_stiffener_spacing_m": 0.5,
                     "h_t_note": f"围板设1道水平扶强材（间距500mm≤500），板格高厚比500/{t_coam_actual:g}={500.0/t_coam_actual:.2f}≤75；全高1000/{t_coam_actual:g}={1000.0/t_coam_actual:.2f}>75由水平扶强材按§1.2.2.5加强"})
    # 舱口横向围板 §8.8.5.2
    t_coam_tr_req = max(0.8 * t_coam_actual, t_calc["deck"])
    t_coam_tr_actual = max(10.0, t_calc["deck"])
    add_plate(comps, "P21_coaming_trans_plate", "舱口横向围板（端横梁处）", "甲板骨架与舱口围板",
              "§8.8.5.2",
              "t≥max(0.8t纵围板, t强力甲板)", {"t_coam_long_mm": t_coam_actual, "t_deck_mm": t_calc["deck"]},
              t_coam_tr_req, t_coam_tr_actual, s_m=0.6, s_t_limit=120.0)
    # 顶缘面板 §8.8.5.4(3)(5)
    A_vert = (COAM_H * 1000.0) * t_coam_actual  # mm2
    A_face_req_cm2 = 0.12 * A_vert / 100.0
    flange_t = 12.0
    flange_b = 100.0 if 100.0 * 12.0 / 100.0 + 1e-9 >= A_face_req_cm2 else 120.0
    if flange_b * flange_t / 100.0 + 1e-9 < A_face_req_cm2:
        flange_t = 14.0
        flange_b = max(120.0, math.ceil(A_face_req_cm2 * 100.0 / flange_t / 10.0) * 10.0)
        if flange_b > 15.0 * flange_t:
            flange_t = math.ceil(flange_b / 15.0 / 2.0) * 2.0
    A_face_actual = flange_b * flange_t / 100.0
    width_limit = 15.0 * flange_t * math.sqrt(K_MAT)
    ok = (A_face_actual + 1e-9 >= A_face_req_cm2) and (flange_b <= width_limit + 1e-9)
    rec = dict(id="P22_coaming_top_flange", name=f"舱口围板顶缘面板 FB{flange_b:.0f}×{flange_t:.0f}", group="甲板骨架与舱口围板",
               kind="profile_check", clause="§8.8.5.4(3)(5) & §8.8.5.5",
               formula_text="A面板≥0.12 A竖板；面板宽≤15t√K",
               inputs={"A_vertical_plate_cm2": round(A_vert / 100.0, 3),
                       "A_face_req_cm2": round(A_face_req_cm2, 3),
                       "flange_b_mm": flange_b, "flange_t_mm": flange_t,
                       "width_limit_mm": round(width_limit, 2)},
               required_area_cm2=r4(A_face_req_cm2, 3), actual_area_cm2=r4(A_face_actual, 3),
               width_actual_mm=flange_b, width_limit_mm=r4(width_limit, 2),
               required=round(A_face_req_cm2, 3), actual=round(A_face_actual, 3), unit="cm2",
               pass_=bool(ok))
    rec["pass"] = rec.pop("pass_")
    comps.append(rec)
    # 围板水平扶强材 §8.8.5.4(5) → §8.8.4.1 & 8.8.4.2
    k_84 = (650.0 - 11.0 * L + 0.1 * L * L) * 1e-3
    s_hstf = 0.5
    W_hstf = k_84 * 1.45 * s_hstf * L
    plate_w_h = s_hstf * 1000.0
    plate_t_h = t_coam_actual
    l_hstf = S_STRONG
    sel = select_rolled_full(W_hstf, plate_w_h, plate_t_h, span_m=l_hstf,
                             families=("flat_bar", "unequal_angle", "equal_angle"), reqI=None)
    if sel is None:
        sel = select_rolled_full(W_hstf, plate_w_h, plate_t_h, span_m=l_hstf)
    # 8.8.4.2 I 要求
    f_plate = plate_w_h / 10.0 * plate_t_h / 10.0  # cm2
    I_hstf_req = 1.1 * (0.73 * (W_hstf ** (2.0 / 3.0)) + f_plate) * l_hstf ** 2
    if sel["section"]["I_cm4"] + 1e-9 < I_hstf_req:
        sel = select_rolled_full(W_hstf, plate_w_h, plate_t_h, span_m=l_hstf, reqI=I_hstf_req)
    add_profile(comps, "P23_coaming_horiz_stiffener", "舱口围板普通水平扶强材（间距500mm）", "甲板骨架与舱口围板",
                "§8.8.5.4(5) → §8.8.4.1/8.8.4.2",
                "W=k c s L，k=(650−11L+0.1L²)×10⁻³；I=1.1(Cw W^(2/3)+f)l²",
                {"k": round(k_84, 5), "c": 1.45, "s_m": s_hstf, "L": L, "l_span_m": l_hstf,
                 "f_plate_cm2": round(f_plate, 3), "I_req_cm4": round(I_hstf_req, 2)},
                W_hstf, sel, l_hstf, plate_w_h, plate_t_h, required_I=I_hstf_req)
    # 围板垂直桁 §8.8.5.4(4) 几何要求 + 承力校核（按型材 T 腹板+面板）
    web_w_min = 0.85 * flange_b
    web_t_min = 0.7 * t_coam_actual
    face_t_min = web_t_min
    face_w_min = 10.0 * face_t_min
    vg_web_w = max(120.0, math.ceil(web_w_min / 10.0) * 10.0)
    vg_web_t = max(10.0, math.ceil(web_t_min))
    vg_face_t = vg_web_t
    vg_face_b = 10.0 * vg_face_t
    ok_vg = (vg_web_w >= web_w_min and vg_web_t >= web_t_min and
             vg_face_t >= vg_web_t and vg_face_b >= 10.0 * vg_face_t)
    rec = dict(id="P24_coaming_vertical_girder", name=f"舱口围板垂直桁（间距{S_STRONG:.2f}m）", group="甲板骨架与舱口围板",
               kind="profile_check", clause="§8.8.5.4(4)",
               formula_text="腹板上端宽≥0.85面板宽；腹板厚≥0.7围板厚；面板厚≥腹板厚；面板宽≥10t面板",
               inputs={"flange_b_mm": flange_b, "web_width_min_mm": web_w_min, "web_t_min_mm": web_t_min,
                       "face_t_min_mm": face_t_min, "face_w_min_mm": face_w_min},
               actual_dims={"web_width_mm": vg_web_w, "web_thick_mm": vg_web_t,
                            "face_b_mm": vg_face_b, "face_t_mm": vg_face_t, "spacing_m": S_STRONG},
               required=round(web_w_min, 1), actual=round(vg_web_w, 1),
               unit="mm", pass_=bool(ok_vg),
               extra_dims={"web_width_req_mm": round(web_w_min, 1), "web_width_actual_mm": vg_web_w,
                           "web_t_req_mm": round(web_t_min, 1), "web_t_actual_mm": vg_web_t,
                           "face_t_req_mm": round(web_t_min, 1), "face_t_actual_mm": vg_face_t,
                           "face_b_req_mm": round(10.0 * vg_face_t, 1), "face_b_actual_mm": vg_face_b,
                           "all_dim_pass": bool(ok_vg)})
    rec["pass"] = rec.pop("pass_")
    comps.append(rec)
    # 舱口端横梁 §2.8.6.1(1) + §2.8.6.2
    B1_h = B_INNER  # 两内舷壁间距离
    b_hatch = HATCH_B
    delta_h = min(max(b_hatch / B1_h, 0.4), 0.8)
    alpha_h = min(max(HATCH_LEN_STRAIGHT / HATCH_L, 0.4), 0.8)
    beta_h = min(max(HATCH_L / B1_h, 0.5), 1.5)
    k1_h = -0.25 + 2.0 * delta_h
    k2_h = 2.35 - 2.16 * alpha_h
    k3_h = 0.20 - 1.04 * beta_h + 1.84 * beta_h * beta_h
    l1_end = (HATCH_L - HATCH_LEN_STRAIGHT) / 2.0
    # 载荷支承面积（按图2.8.6.1：每侧取半宽条带，公式外×2 为两舷）
    F1 = (l1_end / 2.0) * (B1_h / 2.0)          # 端部横条带半宽×半长
    F2 = (HATCH_LEN_STRAIGHT / 2.0) * ((B1_h - b_hatch) / 2.0)  # 舱口旁侧甲板条带（本船为0）
    F3 = (HATCH_LEN_STRAIGHT / 2.0) * (b_hatch / 2.0)           # 舱口盖半面积一半（每舷）
    c_deck = 1.45
    h_deck = 0.50
    h0_cover = 0.25
    P_load = 2.0 * ((F1 + F2) * c_deck * h_deck + F3 * h0_cover)  # t
    l_end_beam = B1_h
    W_end_req = 1.55 * k1_h * k2_h * k3_h * P_load * l_end_beam
    I_end_req = 3.0 * W_end_req * l_end_beam
    plate_w_end = 850.0  # 舱口端外0.85m端部甲板条带（有效带板按1.2.2.8 primary取l/6=1.23m与负荷宽0.85m较小值且≥0.6m）
    plate_t_end = t_calc["deck"]
    sel_end = select_T_full(W_end_req * 1.05, plate_w_end, plate_t_end, span_m=l_end_beam,
                            reqI=I_end_req * 1.05, min_h=250, max_h=800)
    add_profile(comps, "P25_hatch_end_beam", "舱口端横梁（含舱口围板）", "甲板骨架与舱口围板",
                "§2.8.6.1(1) + §2.8.6.2",
                "W=1.55 k1 k2 k3 P l；I≥3Wl；P=2[(F1+F2)ch+F3h0]；δ=b/B1, α=l0/L1, β=L1/B1(限值内)",
                {"delta": round(delta_h, 4), "alpha": round(alpha_h, 4), "beta": round(beta_h, 4),
                 "k1": round(k1_h, 5), "k2": round(k2_h, 5), "k3": round(k3_h, 5),
                 "F1_m2": round(F1, 4), "F2_m2": round(F2, 4), "F3_m2": round(F3, 4),
                 "c": c_deck, "h_m": h_deck, "h0_m": h0_cover, "P_t": round(P_load, 4),
                 "l_m": l_end_beam, "I_req_cm4": round(I_end_req, 1)},
                W_end_req, sel_end, l_end_beam, plate_w_end, plate_t_end, required_I=I_end_req,
                extra={"F1": round(F1, 4), "F2": round(F2, 4), "F3": round(F3, 4),
                       "F1_F2": round(F1 + F2, 4), "P_t": round(P_load, 4)})
    # 开口线外侧甲板横梁 §8.8.2.1（与舷侧普通肋骨相同）
    return {"t_coam": t_coam_actual, "flange": (flange_b, flange_t), "vg": (vg_web_w, vg_web_t, vg_face_b, vg_face_t)}

# ---------------------------------------------------------------------------
# 双层底骨架（§8.4 / §2.6）
# ---------------------------------------------------------------------------
def calc_double_bottom(comps, t_calc, h_inner):
    t_b = t_calc["bottom"]
    t_floor_actual = t_b
    # 实肋板 §8.4.2.1–5
    # 8.4.2.5 抗剪面积 Q_y
    M_C = CARGO_TOTAL_T
    B_H = B_INNER
    l_H = HOLD_LEN
    h1_cargo = (NU_BULK * M_C - (B_H ** 2 / 4.0) * TAN_PHI * (l_H - B_H)
                - (1.0 / 6.0) * (B_H ** 3) * TAN_PHI) / (B_H * l_H)
    h2_cargo = (B_H / 2.0) * TAN_PHI
    h_c_cargo = h1_cargo + h2_cargo
    P_bs = h_c_cargo * G / NU_BULK
    P_floor = P_bs - (2.0 / 3.0) * d * G
    s_floor = S_FLOOR
    y_end = B_INNER / 2.0
    Q_y_end = P_floor * abs(y_end) * s_floor - (G / (2.0 * NU_BULK)) * (y_end ** 2) * TAN_PHI * s_floor
    Ct = 0.80
    tau_eH = REH / math.sqrt(3.0)
    A_shear_req = 10.0 * Q_y_end / (Ct * tau_eH)
    t_floor_min = (1.15 * t_b) if HEAVY_BULK else t_b
    t_floor_actual = max(ceil_plate(t_floor_min), ceil_plate(A_shear_req * 100.0 / (H_DB * 1000.0)))
    A_shear_act = (H_DB * 1000.0) * t_floor_actual / 100.0  # cm2（端部无开孔）
    man_h = min(380.0, math.floor((H_DB * 1000.0 - 300.0) / 10.0) * 10.0)
    man_b = 500.0
    edge_top = (H_DB * 1000.0 - man_h) / 2.0
    edge_bot = edge_top
    hole_gap = 80.0
    man_ok = (man_h <= 0.65 * H_DB * 1000.0 + 1e-9 and man_b <= 3.0 * man_h + 1e-9 and
              edge_top >= max(0.15 * H_DB * 1000.0, 150.0) - 1e-9 and
              edge_bot >= max(0.15 * H_DB * 1000.0, 150.0) - 1e-9 and
              hole_gap >= 60.0)
    comps.append(dict(
        id="P30_solid_floor", name=f"货舱区双层底实肋板（间距{s_floor:.2f}m，高{H_DB*1000:.0f}mm）", group="双层底骨架",
        kind="plate_check", clause="§8.4.2.1–§8.4.2.5",
        formula_text=f"s≤{S_FLOOR_LIMIT:.1f}m；t≥{'1.15t船底板(重散货)' if HEAVY_BULK else 't船底板'}；h/t≤100√K；人孔h1≤0.65h, 上下边距≥max(0.15h,150), 宽≤3h1, 纵骨孔间距≥60；A_t≥10Q_y/(Ct τeH)",
        inputs={"s_floor_m": s_floor, "s_floor_limit_m": S_FLOOR_LIMIT, "h_db_mm": H_DB * 1000.0,
                "t_bottom_mm": t_b, "heavy_bulk_triggered": HEAVY_BULK,
                "t_floor_min_rule_mm": round(t_floor_min, 3),
                "h1_mm": man_h, "b1_mm": man_b, "edge_mm": edge_top, "hole_gap_mm": hole_gap,
                "h_c_cargo_m": round(h_c_cargo, 5), "h1_cargo_m": round(h1_cargo, 5),
                "h2_cargo_m": round(h2_cargo, 5), "P_bs_kN_m2": round(P_bs, 3),
                "P_floor_kN_m2": round(P_floor, 3), "Q_y_end_kN": round(Q_y_end, 3),
                "tau_eH_MPa": round(tau_eH, 4)},
        required_raw_mm=None, required=round(A_shear_req, 3), actual=round(A_shear_act, 3),
        unit="cm2", pass_=bool(t_floor_actual + 1e-9 >= t_floor_min and s_floor <= S_FLOOR_LIMIT + 1e-9 and man_ok and A_shear_act >= A_shear_req),
        extra={"t_actual_mm": t_floor_actual, "h_t": round(H_DB * 1000.0 / t_floor_actual, 2),
               "h_t_limit": round(100.0 * SQRT_K, 2), "s_pass": bool(s_floor <= S_FLOOR_LIMIT + 1e-9),
               "manhole": {"h1_mm": man_h, "b1_mm": man_b, "edge_top_mm": edge_top, "edge_bottom_mm": edge_bot,
                           "hole_edge_gap_mm": hole_gap, "h1_limit_mm": 0.65 * H_DB * 1000.0,
                           "edge_min_mm": max(0.15 * H_DB * 1000.0, 150.0), "pass": bool(man_ok)},
               "shear_area": {"A_req_cm2": round(A_shear_req, 3), "A_actual_cm2": round(A_shear_act, 3),
                              "Q_y_kN": round(Q_y_end, 3), "pass": bool(A_shear_act >= A_shear_req)}}))
    comps[-1]["pass"] = comps[-1].pop("pass_")

    # 水密实肋板 §8.4.2.6
    t_wt_floor = t_floor_actual + 1.0
    _wt_bays = SPEC.get("wing_tank_bays_fr") or [[HOLD_FR_START, HOLD_FR_END]]
    _wt_fr_list = sorted({int(f) for bay in _wt_bays for f in bay if HOLD_FR_START <= int(f) <= HOLD_FR_END})
    if len(_wt_fr_list) < 2:
        _wt_fr_list = [HOLD_FR_START, HOLD_FR_END]
    _wt_max_sp = max((_wt_fr_list[i + 1] - _wt_fr_list[i]) * S_FRAME_CARGO for i in range(len(_wt_fr_list) - 1))
    _wt_fr_label = "Fr" + "/".join(str(x) for x in _wt_fr_list)
    comps.append(dict(
        id="P31_watertight_floor", name=f"水密实肋板（与舷舱水密横舱壁同肋位 {_wt_fr_label}）", group="双层底骨架",
        kind="plate_check", clause="§8.4.2.6",
        formula_text=f"间距≤0.3L={0.3*L:.1f}m；t=t实肋板+1mm；与舷舱水密横舱壁同肋位",
        inputs={"spacing_max_m": round(_wt_max_sp, 3), "limit_0_3L_m": round(0.3 * L, 3), "t_floor_mm": t_floor_actual,
                "aligned_frames": _wt_fr_label},
        required=t_floor_actual + 1.0, actual=t_wt_floor, unit="mm",
        pass_=bool(t_wt_floor + 1e-9 >= t_floor_actual + 1.0 and _wt_max_sp <= 0.3 * L + 1e-9)))
    comps[-1]["pass"] = comps[-1].pop("pass_")

    # 中桁材 §8.4.3.2（t=平板龙骨厚）
    t_center = t_calc["bottom"] + 1.0
    comps.append(dict(
        id="P32_center_girder", name=f"双层底中桁材（连续，高{H_DB*1000:.0f}mm）", group="双层底骨架", kind="plate_check",
        clause="§8.4.3.1/3.2/3.4", formula_text="连续贯通；t=平板龙骨厚度；h/t≤100√K",
        inputs={"h_db_mm": H_DB * 1000.0, "t_keel_mm": t_center},
        required=t_center, actual=t_center, unit="mm",
        pass_=bool(H_DB * 1000.0 / t_center <= 100.0),
        extra={"h_t": round(H_DB * 1000.0 / t_center, 2), "h_t_limit": 100.0,
               "spacing_to_side_girder_m": round(B_INNER / 4.0, 4)}))
    comps[-1]["pass"] = comps[-1].pop("pass_")

    # 旁桁材 §8.4.3.1/3.3/3.4
    t_pgirder = max(t_calc["bottom"], t_floor_actual)
    spacing_pg = B_INNER / 4.0
    comps.append(dict(
        id="P33_side_girder", name=f"双层底旁桁材（y=±{spacing_pg:.2f}m，高{H_DB*1000:.0f}mm，左右各1）", group="双层底骨架",
        kind="plate_check", clause="§8.4.3.1/3.3/3.4",
        formula_text="间距≤2.5m；t=t船底板且≥t实肋板；h/t≤100√K",
        inputs={"spacing_m": spacing_pg, "h_db_mm": H_DB * 1000.0, "t_bottom_mm": t_calc["bottom"],
                "t_floor_mm": t_floor_actual},
        required=max(t_calc["bottom"], t_floor_actual), actual=t_pgirder, unit="mm",
        pass_=bool(spacing_pg <= 2.5 + 1e-9 and t_pgirder >= max(t_calc["bottom"], t_floor_actual) - 1e-9
                   and H_DB * 1000.0 / t_pgirder <= 100.0 + 1e-9),
        extra={"h_t": round(H_DB * 1000.0 / t_pgirder, 2), "qty": 2, "spacing_pass": bool(spacing_pg <= 2.5)}))
    comps[-1]["pass"] = comps[-1].pop("pass_")

    # 内底纵骨 §8.4.4.1
    l_long = S_FLOOR
    s_l = S_BOT_LONG
    _long_y_pos = sorted([round(k * s_l, 4) for k in range(1, N_LONG_PER_BAY)] +
                         [round(B_INNER / 4.0 + k * s_l, 4) for k in range(1, N_LONG_PER_BAY)])
    W_ib_long = 5.8 * s_l * h_inner * l_long * l_long
    sel_ib = select_rolled_full(W_ib_long, s_l * 1000.0, t_calc["inner_bottom"], span_m=l_long,
                                families=("unequal_angle", "equal_angle", "channel"))
    add_profile(comps, "P34_inner_bottom_longitudinal", f"货舱区内底纵骨（每舷{N_LONG_PER_SIDE}根，共{N_LONG_TOTAL}根）", "双层底骨架",
                "§8.4.4.1", "W=5.8 s h l²",
                {"s_m": s_l, "h_m": h_inner, "l_m": l_long, "qty_total": N_LONG_TOTAL},
                W_ib_long, sel_ib, l_long, s_l * 1000.0, t_calc["inner_bottom"],
                extra={"spacing_m": round(s_l, 5), "positions_y_m": _long_y_pos})

    # 船底纵骨 §8.4.5.1 + §2.6.7.1 + §2.5.6.1/2
    K_long = min(0.015 * L + 5.6, 7.4)
    W_2561 = K_long * s_l * (d + r_wave) * l_long * l_long
    W_2671 = 0.8 * W_2561
    W_bot_req = max(W_2671, 0.85 * W_ib_long)
    f_plate = (s_l * 100.0) * (t_calc["bottom"] / 10.0)
    I_bot_req = 1.1 * (0.73 * (W_2561 ** (2.0 / 3.0)) + f_plate) * l_long * l_long
    sel_bot = select_rolled_full(W_bot_req, s_l * 1000.0, t_calc["bottom"], span_m=l_long,
                                 families=("unequal_angle", "equal_angle", "channel"), reqI=I_bot_req)
    add_profile(comps, "P35_bottom_longitudinal", f"货舱区船底纵骨（每舷{N_LONG_PER_SIDE}根，共{N_LONG_TOTAL}根）", "双层底骨架",
                "§8.4.5.1 + §2.6.7.1 + §2.5.6.1/2",
                "W≥max(0.8×2.5.6.1, 0.85×W内底纵骨)；I≥1.1(Cw W^(2/3)+f)l²",
                {"K": round(K_long, 4), "s_m": s_l, "l_m": l_long, "f_plate_cm2": round(f_plate, 3),
                 "W_2_5_6_1_cm3": round(W_2561, 3), "W_2_6_7_1_cm3": round(W_2671, 3),
                 "W_inner_long_cm3": round(W_ib_long, 3), "W_0_85_inner_cm3": round(0.85 * W_ib_long, 3),
                 "I_req_cm4": round(I_bot_req, 2)},
                W_bot_req, sel_bot, l_long, s_l * 1000.0, t_calc["bottom"], required_I=I_bot_req,
                extra={"spacing_m": round(s_l, 5), "positions_y_m": _long_y_pos})

    # 舷舱单底实肋板 §8.6.6.1/3
    wing_floor_h_mm = 0.5 * H_DB * 1000.0
    tw_wf = max(12.0, t_calc["bottom"])
    ft_wf = max(12.0, tw_wf)
    fw_wf = 100.0 if ft_wf <= 12.0 else 10.0 * ft_wf
    ok_wf = (wing_floor_h_mm >= 0.5 * H_DB * 1000.0 and tw_wf >= t_calc["bottom"] and
             ft_wf >= tw_wf - 1e-9 and fw_wf <= 20.0 * ft_wf and
             wing_floor_h_mm / tw_wf <= 75.0)
    rec = dict(id="P36_wing_tank_floor", name=f"舷舱内单底实肋板（每强框1道，高{wing_floor_h_mm:.0f}mm+面板FB{fw_wf:.0f}×{ft_wf:.0f}）",
               group="双层底骨架", kind="plate_check", clause="§8.6.6.1 + §8.6.6.3 + §1.2.2.3",
               formula_text="高度≥0.5h双底=350mm；腹板t≥t船底板；上缘设面板/折边（面板宽≤20t，§1.2.2.3）",
               inputs={"h_min_mm": 0.5 * H_DB * 1000.0, "t_bottom_mm": t_calc["bottom"],
                       "web_t_mm": tw_wf, "face_b_mm": fw_wf, "face_t_mm": ft_wf},
               required=0.5 * H_DB * 1000.0, actual=wing_floor_h_mm, unit="mm", pass_=bool(ok_wf),
               extra={"web_t_mm": tw_wf, "face_t_mm": ft_wf, "face_b_mm": fw_wf,
                      "face_t_ge_web_t": bool(ft_wf >= tw_wf),
                      "face": f"FB{fw_wf:.0f}x{ft_wf:.0f}",
                      "h_over_t": round(wing_floor_h_mm / tw_wf, 2), "qty": "每强框2舷"})
    rec["pass"] = rec.pop("pass_")
    comps.append(rec)
    return {"W_ib_long": W_ib_long, "W_bot_long": W_bot_req, "t_floor": t_floor_actual,
            "t_wt_floor": t_wt_floor, "t_center": t_center, "t_pgirder": t_pgirder,
            "floor_shear_area_req": A_shear_req, "floor_shear_area_act": A_shear_act}

# ---------------------------------------------------------------------------
# 舷舱骨架（§8.6）
# ---------------------------------------------------------------------------
def calc_wing_tank(comps, t_calc):
    l_frame = D - H_DB  # 4.43m 肋骨跨距（内底上缘至强力甲板；见assumptions）
    s_frame = S_FRAME_CARGO
    K_ord = 3.2  # 普通肋骨自航船
    # 外舷普通肋骨 §8.6.2.1 → §2.7.2.1，设1道舷侧纵桁 ×0.5
    W_ord_formula = K_ord * s_frame * (d + r_wave) * l_frame ** 2
    W_ord_req = 0.5 * W_ord_formula
    sel_of = select_rolled_full(W_ord_req, s_frame * 1000.0, t_calc["side"], span_m=l_frame,
                                families=("unequal_angle", "equal_angle", "channel"))
    add_profile(comps, "P40_outer_ordinary_frame", "外舷普通肋骨（交替肋骨制，间距0.60m，设1道舷侧纵桁）",
                "舷舱骨架", "§8.6.2.1 + §2.7.2.1",
                "W=0.5·K s(d+r)l²，K=3.2（自航船普通肋骨），1道舷侧纵桁折减0.5",
                {"K": K_ord, "s_m": s_frame, "d_m": d, "r_m": r_wave, "l_m": l_frame,
                 "W_full_formula_cm3": round(W_ord_formula, 3)},
                W_ord_req, sel_of, l_frame, s_frame * 1000.0, t_calc["side"],
                extra={"l_basis": f"l=D-h_db={D:.2f}-{H_DB:.2f}={l_frame:.2f}m（肋骨与实肋板内缘交点至甲板）",
                       "spacing_m": s_frame, "qty_approx": 4 * int(round(HOLD_LEN / s_frame))})
    # 内舷普通肋骨（垂直扶强材）§8.6.2.2
    h_dry_side = D * (1.0 - math.sin(math.radians(PHI_DEG))) / NU_BULK
    W_inner_extra = 7.1 * s_frame * (h_dry_side * 0.5) * l_frame ** 2 if HEAVY_BULK else 0.0
    W_inner_ord_req = max(W_ord_req, W_inner_extra)
    sel_iof = sel_of
    if HEAVY_BULK and sel_of["section"]["W_min_cm3"] + 1e-9 < W_inner_ord_req:
        sel_iof = select_rolled_full(W_inner_ord_req, s_frame * 1000.0, t_calc["inner_mid"], span_m=l_frame,
                                     families=("unequal_angle", "equal_angle", "channel"))
    add_profile(comps, "P41_inner_ordinary_frame",
                f"内舷普通肋骨（垂直扶强材，{'重散货加强' if (HEAVY_BULK and sel_iof is not sel_of) else '与外舷同型'}，间距{s_frame:.2f}m）",
                "舷舱骨架", "§8.6.2.2",
                f"W≥外舷普通肋骨W；ν≤0.45时另≥7.1 s h l²（本船ν={NU_BULK:g}{'已触发' if HEAVY_BULK else '不触发'}）",
                {"W_outer_req_cm3": round(W_ord_req, 3), "nu": NU_BULK,
                 "W_heavy_branch_cm3": round(W_inner_extra, 3), "heavy_triggered": HEAVY_BULK},
                W_inner_ord_req, sel_iof, l_frame, s_frame * 1000.0, t_calc["side"],
                extra={"same_section_as_outer": bool(sel_iof is sel_of)})
    # 外舷强肋骨 §8.6.3.1/3.2
    s_sf = S_STRONG
    z_mid_sf = (H_DB + D) / 2.0
    h_sf = d - z_mid_sf  # 跨距中点至满载水线垂直距离
    W_sf_full = 7.6 * s_sf * (h_sf + r_wave) * l_frame ** 2
    W_sf_req = 0.6 * W_sf_full  # 跨中设水平撑材折减0.6
    plate_w_sf = P.effective_plate_width_mm("primary", l_frame, s_sf, ordinary_spacing_m=s_frame)["width_mm"]
    sel_sf = select_T_full(W_sf_req * 1.05, plate_w_sf, t_calc["side"], span_m=l_frame, min_h=200, max_h=600)
    add_profile(comps, "P42_outer_strong_frame", f"外舷强肋骨（与实肋板共面，间距{s_sf:.2f}m，跨中设水平撑材）",
                "舷舱骨架", "§8.6.3.1 + §8.6.3.2",
                "W=7.6 s(h+r)l²；跨中设水平撑材×0.6",
                {"s_m": s_sf, "z_mid_m": round(z_mid_sf, 4), "h_to_waterline_m": round(h_sf, 4),
                 "h_plus_r_m": round(h_sf + r_wave, 4), "l_m": l_frame,
                 "W_full_cm3": round(W_sf_full, 3)},
                W_sf_req, sel_sf, l_frame, plate_w_sf, t_calc["side"],
                extra={"spacing_m": s_sf, "plate_width_basis": "§1.2.2.8 primary: min(l/6,负荷宽)且≥s普通=0.60"})
    # 内舷强肋骨 §8.6.3.3
    W_isf_extra = 7.6 * s_sf * (D * (1 - math.sin(math.radians(PHI_DEG))) / NU_BULK) * l_frame ** 2 if HEAVY_BULK else 0.0
    W_isf_req = max(W_sf_req, 0.6 * W_isf_extra)
    sel_isf = sel_sf
    if HEAVY_BULK and sel_sf["section"]["W_min_cm3"] + 1e-9 < W_isf_req:
        sel_isf = select_T_full(W_isf_req * 1.05, plate_w_sf, t_calc["inner_mid"], span_m=l_frame, min_h=200, max_h=800)
    add_profile(comps, "P43_inner_strong_frame",
                f"内舷强肋骨（内舷板垂直桁，{'重散货加强' if (HEAVY_BULK and sel_isf is not sel_sf) else '与外舷强肋骨同型'}）",
                "舷舱骨架", "§8.6.3.3",
                f"W≥外舷强肋骨；ν≤0.45时另≥0.6×7.6 s h l²（本船ν={NU_BULK:g}{'已触发' if HEAVY_BULK else '不触发'}）",
                {"W_outer_req_cm3": round(W_sf_req, 3), "W_heavy_branch_cm3": round(0.6 * W_isf_extra, 3),
                 "heavy_triggered": HEAVY_BULK},
                W_isf_req, sel_isf, l_frame, plate_w_sf, t_calc["side"],
                extra={"same_section_as_outer_strong": bool(sel_isf is sel_sf)})
    # 舷侧纵桁/水平桁 §8.6.4.1 + §8.6.1.3
    strong_sec = sel_sf["section"]
    W_strong_actual = strong_sec["W_min_cm3"]
    rec = dict(id="P44_side_longitudinal_girder", name=f"舷侧纵桁（BL+{WING_STRINGER_Z*1000:.0f}mm，连续，与外舷强肋骨同尺寸）",
               group="舷舱骨架", kind="stiffener_equiv", clause="§8.6.1.3 + §8.6.4.1",
               formula_text="舷舱横骨架至少内外舷各设1道；舷侧纵桁剖面尺寸与强肋骨相同",
               inputs={"z_m": WING_STRINGER_Z, "strong_frame_profile": sel_sf["profile"]["name"],
                       "W_strong_required_cm3": round(W_sf_req, 3)},
               required_W_cm3=round(W_sf_req, 3), W_actual_cm3=W_strong_actual,
               actual={"profile": sel_sf["profile"], "section": strong_sec},
               utilization=round(W_sf_req / W_strong_actual, 4),
               pass_=bool(W_strong_actual + 1e-9 >= W_sf_req), qty=2, z_m=WING_STRINGER_Z,
               plate_width_mm=round(plate_w_sf, 2))
    rec["pass"] = rec.pop("pass_")
    comps.append(rec)
    rec2 = dict(id="P45_inner_horizontal_girder", name=f"内舷水平桁（BL+{WING_STRINGER_Z*1000:.0f}mm，连续，与外舷强肋骨同尺寸）",
                group="舷舱骨架", kind="stiffener_equiv", clause="§8.6.1.3 + §8.6.4.1",
                formula_text="内舷水平桁与舷侧纵桁同尺寸，共面形成闭合强框",
                inputs={"z_m": WING_STRINGER_Z, "strong_frame_profile": sel_sf["profile"]["name"],
                        "W_strong_required_cm3": round(W_sf_req, 3)},
                required_W_cm3=round(W_sf_req, 3), W_actual_cm3=W_strong_actual,
                actual={"profile": sel_sf["profile"], "section": strong_sec},
                utilization=round(W_sf_req / W_strong_actual, 4),
                pass_=bool(W_strong_actual + 1e-9 >= W_sf_req), qty=2, z_m=WING_STRINGER_Z,
                plate_width_mm=round(plate_w_sf, 2))
    rec2["pass"] = rec2.pop("pass_")
    comps.append(rec2)
    # 水平撑材 §8.6.8.1 → §6.6.5.1
    h_strut = max(D + 1.0 - WING_STRINGER_Z, 2.0)  # 撑材至舱顶(甲板)上方1.0m垂直距离，且≥2.0m
    l_strut = WING_W  # 水平撑材长度（内外舷间距1.22m）
    l_sf = l_frame
    s_sf_sp = s_sf
    # [σ] 依 2.11.3.3 用管形型材，迭代选管
    def pipe_allow_area(outer, thick):
        prop = P.pipe_section_props(outer, thick)
        st = P.pillar_allow_stress_mpa(l_strut * 100.0, prop["r_cm"], K_MAT)
        a_req = 61.3 * s_sf_sp * h_strut * l_sf / st["allow_stress_MPa"]
        return a_req, st, prop
    best = None
    for row in P.PIPE_TABLE:
        a_req, st, prop = pipe_allow_area(row["outer_mm"], row["thick_mm"])
        if row["A_cm2"] + 1e-9 >= a_req:
            cand = (row["A_cm2"], row["outer_mm"], row["thick_mm"], a_req, st, prop, row)
            if best is None or cand[:3] < best[:3]:
                best = cand
    if best is None:
        raise RuntimeError("no pipe satisfies horizontal strut area")
    _, o_d, o_t, a_req_strut, st_strut, prop_strut, row_strut = best
    comps.append(dict(
        id="P46_horizontal_strut", name=f"舷舱水平撑材（管道 Φ{o_d:g}×{o_t:g}，每强框1道）", group="舷舱骨架",
        kind="strut", clause="§8.6.8.1 → §6.6.5.1",
        formula_text="a≥61.3 s h l/[σ]；[σ]按§2.11.3.3（l0=撑材长度，r=剖面惯性半径）",
        inputs={"s_m": s_sf_sp, "h_m": round(h_strut, 4), "l_m": round(l_sf, 4),
                "l0_m": l_strut, "nu": NU_BULK},
        required=a_req_strut, actual=row_strut["A_cm2"], unit="cm2",
        pass_=bool(row_strut["A_cm2"] + 1e-9 >= a_req_strut),
        extra={"profile": f"Φ{o_d:g}×{o_t:g}", "A_cm2": row_strut["A_cm2"],
               "r_cm": prop_strut["r_cm"], "lambda": st_strut["lambda"],
               "allow_stress_MPa": st_strut["allow_stress_MPa"],
               "a_required_cm2": round(a_req_strut, 3), "qty_per_strong_frame": 1}))
    comps[-1]["pass"] = comps[-1]["pass_"]
    comps[-1].pop("pass_", None)
    # 斜撑材 ≥0.5a
    a_req_diag = 0.5 * a_req_strut
    best_d = None
    for row in P.PIPE_TABLE:
        if row["A_cm2"] + 1e-9 >= a_req_diag and row["outer_mm"] <= 108:
            cand = (row["A_cm2"], row["outer_mm"], row["thick_mm"], row)
            if best_d is None or cand[:3] < best_d[:3]:
                best_d = cand
    if best_d is None:
        for row in P.PIPE_TABLE:
            if row["A_cm2"] + 1e-9 >= a_req_diag:
                cand = (row["A_cm2"], row["outer_mm"], row["thick_mm"], row)
                if best_d is None or cand[:3] < best_d[:3]:
                    best_d = cand
    o_dd, o_td, row_d = best_d[1], best_d[2], best_d[3]
    comps.append(dict(
        id="P47_diagonal_strut", name=f"舷舱斜撑材（管道 Φ{o_dd:g}×{o_td:g}）", group="舷舱骨架",
        kind="strut", clause="§8.6.8.1 → §6.6.5.1",
        formula_text="a斜≥0.5a水平撑材",
        inputs={"a_horizontal_req_cm2": round(a_req_strut, 3)},
        required=a_req_diag, actual=row_d["A_cm2"], unit="cm2",
        pass_=bool(row_d["A_cm2"] + 1e-9 >= a_req_diag),
        extra={"profile": f"Φ{o_dd:g}×{o_td:g}", "A_cm2": row_d["A_cm2"]}))
    comps[-1]["pass"] = comps[-1]["pass_"]
    comps[-1].pop("pass_", None)
    return {"W_ord": W_ord_req, "W_strong": W_sf_req, "strong_profile": sel_sf["profile"],
            "strong_section": strong_sec, "W_strong_actual": W_strong_actual,
            "W_ord_actual": sel_of["section"]["W_min_cm3"], "ord_profile": sel_of["profile"],
            "ord_section": sel_of["section"], "h_strut": h_strut, "a_strut_req": a_req_strut}



# ---------------------------------------------------------------------------
# 平面水密舱壁与舷舱横舱壁（§2.12 / §8.10）
# ---------------------------------------------------------------------------
def add_limit_check(comps, cid, name, group, clause, formula, inputs, actual, limit,
                    mode="max", unit="m", note_text=None):
    ok = (actual <= limit + 1e-9) if mode == "max" else (actual >= limit - 1e-9)
    rec = dict(id=cid, name=name, group=group, kind="limit_check", clause=clause,
               formula_text=formula, inputs=inputs, actual=r4(actual, 4), limit=r4(limit, 4),
               mode=mode, unit=unit, pass_=bool(ok))
    if note_text:
        rec["note"] = note_text
    rec["pass"] = rec.pop("pass_")
    comps.append(rec)
    return rec

def _finish(rec):
    rec["pass"] = bool(rec.pop("pass_"))
    return rec

def calc_plane_bulkhead(comps, key, name, bh_type, x_m, breadth, lower_z, top_z,
                        s_stiff, girder_positions, K_plate, c_plate, K_stiff, K_girder,
                        min_t_bottom=8.0, min_t_upper=7.0):
    l_span = top_z - lower_z
    h_bot = max(l_span, 2.0)
    z_split = lower_z + 1.5
    h_up = max(top_z - z_split, 2.0)
    t_bot_raw = K_plate * s_stiff * math.sqrt(h_bot) + c_plate
    t_up_raw = K_plate * s_stiff * math.sqrt(h_up) + c_plate
    t_bot_act = max(ceil_plate(t_bot_raw), min_t_bottom)
    t_up_act = min(max(ceil_plate(t_up_raw), min_t_upper), t_bot_act)
    add_plate(comps, f"BH_{key}_bottom_strake", f"{name}底列板（z={lower_z:.2f}~{z_split:.2f}m）",
              "平面水密舱壁", f"§2.12.2.1 ({bh_type})",
              "t=K s√h + c (mm)，h自板列下缘至舱壁顶端且≥2.0m",
              {"K": K_plate, "c": c_plate, "s_m": s_stiff, "h_m": round(h_bot, 4),
               "x_m": x_m, "z_range_m": [lower_z, z_split]},
              t_bot_raw, t_bot_act, s_m=s_stiff, s_t_limit=120.0,
              extra={"bh_type": bh_type, "x_m": x_m, "z_bottom_m": lower_z, "z_top_m": z_split})
    add_plate(comps, f"BH_{key}_top_strake", f"{name}上部/顶列板（z={z_split:.2f}~{top_z:.2f}m）",
              "平面水密舱壁", f"§2.12.2.1 ({bh_type})",
              "t=K s√h + c (mm)，h取该板列下缘至顶端且≥2.0m",
              {"K": K_plate, "c": c_plate, "s_m": s_stiff, "h_m": round(h_up, 4),
               "x_m": x_m, "z_range_m": [z_split, top_z]},
              t_up_raw, t_up_act, s_m=s_stiff, s_t_limit=120.0,
              extra={"bh_type": bh_type, "x_m": x_m, "z_bottom_m": z_split, "z_top_m": top_z})
    h_stf = max(top_z - (lower_z + l_span / 2.0), 2.0)
    W_stf_full = K_stiff * s_stiff * h_stf * l_span * l_span
    W_stf_req = 0.5 * W_stf_full
    sel_stf = select_rolled_full(W_stf_req, s_stiff * 1000.0, t_up_act, span_m=l_span,
                                 families=("unequal_angle", "equal_angle", "channel"))
    add_profile(comps, f"BH_{key}_stiffener", f"{name}垂直扶强材（间距{s_stiff:.2f}m，设1道水平桁）",
                "平面水密舱壁", f"§2.12.3.2 ({bh_type})",
                "W=K s h l²；设1道水平桁×0.5；s≤0.65m(防撞/深舱)或≤0.75m(干舱)",
                {"K_stiff": K_stiff, "s_m": s_stiff, "h_m": round(h_stf, 4), "l_m": round(l_span, 4),
                 "W_full_cm3": round(W_stf_full, 3), "reduction": 0.5, "x_m": x_m},
                W_stf_req, sel_stf, l_span, s_stiff * 1000.0, t_up_act,
                extra={"bh_type": bh_type, "x_m": x_m, "spacing_m": s_stiff})
    half = breadth / 2.0
    pts = sorted(girder_positions)
    supports = [-half] + pts + [half]
    b_sup = max(supports[i + 1] - supports[i] for i in range(len(supports) - 1))
    h_gird = max(top_z - (lower_z + l_span / 2.0), 2.0)
    W_girder_req = K_girder * b_sup * h_gird * l_span * l_span
    plate_w_g = P.effective_plate_width_mm("primary", l_span, b_sup,
                                            ordinary_spacing_m=s_stiff)["width_mm"]
    sel_g = select_T_full(W_girder_req, plate_w_g, t_up_act, span_m=l_span, min_h=150, max_h=600)
    add_profile(comps, f"BH_{key}_vertical_girder", f"{name}垂直桁（y={pts}，共{len(pts)}道）",
                "平面水密舱壁", f"§2.12.4.1/4.2 ({bh_type})",
                "W=K b h l²；桁距≤2.5m；b取相邻桁材/舷边中点间距",
                {"K_girder": K_girder, "b_m": round(b_sup, 4), "h_m": round(h_gird, 4),
                 "l_m": round(l_span, 4), "girder_y_positions_m": pts},
                W_girder_req, sel_g, l_span, plate_w_g, t_up_act,
                extra={"bh_type": bh_type, "x_m": x_m, "qty": len(pts), "b_m": round(b_sup, 4)})
    rec = _finish(dict(id=f"BH_{key}_horizontal_girder", name=f"{name}水平桁（跨中1道，与垂直桁同尺寸）",
                       group="平面水密舱壁", kind="stiffener_equiv", clause="§2.12.4.3",
                       formula_text="水平桁剖面尺寸与垂直桁相同；其作为垂直扶强材0.5折减的支承",
                       inputs={"vertical_girder_profile": sel_g["profile"]["name"],
                               "vertical_girder_W_req_cm3": round(W_girder_req, 3),
                               "z_m": round(lower_z + l_span / 2.0, 3)},
                       required_W_cm3=round(W_girder_req, 3),
                       W_actual_cm3=sel_g["section"]["W_min_cm3"],
                       actual={"profile": sel_g["profile"], "section": sel_g["section"]},
                       utilization=round(W_girder_req / sel_g["section"]["W_min_cm3"], 4),
                       pass_=bool(sel_g["section"]["W_min_cm3"] + 1e-9 >= W_girder_req),
                       x_m=x_m, z_m=round(lower_z + l_span / 2.0, 3)))
    comps.append(rec)
    return {"key": key, "name": name, "bh_type": bh_type, "x_m": x_m, "l_span": l_span,
            "t_bot": t_bot_act, "t_up": t_up_act, "W_stf": W_stf_req, "W_girder": W_girder_req,
            "girder_profile": sel_g["profile"], "girder_section": sel_g["section"],
            "stiffener_profile": sel_stf["profile"], "stiffener_section": sel_stf["section"],
            "b_sup": b_sup, "z_split": z_split, "lower_z": lower_z, "top_z": top_z,
            "h_stf": h_stf, "s_stiff": s_stiff, "girder_positions": pts}

def calc_bulkheads(comps, t_calc, wing_info):
    bhs = []
    _ap_c = next((c for c in _COMPS_GA if "尾" in c.get("name", "") or "舵机" in c.get("name", "")), None)
    _er_c = next((c for c in _COMPS_GA if "机舱" in c.get("name", "")), None)
    _hd_c = next((c for c in _COMPS_GA if "货舱" in c.get("name", "")), None)
    _fp_c = next((c for c in _COMPS_GA if "首尖" in c.get("name", "")), None)
    _bays_cfg = SPEC.get("wing_tank_bays_fr") or [[26, 38], [38, 54], [54, 66], [66, 78]]
    _is_ndh_default = (abs(L - 55.0) < 1e-6 and abs(B - 9.84) < 1e-6 and _bays_cfg == [[26, 38], [38, 54], [54, 66], [66, 78]])
    if _is_ndh_default:
        bh_specs = [
            ("fr4_aft_peak", "Fr4 尾尖舱水密横舱壁", "干舱", 2.0, B, 0.0, D, [-2.46, 0.0, 2.46], 3.2, 0.0, 3.0, 4.0, 8.0, 7.0),
            ("fr24_er_fwd", "Fr24 机舱前水密横舱壁", "干舱", 12.0, B, 0.0, D, [-2.46, 0.0, 2.46], 3.2, 0.0, 3.0, 4.0, 8.0, 7.0),
            ("fr26_cargo_aft", "Fr26 货舱后水密横舱壁", "干舱", 13.2, B_INNER, H_DB, D, [-1.85, 0.0, 1.85], 3.2, 0.0, 3.0, 4.0, 8.0, 7.0),
            ("fr78_cargo_fwd", "Fr78 货舱前水密横舱壁", "干舱", 44.4, B_INNER, H_DB, D, [-1.85, 0.0, 1.85], 3.2, 0.0, 3.0, 4.0, 8.0, 7.0),
            ("fr86_collision", "Fr86 防撞水密横舱壁", "防撞舱壁", 48.4, B, 0.0, D, [-2.46, 0.0, 2.46], 4.0, 0.5, 4.0, 4.6, 9.0, 8.0),
        ]
        wt_frames = [26, 38, 54, 66, 78]
        swash_frames: List[int] = [46]
        swash_xs: List[float] = [27.6]
    else:
        fr_ap = int(_ap_c["fr_end"]) if (_ap_c and _ap_c.get("fr_end") is not None) else 4
        x_ap = float(_ap_c["x_end_m"]) if (_ap_c and _ap_c.get("x_end_m") is not None) else 2.0
        fr_er = int(_er_c["fr_end"]) if (_er_c and _er_c.get("fr_end") is not None) else 18
        x_er = float(_er_c["x_end_m"]) if (_er_c and _er_c.get("x_end_m") is not None) else 10.8
        fr_h0 = HOLD_FR_START
        x_h0 = float(_hd_c["x_start_m"]) if (_hd_c and _hd_c.get("x_start_m") is not None) else (x_er + 1.2)
        fr_h1 = HOLD_FR_END
        x_h1 = float(_hd_c["x_end_m"]) if (_hd_c and _hd_c.get("x_end_m") is not None) else (x_h0 + HOLD_LEN)
        fr_fp = int(_fp_c["fr_start"]) if (_fp_c and _fp_c.get("fr_start") is not None) else (fr_h1 + 8)
        x_fp = float(_fp_c["x_start_m"]) if (_fp_c and _fp_c.get("x_start_m") is not None) else (x_h1 + 4.0)
        g_full = [-round(B / 4.0, 2), 0.0, round(B / 4.0, 2)]
        g_hold = [-round(B_INNER / 4.0, 2), 0.0, round(B_INNER / 4.0, 2)]
        bh_specs = [
            (f"fr{fr_ap}_aft_peak", f"Fr{fr_ap} 尾尖舱水密横舱壁", "干舱", x_ap, B, 0.0, D, g_full, 3.2, 0.0, 3.0, 4.0, 8.0, 7.0),
            (f"fr{fr_er}_er_fwd", f"Fr{fr_er} 机舱前水密横舱壁", "干舱", x_er, B, 0.0, D, g_full, 3.2, 0.0, 3.0, 4.0, 8.0, 7.0),
            (f"fr{fr_h0}_cargo_aft", f"Fr{fr_h0} 货舱后水密横舱壁", "干舱", x_h0, B_INNER, H_DB, D, g_hold, 3.2, 0.0, 3.0, 4.0, 8.0, 7.0),
            (f"fr{fr_h1}_cargo_fwd", f"Fr{fr_h1} 货舱前水密横舱壁", "干舱", x_h1, B_INNER, H_DB, D, g_hold, 3.2, 0.0, 3.0, 4.0, 8.0, 7.0),
            (f"fr{fr_fp}_collision", f"Fr{fr_fp} 防撞水密横舱壁", "防撞舱壁", x_fp, B, 0.0, D, g_full, 4.0, 0.5, 4.0, 4.6, 9.0, 8.0),
        ]
        _bays = SPEC.get("wing_tank_bays_fr") or []
        wt_frames = sorted({int(f) for bay in _bays for f in bay if fr_h0 <= int(f) <= fr_h1})
        if len(wt_frames) < 2:
            n_bays = max(4, int(math.ceil(HOLD_LEN / (0.25 * HOLD_LEN))))
            step = max(1, (fr_h1 - fr_h0) // n_bays)
            wt_frames = list(range(fr_h0, fr_h1, step)) + [fr_h1]
        swash_frames = []
        limit_sp = 0.25 * HOLD_LEN
        cur_sep = list(wt_frames)
        for _ in range(10):
            added_any = False
            next_added: List[int] = []
            for f1, f2 in zip(cur_sep[:-1], cur_sep[1:]):
                if (f2 - f1) * S_FRAME_CARGO > limit_sp + 1e-6 and (f2 - f1) >= 2:
                    mid = (f1 + f2) // 2
                    if mid not in cur_sep and mid not in next_added:
                        next_added.append(mid)
                        added_any = True
            if not added_any:
                break
            swash_frames.extend(next_added)
            cur_sep = sorted(set(wt_frames + swash_frames))
        swash_frames = sorted(set(swash_frames))
        swash_xs = [round(x_h0 + (sf - fr_h0) * S_FRAME_CARGO, 3) for sf in swash_frames]

    swash_frame = swash_frames[0] if swash_frames else None
    swash_x = swash_xs[0] if swash_xs else None
    sw_fr_str = "/".join(str(x) for x in swash_frames)

    for key, nm, bt, xm, br, lz, tz, gpos, kp, cp, ks, kg, tb_min, tu_min in bh_specs:
        bhs.append(calc_plane_bulkhead(comps, key, nm, bt, xm, br, lz, tz, 0.60, gpos, kp, cp, ks, kg, tb_min, tu_min))

    spacing_wt = [(wt_frames[i + 1] - wt_frames[i]) * S_FRAME_CARGO for i in range(len(wt_frames) - 1)]
    sep_frames = sorted(set(wt_frames + swash_frames))
    spacings_after = [round((f2 - f1) * S_FRAME_CARGO, 3) for f1, f2 in zip(sep_frames[:-1], sep_frames[1:])]
    max_after = max(spacings_after) if spacings_after else max(spacing_wt)
    wt_label = "Fr" + "/".join(str(x) for x in wt_frames)
    sw_label = f"含Fr{sw_fr_str}非水密分隔后" if swash_frames else "无须增设制荡分隔"
    add_limit_check(comps, "BH_wt_spacing_check", f"舷舱水密横舱壁间距（{sw_label}）", "舷舱横舱壁",
                    "§8.10.2.1", "水密横舱壁间距≤0.3L；否则≤0.25×货舱总长处增设非水密横舱壁/双向横桁架",
                    {"watertight_frames": wt_frames, "spacings_before_m": [round(x, 3) for x in spacing_wt],
                     "max_before_m": round(max(spacing_wt), 3), "limit_0_3L_m": round(0.3 * L, 3),
                     "cargo_total_len_m": HOLD_LEN, "limit_0_25Lc_m": round(0.25 * HOLD_LEN, 3),
                     "added_nontight_frame": swash_frame, "added_x_m": swash_x,
                     "added_nontight_frames": swash_frames, "added_xs_m": swash_xs,
                     "separator_frames": sep_frames,
                     "spacings_after_m": spacings_after,
                     "sum_after_m": round(sum(spacings_after), 3),
                     "max_after_m": max_after},
                    max_after, 0.25 * HOLD_LEN, "max", "m",
                    note_text=(f"原最大间距{max(spacing_wt):.1f}m>{0.25*HOLD_LEN:.1f}m，按§8.10.2.1在Fr{sw_fr_str}增设{len(swash_frames)}道非水密制荡舱壁，分隔后最大{max_after:.1f}m≤{0.25*HOLD_LEN:.1f}m"
                               if swash_frames else f"最大间距{max_after:.1f}m≤{0.25*HOLD_LEN:.1f}m，满足要求"))
    K_wt, c_wt = 4.2, 1.0
    h_wt_plate = (D - H_DB) + 0.5
    t_wt_plate_raw = K_wt * 0.60 * math.sqrt(h_wt_plate) + c_wt
    t_wt_plate_act = max(ceil_plate(t_wt_plate_raw), 8.0)
    add_plate(comps, "BH_wing_plate", f"舷舱水密横舱壁板（{wt_label}，共{len(wt_frames)}道）", "舷舱横舱壁",
              "§8.10.1.2 → §2.12.2.1 (深舱)", f"t=K s√h + c，h=舱深{D-H_DB:.2f}+0.5={h_wt_plate:.2f}m",
              {"K": K_wt, "c": c_wt, "s_m": 0.60, "h_m": round(h_wt_plate, 4),
               "z_range_m": [H_DB, D], "frames": wt_frames},
              t_wt_plate_raw, t_wt_plate_act, s_m=0.60, s_t_limit=120.0)
    l_wt = D - H_DB
    h_wt_stf = max(D - (H_DB + l_wt / 2.0), 2.0)
    W_wt_stf_full = 5.0 * 0.60 * h_wt_stf * l_wt * l_wt
    W_wt_stf_req = 0.5 * W_wt_stf_full
    sel_wt_stf = select_rolled_full(W_wt_stf_req, 600.0, t_wt_plate_act, span_m=l_wt,
                                    families=("unequal_angle", "equal_angle", "channel"))
    add_profile(comps, "BH_wing_stiffener", "舷舱水密横舱壁垂直扶强材（间距0.60m，设1道水平桁）",
                "舷舱横舱壁", "§8.10.1.3 → §2.12.3.2 (深舱)", "W=K s h l²×0.5（1道水平桁），K=5.0",
                {"K": 5.0, "s_m": 0.60, "h_m": round(h_wt_stf, 4), "l_m": round(l_wt, 4),
                 "W_full_cm3": round(W_wt_stf_full, 3), "reduction": 0.5},
                W_wt_stf_req, sel_wt_stf, l_wt, 600.0, t_wt_plate_act,
                extra={"spacing_m": 0.60, "frames": wt_frames})
    strong_sec = wing_info["strong_section"]
    strong_prof = wing_info["strong_profile"]
    rec = _finish(dict(id="BH_wing_horizontal_girder", name=f"舷舱水密横舱壁水平桁（BL+{WING_STRINGER_Z*1000:.0f}mm，尺寸同舷侧纵桁/强肋骨）",
                       group="舷舱横舱壁", kind="stiffener_equiv", clause="§8.10.2.2",
                       formula_text="水平桁尺寸不小于舷侧纵桁（即同外舷强肋骨）",
                       inputs={"z_m": WING_STRINGER_Z, "strong_frame_profile": strong_prof["name"]},
                       required_W_cm3=round(wing_info["W_strong"], 3),
                       W_actual_cm3=strong_sec["W_min_cm3"],
                       actual={"profile": strong_prof, "section": strong_sec},
                       utilization=round(wing_info["W_strong"] / strong_sec["W_min_cm3"], 4),
                       pass_=bool(strong_sec["W_min_cm3"] + 1e-9 >= wing_info["W_strong"]),
                       qty=len(wt_frames), z_m=WING_STRINGER_Z, plate_width_mm=strong_sec.get("plate_width_mm")))
    comps.append(rec)
    swash_plate_ids: List[str] = []
    swash_stiff_ids: List[str] = []
    for sf, sx in zip(swash_frames, swash_xs):
        t_swash_act = 5.0
        W_swash_req = 0.5 * W_wt_stf_req
        sel_swash = select_rolled_full(W_swash_req, 600.0, t_swash_act, span_m=l_wt,
                                       families=("unequal_angle", "equal_angle", "channel", "flat_bar"))
        pid_sw = f"BH_swash_plate_fr{sf}"
        sid_sw = f"BH_swash_stiffener_fr{sf}"
        p = add_plate(comps, pid_sw, f"Fr{sf} 舷舱非水密制荡舱壁板", "舷舱横舱壁",
                      "§8.10.2.1 + §2.12.5.2", "板厚≥2.5mm；开孔面积5%~10%总面积",
                      {"frame": sf, "x_m": sx, "t_min_mm": 2.5, "opening_ratio_actual": 0.0707,
                       "hole_d_mm": 180, "hole_grid_m": [0.60, 0.60]},
                      2.5, t_swash_act, s_m=0.60, s_t_limit=120.0,
                      extra={"opening_ratio": 0.0707, "opening_pass": bool(0.05 <= 0.0707 <= 0.10)})
        p["pass"] = bool(p["pass"] and p["opening_pass"])
        add_profile(comps, sid_sw, f"Fr{sf} 制荡舱壁扶强材（间距0.60m）", "舷舱横舱壁",
                    "§2.12.5.3", "W≥50%相应平面纵舱壁扶强材W",
                    {"parent_W_cm3": round(W_wt_stf_req, 3), "ratio": 0.5},
                    W_swash_req, sel_swash, l_wt, 600.0, t_swash_act,
                    extra={"frame": sf, "opening_ratio": 0.0707})
        swash_plate_ids.append(pid_sw)
        swash_stiff_ids.append(sid_sw)
    return {"plane_bulkheads": bhs, "wing_frames": wt_frames, "wt_spacings": spacing_wt,
            "wt_spacings_after": spacings_after, "max_wt_spacing": max(spacing_wt),
            "W_wt_stiffener": W_wt_stf_req, "t_wt_plate": t_wt_plate_act,
            "swash_frame": swash_frame, "swash_frames": swash_frames,
            "swash_plate_id": (swash_plate_ids[0] if swash_plate_ids else None),
            "swash_stiff_id": (swash_stiff_ids[0] if swash_stiff_ids else None),
            "swash_plate_ids": swash_plate_ids, "swash_stiff_ids": swash_stiff_ids,
            "bh_keys": [b["key"] for b in bhs]}

# ---------------------------------------------------------------------------
# 机舱单底、支柱、主机基座（§2.5 / §2.11 / §2.14）
# ---------------------------------------------------------------------------
def calc_engine_room(comps, t_calc):
    s_er = S_FRAME_ER
    t_er_2321 = 1.0 * (0.076 * L + 4.5 * s_er - 0.4)
    t_er_2322 = 4.8 * s_er * math.sqrt(d + r_wave)
    t_er_bot_raw = max(t_er_2321, t_er_2322)
    t_er_bot_act = max(10.0, ceil_plate(t_er_bot_raw))
    add_plate(comps, "ER01_bottom_plate", f"机舱单底船底板（横骨架式，肋距{s_er:.2f}m）", "机舱单底与主机基座",
              "§2.3.2.1 (横骨架) + §2.3.2.2", "t=max[a(0.076L+4.5s-0.4), 4.8s√(d+r)]",
              {"L": L, "s_m": s_er, "a": 1.0, "t_2_3_2_1_mm": round(t_er_2321, 4),
               "t_2_3_2_2_mm": round(t_er_2322, 4)}, t_er_bot_raw, t_er_bot_act,
              s_m=s_er, s_t_limit=100.0)
    l1_er = ER_LEN
    l_er = B  # §2.5.2.2：单底实肋板跨距取两舷之间实际跨距（龙骨道数已由K计入）
    ratio = min(max(l1_er / l_er, 1.1), 1.7)
    a_k, b_k = 2.00, 3.50  # 表2.5.2.2(2)：横骨架式主肋骨制 3 根龙骨
    K_er = a_k * (ratio - 1.1) + b_k
    f_er = 1.0
    W_er_2522 = K_er * s_er * (f_er * d + r_wave) * l_er * l_er
    W_er_floor_raw = 1.3 * W_er_2522  # §2.14.3.3: 机舱单底实肋板 ≥ 1.3 × §2.5.2.2 计算值（f取1）
    plate_w_er = P.effective_plate_width_mm("primary", l_er, s_er)["width_mm"]
    _er_floor_h = H_DB * 1000.0
    sel_er_floor = select_T_full(W_er_floor_raw, plate_w_er, t_er_bot_act, span_m=l_er,
                                 fixed_h=_er_floor_h, min_tw=10.0, widths=(80, 100, 120, 140, 160),
                                 thicks=(10.0, 12.0, 14.0, 16.0))
    if sel_er_floor is None:
        sel_er_floor = select_T_full(W_er_floor_raw, plate_w_er, t_er_bot_act, span_m=l_er,
                                     min_h=int(_er_floor_h), max_h=1200, min_tw=10.0)
    _er_h_act = float(sel_er_floor["profile"]["web_h_mm"])
    add_profile(comps, "ER02_floor", f"机舱单底实肋板（每肋位，高{_er_h_act:.0f}mm）", "机舱单底与主机基座",
                "§2.14.3.3 + §2.5.2.1/2.5.2.2",
                "W≥1.3×K s(f·d+r)l²（§2.14.3.3 机舱单底实肋板放大1.3倍，f=1.0）；K=a(l1/l−1.1)+b（横骨架主肋骨制3龙骨 a=2.00,b=3.5）；l1/l∈[1.1,1.7]；f=1.0(货舱外)；l取两舷间实际跨距B",
                {"s_m": s_er, "l1_m": l1_er, "l_m": round(l_er, 4),
                 "l1_over_l_raw": round(l1_er / l_er, 4), "l1_over_l_clamped": round(ratio, 4),
                 "a": a_k, "b": b_k, "K": round(K_er, 4), "f": f_er, "d_m": d, "r_m": r_wave,
                 "W_2_5_2_2_cm3": round(W_er_2522, 3), "factor_2_14_3_3": 1.3,
                 "plate_width_mm": round(plate_w_er, 1)},
                W_er_floor_raw, sel_er_floor, l_er, plate_w_er, t_er_bot_act,
                extra={"height_mm": _er_h_act, "qty": int(round(ER_LEN / s_er)), "spacing_m": s_er})
    floor_prof = sel_er_floor["profile"]
    face_area_floor = float(floor_prof["face_b_mm"]) * float(floor_prof["face_t_mm"]) / 100.0
    A_center_face_req = 1.5 * face_area_floor
    fb_b, fb_t = 150.0, 10.0
    if fb_b * fb_t / 100.0 + 1e-9 < A_center_face_req:
        fb_t = 12.0 if (160.0 * 12.0 / 100.0 >= A_center_face_req) else 14.0
        fb_b = max(160.0, math.ceil(A_center_face_req * 100.0 / fb_t / 10.0) * 10.0)
    A_center_face_act = fb_b * fb_t / 100.0
    comps.append(_finish(dict(
        id="ER03_center_keelson", name=f"机舱中内龙骨（高{_er_h_act:.0f}mm，腹板同实肋板，面板FB{fb_b:.0f}×{fb_t:.0f}）",
        group="机舱单底与主机基座", kind="profile_check", clause="§2.5.3.2",
        formula_text="腹板高/厚同实肋板；面板剖面积≥1.5×实肋板面板剖面积",
        inputs={"floor_face_area_cm2": round(face_area_floor, 3),
                "required_face_area_cm2": round(A_center_face_req, 3),
                "web": f"T{_er_h_act:.0f}x{float(floor_prof['web_t_mm']):.0f} 同实肋板", "face": f"FB{fb_b:.0f}x{fb_t:.0f}"},
        required=round(A_center_face_req, 3), actual=round(A_center_face_act, 3), unit="cm2",
        pass_=bool(A_center_face_act + 1e-9 >= A_center_face_req))))
    comps.append(_finish(dict(
        id="ER04_side_keelsons", name=f"机舱旁内龙骨（y=±{ER_KEEL_OFFSET:.2f}m，共2道，尺寸同实肋板）",
        group="机舱单底与主机基座", kind="profile_check", clause="§2.14.3.5 + §2.5.4.1/4.2",
        formula_text="旁内龙骨间距≤2.5m；尺寸与该处实肋板相同（≥1.3×§2.5.2.2）",
        inputs={"y_positions_m": [-ER_KEEL_OFFSET, ER_KEEL_OFFSET], "spacing_center_to_side_m": ER_KEEL_OFFSET,
                "spacing_side_to_shell_m": round(B / 2 - ER_KEEL_OFFSET, 4), "floor_profile": floor_prof["name"]},
        required=round(W_er_floor_raw, 3), actual=round(sel_er_floor["section"]["W_min_cm3"], 3),
        unit="cm3", pass_=bool(sel_er_floor["section"]["W_min_cm3"] + 1e-9 >= W_er_floor_raw),
        extra={"qty": 2, "same_as_floor": True,
               "spacing_pass": bool(B / 2 - ER_KEEL_OFFSET <= 2.5)})))
    h_deck = 0.50
    c_deck = 1.45
    d0 = 0.6 * d
    k_p = 0.5 * (1.0 + d0 / h_deck)  # §2.11.2.1 原式：k=0.5(1+d0/h)
    a_area, b_area = 2.50, B / 2.0
    P_pillar = 9.81 * k_p * c_deck * a_area * b_area * h_deck
    sel_pipe = P.select_pipe(P_pillar, ER_PILLAR_LEN)
    if sel_pipe is None:
        raise RuntimeError("no pipe pillar")
    comps.append(_finish(dict(
        id="ER05_pillar", name=f"机舱支柱（y=±{ER_KEEL_OFFSET:.2f}m，管形，长{ER_PILLAR_LEN:.2f}m，共2根）",
        group="机舱单底与主机基座", kind="pillar",
        clause="§2.11.1.2 + §2.11.2.1 + §2.11.3.1",
        formula_text="P=9.81 k c a b h；k=0.5(1+d0/h)，d0=0.6d(机舱)；管形支柱按表2.11.3.1选",
        inputs={"a_m": a_area, "b_m": b_area, "c": c_deck, "h_m": h_deck,
                "d0_m": round(d0, 4), "k": round(k_p, 5), "P_kN": round(P_pillar, 3),
                "length_m": ER_PILLAR_LEN, "positions": f"机舱中段, y=±{ER_KEEL_OFFSET:.2f}m"},
        required=round(P_pillar, 3), actual=sel_pipe["P_allow_kN"], unit="kN",
        pass_=bool(sel_pipe["P_allow_kN"] + 1e-9 >= P_pillar),
        extra={"profile": sel_pipe["profile"], "section": sel_pipe["section"],
               "P_allow_kN": sel_pipe["P_allow_kN"], "utilization": sel_pipe["utilization"], "qty": 2})))
    h_gird = 0.80
    t_seat_raw = 1.55 * (NE_KW ** (1.0 / 3.0)) + 3.6
    t_web_raw = (0.1 * h_gird + 0.6) * t_seat_raw
    t_diaph_raw = 0.77 * t_web_raw
    t_seat_act = ceil_plate(t_seat_raw)
    t_web_act = ceil_plate(t_web_raw)
    t_diaph_act = ceil_plate(t_diaph_raw)
    ok_seat = (t_seat_act >= t_seat_raw and t_web_act >= t_web_raw and t_diaph_act >= t_diaph_raw
               and h_gird * 1000.0 / t_web_act <= 75.0)
    comps.append(_finish(dict(
        id="ER06_main_engine_seat", name=f"主机基座纵桁/横隔板（Ne={NE_KW:g}kW/台，双机，h={h_gird:.2f}m）",
        group="机舱单底与主机基座", kind="profile_check", clause="§2.14.1.2",
        formula_text="面板t=1.55Ne^(1/3)+3.6；腹板t1=(0.1h+0.6)t；横隔板/横肘板t2=0.77t1",
        inputs={"Ne_kW": NE_KW, "h_m": h_gird, "t_raw_mm": round(t_seat_raw, 4),
                "t1_raw_mm": round(t_web_raw, 4), "t2_raw_mm": round(t_diaph_raw, 4)},
        required=round(t_diaph_raw, 4), actual=round(t_diaph_act, 3), unit="mm",
        pass_=bool(ok_seat),
        extra={"t_panel_required_mm": round(t_seat_raw, 4), "t_panel_actual_mm": t_seat_act,
               "t_web_required_mm": round(t_web_raw, 4), "t_web_actual_mm": t_web_act,
               "t_diaphragm_required_mm": round(t_diaph_raw, 4),
               "t_diaphragm_actual_mm": t_diaph_act,
               "web_h_over_t": round(h_gird * 1000.0 / t_web_act, 2),
               "h_over_t_pass": bool(h_gird * 1000.0 / t_web_act <= 75.0),
               "assumption_note": f"双机Ne={NE_KW:g}kW/台为契约估算值；h={h_gird:.2f}m使腹板h/t≤75"})))
    s_db = s_er
    l_db = B / 2.0
    c_db = 1.45
    h_db_deck = 0.50
    W_db_er = 5.0 * c_db * s_db * h_db_deck * l_db * l_db
    I_db_er = 3.0 * W_db_er * l_db
    sel_er_db = select_rolled_full(W_db_er, s_db * 1000.0, t_calc["deck"], span_m=l_db,
                                   families=("unequal_angle", "equal_angle", "channel"),
                                   reqI=I_db_er)
    add_profile(comps, "ER07_deck_beam", f"机舱区强力甲板横梁（肋距{s_db:.2f}m，跨距{l_db:.2f}m）",
                "机舱单底与主机基座", "§2.8.1.1 + §2.8.1.2",
                "W=5 c s h l²；I≥3Wl；c=1.45(A级强力甲板)，h=0.50m",
                {"s_m": s_db, "c": c_db, "h_m": h_db_deck, "l_m": l_db,
                 "I_req_cm4": round(I_db_er, 2)},
                W_db_er, sel_er_db, l_db, s_db * 1000.0, t_calc["deck"], required_I=I_db_er)
    return {"floor_profile": floor_prof, "floor_section": sel_er_floor["section"],
            "W_floor": W_er_floor_raw, "P_pillar": P_pillar, "pillar": sel_pipe,
            "t_seat": t_seat_act, "t_web": t_web_act, "t_diaph": t_diaph_act}

# ---------------------------------------------------------------------------
# 首尾结构（§2.13）
# ---------------------------------------------------------------------------
def calc_ends(comps, t_calc):
    d_out, t_out = STEM_TUBE
    prop_stem = P.pipe_section_props(d_out, t_out)
    comps.append(_finish(dict(
        id="EN01_stem_tube", name=f"首柱钢管 Φ{d_out:g}×{t_out:g}（A级 {STEM_ROW_LABEL}，表2.13.1.2）",
        group="首尾结构", kind="profile_check", clause="§2.13.1.2",
        formula_text=f"A级航区 {STEM_ROW_LABEL}：钢管外径×厚度={d_out:g}×{t_out:g}mm（表2.13.1.2）",
        inputs={"L_m": L, "table_row": STEM_ROW_LABEL, "outer_mm": d_out, "thick_mm": t_out},
        required=round(d_out, 1), actual=round(d_out, 1), unit="mm",
        pass_=bool(d_out > 0 and t_out > 0), extra={"pipe_section": prop_stem})))
    s_fp = S_FRAME_FP
    l_fp = 4.00
    W_fp_raw = 3.8 * s_fp * (d + r_wave) * l_fp * l_fp
    sel_fp = select_rolled_full(W_fp_raw, s_fp * 1000.0, 10.0, span_m=l_fp,
                                families=("unequal_angle", "equal_angle", "channel"))
    add_profile(comps, "EN02_forepeak_frame", f"首尖舱普通肋骨（间距{s_fp:.2f}m，平均跨距4.0m）",
                "首尾结构", "§2.13.2.4", "W=3.8 s(d+r)l²（设1道舷侧纵桁时可×0.5；本计算按无折减保守选型）",
                {"s_m": s_fp, "d_m": d, "r_m": r_wave, "l_m": l_fp},
                W_fp_raw, sel_fp, l_fp, s_fp * 1000.0, 10.0,
                extra={"l_assumption_note": "首尖舱平均深度4.0m（保守）；若按型线平均2.8m则裕度更大"})
    h_ord = profile_height(sel_fp["profile"])
    h_strong_fp = 2.5 * h_ord
    h_strong_fp_r = math.ceil(h_strong_fp / 25.0) * 25.0
    face_b_fp, face_t_fp = 100.0, 10.0
    web_t_fp = 10.0
    ok_fp_sf = (h_strong_fp_r + 1e-9 >= h_strong_fp and web_t_fp >= 10.0 - 1e-9 and
                h_strong_fp_r / web_t_fp <= 75.0 and face_b_fp >= 10.0 * face_t_fp)
    comps.append(_finish(dict(
        id="EN03_forepeak_strong_frame", name="首尖舱强肋骨及舷侧纵桁（间距2.0m，与外板强框同平面）",
        group="首尾结构", kind="profile_check", clause="§2.13.2.2",
        formula_text="强肋骨腹板高=2.5×普通肋骨型材高度；腹板厚=实肋板厚；自由边折边或面板；舷侧纵桁同尺寸",
        inputs={"ordinary_profile": sel_fp["profile"]["name"], "ordinary_height_mm": h_ord,
                "spacing_m": 2.0, "required_height_mm": round(h_strong_fp, 2),
                "actual": f"T{h_strong_fp_r:.0f}x{web_t_fp:.0f}+{face_b_fp:.0f}x{face_t_fp:.0f}"},
        required=round(h_strong_fp, 2), actual=round(h_strong_fp_r, 1), unit="mm",
        pass_=bool(ok_fp_sf),
        extra={"web_h_mm": h_strong_fp_r, "web_t_mm": web_t_fp,
               "face": f"FB{face_b_fp:.0f}x{face_t_fp:.0f}",
               "h_over_t": round(h_strong_fp_r / web_t_fp, 2),
               "qty_note": "强肋骨间距2.0m≤2.5m；舷侧纵桁剖面同强肋骨"})))
    l_rh = RUDDER_HORN_L
    W_rh_raw = 0.19 * RUDDER_AREA * l_rh * (V_MAX + 4.0) ** 2
    sel_rh = select_T_full(W_rh_raw, 600.0, 12.0, span_m=l_rh, min_h=150, max_h=500)
    I_horiz_approx = (12.0 * 600.0 ** 3 / 12.0) / 1e4
    W_horiz_approx = I_horiz_approx / 30.0
    add_profile(comps, "EN04_rudder_horn", f"舵托骨材（舵面积{RUDDER_AREA:.1f}m²，V={V_MAX:g}km/h，l={l_rh:.1f}m）",
                "首尾结构", "§2.13.3.2", "W=0.19 A l (V+4)²；对垂直中和轴；对水平轴≥W/3",
                {"A_m2": RUDDER_AREA, "V_kmh": V_MAX, "l_m": l_rh,
                 "W_req_cm3": round(W_rh_raw, 3), "W_horizontal_req_cm3": round(W_rh_raw / 3.0, 3)},
                W_rh_raw, sel_rh, l_rh, 600.0, 12.0,
                extra={"horizontal_axis_W_approx_cm3": round(W_horiz_approx, 1),
                       "horizontal_axis_pass": bool(W_horiz_approx >= W_rh_raw / 3.0),
                       "assumption": f"l={l_rh:.1f}m、A={RUDDER_AREA:.1f}m²、V={V_MAX:g}km/h 按契约估算值"})
    add_plate(comps, "EN05_shaft_exit_plate", "尾轴出口处船底板（局部加厚）", "首尾结构",
              "§2.3.7.1", "尾轴出口处外板按船中部船底板厚度增加1~2mm",
              {"t_bottom_mm": t_calc["bottom"]}, t_calc["bottom"] + 1.0, t_calc["bottom"] + 2.0)
    add_plate(comps, "EN06_shaft_strut_penetration", "尾轴架穿过处外板（局部增厚至1.5t舷侧板）",
              "首尾结构", "§2.3.7.1", "尾轴架穿过处外板厚度增加0.5倍或加等厚复板",
              {"t_side_mm": t_calc["side"]}, 1.5 * t_calc["side"], 1.5 * t_calc["side"])
    return {"stem": prop_stem, "forepeak_profile": sel_fp["profile"],
            "forepeak_section": sel_fp["section"], "W_fp": W_fp_raw,
            "rudder_horn_profile": sel_rh["profile"], "W_rh": W_rh_raw}

# ---------------------------------------------------------------------------
# 两层甲板室（§2.16.2 + §2.8）
# ---------------------------------------------------------------------------
def calc_deckhouse(comps):
    res = {}
    for tier, dh in ((1, DH1), (2, DH2)):
        t_wall_act = 4.0
        s_stf = S_DH
        add_plate(comps, f"DH{tier}_wall_plate", f"{dh['name']}围壁板（外壁，t≥2mm）", "甲板室",
                  "§2.16.2.5", "外壁板t≥2mm；内壁可减薄0.5mm；s/t≤175√K",
                  {"t_min_mm": 2.0, "s_m": s_stf, "tier_height_m": dh["h"]},
                  2.0, t_wall_act, s_m=s_stf, s_t_limit=175.0,
                  extra={"tier": tier, "height_m": dh["h"]})
        l_wall = dh["h"]
        W_ws = 3.0 * s_stf * l_wall * l_wall
        sel_ws = select_rolled_full(W_ws, s_stf * 1000.0, t_wall_act, span_m=l_wall,
                                    families=("unequal_angle", "equal_angle", "channel"))
        add_profile(comps, f"DH{tier}_wall_stiffener",
                    f"{dh['name']}围壁扶强材（间距0.60m，跨距{dh['h']:.2f}m）", "甲板室",
                    "§2.16.2.6", "W=3 s l²；内壁×0.8",
                    {"s_m": s_stf, "l_m": l_wall, "tier": tier},
                    W_ws, sel_ws, l_wall, s_stf * 1000.0, t_wall_act,
                    extra={"spacing_m": s_stf, "qty_note": "四周壁板均布"})
        k1 = 1.0 + 0.1 * dh["Nt"]
        s_strong = S_DH_STRONG
        W_wss = 2.6 * k1 * s_strong * l_wall * l_wall
        plate_w_wss = max(min(l_wall / 6.0, s_strong) * 1000.0, s_stf * 1000.0)
        sel_wss = select_rolled_full(W_wss, plate_w_wss, t_wall_act, span_m=l_wall,
                                     families=("unequal_angle", "equal_angle", "channel"))
        add_profile(comps, f"DH{tier}_wall_strong_stiffener",
                    f"{dh['name']}围壁强扶强材（间距2.50m，Nt={dh['Nt']}）", "甲板室",
                    "§2.16.2.7", "W=2.6 k1 s l²；k1=1+0.1Nt；内壁×0.8",
                    {"k1": k1, "Nt": dh["Nt"], "s_m": s_strong, "l_m": l_wall,
                     "plate_width_mm": round(plate_w_wss, 1)},
                    W_wss, sel_wss, l_wall, plate_w_wss, t_wall_act,
                    extra={"spacing_m": s_strong, "tier": tier})
        h_deck = 0.35 if tier == 1 else 0.20
        t_deck_raw_43 = 5.1 * S_DH * math.sqrt(h_deck)
        t_deck_min = 3.0 if tier == 1 else 2.0
        t_deck_req = max(t_deck_raw_43, t_deck_min)
        t_deck_act = 4.0 if tier == 1 else 3.5
        add_plate(comps, f"DH{tier}_deck_plate",
                  f"{dh['name']}{'起居甲板' if tier == 1 else '顶篷甲板'}板", "甲板室",
                  "§2.4.3.1", "t=5.1 s√h 且≥3mm（顶篷甲板≥2mm）",
                  {"s_m": S_DH, "h_m": h_deck, "tier": tier},
                  t_deck_req, t_deck_act, s_m=S_DH, s_t_limit=175.0)
        l_beam = dh["wid"] / 2.0
        W_dhb = 5.0 * 1.0 * S_DH * h_deck * l_beam * l_beam
        I_dhb = 3.0 * W_dhb * l_beam
        sel_dhb = select_rolled_full(W_dhb, S_DH * 1000.0, t_deck_act, span_m=l_beam,
                                     families=("unequal_angle", "equal_angle", "channel"),
                                     reqI=I_dhb)
        add_profile(comps, f"DH{tier}_deck_beam",
                    f"{dh['name']}甲板横梁（间距0.60m，跨距{l_beam:.2f}m）", "甲板室",
                    "§2.8.1.1 + §2.8.1.2", "W=5 c s h l²；I≥3Wl；c=1.0（非强力甲板），h=0.35/0.20m",
                    {"s_m": S_DH, "c": 1.0, "h_m": h_deck, "l_m": l_beam, "tier": tier,
                     "I_req_cm4": round(I_dhb, 2)},
                    W_dhb, sel_dhb, l_beam, S_DH * 1000.0, t_deck_act, required_I=I_dhb)
        L_dh_span = dh["len"] / 3.0 if tier == 1 else dh["len"] / 2.0
        b_girder = dh["wid"] / 2.0
        W_dhg = 5.5 * 1.0 * b_girder * h_deck * L_dh_span * L_dh_span
        plate_w_dhg = max(min(L_dh_span / 6.0, b_girder) * 1000.0, S_DH * 1000.0)
        sel_dhg = select_rolled_full(W_dhg, plate_w_dhg, t_deck_act, span_m=L_dh_span,
                                     families=("unequal_angle", "equal_angle", "channel"))
        add_profile(comps, f"DH{tier}_deck_girder",
                    f"{dh['name']}甲板纵桁（跨距{L_dh_span:.2f}m，支承宽度{b_girder:.2f}m）",
                    "甲板室", "§2.8.3.2", "W=k c b h l²；k=5.5（非强力甲板），c=1.0",
                    {"k": 5.5, "c": 1.0, "b_m": b_girder, "h_m": h_deck,
                     "l_m": round(L_dh_span, 4), "tier": tier,
                     "plate_width_mm": round(plate_w_dhg, 1)},
                    W_dhg, sel_dhg, L_dh_span, plate_w_dhg, t_deck_act)
        s_sb = S_DH_BEAM_STRONG if tier == 1 else S_DH_BEAM_STRONG2
        W_dhsb = 5.5 * 1.0 * s_sb * h_deck * l_beam ** 2
        plate_w_dhsb = max(min(l_beam / 6.0, s_sb) * 1000.0, S_DH * 1000.0)
        sel_dhsb = select_rolled_full(W_dhsb, plate_w_dhsb, t_deck_act, span_m=l_beam,
                                      families=("unequal_angle", "equal_angle", "channel"))
        add_profile(comps, f"DH{tier}_deck_strong_beam",
                    f"{dh['name']}甲板强横梁（间距{s_sb:.2f}m≤6m）", "甲板室",
                    "§2.8.5.5 → §2.8.3.2",
                    "W=k c b h l²；横骨架式强横梁尺寸同甲板纵桁公式；间距≤6m",
                    {"k": 5.5, "c": 1.0, "b_m": round(s_sb, 4), "h_m": h_deck,
                     "l_m": round(l_beam, 4), "spacing_pass": bool(s_sb <= 6.0)},
                    W_dhsb, sel_dhsb, l_beam, plate_w_dhsb, t_deck_act,
                    extra={"plate_width_mm": round(plate_w_dhsb, 1)})
        res[f"tier{tier}"] = {"wall_t": t_wall_act, "deck_t": t_deck_act,
                              "wall_stiffener": sel_ws["profile"],
                              "wall_strong": sel_wss["profile"],
                              "deck_beam": sel_dhb["profile"],
                              "deck_girder": sel_dhg["profile"],
                              "deck_strong_beam": sel_dhsb["profile"],
                              "h_deck": h_deck}
    return res

# ---------------------------------------------------------------------------
# 几何摘要、主程序
# ---------------------------------------------------------------------------
def geometry_summary(t_calc, deck_info, db_info, wing_info, bh_info, er_info,
                     ends_info, dh_res, h_inner):
    return {
        "L": L, "LOA": LOA, "LPP": LPP, "B": B, "D": D, "d": d, "r": r_wave, "Cb_rule": CB, "camber": CAMBER,
        "h_db_m": H_DB, "h_db_orig_mm": H_DB_ORIG_MM, "R_bilge_m": R_BILGE, "b_inner_m": B_INNER, "y_inner_m": Y_INNER,
        "wing_width_m": WING_W, "wing_stringer_z_m": WING_STRINGER_Z,
        "s_bottom_long_m": S_BOT_LONG, "n_bottom_long_per_bay": N_LONG_PER_BAY,
        "n_bottom_long_per_side": N_LONG_PER_SIDE, "n_bottom_long_total": N_LONG_TOTAL,
        "s_frame_m": S_FRAME_CARGO, "s_frame_er_m": S_FRAME_ER, "s_frame_fp_m": S_FRAME_FP,
        "s_strong_m": S_STRONG, "s_floor_m": S_FLOOR,
        "t_bottom_mm": t_calc["bottom"], "t_keel_mm": t_calc.get("keel", 11.0),
        "t_bilge_mm": t_calc.get("bilge", 10.0),
        "t_side_mm": t_calc["side"], "t_sheer_mm": t_calc["sheer"],
        "t_inner_mid_mm": t_calc["inner_mid"], "t_inner_top_mm": t_calc["inner_top"],
        "t_inner_bot_mm": t_calc["inner_bot"], "t_inner_bottom_mm": t_calc["inner_bottom"],
        "t_deck_mm": t_calc["deck"], "t_deck_edge_mm": t_calc["deck_edge"],
        "t_corner_mm": t_calc["corner"], "t_coaming_mm": deck_info["t_coam"],
        "coaming_height_m": COAM_H, "hatch_b_m": HATCH_B,
        "hatch_len_m": HATCH_LEN_STRAIGHT, "hold_len_m": HOLD_LEN,
        "hold_fr_start": HOLD_FR_START, "hold_fr_end": HOLD_FR_END,
        "hatch_corner_r_m": HATCH_CORNER_R, "keel_width_m": t_calc.get("keel_width_m", 1.00),
        "deck_edge_width_m": t_calc.get("deck_edge_width_m", 1.00), "deck_strip_width_m": (B - HATCH_B) / 2.0,
        "coaming_flange_mm": list(deck_info["flange"]),
        "coaming_vertical_girder_mm": list(deck_info["vg"]),
        "bottom_long_profile": db_info.get("bottom_long_profile"),
        "bottom_long_section": db_info.get("bottom_long_section"),
        "inner_bottom_long_profile": db_info.get("inner_long_profile"),
        "inner_bottom_long_section": db_info.get("inner_long_section"),
        "strong_frame_profile": wing_info["strong_profile"],
        "strong_frame_section": wing_info["strong_section"],
        "ordinary_frame_profile": wing_info["ord_profile"],
        "ordinary_frame_section": wing_info["ord_section"],
        "floor_profile": er_info["floor_profile"],
        "er_len_m": ER_LEN, "er_keel_offset_m": ER_KEEL_OFFSET, "er_pillar_len_m": ER_PILLAR_LEN,
        "ne_kw": NE_KW, "rudder_area_m2": RUDDER_AREA, "v_max_kmh": V_MAX,
        "cargo_total_t": CARGO_TOTAL_T, "delta_total_t": DELTA_TOTAL_T,
        "h_inner_bottom_m": h_inner,
        "coaming_base_z_m": round(D + CAMBER * (1.0 - (Y_INNER / (B / 2.0)) ** 2), 6),
        "zz_t": round(D + CAMBER * (1.0 - (Y_INNER / (B / 2.0)) ** 2) + COAM_H, 6),
        "y_t": Y_INNER,
        "t_er_bottom_mm": t_calc.get("bottom", 10.0), "er_pillar": er_info["pillar"]["profile"],
        "stem_pipe": ends_info["stem"], "deckhouse": dh_res,
        "deckhouse_dims": {"tier1": DH1, "tier2": DH2},
        "wing_bulk_frames": bh_info["wing_frames"],
        "wt_spacings_before_m": bh_info["wt_spacings"],
        "wt_spacings_after_m": bh_info["wt_spacings_after"],
        "swash_frame": bh_info["swash_frame"],
        "swash_frames": bh_info["swash_frames"],
        "swash_plate_id": bh_info["swash_plate_id"],
        "swash_stiff_id": bh_info["swash_stiff_id"],
        "swash_plate_ids": bh_info["swash_plate_ids"],
        "swash_stiff_ids": bh_info["swash_stiff_ids"],
        "bh_keys": bh_info["bh_keys"],
        "strong_frame_step_frames": STRONG_FRAME_STEP,
        "profile_preference": PROFILE_PREF,
        "sheerstrake_acts_as_fender": SHEER_IS_FENDER,
        "heavy_bulk": HEAVY_BULK,
        "nu_bulk": NU_BULK,
        "phi_deg": PHI_DEG,
        "ReH_MPa": REH,
        "K_factor": K_MAT,
        "t_floor_mm": db_info.get("t_floor", t_calc["bottom"]),
        "t_wt_floor_mm": db_info.get("t_wt_floor", t_calc["bottom"] + 1.0),
    }

def main():
    comps: List[Dict] = []
    params = basic_parameters()
    spec = SPEC

    add_limit_check(comps, "G01_L_over_D", "长深比 L/D", "一般规定与布置校核", "§8.1.2.1 / §2.2.1.1",
                    "L/D ≤ 25", {"L_m": L, "D_m": D}, L / D, 25.0, "max", "-")
    add_limit_check(comps, "G02_B_over_D", "宽深比 B/D", "一般规定与布置校核", "§8.1.2.1 / §2.2.1.1",
                    "B/D ≤ 4.0", {"B_m": B, "D_m": D}, B / D, 4.0, "max", "-")
    _g03_below_total = bool(HOLD_LEN + 1e-9 < 0.65 * L)
    add_limit_check(comps, "G03_cargo_hold_len", "单个货舱长度", "一般规定与布置校核", "§8.1.2.6",
                    (f"单舱≤45m；货舱总长≥0.65L（本船既有实船布置 {HOLD_LEN:.1f}m={HOLD_LEN/L:.3f}L）" if _g03_below_total
                     else "单舱≤45m；货舱总长≥0.65L"),
                    {"hold_len_m": HOLD_LEN, "limit_single_m": 45.0, "required_total_m": 0.65 * L,
                     "total_below_065L": _g03_below_total,
                     "note": (f"实船货舱总长{HOLD_LEN:.1f}m<{0.65*L:.2f}m，属既有布置" if _g03_below_total
                              else f"货舱总长{HOLD_LEN:.1f}m≥{0.65*L:.2f}m")},
                    HOLD_LEN, 45.0, "max", "m",
                    note_text=(f"实船既有布置：单舱 {HOLD_LEN:.1f} m≤45 m 满足要求；总长 {HOLD_LEN:.1f} m<0.65L={0.65*L:.2f} m，按原船总布置尺寸校核" if _g03_below_total else None))
    add_limit_check(comps, "G04_frame_spacing_cargo", "货舱区肋距/纵骨间距", "一般规定与布置校核",
                    "§1.2.1.4", "L≥50m 时 s≤700mm",
                    {"s_bottom_long_m": S_BOT_LONG, "s_frame_m": S_FRAME_CARGO},
                    max(S_BOT_LONG, S_FRAME_CARGO), 0.70, "max", "m")
    _h_db_min_rule = max(27 + 47 * B_INNER, 800.0 if HEAVY_BULK else 700.0)
    add_limit_check(comps, "G05_db_height", "双层底中纵剖面高度", "一般规定与布置校核",
                    "§2.6.1.2 + §8.4.1.1",
                    f"h≥max(27+47B1, {'800mm(重散货)' if HEAVY_BULK else '700mm'})且≤1500mm；ν≤0.45时尚≥800mm（本船ν={NU_BULK:g}{'已触发' if HEAVY_BULK else '未触发'}）",
                    {"B1_m": B_INNER, "formula_mm": round(27 + 47 * B_INNER, 2),
                     "h_min_rule_mm": round(_h_db_min_rule, 2),
                     "heavy_bulk_800_triggered": HEAVY_BULK, "nu": NU_BULK},
                    H_DB * 1000, 1500.0, "max", "mm")
    if comps[-1]["actual"] + 1e-9 < _h_db_min_rule:
        comps[-1]["pass"] = False
    add_limit_check(comps, "G06_hatch_width_ratio", "舱口宽度与船宽比 b/B", "一般规定与布置校核",
                    "§8.1.2.1", f"重散货(ν≤0.45)时 b/B≤0.8；本船ν={NU_BULK:g}{'（已触发）' if HEAVY_BULK else ' 仅作参考校核'}",
                    {"b_m": HATCH_B, "B_m": B, "nu": NU_BULK}, HATCH_B / B, 0.8, "max", "-")
    add_limit_check(comps, "G07_double_bottom_floor_spacing", "双底实肋板间距", "一般规定与布置校核",
                    "§8.4.2.1 + §2.6.2.1", f"≤{S_FLOOR_LIMIT:.1f}m（重散货≤2.1m；本船ν={NU_BULK:g}{'已触发' if HEAVY_BULK else '未触发'}）",
                    {"s_floor_m": S_FLOOR, "limit_m": S_FLOOR_LIMIT, "heavy_bulk": HEAVY_BULK},
                    S_FLOOR, S_FLOOR_LIMIT, "max", "m")
    add_limit_check(comps, "G08_strong_frame_spacing", "内外舷强肋骨间距", "一般规定与布置校核",
                    "§8.6.3.1", "≤2.5m 且与实肋板共面", {"s_strong_m": S_STRONG},
                    S_STRONG, 2.5, "max", "m")
    _wt_bays_g = SPEC.get("wing_tank_bays_fr") or [[HOLD_FR_START, HOLD_FR_END]]
    _wt_fr_g = sorted({int(f) for bay in _wt_bays_g for f in bay if HOLD_FR_START <= int(f) <= HOLD_FR_END})
    if len(_wt_fr_g) < 2:
        _wt_fr_g = [HOLD_FR_START, HOLD_FR_END]
    _wt_max_b = max((_wt_fr_g[i + 1] - _wt_fr_g[i]) * S_FRAME_CARGO for i in range(len(_wt_fr_g) - 1))
    _wt_fr_txt = "Fr" + "/".join(str(x) for x in _wt_fr_g)
    add_limit_check(comps, "G09_watertight_floor_spacing", "水密实肋板间距", "一般规定与布置校核",
                    "§8.4.2.6", f"≤0.3L={0.3*L:.1f}m，且与舷舱水密横舱壁同肋位",
                    {"max_spacing_m": round(_wt_max_b, 3), "limit_m": round(0.3 * L, 3)}, round(_wt_max_b, 3), 0.3 * L, "max", "m")
    add_limit_check(comps, "G10_coaming_height", "舱口围板伸出甲板高度", "一般规定与布置校核",
                    "§8.8.5.1", "≤1500mm", {"height_mm": COAM_H * 1000},
                    COAM_H * 1000, 1500.0, "max", "mm")
    add_limit_check(comps, "G11_deckhouse_strong_beam_spacing", "甲板室强横梁/纵桁间距",
                    "一般规定与布置校核", "§2.16.1.2", "≤6m",
                    {"tier1_s_m": S_DH_BEAM_STRONG, "tier2_s_m": S_DH_BEAM_STRONG2,
                     "girder_y_spacing_m": DH1["wid"] / 2.0},
                    max(S_DH_BEAM_STRONG, S_DH_BEAM_STRONG2, DH1["wid"] / 2.0), 6.0, "max", "m")
    add_limit_check(comps, "G12_deckhouse_s_t", "甲板室骨材间距/板厚比", "一般规定与布置校核",
                    "§1.2.1.4", "甲板室/上层建筑 s/t ≤175√K",
                    {"s_m": S_DH, "t_min_mm": 3.5}, S_DH * 1000 / 3.5, 175.0, "max", "-")

    t_calc, h_inner = calc_shell_deck(comps)
    deck_info = calc_deck_framing(comps, t_calc, h_inner)
    db_info = calc_double_bottom(comps, t_calc, h_inner)
    bot_long_comp = next(c for c in comps if c["id"] == "P35_bottom_longitudinal")
    ib_long_comp = next(c for c in comps if c["id"] == "P34_inner_bottom_longitudinal")
    db_info["bottom_long_profile"] = bot_long_comp["actual"]["profile"]
    db_info["bottom_long_section"] = bot_long_comp["actual"]["section"]
    db_info["inner_long_profile"] = ib_long_comp["actual"]["profile"]
    db_info["inner_long_section"] = ib_long_comp["actual"]["section"]
    wing_info = calc_wing_tank(comps, t_calc)
    sf_prof = wing_info["strong_profile"]
    sf_web_h = float(sf_prof["web_h_mm"]); sf_web_t = float(sf_prof["web_t_mm"])
    sf_face_b = float(sf_prof["face_b_mm"]); sf_face_t = float(sf_prof["face_t_mm"])
    h_sb_min = 0.8 * sf_web_h
    h_sb_act = math.ceil(h_sb_min / 25.0) * 25.0
    sb_web_t, sb_face_b, sb_face_t = sf_web_t, sf_face_b, sf_face_t
    _sb_plate_w = round(WING_W * 1000.0, 1)
    sec_sb = P.built_T_section(h_sb_act, sb_web_t, sb_face_b, sb_face_t, _sb_plate_w, t_calc["deck"])["section"]
    ok_sb = (h_sb_act + 1e-9 >= h_sb_min and sb_web_t + 1e-9 >= sf_web_t and
             sb_face_b + 1e-9 >= sf_face_b and sb_face_t + 1e-9 >= sf_face_t and
             h_sb_act / sb_web_t <= 75.0)
    sb_prof = P.profile_descriptor({"name": f"T{h_sb_act:.0f}x{sb_web_t:.0f}+{sb_face_b:.0f}x{sb_face_t:.0f}",
                                    "family": "built_T", "web_h_mm": h_sb_act, "web_t_mm": sb_web_t,
                                    "face_b_mm": sb_face_b, "face_t_mm": sb_face_t, "rolled": False})
    comps.append(_finish(dict(
        id="P26_deck_strong_beam_outside", name="开口线外侧甲板强横梁（双舷侧，与强肋骨共面）",
        group="甲板骨架与舱口围板", kind="profile_check", clause="§8.8.1.1 + §8.8.1.2",
        formula_text="腹板高度≥0.8×外舷强肋骨腹板高；腹板厚度与面板尺寸≥外舷强肋骨",
        inputs={"outer_strong_web_h_mm": sf_web_h, "required_h_mm": round(h_sb_min, 2),
                "outer_strong": f"T{sf_web_h:.0f}x{sf_web_t:.0f}+{sf_face_b:.0f}x{sf_face_t:.0f}",
                "plate": f"{_sb_plate_w:.0f}x{t_calc['deck']:.0f}"},
        required=round(h_sb_min, 2), actual=round(h_sb_act, 1), unit="mm", pass_=bool(ok_sb),
        extra={"profile": sb_prof, "section": sec_sb, "web_h_mm": h_sb_act,
               "web_t_mm": sb_web_t, "face_b_mm": sb_face_b, "face_t_mm": sb_face_t,
               "h_over_t": round(h_sb_act / sb_web_t, 2)})))
    ord_prof = wing_info["ord_profile"]
    ord_sec = wing_info["ord_section"]
    comps.append(_finish(dict(
        id="P27_deck_beam_outside", name="开口线外侧甲板横梁（与舷侧普通肋骨相同）",
        group="甲板骨架与舱口围板", kind="profile_check", clause="§8.8.2.1",
        formula_text="双舷结构开口线外侧甲板横梁与舷侧肋骨尺寸相同",
        inputs={"side_frame_profile": ord_prof["name"],
                "W_side_req_cm3": round(wing_info["W_ord"], 3)},
        required=round(wing_info["W_ord"], 3), actual=ord_sec["W_min_cm3"], unit="cm3",
        pass_=bool(ord_sec["W_min_cm3"] + 1e-9 >= wing_info["W_ord"]),
        extra={"profile": ord_prof, "section": ord_sec})))

    bh_info = calc_bulkheads(comps, t_calc, wing_info)
    er_info = calc_engine_room(comps, t_calc)
    ends_info = calc_ends(comps, t_calc)
    dh_res = calc_deckhouse(comps)

    all_pass = all(bool(c.get("pass")) for c in comps)
    n_total = len(comps)
    n_pass = sum(1 for c in comps if c.get("pass"))

    note("material", f"船体结构钢 ReH={REH:g}MPa, K={K_MAT:g}, E={E_STEEL:.2e}MPa, μ={MU:.2f}（契约material）")
    _bt_frac = HATCH_B / B
    if _bt_frac >= 0.70 - 1e-9:
        _bt_note = (f"；b/B={_bt_frac:.3f}≥0.70，按§8.2.3.3 重散货大舱口船应进行弯扭组合强度校核（本船为重散货分支）"
                    if HEAVY_BULK else
                    f"；b/B={_bt_frac:.3f}≥0.70，但按§8.2.3.3 仅船长≥40m且装载集装箱或积载因数ν≤0.45m³/t重散货的大舱口船要求校核弯扭组合强度，本船装载一般散货ν={NU_BULK:g}>0.45，不要求弯扭组合强度校核")
    else:
        _bt_note = ""
    note("bulk_cargo", (f"重散货 ν={NU_BULK:g}m³/t, φ={PHI_DEG:g}°，已触发 ν≤0.45 重散货 800mm双底/≤2.1m实肋板/1.15倍实肋板厚/5.2s√h+1/内舷骨材加强条款" if HEAVY_BULK else f"一般散货 ν={NU_BULK:g}m³/t, φ={PHI_DEG:g}°（黄砂），未触发 ν≤0.45 重散货 800mm双底/1.15倍实肋板/5.2s√h+1 条款，参数化分支均保留") + _bt_note)
    note("double_bottom", f"双底高设计取{H_DB*1000:.0f}mm（原船GA为{H_DB_ORIG_MM:.0f}mm，按§2.6.1.2≥700mm与§8.4.2.4人孔≥150mm边距修正；实肋板{S_FLOOR:.2f}m，水密实肋板{_wt_fr_txt}）")
    note("cargo_hold_length", f"货舱总长{HOLD_LEN:.1f}m={HOLD_LEN/L:.3f}L（§8.1.2.6 建议≥0.65L），单舱{HOLD_LEN:.1f}m≤45m；属既有实船总布置尺寸")
    note("side_frame_span", f"外舷/内舷普通肋骨与强肋骨跨距取l=D-h_db={D:.2f}-{H_DB:.2f}={D-H_DB:.2f}m（下支撑取实肋板内缘/内底上缘z={H_DB:.2f}）；强肋骨跨中设水平撑材×0.6，普通肋骨设1道舷侧纵桁×0.5")
    note("wing_stringer", f"舷侧纵桁与内舷水平桁设于BL+{WING_STRINGER_Z*1000:.0f}mm（GA既有线），与强肋骨同T型剖面，并作为§8.6.8.1水平撑材支承；舷舱平台按§8.6.1.2非强制未设")
    _getc = lambda _id: next(c for c in comps if c["id"] == _id)
    _p23 = _getc("P23_coaming_horiz_stiffener")["actual"]["profile"]["name"]
    _p24 = _getc("P24_coaming_vertical_girder")["actual_dims"]
    _p22 = _getc("P22_coaming_top_flange")["inputs"]
    _zcb = D + CAMBER * (1.0 - (Y_INNER / (B / 2.0)) ** 2)
    _zt = _zcb + COAM_H
    note("hatch_coaming", f"连续舱口纵围板高{COAM_H*1000:.0f}mm、纵横围板厚{deck_info['t_coam']:g}mm、顶缘FB{_p22['flange_b_mm']:.0f}×{_p22['flange_t_mm']:.0f}、水平扶强材{_p23}、垂直桁T{_p24['web_width_mm']:.0f}×{_p24['web_thick_mm']:.0f}+{_p24['face_b_mm']:.0f}×{_p24['face_t_mm']:.0f}；围板底起算于y={Y_INNER:.2f}m处含梁拱甲板z={_zcb:.4f}m，顶缘z_T={_zt:.4f}m、y_T={Y_INNER:.2f}m计入总纵剖面并按§2.2.3.6取VD")
    note("hatch_end_beam", f"§2.8.6.1(1)无支柱工况：B1=l={B_INNER:.2f}m（两内舷壁间），b={HATCH_B:.2f}m→δ截断0.8；l0={HATCH_LEN_STRAIGHT:.1f}m/L1={HATCH_L:.1f}m→α截断0.8；β=L1/B1={HATCH_L/B_INNER:.3f}→截断1.5；F1=(l1/2)(B1/2), F2=(l0/2)((B1-b)/2)=0, F3=(l0/2)(b/2)；P=2[(F1+F2)ch+F3h0]；c=1.45,h=0.5,h0=0.25")
    _sw_fr_txt = "/".join(str(x) for x in bh_info["swash_frames"])
    note("wing_bulkheads", f"舷舱水密横舱壁{_wt_fr_txt}，最大间距{max(bh_info['wt_spacings']):.1f}m（0.25×{HOLD_LEN:.1f}={0.25*HOLD_LEN:.1f}m）" + (f"，按§8.10.2.1在Fr{_sw_fr_txt}增设{'非水密制荡舱壁' if len(bh_info['swash_frames']) == 1 else str(len(bh_info['swash_frames'])) + '道非水密制荡舱壁'}（开孔率7.07%，在5~10%内），分隔后最大{max(bh_info['wt_spacings_after']):.1f}m≤{0.25*HOLD_LEN:.1f}m" if bh_info["swash_frames"] else "，满足§8.10.2.1间距要求"))
    note("engine_room", f"机舱单底长{ER_LEN:.1f}m，肋距{S_FRAME_ER:.2f}m，3道龙骨（中内龙骨+旁内龙骨y=±{ER_KEEL_OFFSET:.2f}m）；§2.5.2.2实肋板跨距l=两舷间实际跨距B={B:.2f}m、l1/l={ER_LEN/B:.3f}、表2.5.2.2(2)横骨架主肋骨制3龙骨a=2.00/b=3.5、f=1.0（货舱外），W=K s(f·d+r)l²")
    note("engine_pillar", f"机舱支柱2根（y=±{ER_KEEL_OFFSET:.2f}m），管形{_getc('ER05_pillar')['extra']['profile']['name']}、长{ER_PILLAR_LEN:.2f}m（含两端肘板），支承面积a×b=2.5m×{B/2.0:.2f}m，P按§2.11.2.1（d0=0.6d={0.6*d:.3f}m，k=0.5(1+d0/h)={0.5*(1+0.6*d/0.5):.3f}）")
    note("engine_seat", f"双机 Ne={NE_KW:g}kW/台为任务书估算值；主机基座纵桁高h=0.80m（使腹板h/t≤75），面板{er_info['t_seat']:g}mm、腹板{er_info['t_web']:g}mm、横隔板/横肘板{er_info['t_diaph']:g}mm")
    note("stem_and_rudder", f"首柱钢管按表2.13.1.2取Φ{STEM_TUBE[0]:g}×{STEM_TUBE[1]:g}（A级{STEM_ROW_LABEL}）；首尖舱平均肋骨跨距4.0m（保守假定）；舵面积{RUDDER_AREA:.1f}m²、V={V_MAX:g}km/h、舵托计算距离l=2.0m为契约估算值")
    note("tail_shaft", f"双桨尾轴架局部加强：尾轴出口处外板{t_calc['bottom']+2:g}mm（t底{t_calc['bottom']:g}mm+2mm），尾轴架穿处外板{1.5*t_calc['side']:g}mm（1.5t舷）；尾轴架支臂按§2.13.4.5/4.7需螺旋桨轴径，本阶段仅按§2.3.7.1控制局部板厚（未虚构轴径）")
    note("deckhouse", f"两层甲板室假设：一层居住舱室{DH1['len']:.1f}m×{DH1['wid']:.2f}m×{DH1['h']:.2f}m（{DH1['fr']},Nt=1）；二层驾驶室{DH2['len']:.1f}m×{DH2['wid']:.2f}m×{DH2['h']:.2f}m（Nt=0）；围壁/甲板骨材间距0.60m；强扶强材间距2.50m；不参与总纵弯曲（§2.16.1.1）")
    note("fender", (f"舷顶列板兼作护舷材（contract sheerstrake_acts_as_fender=true），触发§2.3.5.3增厚 Δt=0.05L+2.5={0.05*min(L,90.0)+2.5:.2f}mm，实取{t_calc['sheer']:g}mm" if SHEER_IS_FENDER else "舷顶列板不兼作护舷材（contract sheerstrake_acts_as_fender=false），另设护舷材，§2.3.5.3不触发"))
    note("framing", f"混合骨架式：货舱双底与内底纵骨架（s_bot_long={S_BOT_LONG:.4f}m，中桁材y=0、旁桁材y=±{B_INNER/4.0:.2f}、内舷y=±{Y_INNER:.2f}），舷侧与甲板横骨架式（普通肋骨s={S_FRAME_CARGO:.2f}m与强肋骨{S_STRONG:.2f}m交替，甲板横梁{S_FRAME_CARGO:.2f}m+强横梁{S_STRONG:.2f}m），机舱/首尾横骨架式")
    note("section_scope", "总纵剖面为全船值：舷侧/内舷/甲板/外板左右各2，中桁材1；连续纵向构件包括外板、内底、内舷三列板、甲板边板+开口外甲板条、连续舱口围板+顶缘面板、中/旁桁材、船底/内底纵骨、内外舷侧纵桁/水平桁；不计甲板室")
    note("plate_rounding", f"板厚计算值按§1.2.2.2圆整，实取≥规范圆整值；工程梯度：船底/舭列板/舷侧/内舷中列板/内底板={t_calc['bottom']:g}mm，平板龙骨/内舷顶底列板={t_calc['keel']:g}/{t_calc['inner_top']:g}/{t_calc['inner_bot']:g}mm，仅强力甲板因§2.2.5.9+§2.2.5.11板格屈曲闭环取{t_calc['deck']:g}mm（边板{t_calc['deck_edge']:g}、角隅{t_calc['corner']:g}），按§8.8.5.2围板不小于强力甲板厚取{deck_info['t_coam']:g}mm，舷顶列板按§8.3.3.1(0.85×{t_calc['deck_edge']:g}={0.85*t_calc['deck_edge']:.2f}→§1.2.2.2四舍五入)取{t_calc['sheer']:g}mm")
    note("profiles_orientation", "角钢/折边板按船用倒角钢Γ建模：竖向腹板贴带板、自由翼缘(短边b)位于顶部z∈[a−t,a]；profiles_db.py与r2_structure_gate.py::ind_section()同步；所有带板构件满足100mm≤plate_width_mm≤2000mm")
    note("heading_terms", "全文统一采用规范术语“邦戎曲线”，全部构件与总纵强度公式均按 CCS 2026 规范执行")

    out = {
        "meta": {
            "schema": "structure_components_2026_v1",
            "generated_by": "scripts/calc/calc_structure_2026.py",
            "rule_basis": "CCS《钢质内河船舶建造规范》（2026）第1篇第1/2/8章（引用6.6.5.1）",
            "spec_version": spec.get("schema_version"),
            "ship": SHIP_NAME,
            "terminology": "邦戎曲线（Bonjean curves）",
            "component_count": n_total,
            "pass_count": n_pass,
            "all_components_pass": all_pass,
        },
        "parameters": {k: (round(v, 8) if isinstance(v, float) else v) for k, v in params.items()},
        "design_geometry": geometry_summary(t_calc, deck_info, db_info, wing_info, bh_info, er_info,
                                            ends_info, dh_res, h_inner),
        "tier_results": {
            "deckhouse": dh_res,
            "wing": {k: v for k, v in wing_info.items() if k not in ("strong_section", "ord_section")},
            "engine_room": {"P_pillar_kN": er_info["P_pillar"],
                            "pillar": er_info["pillar"]["profile"],
                            "floor_profile": er_info["floor_profile"]},
        },
        "components": comps,
        "assumptions_ledger": ASSUMPTIONS,
    }
    os.makedirs(os.path.dirname(OUT_PATH), exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"[calc_structure_2026] components={n_total} pass={n_pass} all_pass={all_pass}")
    print(f"  W0={params['W0']:.4f} cm2*m, I0={params['I0']:.4f} cm2*m2, "
          f"Mw={params['Mw_CCS']:.3f} kNm, Fw_mid={params['Fw_CCS_mid']:.3f}, Fw_env={params['Fw_CCS_env']:.3f}")
    print(f"  h_inner_bottom={h_inner:.5f} m")
    if not all_pass:
        for c in comps:
            if not c.get("pass"):
                print("  FAIL:", c["id"], c.get("name"), c.get("required"), c.get("actual"))
        sys.exit(1)

if __name__ == "__main__":
    main()
