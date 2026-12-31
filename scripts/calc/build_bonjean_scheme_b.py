# -*- coding: utf-8 -*-
"""Classic A1 (841x594 mm) '1号坐标纸' Bonjean Curves Generator (PNG + PDF + DXF).

Reads ALL geometry, equilibrium, wave profiles, and 21-station immersed areas dynamically
from a design1_results.json produced by calc_design1.py (zero hardcoded calculation results,
zero hardcoded ship names, personal identities, or local AutoCAD paths).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import random
import shutil
import subprocess
import time
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pymupdf

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "Noto Sans CJK SC", "DejaVu Sans"]
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["ps.fonttype"] = 42

# Exact A1 Paper Geometry (mm)
PW, PH = 841.0, 594.0
BX0, BY0, BX1, BY1 = 25.0, 10.0, 831.0, 584.0
GX0, GX1 = 58.0, 682.0
Z_BL_MM = 216.0
GY0, GY1 = Z_BL_MM, Z_BL_MM + 325.0  # 325 mm tall plot area


def _pick_x_scale(l_pp: float, aft_ov: float, fwd_ov: float) -> float:
    """Choose a clean round engineering mm/m scale fitting X_AP_MM..GX1 with curve room."""
    usable = (GX1 - 88.0 - 44.0) / max(l_pp + fwd_ov, 1.0)
    if l_pp + aft_ov <= 59.0 and 10.0 <= (GX1 - 60.0) / max(l_pp + aft_ov + fwd_ov, 1.0):
        return 10.0
    for s in (10.0, 8.0, 7.5, 6.0, 5.0, 4.0, 3.0, 2.5, 2.0):
        if s <= usable:
            return s
    return max(1.0, round(usable, 2))


def _pick_z_scale(d_m: float, curve_z_max: float) -> tuple[float, float]:
    z_max = max(6.5, math.ceil((max(d_m + 1.4, curve_z_max) + 0.1) * 2.0) / 2.0)
    if abs(z_max - 6.5) < 1e-6:
        return 6.5, 50.0
    return z_max, round(325.0 / z_max, 2)


def _pick_a_scale(x_ap_mm: float, x_scale: float, x20: np.ndarray, half_l: float, curve_a: np.ndarray) -> float:
    avail = max(10.0, GX1 - 1.5 - (x_ap_mm + (float(x20[-1]) + half_l) * x_scale))
    max_a = max(float(curve_a[-1].max()), 1.0)
    # Also ensure every interior station fits inside GX1
    for i in range(len(x20)):
        rem = GX1 - 1.5 - (x_ap_mm + (float(x20[i]) + half_l) * x_scale)
        st_max = float(curve_a[i].max())
        if st_max > 0:
            avail = min(avail, rem * (max_a / st_max))
    raw = avail / max_a
    for s in (2.0, 1.5, 1.25, 1.0, 0.8, 0.5, 0.4, 0.25):
        if s <= raw + 1e-9:
            return s
    return max(0.1, round(raw, 3))


def _find_accore(explicit: str | None) -> Path | None:
    if explicit:
        p = Path(explicit)
        return p if p.exists() else None
    env_p = os.environ.get("AUTOCAD_ACCORE")
    if env_p and Path(env_p).exists():
        return Path(env_p)
    found = shutil.which("accoreconsole") or shutil.which("accoreconsole.exe")
    if found:
        return Path(found)
    return None


def _wave_y(xmid: np.ndarray, l_pp: float, r: float, kind: str) -> np.ndarray:
    term = (math.pi * r * r / l_pp) * (1.0 - np.cos(4.0 * math.pi * xmid / l_pp))
    sgn = 1.0 if kind == "hog" else -1.0
    return sgn * r * np.cos(2.0 * math.pi * xmid / l_pp) + term


def _zaxis(ta: float, tf: float, xmid: np.ndarray, half_l: float, l_pp: float) -> np.ndarray:
    return ta + (tf - ta) * (xmid + half_l) / l_pp


def _build_table_rows(data: dict) -> list[tuple[str, list[float]]]:
    bj = data["bonjean_20st"]
    pd = data["inputs_lock"]["principal_dims"]
    curve_z = np.array(bj["curve_z_m"], dtype=float)
    curve_a = np.array(bj["curve_area_m2"], dtype=float)
    d_des = float(pd["d_design_m"])
    d_m = float(pd["D_m"])
    n_st = len(bj["stations"])
    by_lv = bj.get("area_table_m2_by_levels", {})

    rows: list[tuple[str, list[float]]] = []
    for z_lv, lbl in [
        (0.50, "0.50 m"),
        (1.00, "1.00 m"),
        (2.00, "2.00 m"),
        (3.00, "3.00 m"),
        (d_des, f"{d_des:.2f} m (设计)"),
        (d_m, f"{d_m:.2f} m (型深)"),
    ]:
        lv_key = f"{z_lv:g}"
        if lv_key in by_lv:
            vals = [float(v) for v in by_lv[lv_key]]
        else:
            vals = [float(np.interp(z_lv, curve_z, curve_a[i])) for i in range(n_st)]
        rows.append((lbl, vals))
    rows.append(("甲板边线", [float(s["area_at_main_deck_m2"]) for s in bj["stations"]]))
    rows.append(("静水平衡", [float(s["immersed_area_m2"]) for s in data["static_equilibrium"]["load"]["stations"]]))
    rows.append(("中拱平衡", [float(s["immersed_area_m2"]) for s in data["wave_states"]["r_1.25"]["hog"]["load"]["stations"]]))
    rows.append(("中垂平衡", [float(s["immersed_area_m2"]) for s in data["wave_states"]["r_1.25"]["sag"]["load"]["stations"]]))
    return rows


def generate_bonjean_a1(
    d1_json: Path,
    out_dir: Path,
    ship_name: str = "",
    drawing_no: str = "",
    class_name: str = "",
    author: str = "",
    student_id: str = "",
    advisor: str = "",
    date_text: str = "2026.12",
    load_case: str = "",
    no_autocad: bool = False,
    accore_path: str | None = None,
) -> dict:
    data = json.loads(d1_json.read_text(encoding="utf-8"))
    out_dir.mkdir(parents=True, exist_ok=True)
    pd = data["inputs_lock"]["principal_dims"]
    meta_d = data.get("meta", {})

    ship_name = ship_name or str(meta_d.get("ship") or "Ship")
    class_name = class_name or str(meta_d.get("class_name") or "")
    load_case = load_case or str(meta_d.get("load_case") or "满载出港工况")
    lc_short = load_case.replace("工况", "").strip()
    drawing_no = drawing_no or "S1-110-01"

    l_pp = float(pd["LPP_m"])
    half_l = 0.5 * l_pp
    l_oa = float(pd.get("LOA_m", l_pp))
    b_m = float(pd["B_m"])
    d_m = float(pd["D_m"])
    d_des = float(pd["d_design_m"])
    d_ref = pd.get("d_B_ref_m")
    f_camber = float(pd.get("camber_f_m", 0.0))
    k_app = float(pd["shell_appendage_factor_k"])
    aft_ov = float(pd.get("aft_overhang_m", 0.0))
    fwd_ov = float(pd.get("fwd_overhang_wl5_m", 0.0))

    bj = data["bonjean_20st"]
    curve_z = np.array(bj["curve_z_m"], dtype=float)
    curve_a = np.array(bj["curve_area_m2"], dtype=float)
    deck_z = np.array(bj["deck_line_20"]["z_deck_m"], dtype=float)
    deck_cap_z = np.array(bj["deck_line_20"]["z_deck_camber_m"], dtype=float)
    tail_info = bj.get("tail_overhang") or {}
    tail_vol = tail_info.get("at_T451_volume_m3")
    if tail_vol is None:
        # Fallback to first volume key if ship draft differs from 4.51 m
        for tk, tv in tail_info.items():
            if "volume_m3" in tk and isinstance(tv, (int, float)):
                tail_vol = tv
                break
    n_st = len(bj["stations"])
    dl_m = l_pp / max(n_st - 1, 1)
    x20 = np.array([-half_l + i * dl_m for i in range(n_st)])
    x_tail = -half_l - aft_ov
    x_fwd = half_l + fwd_ov

    seq = data["static_equilibrium"]["equilibrium"]
    shog = data["wave_states"]["r_1.25"]["hog"]["equilibrium"]
    ssag = data["wave_states"]["r_1.25"]["sag"]["equilibrium"]
    r_main = float(data["wave_states"]["r_1.25"]["hog"]["r_m"])
    disp_t = float(seq["disp_mass_with_k_t"])
    xg_mid = float(seq["Xg_mid_m"])

    x_scale = _pick_x_scale(l_pp, aft_ov, fwd_ov)
    x_ap_mm = max(GX0 + 2.0 + aft_ov * x_scale, 88.0) if aft_ov > 0 else 72.0
    z_max, z_scale = _pick_z_scale(d_m, float(curve_z.max()))
    a_scale = _pick_a_scale(x_ap_mm, x_scale, x20, half_l, curve_a)

    def xm(xmid: float) -> float:
        return x_ap_mm + (float(xmid) + half_l) * x_scale

    def ym(z_val: float) -> float:
        return Z_BL_MM + float(z_val) * z_scale

    max_ax = max(xm(x20[i]) + a_scale * float(curve_a[i].max()) for i in range(n_st))
    if max_ax > GX1 - 0.5:
        raise RuntimeError(f"Bonjean curve exceeds GX1: {max_ax:.1f} > {GX1:.1f}")

    rows = _build_table_rows(data)
    xs = np.linspace(x_tail, x_fwd, 241)
    zh_ax = _zaxis(shog["Ta_axis_m"], shog["Tf_axis_m"], xs, half_l, l_pp)
    zs_ax = _zaxis(ssag["Ta_axis_m"], ssag["Tf_axis_m"], xs, half_l, l_pp)
    z_hog = zh_ax + _wave_y(xs, l_pp, r_main, "hog")
    z_sag = zs_ax + _wave_y(xs, l_pp, r_main, "sag")
    z_sta = _zaxis(seq["Ta_m"], seq["Tf_m"], xs, half_l, l_pp)
    ta_s, tf_s = float(seq["Ta_m"]), float(seq["Tf_m"])

    x_ratio_txt = f"1:{1000.0 / x_scale:g}"
    z_ratio_txt = f"1:{1000.0 / z_scale:g}"
    a_unit_txt = f"1 mm = {1.0 / a_scale:.2f} m²"

    out_png = out_dir / "bonjean_20st.png"
    out_pdf = out_dir / "bonjean_20st.pdf"
    out_dxf = out_dir / "bonjean_20st.dxf"

    # ---------------- Matplotlib A1 PNG + PDF ----------------
    fig = plt.figure(figsize=(PW / 25.4, PH / 25.4), dpi=200)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(0.0, PW)
    ax.set_ylim(0.0, PH)
    ax.axis("off")

    ax.add_patch(Rectangle((0, 0), PW, PH, fc="white", ec="none", zorder=0))
    ax.add_patch(Rectangle((0.5, 0.5), PW - 1.0, PH - 1.0, fc="none", ec="#222222", lw=0.6, zorder=1))
    ax.add_patch(Rectangle((BX0, BY0), BX1 - BX0, BY1 - BY0, fc="none", ec="#111111", lw=1.6, zorder=2))

    ax.text(0.5 * (BX0 + BX1), 566.5, f"{ship_name} 邦戎曲线图", ha="center", va="center",
            fontsize=24, fontweight="bold", color="#111111", zorder=5)
    ax.text(0.5 * (BX0 + BX1), 553.0,
            f"（{n_st - 1} 站，A1 1 号毫米坐标纸，CCS 2026 A 级航区{lc_short} r = {r_main:.2f} m；"
            f"船长 {x_ratio_txt}，水线 {z_ratio_txt}，面积 {a_unit_txt}）",
            ha="center", va="center", fontsize=11.0, color="#333333", zorder=5)

    ax.add_patch(Rectangle((GX0, GY0), GX1 - GX0, GY1 - GY0, fc="#fffdf7", ec="#c96f32", lw=1.0, zorder=1))
    for x in np.arange(GX0 + 1.0, GX1, 1.0):
        dx = x - GX0
        if abs(dx % 10.0) < 1e-6:
            ax.plot([x, x], [GY0, GY1], color="#df8f58", lw=0.45, alpha=0.88, zorder=1.2)
        elif abs(dx % 5.0) < 1e-6:
            ax.plot([x, x], [GY0, GY1], color="#ebb186", lw=0.28, alpha=0.82, zorder=1.1)
        else:
            ax.plot([x, x], [GY0, GY1], color="#f5d1b5", lw=0.14, alpha=0.72, zorder=1.05)
    for y in np.arange(GY0 + 1.0, GY1, 1.0):
        dy = y - GY0
        if abs(dy % 10.0) < 1e-6:
            ax.plot([GX0, GX1], [y, y], color="#df8f58", lw=0.45, alpha=0.88, zorder=1.2)
        elif abs(dy % 5.0) < 1e-6:
            ax.plot([GX0, GX1], [y, y], color="#ebb186", lw=0.28, alpha=0.82, zorder=1.1)
        else:
            ax.plot([GX0, GX1], [y, y], color="#f5d1b5", lw=0.14, alpha=0.72, zorder=1.05)

    if aft_ov > 1e-6:
        tx0, tx1 = xm(x_tail), xm(-half_l)
        ax.add_patch(Rectangle((tx0, GY0), tx1 - tx0, GY1 - GY0, fc="#dbeaf7", ec="none", alpha=0.46, zorder=1.3))
        ax.plot([tx0, tx0], [GY0, GY1], color="#305a7d", lw=0.95, ls="-.", zorder=1.8)
        ax.text(0.5 * (tx0 + tx1), GY0 + 14.0, f"尾悬体\n{x_tail:.1f}\n~\n{-half_l:.1f}m\n(另计)", ha="center", va="bottom",
                fontsize=8.0, color="#1d4868", linespacing=1.15,
                bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#8aaac7", lw=0.6, alpha=0.94), zorder=6)

    ax.plot([GX0, GX1], [GY0, GY0], color="#111111", lw=1.15, zorder=2.5)
    ax.text(GX0 - 2.0, GY0, "BL", ha="right", va="center", fontsize=9.0, fontweight="bold", color="#111111")
    for i in range(n_st):
        xs_i = xm(x20[i])
        ax.plot([xs_i, xs_i], [GY0, GY1], color="#3b3b3b", lw=0.48, alpha=0.70, zorder=1.6)
        ax.plot([xs_i, xs_i], [GY0 - 2.0, GY0], color="#111111", lw=0.7, zorder=2.5)
        ax.text(xs_i, GY0 - 5.5, str(i), ha="center", va="center", fontsize=8.8, fontweight="bold", color="#111111")

    wl_cfgs = [
        (0.50, "0.50 m", "#555555", 0.45, ":", 0.0),
        (1.00, "1.00 m", "#555555", 0.45, ":", 0.0),
        (2.00, "2.00 m", "#555555", 0.45, ":", 0.0),
        (3.00, "3.00 m", "#555555", 0.45, ":", 0.0),
        (d_des, f"{d_des:.2f} m(设计)", "#0b5f7a", 0.72, "--", -2.2),
        (d_m, f"{d_m:.2f} m(型深)", "#2e7d32", 0.65, "--", 0.0),
    ]
    if isinstance(d_ref, (int, float)) and abs(float(d_ref) - d_des) > 0.02 and abs(float(d_ref) - d_m) > 0.02:
        wl_cfgs.append((float(d_ref), f"{float(d_ref):.2f} m(型值)", "#666666", 0.45, ":", +1.4))
    if z_max >= 6.0:
        wl_cfgs.append((6.00, "6.00 m", "#555555", 0.45, ":", 0.0))
    for zv, lab, col, lw, ls, dy_lbl in wl_cfgs:
        if zv > z_max:
            continue
        yv = ym(zv)
        ax.plot([GX0, GX1], [yv, yv], color=col, lw=lw, ls=ls, alpha=0.80, zorder=1.7)
        ax.text(GX0 - 1.8, yv + dy_lbl, lab, ha="right", va="center", fontsize=8.0, color=col, zorder=5)

    for i in range(n_st):
        x0 = xm(x20[i])
        dz = float(deck_z[i])
        bm = curve_z <= dz + 1e-9
        zb, ab = curve_z[bm], curve_a[i, bm]
        if len(zb) == 0 or zb[-1] < dz - 1e-6:
            ad = float(np.interp(dz, curve_z, curve_a[i]))
            zb, ab = np.append(zb, dz), np.append(ab, ad)
        else:
            ad = float(ab[-1])
        ax.plot(x0 + a_scale * ab, [ym(v) for v in zb], color="#111111", lw=0.88, ls="-", zorder=3.0)
        am = curve_z > dz + 1e-9
        if np.any(am):
            za, aa = np.insert(curve_z[am], 0, dz), np.insert(curve_a[i, am], 0, ad)
            ax.plot(x0 + a_scale * aa, [ym(v) for v in za], color="#444444", lw=0.65, ls="--", zorder=2.9)

    ax.plot([xm(x) for x in x20], [ym(v) for v in deck_z], color="#2e7d32", lw=1.35, ls="-", zorder=3.8)
    ax.plot([xm(x) for x in x20], [ym(v) for v in deck_cap_z], color="#558b2f", lw=0.90, ls=":", zorder=3.7)

    xp = [xm(x) for x in xs]
    ax.plot(xp, [ym(v) for v in z_sta], color="#0b3d91", lw=1.25, ls="-", zorder=4.2)
    ax.text(xm(-half_l + 0.5) + 1.5, ym(ta_s) + 2.2, f"静水 Ta={ta_s:.3f}m (AP)",
            ha="left", va="bottom", fontsize=7.6, color="#0b3d91", fontweight="bold",
            bbox=dict(boxstyle="square,pad=0.1", fc="#fffdf7", ec="none", alpha=0.88), zorder=6)
    ax.text(xm(half_l - 0.5) - 1.5, ym(tf_s) - 2.2, f"Tf={tf_s:.3f}m (FP)",
            ha="right", va="top", fontsize=7.6, color="#0b3d91", fontweight="bold",
            bbox=dict(boxstyle="square,pad=0.1", fc="#fffdf7", ec="none", alpha=0.88), zorder=6)
    ax.plot(xp, [ym(v) for v in zh_ax], color="#c62828", lw=0.60, ls=":", alpha=0.85, zorder=4.0)
    ax.plot(xp, [ym(v) for v in zs_ax], color="#6a1b9a", lw=0.60, ls=":", alpha=0.85, zorder=4.0)
    ax.plot(xp, [ym(v) for v in z_hog], color="#c62828", lw=1.20, ls="-", zorder=4.3)
    ax.plot(xp, [ym(v) for v in z_sag], color="#6a1b9a", lw=1.20, ls="-", zorder=4.3)

    ax.text(xm(0.08 * half_l), ym(float(np.interp(0.08 * half_l, xs, z_hog))) + 2.5, f"中拱波面 (r={r_main:.2f}m)",
            ha="center", va="bottom", fontsize=8.0, color="#c62828",
            bbox=dict(boxstyle="square,pad=0.12", fc="#fffdf7", ec="none", alpha=0.85), zorder=6)
    ax.text(xm(0.0), ym(float(np.interp(0.0, xs, z_sag))) - 2.5, f"中垂波面 (r={r_main:.2f}m)",
            ha="center", va="top", fontsize=8.0, color="#6a1b9a",
            bbox=dict(boxstyle="square,pad=0.12", fc="#fffdf7", ec="none", alpha=0.85), zorder=6)

    # Sidebar
    SX0, SX1 = 691.0, 825.0
    SCW = SX1 - SX0

    def draw_kv_table(y_top, title, header, data_rows, row_h=7.4, col_fracs=(0.54, 0.46)):
        ax.text(0.5 * (SX0 + SX1), y_top + 3.8, title, ha="center", va="center", fontsize=10.0, fontweight="bold")
        tot_h = row_h * (len(data_rows) + 1)
        ax.add_patch(Rectangle((SX0, y_top - tot_h), SCW, tot_h, fc="white", ec="#222222", lw=0.85, zorder=3))
        xs_c = [SX0]
        for cf in col_fracs:
            xs_c.append(xs_c[-1] + SCW * cf)
        for xc in xs_c[1:-1]:
            ax.plot([xc, xc], [y_top - tot_h, y_top], color="#444444", lw=0.5, zorder=3.5)
        for r_idx in range(1, len(data_rows) + 1):
            yr = y_top - r_idx * row_h
            ax.plot([SX0, SX1], [yr, yr], color="#666666", lw=0.45 if r_idx > 1 else 0.75, zorder=3.5)
        for ci, htxt in enumerate(header):
            ax.text(0.5 * (xs_c[ci] + xs_c[ci + 1]), y_top - 0.5 * row_h, htxt, ha="center", va="center", fontsize=7.6, fontweight="bold", zorder=4)
        for ri, rvals in enumerate(data_rows):
            yc = y_top - (ri + 1.5) * row_h
            for ci, vtxt in enumerate(rvals):
                ax.text(0.5 * (xs_c[ci] + xs_c[ci + 1]), yc, vtxt, ha="center", va="center", fontsize=7.4, zorder=4)
        return y_top - tot_h

    calc_rows = [
        ("垂线间长 Lpp", f"{l_pp:.2f} m"),
        ("总长 LOA", f"{l_oa:.2f} m"),
        ("型宽 B", f"{b_m:.2f} m"),
        ("型深 D / 梁拱 f", f"{d_m:.2f} / {f_camber:.2f} m"),
        ("设计吃水 d", f"{d_des:.2f} m"),
        ("满载排水量 Δ", f"{disp_t:,.2f} t"),
        ("附体系数 k", f"{k_app:.6f}"),
        ("重心距舯 Xg", f"{xg_mid:.3f} m"),
        (f"站距 ΔL (=L/{n_st - 1})", f"{dl_m:.2f} m"),
        ("波长 λ / 半波高 r", f"{l_pp:.2f} / {r_main:.2f} m"),
    ]
    if tail_vol is not None:
        calc_rows.append(("尾悬体体积(设计)", f"{float(tail_vol):.2f} m³"))
    yb = draw_kv_table(533.0, "计 算 数 据", ("项目", "数值"), calc_rows, row_h=7.2)
    yb = draw_kv_table(yb - 13.0, "平 衡 位 置", ("状态", "尾 Ta / m", "首 Tf / m"), [
        ("静水平衡", f"{seq['Ta_m']:.3f}", f"{seq['Tf_m']:.3f}"),
        ("中拱波轴线", f"{shog['Ta_axis_m']:.3f}", f"{shog['Tf_axis_m']:.3f}"),
        ("中垂波轴线", f"{ssag['Ta_axis_m']:.3f}", f"{ssag['Tf_axis_m']:.3f}"),
    ], row_h=7.8, col_fracs=(0.40, 0.30, 0.30))

    y_leg = yb - 13.0
    ax.text(0.5 * (SX0 + SX1), y_leg + 3.8, "图   例", ha="center", va="center", fontsize=10.0, fontweight="bold")
    leg_entries = [
        ("#111111", 1.0, "-", f"邦戎曲线（0~{n_st - 1} 站）"),
        ("#444444", 0.75, "--", "主甲板以上封顶段（含梁拱）"),
        ("#2e7d32", 1.35, "-", "主甲板边线"),
        ("#558b2f", 0.90, ":", f"含梁拱甲板顶线 (+{f_camber:.2f} m)"),
        ("#0b3d91", 1.25, "-", "静水平衡水线"),
        ("#c62828", 1.20, "-", "中拱波面（波峰在船中）"),
        ("#6a1b9a", 1.20, "-", "中垂波面（波谷在船中）"),
        ("#666666", 0.70, ":", "中拱 / 中垂平衡波轴线"),
    ]
    lh = len(leg_entries) * 6.8 + 4.0
    ax.add_patch(Rectangle((SX0, y_leg - lh), SCW, lh, fc="white", ec="#222222", lw=0.75, zorder=3))
    for k, (col, lw, ls, lab) in enumerate(leg_entries):
        yk = y_leg - 5.2 - k * 6.8
        ax.plot([SX0 + 5.0, SX0 + 23.0], [yk, yk], color=col, lw=lw, ls=ls, zorder=4)
        ax.text(SX0 + 26.5, yk, lab, ha="left", va="center", fontsize=7.5, zorder=4)
    yb = y_leg - lh

    y_sc = yb - 13.0
    ax.text(0.5 * (SX0 + SX1), y_sc + 3.8, "比 例 尺", ha="center", va="center", fontsize=10.0, fontweight="bold")
    sch = 36.0
    ax.add_patch(Rectangle((SX0, y_sc - sch), SCW, sch, fc="white", ec="#222222", lw=0.75, zorder=3))
    sx_l, y_bar = SX0 + 7.0, y_sc - 13.5
    max_bar_a = int(math.floor(120.0 / a_scale / 10.0) * 10)
    max_bar_a = max(10, max_bar_a)
    ax.plot([sx_l, sx_l + max_bar_a * a_scale], [y_bar, y_bar], color="#111111", lw=1.0, zorder=4)
    step_a = max(10, int(math.ceil(max_bar_a / 6.0 / 10.0) * 10))
    for av in range(0, max_bar_a + 1, step_a):
        xx = sx_l + av * a_scale
        ax.plot([xx, xx], [y_bar, y_bar + 2.4], color="#111111", lw=0.75, zorder=4)
        ax.text(xx, y_bar + 3.4, str(av), ha="center", va="bottom", fontsize=7.2, zorder=4)
    ax.text(0.5 * (SX0 + SX1), y_bar - 4.0, f"横剖面面积 / m²（{a_unit_txt}）", ha="center", va="center", fontsize=7.2, zorder=4)
    ax.text(SX0 + 5.0, y_sc - 23.0, f"船长方向  {x_ratio_txt}（1 mm = {1.0/x_scale:.2f} m）", ha="left", va="center", fontsize=7.1, zorder=4)
    ax.text(SX0 + 5.0, y_sc - 27.6, f"水线高度  {z_ratio_txt}（1 mm = {1.0/z_scale:.3f} m）", ha="left", va="center", fontsize=7.1, zorder=4)
    ax.text(SX0 + 5.0, y_sc - 32.2, "面积曲线自各站站线向右量取", ha="left", va="center", fontsize=7.1, zorder=4)

    # Bottom table
    TX0, TX1, TY_TOP, TRH, c0_w = 36.0, 682.0, 186.0, 12.2, 40.0
    cw = (TX1 - TX0 - c0_w) / n_st
    tot_th = TRH * (len(rows) + 1)
    TY_BOT = TY_TOP - tot_th
    ax.text(0.5 * (TX0 + TX1), TY_TOP + 6.5, "各站横剖面型浸水面积表（m²）", ha="center", va="center", fontsize=11.0, fontweight="bold")
    ax.add_patch(Rectangle((TX0, TY_BOT), TX1 - TX0, tot_th, fc="white", ec="#111111", lw=1.0, zorder=3))
    cx = TX0 + c0_w
    ax.plot([cx, cx], [TY_BOT, TY_TOP], color="#222222", lw=0.75, zorder=3.5)
    for i in range(1, n_st):
        xx = cx + i * cw
        ax.plot([xx, xx], [TY_BOT, TY_TOP], color="#777777", lw=0.40, zorder=3.4)
    for ri in range(1, len(rows) + 1):
        yy = TY_TOP - ri * TRH
        ax.plot([TX0, TX1], [yy, yy], color="#222222" if ri in (1, 7, 8) else "#888888", lw=0.75 if ri in (1, 7, 8) else 0.40, zorder=3.4)
    ax.text(TX0 + 0.5 * c0_w, TY_TOP - 0.5 * TRH, "水线 / 站号", ha="center", va="center", fontsize=8.0, fontweight="bold", zorder=4)
    for i in range(n_st):
        ax.text(cx + (i + 0.5) * cw, TY_TOP - 0.5 * TRH, str(i), ha="center", va="center", fontsize=8.0, fontweight="bold", zorder=4)
    for ri, (rlbl, vals) in enumerate(rows):
        yc = TY_TOP - (ri + 1.5) * TRH
        if ri >= 7:
            ax.add_patch(Rectangle((TX0, TY_TOP - (ri + 2) * TRH), TX1 - TX0, TRH, fc="#f7f9fc", ec="none", zorder=3.1))
        ax.text(TX0 + 0.5 * c0_w, yc, rlbl, ha="center", va="center", fontsize=7.5, fontweight=("bold" if ri >= 7 else "normal"), zorder=4)
        for i, v in enumerate(vals):
            ax.text(cx + (i + 0.5) * cw, yc, f"{v:.2f}", ha="center", va="center", fontsize=7.2, zorder=4)

    tail_note = f"尾悬体段（{x_tail:.1f}～{-half_l:.1f} m）浮力另计。" if aft_ov > 1e-6 else "无尾悬体。"
    ax.text(TX0, 32.0, f"注：表中面积为型浸水面积（m²），静水与波浪浮力统一乘附体系数 k = {k_app:.6f}；{tail_note}", ha="left", va="center", fontsize=8.0, color="#333333")
    ax.text(TX0, 21.0, "依据：《船舶结构设计1》指导书及 CCS《钢质内河船舶建造规范》（2026）；A1（841×594 mm）1 号毫米坐标纸。", ha="left", va="center", fontsize=8.0, color="#333333")

    # Titleblock
    TBX0, TBY0, TBX1, TBY1 = 689.0, 10.0, 831.0, 62.0
    ax.add_patch(Rectangle((TBX0, TBY0), TBX1 - TBX0, TBY1 - TBY0, fc="white", ec="#111111", lw=1.25, zorder=5))
    ax.plot([TBX0, TBX1], [TBY0 + 26.0, TBY0 + 26.0], color="#111111", lw=0.75, zorder=5.2)
    ax.plot([TBX0, TBX1], [TBY0 + 13.0, TBY0 + 13.0], color="#111111", lw=0.65, zorder=5.2)
    ax.plot([TBX0 + 100.0, TBX0 + 100.0], [TBY0, TBY1], color="#111111", lw=0.75, zorder=5.2)
    ax.plot([TBX0 + 48.0, TBX0 + 48.0], [TBY0, TBY0 + 26.0], color="#111111", lw=0.65, zorder=5.2)
    ax.text(TBX0 + 50.0, TBY0 + 42.5, f"{n_st - 1} 站邦戎曲线图", ha="center", va="center", fontsize=13.0, fontweight="bold", zorder=6)
    ax.text(TBX0 + 50.0, TBY0 + 32.0, f"{ship_name}（A 级航区 · {lc_short}）", ha="center", va="center", fontsize=7.8, zorder=6)
    ax.text(TBX0 + 121.0, TBY0 + 45.5, drawing_no, ha="center", va="center", fontsize=8.0, fontweight="bold", zorder=6)
    ax.text(TBX0 + 121.0, TBY0 + 33.5, "图幅 A1 · 比例 见图", ha="center", va="center", fontsize=7.2, zorder=6)
    ax.text(TBX0 + 24.0, TBY0 + 19.5, f"设绘：{author}" if author else "设绘：", ha="center" if author else "left", va="center", fontsize=7.8, zorder=6)
    ax.text(TBX0 + 74.0, TBY0 + 19.5, f"学号：{student_id}" if student_id else "学号：", ha="center" if student_id else "left", va="center", fontsize=7.5, zorder=6)
    ax.text(TBX0 + 121.0, TBY0 + 19.5, f"班级：{class_name}" if class_name else "班级：", ha="center" if class_name else "left", va="center", fontsize=7.5, zorder=6)
    ax.text(TBX0 + 24.0, TBY0 + 6.5, f"日期：{date_text}", ha="center", va="center", fontsize=7.5, zorder=6)
    ax.text(TBX0 + 74.0, TBY0 + 6.5, "规范：CCS 2026", ha="center", va="center", fontsize=7.5, zorder=6)
    ax.text(TBX0 + 103.0, TBY0 + 6.5, f"指导教师：{advisor}", ha="left", va="center", fontsize=7.0, zorder=6)

    fig.savefig(out_png, dpi=200)
    fig.savefig(out_pdf)
    plt.close(fig)

    # ---------------- Exact 1:1 A1 paper-mm DXF ----------------
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    doc.header["$LTSCALE"] = 1.0
    doc.header["$PSLTSCALE"] = 0
    doc.styles.add("长仿宋", font="SIMFANG.TTF")
    doc.styles.get("长仿宋").dxf.width = 0.70
    doc.linetypes.add("DASH_BJ", pattern=[2.8, 1.8, -1.0], description="Dashed")
    doc.linetypes.add("DOT_BJ", pattern=[1.4, 0.4, -1.0], description="Dotted")
    doc.linetypes.add("CENT_BJ", pattern=[8.0, 5.0, -1.0, 1.0, -1.0], description="Center")
    for lname, (col, lt, lw) in {
        "BORDER": (7, "Continuous", 35), "GRID_1MM": (32, "Continuous", 5),
        "GRID_5MM": (30, "Continuous", 9), "GRID_10MM": (30, "Continuous", 13),
        "STATION": (8, "Continuous", 13), "WATERLINE": (144, "DASH_BJ", 13),
        "TAIL": (150, "CENT_BJ", 25), "BONJEAN": (7, "Continuous", 25),
        "BONJEAN_CAP": (8, "DASH_BJ", 15), "DECK": (94, "Continuous", 35),
        "DECK_CAP": (72, "DOT_BJ", 20), "EQ_WL": (5, "Continuous", 30),
        "WAVE_HOG": (1, "Continuous", 30), "WAVE_SAG": (6, "Continuous", 30),
        "WAVE_AXIS": (8, "DOT_BJ", 13), "TABLE": (7, "Continuous", 15),
        "TEXT": (7, "Continuous", 13),
    }.items():
        if lname not in doc.layers:
            doc.layers.add(lname, color=col, linetype=lt, lineweight=lw)

    msp = doc.modelspace()

    def t_add(s, x, y, h=2.6, layer="TEXT", align="center"):
        al = {"left": TextEntityAlignment.MIDDLE_LEFT, "center": TextEntityAlignment.MIDDLE_CENTER, "right": TextEntityAlignment.MIDDLE_RIGHT}[align]
        e = msp.add_text(s, height=h, dxfattribs={"layer": layer, "style": "长仿宋"})
        e.dxf.width = 0.72
        e.set_placement((float(x), float(y)), align=al)
        return e

    def rect(x0, y0, x1, y1, layer="BORDER"):
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], close=True, dxfattribs={"layer": layer})

    rect(0.0, 0.0, PW, PH, "BORDER")
    rect(BX0, BY0, BX1, BY1, "BORDER")
    t_add(f"{ship_name} 邦戎曲线图", 0.5 * (BX0 + BX1), 566.5, h=8.5)
    t_add(f"({n_st - 1}站, A1 1号坐标纸, CCS 2026 A级 r={r_main:.2f}m; 船长{x_ratio_txt}, 水线{z_ratio_txt}, 面积1mm={1.0/a_scale:.2f}m2)", 0.5 * (BX0 + BX1), 553.0, h=3.8)
    rect(GX0, GY0, GX1, GY1, "GRID_10MM")
    for x in np.arange(GX0 + 1.0, GX1, 1.0):
        dx = x - GX0
        lay = "GRID_10MM" if abs(dx % 10.0) < 1e-6 else ("GRID_5MM" if abs(dx % 5.0) < 1e-6 else "GRID_1MM")
        msp.add_line((float(x), GY0), (float(x), GY1), dxfattribs={"layer": lay, "color": (253 if lay == "GRID_1MM" else 256)})
    for y in np.arange(GY0 + 1.0, GY1, 1.0):
        dy = y - GY0
        lay = "GRID_10MM" if abs(dy % 10.0) < 1e-6 else ("GRID_5MM" if abs(dy % 5.0) < 1e-6 else "GRID_1MM")
        msp.add_line((GX0, float(y)), (GX1, float(y)), dxfattribs={"layer": lay, "color": (253 if lay == "GRID_1MM" else 256)})

    if aft_ov > 1e-6:
        tx0 = xm(x_tail)
        msp.add_line((tx0, GY0), (tx0, GY1), dxfattribs={"layer": "TAIL"})
        t_add("尾悬体", 0.5 * (tx0 + x_ap_mm), GY0 + 28.0, h=2.8, layer="TAIL")
        t_add(f"{x_tail:.1f}~{-half_l:.1f}m", 0.5 * (tx0 + x_ap_mm), GY0 + 22.0, h=2.4, layer="TAIL")

    msp.add_line((GX0, GY0), (GX1, GY0), dxfattribs={"layer": "BONJEAN"})
    t_add("BL", GX0 - 3.5, GY0, h=3.2, align="right")
    for i in range(n_st):
        xi = xm(x20[i])
        msp.add_line((xi, GY0), (xi, GY1), dxfattribs={"layer": "STATION"})
        t_add(str(i), xi, GY0 - 5.5, h=3.0)
    for zv, lab, _col, _lw, _ls, dy in wl_cfgs:
        if zv > z_max:
            continue
        yv = ym(zv)
        msp.add_line((GX0, yv), (GX1, yv), dxfattribs={"layer": "WATERLINE"})
        t_add(lab, GX0 - 2.0, yv + dy, h=2.6, align="right")
    for i in range(n_st):
        x0 = xm(x20[i])
        dz = float(deck_z[i])
        bm = curve_z <= dz + 1e-9
        zb, ab = curve_z[bm], curve_a[i, bm]
        if len(zb) == 0 or zb[-1] < dz - 1e-6:
            ad = float(np.interp(dz, curve_z, curve_a[i]))
            zb, ab = np.append(zb, dz), np.append(ab, ad)
        else:
            ad = float(ab[-1])
        msp.add_lwpolyline([(float(x0 + a_scale * ab[k]), float(ym(zb[k]))) for k in range(len(zb))], dxfattribs={"layer": "BONJEAN"})
        am = curve_z > dz + 1e-9
        if np.any(am):
            za, aa = np.insert(curve_z[am], 0, dz), np.insert(curve_a[i, am], 0, ad)
            msp.add_lwpolyline([(float(x0 + a_scale * aa[k]), float(ym(za[k]))) for k in range(len(za))], dxfattribs={"layer": "BONJEAN_CAP"})

    msp.add_lwpolyline([(float(xm(x20[i])), float(ym(deck_z[i]))) for i in range(n_st)], dxfattribs={"layer": "DECK"})
    msp.add_lwpolyline([(float(xm(x20[i])), float(ym(deck_cap_z[i]))) for i in range(n_st)], dxfattribs={"layer": "DECK_CAP"})
    msp.add_lwpolyline([(float(xm(xs[k])), float(ym(z_sta[k]))) for k in range(len(xs))], dxfattribs={"layer": "EQ_WL"})
    t_add(f"静水 Ta={ta_s:.3f}m (AP)", xm(-half_l + 0.5) + 2.0, ym(ta_s) + 3.2, h=2.5, layer="EQ_WL", align="left")
    t_add(f"Tf={tf_s:.3f}m (FP)", xm(half_l - 0.5) - 2.0, ym(tf_s) - 3.2, h=2.5, layer="EQ_WL", align="right")
    msp.add_lwpolyline([(float(xm(xs[k])), float(ym(zh_ax[k]))) for k in range(len(xs))], dxfattribs={"layer": "WAVE_AXIS", "color": 1})
    msp.add_lwpolyline([(float(xm(xs[k])), float(ym(zs_ax[k]))) for k in range(len(xs))], dxfattribs={"layer": "WAVE_AXIS", "color": 6})
    msp.add_lwpolyline([(float(xm(xs[k])), float(ym(z_hog[k]))) for k in range(len(xs))], dxfattribs={"layer": "WAVE_HOG"})
    msp.add_lwpolyline([(float(xm(xs[k])), float(ym(z_sag[k]))) for k in range(len(xs))], dxfattribs={"layer": "WAVE_SAG"})

    # Bottom table + titleblock in DXF
    rect(TX0, TY_BOT, TX1, TY_TOP, "TABLE")
    msp.add_line((cx, TY_BOT), (cx, TY_TOP), dxfattribs={"layer": "TABLE"})
    for i in range(1, n_st):
        msp.add_line((cx + i * cw, TY_BOT), (cx + i * cw, TY_TOP), dxfattribs={"layer": "TABLE"})
    for ri in range(1, len(rows) + 1):
        msp.add_line((TX0, TY_TOP - ri * TRH), (TX1, TY_TOP - ri * TRH), dxfattribs={"layer": "TABLE"})
    t_add("水线/站号", TX0 + 0.5 * c0_w, TY_TOP - 0.5 * TRH, h=2.6)
    for i in range(n_st):
        t_add(str(i), cx + (i + 0.5) * cw, TY_TOP - 0.5 * TRH, h=2.7)
    for ri, (rlbl, vals) in enumerate(rows):
        yc = TY_TOP - (ri + 1.5) * TRH
        t_add(rlbl.replace("（", "(").replace("）", ")"), TX0 + 0.5 * c0_w, yc, h=2.5)
        for i, v in enumerate(vals):
            t_add(f"{v:.2f}", cx + (i + 0.5) * cw, yc, h=2.4)

    rect(TBX0, TBY0, TBX1, TBY1, "BORDER")
    msp.add_line((TBX0, TBY0 + 26.0), (TBX1, TBY0 + 26.0), dxfattribs={"layer": "BORDER"})
    msp.add_line((TBX0, TBY0 + 13.0), (TBX1, TBY0 + 13.0), dxfattribs={"layer": "BORDER"})
    msp.add_line((TBX0 + 100.0, TBY0), (TBX0 + 100.0, TBY1), dxfattribs={"layer": "BORDER"})
    msp.add_line((TBX0 + 48.0, TBY0), (TBX0 + 48.0, TBY0 + 26.0), dxfattribs={"layer": "BORDER"})
    t_add(f"{n_st - 1}站邦戎曲线图", TBX0 + 50.0, TBY0 + 42.5, h=4.8)
    t_add(f"{ship_name} (A级航区·{lc_short})", TBX0 + 50.0, TBY0 + 32.0, h=2.6)
    t_add(drawing_no, TBX0 + 121.0, TBY0 + 45.5, h=2.8)
    t_add("A1 · 比例 见图", TBX0 + 121.0, TBY0 + 33.5, h=2.5)
    t_add(f"设绘：{author}", TBX0 + 24.0, TBY0 + 19.5, h=2.6)
    t_add(f"学号：{student_id}", TBX0 + 74.0, TBY0 + 19.5, h=2.5)
    t_add(f"班级：{class_name}", TBX0 + 121.0, TBY0 + 19.5, h=2.5)
    t_add(f"日期：{date_text}", TBX0 + 24.0, TBY0 + 6.5, h=2.5)
    t_add("规范：CCS 2026", TBX0 + 74.0, TBY0 + 6.5, h=2.5)
    t_add(f"指导教师：{advisor}", TBX0 + 103.0, TBY0 + 6.5, h=2.4, align="left")

    l1 = doc.layouts.get("Layout1")
    l1.page_setup(size=(841, 594), margins=(0, 0, 0, 0), units="mm")
    for vp in list(l1.query("VIEWPORT")):
        if vp.dxf.id != 1:
            l1.delete_entity(vp)
    l1.add_viewport(center=(420.5, 297.0), size=(841.0, 594.0), view_center_point=(420.5, 297.0), view_height=594.0, dxfattribs={"layer": "0"})
    doc.saveas(str(out_dxf))

    ac_proof = None
    if not no_autocad:
        accore = _find_accore(accore_path)
        if accore:
            tmp_base = Path(os.environ.get("TEMP", str(out_dir))) / f"acad_bj_{int(time.time()*1000)}_{random.randint(100,999)}"
            tmp_base.mkdir(parents=True, exist_ok=True)
            tdxf, tpdf, tscr = tmp_base / "bj.dxf", tmp_base / "bj.pdf", tmp_base / "bj.scr"
            shutil.copyfile(out_dxf, tdxf)
            scr = [
                "FILEDIA 0", "CTAB", "Layout1", "BACKGROUNDPLOT", "0",
                "_-PLOT", "Y", "Layout1", "DWG To PDF.pc3", "ISO_full_bleed_A1_(841.00_x_594.00_MM)",
                "M", "L", "N", "L", "1=1", "0,0", "Y", "acad.ctb", "Y", "N", "N", "N",
                f'"{tpdf}"', "N", "Y", "_QUIT", "Y",
            ]
            tscr.write_bytes(("\r\n".join(scr) + "\r\n").encode("gbk", errors="replace"))
            proc = subprocess.Popen([str(accore), "/i", str(tdxf), "/s", str(tscr), "/l", "zh-CN"],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                proc.communicate(timeout=120)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
            if tpdf.exists() and tpdf.stat().st_size > 10000:
                pd = pymupdf.open(str(tpdf))
                pg = pd[0]
                ac_proof = {
                    "w_mm": round(pg.rect.width * 25.4 / 72.0, 1),
                    "h_mm": round(pg.rect.height * 25.4 / 72.0, 1),
                    "drawings": len(pg.get_drawings()),
                    "text_chars": len(pg.get_text("text")),
                }
                pd.close()

    pdf_d = pymupdf.open(str(out_pdf))
    pr = pdf_d[0].rect
    txt = pdf_d[0].get_text("text")
    pdf_d.close()
    return {
        "png": str(out_png),
        "pdf": str(out_pdf),
        "dxf": str(out_dxf),
        "pdf_mm": [round(pr.width * 25.4 / 72.0, 1), round(pr.height * 25.4 / 72.0, 1)],
        "pdf_has_bad_term": ("\u90a6\u7ed2" in txt),
        "dxf_insunits": doc.header.get("$INSUNITS"),
        "dxf_entities": len(list(msp)),
        "scales": {"x_scale_mm_per_m": x_scale, "z_scale_mm_per_m": z_scale, "a_scale_mm_per_m2": a_scale},
        "autocad_layout1_proof": ac_proof,
    }


def main():
    ap = argparse.ArgumentParser(description="Generate A1 (841x594 mm) 1号坐标纸 Bonjean Curves (PNG+PDF+DXF).")
    ap.add_argument("--d1-json", required=True, help="Path to design1_results.json")
    ap.add_argument("--out-dir", required=True, help="Output directory")
    ap.add_argument("--ship-name", default="")
    ap.add_argument("--drawing-no", default="")
    ap.add_argument("--class-name", default="")
    ap.add_argument("--author", default="")
    ap.add_argument("--student-id", default="")
    ap.add_argument("--advisor", default="")
    ap.add_argument("--date", default="2026.12")
    ap.add_argument("--load-case", default="")
    ap.add_argument("--no-autocad", action="store_true")
    ap.add_argument("--accore", default=None)
    args = ap.parse_args()
    rep = generate_bonjean_a1(
        d1_json=Path(args.d1_json),
        out_dir=Path(args.out_dir),
        ship_name=args.ship_name,
        drawing_no=args.drawing_no,
        class_name=args.class_name,
        author=args.author,
        student_id=args.student_id,
        advisor=args.advisor,
        date_text=args.date,
        load_case=args.load_case,
        no_autocad=args.no_autocad,
        accore_path=args.accore,
    )
    print(json.dumps(rep, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
