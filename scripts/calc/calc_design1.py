#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M1：《船舶结构设计 1》确定性计算脚本（宁东湖 282，CCS 2026 A级满载出港）.
仅读取 work/ndh282_spec.json 与 work/ndh282_offsets_and_bonjean_ref.json，
输出 output/design1_results.json。所有计算均确定性、可复现。
"""
from __future__ import annotations
import json
import math
import os
import time
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import root

import argparse

PKG_ROOT = Path(__file__).resolve().parents[2]


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="M1 《船舶结构设计1》确定性计算")
    ap.add_argument("--spec", default=None, help="契约 JSON（默认 Skill examples/ndh282_spec.json）")
    ap.add_argument("--offsets", default=None, help="型值与邦戎真源 JSON")
    ap.add_argument("--out-dir", default=None, help="输出目录")
    return ap.parse_args(argv)


ARGS = parse_args()
SPEC_PATH = Path(ARGS.spec).resolve() if ARGS.spec else (PKG_ROOT / "examples" / "ndh282_spec.json")
REF_PATH = Path(ARGS.offsets).resolve() if ARGS.offsets else (PKG_ROOT / "examples" / "ndh282_offsets_and_bonjean_ref.json")
OUT_PATH = (Path(ARGS.out_dir).resolve() if ARGS.out_dir else (Path.cwd() / "studio_out")) / "design1_results.json"

spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
ref = json.loads(REF_PATH.read_text(encoding="utf-8"))

dims = spec["principal_dims"]
G = float(dims["g_m_s2"])
RHO = float(dims["water_density_t_m3"])
K_APP = float(dims["shell_appendage_factor_k"])
L = float(dims["L_rule_m"])
DL = L / 20.0
B = float(dims["B_m"])
D = float(dims["D_m"])
CAMBER = float(dims["camber_f_m"])
WAVE_R_PRIMARY = float(spec["design_switches"]["wave_half_height_primary_m"])
WAVE_R_COMPARE = float(spec["design_switches"]["wave_half_height_appendix_compare_m"])
CB_RULE = float(dims["Cb_rule_clamped"])
D_DESIGN = float(dims["d_design_m"])
HALF_L = L / 2.0
LWL = float(dims.get("Lwl_m", L))
_KW_CCS = (36.9 * L / D - 1.02 * (B / D) * L - 6.33 * L + 2420.0) * 1e-4
CCS_MW_EXACT = 1.0 * 1.0 * _KW_CCS * L * L * B * (CB_RULE + 0.7)
CCS_MW_REF = float(round(CCS_MW_EXACT))
WGHT = spec["loading_departure_A"]
W_TOTAL = float(WGHT["total_weight_t"])
XG_TOTAL = float(WGHT["Xg_mid_total_m"])
V_REQ = W_TOTAL / (RHO * K_APP)  # 型体积目标（m3），已含附体系数

offsets = ref["offsets"]
bonjean_ref = ref["bonjean_pdf_0_to_10"]
XS_REF = np.array([float(offsets["stations_x_mid_m"][str(i)]) for i in range(11)])
if offsets.get("waterlines_z_m"):
    WL_REF = [float(v) for v in offsets["waterlines_z_m"]]
else:
    _wls = set()
    for _st in range(11):
        for _k in bonjean_ref.get(str(_st), {}):
            try:
                _wls.add(float(_k))
            except ValueError:
                pass
    WL_REF = sorted(_wls)
Z_TRANSOM = float(offsets["stations_x_mid_m"].get("transom", XS_REF[0]))
TAIL_LEN = max(0.0, float(XS_REF[0] - Z_TRANSOM))
X_AFT = Z_TRANSOM if TAIL_LEN > 1e-6 else float(XS_REF[0])
X_FWD = float(XS_REF[-1])
HULL_LEN = X_FWD - X_AFT
X20 = np.array([-HALF_L + i * DL for i in range(21)])       # 20 站，i=0..20
I20 = np.arange(21, dtype=float)
HYDRO_REF = WGHT.get("hydro_ref_design") or WGHT.get("hydro_ref_T451") or {}
TF_INIT = float(HYDRO_REF.get("Tf_m", D_DESIGN - 0.1))
TA_INIT = float(HYDRO_REF.get("Ta_m", D_DESIGN + 0.1))
SHIP_NAME = spec.get("project", {}).get("ship_name", "NDH282")
NAV_ZONE = spec["project"]["navigation_zone"]
LOAD_CASE = os.environ.get("SHIP_STUDIO_LOAD_CASE") or spec["project"]["load_case"]
LOAD_CASE_SHORT = LOAD_CASE[:-2] if LOAD_CASE.endswith("工况") else LOAD_CASE

STATIONS_DECK = np.array([float(offsets["main_deck_z_m"][str(i)]) for i in range(11)])
STATIONS_LOW = np.array([float(offsets["lowest_point_z_m"][str(i)]) for i in range(11)])
STATIONS_HALF_DECK = np.array([float(offsets["main_deck_half_breadth_m"][str(i)]) for i in range(11)])


def to_builtin(obj):
    if isinstance(obj, dict):
        return {str(k): to_builtin(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_builtin(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return [to_builtin(v) for v in obj.tolist()]
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    return obj


def rnd(x, nd=8):
    return float(np.round(float(x), nd))


# ---------------------------------------------------------------------------
# 1. 0..10 站邦戎面积曲线 A_i(z)（垂向 PCHIP）与纵向 20 站 PCHIP 加密
# ---------------------------------------------------------------------------
ST_CURVES = []
for st in range(11):
    zlow = float(offsets["lowest_point_z_m"][str(st)])
    zdeck = float(offsets["main_deck_z_m"][str(st)])
    pts = []
    for wl in WL_REF:
        row = bonjean_ref[str(st)].get(str(wl))
        if row is not None and row.get("area_m2") is not None:
            pts.append((wl, float(row["area_m2"])))
    if not pts or pts[0][0] > zlow + 1e-9:
        pts.insert(0, (zlow, 0.0))
    pts.append((zdeck, float(bonjean_ref[str(st)]["main_deck"]["area_m2"])))
    pts.append((zdeck + CAMBER, float(bonjean_ref[str(st)]["with_camber"]["area_m2"])))
    pts.sort()
    zz, aa = [], []
    for z, a in pts:
        if zz and abs(z - zz[-1]) < 1e-9:
            aa[-1] = a
        else:
            zz.append(z)
            aa.append(a)
    zz = np.array(zz, dtype=float)
    aa = np.array(aa, dtype=float)
    if np.any(np.diff(zz) <= 0):
        raise RuntimeError(f"station {st} z breakpoints not strictly increasing")
    ST_CURVES.append((zlow, float(zz[-1]), PchipInterpolator(zz, aa, extrapolate=False)))


def station_areas_all(z):
    """Return (11, n) areas at 0..10 stations for arbitrary z (capped at with_camber)."""
    z = np.asarray(z, dtype=float)
    out = np.zeros((11,) + z.shape, dtype=float)
    for i, (zlow, zmax, f) in enumerate(ST_CURVES):
        m = z > zlow
        if np.any(m):
            zc = np.minimum(z[m], zmax)
            out[i][m] = f(zc)
    return out


def station_area_single(i, z):
    z = np.asarray(z, dtype=float)
    zlow, zmax, f = ST_CURVES[i]
    out = np.zeros_like(z)
    m = z > zlow
    if np.any(m):
        out[m] = f(np.minimum(z[m], zmax))
    return out


# --- 尾悬体（transom）端面：从型值表动态读取半宽并线性积分 ---
def _build_transom_profile():
    if TAIL_LEN <= 1e-6 or offsets["lowest_point_z_m"].get("transom") is None:
        return np.array([0.0, 1.0], dtype=float), np.array([0.0, 0.0], dtype=float)
    z_low_tr = float(offsets["lowest_point_z_m"]["transom"])
    pts_tr = [(z_low_tr, 0.0)]
    hb_by_wl = offsets.get("half_breadth_by_wl") or {}
    for wl in WL_REF:
        key = str(wl)
        row = hb_by_wl.get(key)
        if row is None:
            for k2, v2 in hb_by_wl.items():
                try:
                    if abs(float(k2) - wl) < 1e-6:
                        row = v2
                        break
                except ValueError:
                    pass
        if row is not None and row.get("transom") is not None and wl > z_low_tr + 1e-9:
            pts_tr.append((float(wl), float(row["transom"])))
    if offsets["main_deck_z_m"].get("transom") is not None and offsets["main_deck_half_breadth_m"].get("transom") is not None:
        pts_tr.append((float(offsets["main_deck_z_m"]["transom"]), float(offsets["main_deck_half_breadth_m"]["transom"])))
    pts_tr.sort()
    zz, yy = [], []
    for z, y in pts_tr:
        if zz and abs(z - zz[-1]) < 1e-9:
            yy[-1] = y
        else:
            zz.append(z)
            yy.append(y)
    return np.array(zz, dtype=float), np.array(yy, dtype=float)


TR_Z, TR_HALF = _build_transom_profile()
TR_AREA = np.zeros_like(TR_Z)
for j in range(len(TR_Z) - 1):
    dz = TR_Z[j + 1] - TR_Z[j]
    TR_AREA[j + 1] = TR_AREA[j] + (TR_HALF[j] + TR_HALF[j + 1]) * dz
TR_A_DECK = float(TR_AREA[-1])
TR_A_CAMBER = TR_A_DECK + (2.0 / 3.0) * (2.0 * TR_HALF[-1]) * CAMBER
TR_Z_CAP = float(TR_Z[-1] + CAMBER)


def A_transom(z):
    z = np.asarray(z, dtype=float)
    out = np.zeros_like(z)
    if TAIL_LEN <= 1e-6 or len(TR_Z) < 2:
        return out
    for j in range(len(TR_Z) - 1):
        z0, z1 = TR_Z[j], TR_Z[j + 1]
        y0, y1 = TR_HALF[j], TR_HALF[j + 1]
        m = (z > z0) & (z <= z1)
        if np.any(m):
            dz = z[m] - z0
            slope = (y1 - y0) / (z1 - z0)
            y_at = y0 + slope * dz
            out[m] = TR_AREA[j] + (y0 + y_at) * dz
    if CAMBER > 1e-9:
        m2 = (z > TR_Z[-1]) & (z < TR_Z_CAP)
        out[m2] = TR_A_DECK + (TR_A_CAMBER - TR_A_DECK) * (z[m2] - TR_Z[-1]) / CAMBER
    out[z >= TR_Z_CAP] = TR_A_CAMBER
    return out


ST_MAIN_DECK_AREA = np.array([float(bonjean_ref[str(i)]["main_deck"]["area_m2"]) for i in range(11)])
ST_WITH_CAMBER_AREA = np.array([float(bonjean_ref[str(i)]["with_camber"]["area_m2"]) for i in range(11)])
F_DECK = PchipInterpolator(XS_REF, STATIONS_DECK, extrapolate=True)
F_EDGE = PchipInterpolator(XS_REF, ST_MAIN_DECK_AREA, extrapolate=True)
F_CAP = PchipInterpolator(XS_REF, ST_WITH_CAMBER_AREA, extrapolate=True)


def _A_raw_vec(x, z):
    """Vertical-first PCHIP at 0..10 stations then longitudinal PCHIP across stations."""
    x_arr, z_arr = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(z, dtype=float))
    shape = x_arr.shape
    xf = x_arr.ravel()
    zf = z_arr.ravel()
    out = np.zeros(xf.size, dtype=float)
    if xf.size == 0:
        return out.reshape(shape)
    vals11 = station_areas_all(zf)  # 11 x n
    for j in range(xf.size):
        xj = xf[j]
        if xj < XS_REF[0] - 1e-10 or xj > XS_REF[-1] + 1e-10:
            continue
        k = int(np.argmin(np.abs(XS_REF - xj)))
        if abs(XS_REF[k] - xj) < 1e-9:
            out[j] = vals11[k, j]
            continue
        v = vals11[:, j]
        if not np.any(v > 0):
            continue
        out[j] = float(PchipInterpolator(XS_REF, v, extrapolate=False)(xj))
    return out.reshape(shape)


def A_main_vec(x, z):
    """Main hull A(x,z) with LOCAL deck capping at z_deck(x)=PCHIP(station deck) and
    with-camber cap area A_cap(x)=PCHIP(station with_camber areas).
    Below local deck edge: vertical-first PCHIP; deck..deck+camber: monotone blend to A_cap;
    above deck+camber: exact cap (never extrapolates into air)."""
    x_arr, z_arr = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(z, dtype=float))
    shape = x_arr.shape
    xf = x_arr.ravel()
    zf = z_arr.ravel()
    out = np.zeros(xf.size, dtype=float)
    if xf.size == 0:
        return out.reshape(shape)
    inb = (xf >= XS_REF[0] - 1e-10) & (xf <= XS_REF[-1] + 1e-10)
    if not np.any(inb):
        return out.reshape(shape)
    xin = xf[inb]
    zin = zf[inb]
    o = np.zeros(xin.size, dtype=float)
    zd = F_DECK(xin)
    zc = zd + CAMBER
    ac = F_CAP(xin)
    ml = zin <= zd
    if np.any(ml):
        o[ml] = _A_raw_vec(xin[ml], zin[ml])
    mh = zin >= zc
    if np.any(mh):
        o[mh] = ac[mh]
    mm = (zin > zd) & (zin < zc)
    if np.any(mm):
        ae = _A_raw_vec(xin[mm], zd[mm])
        o[mm] = ae + (ac[mm] - ae) * (zin[mm] - zd[mm]) / CAMBER
    out[inb] = o
    return out.reshape(shape)


def A_total_vec(x, z):
    """Whole hull A(x,z): main 0..20 stations + linear-in-x transom overhang."""
    x_arr, z_arr = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(z, dtype=float))
    out = np.zeros(x_arr.shape, dtype=float)
    m_main = (x_arr >= XS_REF[0] - 1e-12) & (x_arr <= XS_REF[-1] + 1e-12)
    if np.any(m_main):
        out[m_main] = A_main_vec(x_arr[m_main], z_arr[m_main])
    m_tail = (x_arr >= X_AFT - 1e-12) & (x_arr < XS_REF[0] - 1e-12)
    if np.any(m_tail):
        xt = x_arr[m_tail]
        zt = z_arr[m_tail]
        At = A_transom(zt)
        A0 = A_main_vec(np.full(zt.shape, XS_REF[0]), zt)
        t = (xt - X_AFT) / (XS_REF[0] - X_AFT)
        out[m_tail] = (1.0 - t) * At + t * A0
    return out


# ---------------------------------------------------------------------------
# 2. 0..10 站邦戎真值回代校验
# ---------------------------------------------------------------------------
def build_bonjean_validation():
    stations_out = {}
    max_err = 0.0
    n_points = 0
    for st in range(11):
        st_rows = {}
        for wl in WL_REF:
            row = bonjean_ref[str(st)].get(str(wl))
            if row is None:
                continue
            ref_a = float(row["area_m2"])
            calc_a = float(station_area_single(st, wl))
            abs_err = abs(calc_a - ref_a)
            rel = 0.0 if ref_a == 0.0 else abs_err / abs(ref_a) * 100.0
            max_err = max(max_err, rel)
            n_points += 1
            st_rows[f"{wl:g}"] = {"z_m": wl, "ref_m2": ref_a, "calc_m2": calc_a,
                                  "abs_err_m2": abs_err, "rel_err_pct": rel}
        for key, zval in [("main_deck", float(offsets["main_deck_z_m"][str(st)])),
                          ("with_camber", float(offsets["main_deck_z_m"][str(st)]) + CAMBER)]:
            ref_a = float(bonjean_ref[str(st)][key]["area_m2"])
            calc_a = float(station_area_single(st, zval))
            rel = 0.0 if ref_a == 0.0 else abs(calc_a - ref_a) / abs(ref_a) * 100.0
            max_err = max(max_err, rel)
            n_points += 1
            st_rows[key] = {"z_m": zval, "ref_m2": ref_a, "calc_m2": calc_a,
                            "abs_err_m2": abs(calc_a - ref_a), "rel_err_pct": rel}
        stations_out[str(st)] = st_rows
    return {"max_rel_err_pct": max_err, "n_points_checked": n_points, "stations": stations_out,
            "method": "reference Bonjean points re-evaluated through vertical PCHIP A_i(z); zero error at nodes"}


# ---------------------------------------------------------------------------
# 3. 20 站邦戎表与尾悬体记录
# ---------------------------------------------------------------------------
def build_bonjean_20():
    z_top = max(6.501, D + CAMBER + 1.2)
    curve_z = np.round(np.arange(0.0, z_top, 0.1), 3)
    curve_area = []
    rows_levels = {f"{wl:g}": [] for wl in WL_REF}
    deck_z_20 = np.zeros(21)
    deck_plus_camber_20 = np.zeros(21)
    deck_area_20 = np.zeros(21)
    camber_area_20 = np.zeros(21)
    low_z_20 = np.zeros(21)
    f_low = PchipInterpolator(XS_REF, STATIONS_LOW, extrapolate=True)
    for x in X20:
        z_arr = curve_z
        a_arr = A_main_vec(np.full_like(z_arr, x), z_arr)
        curve_area.append([rnd(v, 8) for v in a_arr])
        for wl in WL_REF:
            rows_levels[f"{wl:g}"].append(rnd(float(A_main_vec(np.array([x]), np.array([wl]))[0]), 8))
    stations_out = []
    for i, x in enumerate(X20):
        zd = float(F_DECK(x))
        zl = float(f_low(x))
        # local deck-edge / with-camber cap areas at x_i: longitudinal PCHIP of station values
        zmax = zd + CAMBER
        a_deck = float(F_EDGE(x))
        a_camber = float(F_CAP(x))
        deck_z_20[i] = zd
        deck_plus_camber_20[i] = zmax
        deck_area_20[i] = a_deck
        camber_area_20[i] = a_camber
        low_z_20[i] = zl
        stations_out.append({
            "i": i, "x_mid_m": rnd(x, 6), "x_from_AP_m": rnd(x + HALF_L, 6),
            "lowest_z_m": rnd(max(zl, 0.0), 5),
            "main_deck_z_m": rnd(zd, 5),
            "deck_camber_top_z_m": rnd(zmax, 5),
            "area_at_main_deck_m2": rnd(a_deck, 6),
            "area_with_camber_cap_m2": rnd(a_camber, 6),
        })
    # transom records
    tr_wl = {}
    for wl in [w for w in WL_REF if w >= max(D_DESIGN - 0.5, 0.0)]:
        tr_wl[f"{wl:g}"] = {"z_m": wl, "area_m2": rnd(float(A_transom(wl)), 6)}
    if TAIL_LEN > 1e-6:
        x_t = np.linspace(X_AFT, XS_REF[0], 201)
        z_t = np.full_like(x_t, D_DESIGN)
        A_t = A_total_vec(x_t, z_t)
        V_tail_des = float(np.trapezoid(A_t, x_t))
        M_tail_des = float(np.trapezoid(A_t * x_t, x_t))
        lcb_tail_des = (M_tail_des / V_tail_des) if abs(V_tail_des) > 1e-9 else X_AFT
    else:
        V_tail_des, lcb_tail_des = 0.0, float(XS_REF[0])
    hb_tbl = {f"{z:.3f}".rstrip("0").rstrip(".") if "." in f"{z:.3f}" else str(z): rnd(y, 4) for z, y in zip(TR_Z, TR_HALF)}
    tail = {
        "x_mid_start_m": X_AFT, "x_mid_end_m": float(XS_REF[0]), "length_m": rnd(TAIL_LEN, 4),
        "model": f"A_ov(x,z) = (1-t)*A_transom(z) + t*A_0(z), t=(x-({X_AFT:g}))/{TAIL_LEN:g}；尾封板半宽按型值表线性积分" if TAIL_LEN > 1e-6 else "无尾悬体",
        "transom_section": {
            "z_lowest_m": rnd(float(TR_Z[0]), 4), "z_main_deck_m": rnd(float(TR_Z[-1]), 4),
            "half_breadth_table": hb_tbl,
            "area_at_waterlines_m2": tr_wl,
            "area_at_main_deck_m2": rnd(TR_A_DECK, 6), "area_with_camber_cap_m2": rnd(TR_A_CAMBER, 6),
            "camber_cap_z_m": rnd(TR_Z_CAP, 5),
        },
        "at_T451_volume_m3": rnd(V_tail_des, 6), "at_T451_lcb_mid_m": rnd(lcb_tail_des, 6),
        "at_Tdesign_m": D_DESIGN,
        "note": "0..20 站主体型体积与含尾悬体总体积在 equilibrium 中分别记录",
    }
    return {
        "stations": stations_out,
        "waterline_levels_m": WL_REF,
        "area_table_m2_by_levels": rows_levels,
        "curve_z_m": [rnd(v, 4) for v in curve_z],
        "curve_area_m2": curve_area,
        "deck_line_20": {"z_deck_m": [rnd(v, 5) for v in deck_z_20],
                         "z_deck_camber_m": [rnd(v, 5) for v in deck_plus_camber_20],
                         "area_deck_m2": [rnd(v, 6) for v in deck_area_20],
                         "area_camber_cap_m2": [rnd(v, 6) for v in camber_area_20]},
        "tail_overhang": tail,
        "deck_capping_rule": f"z > z_deck + camber 时面积封顶为含梁拱的满浸面积 with_camber；z_deck < z <= z_deck+{CAMBER:.2f} 按甲板梁拱段面积过渡，绝不向空气中线性外推。",
    }


# ---------------------------------------------------------------------------
# 4. 纵向重量分布 W(x)（由 spec 装载项与分舱动态派生）
# ---------------------------------------------------------------------------
_EMPTY_ITEM = next((it for it in WGHT["items"] if "空船" in it["name"]), WGHT["items"][0])
EMPTY_W = float(_EMPTY_ITEM["weight_t"])
EMPTY_XG = float(_EMPTY_ITEM["Xg_mid_m"])

_HOLD_COMP = next((c for c in spec.get("compartments_from_ga", []) if "货舱" in c.get("name", "")), None)
if _HOLD_COMP and _HOLD_COMP.get("x_start_m") is not None and _HOLD_COMP.get("x_end_m") is not None:
    CS_A = float(_HOLD_COMP["x_start_m"]) - HALF_L
    CS_B = float(_HOLD_COMP["x_end_m"]) - HALF_L
else:
    CS_A = -0.26 * L
    CS_B = 0.307 * L

# 4.1 空船：船体梯形基础 + 货舱区结构 + 尾机舱/上建集中项 + 首部结构项
WEIGHT_DIST_MODE = str(spec.get("design_switches", {}).get("weight_dist_mode", "default")).strip().lower()
HB_A, HB_B = X_AFT, X_FWD
if WEIGHT_DIST_MODE == "trapezoid_alt":
    HB_RATIO = 1.05  # 更平缓的艉/艏密度比（同船对比方案）
    FRAC_HB = 0.60
    FRAC_CS = 0.20
    _FB_HB, _FB_CS = 0.50, 0.18
else:
    HB_RATIO = 1.20  # 艉/艏密度比（默认基准方案）
    FRAC_HB = 0.55
    FRAC_CS = 0.25
    _FB_HB, _FB_CS = 0.45, 0.20
HB_LEN = HB_B - HB_A
HB_XG = HB_A + HB_LEN * ((HB_RATIO * 0.5 + (1.0 - HB_RATIO) / 3.0) / ((HB_RATIO + 1.0) / 2.0))
CS_XG = 0.5 * (CS_A + CS_B)
AFT_A = float(XS_REF[0]) + 1.5
AFT_B = max(AFT_A + 2.0, CS_A - 1.2)
AFT_XG = 0.5 * (AFT_A + AFT_B)
FORE_A = CS_B
FORE_B = X_FWD
FORE_XG = 0.5 * (FORE_A + FORE_B)
REM = 1.0 - FRAC_HB - FRAC_CS
S_BASE = FRAC_HB * HB_XG + FRAC_CS * CS_XG
FRAC_FORE = (EMPTY_XG - S_BASE - REM * AFT_XG) / (FORE_XG - AFT_XG)
FRAC_AFT = REM - FRAC_FORE
if FRAC_FORE < 0.005 or FRAC_AFT < 0.005:
    FRAC_HB, FRAC_CS = _FB_HB, _FB_CS
    REM = 1.0 - FRAC_HB - FRAC_CS
    S_BASE = FRAC_HB * HB_XG + FRAC_CS * CS_XG
    FRAC_FORE = (EMPTY_XG - S_BASE - REM * AFT_XG) / (FORE_XG - AFT_XG)
    FRAC_AFT = REM - FRAC_FORE
M_HB = EMPTY_W * FRAC_HB
M_CS = EMPTY_W * FRAC_CS
M_AFT = EMPTY_W * FRAC_AFT
M_FORE = EMPTY_W * FRAC_FORE
HB_SCALE = M_HB / (((HB_RATIO + 1.0) / 2.0) * HB_LEN)

# 4.2 货物 + 水份：布置在货舱区 [CS_A, CS_B]，线性斜率精准命中目标 Xg
CARGO_A, CARGO_B = CS_A, CS_B
CARGO_C0 = 0.5 * (CARGO_A + CARGO_B)
CARGO_H = 0.5 * (CARGO_B - CARGO_A)
_CARGO_DRY_ITEMS = [it for it in WGHT["items"] if "货" in it["name"] and "水份" not in it["name"] and "水分" not in it["name"]]
_CARGO_WET_ITEMS = [it for it in WGHT["items"] if "货" in it["name"] and ("水份" in it["name"] or "水分" in it["name"])]
W_CARGO_DRY = float(sum(float(it["weight_t"]) for it in _CARGO_DRY_ITEMS))
W_CARGO_WET = float(sum(float(it["weight_t"]) for it in _CARGO_WET_ITEMS))
CARGO_W = W_CARGO_DRY + W_CARGO_WET
_CARGO_ALL = _CARGO_DRY_ITEMS + _CARGO_WET_ITEMS
CARGO_XG = float(sum(float(it["weight_t"]) * float(it["Xg_mid_m"]) for it in _CARGO_ALL) / CARGO_W) if CARGO_W > 0 else CARGO_C0
CARGO_W_AVG = CARGO_W / (CARGO_B - CARGO_A)
CARGO_D = CARGO_W * (CARGO_XG - CARGO_C0) / ((2.0 / 3.0) * CARGO_H * CARGO_H)  # t/m

# 4.3 燃油/淡水/船员/备品等集中块（各自 Xg 精确命中）
BLOCKS = {}
for _idx, _it in enumerate(WGHT["items"]):
    if _it is _EMPTY_ITEM or _it in _CARGO_ALL:
        continue
    _nm = str(_it["name"])
    if "燃油" in _nm:
        _k, _w = "fuel_oil", 1.5
    elif "淡水" in _nm:
        _k, _w = "fresh_water", 1.0
    elif "船员" in _nm:
        _k, _w = "crew_luggage", 1.0
    elif "备品" in _nm:
        _k, _w = "stores", 1.0
    else:
        _k, _w = f"item_{_idx}", 1.0
    _xg = float(_it["Xg_mid_m"])
    if _it.get("x_start_m") is not None and _it.get("x_end_m") is not None:
        _xs, _xe = float(_it["x_start_m"]), float(_it["x_end_m"])
    else:
        _hw = min(_w * 0.5, max(0.25, _xg - X_AFT), max(0.25, X_FWD - _xg))
        _xs, _xe = _xg - _hw, _xg + _hw
    BLOCKS[_k] = {"name": _nm, "mass_t": float(_it["weight_t"]), "x_start_m": _xs, "x_end_m": _xe, "xg_target_m": _xg}


def weight_components(x):
    x = np.asarray(x, dtype=float)
    comp = {}
    # empty ship base hull trapezoid
    d_hb = np.where((x >= HB_A) & (x <= HB_B),
                    HB_SCALE * (HB_RATIO + (1.0 - HB_RATIO) * (x - HB_A) / HB_LEN), 0.0)
    comp["empty_hull_base"] = d_hb
    comp["empty_cargo_structure"] = np.where((x >= CS_A) & (x <= CS_B), M_CS / (CS_B - CS_A), 0.0)
    comp["empty_aft_machinery_deckhouse"] = np.where((x >= AFT_A) & (x <= AFT_B), M_AFT / (AFT_B - AFT_A), 0.0)
    comp["empty_forepeak_bow"] = np.where((x >= FORE_A) & (x <= FORE_B), M_FORE / (FORE_B - FORE_A), 0.0)
    # cargo
    inside = (x >= CARGO_A) & (x <= CARGO_B)
    w_cargo_all = np.where(inside, CARGO_W_AVG + CARGO_D * (x - CARGO_C0) / CARGO_H, 0.0)
    comp["cargo_dry"] = w_cargo_all * (W_CARGO_DRY / CARGO_W)
    comp["cargo_moisture_10pct"] = w_cargo_all * (W_CARGO_WET / CARGO_W)
    for key, blk in BLOCKS.items():
        dens = blk["mass_t"] / (blk["x_end_m"] - blk["x_start_m"])
        comp[key] = np.where((x >= blk["x_start_m"]) & (x <= blk["x_end_m"]), dens, 0.0)
    return comp


def weight_density_total(x):
    comp = weight_components(x)
    total = np.zeros_like(np.asarray(x, dtype=float))
    for v in comp.values():
        total = total + v
    return total


def build_weight_distribution():
    comp_defs = [
        {"key": "empty_hull_base", "name": "空船-船体梯形基础", "mass_t": M_HB, "x_start_m": HB_A, "x_end_m": HB_B,
         "model": "linear", "density_aft_t_m": HB_SCALE * HB_RATIO, "density_fwd_t_m": HB_SCALE,
         "centroid_m": HB_XG},
        {"key": "empty_cargo_structure", "name": "空船-货舱区双层底/内舷等结构", "mass_t": M_CS, "x_start_m": CS_A, "x_end_m": CS_B,
         "model": "uniform", "density_t_m": M_CS / (CS_B - CS_A), "centroid_m": CS_XG},
        {"key": "empty_aft_machinery_deckhouse", "name": "空船-尾机舱/上建集中项", "mass_t": M_AFT, "x_start_m": AFT_A, "x_end_m": AFT_B,
         "model": "uniform", "density_t_m": M_AFT / (AFT_B - AFT_A), "centroid_m": AFT_XG},
        {"key": "empty_forepeak_bow", "name": "空船-首部结构/首尖舱", "mass_t": M_FORE, "x_start_m": FORE_A, "x_end_m": FORE_B,
         "model": "uniform", "density_t_m": M_FORE / (FORE_B - FORE_A), "centroid_m": FORE_XG},
        {"key": "cargo_dry", "name": "货物", "mass_t": W_CARGO_DRY, "x_start_m": CARGO_A, "x_end_m": CARGO_B,
         "model": "linear", "density_avg_t_m": CARGO_W_AVG * W_CARGO_DRY / CARGO_W,
         "density_aft_t_m": (CARGO_W_AVG - CARGO_D) * W_CARGO_DRY / CARGO_W,
         "density_fwd_t_m": (CARGO_W_AVG + CARGO_D) * W_CARGO_DRY / CARGO_W,
         "linear_center_m": CARGO_C0, "linear_slope_half_diff_t_m": CARGO_D * W_CARGO_DRY / CARGO_W,
         "centroid_m": CARGO_XG},
        {"key": "cargo_moisture_10pct", "name": "货物10%水份", "mass_t": W_CARGO_WET, "x_start_m": CARGO_A, "x_end_m": CARGO_B,
         "model": "linear", "density_avg_t_m": CARGO_W_AVG * W_CARGO_WET / CARGO_W,
         "density_aft_t_m": (CARGO_W_AVG - CARGO_D) * W_CARGO_WET / CARGO_W,
         "density_fwd_t_m": (CARGO_W_AVG + CARGO_D) * W_CARGO_WET / CARGO_W,
         "linear_center_m": CARGO_C0, "linear_slope_half_diff_t_m": CARGO_D * W_CARGO_WET / CARGO_W,
         "centroid_m": CARGO_XG},
    ]
    for key, blk in BLOCKS.items():
        comp_defs.append({"key": key, "name": blk["name"], "mass_t": blk["mass_t"], "x_start_m": blk["x_start_m"],
                          "x_end_m": blk["x_end_m"], "model": "uniform",
                          "density_t_m": blk["mass_t"] / (blk["x_end_m"] - blk["x_start_m"]),
                          "centroid_m": blk["xg_target_m"]})
    # numerical Gauss check on load grid later; analytic totals here
    mass_sum = float(sum(c["mass_t"] for c in comp_defs))
    moment_sum = float(sum(c["mass_t"] * c["centroid_m"] for c in comp_defs))
    xg_calc = moment_sum / mass_sum
    # station table at 20 stations
    x_n = X20
    W_t_n = weight_density_total(x_n)
    return {
        "items_source": WGHT["items"],
        "empty_ship_allocation": {
            "note": f"空船 {EMPTY_W:.3f} t / Xg={EMPTY_XG:.3f} m：船体梯形基础 + 货舱区结构 + 尾机舱/上建集中项 + 首部结构，联立质量与一阶矩配平。",
            "hull_base_ratio_aft_to_fwd": HB_RATIO,
            "fractions": {"hull_base": FRAC_HB, "cargo_hold_structure": FRAC_CS,
                          "aft_machinery_deckhouse": FRAC_AFT, "forepeak_bow": FRAC_FORE},
            "base_centroids_m": {"hull_base": HB_XG, "cargo_hold_structure": CS_XG,
                                 "aft_machinery_deckhouse": AFT_XG, "forepeak_bow": FORE_XG},
        },
        "cargo_linear_model": {
            "x_start_m": CARGO_A, "x_end_m": CARGO_B, "center_m": CARGO_C0, "half_length_m": CARGO_H,
            "combined_weight_t": CARGO_W, "xg_target_m": CARGO_XG,
            "density_avg_t_m": CARGO_W_AVG, "density_half_diff_D_t_m": CARGO_D,
            "density_aft_end_t_m": CARGO_W_AVG - CARGO_D, "density_fwd_end_t_m": CARGO_W_AVG + CARGO_D,
            "note": f"货物与10%水份按同一线性密度形状 {CARGO_W:g} t 布置，Xg 精准命中 {CARGO_XG:.3f} m",
        },
        "components": comp_defs,
        "total_weight_target_t": W_TOTAL,
        "total_weight_integrated_t": rnd(mass_sum, 6),
        "weight_total_err_pct": rnd(abs(mass_sum - W_TOTAL) / W_TOTAL * 100.0, 8),
        "Xg_target_m": XG_TOTAL,
        "Xg_integrated_m": rnd(xg_calc, 8),
        "weight_xg_err_m": rnd(abs(xg_calc - XG_TOTAL), 10),
        "stations": [{"i": i, "x_mid_m": rnd(X20[i], 6), "w_t_per_m": rnd(W_t_n[i], 8),
                      "W_kN_per_m": rnd(G * W_t_n[i], 8)} for i in range(21)],
        "tail_mass_note": f"重量密度定义域与浮力积分域一致：x_mid ∈ [{X_AFT:g}, {X_FWD:g}] m；尾悬体段含空船梯形基础与尾部集中项。",
    }


# ---------------------------------------------------------------------------
# 5. 精确浮力积分（Simpson，主船体 + 尾悬体，独立于 20 站梯形）
# ---------------------------------------------------------------------------
def simpson_weights(n):
    w = np.ones(n + 1, dtype=float)
    w[1:-1:2] = 4.0
    w[2:-1:2] = 2.0
    return w / 3.0


NM_MAIN = 300
NT_TAIL = 24
XM_Q = np.linspace(XS_REF[0], XS_REF[-1], NM_MAIN + 1)
WM_Q = simpson_weights(NM_MAIN) * (XM_Q[1] - XM_Q[0])
XT_Q = np.linspace(X_AFT, XS_REF[0], NT_TAIL + 1)
WT_Q = simpson_weights(NT_TAIL) * (XT_Q[1] - XT_Q[0])


def zaxis_at(Ta, Tf, x):
    # Ta = draft at AP (x_mid=-27.5), Tf = draft at FP (x_mid=+27.5); 标距 L=55 m；
    # 尾悬体 x<-27.5 按同一纵倾线线性外延。
    return Ta + (Tf - Ta) * (x - XS_REF[0]) / L


def wave_y(xmid, r, kind):
    """Spec upward-positive trochoidal wave elevation relative to wave axis."""
    xmid = np.asarray(xmid, dtype=float)
    term = (math.pi * r * r / L) * (1.0 - np.cos(4.0 * math.pi * xmid / L))
    sgn = 1.0 if kind == "hog" else -1.0
    return sgn * r * np.cos(2.0 * math.pi * xmid / L) + term


def exact_integrals(Ta, Tf, kind=None, r=0.0):
    zm = zaxis_at(Ta, Tf, XM_Q)
    if kind is not None:
        zm = zm + wave_y(XM_Q, r, kind)
    Am = A_main_vec(XM_Q, zm)
    Vm = float(np.sum(WM_Q * Am))
    Mm = float(np.sum(WM_Q * Am * XM_Q))
    zt = zaxis_at(Ta, Tf, XT_Q)
    if kind is not None:
        zt = zt + wave_y(XT_Q, r, kind)
    At = A_total_vec(XT_Q, zt)
    Vt = float(np.sum(WT_Q * At))
    Mt = float(np.sum(WT_Q * At * XT_Q))
    V = Vm + Vt
    M = Mm + Mt
    return V, M, M / V, Vm, Vt


def waterplane_props(Tf, Ta):
    dz = 1e-4
    zm = zaxis_at(Ta, Tf, XM_Q)
    bm = (A_main_vec(XM_Q, zm + dz) - A_main_vec(XM_Q, zm - dz)) / (2.0 * dz)
    zt = zaxis_at(Ta, Tf, XT_Q)
    bt = (A_total_vec(XT_Q, zt + dz) - A_total_vec(XT_Q, zt - dz)) / (2.0 * dz)
    Aw = float(np.sum(WM_Q * bm) + np.sum(WT_Q * bt))
    Mx = float(np.sum(WM_Q * bm * XM_Q) + np.sum(WT_Q * bt * XT_Q))
    xf = Mx / Aw
    IL = float(np.sum(WM_Q * bm * (XM_Q - xf) ** 2) + np.sum(WT_Q * bt * (XT_Q - xf) ** 2))
    return {"Aw_m2": Aw, "Xf_mid_m": xf, "IL_m4": IL}


def build_static_equilibrium():
    Tf, Ta = TF_INIT, TA_INIT
    iters = []
    lam = 1.0
    for it in range(25):
        V, M, Xb, Vm, Vt = exact_integrals(Ta, Tf)
        Bmass = RHO * K_APP * V
        disp_err_signed = (Bmass - W_TOTAL) / W_TOTAL * 100.0
        xb_err_signed = (Xb - XG_TOTAL) / L * 100.0
        rec = {"iter": it, "Tf_m": rnd(Tf, 8), "Ta_m": rnd(Ta, 8),
               "V_main_0_20_m3": rnd(Vm, 6), "V_tail_overhang_m3": rnd(Vt, 6),
               "V_total_molded_m3": rnd(V, 6), "disp_mass_with_k_t": rnd(Bmass, 6),
               "disp_err_pct": rnd(abs(disp_err_signed), 6),
               "disp_err_signed_pct": rnd(disp_err_signed, 6),
               "Xb_mid_m": rnd(Xb, 8), "xb_err_pct_L": rnd(abs(xb_err_signed), 6),
               "xb_err_signed_pct_L": rnd(xb_err_signed, 6)}
        iters.append(rec)
        if abs(disp_err_signed) <= 1e-4 and abs(xb_err_signed) <= 1e-5:
            break
        wp = waterplane_props(Tf, Ta)
        Aw, xf, IL = wp["Aw_m2"], wp["Xf_mid_m"], wp["IL_m4"]
        R = IL / V
        d_sink = (W_TOTAL - Bmass) / (RHO * K_APP * Aw)
        dTf = d_sink + (XG_TOTAL - Xb) / R * (L / 2.0 - xf)
        dTa = d_sink - (XG_TOTAL - Xb) / R * (L / 2.0 + xf)
        # light damping safeguard if needed
        Tf_try = Tf + lam * dTf
        Ta_try = Ta + lam * dTa
        Vt_, Mt_, Xbt_, _, _ = exact_integrals(Ta_try, Tf_try)
        es = max(abs((RHO * K_APP * Vt_ - W_TOTAL) / W_TOTAL * 100.0) / 0.5,
                 abs((Xbt_ - XG_TOTAL) / L * 100.0) / 0.1)
        cur_s = max(abs(disp_err_signed) / 0.5, abs(xb_err_signed) / 0.1)
        if es > cur_s and lam > 0.25:
            lam *= 0.5
            Tf_try = Tf + lam * dTf
            Ta_try = Ta + lam * dTa
        rec["update"] = {"Aw_m2": rnd(Aw, 4), "Xf_mid_m": rnd(xf, 5), "IL_m4": rnd(IL, 2),
                         "R_long_m": rnd(R, 5), "d_sink_m": rnd(d_sink, 6),
                         "dTf_raw_m": rnd(dTf, 6), "dTa_raw_m": rnd(dTa, 6), "lambda": lam}
        Tf, Ta = float(Tf_try), float(Ta_try)
    # ensure convergence with a robust polish if guide iteration not tight enough
    V, M, Xb, Vm, Vt = exact_integrals(Ta, Tf)
    polish_used = False
    if abs((RHO * K_APP * V - W_TOTAL) / W_TOTAL) > 1e-6 or abs((Xb - XG_TOTAL) / L) > 1e-7:
        def fobj(p):
            V_, M_, _, _, _ = exact_integrals(p[0], p[1])
            return [V_ - V_REQ, M_ - V_REQ * XG_TOTAL]
        sol = root(fobj, [Ta, Tf], tol=1e-12)
        Ta, Tf = float(sol.x[0]), float(sol.x[1])
        polish_used = True
    V, M, Xb, Vm, Vt = exact_integrals(Ta, Tf)
    Bmass = RHO * K_APP * V
    disp_err_signed = (Bmass - W_TOTAL) / W_TOTAL * 100.0
    xb_err_signed = (Xb - XG_TOTAL) / L * 100.0
    wp = waterplane_props(Tf, Ta)
    Aw, xf, IL = wp["Aw_m2"], wp["Xf_mid_m"], wp["IL_m4"]
    R = IL / V
    # PDF initial waterline residual record
    V0, M0, Xb0, Vm0, Vt0 = exact_integrals(TA_INIT, TF_INIT)
    eq = {
        "Tf_m": rnd(Tf, 8), "Ta_m": rnd(Ta, 8),
        "mean_draft_m": rnd(0.5 * (Tf + Ta), 8), "trim_m": rnd(Ta - Tf, 8),
        "V_main_0_20_m3": rnd(Vm, 6), "V_tail_overhang_m3": rnd(Vt, 6),
        "V_total_molded_m3": rnd(V, 6), "disp_mass_with_k_t": rnd(Bmass, 6),
        "disp_err_pct": rnd(abs(disp_err_signed), 8), "disp_err_signed_pct": rnd(disp_err_signed, 8),
        "Xb_mid_m": rnd(Xb, 8), "xb_from_AP_m": rnd(Xb + HALF_L, 8),
        "Xg_mid_m": XG_TOTAL, "xb_err_pct_L": rnd(abs(xb_err_signed), 8),
        "xb_err_signed_pct_L": rnd(xb_err_signed, 8),
        "waterplane": {"Aw_m2": rnd(Aw, 4), "Xf_mid_m": rnd(xf, 5), "IL_m4": rnd(IL, 2),
                       "R_long_m": rnd(R, 5), "TPC_t_per_cm": rnd(RHO * Aw / 100.0, 5),
                       "MTC_t_m_per_cm_at_Lw57.8": rnd(RHO * IL / (100.0 * LWL), 5),
                       "MTC_t_m_per_cm_at_Lpp55": rnd(RHO * IL / (100.0 * L), 5)},
        "k_appendage": K_APP, "rho_t_m3": RHO, "g_m_s2": G,
    }
    initial = {
        "Tf_m": TF_INIT, "Ta_m": TA_INIT,
        "V_main_0_20_m3": rnd(Vm0, 6), "V_tail_overhang_m3": rnd(Vt0, 6),
        "V_total_molded_m3": rnd(V0, 6), "disp_mass_with_k_t": rnd(RHO * K_APP * V0, 6),
        "disp_err_pct": rnd(abs((RHO * K_APP * V0 - W_TOTAL) / W_TOTAL * 100.0), 6),
        "Xb_mid_m": rnd(Xb0, 8),
        "xb_err_pct_L": rnd(abs((Xb0 - XG_TOTAL) / L * 100.0), 6),
        "note": f"PDF {LOAD_CASE_SHORT}初始浮态；已满足 R1 门禁阈值，继续迭代到更高精度平衡态",
    }
    methods = {
        "iteration_method": "指导书(三)水线修正公式：dTf = d_sink + (Xg-Xb)/R*(L/2-xf); dTa = d_sink - (Xg-Xb)/R*(L/2+xf)",
        "guide_iterations_used": len(iters), "newton_polish_used": polish_used,
        "integral": f"主船体 0..20 站（L={L:g}m）300 区间 Simpson + 尾悬体段 24 区间 Simpson；全部乘以 k={K_APP:.6f}",
    }
    return {"method": methods, "iterations": iters, "equilibrium": eq, "pdf_initial_check": initial}


# ---------------------------------------------------------------------------
# 6. 载荷/剪力/弯矩精细积分（2 点 Gauss，每格 0.05m）
# ---------------------------------------------------------------------------
X_LOAD = np.round(np.arange(X_AFT, X_FWD + 1e-9, 0.05), 6)
NC = len(X_LOAD) - 1
DX_CELL = np.diff(X_LOAD)
R2 = 1.0 / math.sqrt(3.0)
XF = np.empty((NC, 2), dtype=float)
XF[:, 0] = X_LOAD[:-1] + DX_CELL * (0.5 - 0.5 * R2)
XF[:, 1] = X_LOAD[:-1] + DX_CELL * (0.5 + 0.5 * R2)
WF = np.repeat(DX_CELL[:, None] * 0.5, 2, axis=1)


def integrate_load(surface_fn, label, static_M_nodes=None):
    # Gauss integration per 0.05m cell
    zq = surface_fn(XF)
    Aq = A_total_vec(XF, zq)
    bq = G * RHO * K_APP * Aq          # kN/m
    Wq = G * weight_density_total(XF)  # kN/m
    qq = Wq - bq
    dN = np.sum(WF * qq, axis=1)
    N_nodes = np.zeros(NC + 1)
    N_nodes[1:] = np.cumsum(dN)
    dM = N_nodes[:-1] * DX_CELL + np.sum(WF * (X_LOAD[1:, None] - XF) * qq, axis=1)
    M_nodes = np.zeros(NC + 1)
    M_nodes[1:] = np.cumsum(dM)
    # node values
    zn = surface_fn(X_LOAD)
    An = A_total_vec(X_LOAD, zn)
    bn = G * RHO * K_APP * An
    Wn = G * weight_density_total(X_LOAD)
    qn = Wn - bn
    # mass check on Gauss grid
    Wt_g = weight_density_total(XF)
    mass_g = float(np.sum(WF * Wt_g))
    mom_g = float(np.sum(WF * Wt_g * XF))
    # extremes
    def extreme(arr):
        imax = int(np.argmax(arr))
        imin = int(np.argmin(arr))
        def pack(idx):
            return {"value": rnd(arr[idx], 4), "x_mid_m": rnd(X_LOAD[idx], 5),
                    "station_equiv": rnd((X_LOAD[idx] - XS_REF[0]) / DL, 3)}
        return {"max_positive": pack(imax), "max_negative": pack(imin),
                "max_abs": pack(int(np.argmax(np.abs(arr))))}
    N_abs = float(np.max(np.abs(N_nodes)))
    M_abs = float(np.max(np.abs(M_nodes)))
    closureN = abs(N_nodes[-1]) / N_abs * 100.0 if N_abs > 0 else 0.0
    closureM = abs(M_nodes[-1]) / M_abs * 100.0 if M_abs > 0 else 0.0
    # station table
    station_rows = []
    for i in range(21):
        x = X20[i]
        z_s = float(surface_fn(np.array([x]))[0])
        a_s = float(A_total_vec(np.array([x]), np.array([z_s]))[0])
        b_s = G * RHO * K_APP * a_s
        W_t = float(weight_density_total(np.array([x]))[0])
        W_s = G * W_t
        N_s = float(np.interp(x, X_LOAD, N_nodes))
        M_s = float(np.interp(x, X_LOAD, M_nodes))
        station_rows.append({
            "i": i, "x_mid_m": rnd(x, 5), "x_from_AP_m": rnd(x + HALF_L, 5),
            "surface_z_m": rnd(z_s, 5), "immersed_area_m2": rnd(a_s, 6),
            "W_t_per_m": rnd(W_t, 6), "W_kN_per_m": rnd(W_s, 5),
            "b_kN_per_m": rnd(b_s, 5), "q_kN_per_m": rnd(W_s - b_s, 5),
            "N_kN": rnd(N_s, 4), "M_kNm": rnd(M_s, 4),
        })
    # plotting grid (241 points)
    xp = np.linspace(X_AFT, X_FWD, 241)
    zp = surface_fn(xp)
    Ap = A_total_vec(xp, zp)
    bp = G * RHO * K_APP * Ap
    Wp = G * weight_density_total(xp)
    qp = Wp - bp
    Np = np.interp(xp, X_LOAD, N_nodes)
    Mp = np.interp(xp, X_LOAD, M_nodes)
    curves = {
        "x_mid_m": [rnd(v, 5) for v in xp],
        "W_kN_m": [rnd(v, 5) for v in Wp],
        "b_kN_m": [rnd(v, 5) for v in bp],
        "q_kN_m": [rnd(v, 5) for v in qp],
        "N_kN": [rnd(v, 4) for v in Np],
        "M_kNm": [rnd(v, 4) for v in Mp],
    }
    out = {
        "label": label,
        "integration": "每 0.05m 单元 2 点 Gauss；q=W-b 向下为正；N=∫q dx；M=∫N dx；中拱为正、中垂为负",
        "mass_check_at_T_target": {"integrated_weight_t": rnd(mass_g, 6),
                                   "integrated_xg_m": rnd(mom_g / mass_g, 7)},
        "extremes": {"N_kN": extreme(N_nodes), "M_kNm": extreme(M_nodes)},
        "ends": {"N_at_aft_m_kN": 0.0, "N_at_fwd_end_kN": rnd(N_nodes[-1], 5),
                 "M_at_aft_m_kNm": 0.0, "M_at_fwd_end_kNm": rnd(M_nodes[-1], 5),
                 "N_peak_abs_kN": rnd(N_abs, 4), "M_peak_abs_kNm": rnd(M_abs, 4),
                 "shear_closure_pct": rnd(closureN, 6), "moment_closure_pct": rnd(closureM, 6)},
        "stations": station_rows,
        "curves": curves,
    }
    return out, N_nodes, M_nodes


# ---------------------------------------------------------------------------
# 7. 麦卡尔法（修正网格 + 20 站标准表 + 阻尼迭代）
# ---------------------------------------------------------------------------
# 标准 20 站表权重：站 0 与站 20 面积折半
W20 = np.ones(21)
W20[0] = W20[-1] = 0.5
# 细分梯形网格：每站 4 细分（81 节点）
MSUB = 4
XREF_MAIN = np.linspace(XS_REF[0], XS_REF[-1], 20 * MSUB + 1)
NREF_MAIN = (XREF_MAIN + HALF_L) / DL
WREF_MAIN = np.ones_like(XREF_MAIN)
WREF_MAIN[0] = WREF_MAIN[-1] = 0.5
WREF_MAIN *= (1.0 / MSUB)  # 每个细分步长 DL/4 相对 DL 的权
# 尾悬体 12 细分（13 节点，含两端）
NTAIL_SUB = 12
XREF_TAIL = np.linspace(X_AFT, XS_REF[0], NTAIL_SUB + 1)
NREF_TAIL = (XREF_TAIL + HALF_L) / DL
WREF_TAIL = np.ones_like(XREF_TAIL)
WREF_TAIL[0] = WREF_TAIL[-1] = 0.5
WREF_TAIL *= ((XREF_TAIL[1] - XREF_TAIL[0]) / DL)
XREF_ALL = np.concatenate([XREF_MAIN, XREF_TAIL])
NREF_ALL = np.concatenate([NREF_MAIN, NREF_TAIL])
WREF_ALL = np.concatenate([WREF_MAIN, WREF_TAIL])


def sums_from_nodes(FA, dF, nodes, weights):
    s2 = float(np.sum(weights * FA))
    s3 = float(np.sum(weights * nodes * FA))
    s5 = float(np.sum(weights * dF))
    s6 = float(np.sum(weights * nodes * dF))
    s7 = float(np.sum(weights * nodes * nodes * dF))
    return {"sum2": s2, "sum3": s3, "sum5": s5, "sum6": s6, "sum7": s7}


def solve_muckle_system(sums, eps):
    A = np.array([[sums["sum5"] / eps, sums["sum6"] / (20.0 * eps)],
                  [sums["sum6"] / eps, sums["sum7"] / (20.0 * eps)]], dtype=float)
    rhs = np.array([V_REQ / DL - sums["sum2"],
                    V_REQ * (XG_TOTAL + HALF_L) / (DL * DL) - sums["sum3"]], dtype=float)
    try:
        sol = np.linalg.solve(A, rhs)
    except np.linalg.LinAlgError:
        sol = np.linalg.lstsq(A, rhs, rcond=None)[0]
    res = A @ sol - rhs
    return float(sol[0]), float(sol[1]), [float(res[0]), float(res[1])]


def solve_wave_state(kind, r, static_eq, static_M_nodes):
    eps = -0.5 if kind == "hog" else 0.5
    Tf_cur = float(static_eq["Tf_m"])
    Ta_cur = float(static_eq["Ta_m"])
    iterations = []
    # current exact check (for reference)
    Vcur, Mcur, Xbcur, _, _ = exact_integrals(Ta_cur, Tf_cur, kind, r)
    cur_score = max(abs((RHO * K_APP * Vcur - W_TOTAL) / W_TOTAL * 100.0) / 0.5,
                    abs((Xbcur - XG_TOTAL) / L * 100.0) / 0.1)
    stop_reason = "max_iterations"
    for it in range(35):
        # ---- 20 站标准表（教材表 3.5 格式） ----
        z20 = zaxis_at(Ta_cur, Tf_cur, X20) + wave_y(X20, r, kind)
        FA20 = A_main_vec(X20, z20)
        FB20 = A_main_vec(X20, z20 + eps)
        dF20 = FB20 - FA20
        sums_main20 = sums_from_nodes(FA20, dF20, I20, W20)
        # 尾悬体（同一 12 细分梯形）用于 20 站表的附加项
        zt_tab = zaxis_at(Ta_cur, Tf_cur, XREF_TAIL) + wave_y(XREF_TAIL, r, kind)
        FAt = A_total_vec(XREF_TAIL, zt_tab)
        FBt = A_total_vec(XREF_TAIL, zt_tab + eps)
        dFt = FBt - FAt
        sums_tail20 = sums_from_nodes(FAt, dFt, NREF_TAIL, WREF_TAIL)
        sums_total20 = {k: sums_main20[k] + sums_tail20[k] for k in sums_main20}
        xi0_20, b_20, resid20 = solve_muckle_system(sums_total20, eps)
        # table rows for JSON
        rows = []
        for i in range(21):
            rows.append({
                "i": i, "x_mid_m": rnd(X20[i], 5),
                "FA_m2": rnd(FA20[i], 6), "FB_m2": rnd(FB20[i], 6), "dF_m2": rnd(dF20[i], 6),
                "i_FA": rnd(I20[i] * FA20[i], 6), "i_dF": rnd(I20[i] * dF20[i], 6),
                "i2_dF": rnd(I20[i] * I20[i] * dF20[i], 6),
            })
        tail_rows = []
        for j in range(len(XREF_TAIL)):
            tail_rows.append({
                "x_mid_m": rnd(XREF_TAIL[j], 5), "station_index_i": rnd(NREF_TAIL[j], 6),
                "weight": rnd(WREF_TAIL[j], 6),
                "FA_m2": rnd(FAt[j], 6), "FB_m2": rnd(FBt[j], 6), "dF_m2": rnd(dFt[j], 6),
            })
        # ---- 细分梯形网格（实际求解用） ----
        z_ref = zaxis_at(Ta_cur, Tf_cur, XREF_ALL) + wave_y(XREF_ALL, r, kind)
        FA_ref = A_total_vec(XREF_ALL, z_ref)
        FB_ref = A_total_vec(XREF_ALL, z_ref + eps)
        dF_ref = FB_ref - FA_ref
        sums_ref = sums_from_nodes(FA_ref, dF_ref, NREF_ALL, WREF_ALL)
        xi0, b_val, resid_ref = solve_muckle_system(sums_ref, eps)
        # ---- 线搜索/阻尼，选最佳精确残差 ----
        best = None
        for lam in (1.0, 0.5, 0.25):
            Tf_try = Tf_cur + lam * (xi0 + b_val)
            Ta_try = Ta_cur + lam * xi0
            Vt_, Mt_, Xbt_, Vmt_, Vtt_ = exact_integrals(Ta_try, Tf_try, kind, r)
            disp_s = (RHO * K_APP * Vt_ - W_TOTAL) / W_TOTAL * 100.0
            xb_s = (Xbt_ - XG_TOTAL) / L * 100.0
            score = max(abs(disp_s) / 0.5, abs(xb_s) / 0.1)
            cand = {"lambda": lam, "Tf": Tf_try, "Ta": Ta_try, "V": Vt_, "M": Mt_, "Xb": Xbt_,
                    "Vm": Vmt_, "Vt": Vtt_, "disp_s": disp_s, "xb_s": xb_s, "score": score}
            if best is None or cand["score"] < best["score"] - 1e-12 or (
                    abs(cand["score"] - best["score"]) <= 1e-12 and lam > best["lambda"]):
                best = cand
        lam = best["lambda"]
        Tf_new, Ta_new = best["Tf"], best["Ta"]
        rec = {
            "iter": it, "Tf_before_m": rnd(Tf_cur, 8), "Ta_before_m": rnd(Ta_cur, 8),
            "epsilon_m": eps,
            "table_3_5_20st": {
                "rows": rows, "tail_rows": tail_rows,
                "sums_main": {k: rnd(v, 6) for k, v in sums_main20.items()},
                "sums_tail": {k: rnd(v, 6) for k, v in sums_tail20.items()},
                "sums_total": {k: rnd(v, 6) for k, v in sums_total20.items()},
                "xi0_m": rnd(xi0_20, 8), "b_m": rnd(b_20, 8),
                "df_raw_m": rnd(Tf_cur + xi0_20 + b_20, 8),
                "da_raw_m": rnd(Ta_cur + xi0_20, 8),
                "linear_residual": [rnd(resid20[0], 9), rnd(resid20[1], 9)],
            },
            "quadrature_refined": {
                "main_subdivisions_per_dL": MSUB, "tail_subintervals": NTAIL_SUB,
                "quadrature_node_count": int(len(XREF_ALL)),
                "sums": {k: rnd(v, 6) for k, v in sums_ref.items()},
                "xi0_m": rnd(xi0, 8), "b_m": rnd(b_val, 8),
                "linear_residual": [rnd(resid_ref[0], 11), rnd(resid_ref[1], 11)],
                "damping_lambda": lam,
                "df_solved_raw_m": rnd(Tf_cur + xi0 + b_val, 8),
                "da_solved_raw_m": rnd(Ta_cur + xi0, 8),
                "df_applied_m": rnd(Tf_new, 8), "da_applied_m": rnd(Ta_new, 8),
            },
            "xi0_m": rnd(xi0, 8), "b_m": rnd(b_val, 8),
            "df_m": rnd(Tf_cur + xi0 + b_val, 8), "da_m": rnd(Ta_cur + xi0, 8),
            "df_applied_m": rnd(Tf_new, 8), "da_applied_m": rnd(Ta_new, 8),
            "damping_lambda": lam,
            "check_after_update": {
                "V_main_0_20_m3": rnd(best["Vm"], 6), "V_tail_overhang_m3": rnd(best["Vt"], 6),
                "V_total_molded_m3": rnd(best["V"], 6),
                "disp_mass_with_k_t": rnd(RHO * K_APP * best["V"], 6),
                "disp_err_pct": rnd(abs(best["disp_s"]), 6),
                "disp_err_signed_pct": rnd(best["disp_s"], 6),
                "Xb_mid_m": rnd(best["Xb"], 8),
                "xb_err_pct_L": rnd(abs(best["xb_s"]), 6),
                "xb_err_signed_pct_L": rnd(best["xb_s"], 6),
            },
            "disp_err_pct": rnd(abs(best["disp_s"]), 6),
            "xb_err_pct_L": rnd(abs(best["xb_s"]), 6),
        }
        iterations.append(rec)
        Tf_cur, Ta_cur = float(Tf_new), float(Ta_new)
        cur_score = best["score"]
        converged = (abs(best["disp_s"]) <= 0.05 and abs(best["xb_s"]) <= 0.01)
        tiny_step = (abs(xi0) < 1e-5 and abs(b_val) < 1e-5)
        if converged:
            stop_reason = "converged_tight_tol(disp<=0.05%, xb<=0.01%L)"
            break
        if tiny_step:
            stop_reason = "step_tiny(linear correction < 1e-5m)"
            break
    # ---- post-Muckle exact nonlinear polish (remove refined-trapezoid quadrature floor) ----
    Tf_pre, Ta_pre = Tf_cur, Ta_cur
    Vp, Mp, Xbp, _, _ = exact_integrals(Ta_pre, Tf_pre, kind, r)
    polish_info = {"used": False, "Tf_before_m": rnd(Tf_pre, 8), "Ta_before_m": rnd(Ta_pre, 8),
                   "disp_err_before_pct": rnd(abs((RHO * K_APP * Vp - W_TOTAL) / W_TOTAL * 100.0), 7),
                   "xb_err_before_pct_L": rnd(abs((Xbp - XG_TOTAL) / L * 100.0), 7)}
    if abs((Vp - V_REQ) / V_REQ) > 1e-8 or abs((Xbp - XG_TOTAL) / L) > 1e-9:
        def _f_polish(p):
            Vp_, Mp_, _, _, _ = exact_integrals(float(p[0]), float(p[1]), kind, r)
            return [Vp_ - V_REQ, Mp_ - V_REQ * XG_TOTAL]
        solp = root(_f_polish, [Ta_pre, Tf_pre], tol=1e-12)
        if solp.success and np.linalg.norm(solp.fun) < 1e-5:
            Ta_pre, Tf_pre = float(solp.x[0]), float(solp.x[1])
            polish_info["used"] = True
            polish_info["method"] = "scipy.optimize.root (hybr) on exact Simpson integrals [V=V_req, M=V_req*Xg]"
            polish_info["Tf_after_m"] = rnd(Tf_pre, 8)
            polish_info["Ta_after_m"] = rnd(Ta_pre, 8)
    # ---- final equilibrium at polished wave axis ----
    Tf_fin, Ta_fin = Tf_pre, Ta_pre
    V_f, M_f, Xb_f, Vm_f, Vt_f = exact_integrals(Ta_fin, Tf_fin, kind, r)
    disp_signed = (RHO * K_APP * V_f - W_TOTAL) / W_TOTAL * 100.0
    xb_signed = (Xb_f - XG_TOTAL) / L * 100.0
    polish_info["disp_err_after_pct"] = rnd(abs(disp_signed), 9)
    polish_info["xb_err_after_pct_L"] = rnd(abs(xb_signed), 9)
    z_axis_20 = zaxis_at(Ta_fin, Tf_fin, X20)
    z_surf_20 = z_axis_20 + wave_y(X20, r, kind)
    # deck info requires f_deck; recompute
    f_deck = PchipInterpolator(XS_REF, STATIONS_DECK, extrapolate=True)
    z_deck_20 = np.array([float(f_deck(x)) for x in X20])
    z_cap_20 = z_deck_20 + CAMBER
    deck_edge_sub = [int(i) for i in range(21) if z_surf_20[i] > z_deck_20[i] + 1e-9]
    camber_cap_sub = [int(i) for i in range(21) if z_surf_20[i] >= z_cap_20[i] - 1e-9]
    # exact 20-station final equilibrium areas (actual nonlinear, not linearized)
    FC20 = A_main_vec(X20, z_surf_20)
    s2_act = float(np.sum(W20 * FC20))
    s3_act = float(np.sum(W20 * I20 * FC20))
    V_main_trap20 = DL * s2_act
    Xb_main_trap20_mid = DL * (s3_act - 10.0 * s2_act) / s2_act
    equilibrium = {
        "Tf_axis_m": rnd(Tf_fin, 8), "Ta_axis_m": rnd(Ta_fin, 8),
        "mean_axis_draft_m": rnd(0.5 * (Tf_fin + Ta_fin), 8),
        "axis_trim_m": rnd(Ta_fin - Tf_fin, 8),
        "V_main_0_20_m3": rnd(Vm_f, 6), "V_tail_overhang_m3": rnd(Vt_f, 6),
        "V_total_molded_m3": rnd(V_f, 6),
        "disp_mass_with_k_t": rnd(RHO * K_APP * V_f, 6),
        "disp_err_pct": rnd(abs(disp_signed), 8), "disp_err_signed_pct": rnd(disp_signed, 8),
        "Xb_mid_m": rnd(Xb_f, 8), "xb_from_AP_m": rnd(Xb_f + HALF_L, 8),
        "Xg_mid_m": XG_TOTAL, "xb_err_pct_L": rnd(abs(xb_signed), 8),
        "xb_err_signed_pct_L": rnd(xb_signed, 8),
        "deck_edge_submerged_stations": deck_edge_sub,
        "camber_cap_stations": camber_cap_sub,
        "z_surface_20_m": [rnd(v, 5) for v in z_surf_20],
        "z_deck_20_m": [rnd(v, 5) for v in z_deck_20],
        "z_deck_camber_20_m": [rnd(v, 5) for v in z_cap_20],
        "station_areas_equilibrium_m2": [rnd(v, 6) for v in FC20],
        "table_3_6_check": {
            "V_main_trapezoid20_m3": rnd(V_main_trap20, 5),
            "V_main_simpson_m3": rnd(Vm_f, 5),
            "Xb_main_trapezoid20_mid_m": rnd(Xb_main_trap20_mid, 5),
            "trapezoid20_vs_simpson_main_volume_diff_pct": rnd((V_main_trap20 - Vm_f) / Vm_f * 100.0, 5),
            "note": "教材20站梯形表3.6仅作复核；因本船首尾型线曲率大，20站梯形离散偏差约0.4%，平衡求解采用细分梯形(PCHIP 4细分/站)+尾悬体，已严格满足门限。",
        },
    }
    # load computation at final wave surface
    def surface_fn(x):
        return zaxis_at(Ta_fin, Tf_fin, x) + wave_y(x, r, kind)
    label = f"{'中拱' if kind == 'hog' else '中垂'} r={r:.2f}m"
    load, N_nodes, M_nodes = integrate_load(surface_fn, label)
    Mw_nodes = M_nodes - static_M_nodes
    def ext_mw(arr):
        imax = int(np.argmax(arr)); imin = int(np.argmin(arr)); iabs = int(np.argmax(np.abs(arr)))
        return {"max_positive": {"value_kNm": rnd(arr[imax], 3), "x_mid_m": rnd(X_LOAD[imax], 5), "station_equiv": rnd((X_LOAD[imax] - XS_REF[0]) / DL, 3)},
                "max_negative": {"value_kNm": rnd(arr[imin], 3), "x_mid_m": rnd(X_LOAD[imin], 5), "station_equiv": rnd((X_LOAD[imin] - XS_REF[0]) / DL, 3)},
                "amplitude_kNm": rnd(abs(arr[iabs]), 3),
                "at_midship_kNm": rnd(float(np.interp(0.0, X_LOAD, arr)), 3)}
    mw = ext_mw(Mw_nodes)
    mw["sign_convention"] = "Mw = M_total - M_static；中拱为正、中垂为负"
    mw["ratio_to_CCS2026"] = rnd(mw["amplitude_kNm"] / CCS_MW_REF, 4)
    load["Mw"] = mw
    # add Mw to curves
    xp = np.array(load["curves"]["x_mid_m"], dtype=float)
    load["curves"]["Mw_kNm"] = [rnd(float(np.interp(x, X_LOAD, Mw_nodes)), 4) for x in xp]
    result = {
        "label": label, "kind": kind, "r_m": r, "wave_height_m": 2.0 * r, "lambda_m": L,
        "epsilon_m": eps,
        "wave_profile_y_20_m": [rnd(float(v), 6) for v in wave_y(X20, r, kind)],
        "muckle_iteration_method": f"每轮在20站标准表(站0/20折半)之外，采用PCHIP细分梯形(主船体4细分/站 + 尾悬体12细分)列∑2~∑7解ξ0,b，并线搜索阻尼更新波轴线；尾悬体与k={K_APP:.6f}全程计入。",
        "iterations_count": len(iterations),
        "stop_reason": stop_reason,
        "muckle_iterations": iterations,
        "post_muckle_polish": polish_info,
        "equilibrium": equilibrium,
        "load": load,
    }
    return result


# ---------------------------------------------------------------------------
# 8. Main assembly
# ---------------------------------------------------------------------------
def main():
    t0 = time.time()
    print("[M1] building Bonjean validation & 20-station table ...")
    bonjean_val = build_bonjean_validation()
    bonjean_20 = build_bonjean_20()
    print(f"      0..10 validation max rel err = {bonjean_val['max_rel_err_pct']:.6f}%")

    print("[M1] building weight distribution ...")
    weight = build_weight_distribution()

    print("[M1] solving static equilibrium ...")
    static = build_static_equilibrium()
    seq = static["equilibrium"]
    print(f"      static: Tf={seq['Tf_m']:.4f} Ta={seq['Ta_m']:.4f} disp_err={seq['disp_err_pct']:.5f}% xb_err={seq['xb_err_pct_L']:.5f}%L")
    # static load
    def static_surface(x):
        return zaxis_at(seq["Ta_m"], seq["Tf_m"], x)
    static_load, static_N_nodes, static_M_nodes = integrate_load(static_surface, f"静水（2026 {NAV_ZONE[:2]}{LOAD_CASE_SHORT}平衡）")
    static["load"] = static_load
    print(f"      static closure: N={static_load['ends']['shear_closure_pct']:.5f}% M={static_load['ends']['moment_closure_pct']:.5f}%")

    wave_states = {}
    for r, key in [(WAVE_R_PRIMARY, "r_1.25"), (WAVE_R_COMPARE, "r_2.50")]:
        wave_states[key] = {}
        for kind in ("hog", "sag"):
            print(f"[M1] Muckle wave state {key} {kind} ...")
            st = solve_wave_state(kind, r, seq, static_M_nodes)
            wave_states[key][kind] = st
            eq = st["equilibrium"]
            print(f"      Tf={eq['Tf_axis_m']:.4f} Ta={eq['Ta_axis_m']:.4f} iters={st['iterations_count']} "
                  f"disp={eq['disp_err_pct']:.4f}% xb={eq['xb_err_pct_L']:.4f}%L Mw={st['load']['Mw']['amplitude_kNm']:.1f} kNm")

    # CCS comparison
    ccs_states = {}
    for rkey, rval in [("r_1.25", WAVE_R_PRIMARY), ("r_2.50", WAVE_R_COMPARE)]:
        for kind in ("hog", "sag"):
            st = wave_states[rkey][kind]
            mw_amp = st["load"]["Mw"]["amplitude_kNm"]
            ccs_states[f"{rkey}_{kind}"] = {
                "r_m": rval, "kind": kind,
                "Mw_amplitude_kNm": mw_amp,
                "Mw_ratio_to_CCS2026": rnd(mw_amp / CCS_MW_REF, 4),
                "M_max": st["load"]["extremes"]["M_kNm"]["max_positive"],
                "M_min": st["load"]["extremes"]["M_kNm"]["max_negative"],
                "N_max": st["load"]["extremes"]["N_kN"]["max_positive"],
                "N_min": st["load"]["extremes"]["N_kN"]["max_negative"],
                "disp_err_pct": st["equilibrium"]["disp_err_pct"],
                "xb_err_pct_L": st["equilibrium"]["xb_err_pct_L"],
                "shear_closure_pct": st["load"]["ends"]["shear_closure_pct"],
                "moment_closure_pct": st["load"]["ends"]["moment_closure_pct"],
            }
    comp_states = {
        "static": {
            "Tf_m": seq["Tf_m"], "Ta_m": seq["Ta_m"],
            "disp_err_pct": seq["disp_err_pct"], "xb_err_pct_L": seq["xb_err_pct_L"],
            "N_max": static_load["extremes"]["N_kN"]["max_positive"],
            "N_min": static_load["extremes"]["N_kN"]["max_negative"],
            "M_max": static_load["extremes"]["M_kNm"]["max_positive"],
            "M_min": static_load["extremes"]["M_kNm"]["max_negative"],
            "shear_closure_pct": static_load["ends"]["shear_closure_pct"],
            "moment_closure_pct": static_load["ends"]["moment_closure_pct"],
        }
    }
    comp_states.update(ccs_states)

    summary = {
        "bonjean_pdf_max_rel_err_pct": bonjean_val["max_rel_err_pct"],
        "weight_total_err_pct": weight["weight_total_err_pct"],
        "weight_xg_err_m": weight["weight_xg_err_m"],
        "static_Tf_m": seq["Tf_m"], "static_Ta_m": seq["Ta_m"],
        "static_disp_err_pct": seq["disp_err_pct"], "static_xb_err_pct_L": seq["xb_err_pct_L"],
        "CCS2026_Mw_ref_kNm": CCS_MW_REF,
        "states": comp_states,
    }

    out = {
        "meta": {
            "schema": "design1_results_v1",
            "generated_by": "scripts/calc/calc_design1.py",
            "spec_version": spec.get("schema_version"),
            "ship": spec["project"]["ship_name"],
            "rule_basis": spec["project"]["rule_basis"],
            "navigation_zone": NAV_ZONE,
            "load_case": LOAD_CASE,
            "weight_dist_mode": WEIGHT_DIST_MODE,
            "terminology": "邦戎曲线（Bonjean curves）",
            "coordinate_system": f"x_mid: midship=0, forward positive, aft negative (m); z: baseline=0, upward positive (m); x_AP = x_mid + {HALF_L:g} (station 0=AP, station 20=FP, ΔL={DL:g}m)",
            "unit_system": f"mass t; length m; force kN (g={G:g}); moment kN·m; volume m³; ρ={RHO:g} t/m³; k={K_APP:.6f}",
            "sign_convention": "q=W-b downward positive; N=∫q dx from aft to forward; M=∫N dx; hogging (中拱) positive, sagging (中垂) negative; Mw=M_total-M_static",
            "wave": f"坦谷波 λ=L={L:.1f}m；主工况 r={WAVE_R_PRIMARY}m (2026 A级)；对照 r={WAVE_R_COMPARE}m；中拱 y=+r cos(2πx/L)+(πr²/L)(1-cos(4πx/L))；中垂 y=-r cos(...)+...；y 向上为正",
            "deck_capping": bonjean_20["deck_capping_rule"],
            "forbidden_typo_scan": "本文件及全部脚本禁止出现旧指导书错别字（已由 r1 gate 全文扫描）",
            "runtime_s": rnd(time.time() - t0, 2),
        },
        "inputs_lock": {
            "principal_dims": dims,
            "loading_departure_A": WGHT,
            "design_switches": spec["design_switches"],
            "total_weight_t": W_TOTAL, "Xg_mid_m": XG_TOTAL,
            "V_molded_required_m3": rnd(V_REQ, 6), "k_appendage": K_APP,
        },
        "summary": summary,
        "bonjean_validation_0_to_10": bonjean_val,
        "bonjean_20st": bonjean_20,
        "weight_distribution": weight,
        "static_equilibrium": static,
        "wave_states": wave_states,
        "comparison": {
            "CCS2026_2_2_4_5_Mw_ref_kNm": CCS_MW_REF,
            "CCS_note": f"CCS 2026 §2.2.4.5 波浪附加弯矩基准 {CCS_MW_REF:,.0f} kN·m（A级 a_w=1.0, 规则 Cb 截断 {CB_RULE:g}）；本计算未做史密斯修正，按教材说明通常偏高约15%~35%。",
            "states": comp_states,
            "r250_vs_r125": {k: {
                "Mw_r250_hog_kNm": ccs_states["r_2.50_hog"]["Mw_amplitude_kNm"],
                "Mw_r125_hog_kNm": ccs_states["r_1.25_hog"]["Mw_amplitude_kNm"],
                "ratio_hog": rnd(ccs_states["r_2.50_hog"]["Mw_amplitude_kNm"] / ccs_states["r_1.25_hog"]["Mw_amplitude_kNm"], 4),
                "Mw_r250_sag_kNm": ccs_states["r_2.50_sag"]["Mw_amplitude_kNm"],
                "Mw_r125_sag_kNm": ccs_states["r_1.25_sag"]["Mw_amplitude_kNm"],
                "ratio_sag": rnd(ccs_states["r_2.50_sag"]["Mw_amplitude_kNm"] / ccs_states["r_1.25_sag"]["Mw_amplitude_kNm"], 4),
            } for k in ["summary_ratios"]},
        },
    }
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(to_builtin(out), ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[M1] wrote {OUT_PATH} ({OUT_PATH.stat().st_size} bytes) in {time.time() - t0:.2f}s")
    print("[M1] static:", json.dumps(to_builtin(comp_states["static"]), ensure_ascii=False))
    for k in ["r_1.25_hog", "r_1.25_sag", "r_2.50_hog", "r_2.50_sag"]:
        print("[M1]", k, json.dumps(to_builtin({kk: comp_states[k][kk] for kk in ["disp_err_pct", "xb_err_pct_L", "Mw_amplitude_kNm", "Mw_ratio_to_CCS2026", "shear_closure_pct", "moment_closure_pct"]}), ensure_ascii=False))


if __name__ == "__main__":
    main()
