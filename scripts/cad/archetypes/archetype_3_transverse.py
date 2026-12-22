# -*- coding: utf-8 -*-
"""archetype_3_transverse.py — 原型 3：横骨架单层底单货舱内河货船整图级参数化脚本。

对应原院模板：《基本结构图3》+《横剖面图3》（南京海辉标准）。
涵盖该流派全部独有细节（Shapely 精确闭合裁剪 + 0.05 mm 拓扑门禁）：
- 中横剖面：#36 普通框架 / #37 强框架 / #34 水密横舱壁（单层底实肋板 + 中/旁内龙骨 L6×600/85
  + 翼舱多道水平撑材与两端 45° 肘板 + 舭部双斜 X 交叉加强肘板 + 1:3 双向 ±45° 剖面线舷顶焊缝）；
- 基本结构图：经典单桨尾柱底踵 + 平衡舵 + 螺旋桨窗 + 四叶斜桨总成 + 光滑船底实肋板带 + 首柱双线带+胸肋板
  + 圆角出入口 800×800/1400×800 + 主机基座折弯过渡 + 舷侧 L-tick。
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional

CAD_DIR = Path(__file__).resolve().parents[1]
if str(CAD_DIR) not in sys.path:
    sys.path.insert(0, str(CAD_DIR))

from cad_kernel import (
    CadCanvas, OUT, Pt, Transform,
    arc_pts, audit_topology_strict, clip_segment_to_poly, fillet_polygon,
    make_polygon, offset_strip_polygon, pick_std_scale, rect_poly,
    trim_horizontal_in_poly, trim_vertical_in_poly,
)
from template_blocks import (
    place_balanced_rudder_solepiece, place_continuity_symbol,
    place_flanged_bracket, place_plate_seam_mark, place_profile_section,
    place_propeller_4blade, place_sheer_deck_weld_1to3,
)

DEFAULT_TRANSVERSE_CFG: Dict = {
    "ship_name": "内河单底示例船 (原型3)",
    "dwg_no_mid": "TR48-110-04",
    "dwg_no_basic": "TR48-110-03",
    "class_author": "船海示例",
    "LOA_m": 51.0, "LPP_m": 48.0, "B_m": 10.80, "D_m": 5.05, "d_m": 4.10, "f_m": 0.15,
    "h_floor_mm": 600.0, "wing_w_mm": 1250.0, "coam_h_mm": 1060.0, "bilge_r_mm": 450.0,
    "t_bot": 8.0, "t_side": 8.0, "t_sheer": 8.0, "t_deck": 8.0, "t_coam": 8.0,
    "prop_dia_mm": 1650.0,
}


def build_archetype3_midship(
    cfg: Dict, out_dxf: Path, out_dwg: Optional[Path] = None,
    out_pdf: Optional[Path] = None, run_autocad: bool = True,
) -> dict:
    HALF = 0.5 * cfg["B_m"] * 1000.0     # 5400 mm
    D = cfg["D_m"] * 1000.0              # 5050 mm
    F = cfg["f_m"] * 1000.0              # 150 mm
    HF = cfg["h_floor_mm"]               # 600 mm
    INNER_Y = HALF - cfg["wing_w_mm"]    # 4150 mm
    COAM_H = cfg["coam_h_mm"]            # 1060 mm
    BR = cfg["bilge_r_mm"]               # 450 mm
    T_VIS = 42.0
    SCALE = pick_std_scale(max(HALF / 108.0, (D + COAM_H) / 130.0), (40, 50, 60, 75))

    cv = CadCanvas(594.0, 420.0)
    dims = {
        "LOA": f"{cfg['LOA_m']:.2f} m", "LPP": f"{cfg['LPP_m']:.2f} m",
        "B": f"{cfg['B_m']:.2f} m", "D": f"{cfg['D_m']:.2f} m",
        "d": f"{cfg['d_m']:.2f} m", "s": "500/600/500", "f": f"{cfg['f_m']:.2f} m",
    }
    cv.draw_nanjing_frame("frame_JH_A2", cfg["dwg_no_mid"], "横剖面图", f"1:{int(SCALE)}",
                          cfg["ship_name"], dims, class_author=cfg["class_author"])

    def zdeck(y: float) -> float:
        yy = max(0.0, min(HALF, abs(y)))
        return D + F * (1.0 - (yy / HALF) ** 2)

    outer = [(0.0, 0.0), (HALF - BR, 0.0)] + arc_pts(HALF - BR, BR, BR, -90.0, 0.0, 12)[1:] + [(HALF, D)]
    inner = [(HALF - T_VIS, D)] + list(reversed(arc_pts(HALF - BR, BR, BR - T_VIS, -90.0, 0.0, 12))) + [(0.0, T_VIS)]
    SHELL = make_polygon(outer + inner)
    DECK_W = make_polygon([(INNER_Y + (HALF - INNER_Y) * i / 12, zdeck(INNER_Y + (HALF - INNER_Y) * i / 12)) for i in range(13)] +
                          [(INNER_Y + (HALF - INNER_Y) * i / 12, zdeck(INNER_Y + (HALF - INNER_Y) * i / 12) - T_VIS) for i in range(12, -1, -1)])
    IH = make_polygon([(INNER_Y, T_VIS), (INNER_Y + T_VIS, T_VIS),
                       (INNER_Y + T_VIS, zdeck(INNER_Y + T_VIS)), (INNER_Y, zdeck(INNER_Y))])
    # 单层底中/旁内龙骨位置 (y = 0, 1660, 3320)
    keelson_ys = (0.0, 1660.0, 3320.0)
    strut_zs = (1600.0, 2900.0, 4100.0)

    def draw_section_common(tf: Transform, title: str, sub: str, adir: int, is_strong: bool, is_bhd: bool = False):
        cv.emit_polygon(tf, SHELL, layer="粗实线")
        cv.emit_polygon(tf, DECK_W, layer="粗实线")
        cv.emit_polygon(tf, IH, layer="粗实线")
        # 单层底实肋板顶面板 + 中/旁内龙骨 L6×600/85
        cv.emit_polygon(tf, rect_poly(0.0, HF - 35.0, INNER_Y, HF), layer="粗实线")
        for ky in keelson_ys:
            cv.emit_polygon(tf, rect_poly(max(0.0, ky - 22.0), T_VIS, ky + 22.0, HF - 35.0), layer="粗实线")
            place_profile_section(cv, tf, ky + 22.0, HF - 35.0, "L", 85, 65, 16, 16, angle_deg=-90.0)
        # 舱口围板 + 顶部防撞条
        z0 = zdeck(INNER_Y)
        cv.emit_polygon(tf, rect_poly(INNER_Y, z0, INNER_Y + T_VIS, z0 + COAM_H), layer="粗实线")
        cv.emit_polygon(tf, rect_poly(INNER_Y - 35.0, z0 + COAM_H, INNER_Y + 130.0, z0 + COAM_H + 38.0), layer="粗实线")
        if is_strong:
            stay = make_polygon([(INNER_Y + T_VIS, z0), (INNER_Y + 340.0, zdeck(INNER_Y + 340.0)),
                                 (INNER_Y + 110.0, z0 + COAM_H - 30.0), (INNER_Y + T_VIS, z0 + COAM_H - 30.0)])
            cv.emit_polygon(tf, stay, layer="细实线")
        if not is_bhd:
            # 翼舱 3 道水平撑材 L60×60×6 / L100×63×6 + 两端 45° 折边肘板（源自 tpl_midship3）
            for zs in strut_zs:
                cv.emit_polygon(tf, rect_poly(INNER_Y + T_VIS, zs - 45.0, HALF - T_VIS, zs + 45.0), layer="粗实线")
                bkt = 200.0 if is_strong else 150.0
                for dy in (-1, 1):
                    place_flanged_bracket(cv, tf, INNER_Y + T_VIS, zs + dy * 45.0, 1, dy, bkt, bkt, 18, 20, 18)
                    place_flanged_bracket(cv, tf, HALF - T_VIS, zs + dy * 45.0, -1, dy, bkt, bkt, 18, 20, 18)
            # 舭部双斜 X 交叉加强肘板 + 顶部甲板大肘板
            bx1, bx2 = INNER_Y + T_VIS, HALF - T_VIS
            cv.emit_polygon(tf, rect_poly(bx1, HF - 35.0, bx2, HF), layer="粗实线")
            cv.line(tf.pt(bx1, T_VIS), tf.pt(bx2, HF - 35.0), layer="细实线")
            cv.line(tf.pt(bx1, HF - 35.0), tf.pt(bx2, T_VIS), layer="细实线")
            place_flanged_bracket(cv, tf, HALF - T_VIS, zdeck(HALF) - T_VIS, -1, -1, 220, 220, 20, 22, 20)
            place_flanged_bracket(cv, tf, INNER_Y + T_VIS, zdeck(INNER_Y) - T_VIS, 1, -1, 220, 220, 20, 22, 20)
            place_plate_seam_mark(cv, tf, HALF, 1600.0, 1.0, 0.0)
            place_plate_seam_mark(cv, tf, HALF, D - 900.0, 1.0, 0.0)
            place_plate_seam_mark(cv, tf, 1100.0, 0.0, 0.0, -1.0)
            place_continuity_symbol(cv, tf, HALF - 20.0, 2250.0, "continuous", 90.0, 5.4)
            place_continuity_symbol(cv, tf, INNER_Y + 20.0, 2250.0, "continuous", 90.0, 5.4)
        else:
            # #34 水密横舱壁翼舱水平扶强材
            for zh in (750.0, 1500.0, 2250.0, 3000.0, 4000.0):
                cv.line(tf.pt(INNER_Y + T_VIS, zh), tf.pt(HALF - T_VIS, zh), layer="粗实线")
            cv.line(tf.pt(0.5 * (INNER_Y + HALF), T_VIS), tf.pt(0.5 * (INNER_Y + HALF), D - T_VIS), layer="细实线")

        # 梁拱弦线 + R150 + CL/BL + 标题
        cv.line(tf.pt(INNER_Y, z0), tf.pt(0.0, zdeck(0.0)), layer="细实线")
        cv.line(tf.pt(INNER_Y, z0), tf.pt(-150.0, z0), layer="细实线")
        cv.arc(tf.pt(0.0, z0), tf.len_p(180.0), 0.0, 180.0, layer="细实线")
        cv.line(tf.pt(0, -350), tf.pt(0, D + COAM_H + 350), layer="中心线")
        cv.line(tf.pt(-300, 0), tf.pt(HALF + 450, 0), layer="中心线")
        cx, ty = tf.pt(0.5 * HALF, D + COAM_H + 550)
        cv.text(cx, ty + 5.5, title, h=4.0, align="bc")
        cv.text(cx, ty + 0.8, sub, h=2.0, align="bc")
        cv.line((cx - 8.5, ty - 1.5), (cx + 8.5, ty - 1.5), layer="标注")
        cv.arrow(((cx - 8.5 if adir < 0 else cx + 8.5), ty - 1.5), ((cx + 8.5 if adir < 0 else cx - 8.5), ty - 1.5), 1.4)

    tf36 = Transform(210.0, 240.0, SCALE, flip_x=-1.0, flip_y=1.0)
    draw_section_common(tf36, "#36", "与 #64 相似 (普通框架)", -1, is_strong=False)
    cv.leader(tf36.pt(INNER_Y + 600, 2900), (tf36.pt(HALF + 550, 3100)[0], tf36.pt(HALF + 550, 3100)[1]), text="撑材 L100×63×6", direction=-1, h=1.85)
    cv.leader(tf36.pt(1660, HF), (tf36.pt(1660, HF + 550)[0], tf36.pt(1660, HF + 550)[1]), stacked=("L", "6×600", "85"), direction=1, h=1.85)

    tf37 = Transform(242.0, 240.0, SCALE, flip_x=1.0, flip_y=1.0)
    draw_section_common(tf37, "#37", "与 #65 相似 (强框架)", 1, is_strong=True)
    cv.dim_chain([tf37.pt(y, 0)[0] for y in (0, 1660, 3320, INNER_Y, HALF)],
                 anchor_p=tf37.pt(0, 0)[1], offset_p=-6.5, horizontal=True,
                 labels=["1660", "1660", "830", "1250"], h=1.65)
    cv.dim_chain([tf37.pt(HALF, z)[1] for z in (0, HF, 1600, 2900, 4100, D)],
                 anchor_p=tf37.pt(HALF, 0)[0], offset_p=7.5, horizontal=False,
                 labels=["600", "1000", "1300", "1200", "950"], h=1.65)

    tf34 = Transform(210.0, 54.0, SCALE, flip_x=-1.0, flip_y=1.0)
    draw_section_common(tf34, "#34", "与 #68 相似 (水密横舱壁)", -1, is_strong=False, is_bhd=True)
    cv.dim_chain([tf34.pt(HALF, z)[1] for z in (0, 750, 1500, 2250, 3000, 4000, D)],
                 anchor_p=tf34.pt(HALF, 0)[0], offset_p=-7.0, horizontal=False,
                 labels=["750", "750", "750", "750", "1000", "1050"], h=1.6)
    cv.dim_chain([tf34.pt(y, 0)[0] for y in (0, 830, 1660, 2490, 3320, INNER_Y, HALF)],
                 anchor_p=tf34.pt(0, 0)[1], offset_p=-6.5, horizontal=True,
                 labels=["830", "830", "830", "830", "830", "1250"], h=1.6)

    # 右下：升级版 B07 1:3 双向 ±45° 剖面线舷顶列板焊接详图（100% 复刻 tpl_midship3）
    place_sheer_deck_weld_1to3(cv, cx_p=368.0, cy_p=118.0, t_sheer_mm=cfg["t_sheer"], t_deck_mm=cfg["t_deck"])
    cv.text(468.0, 125.0, "注：本图中未标注的通焊孔和流水孔按 CB*3184-83 执行。", h=2.0, align="ml")

    exp = cv.export_autocad("arch3_midship", out_dxf, out_dwg, out_pdf, run_autocad=run_autocad)
    topo = audit_topology_strict(out_dxf, tol_mm=0.05)
    return {"export": exp, "topology": topo}


def build_archetype3_basic(
    cfg: Dict, out_dxf: Path, out_dwg: Optional[Path] = None,
    out_pdf: Optional[Path] = None, run_autocad: bool = True,
) -> dict:
    LPP = cfg["LPP_m"] * 1000.0
    HALF = 0.5 * cfg["B_m"] * 1000.0
    D = cfg["D_m"] * 1000.0
    HF = cfg["h_floor_mm"]
    INNER_Y = HALF - cfg["wing_w_mm"]
    COAM_H = cfg["coam_h_mm"]
    SCALE = 80.0

    cv = CadCanvas(841.0, 594.0)
    dims = {
        "LOA": f"{cfg['LOA_m']:.2f} m", "LPP": f"{cfg['LPP_m']:.2f} m",
        "B": f"{cfg['B_m']:.2f} m", "D": f"{cfg['D_m']:.2f} m",
        "d": f"{cfg['d_m']:.2f} m", "s": "500/600/500", "f": f"{cfg['f_m']:.2f} m",
    }
    cv.draw_nanjing_frame("frame_HH_A1", cfg["dwg_no_basic"], "基本结构图", f"1:{int(SCALE)}",
                          cfg["ship_name"], dims, class_author=cfg["class_author"])

    tf_s = Transform(108.0, 418.0, SCALE)
    tf_d = Transform(108.0, 296.0, SCALE)
    tf_b = Transform(108.0, 144.0, SCALE)

    x_aft, x_stem = -2400.0, LPP + 600.0
    hull_side_pts: List[Pt] = [
        (x_aft, 3300.0), (0.0, 2500.0), (4200.0, 1150.0), (8500.0, 250.0), (12000.0, 0.0),
        (LPP - 4500.0, 0.0), (LPP - 2400.0, 450.0), (LPP - 1200.0, 1500.0), (x_stem, D + 550.0),
        (LPP - 8000.0, D + 120.0), (12000.0, D), (x_aft, D + 280.0),
    ]
    HULL_SIDE = make_polygon(hull_side_pts)

    def hb_plan(x: float) -> float:
        if x < 9000.0:
            t = max(0.0, (x - x_aft) / (9000.0 - x_aft))
            return HALF * (0.68 + 0.32 * math.sin(0.5 * math.pi * t))
        if x <= LPP - 9000.0:
            return HALF
        t = max(0.0, min(1.0, (x_stem - x) / (x_stem - (LPP - 9000.0))))
        return HALF * (t ** 0.52)

    xs_pl = [x_aft + (x_stem - x_aft) * i / 70 for i in range(71)]
    HULL_PLAN = make_polygon([(x, hb_plan(x)) for x in xs_pl] + [(x, -hb_plan(x)) for x in reversed(xs_pl)])
    bhds = [2000.0, 10500.0, 12000.0, 39000.0, 40500.0, 44000.0]

    # --- 视图 1：中纵剖面图（经典单桨+圆角舵+底踵+桨窗！）---
    cv.emit_polygon(tf_s, HULL_SIDE, layer="粗实线")
    place_propeller_4blade(cv, tf_s, x_prop_mm=1600.0, z_shaft_mm=650.0, D_prop_mm=cfg["prop_dia_mm"],
                           hull_poly=HULL_SIDE, x_sternpost_mm=2450.0)
    place_balanced_rudder_solepiece(cv, tf_s, x_stock_mm=-250.0, z_bot_mm=-200.0, chord_aft_mm=1050.0, chord_fwd_mm=500.0,
                                    x_sternpost_mm=2450.0, hull_poly=HULL_SIDE, draw_aperture=True)
    # 光滑船底实肋板包络带（全船单层底）
    fl_top = []
    for x in range(-2000, int(LPP - 2000), 600):
        sp = trim_vertical_in_poly(x, HULL_SIDE)
        if sp:
            zb, zt = sp[0]
            zf = min(zb + HF, zt - 250.0)
            fl_top.append((x, zf))
            cv.line(tf_s.pt(x, zb), tf_s.pt(x, zf), layer=("粗单点" if x % 1800 == 0 else "细实线"))
    cv.polyline(tf_s.pts(fl_top), layer="粗实线", close=False)
    # 首柱双线结构带 + 胸肋板
    stem_c = [(LPP - 2400.0, 450.0), (LPP - 1200.0, 1500.0), (x_stem, D + 550.0)]
    sb = offset_strip_polygon(stem_c, 360.0, "left").intersection(HULL_SIDE)
    cv.emit_polygon(tf_s, sb, layer="粗实线")
    for zh in (1400.0, 2400.0, 3400.0, 4400.0):
        for x0, x1 in trim_horizontal_in_poly(zh, sb):
            cv.line(tf_s.pt(x0, zh), tf_s.pt(x1, zh), layer="粗实线")
    # 水密横舱壁 + 折边肘板 + 货舱围板 + 甲板室
    for xb in bhds:
        sp = trim_vertical_in_poly(xb, HULL_SIDE)[0]
        cv.emit_polygon(tf_s, rect_poly(xb - 20, sp[0], xb + 20, sp[1]).intersection(HULL_SIDE), layer="粗实线")
        place_flanged_bracket(cv, tf_s, xb + 20, sp[1] - 120, 1, -1, 280, 280, 20, 22, 0.0)
    cv.emit_polygon(tf_s, rect_poly(12000.0, D, 39000.0, D + COAM_H), layer="粗实线")
    cv.emit_polygon(tf_s, make_polygon([(1500.0, D), (10500.0, D), (10800.0, D + 2400.0), (1200.0, D + 2400.0)]), layer="粗实线")
    cv.compartment_label(*tf_s.pt(-200.0, 3800.0), "舵 机 舱", h=2.4)
    cv.compartment_label(*tf_s.pt(6200.0, 3100.0), "机 舱", h=2.6)
    cv.compartment_label(*tf_s.pt(25500.0, 3100.0), "货 舱", h=2.8)
    cv.compartment_label(*tf_s.pt(42200.0, 3000.0), "空 舱", h=2.2)
    cv.compartment_label(*tf_s.pt(46000.0, 3200.0), "艏尖舱", h=2.2)
    cv.compartment_label(*tf_s.pt(LPP - 2000.0, D + 2600.0), "中纵剖面图", h=3.8, underline=True)
    cv.line(tf_s.pt(x_aft - 1000, 0), tf_s.pt(x_stem + 1000, 0), layer="中心线")

    # --- 视图 2：主甲板图 ---
    cv.emit_polygon(tf_d, HULL_PLAN, layer="粗实线")
    hp = fillet_polygon([(12600.0, -INNER_Y), (38400.0, -INNER_Y), (38400.0, INNER_Y), (12600.0, INNER_Y)], 850.0, 8)
    DECK_SOLID = HULL_PLAN.difference(hp)
    cv.emit_polygon(tf_d, hp, layer="粗实线")
    off_r = 0.293 * 850.0
    cv.line(tf_d.pt(12600 + off_r, -INNER_Y + off_r), tf_d.pt(38400 - off_r, INNER_Y - off_r), layer="细实线")
    cv.line(tf_d.pt(12600 + off_r, INNER_Y - off_r), tf_d.pt(38400 - off_r, -INNER_Y + off_r), layer="细实线")
    for x in range(-2000, int(LPP), 600):
        ly = "粗实线" if any(abs(x - xb) < 250 for xb in bhds) else ("粗单点" if x % 1800 == 0 else "细虚线")
        for a, b in clip_segment_to_poly((x, -HALF - 200), (x, HALF + 200), DECK_SOLID):
            cv.line(tf_d.pt(*a), tf_d.pt(*b), layer=ly)
    for yg in (-INNER_Y, INNER_Y, -INNER_Y - 625.0, INNER_Y + 625.0):
        for a, b in clip_segment_to_poly((x_aft, yg), (x_stem, yg), DECK_SOLID):
            cv.line(tf_d.pt(*a), tf_d.pt(*b), layer="粗双点")
    cv.line(tf_d.pt(x_aft - 1000, 0), tf_d.pt(x_stem + 1000, 0), layer="中心线")
    cv.compartment_label(*tf_d.pt(LPP - 2000.0, HALF + 900.0), "主 甲 板", h=3.6, underline=True)

    # --- 视图 3：舱底图（单层底中/旁内龙骨 + 逐肋实肋板）---
    cv.emit_polygon(tf_b, HULL_PLAN, layer="粗实线")
    for x in range(-2000, int(LPP), 600):
        ly = "粗实线" if any(abs(x - xb) < 250 for xb in bhds) else ("粗单点" if x % 1800 == 0 else "细虚线")
        for a, b in clip_segment_to_poly((x, -HALF - 200), (x, HALF + 200), HULL_PLAN):
            cv.line(tf_b.pt(*a), tf_b.pt(*b), layer=ly)
    for yg in (0.0, 1660.0, -1660.0, 3320.0, -3320.0):
        for a, b in clip_segment_to_poly((x_aft, yg), (x_stem, yg), HULL_PLAN):
            cv.line(tf_b.pt(*a), tf_b.pt(*b), layer="粗单点")
    cv.line(tf_b.pt(x_aft - 1000, 0), tf_b.pt(x_stem + 1000, 0), layer="中心线")
    cv.compartment_label(*tf_b.pt(LPP - 2000.0, HALF + 900.0), "舱 底 图", h=3.6, underline=True)

    exp = cv.export_autocad("arch3_basic", out_dxf, out_dwg, out_pdf, run_autocad=run_autocad)
    topo = audit_topology_strict(out_dxf, tol_mm=0.05)
    return {"export": exp, "topology": topo}


if __name__ == "__main__":
    no_acad = ("--no-autocad" in sys.argv)
    demo_dir = OUT / "archetype_demos"
    demo_dir.mkdir(parents=True, exist_ok=True)
    r1 = build_archetype3_midship(DEFAULT_TRANSVERSE_CFG, demo_dir / "原型3_横骨架单底_横剖面图.dxf",
                                  None, demo_dir / "原型3_横骨架单底_横剖面图.pdf", run_autocad=not no_acad)
    r2 = build_archetype3_basic(DEFAULT_TRANSVERSE_CFG, demo_dir / "原型3_横骨架单底_基本结构图.dxf",
                                None, demo_dir / "原型3_横骨架单底_基本结构图.pdf", run_autocad=not no_acad)
    print("ARCH3 MIDSHIP:", json.dumps(r1, ensure_ascii=False, indent=2))
    print("ARCH3 BASIC:  ", json.dumps(r2, ensure_ascii=False, indent=2))
