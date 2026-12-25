#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M1 绘图脚本：读取 output/design1_results.json，生成邦戎曲线图、r=1.25m 三态 q/N/M 图、
r=2.50m 对照图（PNG + PDF）以及邦戎曲线 DXF。"""
from __future__ import annotations
import json
import math
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.ticker import MultipleLocator
from matplotlib.offsetbox import AnchoredOffsetbox, TextArea, VPacker
from matplotlib.patches import Rectangle

import argparse

PKG_ROOT = Path(__file__).resolve().parents[2]


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description="M1 邦戎曲线/剪力弯矩图绘制")
    ap.add_argument("--out-dir", default=None)
    return ap.parse_args(argv)


ARGS = parse_args()
OUT_DIR = Path(ARGS.out_dir).resolve() if ARGS.out_dir else (Path.cwd() / "studio_out")
DATA = json.loads((OUT_DIR / "design1_results.json").read_text(encoding="utf-8"))
FIGDIR = OUT_DIR / "figs"
FIGDIR.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "SimSun", "DejaVu Sans"]
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["mathtext.fontset"] = "dejavusans"
plt.rcParams["savefig.facecolor"] = "white"
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["ps.fonttype"] = 42

PD = DATA["inputs_lock"]["principal_dims"]
L_SHIP = float(PD["L_rule_m"])
B_SHIP = float(PD["B_m"])
D_SHIP = float(PD["D_m"])
D_DES = float(PD["d_design_m"])
CAMBER = float(PD["camber_f_m"])
K_APP = float(PD["shell_appendage_factor_k"])
HALF_L = L_SHIP / 2.0
DL = L_SHIP / 20.0
SHIP_NAME = str(DATA.get("meta", {}).get("ship") or "船型")
W_TOTAL = float(DATA["inputs_lock"]["total_weight_t"])
XG_MID = float(DATA["inputs_lock"]["Xg_mid_m"])
X20 = np.array([-HALF_L + i * DL for i in range(21)])
TAIL_INFO = DATA["bonjean_20st"]["tail_overhang"]
X_AFT = float(TAIL_INFO["x_mid_start_m"])
X_FWD = HALF_L
WL_REF = [float(w) for w in DATA["bonjean_20st"].get("waterline_levels_m", []) if float(w) > 0]
CCS_MW = float(DATA["comparison"]["CCS2026_2_2_4_5_Mw_ref_kNm"])
STATIC = DATA["static_equilibrium"]
SEQ = STATIC["equilibrium"]
COL = {
    "static": "#3b3b3b", "hog": "#d62728", "sag": "#1f5fbf",
    "weight": "#111111", "deck": "#2e7d32", "wl": "#3a8fa3",
    "hog_wave": "#d62728", "sag_wave": "#1f5fbf",
}


def wave_y(xmid, r, kind):
    term = (math.pi * r * r / L_SHIP) * (1.0 - np.cos(4.0 * math.pi * xmid / L_SHIP))
    sgn = 1.0 if kind == "hog" else -1.0
    return sgn * r * np.cos(2.0 * math.pi * xmid / L_SHIP) + term


def zaxis(Ta, Tf, x):
    return Ta + (Tf - Ta) * (x + HALF_L) / L_SHIP


def fmt(v, nd=1):
    return f"{v:,.{nd}f}"


def style_qnm_axis(ax, yzero=True, ylabel=""):
    ax.grid(which="major", color="#c9c9c9", linewidth=0.6, alpha=0.7)
    ax.grid(which="minor", color="#e5e5e5", linewidth=0.35, alpha=0.65)
    ax.minorticks_on()
    ax.axvline(0.0, color="#8c8c8c", lw=0.8, ls=":", zorder=0.5)
    if yzero:
        ax.axhline(0.0, color="#555555", lw=0.8, ls="-", zorder=0.8)
    ax.set_ylabel(ylabel, fontsize=9.2)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=8)


def add_extreme_marker(ax, x, y, color):
    ax.plot([x], [y], marker="o", ms=7.0, mfc="white", mec=color, mew=2.0, zorder=6)
    ax.plot([x], [y], marker="o", ms=3.2, color=color, zorder=7)


def add_info_box(ax, items, loc="upper left", anchor=(0.012, 0.988), fontsize=7.9,
                 fc="#fffdf7", ec="#d0b28a", alpha=0.97):
    """items: list of (text, color, fontsize, fontweight)"""
    children = []
    for text, color, fs, weight in items:
        children.append(TextArea(text, textprops=dict(color=color, fontsize=fs,
                                                      fontweight=weight, linespacing=1.32)))
    pack = VPacker(children=children, align="left", pad=1.0, sep=2.2)
    box = AnchoredOffsetbox(loc=loc, child=pack, bbox_to_anchor=anchor,
                            bbox_transform=ax.transAxes, frameon=True, pad=0.42, borderpad=0.22)
    box.patch.set_boxstyle("round,pad=0.30,rounding_size=0.22")
    box.patch.set_facecolor(fc)
    box.patch.set_edgecolor(ec)
    box.patch.set_linewidth(0.85)
    box.patch.set_alpha(alpha)
    ax.add_artist(box)
    return box


# ===========================================================================
# Figure 1: Bonjean curves (20 stations) PNG + PDF + DXF
# ===========================================================================
def make_bonjean():
    bj = DATA["bonjean_20st"]
    curve_z = np.array(bj["curve_z_m"], dtype=float)
    curve_area = np.array(bj["curve_area_m2"], dtype=float)
    deck_z = np.array(bj["deck_line_20"]["z_deck_m"], dtype=float)
    deck_cap_z = np.array(bj["deck_line_20"]["z_deck_camber_m"], dtype=float)
    wl_levels = WL_REF
    AREA_SCALE = 0.045  # m per m^2
    z_top_plot = max(6.75, D_SHIP + CAMBER + 1.45)

    fig = plt.figure(figsize=(16.54, 11.69), dpi=200)
    ax = fig.add_axes([0.062, 0.095, 0.862, 0.805])
    ax.set_facecolor("#fffdf6")
    x_left_margin = X_AFT - 4.6
    ax.set_xlim(x_left_margin, X_FWD + 3.9)
    ax.set_ylim(0.0, z_top_plot)

    ax.set_xticks(X20)
    ax.set_xticklabels([str(i) for i in range(21)], fontsize=8.5)
    ax.xaxis.set_minor_locator(MultipleLocator(DL / 10.0))
    ax.set_yticks(np.arange(0.0, z_top_plot - 0.1, 0.5))
    ax.yaxis.set_minor_locator(MultipleLocator(0.1))
    ax.grid(which="minor", color="#f1c9a8", linewidth=0.32, alpha=0.70, zorder=0)
    ax.grid(which="major", color="#e5a36c", linewidth=0.65, alpha=0.80, zorder=0)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_linewidth(1.1)
    ax.spines["bottom"].set_linewidth(1.1)

    # transom overhang zone
    if X_AFT < -HALF_L - 1e-6:
        ax.axvspan(X_AFT, -HALF_L, color="#d7e7f5", alpha=0.40, zorder=0.2)
        ax.axvline(X_AFT, color="#315b7d", lw=1.4, ls="-.", zorder=1.0)
        ax.text(0.5 * (X_AFT - HALF_L), 0.16, f"尾悬体\n{X_AFT:.2f}~{-HALF_L:.2f} m\n(浮力另计)", ha="center", va="bottom",
                fontsize=8.2, color="#1d4868", linespacing=1.25,
                bbox=dict(boxstyle="round,pad=0.22", fc="white", ec="#9bb8d0", alpha=0.90, lw=0.7))

    for x in X20:
        ax.plot([x, x], [0, z_top_plot - 0.15], color="#777777", lw=0.45, alpha=0.45, zorder=0.4)

    for z in wl_levels:
        is_des = abs(z - D_DES) < 1e-6
        ax.axhline(z, color=COL["wl"], lw=0.9 if not is_des else 1.35,
                   ls="--" if not is_des else "-.", alpha=0.85, zorder=0.9)
        yy, va = (z - 0.105, "top") if is_des else (z + 0.035, "bottom")
        lab = f"WL {z:.2f} m" + (" (设计)" if is_des else "")
        ax.text(x_left_margin + 0.35, yy, lab, ha="left", va=va, fontsize=7.1, color="#1e6478",
                bbox=dict(boxstyle="round,pad=0.18", fc="#fffdf6", ec="none"), zorder=5)

    # Bonjean curves
    norm = Normalize(vmin=0, vmax=20)
    cmap = matplotlib.colormaps["winter"]
    for i in range(21):
        x0 = X20[i]
        xc = x0 + AREA_SCALE * curve_area[i]
        color = cmap(norm(i)) if i not in (0, 20) else "#08306b"
        ax.plot(xc, curve_z, color=color, lw=1.45, alpha=0.98, zorder=2.2)
        if i in (0, 20):
            ax.plot(xc[-1], curve_z[-1], marker="o", ms=3.2, color="#08306b", zorder=3)
    sm = matplotlib.cm.ScalarMappable(norm=norm, cmap=cmap)
    sm.set_array([])
    cax = fig.add_axes([0.938, 0.36, 0.012, 0.32])
    cb = fig.colorbar(sm, cax=cax)
    cb.set_label("理论站号 i（邦戎曲线颜色）", fontsize=8.5)
    cb.set_ticks([0, 5, 10, 15, 20])
    cb.ax.tick_params(labelsize=7.5)

    ax.plot(X20, deck_z, color=COL["deck"], lw=2.4, ls="-", zorder=3.2, label="主甲板边线 z_deck(x)")
    ax.plot(X20, deck_cap_z, color="#7cb342", lw=1.3, ls=":", zorder=3.1, label=f"含梁拱封顶 z_deck+{CAMBER:.2f} m")

    Tf_s, Ta_s = SEQ["Tf_m"], SEQ["Ta_m"]
    xs = np.linspace(X_AFT, X_FWD, 241)
    ax.plot(xs, zaxis(Ta_s, Tf_s, xs), color="#08306b", lw=2.2, ls="-", zorder=4.0,
            label=f"静水平衡水线 Tf={Tf_s:.3f}, Ta={Ta_s:.3f} m")

    st_h = DATA["wave_states"]["r_1.25"]["hog"]["equilibrium"]
    st_s = DATA["wave_states"]["r_1.25"]["sag"]["equilibrium"]
    z_hog = zaxis(st_h["Ta_axis_m"], st_h["Tf_axis_m"], xs) + wave_y(xs, 1.25, "hog")
    z_sag = zaxis(st_s["Ta_axis_m"], st_s["Tf_axis_m"], xs) + wave_y(xs, 1.25, "sag")
    ax.plot(xs, z_hog, color=COL["hog_wave"], lw=1.9, ls="--", zorder=4.2,
            label="中拱波面 r=1.25 m（平衡波轴线）")
    ax.plot(xs, z_sag, color=COL["sag_wave"], lw=1.9, ls="-.", zorder=4.1,
            label="中垂波面 r=1.25 m（平衡波轴线）")

    ax.annotate("主甲板边线", xy=(0.7 * HALF_L, float(np.interp(0.7 * HALF_L, X20, deck_z))),
                xytext=(0.77 * HALF_L, z_top_plot - 0.33), fontsize=9, color=COL["deck"],
                arrowprops=dict(arrowstyle="->", color=COL["deck"], lw=1.0), zorder=5)
    ax.annotate("含梁拱满浸封顶（不向空气中线性外推）", xy=(0.43 * HALF_L, float(np.interp(0.43 * HALF_L, X20, deck_cap_z))),
                xytext=(0.26 * HALF_L, z_top_plot - 0.33), fontsize=9, color="#4d7c0f",
                arrowprops=dict(arrowstyle="->", color="#4d7c0f", lw=1.0), zorder=5)

    # Area scale bar: opaque white box in left blank margin
    box_x0, box_y0, box_w, box_h = x_left_margin + 0.12, z_top_plot - 0.95, 4.18, 0.86
    ax.add_patch(Rectangle((box_x0, box_y0), box_w, box_h, facecolor="white",
                           edgecolor="#9a9a9a", lw=0.75, zorder=8, clip_on=False))
    ax.text(box_x0 + 0.16, box_y0 + 0.70, "横向面积比例尺", ha="left", va="center",
            fontsize=7.3, color="#111111", zorder=10)
    ax.text(box_x0 + 0.16, box_y0 + 0.53, "1 m = 22.22 m²", ha="left", va="center",
            fontsize=6.6, color="#111111", zorder=10)
    xb0, zb0 = box_x0 + 0.16, box_y0 + 0.30
    a_ref = 20.0
    ax.plot([xb0, xb0 + AREA_SCALE * a_ref], [zb0, zb0], color="#111111", lw=2.0, zorder=10)
    ax.plot([xb0, xb0], [zb0 - 0.045, zb0 + 0.045], color="#111111", lw=1.0, zorder=10)
    ax.plot([xb0 + AREA_SCALE * a_ref] * 2, [zb0 - 0.045, zb0 + 0.045], color="#111111", lw=1.0, zorder=10)
    ax.text(xb0, zb0 - 0.06, "0", ha="center", va="top", fontsize=6.2, color="#111111", zorder=10)
    ax.text(xb0 + AREA_SCALE * a_ref, zb0 - 0.06, "20 m²", ha="center", va="top",
            fontsize=6.2, color="#111111", zorder=10)

    fig.suptitle(f"{SHIP_NAME} 邦戎曲线图（20 站，含尾悬体 A_ov 说明）", x=0.5, y=0.972,
                 fontsize=18, fontweight="bold")
    fig.text(0.5, 0.943,
             f"Lpp = {L_SHIP:.2f} m，ΔL = {DL:.2f} m，站号 0(AP)…20(FP)；主尺度 B={B_SHIP:.2f} m，D={D_SHIP:.2f} m，梁拱 f={CAMBER:.2f} m；"
             f"面积封顶取含梁拱满浸面积；主工况 r=1.25 m（CCS 2026 A级）",
             ha="center", va="center", fontsize=9.3, color="#333333")
    ax.set_xlabel(f"理论站号 i（站距 ΔL = {DL:.2f} m，x_mid = {-HALF_L:g} + {DL:.2f}·i；右侧延伸段为各站邦戎面积 A_i(z)）",
                  fontsize=10.0, labelpad=11)
    ax.set_ylabel("垂向坐标 z（m，基线以上；水线高度）", fontsize=10.5)
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", bbox_to_anchor=(0.48, 0.932),
               ncol=4, fontsize=8.6, frameon=True, facecolor="white",
               edgecolor="#bbbbbb", framealpha=0.96, columnspacing=1.2, handlelength=2.4)
    fig.text(0.062, 0.012,
             f"注：1）坐标底图采用 1 号坐标纸毫米风格细网格；2）邦戎曲线面积由静水力计算书 0–10 站真值经 PCHIP 加密到 20 站；"
             f"3）尾悬体段 {X_AFT:.2f}~{-HALF_L:.2f} m 在浮力与浮心积分中按 A_ov(x,z) 显式计入，并统一乘以附体系数 k={K_APP:.6f}；4）波面曲线已按各自 r=1.25 m 平衡波轴线绘制。",
             fontsize=7.6, color="#444444")
    fig.savefig(FIGDIR / "bonjean_20st.png", dpi=200)
    fig.savefig(FIGDIR / "bonjean_20st.pdf")
    plt.close(fig)

    # -------------------------- DXF --------------------------
    import ezdxf
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 6
    try:
        doc.styles.add("CN_STYLE", font="simhei.ttf")
    except Exception:
        pass
    layers = {"GRID": 8, "STATION": 8, "WATERLINE": 5, "BONJEAN": 4, "DECK": 3,
              "DECK_CAP": 72, "EQ_WL": 1, "WAVE_HOG": 1, "WAVE_SAG": 6, "TAIL": 9, "TEXT": 7}
    for name, color in layers.items():
        if name not in doc.layers:
            doc.layers.add(name, color=color)
    msp = doc.modelspace()

    def add_text(text, x, y, h=0.12, layer="TEXT", color=7):
        t = msp.add_text(text, dxfattribs={"height": h, "layer": layer, "style": "CN_STYLE", "color": color})
        t.set_placement((x, y))
        return t

    # DXF 主网格/水线自尾封板起画，左侧留出专用标注留白区
    for x in np.arange(X_AFT, X_FWD + 3.86, DL / 10.0):
        msp.add_line((float(x), 0.0), (float(x), z_top_plot - 0.1), dxfattribs={"layer": "GRID", "color": 253})
    for y in np.arange(0.0, z_top_plot - 0.09, 0.05):
        msp.add_line((X_AFT, float(y)), (X_FWD + 3.85, float(y)), dxfattribs={"layer": "GRID", "color": 253})
    for y in wl_levels:
        msp.add_line((X_AFT, y), (X_FWD + 3.85, y), dxfattribs={"layer": "WATERLINE", "linetype": "CONTINUOUS"})
        ty = (y - 0.14) if abs(y - D_DES) < 1e-6 else (y + 0.04)
        add_text(f"WL {y:.2f} m", x_left_margin + 0.30, ty, h=0.10, layer="WATERLINE", color=5)
    for i, x in enumerate(X20):
        msp.add_line((float(x), 0.0), (float(x), z_top_plot - 0.1), dxfattribs={"layer": "STATION", "color": 8})
        add_text(str(i), float(x) - 0.06, -0.20, h=0.10, layer="STATION", color=7)
    if X_AFT < -HALF_L - 1e-6:
        msp.add_line((X_AFT, 0.0), (X_AFT, z_top_plot - 0.1), dxfattribs={"layer": "TAIL", "color": 9})
        add_text(f"尾悬体 {X_AFT:.2f}~{-HALF_L:.2f} m（浮力另计）", X_AFT + 0.1, 0.10, h=0.11, layer="TAIL", color=9)
    for i in range(21):
        pts = [(float(X20[i] + AREA_SCALE * curve_area[i, k]), float(curve_z[k])) for k in range(len(curve_z))]
        msp.add_lwpolyline(pts, dxfattribs={"layer": "BONJEAN", "color": 4})
    msp.add_lwpolyline(list(zip(X20.tolist(), deck_z.tolist())), dxfattribs={"layer": "DECK", "color": 3})
    msp.add_lwpolyline(list(zip(X20.tolist(), deck_cap_z.tolist())), dxfattribs={"layer": "DECK_CAP", "color": 72})
    msp.add_lwpolyline([(float(x), float(zaxis(Ta_s, Tf_s, x))) for x in xs], dxfattribs={"layer": "EQ_WL", "color": 1})
    msp.add_lwpolyline([(float(x), float(z)) for x, z in zip(xs, z_hog)], dxfattribs={"layer": "WAVE_HOG", "color": 1})
    msp.add_lwpolyline([(float(x), float(z)) for x, z in zip(xs, z_sag)], dxfattribs={"layer": "WAVE_SAG", "color": 6})
    bx0, by0, bx1 = x_left_margin + 0.15, z_top_plot - 0.93, X_AFT - 0.55
    msp.add_lwpolyline([(bx0, by0), (bx1, by0), (bx1, by0 + 0.80), (bx0, by0 + 0.80)],
                       close=True, dxfattribs={"layer": "TEXT", "color": 7})
    add_text("横向面积比例尺", bx0 + 0.13, by0 + 0.63, h=0.11, layer="TEXT")
    add_text("1 m = 22.22 m2", bx0 + 0.13, by0 + 0.46, h=0.10, layer="TEXT")
    msp.add_line((bx0 + 0.13, by0 + 0.23), (bx0 + 0.13 + AREA_SCALE * 20.0, by0 + 0.23), dxfattribs={"layer": "TEXT", "color": 7})
    add_text("0", bx0 + 0.09, by0 + 0.06, h=0.09, layer="TEXT")
    add_text("20 m2", bx0 + 0.13 + AREA_SCALE * 20.0 - 0.12, by0 + 0.06, h=0.09, layer="TEXT")
    add_text(f"{SHIP_NAME} 邦戎曲线图 (20站, DL={DL:.2f}m)  CCS 2026 A级 r=1.25m", x_left_margin + 0.10, z_top_plot + 0.65, h=0.20, layer="TEXT")
    add_text(f"静水平衡水线 Tf={SEQ['Tf_m']:.3f} Ta={SEQ['Ta_m']:.3f} m; 主甲板边线; 含梁拱封顶", x_left_margin + 0.10, z_top_plot + 0.33, h=0.12, layer="TEXT")
    add_text(f"尾机舱/尾悬体 {X_AFT:.2f}~{-HALF_L:.2f}m; 附体系数 k={K_APP:.6f}", x_left_margin + 0.10, z_top_plot + 0.07, h=0.12, layer="TEXT")
    doc.saveas(FIGDIR / "bonjean_20st.dxf")
    print("[plot] bonjean figures written")


# ===========================================================================
# Extrema summary table
# ===========================================================================
def make_table_ax(fig, rect, row_labels, states, colors):
    ax = fig.add_axes(rect)
    ax.axis("off")
    headers = ["工况", "最大正剪力 $N^{+}$ (kN)\n@ x_mid / 等效站号",
               "最大负剪力 $N^{-}$ (kN)\n@ x_mid / 等效站号",
               "最大正弯矩 $M^{+}$ (kN·m)\n@ x_mid / 等效站号",
               "最大负弯矩 $M^{-}$ (kN·m)\n@ x_mid / 等效站号",
               "波浪附加弯矩幅值 $|M_w|$\n(kN·m) 及 /CCS基准"]
    rows = []
    for lab, st in zip(row_labels, states):
        Nmax, Nmin = st["N_max"], st["N_min"]
        Mmax, Mmin = st["M_max"], st["M_min"]
        Mw = st.get("Mw_amplitude_kNm", None)
        if Mw is None:
            mw_txt = "—（静水）"
        else:
            ratio = st.get("Mw_ratio_to_CCS2026", Mw / CCS_MW)
            sign = "+" if st["kind"] == "hog" else "−"
            mw_txt = f"{sign}{fmt(Mw, 1)}  ({ratio:.2f}×CCS)"
        rows.append([
            lab,
            f"{fmt(Nmax['value'], 1)} @ {Nmax['x_mid_m']:.2f} / {Nmax['station_equiv']:.2f}",
            f"{fmt(Nmin['value'], 1)} @ {Nmin['x_mid_m']:.2f} / {Nmin['station_equiv']:.2f}",
            f"{fmt(Mmax['value'], 1)} @ {Mmax['x_mid_m']:.2f} / {Mmax['station_equiv']:.2f}",
            f"{fmt(Mmin['value'], 1)} @ {Mmin['x_mid_m']:.2f} / {Mmin['station_equiv']:.2f}",
            mw_txt,
        ])
    tbl = ax.table(cellText=rows, colLabels=headers, loc="center", cellLoc="center",
                   colWidths=[0.075, 0.17, 0.17, 0.17, 0.17, 0.20])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(7.8)
    tbl.scale(1.0, 1.52)
    for (r, c), cell in tbl.get_celld().items():
        cell.set_linewidth(0.6)
        cell.set_edgecolor("#9a9a9a")
        if r == 0:
            cell.set_facecolor("#e9eef5")
            cell.set_text_props(fontweight="bold")
        else:
            cell.set_facecolor("#ffffff" if r % 2 else "#f7f9fb")
            if c == 0:
                cell.set_text_props(fontweight="bold", color=colors[r - 1])
    ax.set_title(f"各工况极值汇总（q=W−b 向下为正；中拱为正、中垂为负；位置含距舯 x_mid 与等效站号 i=(x_mid+{HALF_L:g})/{DL:.2f}）",
                 fontsize=8.4, pad=4)
    return tbl


# ===========================================================================
# Figure 2: r=1.25 m 静水 + 中拱 + 中垂 q/N/M
# ===========================================================================
def make_qnm_r125():
    st_static = DATA["static_equilibrium"]
    st_hog = DATA["wave_states"]["r_1.25"]["hog"]
    st_sag = DATA["wave_states"]["r_1.25"]["sag"]
    cs = st_static["load"]["curves"]
    ch = st_hog["load"]["curves"]
    cg = st_sag["load"]["curves"]
    x = np.array(cs["x_mid_m"], dtype=float)

    fig = plt.figure(figsize=(16.2, 13.4), dpi=200)
    gs = fig.add_gridspec(4, 2, width_ratios=[2.95, 1.34], height_ratios=[1, 1, 1, 1.16],
                          left=0.066, right=0.985, top=0.878, bottom=0.195, wspace=0.055, hspace=0.215)
    ax1 = fig.add_subplot(gs[0, 0])
    ax2 = fig.add_subplot(gs[1, 0], sharex=ax1)
    ax3 = fig.add_subplot(gs[2, 0], sharex=ax1)
    ax4 = fig.add_subplot(gs[3, 0], sharex=ax1)
    info_top = fig.add_subplot(gs[0:2, 1])
    info_n = fig.add_subplot(gs[2, 1])
    info_m = fig.add_subplot(gs[3, 1])
    for ax in (info_top, info_n, info_m):
        ax.axis("off")

    fig.suptitle(f"{SHIP_NAME} 满载出港（CCS 2026 A级）r = 1.25 m 主工况：静水 / 中拱 / 中垂总纵载荷·剪力·弯矩对比",
                 x=0.5, y=0.974, fontsize=17.2, fontweight="bold")
    fig.text(0.5, 0.941,
             f"排水量 Δ={W_TOTAL:,.2f} t（型体积×k={K_APP:.6f}），Xg={XG_MID:.3f} m；q=W−b（向下为正），N=∫q dx，M=∫N dx；中拱 M>0、中垂 M<0；CCS 2026 §2.2.4.5 波浪附加弯矩基准 {CCS_MW:,.0f} kN·m",
             ha="center", va="center", fontsize=9.2, color="#333333")

    # panel 1
    ax1.plot(x, cs["W_kN_m"], color=COL["weight"], lw=2.2, label="W(x) 重量分布（三态相同）", zorder=3)
    ax1.plot(x, cs["b_kN_m"], color=COL["static"], lw=2.0, label="b(x) 静水", zorder=2.5)
    ax1.plot(x, ch["b_kN_m"], color=COL["hog"], lw=2.2, label="b(x) 中拱 r=1.25 m", zorder=3.1)
    ax1.plot(x, cg["b_kN_m"], color=COL["sag"], lw=2.2, ls="-.", label="b(x) 中垂 r=1.25 m", zorder=3.0)
    style_qnm_axis(ax1, yzero=False, ylabel="W, b  (kN/m)")
    ax1.set_title("① 重量分布 W(x) 与浮力分布 b(x)", loc="left", fontsize=10.8, fontweight="bold", pad=6)
    ax1.legend(loc="upper right", ncol=2, fontsize=8.0, framealpha=0.95, borderpad=0.35,
               columnspacing=0.9, handlelength=2.2)
    ax1.set_ylim(0, max(float(np.max(cs["W_kN_m"])), float(np.max(ch["b_kN_m"])),
                        float(np.max(cg["b_kN_m"]))) * 1.38)

    # panel 2
    ax2.plot(x, cs["q_kN_m"], color=COL["static"], lw=1.8, label="静水")
    ax2.plot(x, ch["q_kN_m"], color=COL["hog"], lw=2.0, label="中拱 r=1.25 m")
    ax2.plot(x, cg["q_kN_m"], color=COL["sag"], lw=2.0, ls="-.", label="中垂 r=1.25 m")
    style_qnm_axis(ax2, yzero=True, ylabel="q = W−b (kN/m)\n（向下为正）")
    ax2.set_title("② 载荷曲线 q(x)=W(x)−b(x)（向下为正）", loc="left", fontsize=10.8, fontweight="bold", pad=5)
    qmax = max(abs(float(np.min(cs["q_kN_m"]))), abs(float(np.max(cs["q_kN_m"]))),
               abs(float(np.min(ch["q_kN_m"]))), abs(float(np.max(ch["q_kN_m"]))),
               abs(float(np.min(cg["q_kN_m"]))), abs(float(np.max(cg["q_kN_m"]))))
    ax2.set_ylim(-qmax * 1.20, qmax * 1.20)

    # panel 3
    ax3.plot(x, cs["N_kN"], color=COL["static"], lw=1.8, label="静水")
    ax3.plot(x, ch["N_kN"], color=COL["hog"], lw=2.1, label="中拱 r=1.25 m")
    ax3.plot(x, cg["N_kN"], color=COL["sag"], lw=2.1, ls="-.", label="中垂 r=1.25 m")
    style_qnm_axis(ax3, yzero=True, ylabel="N(x) 剪力  (kN)")
    ax3.set_title("③ 剪力曲线 N(x)=∫q dx（自尾向首积分）", loc="left", fontsize=10.8, fontweight="bold", pad=5)
    Nmax_all = max(float(np.max(np.abs(ch["N_kN"]))), float(np.max(np.abs(cg["N_kN"]))),
                   float(np.max(np.abs(cs["N_kN"]))))
    ax3.set_ylim(-Nmax_all * 1.36, Nmax_all * 1.30)
    for st, cur, col in [(st_static, cs, COL["static"]), (st_hog, ch, COL["hog"]), (st_sag, cg, COL["sag"])]:
        exn = st["load"]["extremes"]["N_kN"]["max_abs"]
        add_extreme_marker(ax3, exn["x_mid_m"], exn["value"], col)
        exp = st["load"]["extremes"]["N_kN"]["max_positive"]
        add_extreme_marker(ax3, exp["x_mid_m"], exp["value"], col)

    # panel 4
    ax4.plot(x, cs["M_kNm"], color=COL["static"], lw=1.8, label="静水")
    ax4.plot(x, ch["M_kNm"], color=COL["hog"], lw=2.2, label="中拱 r=1.25 m")
    ax4.plot(x, cg["M_kNm"], color=COL["sag"], lw=2.2, ls="-.", label="中垂 r=1.25 m")
    style_qnm_axis(ax4, yzero=True, ylabel="M(x) 弯矩  (kN·m)")
    ax4.set_title("④ 弯矩曲线 M(x)=∫N dx（静水负弯矩为主，叠加中拱正 / 中垂负波浪附加弯矩）",
                  loc="left", fontsize=10.8, fontweight="bold", pad=5)
    Mmin_all = min(float(np.min(cs["M_kNm"])), float(np.min(ch["M_kNm"])), float(np.min(cg["M_kNm"])))
    Mmax_all = max(float(np.max(cs["M_kNm"])), float(np.max(ch["M_kNm"])), float(np.max(cg["M_kNm"])))
    ax4.set_ylim(Mmin_all * 1.22 - 1500, max(Mmax_all * 1.6, 9000))
    for st, cur, col in [(st_static, cs, COL["static"]), (st_hog, ch, COL["hog"]), (st_sag, cg, COL["sag"])]:
        exm = st["load"]["extremes"]["M_kNm"]["max_abs"]
        add_extreme_marker(ax4, exm["x_mid_m"], exm["value"], col)

    ax4.set_xlim(X_AFT - 0.7, X_FWD + 0.7)
    ax4.set_xlabel("距舯纵向坐标 x_mid（m，向首为正）", fontsize=9.8)
    h2, l2 = ax2.get_legend_handles_labels()
    ax2.legend(h2, l2, loc="lower left", ncol=3, fontsize=8.0, framealpha=0.93, borderpad=0.3)
    h3, l3 = ax3.get_legend_handles_labels()
    ax3.legend(h3, l3, loc="lower left", ncol=3, fontsize=8.0, framealpha=0.93, borderpad=0.3)
    h4, l4 = ax4.get_legend_handles_labels()
    ax4.legend(h4, l4, loc="lower left", ncol=3, fontsize=8.0, framealpha=0.93, borderpad=0.3)
    for ax in (ax1, ax2, ax3, ax4):
        ax.set_xlim(X_AFT - 0.7, X_FWD + 0.7)
        ax.tick_params(labelsize=8.0)

    # side info boxes (color coded, wrapped)
    eqh = st_hog["equilibrium"]; eqs = st_sag["equilibrium"]
    add_info_box(info_top, [
        ("【计算参数】", "#111111", 8.3, "bold"),
        (f"• 主尺度 L={L_SHIP:.2f} m，B={B_SHIP:.2f} m", "#222222", 7.8, "normal"),
        (f"　D={D_SHIP:.2f} m；附体系数 k={K_APP:.6f}", "#222222", 7.8, "normal"),
        ("• 静水平衡：Tf=%.3f m，Ta=%.3f m" % (SEQ["Tf_m"], SEQ["Ta_m"]), COL["static"], 7.8, "normal"),
        ("• 中拱波轴线：Tf=%.3f，Ta=%.3f m" % (eqh["Tf_axis_m"], eqh["Ta_axis_m"]), COL["hog"], 7.8, "normal"),
        ("• 中垂波轴线：Tf=%.3f，Ta=%.3f m" % (eqs["Tf_axis_m"], eqs["Ta_axis_m"]), COL["sag"], 7.8, "normal"),
        (f"• 坦谷波 λ=L={L_SHIP:.1f} m，h=2r=2.50 m", "#222222", 7.8, "normal"),
        (f"• 中拱超甲板站：{eqh.get('deck_edge_submerged_stations', [])[:6]}", "#222222", 7.8, "normal"),
        ("　均已按含梁拱满浸面积封顶截断", "#222222", 7.8, "normal"),
        ("【闭合残差 N / M（%%）】" % (), "#111111", 8.1, "bold"),
        ("• 静水：%.4f / %.4f" % (st_static["load"]["ends"]["shear_closure_pct"], st_static["load"]["ends"]["moment_closure_pct"]), COL["static"], 7.8, "normal"),
        ("• 中拱：%.4f / %.4f" % (st_hog["load"]["ends"]["shear_closure_pct"], st_hog["load"]["ends"]["moment_closure_pct"]), COL["hog"], 7.8, "normal"),
        ("• 中垂：%.4f / %.4f" % (st_sag["load"]["ends"]["shear_closure_pct"], st_sag["load"]["ends"]["moment_closure_pct"]), COL["sag"], 7.8, "normal"),
    ], anchor=(0.012, 0.992))

    def nabs(st):
        return st["load"]["extremes"]["N_kN"]["max_abs"]
    def mabs(st):
        return st["load"]["extremes"]["M_kNm"]["max_abs"]

    n_items = [("【最大剪力 $|N|$（kN）】", "#111111", 8.3, "bold")]
    for lab, st, c in [("静水", st_static, COL["static"]), ("中拱 r=1.25", st_hog, COL["hog"]), ("中垂 r=1.25", st_sag, COL["sag"])]:
        e = nabs(st)
        n_items.append((f"● {lab}：{fmt(e['value'],1)} kN", c, 7.9, "normal"))
        n_items.append((f"　x={e['x_mid_m']:.2f} m（站{e['station_equiv']:.2f}）", c, 7.6, "normal"))
    n_items.append(("○ 空心圆点 = 各曲线 |N| 最大点", "#444444", 7.4, "normal"))
    n_items.append(("　同时标出正剪力峰值", "#444444", 7.4, "normal"))
    add_info_box(info_n, n_items, anchor=(0.012, 0.990))

    m_items = [("【最大弯矩 $|M|$（kN·m）】", "#111111", 8.3, "bold")]
    for lab, st, c in [("静水", st_static, COL["static"]), ("中拱 r=1.25", st_hog, COL["hog"]), ("中垂 r=1.25", st_sag, COL["sag"])]:
        e = mabs(st)
        m_items.append((f"● {lab}：{fmt(e['value'],1)}", c, 7.9, "normal"))
        m_items.append((f"　x={e['x_mid_m']:.2f} m（站{e['station_equiv']:.2f}）", c, 7.6, "normal"))
    m_items.append(("【波浪附加弯矩幅值 $|M_w|$】", "#111111", 8.1, "bold"))
    m_items.append(("● 中拱：+%s（%.2f×CCS）" % (fmt(st_hog["load"]["Mw"]["amplitude_kNm"], 1), st_hog["load"]["Mw"]["amplitude_kNm"] / CCS_MW), COL["hog"], 7.8, "normal"))
    m_items.append(("● 中垂：−%s（%.2f×CCS）" % (fmt(st_sag["load"]["Mw"]["amplitude_kNm"], 1), st_sag["load"]["Mw"]["amplitude_kNm"] / CCS_MW), COL["sag"], 7.8, "normal"))
    m_items.append((f"CCS 2026 §2.2.4.5 基准 {CCS_MW:,.0f} kN·m", "#444444", 7.4, "normal"))
    m_items.append(("（未做史密斯修正，略偏高属正常）", "#444444", 7.4, "normal"))
    add_info_box(info_m, m_items, anchor=(0.012, 0.992))

    states = [DATA["summary"]["states"]["static"], DATA["summary"]["states"]["r_1.25_hog"], DATA["summary"]["states"]["r_1.25_sag"]]
    make_table_ax(fig, [0.058, 0.012, 0.92, 0.105],
                  ["静水平衡", "中拱 r=1.25 m", "中垂 r=1.25 m"], states,
                  [COL["static"], COL["hog"], COL["sag"]])
    fig.savefig(FIGDIR / "qnm_r125_hog_sag.png", dpi=200)
    fig.savefig(FIGDIR / "qnm_r125_hog_sag.pdf")
    plt.close(fig)
    print("[plot] r=1.25 q/N/M figure written")


# ===========================================================================
# Figure 3: r=2.50 comparison (vs r=1.25 & CCS Mw)
# ===========================================================================
def make_qnm_r250():
    h125 = DATA["wave_states"]["r_1.25"]["hog"]
    s125 = DATA["wave_states"]["r_1.25"]["sag"]
    h250 = DATA["wave_states"]["r_2.50"]["hog"]
    s250 = DATA["wave_states"]["r_2.50"]["sag"]
    x = np.array(h250["load"]["curves"]["x_mid_m"], dtype=float)

    fig = plt.figure(figsize=(15.8, 13.6), dpi=200)
    gs = fig.add_gridspec(4, 2, width_ratios=[2.75, 1.38], height_ratios=[1, 1, 1.15, 1.0],
                          left=0.064, right=0.987, top=0.878, bottom=0.082, wspace=0.055, hspace=0.33)
    axq = fig.add_subplot(gs[0, 0])
    axn = fig.add_subplot(gs[1, 0], sharex=axq)
    axm = fig.add_subplot(gs[2, 0], sharex=axq)
    axb = fig.add_subplot(gs[3, 0])
    iq = fig.add_subplot(gs[0, 1])
    inforow = fig.add_subplot(gs[1, 1])
    im = fig.add_subplot(gs[2, 1])
    for ax in (iq, inforow, im):
        ax.axis("off")

    fig.suptitle(f"{SHIP_NAME} 对照工况 r = 2.50 m（指导书旧波高 h=5.0 m）：q / N / M 曲线及与 r = 1.25 m、CCS 2026 Mw 对照",
                 x=0.5, y=0.974, fontsize=16.4, fontweight="bold")
    fig.text(0.5, 0.943,
             f"粗实/粗点划线 = r=2.50 m 中拱/中垂；细虚线 = r=1.25 m 主工况（CCS 2026 A级）参考；全部工况含尾悬体与 k={K_APP:.6f}，并按含梁拱甲板面积封顶截断",
             ha="center", va="center", fontsize=9.0, color="#333333")

    # q panel
    axq.plot(x, h125["load"]["curves"]["q_kN_m"], color=COL["hog"], lw=1.1, alpha=0.50, ls="--", label="中拱 r=1.25 m")
    axq.plot(x, s125["load"]["curves"]["q_kN_m"], color=COL["sag"], lw=1.1, alpha=0.50, ls="--", label="中垂 r=1.25 m")
    axq.plot(x, h250["load"]["curves"]["q_kN_m"], color=COL["hog"], lw=2.2, label="中拱 r=2.50 m")
    axq.plot(x, s250["load"]["curves"]["q_kN_m"], color=COL["sag"], lw=2.2, ls="-.", label="中垂 r=2.50 m")
    style_qnm_axis(axq, yzero=True, ylabel="q = W−b (kN/m)\n（向下为正）")
    axq.set_title("① r=2.50 m 载荷曲线 q(x)=W(x)−b(x)", loc="left", fontsize=10.8, fontweight="bold", pad=5)
    qmax = max(max(abs(float(np.min(h250["load"]["curves"]["q_kN_m"]))), abs(float(np.max(h250["load"]["curves"]["q_kN_m"])))),
               max(abs(float(np.min(s250["load"]["curves"]["q_kN_m"]))), abs(float(np.max(s250["load"]["curves"]["q_kN_m"])))))
    axq.set_ylim(-qmax * 1.20, qmax * 1.18)
    axq.legend(loc="upper right", ncol=2, fontsize=7.8, framealpha=0.93, borderpad=0.3)

    # N panel
    axn.plot(x, h125["load"]["curves"]["N_kN"], color=COL["hog"], lw=1.1, alpha=0.48, ls="--", label="中拱 r=1.25 m")
    axn.plot(x, s125["load"]["curves"]["N_kN"], color=COL["sag"], lw=1.1, alpha=0.48, ls="--", label="中垂 r=1.25 m")
    axn.plot(x, h250["load"]["curves"]["N_kN"], color=COL["hog"], lw=2.2, label="中拱 r=2.50 m")
    axn.plot(x, s250["load"]["curves"]["N_kN"], color=COL["sag"], lw=2.2, ls="-.", label="中垂 r=2.50 m")
    style_qnm_axis(axn, yzero=True, ylabel="N(x) 剪力  (kN)")
    axn.set_title("② r=2.50 m 剪力曲线 N(x)=∫q dx", loc="left", fontsize=10.8, fontweight="bold", pad=5)
    Nlim = max(float(np.max(np.abs(h250["load"]["curves"]["N_kN"]))),
               float(np.max(np.abs(s250["load"]["curves"]["N_kN"])))) * 1.38
    axn.set_ylim(-Nlim, Nlim)
    axn.legend(loc="upper right", ncol=2, fontsize=7.8, framealpha=0.93, borderpad=0.3)
    for st, col in [(h250, COL["hog"]), (s250, COL["sag"])]:
        ex = st["load"]["extremes"]["N_kN"]["max_abs"]
        add_extreme_marker(axn, ex["x_mid_m"], ex["value"], col)
        exp = st["load"]["extremes"]["N_kN"]["max_positive"]
        add_extreme_marker(axn, exp["x_mid_m"], exp["value"], col)

    # M panel
    axm.plot(x, h125["load"]["curves"]["M_kNm"], color=COL["hog"], lw=1.1, alpha=0.48, ls="--", label="中拱 r=1.25 m")
    axm.plot(x, s125["load"]["curves"]["M_kNm"], color=COL["sag"], lw=1.1, alpha=0.48, ls="--", label="中垂 r=1.25 m")
    axm.plot(x, h250["load"]["curves"]["M_kNm"], color=COL["hog"], lw=2.2, label="中拱 r=2.50 m")
    axm.plot(x, s250["load"]["curves"]["M_kNm"], color=COL["sag"], lw=2.2, ls="-.", label="中垂 r=2.50 m")
    style_qnm_axis(axm, yzero=True, ylabel="M(x) 弯矩  (kN·m)")
    _Mstatic = abs(float(DATA["summary"]["states"]["static"]["M_min"]["value"]))
    axm.set_title(f"③ r=2.50 m 弯矩曲线 M(x)=∫N dx（静水负弯矩 −{_Mstatic:,.0f} kN·m 叠加波浪附加弯矩）",
                  loc="left", fontsize=10.8, fontweight="bold", pad=5)
    Mmin = min(float(np.min(h250["load"]["curves"]["M_kNm"])), float(np.min(s250["load"]["curves"]["M_kNm"])))
    Mmax = max(float(np.max(h250["load"]["curves"]["M_kNm"])), float(np.max(s250["load"]["curves"]["M_kNm"])))
    axm.set_ylim(Mmin * 1.24 - 1500, max(Mmax * 1.5, 12000))
    axm.legend(loc="lower left", ncol=2, fontsize=7.8, framealpha=0.93, borderpad=0.3)
    for st, col in [(h250, COL["hog"]), (s250, COL["sag"])]:
        ex = st["load"]["extremes"]["M_kNm"]["max_abs"]
        add_extreme_marker(axm, ex["x_mid_m"], ex["value"], col)

    # Bar chart Mw signed
    labels = ["r=1.25\n中拱", "r=1.25\n中垂", "r=2.50\n中拱", "r=2.50\n中垂"]
    vals = [h125["load"]["Mw"]["amplitude_kNm"], -s125["load"]["Mw"]["amplitude_kNm"],
            h250["load"]["Mw"]["amplitude_kNm"], -s250["load"]["Mw"]["amplitude_kNm"]]
    cols = [COL["hog"], COL["sag"], COL["hog"], COL["sag"]]
    alphas = [0.52, 0.52, 0.95, 0.95]
    bars = axb.bar(range(4), vals, color=cols, edgecolor="#222222", linewidth=0.8)
    for b, a in zip(bars, alphas):
        b.set_alpha(a)
    axb.axhline(0, color="#333333", lw=0.9)
    axb.axhline(CCS_MW, color="#d94801", lw=1.6, ls="--", label=f"CCS 2026 基准 +{CCS_MW:,.0f} kN·m")
    axb.axhline(-CCS_MW, color="#d94801", lw=1.2, ls=":", label=f"−{CCS_MW:,.0f} kN·m")
    vmax = max(abs(v) for v in vals)
    for i, v in enumerate(vals):
        ytxt = v + (0.07 * vmax if v >= 0 else -0.07 * vmax)
        va = "bottom" if v >= 0 else "top"
        axb.text(i, ytxt, f"{v:+,.0f}\n({abs(v)/CCS_MW:.2f}×CCS)", ha="center", va=va, fontsize=8.0, color="#111111")
    axb.set_xticks(range(4))
    axb.set_xticklabels(labels, fontsize=8.8)
    axb.set_ylabel("波浪附加弯矩 $M_w$ (kN·m)\n中拱(+) / 中垂(−)", fontsize=9.0)
    axb.set_ylim(-vmax * 1.55, vmax * 1.58)
    axb.set_xlim(-0.65, 3.65)
    axb.grid(axis="y", color="#cccccc", lw=0.6, alpha=0.7)
    axb.set_title(f"④ 波浪附加弯矩幅值 $|M_w|=|M_{{total}}-M_{{static}}|$ 与 r=1.25 m、CCS 2026 §2.2.4.5 基准 {CCS_MW:,.0f} kN·m 量化对照",
                  loc="left", fontsize=10.5, fontweight="bold", pad=5)
    axb.legend(loc="upper right", fontsize=7.7, framealpha=0.93, borderpad=0.3)
    axb.tick_params(labelsize=8.0)
    axm.set_xlabel("距舯纵向坐标 x_mid（m，向首为正）", fontsize=9.8)
    for ax in (axq, axn, axm):
        ax.set_xlim(X_AFT - 0.7, X_FWD + 0.7)
        ax.tick_params(labelsize=8.0)

    # right info boxes
    eqh, eqs = h250["equilibrium"], s250["equilibrium"]
    add_info_box(iq, [
        ("【r=2.50 m 对照工况】", "#111111", 8.2, "bold"),
        (f"• 坦谷波 λ=L={L_SHIP:.1f} m，h=5.0 m", "#222222", 7.7, "normal"),
        ("• 主工况 r=1.25 m（CCS 2026 A级）", "#222222", 7.7, "normal"),
        (f"• r=2.50 中拱超甲板 {len(eqh.get('deck_edge_submerged_stations', []))} 站", COL["hog"], 7.7, "normal"),
        ("　均按含梁拱满浸面积封顶", COL["hog"], 7.6, "normal"),
        (f"• r=2.50 中垂超甲板 {len(eqs.get('deck_edge_submerged_stations', []))} 站", COL["sag"], 7.7, "normal"),
        ("• 中拱波轴线 Tf=%.3f，Ta=%.3f m" % (eqh["Tf_axis_m"], eqh["Ta_axis_m"]), COL["hog"], 7.7, "normal"),
        ("• 中垂波轴线 Tf=%.3f，Ta=%.3f m" % (eqs["Tf_axis_m"], eqs["Ta_axis_m"]), COL["sag"], 7.7, "normal"),
        ("• 平衡误差：排水量 %.4f%% / %.4f%%" % (eqh["disp_err_pct"], eqs["disp_err_pct"]), "#222222", 7.7, "normal"),
        ("　浮心 %.4f%%L / %.4f%%L" % (eqh["xb_err_pct_L"], eqs["xb_err_pct_L"]), "#222222", 7.7, "normal"),
        ("• 闭合残差 N/M（%%）：中拱 %.4f / %.4f" % (h250["load"]["ends"]["shear_closure_pct"], h250["load"]["ends"]["moment_closure_pct"]), COL["hog"], 7.7, "normal"),
        ("　中垂 %.4f / %.4f" % (s250["load"]["ends"]["shear_closure_pct"], s250["load"]["ends"]["moment_closure_pct"]), COL["sag"], 7.7, "normal"),
    ], anchor=(0.012, 0.992))

    def ext_text(st, key):
        e = st["load"]["extremes"][key]["max_abs"]
        return f"{fmt(e['value'],1)} @ x={e['x_mid_m']:.2f} m (站{e['station_equiv']:.2f})"

    items_n = [("【最大剪力 $|N|$（kN）】", "#111111", 8.2, "bold")]
    for lab, st, c in [("中拱 r=2.50", h250, COL["hog"]), ("中垂 r=2.50", s250, COL["sag"]),
                       ("中拱 r=1.25", h125, "#b05a5a"), ("中垂 r=1.25", s125, "#5a7fb5")]:
        items_n.append((f"● {lab}：{fmt(st['load']['extremes']['N_kN']['max_abs']['value'],1)}", c, 7.8, "normal"))
        e = st["load"]["extremes"]["N_kN"]["max_abs"]
        items_n.append((f"　x={e['x_mid_m']:.2f} m（站{e['station_equiv']:.2f}）", c, 7.5, "normal"))
    items_n.append(("○ 空心圆 = r=2.50 中拱/中垂 |N|max", "#444444", 7.3, "normal"))
    items_n.append(("　同时标出正剪力峰值", "#444444", 7.3, "normal"))
    add_info_box(inforow, items_n, anchor=(0.012, 0.990))

    items_m = [("【最大弯矩 $|M|$（kN·m）】", "#111111", 8.2, "bold")]
    for lab, st, c in [("中拱 r=2.50", h250, COL["hog"]), ("中垂 r=2.50", s250, COL["sag"]),
                       ("中拱 r=1.25", h125, "#b05a5a"), ("中垂 r=1.25", s125, "#5a7fb5")]:
        items_m.append((f"● {lab}：{fmt(st['load']['extremes']['M_kNm']['max_abs']['value'],1)}", c, 7.8, "normal"))
        e = st["load"]["extremes"]["M_kNm"]["max_abs"]
        items_m.append((f"　x={e['x_mid_m']:.2f} m（站{e['station_equiv']:.2f}）", c, 7.5, "normal"))
    items_m.append(("【波浪附加弯矩 $|M_w|$】", "#111111", 8.0, "bold"))
    for lab, st, c, sign in [("中拱 r=2.50", h250, COL["hog"], "+"), ("中垂 r=2.50", s250, COL["sag"], "−"),
                             ("中拱 r=1.25", h125, "#b05a5a", "+"), ("中垂 r=1.25", s125, "#5a7fb5", "−")]:
        amp = st["load"]["Mw"]["amplitude_kNm"]
        items_m.append((f"● {lab}：{sign}{fmt(amp,0)}（{amp/CCS_MW:.2f}×CCS）", c, 7.7, "normal"))
    add_info_box(im, items_m, anchor=(0.012, 0.992))

    fig.text(0.064, 0.012,
             "注：r=2.50 m 下大量站位波面高于主甲板边线，浸水面积在含梁拱满浸面积处封顶截断，绝不向空气中线性外推；"
             f"本图未做史密斯修正，按教材说明波浪附加弯矩较规范值偏高属正常；CCS 2026 §2.2.4.5 基准取 {CCS_MW:,.0f} kN·m（a_w=1.0，Cb截断{float(PD['Cb_rule_clamped']):g}）。",
             fontsize=7.5, color="#444444")
    fig.savefig(FIGDIR / "qnm_r250_compare.png", dpi=200)
    fig.savefig(FIGDIR / "qnm_r250_compare.pdf")
    plt.close(fig)
    print("[plot] r=2.50 comparison figure written")


if __name__ == "__main__":
    make_bonjean()
    make_qnm_r125()
    make_qnm_r250()
    print("[plot] all figures done")
