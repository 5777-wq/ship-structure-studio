# -*- coding: utf-8 -*-
"""template_blocks.py — 全 6 份原院模板提纯的保底洁净矢量块库（0.000 mm 闭合、Shapely 防穿底）。

全部复杂标准件均直接提纯自南京海辉 / 南京泛洋 6 份原院 DXF，经 Shapely 多边形闭合、
布尔开孔与船体边界修剪，杜绝任何断线、飞线或穿底。
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union

from cad_kernel import (
    CadCanvas, Pt, Transform, WORK,
    arc_pts, boolean_plate, check_no_piercing, circle_poly,
    clip_segment_to_poly, fillet_polygon, flanged_bracket_geom,
    make_polygon, rect_poly, rot_pt, stadium_poly, trim_vertical_in_poly,
)

# =============================================================================
# 1. 提纯自 tpl_basic3.dxf 的归一化四叶斜桨闭合多边形（相对桨毂中心，半径 R=1.0）
# =============================================================================
_HUB = {
    "x_cap_tip": -0.4761, "r_cap_tip": 0.0290,
    "x_hub_aft": -0.2722, "r_hub_aft": 0.0982,
    "x_hub_fwd": 0.2722, "r_hub_fwd": 0.2019,
    "x_boss_aft": 0.3237, "x_boss_fwd": 0.5398,
    "r_neck": 0.1360, "x_sternpost": 0.6520,
}

# 上叶闭环（沿导边上行 -> 随边下行回到桨毂斜边闭合）
_UPPER_BLADE_LEAD: List[Pt] = [
    (0.1858, 0.1855), (0.1532, 0.3061), (0.1228, 0.4268), (0.0979, 0.5479),
    (0.0818, 0.6698), (0.0757, 0.7283), (0.0560, 0.8311), (0.0367, 0.9113), (0.0263, 0.9527),
]
_UPPER_BLADE_TRAIL: List[Pt] = [
    (0.0263, 0.9527), (0.0040, 0.9849), (-0.0199, 1.0000), (-0.0694, 0.9905),
    (-0.1161, 0.9473), (-0.1541, 0.8932), (-0.1770, 0.8510), (-0.1908, 0.8161),
    (-0.2032, 0.7592), (-0.2200, 0.6337), (-0.2300, 0.5137), (-0.2312, 0.3990),
    (-0.2214, 0.2896), (-0.2043, 0.2012), (-0.1834, 0.1151),
]
# 水平透视侧叶闭环
_SIDE_BLADE_TOP: List[Pt] = [
    (-0.2200, 0.2803), (-0.2187, 0.2990), (-0.2081, 0.3163), (-0.1861, 0.3325),
    (-0.1616, 0.3351), (-0.1350, 0.3284), (-0.1066, 0.3167), (-0.0335, 0.2846),
    (0.0429, 0.2508), (0.1177, 0.2171), (0.1858, 0.1855),
]
_SIDE_BLADE_BOT: List[Pt] = [
    (0.1107, -0.1711), (0.0250, -0.0720), (-0.0690, 0.0376),
    (-0.1667, 0.1658), (-0.2087, 0.2403), (-0.2200, 0.2803),
]


def _hull_bottom_z_at(hull_poly: Polygon, x: float) -> float:
    spans = trim_vertical_in_poly(x, hull_poly)
    if spans:
        return spans[0][0]
    return hull_poly.bounds[1]


def place_propeller_4blade(
    cv: CadCanvas,
    tf: Transform,
    x_prop_mm: float,
    z_shaft_mm: float,
    D_prop_mm: float,
    hull_poly: Optional[Polygon] = None,
    x_sternpost_mm: Optional[float] = None,
    min_tip_clearance_mm: float = 120.0,
    layer: str = "细双点",
    draw_centerlines: bool = True,
) -> dict:
    """提纯块 B01：四叶斜桨 + 导流帽 + 锥形桨毂 + 尾轴出口法兰（0.000 mm 闭合 + 防穿船底）。"""
    R = 0.5 * float(D_prop_mm)
    # 数学防穿底：若给定 hull_poly，检查桨叶上方船底最小净空，绝不允许叶尖刺穿船底！
    if hull_poly is not None:
        z_hull_min = min(_hull_bottom_z_at(hull_poly, x_prop_mm + dx) for dx in (-0.25 * R, 0.0, 0.20 * R))
        max_R = z_hull_min - z_shaft_mm - min_tip_clearance_mm
        if max_R > 250.0 and R > max_R:
            R = max_R

    h = _HUB

    def sp(u: float, v: float) -> Pt:
        return (x_prop_mm + u * R, z_shaft_mm + v * R)

    # 1) 导流帽闭合多边形
    cap_poly = make_polygon([
        sp(h["x_hub_aft"], h["r_hub_aft"]),
        sp(h["x_cap_tip"], h["r_cap_tip"]),
        sp(h["x_cap_tip"] - 0.025, 0.0),
        sp(h["x_cap_tip"], -h["r_cap_tip"]),
        sp(h["x_hub_aft"], -h["r_hub_aft"]),
    ])
    # 2) 锥形桨毂闭合多边形
    hub_poly = make_polygon([
        sp(h["x_hub_aft"], h["r_hub_aft"]),
        sp(h["x_hub_fwd"], h["r_hub_fwd"]),
        sp(h["x_hub_fwd"], -h["r_hub_fwd"]),
        sp(h["x_hub_aft"], -h["r_hub_aft"]),
    ])
    # 3) 尾轴出口法兰毂闭合多边形
    boss_poly = make_polygon([
        sp(h["x_boss_aft"], h["r_hub_fwd"]),
        sp(h["x_boss_fwd"], h["r_hub_fwd"]),
        sp(h["x_boss_fwd"], -h["r_hub_fwd"]),
        sp(h["x_boss_aft"], -h["r_hub_fwd"]),
    ])
    # 4) 上叶、下叶、水平透视侧叶均构造成严格闭合多边形
    up_blade = make_polygon([sp(u, v) for u, v in (_UPPER_BLADE_LEAD + _UPPER_BLADE_TRAIL[1:])])
    dn_blade = make_polygon([sp(u, -v) for u, v in (_UPPER_BLADE_LEAD + _UPPER_BLADE_TRAIL[1:])])
    side_blade = make_polygon([sp(u, v) for u, v in (_SIDE_BLADE_TOP + _SIDE_BLADE_BOT)])

    # 5) 尾轴颈闭合矩形（精准连接至 x_sternpost 或船底）
    x_post_u = (x_sternpost_mm - x_prop_mm) / R if x_sternpost_mm is not None else h["x_sternpost"]
    neck_poly = None
    if x_post_u > h["x_boss_fwd"] + 0.02:
        neck_poly = make_polygon([
            sp(h["x_boss_fwd"], h["r_neck"]),
            sp(x_post_u, h["r_neck"]),
            sp(x_post_u, -h["r_neck"]),
            sp(h["x_boss_fwd"], -h["r_neck"]),
        ])

    for poly in (cap_poly, hub_poly, boss_poly, up_blade, dn_blade, side_blade):
        cv.emit_polygon(tf, poly, layer=layer)
    if neck_poly is not None:
        cv.emit_polygon(tf, neck_poly, layer=layer)

    if draw_centerlines:
        cv.line(tf.pt(*sp(h["x_cap_tip"] - 0.30, 0.0)),
                tf.pt(*sp(max(x_post_u, h["x_boss_fwd"]) + 0.35, 0.0)), layer="中心线")
        cv.line(tf.pt(*sp(0.0, -1.16)), tf.pt(*sp(0.0, 1.16)), layer="中心线")

    pierced = False
    if hull_poly is not None:
        ok, area = check_no_piercing(unary_union([up_blade, dn_blade, hub_poly, cap_poly]), hull_poly)
        pierced = not ok
    return {"R_actual_mm": R, "pierced": pierced}


def place_balanced_rudder_solepiece(
    cv: CadCanvas,
    tf: Transform,
    x_stock_mm: float,
    z_bot_mm: float,
    chord_aft_mm: float,
    chord_fwd_mm: float,
    x_sternpost_mm: float,
    hull_poly: Polygon,
    sole_depth_mm: float = 190.0,
    sole_thick_mm: float = 75.0,
    stock_dia_mm: float = 110.0,
    draw_aperture: bool = True,
    layer: str = "细双点",
) -> dict:
    """提纯块 B02：平衡舵叶 + 法兰盘 + 舵杆筒 + 舵底销 + 全闭合双线圆弧尾柱底踵 + 可选桨窗。

    所有顶边自动由 Shapely 精确求交贴死 hull_poly 下缘，所有零件均为 0.000 mm 闭合多边形！
    """
    x_aft = x_stock_mm - chord_aft_mm
    x_fwd = x_stock_mm + chord_fwd_mm
    z_hull_aft = _hull_bottom_z_at(hull_poly, x_aft)
    z_hull_stk = _hull_bottom_z_at(hull_poly, x_stock_mm)
    z_hull_fwd = _hull_bottom_z_at(hull_poly, x_fwd)
    z_hull_post = _hull_bottom_z_at(hull_poly, x_sternpost_mm)

    z_top_aft = z_hull_aft - 180.0
    z_top_fwd = z_hull_fwd - 160.0
    r_at = min(260.0, 0.24 * chord_aft_mm)
    r_ab = min(190.0, 0.20 * chord_aft_mm)
    r_ft = min(140.0, 0.28 * chord_fwd_mm)
    r_fb = min(140.0, 0.28 * chord_fwd_mm)

    # 1) 舵叶闭合圆角多边形（与船体零穿刺）
    raw_rudder = [(x_aft, z_bot_mm), (x_fwd, z_bot_mm), (x_fwd, z_top_fwd), (x_aft, z_top_aft)]
    rudder_poly = fillet_polygon(raw_rudder, [r_ab, r_fb, r_ft, r_at], n_arc=8)
    # 若船体陡斜，直接做差集保底绝不穿船底
    rudder_poly = rudder_poly.difference(hull_poly.buffer(40.0))
    cv.emit_polygon(tf, rudder_poly, layer=layer)

    # 2) 舵杆法兰盘 + 双线舵杆闭合矩形（上端精确接死 hull_poly 下缘，下端布尔扣除舵叶保证零重叠！）
    rud_spans = trim_vertical_in_poly(x_stock_mm, rudder_poly) if isinstance(rudder_poly, Polygon) else []
    z_rud_top_at_stk = rud_spans[-1][1] if rud_spans else z_top_fwd
    palm_h = 52.0
    palm_w = 2.4 * stock_dia_mm
    rud_l_sp = trim_vertical_in_poly(x_stock_mm - 0.5 * palm_w, rudder_poly) if isinstance(rudder_poly, Polygon) else []
    z_palm_bot = max(z_rud_top_at_stk, (rud_l_sp[-1][1] if rud_l_sp else z_rud_top_at_stk))
    z_palm_top = min(z_palm_bot + palm_h, z_hull_stk - 35.0)
    if z_palm_top <= z_palm_bot + 15.0:
        z_palm_bot = z_rud_top_at_stk
        z_palm_top = min(z_rud_top_at_stk + palm_h, z_hull_stk - 25.0)
    palm_poly = rect_poly(x_stock_mm - 0.5 * palm_w, z_palm_bot, x_stock_mm + 0.5 * palm_w, z_palm_top).difference(rudder_poly)
    cv.emit_polygon(tf, palm_poly, layer=layer)
    # 若法兰盘高于舵顶中心，补一段短舵颈连接舵顶与法兰底（0 悬空！）
    if z_palm_bot > z_rud_top_at_stk + 1.0:
        hs_n = 0.5 * stock_dia_mm
        neck_r = rect_poly(x_stock_mm - hs_n, z_rud_top_at_stk - 30.0, x_stock_mm + hs_n, z_palm_bot).difference(rudder_poly)
        cv.emit_polygon(tf, neck_r, layer=layer)

    hs = 0.5 * stock_dia_mm
    z_stk_l = _hull_bottom_z_at(hull_poly, x_stock_mm - hs)
    z_stk_r = _hull_bottom_z_at(hull_poly, x_stock_mm + hs)
    stock_poly = make_polygon([
        (x_stock_mm - hs, palm_poly.bounds[3]),
        (x_stock_mm + hs, palm_poly.bounds[3]),
        (x_stock_mm + hs, z_stk_r),
        (x_stock_mm - hs, z_stk_l),
    ])
    cv.emit_polygon(tf, stock_poly, layer=layer)

    # 舵杆中心线
    cv.line(tf.pt(x_stock_mm, z_bot_mm - sole_depth_mm - 150.0),
            tf.pt(x_stock_mm, z_hull_stk + 650.0), layer="中心线")

    # 3) 舵底销 + 全闭合双线圆弧尾柱底踵（单闭合环，0 断线 0 毛刺！）
    z_pin_bot = z_bot_mm - 75.0
    z_sole_bot = z_bot_mm - sole_depth_mm
    z_sole_top = z_sole_bot + sole_thick_mm
    hp = 0.42 * stock_dia_mm
    pintle_poly = rect_poly(x_stock_mm - hp, z_pin_bot, x_stock_mm + hp, z_bot_mm)
    cv.emit_polygon(tf, pintle_poly, layer=layer)

    r_out = min(280.0, 0.35 * max(300.0, x_sternpost_mm - x_fwd))
    r_in = max(70.0, r_out - sole_thick_mm)
    x_shoe_l = x_stock_mm - 0.90 * stock_dia_mm
    x_shoe_r = x_stock_mm + 0.90 * stock_dia_mm
    z_post_in = _hull_bottom_z_at(hull_poly, x_sternpost_mm - sole_thick_mm)

    sole_ring: List[Pt] = [(x_shoe_l, z_pin_bot)]
    sole_ring.extend(arc_pts(x_shoe_l + 45.0, z_sole_bot + 45.0, 45.0, 180.0, 270.0, 6))
    sole_ring.extend(arc_pts(x_sternpost_mm - r_out, z_sole_bot + r_out, r_out, 270.0, 360.0, 8))
    sole_ring.append((x_sternpost_mm, z_hull_post))
    sole_ring.append((x_sternpost_mm - sole_thick_mm, z_post_in))
    sole_ring.extend(reversed(arc_pts(x_sternpost_mm - r_out, z_sole_bot + r_out, r_in, 270.0, 360.0, 8)))
    sole_ring.extend(reversed(arc_pts(x_shoe_r + 20.0, z_sole_top + 20.0, 20.0, 180.0, 270.0, 5)))
    sole_ring.append((x_shoe_r, z_pin_bot))
    sole_poly = make_polygon(sole_ring)
    cv.emit_polygon(tf, sole_poly, layer=layer)

    # 4) 螺旋桨尾框窗（可选，严格裁于船体下缘内）
    if draw_aperture and (x_sternpost_mm - sole_thick_mm - x_fwd) > 650.0:
        x_ap_a = x_fwd + 150.0
        x_ap_f = x_sternpost_mm - sole_thick_mm - 80.0
        z_ap_ta = _hull_bottom_z_at(hull_poly, x_ap_a) - 90.0
        z_ap_tf = _hull_bottom_z_at(hull_poly, x_ap_f) - 90.0
        if min(z_ap_ta, z_ap_tf) > z_sole_top + 500.0:
            r_ap = min(220.0, 0.24 * (x_ap_f - x_ap_a))
            ap_poly = fillet_polygon(
                [(x_ap_a, z_sole_top), (x_ap_f, z_sole_top), (x_ap_f, z_ap_tf), (x_ap_a, z_ap_ta)],
                r_ap, n_arc=7,
            )
            cv.emit_polygon(tf, ap_poly, layer=layer)

    return {"z_sole_bot": z_sole_bot, "z_sole_top": z_sole_top}


# =============================================================================
# 2. 提纯标准符号块：lianxi / lianxide da / 板缝入 / 带R20孔折边肘板
# =============================================================================
def place_continuity_symbol(
    cv: CadCanvas, tf: Transform, u_mm: float, v_mm: float,
    mode: str = "continuous", angle_deg: float = 0.0, size_paper: float = 6.2,
):
    """提纯块 B03：构件连续 (←──→ lianxi) / 间断 (──→|←── lianxide da) 符号。"""
    cx, cy = tf.pt(u_mm, v_mm)
    L = float(size_paper)
    a = 0.25 * L
    hw = 0.042 * L
    h = 0.50 * L

    def p(lx: float, ly: float) -> Pt:
        rx, ry = rot_pt(lx, ly, angle_deg)
        return (cx + rx, cy + ry)

    if mode == "continuous":
        cv.line(p(-a, 0.0), p(a, 0.0), layer="标注")
        cv.solid_tri(p(h, 0.0), p(a, hw), p(a, -hw), layer="标注")
        cv.solid_tri(p(-h, 0.0), p(-a, hw), p(-a, -hw), layer="标注")
    else:
        cv.line(p(-h, 0.0), p(-a, 0.0), layer="标注")
        cv.line(p(a, 0.0), p(h, 0.0), layer="标注")
        cv.solid_tri(p(0.0, 0.0), p(-a, hw), p(-a, -hw), layer="标注")
        cv.solid_tri(p(0.0, 0.0), p(a, hw), p(a, -hw), layer="标注")


def place_plate_seam_mark(
    cv: CadCanvas, tf: Transform, u_mm: float, v_mm: float, nx: float, ny: float,
    stem_p: float = 2.0, fork_p: float = 0.85,
):
    """提纯块 B04：外板/底板列板板缝对接符号 (<─ / 入)。"""
    bx, by = tf.pt(u_mm, v_mm)
    vnx, vny = tf.vec_p(nx, ny)
    nl = math.hypot(vnx, vny)
    if nl < 1e-9:
        return
    ux, uy = vnx / nl, vny / nl
    tx, ty = -uy, ux
    gap = 0.30
    pa = (bx + ux * (gap + fork_p * 0.72), by + uy * (gap + fork_p * 0.72))
    pe = (pa[0] + ux * stem_p, pa[1] + uy * stem_p)
    pf1 = (bx + ux * gap + tx * fork_p * 0.72, by + uy * gap + ty * fork_p * 0.72)
    pf2 = (bx + ux * gap - tx * fork_p * 0.72, by + uy * gap - ty * fork_p * 0.72)
    cv.line(pa, pe, layer="标注")
    cv.line(pf1, pa, layer="标注")
    cv.line(pf2, pa, layer="标注")


def place_flanged_bracket(
    cv: CadCanvas, tf: Transform, vx: float, vy: float, dx: float, dy: float,
    leg_x: float = 300.0, leg_y: float = 300.0, toe: float = 20.0,
    flange_vis: float = 26.0, scallop_r: float = 20.0, layer: str = "细实线",
):
    """提纯块 B05：Shapely 布尔减孔闭环折边肘板 + 内部裁剪折边线（0.000 mm 严丝合缝）。"""
    bkt_poly, fl_seg = flanged_bracket_geom(vx, vy, dx, dy, leg_x, leg_y, toe, flange_vis, scallop_r)
    cv.emit_polygon(tf, bkt_poly, layer=layer)
    if fl_seg is not None:
        cv.line(tf.pt(*fl_seg[0]), tf.pt(*fl_seg[1]), layer=layer)


def place_profile_section(
    cv: CadCanvas, tf: Transform, u_mm: float, v_mm: float, kind: str = "L",
    h_mm: float = 125.0, b_mm: float = 80.0, tw_mm: float = 20.0, tf_mm: float = 20.0,
    angle_deg: float = 0.0, mirror: bool = False, layer: str = "粗实线",
):
    """提纯块 B06：0.000 mm 闭合船用型材截面（L/T/FB/C/PIPE）。"""
    sx = -1.0 if mirror else 1.0

    def tr(pts: Sequence[Pt]) -> List[Pt]:
        out = []
        for lx, ly in pts:
            rx, ry = rot_pt(sx * lx, ly, angle_deg)
            out.append((u_mm + rx, v_mm + ry))
        return out

    k = kind.upper()
    if k == "L":
        p = make_polygon(tr([(0, 0), (tw_mm, 0), (tw_mm, h_mm - tf_mm),
                             (b_mm, h_mm - tf_mm), (b_mm, h_mm), (0, h_mm)]))
        cv.emit_polygon(tf, p, layer=layer)
    elif k == "T":
        hw, hb = 0.5 * tw_mm, 0.5 * b_mm
        p = make_polygon(tr([(-hw, 0), (hw, 0), (hw, h_mm - tf_mm), (hb, h_mm - tf_mm),
                             (hb, h_mm), (-hb, h_mm), (-hb, h_mm - tf_mm), (-hw, h_mm - tf_mm)]))
        cv.emit_polygon(tf, p, layer=layer)
    elif k == "FB":
        hw = 0.5 * tw_mm
        cv.emit_polygon(tf, make_polygon(tr([(-hw, 0), (hw, 0), (hw, h_mm), (-hw, h_mm)])), layer=layer)
    elif k == "C":
        p = make_polygon(tr([(0, 0), (b_mm, 0), (b_mm, tf_mm), (tw_mm, tf_mm),
                             (tw_mm, h_mm - tf_mm), (b_mm, h_mm - tf_mm), (b_mm, h_mm), (0, h_mm)]))
        cv.emit_polygon(tf, p, layer=layer)
    elif k == "PIPE":
        ro = 0.5 * h_mm
        ri = max(0.25 * ro, ro - tw_mm)
        cv.circle(tf.pt(u_mm, v_mm), tf.len_p(ro), layer=layer)
        cv.circle(tf.pt(u_mm, v_mm), tf.len_p(ri), layer="细实线")


# =============================================================================
# 3. 保底提纯标准详图块：1:3 舷顶焊缝 / 1:20 角隅板对接焊 / CN-3 / 原院 Ⅰ-Ⅴ & A-A
# =============================================================================
def place_sheer_deck_weld_1to3(
    cv: CadCanvas, cx_p: float, cy_p: float,
    t_sheer_mm: float = 11.0, t_deck_mm: float = 13.0,
    overlap_mm: float = 50.0, gap_mm: float = 2.0, detail_scale: float = 3.0,
):
    """提纯块 B07：1:3 舷顶列板与甲板边板焊接详图（Shapely 闭环多边形 + 双向 ±45° 剖面线 + 45° 角度弧）。"""
    tf = Transform(cx_p, cy_p, detail_scale)
    h_down = 82.0
    l_deck = 110.0
    r2 = min(2.0, 0.35 * t_sheer_mm)

    # 1) 舷顶列板闭合多边形 + +45° 剖面线
    sheer_pts = [(0.0, -h_down)] + arc_pts(r2, overlap_mm - r2, r2, 180.0, 90.0, 5) + \
                arc_pts(t_sheer_mm - r2, overlap_mm - r2, r2, 90.0, 0.0, 5) + [(t_sheer_mm, -h_down)]
    sheer_poly = make_polygon(sheer_pts)
    cv.emit_polygon(tf, sheer_poly, layer="粗实线", hatch_angle=45.0, hatch_spacing_p=1.8)
    cv.wave_break(tf.pt(-3.0, -h_down), tf.pt(t_sheer_mm + 3.0, -h_down), amp=0.45, waves=1.5)

    # 2) 甲板边板闭合多边形 + -45° 剖面线
    bev = t_deck_mm - gap_mm
    deck_poly = make_polygon([
        (-l_deck, 0.0), (-gap_mm - bev, 0.0), (-gap_mm, -bev),
        (-gap_mm, -t_deck_mm), (-l_deck, -t_deck_mm),
    ])
    cv.emit_polygon(tf, deck_poly, layer="粗实线", hatch_angle=-45.0, hatch_spacing_p=1.8)
    cv.wave_break(tf.pt(-l_deck, 3.0), tf.pt(-l_deck, -t_deck_mm - 3.0), amp=0.45, waves=1.5)

    # 3) 实心黑色焊缝 + 封底焊
    cv.solid_quad(tf.pt(-gap_mm - bev, 0.0), tf.pt(0.0, 0.0),
                  tf.pt(0.0, -t_deck_mm), tf.pt(-gap_mm, -bev), layer="粗实线")
    cv.solid_tri(tf.pt(0.0, -t_deck_mm), tf.pt(-6.0, -t_deck_mm), tf.pt(0.0, -t_deck_mm - 6.0), layer="粗实线")

    # 4) 45° 角度标注弧（严格停在延长线处，不飞出）
    p_apex = tf.pt(0.0, -t_deck_mm)
    ext_len = 24.0
    cv.line(tf.pt(-gap_mm - bev, 0.0), tf.pt(-gap_mm - bev - ext_len, ext_len), layer="标注")
    r_ang = tf.len_p(26.0)
    cv.arc(p_apex, r_ang, 90.0, 135.0, layer="标注")
    a1 = (p_apex[0], p_apex[1] + r_ang)
    a2 = (p_apex[0] - r_ang * math.cos(math.radians(45.0)), p_apex[1] + r_ang * math.sin(math.radians(45.0)))
    cv.arrow(a1, (a1[0] - 2.0, a1[1]), length=1.05, layer="标注")
    cv.arrow(a2, (a2[0] + 1.5, a2[1] + 1.5), length=1.05, layer="标注")
    cv.text(p_apex[0] - r_ang * 0.45, p_apex[1] + r_ang * 1.12, "45°", h=1.8, layer="文字", align="bc")

    # 5) 50 / 2 / R2 / 封底焊 / 板名
    cv.dim_chain([tf.pt(0, 0)[1], tf.pt(0, overlap_mm)[1]],
                 anchor_p=tf.pt(t_sheer_mm, 0)[0], offset_p=6.8, horizontal=False,
                 labels=[f"{int(round(overlap_mm))}"], h=1.85)
    # 2 mm 根部钝边尺寸（文字偏置至延长线外侧，零压线）
    pg1, pg2 = tf.pt(t_sheer_mm, -bev), tf.pt(t_sheer_mm, -t_deck_mm)
    gx = pg1[0] + 4.2
    cv.line(pg1, (gx + 1.2, pg1[1]), layer="标注")
    cv.line(pg2, (gx + 1.2, pg2[1]), layer="标注")
    cv.line((gx, pg1[1] + 2.2), (gx, pg2[1] - 2.2), layer="标注")
    cv.arrow((gx, pg1[1]), (gx, pg1[1] + 2.2), length=0.95, layer="标注")
    cv.arrow((gx, pg2[1]), (gx, pg2[1] - 2.2), length=0.95, layer="标注")
    cv.text(gx + 1.8, 0.5 * (pg1[1] + pg2[1]) - 0.1, f"{int(round(gap_mm))}", h=1.75, layer="文字", align="ml")

    cv.leader(tf.pt(0.5 * t_sheer_mm, overlap_mm),
              (tf.pt(t_sheer_mm, overlap_mm)[0] + 5.0, tf.pt(0, overlap_mm)[1] + 5.8),
              text="R2: 打磨、磨光、磨圆", direction=1, h=1.85)
    cv.leader(tf.pt(-2.5, -t_deck_mm - 2.5),
              (tf.pt(-34.0, -t_deck_mm - 20.0)[0], tf.pt(-34.0, -t_deck_mm - 20.0)[1]),
              text="封底焊", direction=-1, h=1.85)
    cv.text(*tf.pt(-0.62 * l_deck, 3.5), f"甲板边板 t={int(round(t_deck_mm))}", h=1.9, align="bc")
    cv.text(*tf.pt(t_sheer_mm + 4.0, -48.0), f"舷顶列板 t={int(round(t_sheer_mm))}", h=1.9, align="left")
    cv.text(cx_p - 6.0, tf.pt(0, overlap_mm)[1] + 12.0, "舷顶列板与甲板边板节点  1:3", h=2.35, align="center")


def place_insert_butt_weld_1to20(
    cv: CadCanvas, cx_p: float, cy_p: float,
    t_deck_mm: float = 12.0, t_insert_mm: float = 18.0, slope: float = 4.0, detail_scale: float = 2.0,
):
    """提纯块 B08：1:20 角隅加厚板 1:4 削斜对接焊详图（Shapely 闭环 + 双向 ±45° 剖面线）。"""
    tf = Transform(cx_p, cy_p, detail_scale)
    dt = max(2.0, t_insert_mm - t_deck_mm)
    lc = dt * slope
    ls = 40.0
    gap = 2.0
    bh = 0.5 * (t_deck_mm - 2.0) * math.tan(math.radians(30.0))

    p_left = make_polygon([(-ls, 0), (-0.5 * gap - bh, 0), (-0.5 * gap, -(t_deck_mm - 2)),
                           (-0.5 * gap, -t_deck_mm), (-ls, -t_deck_mm)])
    p_right = make_polygon([(0.5 * gap + bh, 0), (0.5 * gap + bh + lc, dt),
                            (0.5 * gap + bh + lc + ls, dt), (0.5 * gap + bh + lc + ls, -t_deck_mm),
                            (0.5 * gap, -t_deck_mm), (0.5 * gap, -(t_deck_mm - 2))])
    cv.emit_polygon(tf, p_left, layer="粗实线", hatch_angle=45.0, hatch_spacing_p=1.4)
    cv.emit_polygon(tf, p_right, layer="粗实线", hatch_angle=-45.0, hatch_spacing_p=1.4)
    cv.solid_quad(tf.pt(-0.5 * gap - bh, 0), tf.pt(0.5 * gap + bh, 0),
                  tf.pt(0.5 * gap, -t_deck_mm), tf.pt(-0.5 * gap, -t_deck_mm), layer="粗实线")
    cv.text(cx_p + 5.0, tf.pt(0, dt)[1] + 9.5, "角隅板焊接节点图  1:20", h=2.0, align="bc")
    cv.text(*tf.pt(-0.62 * ls, 3.0), f"甲板板 t={int(round(t_deck_mm))}", h=1.75, align="bc")
    cv.text(*tf.pt(lc + 0.62 * ls, dt + 3.0), f"角隅板 t={int(round(t_insert_mm))}", h=1.75, align="bc")
    cv.text(*tf.pt(0.0, 8.2), f"60° / 1:{int(round(slope))}", h=1.65, align="bc")


def place_cn3_detail_enlarged(
    cv: CadCanvas, cx_p: float, cy_p: float,
    h_web: float = 140.0, b_fl: float = 90.0, r_c: float = 25.0, lug_w: float = 50.0, detail_scale: float = 8.0,
):
    """提纯块 B09：CN-3 纵骨穿强肋板标准开孔补板详图（Shapely 布尔减孔闭环实肋板，0 悬空飞线！）。"""
    tf = Transform(cx_p, cy_p, detail_scale)
    # 局部实肋板母板区域 (x ∈ [-130, 210], y ∈ [0, 230])
    plate_raw = rect_poly(-130.0, 0.0, 210.0, 230.0)
    # 标准切口多边形（绕过纵骨，带 R25 顶角）
    ch = h_web + r_c
    cw = b_fl + 38.0
    slot_poly = fillet_polygon([(0.0, 0.0), (cw, 0.0), (cw, ch), (0.0, ch)], [0.0, 0.0, r_c, 0.0], n_arc=6)
    # 实肋板布尔减去切口 -> 100% 闭合带切口板域！
    for p in boolean_plate(plate_raw, [slot_poly]):
        cv.emit_polygon(tf, p, layer="细实线")
    # 底部船底板闭合条 (y ∈ [-14, 0])
    cv.emit_polygon(tf, rect_poly(-130.0, -14.0, 210.0, 0.0), layer="粗实线")
    # 纵骨闭合 L 截面
    place_profile_section(cv, tf, 0.0, 0.0, kind="L", h_mm=h_web, b_mm=b_fl, tw_mm=16.0, tf_mm=16.0, layer="粗实线")
    # 补板/防倾焊片闭合多边形（焊于纵骨背面 -lug_w..0）
    lug_poly = make_polygon([(-lug_w, 0.0), (0.0, 0.0), (0.0, ch), (-15.0, ch), (-lug_w, h_web - 10.0)])
    cv.emit_polygon(tf, lug_poly, layer="细实线")
    # 标注
    cv.text(*tf.pt(40.0, 255.0), "CN-3 纵骨穿孔节点", h=2.1, align="bc")
    cv.dim_chain([tf.pt(-lug_w, 0)[0], tf.pt(0, 0)[0]], anchor_p=tf.pt(0, ch)[1], offset_p=4.0,
                 horizontal=True, labels=[f"{int(round(lug_w))}(30)"], h=1.65)
    cv.text(*tf.pt(cw + 12.0, 0.5 * ch), f"R{int(round(r_c))}", h=1.65, align="ml")


def place_camber_mark(
    cv: CadCanvas,
    tf: Transform,
    inner_y_mm: float,
    half_b_mm: float,
    depth_d_mm: float,
    camber_mm: float,
    label_inward: bool = True,
):
    """提纯块 B11：1:1 复刻南京海辉/泛洋原院梁拱作图法（tpl_midship1/2/3）：
    1) 水平基准线位于甲板边线标高 z=D（红色中心线，完整穿过 CL 半圆弧左右两端并外伸 280 mm）；
    2) CL 处半圆弧 ARC(center=(0, D), R=camber, 0°→180°) 位于细实线层，两端 0.000 mm 落于 z=D 中心线上；
    3) 抛物线梁拱延长虚点线 z(y)=D+camber*(1-(y/half_b)^2) 从 (inner_y, z(inner_y)) 光滑切于半圆弧顶点 (0, D+camber)，
       斜率在 CL 处严格为 0，100% 处于圆弧外侧，绝不捅穿半圆弧；
    4) 45° 半径箭头引注（标注层红色）精确指在半圆弧 45°/135° 象限点，带水平横杠与 R{camber} 文字。
    """
    r = float(camber_mm)
    # 1) z = D 红色水平基准中心线（由舱口内侧穿出 CL 另一侧 r + 280 mm）
    cv.line(tf.pt(inner_y_mm, depth_d_mm), tf.pt(-(r + 280.0), depth_d_mm), layer="中心线")
    # 2) 半圆弧精确以 (0, D) 为圆心、R = camber（0°→180°），顶点严格在 (0, D + camber)
    c_p = tf.pt(0.0, depth_d_mm)
    r_p = tf.len_p(r)
    cv.arc(c_p, r_p, 0.0, 180.0, layer="细实线")
    # 3) 真实抛物线梁拱延长线（细双点红线）：在 CL 处水平相切于半圆弧顶点，0 穿弧！
    n_pts = 18
    cam_pts = []
    for k in range(n_pts + 1):
        y = inner_y_mm * (1.0 - k / n_pts)
        z = depth_d_mm + r * (1.0 - (y / half_b_mm) ** 2)
        cam_pts.append(tf.pt(y, z))
    cv.polyline(cam_pts, layer="细双点", close=False)
    # 4) 45° 半径箭头引注（镜像朝向两剖面中缝，1:1 复刻原版 R150/R200 标注样式）
    # flip_x < 0 表示左半剖面（中缝在纸面右侧 +x）；flip_x > 0 表示右半剖面（中缝在纸面左侧 -x）
    inward_dir = (1 if tf.flip_x < 0 else -1) if label_inward else (-1 if tf.flip_x < 0 else 1)
    ang = math.radians(45.0 if inward_dir > 0 else 135.0)
    tip = (c_p[0] + r_p * math.cos(ang), c_p[1] + r_p * math.sin(ang))
    diag = max(3.6, r_p * 0.95)
    elbow = (tip[0] + inward_dir * diag * 0.72, tip[1] + diag * 0.72)
    shelf_len = 6.2
    end_p = (elbow[0] + inward_dir * shelf_len, elbow[1])
    cv.polyline([tip, elbow, end_p], layer="标注", close=False)
    cv.arrow(tip, elbow, length=1.2, layer="标注")
    tx = 0.5 * (elbow[0] + end_p[0])
    cv.text(tx, elbow[1] + 0.55, f"R{int(round(r))}", h=1.9, layer="标注", align="bc")


def place_exact_template_detail(
    cv: CadCanvas, cx_p: float, cy_p: float, key: str, scale_denom: float,
    title: Optional[str] = None, scale_label: Optional[str] = None,
    details_json_path: Optional[Path] = None,
) -> dict:
    """提纯块 B10：直接落图南京海辉 tpl_midship1.dxf 已验证的 7 套高精度节点详图（Ⅰ–Ⅴ / 旁桁材 / A-A）。"""
    p = details_json_path or (WORK / "cad_template_details_exact.json")
    data = json.loads(p.read_text(encoding="utf-8"))["midship_details_real_mm"][key]
    tf = Transform(cx_p, cy_p, scale_denom)
    raw_items: List[Tuple[List[Pt], str, bool]] = []
    xs, ys = [], []
    for pl in data["polylines"]:
        pts_p = [tf.pt(pt[0], pt[1]) for pt in pl["pts"]]
        for x, y in pts_p:
            xs.append(x); ys.append(y)
        ly = pl.get("layer", "细实线")
        if ly not in ("粗实线", "细实线", "粗虚线", "细虚线", "粗单点", "粗双点", "细双点", "中心线", "标注", "文字"):
            ly = "细实线"
        raw_items.append((pts_p, ly, bool(pl.get("closed", False))))
    # 自动吸附原院详图边界波浪折断处 <= 1.0 mm 的微小未闭合缝隙（同步更新参考线确保 0.000 mm 收口）
    from shapely.geometry import LineString as _LS, Point as _Pt
    lines_all = [_LS(pts) if len(pts) >= 2 else None for pts, _, _ in raw_items]
    for _pass in range(2):
        for idx_i, (pts_p, ly, closed) in enumerate(raw_items):
            if not closed and ly == "粗实线" and len(pts_p) >= 2:
                changed = False
                for end_idx in (0, -1):
                    ep = _Pt(pts_p[end_idx])
                    best_d, best_pt = 1.0, None
                    for idx_j, ls in enumerate(lines_all):
                        if idx_j == idx_i or ls is None:
                            continue
                        d = ep.distance(ls)
                        if 0.02 < d < best_d:
                            best_d = d
                            np_proj = ls.interpolate(ls.project(ep))
                            best_pt = (float(np_proj.x), float(np_proj.y))
                    if best_pt is not None:
                        pts_p[end_idx] = best_pt
                        changed = True
                if changed:
                    lines_all[idx_i] = _LS(pts_p)
    for pts_p, ly, closed in raw_items:
        cv.polyline(pts_p, layer=ly, close=closed)
    bbox = (min(xs), min(ys), max(xs), max(ys)) if xs else (cx_p, cy_p, cx_p, cy_p)
    if title:
        ty = bbox[3] + 5.0
        tx = 0.5 * (bbox[0] + bbox[2])
        if scale_label:
            cv.text(tx, ty + 0.8, title, h=2.5, align="bc")
            cv.line((tx - 4.2, ty), (tx + 4.2, ty), layer="细实线")
            cv.text(tx, ty - 0.7, scale_label, h=2.0, align="tc")
        else:
            cv.text(tx, ty, title, h=2.4, align="bc")
    return {"bbox": bbox, "data": data, "tf": tf}
