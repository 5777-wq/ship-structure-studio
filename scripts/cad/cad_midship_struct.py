# -*- coding: utf-8 -*-
"""M3-V2 Round 2 图纸一：宁东湖 282《中横剖面图》A2 594x420 mm，1:50。
Round 1 打回 8 项逐项修复版：
  - Ⅰ/Ⅱ/Ⅲ/Ⅳ、旁桁材开孔图、A-A 直接调用 work/cad_template_details_exact.json 原院真源（_docs/07 place_exact_detail）；
  - #50 标题改 #53、跑道形人孔 + -10x100 点划加强筋 + 4 组 Γ 纵骨、删除 8 个怪三角与蜘蛛网引线、z_T 并入右侧标高链；
  - #51 内底光洁、C 形托板弧线、梁拱弦线 + CL 半圆弧 f=200、节点圈精确套在真实角隅；
  - B-B 改窄条单道水密舱壁立面侧剖；#14 补甲板横梁外舷折边肘板并改短折引线；
  - 1:3 舷顶列板节点补齐 50/2/45°/封底焊/R2 箭头与短折引线；摘要文字改 cm2-m / cm2-m2（严格 GB2312）。"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import argparse
import cad_common as _C


def _parse_args(argv=None):
    ap = argparse.ArgumentParser(description="M3-V2 中横剖面图 A2 1:50 生成器")
    ap.add_argument("--spec", default=None)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--cad-source", default=None)
    ap.add_argument("--cad-details", default=None)
    ap.add_argument("--no-autocad", action="store_true")
    return ap.parse_args(argv)


_ARGS = _parse_args()
_C.configure(spec=_ARGS.spec, out_dir=_ARGS.out_dir, cad_source=_ARGS.cad_source,
             cad_details=_ARGS.cad_details, no_autocad=_ARGS.no_autocad)
from cad_common import (Sheet, OUT, WORK, ROOT, TPL, HULL, fx, comp_profile, load_truth,
                        rrect_pts, ellipse_pts)

TR = load_truth()
CM = TR["cm"]
GEO = TR["struct"]["design_geometry"]
SPEC = TR["spec"]
D2 = TR["d2"]
SEC = D2["section"]
PAR = D2["parameters"]
DET = json.load(open(_C.DET_PATH, encoding="utf-8"))["midship_details_real_mm"]


def T(cid):
    return float(CM[cid]["actual_mm"])


def PROF(cid):
    return comp_profile(CM[cid])


T_BOT = T("P01_bottom_plate"); T_KEEL = T("P02_keel_plate"); T_SIDE = T("P04_side_plate")
T_SHEER = T("P05_sheerstrake"); T_IB = T("P09_inner_bottom_plate"); T_DECK = T("P10_strength_deck")
T_EDGE = T("P11_deck_edge_plate"); T_CORNER = T("P12_hatch_corner_insert")
T_COAM = T("P20_coaming_long_plate")
T_FLOOR = float(CM["P30_solid_floor"]["extra"]["t_actual_mm"])
T_WTFLOOR = float(CM["P31_watertight_floor"]["actual"])
HOLE_H = float(CM["P30_solid_floor"]["extra"]["manhole"]["h1_mm"])
HOLE_B = float(CM["P30_solid_floor"]["extra"]["manhole"]["b1_mm"])
PROF_ORD_F = PROF("P40_outer_ordinary_frame")
PROF_STRONGF = PROF("P42_outer_strong_frame")
PROF_STRONGB = PROF("P26_deck_strong_beam_outside")
PROF_DECKBEAM = PROF("P27_deck_beam_outside")
PROF_HSTRUT = PROF("P46_horizontal_strut")
PROF_DSTRUT = PROF("P47_diagonal_strut")
PROF_PILLAR = fx(CM["ER05_pillar"]["extra"]["profile"]["name"])
PROF_ER_FLOOR = PROF("ER02_floor")
PROF_ER_BEAM = PROF("ER07_deck_beam")
_geo_vg = GEO["coaming_vertical_girder_mm"]
PROF_COAM_GIRDER = f"T{_geo_vg[0]:g}×{_geo_vg[1]:g}+{_geo_vg[2]:g}×{_geo_vg[3]:g}"

L = 55.0
SCALE = 50.0
HALF = 4920.0
D = 5130.0
CAMBER = 200.0
HDB = 700.0
INNER_Y = 3700.0
B_MLD = 9840.0
Z_T = 6216.9

W_PAPER, H_PAPER = 594.0, 420.0
SH = Sheet(W_PAPER, H_PAPER, SCALE)

DIMS = {
    "LOA": "58.80 m",
    "LPP": "55.00 m",
    "B": "9.84 m",
    "D": "5.13 m",
    "d": "4.51 m",
    "s": "500/600/500",
    "f": "0.20 m",
}
SH.draw_frame("frame_JH_A2", "NDH282-110-04", "中横剖面图", "1:50", DIMS)


# ---------------------------------------------------------------------------
# 通用几何辅助（纸面坐标 mm，原点左下、Y 向上）
# ---------------------------------------------------------------------------
def zdeck(y_mm: float) -> float:
    """甲板梁拱二次抛物线 z(y)=D+f(1-(y/(B/2))^2)（真实 mm）。"""
    yy = max(-HALF, min(HALF, float(y_mm)))
    return D + CAMBER * (1.0 - (yy / HALF) ** 2)


def map_pts(pts_yz, xcl, ybl, side):
    return [(xcl + side * y / SCALE, ybl + z / SCALE) for y, z in pts_yz]


def draw_poly_yz(pts_yz, xcl, ybl, side, layer="粗实线", close=True):
    SH.polyline(map_pts(pts_yz, xcl, ybl, side), layer=layer, close=close)


def shell_strip_pts(h_db=True):
    """右舷（y>=0）外板真实双线带（视觉板厚 45mm），含平底/圆舭/舷侧。"""
    v = 45.0
    R = 450.0
    cy_c = 450.0
    pts = [(0.0, 0.0), (4470.0, 0.0)]
    for i in range(1, 13):
        a = math.radians(-90.0 + 90.0 * i / 12.0)
        pts.append((4470.0 + R * math.cos(a), cy_c + R * math.sin(a)))
    pts.append((4920.0, 5130.0))
    pts.append((4920.0 - v, 5130.0))
    Ri = R - v
    for i in range(12, -1, -1):
        a = math.radians(-90.0 + 90.0 * i / 12.0)
        pts.append((4470.0 + Ri * math.cos(a), cy_c + Ri * math.sin(a)))
    pts.append((0.0, v))
    return pts


def deck_band_pts(y1, y2, t_vis=45.0, n=28):
    ys = [y1 + (y2 - y1) * i / n for i in range(n + 1)]
    top = [(y, zdeck(y)) for y in ys]
    bot = [(y, zdeck(y) - t_vis) for y in reversed(ys)]
    return top + bot


def inner_bottom_band_pts(y1=0.0, y2=INNER_Y, z=700.0, t_vis=45.0, n=16):
    ys = [y1 + (y2 - y1) * i / n for i in range(n + 1)]
    return [(y, z) for y in ys] + [(y, z - t_vis) for y in reversed(ys)]


def inner_hull_band_pts(z0=700.0, z1=None, y1=INNER_Y, t_vis=45.0):
    if z1 is None:
        z1 = zdeck(INNER_Y)
    y2 = y1 + t_vis
    return [(y1, z0), (y2, z0), (y2, zdeck(y2) if z1 >= zdeck(INNER_Y) - 1 else z1), (y1, z1)]


def coaming_band_pts(y=INNER_Y, z0=None, z1=None, t_vis=45.0):
    if z0 is None:
        z0 = zdeck(INNER_Y)
    if z1 is None:
        z1 = z0 + GEO["coaming_height_m"] * 1000.0
    return [(y, z0), (y + t_vis, z0), (y + t_vis, z1), (y, z1)]


def gamma_pts(xp, yp_base, up=True, toward=1.0, web=2.3, fl=1.35, t=0.55):
    """倒角钢 Γ 截面（纸面 mm，闭口 L 形）焊于板内表面。"""
    if up:
        y0, y1 = yp_base, yp_base + web
        pts = [(xp - t / 2, y0), (xp + t / 2, y0), (xp + t / 2, y1 - t),
               (xp + toward * fl, y1 - t), (xp + toward * fl, y1), (xp - t / 2, y1)]
    else:
        y0, y1 = yp_base, yp_base - web
        pts = [(xp - t / 2, y0), (xp + t / 2, y0), (xp + t / 2, y1 + t),
               (xp + toward * fl, y1 + t), (xp + toward * fl, y1), (xp - t / 2, y1)]
    if toward < 0:
        pts = [(2 * xp - x, y) for x, y in pts]
    return pts


def rect_pts(x1, y1, x2, y2):
    return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]


def racetrack_pts(cx, cy, w, h, n=10):
    """跑道形（两侧半圆 + 中间平直段）人孔/减轻孔闭合轮廓（纸面 mm）。"""
    r = h / 2.0
    flat = max(0.0, (w - h) / 2.0)
    pts = []
    for k in range(n + 1):
        a = -math.pi / 2.0 + math.pi * k / n
        pts.append((cx + flat + r * math.cos(a), cy + r * math.sin(a)))
    for k in range(n + 1):
        a = math.pi / 2.0 + math.pi * k / n
        pts.append((cx - flat + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def draw_break_wave_vertical(x, y1, y2, amp=0.6):
    SH.wave_break(x, y1, x, y2, amp=amp, waves=2.2, n=22, layer="细实线")


def draw_common_shell(xcl, ybl, side, deck_y1, deck_y2=HALF, inner_z0=700.0,
                      inner_to_bottom=False, wcoam=False, coam_girder=False, deck_full=False):
    draw_poly_yz(shell_strip_pts(), xcl, ybl, side, "粗实线", True)
    if deck_full:
        dy1, dy2 = 0.0, HALF
    else:
        dy1, dy2 = deck_y1, deck_y2
    draw_poly_yz(deck_band_pts(dy1, dy2), xcl, ybl, side, "粗实线", True)
    if inner_z0 is not None:
        draw_poly_yz(inner_bottom_band_pts(0.0, INNER_Y, 700.0), xcl, ybl, side, "粗实线", True)
        z1 = zdeck(INNER_Y)
        if inner_to_bottom:
            draw_poly_yz(inner_hull_band_pts(0.0, z1, INNER_Y, 45.0), xcl, ybl, side, "粗实线", True)
        else:
            draw_poly_yz(inner_hull_band_pts(700.0, z1, INNER_Y, 45.0), xcl, ybl, side, "粗实线", True)
    if wcoam:
        z0 = zdeck(INNER_Y)
        z1 = z0 + GEO["coaming_height_m"] * 1000.0
        draw_poly_yz(coaming_band_pts(INNER_Y, z0, z1, 45.0), xcl, ybl, side, "粗实线", True)
        draw_poly_yz([(INNER_Y - 60.0, z1), (INNER_Y + 60.0, z1),
                      (INNER_Y + 60.0, z1 + 45.0), (INNER_Y - 60.0, z1 + 45.0)],
                     xcl, ybl, side, "粗实线", True)
        zs = z0 + 500.0
        draw_poly_yz([(INNER_Y + 45.0, zs), (INNER_Y + 165.0, zs),
                      (INNER_Y + 165.0, zs + 30.0), (INNER_Y + 45.0, zs + 30.0)],
                     xcl, ybl, side, "粗实线", True)
    if coam_girder:
        z0 = zdeck(INNER_Y)
        z1 = z0 + GEO["coaming_height_m"] * 1000.0
        draw_poly_yz([(INNER_Y + 45.0, z0), (INNER_Y + 165.0, z0),
                      (INNER_Y + 165.0, z1 - 20.0), (INNER_Y + 45.0, z1 - 20.0)],
                     xcl, ybl, side, "粗实线", True)
        draw_poly_yz([(INNER_Y + 45.0, z0), (INNER_Y + 285.0, z0),
                      (INNER_Y + 45.0, z0 + 280.0)], xcl, ybl, side, "细实线", True)


def draw_cl_bl(xcl, ybl, side):
    SH.line(xcl, ybl - 8.5, xcl, ybl + (zdeck(INNER_Y) + 1000.0) / SCALE + 7.0, "中心线")
    if side < 0:
        SH.line(xcl - 108.4, ybl, xcl + 10.0, ybl, "中心线")
    else:
        SH.line(xcl - 10.0, ybl, xcl + 108.4, ybl, "中心线")
    SH.text(xcl + (2.4 if side > 0 else -2.4), ybl + 2.2, "CL", h=2.0, layer="文字",
            align=("left" if side > 0 else "right"))
    ox = xcl + side * HALF / SCALE
    if side > 0:
        SH.text(ox + 0.7, ybl - 2.2, "BL", h=2.0, layer="文字", align="left")
    else:
        SH.text(ox - 2.7, ybl + 2.2, "BL", h=2.0, layer="文字", align="right")


def draw_title_above(xcl, ybl, side, num, sub, arrow_dir):
    cx = xcl + side * 50.0
    top = ybl + (zdeck(INNER_Y) + 1000.0) / SCALE
    SH.text(cx, top + 17.0, num, h=4.4, layer="文字", align="center")
    SH.text(cx, top + 11.2, sub, h=2.0, layer="文字", align="center")
    ax1, ax2 = cx - 9.0, cx + 9.0
    SH.line(ax1, top + 6.5, ax2, top + 6.5, "标注")
    if arrow_dir < 0:
        SH.arrow((ax1, top + 6.5), (ax2, top + 6.5), size=1.2)
    else:
        SH.arrow((ax2, top + 6.5), (ax1, top + 6.5), size=1.2)


def t_girder_h(xp_attach, yp, dirx, web=5.5, fl=2.8, th=0.8, layer="粗实线"):
    if dirx >= 0:
        pts = [(xp_attach, yp - th / 2), (xp_attach + web - th, yp - th / 2),
               (xp_attach + web - th, yp - fl / 2), (xp_attach + web, yp - fl / 2),
               (xp_attach + web, yp + fl / 2), (xp_attach + web - th, yp + fl / 2),
               (xp_attach + web - th, yp + th / 2), (xp_attach, yp + th / 2)]
    else:
        pts = [(xp_attach, yp - th / 2), (xp_attach - web + th, yp - th / 2),
               (xp_attach - web + th, yp - fl / 2), (xp_attach - web, yp - fl / 2),
               (xp_attach - web, yp + fl / 2), (xp_attach - web + th, yp + fl / 2),
               (xp_attach - web + th, yp + th / 2), (xp_attach, yp + th / 2)]
    SH.polyline(pts, layer=layer, close=True)


def bracket_bay(xa, xb, ybl, z0=0.9, z1=13.1):
    """_docs/07 §2.6 组合肋板 C 形托板弧线（双底内，端点贴死上下面板）。"""
    w = xb - xa
    inset = min(4.4, w * 0.24)
    bulge = min(1.8, inset * 0.45)
    h = z1 - z0
    pts_l = [(xa + inset, ybl + z0), (xa + inset + bulge, ybl + z0 + 0.25 * h),
             (xa + inset + bulge, ybl + z0 + 0.75 * h), (xa + inset, ybl + z1)]
    pts_r = [(xb - inset, ybl + z0), (xb - inset - bulge, ybl + z0 + 0.25 * h),
             (xb - inset - bulge, ybl + z0 + 0.75 * h), (xb - inset, ybl + z1)]
    SH.polyline(pts_l, layer="细实线", close=False)
    SH.polyline(pts_r, layer="细实线", close=False)
    SH.line(xa + inset * 0.55, ybl + z0, xa + inset * 0.55, ybl + z1, "中心线")
    SH.line(xb - inset * 0.55, ybl + z0, xb - inset * 0.55, ybl + z1, "中心线")


def node_mark(x, y, label, lx, ly, r=2.3):
    """节点圈（精确套在真实构件角隅）+ 短折引出编号。"""
    SH.circle(x, y, r, layer="细实线")
    dx, dy = lx - x, ly - y
    d = math.hypot(dx, dy)
    pe = (x + dx / d * r, y + dy / d * r)
    yl = ly - 1.62
    x0, x1 = lx - 0.9, lx + 0.9
    if pe[0] <= lx:
        land = (x0 - 0.9, yl)
        SH.line(land[0], yl, x1 + 0.3, yl, "标注")
    else:
        land = (x1 + 0.9, yl)
        SH.line(x0 - 0.3, yl, land[0], yl, "标注")
    SH.polyline([pe, land], layer="标注")
    SH.arrow(pe, land, size=0.85, layer="标注")
    SH.text(lx, ly, label, h=2.0, layer="文字", align="center")


def detail_target(obj, cx, cy, denom, wx, wy):
    """在精确详图真实折线顶点中找距期望位置最近的顶点，保证引线箭头落在真实构件上。"""
    best = None
    for pl in obj["polylines"]:
        for p in pl["pts"]:
            X, Y = cx + p[0] / denom, cy + p[1] / denom
            d = (X - wx) ** 2 + (Y - wy) ** 2
            if best is None or d < best[0]:
                best = (d, X, Y)
    return (best[1], best[2])


# ===========================================================================
# 剖面 1：货舱区弱框架 #51（左半剖，xp_cl=158, yp_bl=246）
# ===========================================================================
XCL51, YBL51, S51 = 158.0, 246.0, -1
draw_common_shell(XCL51, YBL51, S51, INNER_Y, HALF, 700.0, False, True, False)
draw_cl_bl(XCL51, YBL51, S51)
draw_title_above(XCL51, YBL51, S51, "#51", "与 #52 等普通肋位相似", -1)

# 中桁材（半剖）+ 旁桁材（双线 700×11 / 700×10）
draw_poly_yz([(0, 0), (45, 0), (45, 700), (0, 700)], XCL51, YBL51, S51, "粗实线", True)
draw_poly_yz([(1800, 0), (1890, 0), (1890, 700), (1800, 700)], XCL51, YBL51, S51, "粗实线", True)
# 组合肋板 C 形托板弧线（两格：中桁材-旁桁材、旁桁材-内舷底）
bracket_bay(122.0, 157.1, YBL51)
bracket_bay(84.0, 120.2, YBL51)
# 双底 4 组倒角钢 Γ（船底 + 内底，翼缘朝向 CL）
for yy in (617.0, 1233.0, 2467.0, 3083.0):
    xp = XCL51 + S51 * yy / SCALE
    SH.polyline(gamma_pts(xp, YBL51 + 0.9, True, 1.0, web=2.2, fl=1.35, t=0.5), layer="粗实线", close=True)
    SH.polyline(gamma_pts(xp, YBL51 + 13.1, False, 1.0, web=2.5, fl=1.6, t=0.5), layer="粗实线", close=True)

# 舷舱普通肋骨（外舷 / 内舷）与角隅、舭部三角折边肘板（闭合）
outer_fr = [(4875, 450), (4750, 450), (4750, 5098), (4875, 5088)]
inner_fr = [(3745, 700), (3870, 700), (3870, 5170), (3745, 5172)]
draw_poly_yz(outer_fr, XCL51, YBL51, S51, "粗实线", True)
draw_poly_yz(inner_fr, XCL51, YBL51, S51, "粗实线", True)
draw_poly_yz([(4750, 450), (4875, 450), (4750, 650)], XCL51, YBL51, S51, "细实线", True)
draw_poly_yz([(4750, 5098), (4875, 5088), (4650, 5098)], XCL51, YBL51, S51, "细实线", True)
draw_poly_yz([(3870, 700), (3745, 700), (3870, 880)], XCL51, YBL51, S51, "细实线", True)
draw_poly_yz([(3870, 5170), (3745, 5172), (4000, 5150)], XCL51, YBL51, S51, "细实线", True)
# 甲板普通横梁 L125×80×8（沿梁拱下偏 125 mm）
beam_top = [(y, zdeck(y) - 45.0) for y in [3700 + 1220 * i / 16 for i in range(17)]]
beam_bot = [(y, zdeck(y) - 45.0 - 125.0) for y in [3700 + 1220 * i / 16 for i in range(16, -1, -1)]]
draw_poly_yz(beam_top + beam_bot, XCL51, YBL51, S51, "粗实线", True)
# 舷侧纵桁 & 内舷水平桁 T275×8+140×8（z=3100）
t_girder_h(XCL51 - 4875 / SCALE, YBL51 + 3100 / SCALE, +1, layer="粗实线")
t_girder_h(XCL51 - 3745 / SCALE, YBL51 + 3100 / SCALE, -1, layer="粗实线")
# 舱口围板外侧肘板
draw_poly_yz([(3745, zdeck(3745) - 45), (3925, zdeck(3745) - 45), (3745, zdeck(3745) - 245)],
             XCL51, YBL51, S51, "细实线", True)

# 节点圈 Ⅰ / Ⅲ（精确套在 #51 真实角隅接头上）
node_mark(60.5, YBL51 + 5088.6 / SCALE, "Ⅰ", 67.0, 342.5)
node_mark(60.5, YBL51 + 3100.0 / SCALE, "Ⅲ", 67.2, 301.8)

# #51 梁拱标注：甲板水平点划线 + CL 处半圆弧 + f=200
CAMB_Y = YBL51 + (D + CAMBER) / SCALE
SH.line(61.0, CAMB_Y, XCL51, CAMB_Y, "中心线")
SH.polyline(SH.arc_pts(XCL51, YBL51 + (D + CAMBER / 2.0) / SCALE, CAMBER / 2.0 / SCALE, 90.0, 270.0, 12),
            layer="细实线", close=False)
SH.dim_v(YBL51 + D / SCALE, CAMB_Y, 155.2, "f=200", x_from=XCL51, side="left", h=1.55, arrow=0.9,
         ext_gap=0.4, ext_over=0.5, text_dy=0.0, text_dx=1.85)
SH.text(152.6, 355.2, "梁拱 f=200", h=1.65, layer="文字", align="right")

# #51 构件引注（短折引线，全部落在纯白区）
SH.fold_callout((83.55, 361.0), 90.0, 365.5, "舱口围板 1000×12", h=1.55, align="left")
SH.fold_callout((82.9, 370.6), 63.0, 369.0, "顶缘面板 FB120×12", h=1.55, align="left")
SH.fold_callout((81.9, 360.6), 62.0, 364.8, "水平扶强材 FB120×5", h=1.55, align="left")
SH.fold_callout((83.6, 326.0), 89.0, 330.0, "内舷纵舱壁 t=10", h=1.55, align="left")
SH.fold_callout((61.3, 320.0), 64.0, 331.0, "普通肋骨 L125×80×8", h=1.55, align="left")
SH.fold_callout((103.5, 348.3), 111.0, 340.5, "甲板横梁 L125×80×8", h=1.55, align="left")
SH.fold_callout((108.0, 259.5), 90.0, 267.0, "内底板 t=10", h=1.55, align="left")
SH.fold_callout((120.0, 246.4), 108.0, 239.5, "船底板 t=10", h=1.55, align="left")

# ===========================================================================
# 剖面 2：货舱区强框架 #50（右半剖，xp_cl=190, yp_bl=246）
# ===========================================================================
XCL50, YBL50, S50 = 190.0, 246.0, +1
draw_common_shell(XCL50, YBL50, S50, INNER_Y, HALF, 700.0, False, True, True)
draw_cl_bl(XCL50, YBL50, S50)
draw_title_above(XCL50, YBL50, S50, "#50", "与 #53 等强框架相似", +1)

# 中桁材 / 旁桁材双线
draw_poly_yz([(0, 0), (45, 0), (45, 700), (0, 700)], XCL50, YBL50, S50, "粗实线", True)
draw_poly_yz([(1800, 0), (1890, 0), (1890, 700), (1800, 700)], XCL50, YBL50, S50, "粗实线", True)
# 实肋板 4 个标准跑道形人孔 380×500 + 十字中心线 + 两侧 -10×100 垂向点划加强筋
for yc in (460.0, 1390.0, 2310.0, 3240.0):
    xc = XCL50 + yc / SCALE
    cy = YBL50 + 350.0 / SCALE
    w_h, h_h = HOLE_B / SCALE, HOLE_H / SCALE
    SH.polyline(racetrack_pts(xc, cy, w_h, h_h, 10), layer="粗实线", close=True)
    SH.line(xc - w_h / 2 - 1.6, cy, xc + w_h / 2 + 1.6, cy, "中心线")
    SH.line(xc, cy - h_h / 2 - 1.4, xc, cy + h_h / 2 + 1.4, "中心线")
    for dx in (-(w_h / 2 + 0.7), (w_h / 2 + 0.7)):
        SH.line(xc + dx, YBL50 + 0.9, xc + dx, YBL50 + 13.1, "中心线")
# 4 组船底/内底倒角钢 Γ 纵骨符号（翼缘指向 CL）
for yy in (617.0, 1233.0, 2467.0, 3083.0):
    xp = XCL50 + yy / SCALE
    SH.polyline(gamma_pts(xp, YBL50 + 0.9, True, -1.0, web=2.2, fl=1.35, t=0.5), layer="粗实线", close=True)
    SH.polyline(gamma_pts(xp, YBL50 + 13.1, False, -1.0, web=2.5, fl=1.6, t=0.5), layer="粗实线", close=True)
# 舷舱单底实肋板 h=350 + 跑道孔 340×220
yb350 = 4908.7
draw_poly_yz([(INNER_Y, 350), (yb350, 350), (yb350, 305), (INNER_Y, 305)], XCL50, YBL50, S50, "粗实线", True)
xc_w = XCL50 + 4300.0 / SCALE
cy_w = YBL50 + 175.0 / SCALE
SH.polyline(racetrack_pts(xc_w, cy_w, 340.0 / SCALE, 220.0 / SCALE, 8), layer="粗实线", close=True)
SH.line(xc_w - 4.4, cy_w, xc_w + 4.4, cy_w, "中心线")
SH.line(xc_w, cy_w - 3.2, xc_w, cy_w + 3.2, "中心线")
draw_poly_yz([(INNER_Y + 45, 305), (INNER_Y + 260, 305), (INNER_Y + 45, 520)], XCL50, YBL50, S50, "细实线", True)

# 外/内舷强肋骨 T275×8+140×8
outer_sf = [(4875, 350), (4600, 350), (4600, 5110), (4875, 5088)]
inner_sf = [(3745, 700), (4020, 700), (4020, 5150), (3745, 5172)]
draw_poly_yz(outer_sf, XCL50, YBL50, S50, "粗实线", True)
draw_poly_yz(inner_sf, XCL50, YBL50, S50, "粗实线", True)
SH.line(XCL50 + 4600 / SCALE + 0.1, YBL50 + 350 / SCALE + 0.3,
        XCL50 + 4600 / SCALE + 0.1, YBL50 + 5110 / SCALE - 0.2, "细实线")
# 甲板强横梁 T225×8+140×8
sbeam_top = [(y, zdeck(y) - 45.0) for y in [3700 + 1220 * i / 18 for i in range(19)]]
sbeam_bot = [(y, zdeck(y) - 45.0 - 225.0) for y in [3700 + 1220 * i / 18 for i in range(18, -1, -1)]]
draw_poly_yz(sbeam_top + sbeam_bot, XCL50, YBL50, S50, "粗实线", True)
# 两端大三角折边肘板
draw_poly_yz([(3900, 3100), (3900, 3550), (4250, 3100)], XCL50, YBL50, S50, "细实线", True)
draw_poly_yz([(4550, 3100), (4550, 3550), (4310, 3100)], XCL50, YBL50, S50, "细实线", True)
# 水平撑材 Φ108×4（双线管壁 + 轴线）
z_s = 3100.0
draw_poly_yz([(4020, z_s + 108), (4600, z_s + 108), (4600, z_s), (4020, z_s)], XCL50, YBL50, S50, "粗实线", True)
SH.line(XCL50 + 4020 / SCALE, YBL50 + (z_s + 54) / SCALE, XCL50 + 4600 / SCALE, YBL50 + (z_s + 54) / SCALE, "中心线")
# 斜撑材 Φ60×4
p1 = (XCL50 + 4020 / SCALE, YBL50 + 2400 / SCALE)
p2 = (XCL50 + 4600 / SCALE, YBL50 + 1300 / SCALE)
vx, vy = p2[0] - p1[0], p2[1] - p1[1]
ln = math.hypot(vx, vy)
nx, ny = -vy / ln * 0.6, vx / ln * 0.6
SH.polyline([(p1[0] + nx, p1[1] + ny), (p2[0] + nx, p2[1] + ny),
             (p2[0] - nx, p2[1] - ny), (p1[0] - nx, p1[1] - ny)], layer="粗实线", close=True)
draw_poly_yz([(4020, 2400), (4330, 2400), (4020, 2100)], XCL50, YBL50, S50, "细实线", True)
draw_poly_yz([(4600, 1300), (4300, 1300), (4600, 1000)], XCL50, YBL50, S50, "细实线", True)

# 节点圈 Ⅱ / Ⅳ（精确套在 #50 真实角隅接头上）
node_mark(286.8, YBL50 + 5088.6 / SCALE, "Ⅱ", 278.6, 354.2)
node_mark(270.6, YBL50 + 3100.0 / SCALE + 0.5, "Ⅳ", 261.8, 302.0)

# 右侧标高尺寸链（z_T=6216.9 并入紧凑链）
SH.dim_v(YBL50, YBL50 + 700 / SCALE, 291.8, "h=700", x_from=288.4, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
SH.dim_v(YBL50, YBL50 + 3100 / SCALE, 298.4, "3100", x_from=288.4, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
SH.dim_v(YBL50, YBL50 + 5130 / SCALE, 304.8, "D=5130", x_from=288.4, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
SH.dim_v(YBL50 + zdeck(INNER_Y) / SCALE, YBL50 + (zdeck(INNER_Y) + 1000) / SCALE, 312.6, "1000",
         x_from=288.4, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
SH.dim_v(YBL50, YBL50 + Z_T / SCALE, 319.0, "z_T=6216.9", x_from=288.4, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
# 底部宽度尺寸链
BM = YBL50 - 8.0
SH.dim_h(XCL50, XCL50 + 1850 / SCALE, BM, "1850", h=1.6, arrow=1.0)
SH.dim_h(XCL50 + 1850 / SCALE, XCL50 + 3700 / SCALE, BM, "1850", h=1.6, arrow=1.0)
SH.dim_h(XCL50 + 3700 / SCALE, XCL50 + 4920 / SCALE, BM, "1220", h=1.6, arrow=1.0)
SH.dim_h(XCL50 + 3700 / SCALE, XCL50 + 4920 / SCALE, BM - 5.0, "3700 / B/2=4920", h=1.6, arrow=1.0)

# #50 8 条构件引注（全部短折、0 交叉、0 指空地）
SH.fold_callout((266.4, 364.0), 252.5, 374.4, "垂直桁 " + PROF_COAM_GIRDER, h=1.55, align="left")
SH.fold_callout((246.0, 345.95), 204.0, 339.0, "甲板强横梁 " + PROF_STRONGB, h=1.55, align="left")
SH.fold_callout((272.2, 309.2), 230.0, 314.0, "水平撑材 " + PROF_HSTRUT, h=1.55, align="left")
SH.fold_callout((271.2, 297.0), 230.0, 301.0, "强肋骨 " + PROF_STRONGF, h=1.55, align="left")
SH.fold_callout((274.5, 286.2), 232.0, 287.0, "斜撑材 " + PROF_DSTRUT, h=1.55, align="left")
SH.fold_callout((199.2, 257.0), 196.0, 274.0, "人孔 380×500", h=1.55, align="left")
SH.fold_callout((230.5, 251.0), 224.0, 264.0, "加强筋 -10×100", h=1.55, align="left")
SH.fold_callout((208.2, 251.8), 201.5, 264.3, "实肋板 700×10 @1800", h=1.55, align="left")

# ===========================================================================
# 剖面 3：B-B 窄条单道水密舱壁立面侧剖 + 水密横舱壁 #26（左下）
# ===========================================================================
BX0, BX1 = 40.0, 60.0
BY0, BY1 = 44.0, 168.0
# 顶/底甲板与船底折断板（双线窄板 + 两端折断波浪）
for yy, t in ((BY1 - 1.6, 1.6), (BY0, 1.6)):
    SH.polyline(rect_pts(BX0, yy, BX1, yy + t), layer="粗实线", close=True)
    for xx in (BX0, BX1):
        SH.wave_break(xx, yy, xx, yy + t, amp=0.45, waves=1.2, n=8, layer="细实线")
# 水密舱壁双线（竖向贯通上下板内壁）
SH.line(48.4, BY0 + 1.6, 48.4, BY1 - 1.6, "粗实线")
SH.line(50.0, BY0 + 1.6, 50.0, BY1 - 1.6, "粗实线")
# BL+3100 水平桁双线
Y_GR = 106.0
SH.polyline(rect_pts(BX0 + 2.0, Y_GR - 1.0, BX1 - 2.0, Y_GR + 1.0), layer="粗实线", close=True)
# 垂直扶强材 L110×70×6 侧面双线（被水平桁打断）
SH.polyline(rect_pts(51.4, BY0 + 1.6, 52.2, Y_GR - 1.0), layer="细实线", close=True)
SH.polyline(rect_pts(51.4, Y_GR + 1.0, 52.2, BY1 - 1.6), layer="细实线", close=True)
# 上下对称 45° 折边三角肘板（内外对称 4 块 + 折边双线）
tri_br = [
    [(50.0, BY1 - 1.6), (50.0, BY1 - 10.0), (58.4, BY1 - 1.6)],
    [(48.4, BY1 - 1.6), (48.4, BY1 - 10.0), (40.0, BY1 - 1.6)],
    [(50.0, BY0 + 1.6), (50.0, BY0 + 10.0), (58.4, BY0 + 1.6)],
    [(48.4, BY0 + 1.6), (48.4, BY0 + 10.0), (40.0, BY0 + 1.6)],
]
for tri in tri_br:
    SH.polyline(tri, layer="粗实线", close=True)
    # 自由斜边折边内平行线
    a, b = tri[1], tri[2]
    if b[0] > a[0]:
        SH.line(a[0], a[1] + 1.4, b[0] - 1.4, b[1], "细实线")
    else:
        SH.line(a[0], a[1] + 1.4, b[0] + 1.4, b[1], "细实线")
SH.text(50.0, 177.6, "B-B", h=2.8, layer="文字", align="center")
SH.text(50.0, 172.6, "舱壁立面侧剖", h=1.55, layer="文字", align="center")
SH.fold_callout((52.0, 108.0), 54.2, 117.5, "水平桁 BL+3100", h=1.45, align="left")

XCL26, YBL26, S26 = 182.0, 38.0, -1
draw_common_shell(XCL26, YBL26, S26, 0.0, HALF, 700.0, True, True, False)
draw_cl_bl(XCL26, YBL26, S26)
top26 = zdeck(INNER_Y) + 1000.0
SH.text(XCL26 - 49.0, YBL26 + top26 / SCALE + 22.0, "#26", h=4.2, layer="文字", align="center")
SH.text(XCL26 - 49.0, YBL26 + top26 / SCALE + 16.0, "水密横舱壁（与 #78 相似）", h=1.95, layer="文字", align="center")
for yy in (600.0, 1200.0, 1800.0, 2400.0, 3000.0, 3600.0):
    xp = XCL26 + S26 * yy / SCALE
    yb = YBL26 + 700.0 / SCALE
    yt = YBL26 + zdeck(yy) / SCALE
    SH.polyline(rect_pts(xp - 0.3, yb, xp + 0.3, yt), layer="粗实线", close=True)
for yy in (0.0, 1850.0):
    xp = XCL26 + S26 * yy / SCALE
    yb = YBL26 + 700.0 / SCALE
    yt = YBL26 + zdeck(yy) / SCALE
    SH.polyline(rect_pts(xp - 0.55, yb, xp + 0.55, yt), layer="粗实线", close=True)
draw_poly_yz([(0, 2900), (INNER_Y, 2900), (INNER_Y, 2800), (0, 2800)], XCL26, YBL26, S26, "粗实线", True)
hatch_end_top = [(y, zdeck(y) - 45.0) for y in [0 + INNER_Y * i / 20 for i in range(21)]]
hatch_end_bot = [(y, zdeck(y) - 45.0 - 400.0) for y in [INNER_Y * i / 20 for i in range(20, -1, -1)]]
draw_poly_yz(hatch_end_top + hatch_end_bot, XCL26, YBL26, S26, "粗实线", True)
xp43 = XCL26 + S26 * 4300.0 / SCALE
SH.polyline(rect_pts(xp43 - 0.32, YBL26 + 0.0, xp43 + 0.32, YBL26 + zdeck(4300.0) / SCALE),
            layer="粗实线", close=True)
draw_poly_yz([(INNER_Y, 3100), (HALF, 3100), (HALF, 2980), (INNER_Y, 2980)], XCL26, YBL26, S26, "粗实线", True)
for yy in (617.0, 1233.0, 2467.0, 3083.0):
    xp = XCL26 + S26 * yy / SCALE
    SH.polyline(gamma_pts(xp, YBL26 + 0.9, True, 1.0, web=2.2, fl=1.35, t=0.5), layer="粗实线", close=True)
    SH.polyline(gamma_pts(xp, YBL26 + 13.1, False, 1.0, web=2.5, fl=1.6, t=0.5), layer="粗实线", close=True)
# A-A 剖切符号
SH.line(XCL26 - 10.0, YBL26 + 8.0, XCL26 - 4.0, YBL26 + 8.0, "标注")
SH.arrow((XCL26 - 10.0, YBL26 + 8.0), (XCL26 - 4.0, YBL26 + 8.0), size=1.1)
SH.text(XCL26 - 10.5, YBL26 + 4.5, "A", h=2.0, layer="文字", align="right")
SH.text(XCL26 - 8.5, YBL26 + 4.5, "A", h=2.0, layer="文字", align="left")
SH.text(XCL26 - 49.0, YBL26 - 4.8, "水密横舱壁 Fr26（与 #78 相似）", h=1.75, layer="文字", align="center")
# #26 右侧标高尺寸链
SH.dim_v(YBL26, YBL26 + 700 / SCALE, 189.8, "h=700", x_from=XCL26, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
SH.dim_v(YBL26, YBL26 + 5130 / SCALE, 195.4, "D=5130", x_from=XCL26, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
SH.dim_v(YBL26 + zdeck(INNER_Y) / SCALE, YBL26 + (zdeck(INNER_Y) + 1000) / SCALE, 201.4,
         "1000", x_from=XCL26, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)

# ===========================================================================
# 剖面 4：机舱与两层甲板室 #14（中下，右半剖，xp_cl=216, yp_bl=28）
# ===========================================================================
XCL14, YBL14, S14 = 216.0, 28.0, +1
draw_common_shell(XCL14, YBL14, S14, 0.0, HALF, None, False, False, False, deck_full=True)
# 机舱单底实肋板顶缘 z=700 从 CL 闭合到外板内表面 y=4875（J07 0.00 mm）
draw_poly_yz([(0, 700), (4875, 700), (4875, 655), (0, 655)], XCL14, YBL14, S14, "粗实线", True)
# 减轻孔 2 个（跑道形 340×220）
for yy in (1200.0, 3600.0):
    xc = XCL14 + yy / SCALE
    cy = YBL14 + 350.0 / SCALE
    SH.polyline(racetrack_pts(xc, cy, 340.0 / SCALE, 220.0 / SCALE, 8), layer="粗实线", close=True)
    SH.line(xc - 3.8, cy, xc + 3.8, cy, "中心线")
    SH.line(xc, cy - 2.6, xc, cy + 2.6, "中心线")
# 中内龙骨 FB150×10 & 旁内龙骨 y=2450
draw_poly_yz([(0, 0), (45, 0), (45, 700), (0, 700)], XCL14, YBL14, S14, "粗实线", True)
draw_poly_yz([(2420, 0), (2480, 0), (2480, 700), (2420, 700)], XCL14, YBL14, S14, "粗实线", True)
# 主机基座箱形纵桁
draw_poly_yz([(2130, 0), (2770, 0), (2770, 800), (2130, 800)], XCL14, YBL14, S14, "粗实线", True)
draw_poly_yz([(2130, 720), (2770, 720), (2770, 800), (2130, 800)], XCL14, YBL14, S14, "粗实线", True)
SH.line(XCL14 + 2450 / SCALE, YBL14 + 0.0, XCL14 + 2450 / SCALE, YBL14 + 800 / SCALE, "细实线")
# 机舱支柱 Φ168×7
z_beam_bot = zdeck(2450.0) - 45.0 - 110.0
xp_p = XCL14 + 2450 / SCALE
y_p1, y_p2 = YBL14 + 800 / SCALE, YBL14 + z_beam_bot / SCALE
r_out, r_in = 168.0 / 2 / SCALE, (168.0 - 14.0) / 2 / SCALE
SH.polyline(rect_pts(xp_p - r_out, y_p1, xp_p + r_out, y_p2), layer="粗实线", close=True)
SH.polyline(rect_pts(xp_p - r_in, y_p1, xp_p + r_in, y_p2), layer="粗实线", close=True)
draw_poly_yz([(2450 - 380, 800), (2450 + 380, 800), (2450 + 380, 850), (2450 - 380, 850)],
             XCL14, YBL14, S14, "粗实线", True)
for sgn in (-1, 1):
    xb = xp_p + sgn * r_out
    SH.polyline([(xb, y_p1), (xb + sgn * 3.5, y_p1), (xb, y_p1 + 3.5)], layer="细实线", close=True)
    SH.polyline([(xb, y_p2), (xb + sgn * 3.5, y_p2), (xb, y_p2 - 3.5)], layer="细实线", close=True)
# 机舱甲板横梁 L110×70×6（全宽曲面带）
er_beam_top = [(y, zdeck(y) - 45.0) for y in [0 + HALF * i / 32 for i in range(33)]]
er_beam_bot = [(y, zdeck(y) - 45.0 - 110.0) for y in [HALF * i / 32 for i in range(32, -1, -1)]]
draw_poly_yz(er_beam_top + er_beam_bot, XCL14, YBL14, S14, "粗实线", True)
# 外舷机舱主肋骨
draw_poly_yz([(4875, 450), (4765, 450), (4765, 5090), (4875, 5080)], XCL14, YBL14, S14, "粗实线", True)
# 甲板横梁与外舷交角折边肘板（45° 闭合）
draw_poly_yz([(4550, zdeck(4550) - 155), (4872, zdeck(4872) - 155), (4872, zdeck(4872) - 415)],
             XCL14, YBL14, S14, "细实线", True)
# 两层甲板室
y1_wall = 3200.0
z1_base = zdeck(y1_wall)
z1_top = 5330.0 + 2150.0
y2_wall = 2500.0
z2_top = z1_top + 2450.0
draw_poly_yz([(y1_wall - 45, z1_base), (y1_wall, z1_base), (y1_wall, z1_top), (y1_wall - 45, z1_top)],
             XCL14, YBL14, S14, "粗实线", True)
draw_poly_yz([(0, z1_top - 45), (y1_wall, z1_top - 45), (y1_wall, z1_top), (0, z1_top)],
             XCL14, YBL14, S14, "粗实线", True)
draw_poly_yz([(y2_wall - 45, z1_top), (y2_wall, z1_top), (y2_wall, z2_top), (y2_wall - 45, z2_top)],
             XCL14, YBL14, S14, "粗实线", True)
draw_poly_yz([(0, z2_top - 40), (y2_wall, z2_top - 40), (y2_wall, z2_top), (0, z2_top)],
             XCL14, YBL14, S14, "粗实线", True)
for (yy, ztop) in [(y1_wall, z1_top), (y2_wall, z2_top)]:
    draw_poly_yz([(yy - 260, ztop - 45), (yy, ztop - 45), (yy, ztop - 45 - 150)], XCL14, YBL14, S14, "细实线", True)
SH.polyline(rect_pts(XCL14 + 0.0, YBL14 + (z1_top - 95) / SCALE,
                     XCL14 + y1_wall / SCALE, YBL14 + (z1_top - 55) / SCALE), layer="细实线", close=True)
SH.polyline(rect_pts(XCL14 + 0.0, YBL14 + (z2_top - 85) / SCALE,
                     XCL14 + y2_wall / SCALE, YBL14 + (z2_top - 50) / SCALE), layer="细实线", close=True)
for yy in (600, 1200, 1800, 2400, 3000):
    xp = XCL14 + yy / SCALE
    SH.line(xp, YBL14 + (z1_base + 30) / SCALE, xp, YBL14 + (z1_top - 45) / SCALE, "细实线")
for yy in (600, 1200, 1800, 2400):
    xp = XCL14 + yy / SCALE
    SH.line(xp, YBL14 + (z1_top + 20) / SCALE, xp, YBL14 + (z2_top - 40) / SCALE, "细实线")
SH.text(XCL14 + 54.0, YBL14 + 132.0, "一层居住舱室", h=1.9, layer="文字", align="center")
SH.text(XCL14 + 42.0, YBL14 + 177.0, "二层驾驶室", h=1.9, layer="文字", align="center")
SH.text(277.0, 209.5, "甲板室不参与总纵", h=1.85, layer="标注", align="left")
SH.text(306.0, 240.5, "#14", h=3.6, layer="文字", align="center")
SH.text(306.0, 234.4, "机舱及甲板室典型剖面", h=1.7, layer="文字", align="center")
# #14 单底 3 组 Γ + 甲板室围壁折边角钢
for yy in (617.0, 1233.0, 3083.0):
    xp = XCL14 + yy / SCALE
    SH.polyline(gamma_pts(xp, YBL14 + 0.9, True, -1.0, web=2.2, fl=1.35, t=0.5), layer="粗实线", close=True)
for (yy, ztop) in [(600, z1_top), (1800, z1_top), (1200, z2_top), (2000, z2_top)]:
    xp = XCL14 + yy / SCALE
    yt = YBL14 + (ztop - 60) / SCALE
    SH.polyline([(xp, yt), (xp + 3.2, yt), (xp, yt - 3.2)], layer="细实线", close=True)
# #14 引注（短折、0 交叉）
SH.fold_callout((216.8, 39.5), 220.0, 50.5, "中内龙骨 FB150×10", h=1.55, align="left")
SH.fold_callout((250.0, 41.6), 218.0, 63.0, "机舱实肋板 T700×10+100×10", h=1.55, align="left")
SH.fold_callout((240.0, 131.3), 221.0, 118.5, "甲板横梁 L110×70×6", h=1.55, align="left")
SH.fold_callout((266.7, 104.0), 272.0, 108.0, "机舱支柱 Φ168×7", h=1.55, align="left")
SH.fold_callout((267.5, 43.2), 276.0, 57.0, "主机基座 h=800", h=1.55, align="left")
# #14 右侧标高尺寸链
outer14 = XCL14 + HALF / SCALE
SH.dim_v(YBL14, YBL14 + 700 / SCALE, 320.4, "h=700", x_from=outer14, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
SH.dim_v(YBL14 + z1_base / SCALE, YBL14 + z1_top / SCALE, 320.4, "2150",
         x_from=XCL14 + 3200 / SCALE, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
SH.dim_v(YBL14 + z1_top / SCALE, YBL14 + z2_top / SCALE, 320.4, "2450",
         x_from=XCL14 + 2500 / SCALE, side="right", h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)
SH.dim_v(YBL14, YBL14 + z2_top / SCALE, 326.8, "甲板室顶 9930", x_from=outer14, side="right",
         h=1.45, arrow=0.95, ext_gap=0.5, ext_over=0.8)

# ===========================================================================
# 右侧 7 项放大详图（精确原院矢量真源）
# ===========================================================================
# (1) 旁桁材开孔图（1:50，精确真源）
OBJ_G = DET["side_girder_manhole"]
CX_G, CY_G, DG = 399.0, 352.0, 50.0
SH.exact_detail(OBJ_G, CX_G, CY_G, DG)
SH.text(399.0, 390.5, "旁桁材开孔图", h=3.0, layer="文字", align="center")
# 160>=150：移至详图外部洁净空白区，用尺寸箭头清晰标出（人孔上缘至内底板下表面净距）
hy_top = CY_G + 208.6 / DG
pt_top = CY_G + 396.6 / DG
SH.line(372.5, hy_top - 1.5, 372.5, pt_top + 1.5, "标注")
SH.arrow((372.5, hy_top), (372.5, hy_top - 2.2), size=0.85)
SH.arrow((372.5, pt_top), (372.5, pt_top + 2.2), size=0.85)
SH.polyline([(372.5, pt_top + 1.5), (376.0, 369.8)], layer="标注")
SH.text(366.5, 371.0, "160≥150", h=1.65, layer="标注", align="left")
SH.fold_callout((432.0, 359.95), 424.0, 371.2, "内底板 t=10", h=1.55, align="left")
SH.fold_callout((361.1, 349.0), 346.0, 336.2, "实肋板 700×10", h=1.55, align="left")
SH.fold_callout((385.0, 343.95), 368.0, 336.2, "旁桁材 700×10", h=1.55, align="left")
SH.fold_callout((436.0, 343.95), 428.0, 336.8, "船底板 t=10", h=1.55, align="left")

# (2) A-A 剖面（1:20，精确真源）
OBJ_A = DET["section_AA_wt_floor"]
CX_A, CY_A, DA = 399.0, 268.0, 20.0
SH.exact_detail(OBJ_A, CX_A, CY_A, DA)
SH.text(359.0, 294.8, "A-A (1:20)", h=2.5, layer="文字", align="left")
SH.fold_callout((399.0, 284.0), 384.0, 295.2, "水密实肋板 t=11", h=1.55, align="left")
SH.fold_callout((405.0, 288.0), 410.0, 293.0, "内底板 t=10", h=1.55, align="left")
SH.fold_callout((394.0, 248.0), 371.0, 242.6, "船底板 t=10", h=1.55, align="left")
SH.fold_callout((394.68, 251.6), 398.0, 242.6, "L110×70×7 / L125×80×7", h=1.55, align="left")

# (3)-(6) 节点 Ⅰ–Ⅳ（1:30，精确真源）
def place_node(key, cx, cy, title, ttx, tty, caption, cap_x, cap_y, want):
    obj = DET[key]
    SH.exact_detail(obj, cx, cy, 30.0)
    SH.text(ttx, tty, title, h=2.4, layer="文字", align="left")
    tgt = detail_target(obj, cx, cy, 30.0, want[0], want[1])
    SH.fold_callout(tgt, cap_x, cap_y, caption, h=1.55, align="left")


place_node("detail_I_1to30", 374.0, 197.0, "Ⅰ (1:30)", 343.0, 219.0,
           "外舷肋骨+甲板横梁 L125×80×8", 343.0, 179.8, (366.0, 191.0))
place_node("detail_II_1to30", 428.0, 192.0, "Ⅱ (1:30)", 402.0, 219.0,
           "围板 1000×12+强横梁 T225×8+140×8", 402.0, 166.2, (422.0, 184.0))
place_node("detail_III_1to30", 374.0, 112.0, "Ⅲ (1:30)", 343.0, 146.0,
           "舷侧纵桁 T275×8+140×8 撑材 Φ108×4", 343.0, 83.0, (372.0, 103.0))
place_node("detail_IV_1to30", 428.0, 108.0, "Ⅳ (1:30)", 402.0, 146.0,
           "内舷水平桁/强肋骨 流水孔 20", 401.0, 75.2, (420.0, 98.0))

# (7) 舷顶列板与甲板边板节点 1:3（精确真源 + 尺寸/引线补齐）
SS = TPL["detail_sheer_strake_1to3_real_mm"]
SO_X, SO_Y, SF = 546.0, 176.0, 0.62
SH.sheer_strake_node(SS, SO_X, SO_Y, SF)


def SP(x, y):
    return (SO_X + x * SF, SO_Y + y * SF)


SH.text(514.0, 238.0, "舷顶列板与甲板边板节点 1:3", h=2.5, layer="文字", align="center")
# 50 竖向尺寸（舷顶列板伸出甲板上缘 50 mm）
SH.dim_v(SO_Y, SO_Y + 50.0 * SF, 540.0, "50", x_from=SO_X, side="left", h=1.7, arrow=0.95,
         ext_gap=0.6, ext_over=0.85)
# 短折引线：板厚 / R2 / 甲板边板 / 45° / 2 / 封底焊
SH.fold_callout(SP(10.0, 24.0), 556.0, 187.0, "舷顶列板 t=11", h=1.7, align="left")
SH.fold_callout(SP(9.27, 49.27), 556.0, 214.5, "R2: 打磨、磨光、磨圆", h=1.7, align="left")
SH.fold_callout(SP(-25.0, -12.0), 478.0, 160.0, "甲板边板 1000×13", h=1.7, align="left")
SH.fold_callout(SP(-12.0, 0.0), 520.0, 184.8, "45°", h=1.7, align="left")
SH.fold_callout(SP(0.0, -2.2), 542.6, 186.2, "2", h=1.7, align="center")
SH.fold_callout(SP(-4.8, -6.2), 500.0, 150.0, "封底焊", h=1.7, align="left")

# ===========================================================================
# 右上主要尺度表下方：4 行舯剖面模数摘要（严格 GB2312：cm2-m / cm2-m2）+ 技术注
# ===========================================================================
SX1, SY1, SX2, SY2 = 470.0, 258.0, 578.0, 304.0
SH.rect(SX1, SY1, SX2, SY2, layer="细实线")
SH.line(SX1, 297.0, SX2, 297.0, "细实线")
SH.text((SX1 + SX2) / 2.0, 300.5, "舯剖面模数摘要（CCS 2026 §2.2）", h=2.0, layer="文字", align="center")
sum_lines = [
    f"W底={SEC['W_bottom_cm2m']:.2f} cm2-m ≥ W0={PAR['W0']:.2f} cm2-m",
    f"W甲板(V_D)={SEC['W_deck_VD_cm2m']:.2f} cm2-m ≥ W0={PAR['W0']:.2f} cm2-m",
    f"I={SEC['I_total_cm2m2']:.1f} cm2-m2 (18523.97) ≥ I0={PAR['I0']:.2f} cm2-m2",
    f"V_D={SEC['VD_m']:.3f} m；z_n={SEC['z_n_m']:.3f} m；105/105 构件通过",
]
for i, ln in enumerate(sum_lines):
    SH.text(SX1 + 2.4, 290.6 - i * 8.2, ln, h=1.72, layer="标注", align="left")

# 技术注（移至右下 y=66..79，腾出 1:3 节点上方引线区）
NOTE_X = 469.0
note_lines = [
    "注：1. 本图尺寸以 mm 计，标高以基线 BL 计。",
    "2. 船底板 t=10；舷顶列板 800×11；内底板 t=10。",
    "3. 角隅板 t=18；舱口围板 1000×12；人孔 380×500。",
    "4. 未注明通焊孔、流水孔及焊接打磨按 CB*3184-83。",
]
for i, ln in enumerate(note_lines):
    SH.text(NOTE_X, 78.2 - i * 3.35, ln, h=1.48, layer="标注", align="left")

# 文字碰撞自检
issues = SH.audit_texts("midship_r2", overlap_thr=0.15)
print("text collisions:", len(issues))
for it in issues[:12]:
    print("  ", it)

DXF = OUT / "中横剖面图-宁东湖282.dxf"
DWG = OUT / "中横剖面图-宁东湖282.dwg"
PDF = OUT / "中横剖面图-宁东湖282.pdf"
res = SH.export("midship_r2", "ISO full bleed A2 (594.00 x 420.00 毫米)", DXF, DWG, PDF)
print("exported", res)
