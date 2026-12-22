# -*- coding: utf-8 -*-
"""archetype_2_longitudinal.py — 原型 2：全纵骨架多货舱双壳大型内河货船整图级参数化脚本。

对应原院模板：《基本结构图2》+《典型横剖图2》（南京泛洋船舶工程标准）。
适用船型：2 班宁高凤 586（Lpp=88.60 m, d=6.85 m）等 75–120 m 级三货舱全纵骨架式大型内河散货船。

涵盖该流派全部独有高难细节（全部经 Shapely 布尔/裁剪封闭，0.05 mm 拓扑零悬空）：
- 中横剖面：FR47 舱壁 1000×550 竖向跑道通行孔 + 强框架 Φ420 圆孔 & 独立 CN-3 纵骨穿孔补板详图
  + 弱框架 R200 四角圆弧组合肋板减轻孔 & S 焊缝代号 + 1:3 双向 45° 剖面线舷顶焊缝；
- 基本结构图：三货舱圆角开口 + 45° 斜接嵌补角隅板 + 嵌图 1:20 削斜对接焊 + 球鼻艏开孔制荡格子墙
  + 三层上建（居住/驾驶/顶蓬）及右侧独立三层上建甲板平面图（含驾驶室梯形翼桥）。
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from shapely.geometry import Polygon

CAD_DIR = Path(__file__).resolve().parents[1]
if str(CAD_DIR) not in sys.path:
    sys.path.insert(0, str(CAD_DIR))

from cad_kernel import (
    CadCanvas, OUT, Pt, Transform, WORK,
    arc_pts, audit_topology_strict, boolean_plate, circle_poly,
    clip_segment_to_poly, fillet_polygon, make_polygon, offset_strip_polygon,
    pick_std_scale, rect_poly, stadium_poly, trim_horizontal_in_poly, trim_vertical_in_poly,
)
from template_blocks import (
    place_balanced_rudder_solepiece, place_cn3_detail_enlarged,
    place_continuity_symbol, place_flanged_bracket, place_insert_butt_weld_1to20,
    place_plate_seam_mark, place_profile_section, place_propeller_4blade,
    place_sheer_deck_weld_1to3,
)

DEFAULT_CLASS2_CFG: Dict = {
    "ship_name": "宁高凤 586 (原型2示例)",
    "dwg_no_mid": "NGF586-110-04",
    "dwg_no_basic": "NGF586-110-03",
    "class_author": "船海2班",
    "LOA_m": 93.0, "LPP_m": 88.60, "B_m": 15.60, "D_m": 7.80, "d_m": 6.85, "f_m": 0.30,
    "h_db_mm": 1060.0, "wing_w_mm": 2200.0, "coam_h_mm": 900.0, "bilge_r_mm": 600.0,
    "t_keel": 14.0, "t_bot": 12.0, "t_side": 12.0, "t_sheer": 14.0,
    "t_ib": 12.0, "t_deck": 14.0, "t_edge": 16.0, "t_insert": 18.0, "t_coam": 14.0,
    "long_prof": "L140×90×10", "web_prof": "T400×10+100×10",
    "n_holds": 3, "hold_b_mm": 11200.0, "hatch_r_mm": 780.0,
    "prop_dia_mm": 2200.0,
}


def build_archetype2_midship(
    cfg: Dict, out_dxf: Path, out_dwg: Optional[Path] = None,
    out_pdf: Optional[Path] = None, run_autocad: bool = True,
) -> dict:
    HALF = 0.5 * cfg["B_m"] * 1000.0     # 7800 mm
    D = cfg["D_m"] * 1000.0              # 7800 mm
    F = cfg["f_m"] * 1000.0              # 300 mm
    HDB = cfg["h_db_mm"]                 # 1060 mm
    INNER_Y = HALF - cfg["wing_w_mm"]    # 5600 mm
    COAM_H = cfg["coam_h_mm"]            # 900 mm
    BR = cfg["bilge_r_mm"]               # 600 mm
    T_VIS = 55.0
    SCALE = pick_std_scale(max(HALF / 108.0, (D + COAM_H) / 145.0), (50, 60, 75, 80, 100))

    cv = CadCanvas(594.0, 420.0)
    dims = {
        "LOA": f"{cfg['LOA_m']:.2f} m", "LPP": f"{cfg['LPP_m']:.2f} m",
        "B": f"{cfg['B_m']:.2f} m", "D": f"{cfg['D_m']:.2f} m",
        "d": f"{cfg['d_m']:.2f} m", "s": "550/600/550", "f": f"{cfg['f_m']:.2f} m",
    }
    cv.draw_nanjing_frame("frame_JH_A2", cfg["dwg_no_mid"], "典型横剖面图", f"1:{int(SCALE)}",
                          cfg["ship_name"], dims, class_author=cfg["class_author"])

    def zdeck(y: float) -> float:
        yy = max(0.0, min(HALF, abs(y)))
        return D + F * (1.0 - (yy / HALF) ** 2)

    outer = [(0.0, 0.0), (HALF - BR, 0.0)] + arc_pts(HALF - BR, BR, BR, -90.0, 0.0, 12)[1:] + [(HALF, D)]
    inner = [(HALF - T_VIS, D)] + list(reversed(arc_pts(HALF - BR, BR, BR - T_VIS, -90.0, 0.0, 12))) + [(0.0, T_VIS)]
    SHELL = make_polygon(outer + inner)
    DECK_W = make_polygon([(INNER_Y + (HALF - INNER_Y) * i / 12, zdeck(INNER_Y + (HALF - INNER_Y) * i / 12)) for i in range(13)] +
                          [(INNER_Y + (HALF - INNER_Y) * i / 12, zdeck(INNER_Y + (HALF - INNER_Y) * i / 12) - T_VIS) for i in range(12, -1, -1)])
    IB = rect_poly(0.0, HDB - T_VIS, INNER_Y, HDB)
    IH = make_polygon([(INNER_Y, T_VIS), (INNER_Y + T_VIS, T_VIS),
                       (INNER_Y + T_VIS, zdeck(INNER_Y + T_VIS)), (INNER_Y, zdeck(INNER_Y))])
    # 双层底纵桁位置（等分 3 格，每格 ~1867 mm）
    g_ys = [0.0, INNER_Y / 3.0, 2.0 * INNER_Y / 3.0, INNER_Y]
    # 翼舱两道平台甲板标高 (BL+3310, BL+5560)
    flat_zs = (HDB + 2250.0, HDB + 4500.0)
    wing_cav = make_polygon([
        (INNER_Y + T_VIS, T_VIS), (HALF - BR, T_VIS),
        *arc_pts(HALF - BR, BR, BR - T_VIS, -90.0, 0.0, 10)[1:],
        (HALF - T_VIS, zdeck(HALF - T_VIS) - T_VIS), (INNER_Y + T_VIS, zdeck(INNER_Y + T_VIS) - T_VIS),
    ])

    def draw_wing_flats_and_longs(tf: Transform, is_strong: bool):
        # 两道水平平台甲板闭合带
        for zf in flat_zs:
            cv.emit_polygon(tf, rect_poly(INNER_Y + T_VIS, zf - 45.0, HALF - T_VIS, zf + 45.0), layer="粗实线")
            bkt_s = 360.0 if is_strong else 220.0
            for dy in (-1, 1):
                place_flanged_bracket(cv, tf, INNER_Y + T_VIS, zf + dy * 45.0, 1, dy, bkt_s, bkt_s, 20, 26, 20)
                place_flanged_bracket(cv, tf, HALF - T_VIS, zf + dy * 45.0, -1, dy, bkt_s, bkt_s, 20, 26, 20)
        # 全纵骨架式内外舷纵骨 L140×90×10（每隔 600 mm 沿外板与内舷对称设置）
        for zl in range(int(HDB + 500), int(D - 400), 650):
            if any(abs(zl - zf) < 260 for zf in flat_zs):
                continue
            place_profile_section(cv, tf, HALF - T_VIS, zl, kind="L", h_mm=140, b_mm=90, tw_mm=20, tf_mm=20, angle_deg=90.0)
            place_profile_section(cv, tf, INNER_Y + T_VIS, zl, kind="L", h_mm=140, b_mm=90, tw_mm=20, tf_mm=20, angle_deg=-90.0, mirror=True)
        # 甲板纵骨（3 道）
        for k in (1, 2, 3):
            yl = INNER_Y + (HALF - INNER_Y) * k / 4.0
            place_profile_section(cv, tf, yl, zdeck(yl) - T_VIS, kind="L", h_mm=140, b_mm=90, tw_mm=20, tf_mm=20, angle_deg=180.0)
        # 舷侧纵桁/强肋骨腹板
        if is_strong:
            cv.emit_polygon(tf, rect_poly(HALF - T_VIS - 350.0, BR, HALF - T_VIS, D - T_VIS).intersection(wing_cav), layer="细实线")
            cv.emit_polygon(tf, rect_poly(INNER_Y + T_VIS, HDB, INNER_Y + T_VIS + 350.0, zdeck(INNER_Y) - T_VIS).intersection(wing_cav), layer="细实线")
        # 顶甲板与舭部大折边肘板 + 舱口围板
        place_flanged_bracket(cv, tf, HALF - T_VIS, zdeck(HALF) - T_VIS, -1, -1, 360, 360, 20, 28, 25)
        place_flanged_bracket(cv, tf, INNER_Y + T_VIS, zdeck(INNER_Y) - T_VIS, 1, -1, 360, 360, 20, 28, 25)
        place_flanged_bracket(cv, tf, INNER_Y + T_VIS, HDB, 1, 1, 360, 360, 20, 28, 25)
        z0 = zdeck(INNER_Y)
        cv.emit_polygon(tf, rect_poly(INNER_Y, z0, INNER_Y + T_VIS, z0 + COAM_H), layer="粗实线")
        cv.emit_polygon(tf, rect_poly(INNER_Y - 50.0, z0 + COAM_H, INNER_Y + 180.0, z0 + COAM_H + 50.0), layer="粗实线")
        if is_strong:
            stay = make_polygon([(INNER_Y + T_VIS, z0), (INNER_Y + 480.0, zdeck(INNER_Y + 480.0)),
                                 (INNER_Y + 150.0, z0 + COAM_H - 30.0), (INNER_Y + T_VIS, z0 + COAM_H - 30.0)])
            cv.emit_polygon(tf, stay, layer="细实线")
        # 板缝 <─ 与连续箭头
        for zs in (2200.0, 4600.0, D - 900.0):
            place_plate_seam_mark(cv, tf, HALF, zs, 1.0, 0.0)
        for yb in (1200.0, 3800.0):
            place_plate_seam_mark(cv, tf, yb, 0.0, 0.0, -1.0)
        place_continuity_symbol(cv, tf, HALF - 25.0, 4200.0, "continuous", 90.0, 5.4)
        place_continuity_symbol(cv, tf, INNER_Y + 25.0, 4200.0, "continuous", 90.0, 5.4)

    # --- 1) 左上：FR47 横舱壁翼舱立面（含 Shapely 布尔挖孔 3 个 1000×550 竖向跑道通行孔！）---
    tf_bhd = Transform(48.0, 128.0, SCALE, flip_x=1.0, flip_y=1.0)
    bhd_w = cfg["wing_w_mm"]
    bhd_outer = make_polygon([
        (0.0, 0.0), (bhd_w, 0.0), (bhd_w, zdeck(INNER_Y)), (0.0, D),
    ])
    hole_zs = (HDB + 1150.0, HDB + 3350.0, HDB + 5450.0)
    pass_holes = [stadium_poly(0.62 * bhd_w, zh, 550.0, 1000.0, vertical=True) for zh in hole_zs]
    for p in boolean_plate(bhd_outer, pass_holes):
        cv.emit_polygon(tf_bhd, p, layer="粗实线", hole_layer="细实线")
    for zh in hole_zs:
        cv.line(tf_bhd.pt(0.62 * bhd_w - 380.0, zh), tf_bhd.pt(0.62 * bhd_w + 380.0, zh), layer="中心线")
        cv.line(tf_bhd.pt(0.62 * bhd_w, zh - 620.0), tf_bhd.pt(0.62 * bhd_w, zh + 620.0), layer="中心线")
        cv.text(*tf_bhd.pt(0.62 * bhd_w, zh + 540.0), "1000×550", h=1.6, align="bc")
    for zf in (HDB, *flat_zs):
        cv.line(tf_bhd.pt(0.0, zf), tf_bhd.pt(bhd_w, zf), layer="粗实线")
    cv.dim_chain([tf_bhd.pt(0, z)[1] for z in (0, HDB, flat_zs[0], flat_zs[1], D)],
                 anchor_p=tf_bhd.pt(0, 0)[0], offset_p=-6.5, horizontal=False,
                 labels=[f"{int(HDB)}", "2250", "2250", f"{int(D - flat_zs[1])}"], h=1.6)
    cv.text(*tf_bhd.pt(0.5 * bhd_w, D + 550.0), "FR47 (与 FR95/140 相似)", h=2.5, align="bc")

    # --- 2) 中左：货舱区强框架（左半剖 x_cl=226, y_bl=128，Φ420 圆孔 + CN-3 补板）---
    tf_s = Transform(226.0, 128.0, SCALE, flip_x=-1.0, flip_y=1.0)
    cv.emit_polygon(tf_s, SHELL, layer="粗实线")
    cv.emit_polygon(tf_s, DECK_W, layer="粗实线")
    cv.emit_polygon(tf_s, IB, layer="粗实线")
    cv.emit_polygon(tf_s, IH, layer="粗实线")
    draw_wing_flats_and_longs(tf_s, is_strong=True)
    # 实肋板 Shapely 布尔挖 3 个 Φ420 圆形减轻孔！
    fl_s = rect_poly(T_VIS, T_VIS, INNER_Y, HDB - T_VIS)
    c_holes = [circle_poly(0.5 * (g_ys[i] + g_ys[i + 1]), 0.5 * HDB, 210.0) for i in range(3)]
    for fp in boolean_plate(fl_s, c_holes):
        cv.emit_polygon(tf_s, fp, layer="细实线")
    for gy in g_ys[:3]:
        cv.emit_polygon(tf_s, rect_poly(max(0.0, gy - 0.5 * T_VIS), T_VIS, gy + 0.5 * T_VIS, HDB - T_VIS), layer="粗实线")
    for i in range(3):
        xm = 0.5 * (g_ys[i] + g_ys[i + 1])
        cv.line(tf_s.pt(xm - 280, 0.5 * HDB), tf_s.pt(xm + 280, 0.5 * HDB), layer="中心线")
        cv.line(tf_s.pt(xm, 0.5 * HDB - 280), tf_s.pt(xm, 0.5 * HDB + 280), layer="中心线")
        cv.text(*tf_s.pt(xm, 0.5 * HDB + 40), "Φ420", h=1.5, align="bc")
        for dx in (-520.0, 520.0):
            place_profile_section(cv, tf_s, xm + dx, T_VIS, "L", 140, 90, 18, 18)
            place_profile_section(cv, tf_s, xm + dx, HDB - T_VIS, "L", 140, 90, 18, 18, 180.0, True)
            cv.line(tf_s.pt(xm + dx, T_VIS + 140), tf_s.pt(xm + dx, HDB - T_VIS - 140), layer="细实线")
    cv.line(tf_s.pt(0, -400), tf_s.pt(0, D + COAM_H + 400), layer="中心线")
    cv.line(tf_s.pt(-300, 0), tf_s.pt(HALF + 500, 0), layer="中心线")
    cv.text(*tf_s.pt(0.45 * HALF, D + COAM_H + 550), "货舱区强框架", h=3.2, align="bc")
    cv.dim_chain([tf_s.pt(y, 0)[0] for y in (0, g_ys[1], g_ys[2], INNER_Y, HALF)],
                 anchor_p=tf_s.pt(0, 0)[1], offset_p=-6.5, horizontal=True,
                 labels=[f"{int(g_ys[1])}", f"{int(g_ys[1])}", f"{int(g_ys[1])}", f"{int(cfg['wing_w_mm'])}"], h=1.6)

    # --- 3) 中右：货舱区弱框架（右半剖 x_cl=242, y_bl=128，R200 圆角减轻孔 + S 焊缝代号）---
    tf_w = Transform(242.0, 128.0, SCALE, flip_x=1.0, flip_y=1.0)
    cv.emit_polygon(tf_w, SHELL, layer="粗实线")
    cv.emit_polygon(tf_w, DECK_W, layer="粗实线")
    cv.emit_polygon(tf_w, IB, layer="粗实线")
    cv.emit_polygon(tf_w, IH, layer="粗实线")
    draw_wing_flats_and_longs(tf_w, is_strong=False)
    # 组合肋板：Shapely 布尔挖 3 个 R200 四角圆弧大减轻孔 + 扁钢 -10×80 + S 焊缝代号！
    r200_holes = []
    for i in range(3):
        xa, xb = g_ys[i] + 280.0, g_ys[i + 1] - 280.0
        r200_holes.append(fillet_polygon([(xa, 200.0), (xb, 200.0), (xb, HDB - 200.0), (xa, HDB - 200.0)], 200.0, 7))
    for fp in boolean_plate(fl_s, r200_holes):
        cv.emit_polygon(tf_w, fp, layer="细实线")
    for gy in g_ys[:3]:
        cv.emit_polygon(tf_w, rect_poly(max(0.0, gy - 0.5 * T_VIS), T_VIS, gy + 0.5 * T_VIS, HDB - T_VIS), layer="粗实线")
    for i in range(3):
        xm = 0.5 * (g_ys[i] + g_ys[i + 1])
        cv.text(*tf_w.pt(xm, 0.5 * HDB), "R200", h=1.55, align="mc")
        for dx in (-520.0, 520.0):
            place_profile_section(cv, tf_w, xm + dx, T_VIS, "L", 140, 90, 18, 18)
            place_profile_section(cv, tf_w, xm + dx, HDB - T_VIS, "L", 140, 90, 18, 18, 180.0, True)
            cv.text(*tf_w.pt(xm + dx, 240.0), "S", h=1.4, align="bc")
    cv.line(tf_w.pt(0, -400), tf_w.pt(0, D + COAM_H + 400), layer="中心线")
    cv.line(tf_w.pt(-300, 0), tf_w.pt(HALF + 500, 0), layer="中心线")
    cv.text(*tf_w.pt(0.45 * HALF, D + COAM_H + 550), "货舱区弱框架", h=3.2, align="bc")
    # 弱框架底部双层尺寸链 + 右侧纵骨竖向间距链 (650×5)
    cv.dim_chain([tf_w.pt(y, 0)[0] for y in (0, g_ys[1], g_ys[2], INNER_Y, HALF)],
                 anchor_p=tf_w.pt(0, 0)[1], offset_p=-6.5, horizontal=True,
                 labels=[f"{int(g_ys[1])}", f"{int(g_ys[1])}", f"{int(g_ys[1])}", f"{int(cfg['wing_w_mm'])}"], h=1.6)
    cv.dim_chain([tf_w.pt(HALF, z)[1] for z in (0, HDB, flat_zs[0], flat_zs[1], D)],
                 anchor_p=tf_w.pt(HALF, 0)[0], offset_p=8.0, horizontal=False,
                 labels=[f"{int(HDB)}", "2250", "2250", f"{int(D - flat_zs[1])}"], h=1.65)
    # 舱口下方独立 CN-3 纵骨穿孔补板放大详图 (B09 — 布尔闭环零飞线!)
    place_cn3_detail_enlarged(cv, cx_p=234.0, cy_p=186.0, h_web=140.0, b_fl=90.0, r_c=25.0, lug_w=50.0, detail_scale=7.5)
    # 右侧升级版 1:3 双向剖面线舷顶焊缝 (B07)
    place_sheer_deck_weld_1to3(cv, cx_p=518.0, cy_p=178.0, t_sheer_mm=cfg["t_sheer"], t_deck_mm=cfg["t_edge"])

    exp = cv.export_autocad("arch2_midship", out_dxf, out_dwg, out_pdf, run_autocad=run_autocad)
    topo = audit_topology_strict(out_dxf, tol_mm=0.05)
    return {"export": exp, "topology": topo}


def build_archetype2_basic(
    cfg: Dict, out_dxf: Path, out_dwg: Optional[Path] = None,
    out_pdf: Optional[Path] = None, run_autocad: bool = True,
) -> dict:
    LPP = cfg["LPP_m"] * 1000.0          # 88600 mm
    LOA = cfg["LOA_m"] * 1000.0          # 93000 mm
    HALF = 0.5 * cfg["B_m"] * 1000.0     # 7800 mm
    D = cfg["D_m"] * 1000.0              # 7800 mm
    HDB = cfg["h_db_mm"]                 # 1060 mm
    INNER_Y = HALF - cfg["wing_w_mm"]    # 5600 mm
    COAM_H = cfg["coam_h_mm"]
    SCALE = pick_std_scale(LOA / 610.0, (100, 125, 150, 180))  # -> 1:150（右侧留空间画 3 层上建甲板平面！）

    cv = CadCanvas(841.0, 594.0)
    dims = {
        "LOA": f"{cfg['LOA_m']:.2f} m", "LPP": f"{cfg['LPP_m']:.2f} m",
        "B": f"{cfg['B_m']:.2f} m", "D": f"{cfg['D_m']:.2f} m",
        "d": f"{cfg['d_m']:.2f} m", "s": "550/600/550", "f": f"{cfg['f_m']:.2f} m",
    }
    cv.draw_nanjing_frame("frame_HH_A1", cfg["dwg_no_basic"], "基本结构图", f"1:{int(SCALE)}",
                          cfg["ship_name"], dims, class_author=cfg["class_author"])

    tf_s = Transform(64.0, 424.0, SCALE)
    tf_d = Transform(64.0, 296.0, SCALE)
    tf_b = Transform(64.0, 146.0, SCALE)

    # 参数化大型球鼻艏内河船闭合侧面轮廓 HULL_SIDE (x ∈ [-3200, 89800])
    x_aft, x_ap, x_fp, x_stem = -3200.0, 0.0, LPP, LPP + 1200.0
    hull_side_pts: List[Pt] = [
        (x_aft, 4600.0), (x_ap, 3300.0), (4500.0, 1800.0), (11000.0, 350.0), (16000.0, 0.0),
        (LPP - 7500.0, 0.0), (LPP - 3200.0, 500.0), (LPP - 500.0, 1500.0),
        # 球鼻艏光滑圆头
        (LPP + 1400.0, 2400.0), (LPP + 1800.0, 3500.0), (LPP + 1100.0, 4500.0),
        (LPP - 1200.0, 4900.0), (LPP + 1200.0, D + 600.0),
        (LPP - 11000.0, D + 200.0), (14000.0, D), (x_aft, D + 350.0),
    ]
    HULL_SIDE = make_polygon(hull_side_pts)

    # 参数化平面图对称闭合轮廓 HULL_PLAN
    def hb_plan(x: float) -> float:
        if x < 12000.0:
            t = max(0.0, (x - x_aft) / (12000.0 - x_aft))
            return HALF * (0.62 + 0.38 * math.sin(0.5 * math.pi * t))
        if x <= LPP - 13000.0:
            return HALF
        t = max(0.0, min(1.0, (x_stem - x) / (x_stem - (LPP - 13000.0))))
        return HALF * (t ** 0.58)

    xs_pl = [x_aft + (x_stem - x_aft) * i / 80 for i in range(81)]
    HULL_PLAN = make_polygon([(x, hb_plan(x)) for x in xs_pl] + [(x, -hb_plan(x)) for x in reversed(xs_pl)])

    # 3 个货舱区间（仿 tpl_basic2 三货舱！）
    bhds_x = [3000.0, 14500.0, 37000.0, 59500.0, 81000.0, 84500.0]
    holds = [(15500.0, 36000.0), (38000.0, 58500.0), (60500.0, 80000.0)]

    # --- 视图 1：中纵剖面图 ---
    cv.emit_polygon(tf_s, HULL_SIDE, layer="粗实线")
    place_propeller_4blade(cv, tf_s, x_prop_mm=2200.0, z_shaft_mm=1250.0, D_prop_mm=cfg["prop_dia_mm"],
                           hull_poly=HULL_SIDE, x_sternpost_mm=3400.0)
    place_balanced_rudder_solepiece(cv, tf_s, x_stock_mm=0.0, z_bot_mm=50.0, chord_aft_mm=1550.0, chord_fwd_mm=650.0,
                                    x_sternpost_mm=3400.0, hull_poly=HULL_SIDE, draw_aperture=True)
    # 货舱双底内底板 + 强/普通横舱壁 + 货舱围板
    cv.emit_polygon(tf_s, rect_poly(14500.0, HDB - 45.0, 81000.0, HDB), layer="粗实线")
    for xb in bhds_x:
        for z0, z1 in trim_vertical_in_poly(xb, HULL_SIDE):
            cv.emit_polygon(tf_s, rect_poly(xb - 40.0, z0, xb + 40.0, z1).intersection(HULL_SIDE), layer="粗实线")
    for ha, hf in holds:
        cv.emit_polygon(tf_s, rect_poly(ha, D, hf, D + COAM_H), layer="粗实线")
    # 球鼻艏/首尖舱满铺交错 400×600 制荡减轻孔格子墙（精确 Shapely 裁剪在首尖舱内！）
    fore_poly = HULL_SIDE.intersection(rect_poly(81000.0, 0.0, x_stem + 1000.0, 5000.0))
    for xf_c in range(82000, 88500, 1200):
        for zf_r in range(1100, 4400, 1000):
            zm = zf_r + (420.0 if ((xf_c // 1200) % 2 == 1) else 0.0)
            hp = stadium_poly(xf_c, zm, 550.0, 750.0, vertical=True)
            if fore_poly.contains(hp):
                cv.emit_polygon(tf_s, hp, layer="细实线")
                cv.line(tf_s.pt(xf_c - 350, zm), tf_s.pt(xf_c + 350, zm), layer="中心线")
                cv.line(tf_s.pt(xf_c, zm - 460), tf_s.pt(xf_c, zm + 460), layer="中心线")
    # 三层上层建筑（居住/驾驶/顶蓬）+ 前倾驾驶窗
    for (xa, xf, zb, zt, rk, lb) in [
        (1000.0, 13800.0, D, D + 2600.0, 0.0, "居住甲板"),
        (4200.0, 13800.0, D + 2600.0, D + 5200.0, 260.0, "驾驶甲板"),
        (6800.0, 13800.0, D + 5200.0, D + 7400.0, 180.0, "顶蓬甲板"),
    ]:
        cv.emit_polygon(tf_s, make_polygon([(xa, zb), (xf, zb), (xf + rk, zt), (xa - 300.0, zt)]), layer="粗实线")
        cv.compartment_label(*tf_s.pt(0.5 * (xa + xf), 0.5 * (zb + zt)), lb, h=2.0)
    cv.compartment_label(*tf_s.pt(8500.0, 3900.0), "机 舱", h=2.6)
    for idx, (ha, hf) in enumerate(holds, 1):
        cv.compartment_label(*tf_s.pt(0.5 * (ha + hf), 4200.0), f"第{idx}货舱", h=2.6)
    cv.compartment_label(*tf_s.pt(LPP - 6000.0, D + 3200.0), "中纵剖面图", h=3.8, underline=True)
    cv.line(tf_s.pt(x_aft - 1200.0, 0.0), tf_s.pt(x_stem + 1200.0, 0.0), layer="中心线")

    # --- 视图 2：主甲板图（三货舱 + 45° 嵌补角隅板 + 嵌图 1:20 削斜对接焊！）---
    cv.emit_polygon(tf_d, HULL_PLAN, layer="粗实线")
    hatch_polys = [
        fillet_polygon([(ha, -0.5 * cfg["hold_b_mm"]), (hf, -0.5 * cfg["hold_b_mm"]),
                        (hf, 0.5 * cfg["hold_b_mm"]), (ha, 0.5 * cfg["hold_b_mm"])], cfg["hatch_r_mm"], 8)
        for ha, hf in holds
    ]
    from shapely.ops import unary_union
    DECK_SOLID = HULL_PLAN.difference(unary_union(hatch_polys))
    for hp, (ha, hf) in zip(hatch_polys, holds):
        cv.emit_polygon(tf_d, hp, layer="粗实线")
        off_r = 0.293 * cfg["hatch_r_mm"]
        p1, p2 = tf_d.pt(ha + off_r, -0.5 * cfg["hold_b_mm"] + off_r), tf_d.pt(hf - off_r, 0.5 * cfg["hold_b_mm"] - off_r)
        p3, p4 = tf_d.pt(ha + off_r, 0.5 * cfg["hold_b_mm"] - off_r), tf_d.pt(hf - off_r, -0.5 * cfg["hold_b_mm"] + off_r)
        cv.line(p1, p2, layer="细实线")
        cv.line(p3, p4, layer="细实线")
        for sx, xe in ((-1.0, ha), (1.0, hf)):
            for sy in (-1.0, 1.0):
                ins = rect_poly(xe - sx * 1400.0, sy * 0.5 * cfg["hold_b_mm"], xe + sx * 900.0, sy * (0.5 * cfg["hold_b_mm"] + 1100.0)).intersection(DECK_SOLID)
                cv.emit_polygon(tf_d, ins, layer="细实线")
    # 嵌于第 2 货舱口上方空白处的 1:20 角隅板削斜焊接节点图 (B08)
    place_insert_butt_weld_1to20(cv, cx_p=tf_d.pt(48250.0, 2600.0)[0], cy_p=tf_d.pt(48250.0, 2600.0)[1],
                                 t_deck_mm=cfg["t_deck"], t_insert_mm=cfg["t_insert"], detail_scale=2.5)
    # 全部横梁与纵骨严格 Shapely 裁剪在 DECK_SOLID 内！
    for xf in range(-2000, int(LPP), 1800):
        ly = "粗实线" if any(abs(xf - xb) < 700 for xb in bhds_x) else ("粗单点" if xf % 5400 == 0 else "细虚线")
        for a, b in clip_segment_to_poly((xf, -HALF - 200), (xf, HALF + 200), DECK_SOLID):
            cv.line(tf_d.pt(*a), tf_d.pt(*b), layer=ly)
    for yg in (-INNER_Y, INNER_Y, -INNER_Y - 1100.0, INNER_Y + 1100.0):
        for a, b in clip_segment_to_poly((x_aft, yg), (x_stem, yg), DECK_SOLID):
            cv.line(tf_d.pt(*a), tf_d.pt(*b), layer="粗双点")
    cv.line(tf_d.pt(x_aft - 1200, 0), tf_d.pt(x_stem + 1200, 0), layer="中心线")
    cv.compartment_label(*tf_d.pt(LPP - 6000.0, HALF + 1400.0), "主 甲 板", h=3.6, underline=True)

    # --- 视图 3：舱底图（全纵骨架双层底，全部严格 Shapely 裁剪在 HULL_PLAN 内）---
    cv.emit_polygon(tf_b, HULL_PLAN, layer="粗实线")
    for xf in range(-2000, int(LPP), 1800):
        ly = "粗实线" if any(abs(xf - xb) < 700 for xb in bhds_x) else ("粗单点" if xf % 3600 == 0 else "细虚线")
        for a, b in clip_segment_to_poly((xf, -HALF - 200), (xf, HALF + 200), HULL_PLAN):
            cv.line(tf_b.pt(*a), tf_b.pt(*b), layer=ly)
    for yg, ly in [(0.0, "粗单点"), (1867.0, "粗单点"), (-1867.0, "粗单点"),
                   (3733.0, "粗单点"), (-3733.0, "粗单点"), (INNER_Y, "粗双点"), (-INNER_Y, "粗双点"),
                   (933.0, "细双点"), (-933.0, "细双点"), (2800.0, "细双点"), (-2800.0, "细双点"),
                   (4667.0, "细双点"), (-4667.0, "细双点")]:
        for a, b in clip_segment_to_poly((14500.0, yg), (81000.0, yg), HULL_PLAN):
            cv.line(tf_b.pt(*a), tf_b.pt(*b), layer=ly)
    cv.line(tf_b.pt(x_aft - 1200, 0), tf_b.pt(x_stem + 1200, 0), layer="中心线")
    cv.compartment_label(*tf_b.pt(LPP - 6000.0, HALF + 1400.0), "舱 底 图", h=3.6, underline=True)

    # --- 右侧边栏：独立 3 层上层建筑甲板平面图（顶蓬 / 驾驶(带梯形翼桥!) / 居住）---
    for (title, y_p0, xlen, hb_s, wing_hb) in [
        ("顶蓬甲板", 445.0, 7000.0, 3200.0, None),
        ("驾驶甲板", 315.0, 9600.0, 4200.0, 6800.0),
        ("居住甲板", 175.0, 12800.0, 5200.0, None),
    ]:
        tfs = Transform(715.0, y_p0, 160.0)
        if wing_hb:
            dp = make_polygon([(0, -hb_s), (6000, -hb_s), (xlen - 800, -wing_hb), (xlen, -wing_hb),
                               (xlen, wing_hb), (xlen - 800, wing_hb), (6000, hb_s), (0, hb_s)])
        else:
            dp = rect_poly(0, -hb_s, xlen, hb_s)
        cv.emit_polygon(tfs, dp, layer="粗实线")
        for xf in range(1000, int(xlen), 1000):
            for a, b in clip_segment_to_poly((xf, -8000), (xf, 8000), dp):
                cv.line(tfs.pt(*a), tfs.pt(*b), layer="细虚线")
        for yg in (-0.5 * hb_s, 0.5 * hb_s):
            for a, b in clip_segment_to_poly((0, yg), (xlen, yg), dp):
                cv.line(tfs.pt(*a), tfs.pt(*b), layer="粗双点")
        cv.line(tfs.pt(-800, 0), tfs.pt(xlen + 800, 0), layer="中心线")
        cv.compartment_label(*tfs.pt(0.5 * xlen, (wing_hb or hb_s) + 1200.0), title, h=2.4)

    exp = cv.export_autocad("arch2_basic", out_dxf, out_dwg, out_pdf, run_autocad=run_autocad)
    topo = audit_topology_strict(out_dxf, tol_mm=0.05)
    return {"export": exp, "topology": topo}


if __name__ == "__main__":
    no_acad = ("--no-autocad" in sys.argv)
    demo_dir = OUT / "archetype_demos"
    demo_dir.mkdir(parents=True, exist_ok=True)
    r1 = build_archetype2_midship(DEFAULT_CLASS2_CFG, demo_dir / "原型2_全纵骨架大船_典型横剖面图.dxf",
                                  None, demo_dir / "原型2_全纵骨架大船_典型横剖面图.pdf", run_autocad=not no_acad)
    r2 = build_archetype2_basic(DEFAULT_CLASS2_CFG, demo_dir / "原型2_全纵骨架大船_基本结构图.dxf",
                                None, demo_dir / "原型2_全纵骨架大船_基本结构图.pdf", run_autocad=not no_acad)
    print("ARCH2 MIDSHIP:", json.dumps(r1, ensure_ascii=False, indent=2))
    print("ARCH2 BASIC:  ", json.dumps(r2, ensure_ascii=False, indent=2))
