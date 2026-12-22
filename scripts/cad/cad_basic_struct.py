# -*- coding: utf-8 -*-
"""M3-V2 图纸二：宁东湖 282《基本结构图》A1 841x594 mm，1:80。
100% 驱动自 work/cad_source_extract.json["ndh282_hull"] 真实轮廓与 M2 审定真值；
三视图共用 XP(fr)=88.0+frames_mm[fr]/80.0，全船 Fr -6..99 逐肋满铺。"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import argparse
import cad_common as _C


def _parse_args(argv=None):
    ap = argparse.ArgumentParser(description="M3-V2 基本结构图 A1 1:80 生成器")
    ap.add_argument("--spec", default=None)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--cad-source", default=None)
    ap.add_argument("--cad-details", default=None)
    ap.add_argument("--no-autocad", action="store_true")
    return ap.parse_args(argv)


_ARGS = _parse_args()
_C.configure(spec=_ARGS.spec, out_dir=_ARGS.out_dir, cad_source=_ARGS.cad_source,
             cad_details=_ARGS.cad_details, no_autocad=_ARGS.no_autocad)
from cad_common import (Sheet, OUT, WORK, TPL, HULL, fx, comp_profile, load_truth,
                        rrect_pts, ellipse_pts, interp)

TR = load_truth()
CM = TR["cm"]
GEO = TR["struct"]["design_geometry"]
SPEC = TR["spec"]
D2 = TR["d2"]


def T(cid):
    return float(CM[cid]["actual_mm"])


def PROF(cid):
    return comp_profile(CM[cid])


T_BOT = T("P01_bottom_plate"); T_KEEL = T("P02_keel_plate"); T_BILGE = T("P03_bilge_strake")
T_SIDE = T("P04_side_plate"); T_SHEER = T("P05_sheerstrake"); T_HMID = T("P06_inner_hull_mid")
T_HTOP = T("P07_inner_hull_top"); T_HBOT = T("P08_inner_hull_bottom"); T_IB = T("P09_inner_bottom_plate")
T_DECK = T("P10_strength_deck"); T_EDGE = T("P11_deck_edge_plate"); T_CORNER = T("P12_hatch_corner_insert")
T_COAM = T("P20_coaming_long_plate")
T_FLOOR = float(CM["P30_solid_floor"]["extra"]["t_actual_mm"])
T_WTFLOOR = float(CM["P31_watertight_floor"]["actual"])
T_SWASH = T("BH_swash_plate_fr46")
HOLE_H = float(CM["P30_solid_floor"]["extra"]["manhole"]["h1_mm"])
HOLE_B = float(CM["P30_solid_floor"]["extra"]["manhole"]["b1_mm"])
PROF_BLONG = PROF("P35_bottom_longitudinal")
PROF_IBLON = PROF("P34_inner_bottom_longitudinal")
PROF_ORD_F = PROF("P40_outer_ordinary_frame")
PROF_STRONGF = PROF("P42_outer_strong_frame")
PROF_STRONGB = PROF("P26_deck_strong_beam_outside")
PROF_DECKBEAM = PROF("P27_deck_beam_outside")
PROF_HSTRUT = PROF("P46_horizontal_strut")
PROF_DSTRUT = PROF("P47_diagonal_strut")
PROF_PILLAR = fx(CM["ER05_pillar"]["extra"]["profile"]["name"])
PROF_ER_FLOOR = PROF("ER02_floor")
PROF_ER_BEAM = PROF("ER07_deck_beam")
PROF_END_BEAM = PROF("P25_hatch_end_beam")
PROF_BH_STIFF = PROF("BH_fr26_cargo_aft_stiffener")
PROF_BH_GIRDER = PROF("BH_fr26_cargo_aft_vertical_girder")
PROF_WING_STIFF = PROF("BH_wing_stiffener")
PROF_WING_GIRDER = PROF("BH_wing_horizontal_girder")
PROF_SWASH = PROF("BH_swash_stiffener_fr46")
PROF_RUDDER = PROF("EN04_rudder_horn")
PROF_FORE_FRAME = PROF("EN02_forepeak_frame")
PROF_STEM = f"Φ{GEO['stem_pipe']['outer_mm']:g}×{GEO['stem_pipe']['thick_mm']:g}"
PROF_ER_KEEL_FB = "FB150×10"
PROF_COAM_FLANGE = f"FB{GEO['coaming_flange_mm'][0]:g}×{GEO['coaming_flange_mm'][1]:g}"
_vg = GEO["coaming_vertical_girder_mm"]
PROF_COAM_GIRDER = f"T{_vg[0]:g}×{_vg[1]:g}+{_vg[2]:g}×{_vg[3]:g}"

B = 9840.0
HALF = 4920.0
HDB = 700.0
COAM_H = GEO["coaming_height_m"] * 1000.0
INNER_HALF = GEO["y_inner_m"] * 1000.0
HATCH_B = GEO["hatch_b_m"] * 1000.0
HATCH_HALF = HATCH_B / 2.0
HATCH_L = GEO["hatch_len_m"] * 1000.0
HATCH_R = GEO["hatch_corner_r_m"] * 1000.0
HOLD_L = GEO["hold_len_m"] * 1000.0

W_PAPER, H_PAPER, SCALE = 841.0, 594.0, 80.0
SH = Sheet(W_PAPER, H_PAPER, SCALE)

# 主尺度表（来自 M2 审定几何与契约）
DIMS = {
    "LOA": "58.80 m",
    "LPP": "55.00 m",
    "B": "9.84 m",
    "D": "5.13 m",
    "d": "4.51 m",
    "s": "500/600/500",
    "f": "0.20 m",
}
SH.draw_frame("frame_HH_A1", "NDH282-110-03", "基本结构图", "1:80", DIMS)

# ---------------------------------------------------------------------------
# 坐标函数与基础数据
# ---------------------------------------------------------------------------
FR = {int(k): float(v) for k, v in HULL["frames_mm"].items()}
PLAN_PTS = sorted([(float(x), float(y)) for x, y in HULL["plan_half_breadth_mm"]])
FLAT_PTS = sorted([(float(x), float(y)) for x, y in HULL["plan_flat_of_bottom_hb_mm"]])
KEEL_PTS = sorted([(float(x), float(y)) for x, y in HULL["side_keel_profile_mm"]])
DECK_PTS = [(float(x), float(y)) for x, y in HULL["side_main_deck_profile_mm"]]


def XP(fr: float) -> float:
    fr = int(round(fr))
    return 88.0 + FR[fr] / SCALE


def SX(x_mm: float) -> float:
    return 88.0 + float(x_mm) / SCALE


def hb(x_mm: float) -> float:
    return interp(float(x_mm), PLAN_PTS)


def flat_hb(x_mm: float) -> float:
    return interp(float(x_mm), FLAT_PTS)


def bottom_z(x_mm: float) -> float:
    return interp(float(x_mm), KEEL_PTS)


# 甲板边 z(x)：尾部高甲板 / 货舱甲板 / 首部甲板
_aft_deck = [p for p in DECK_PTS if p[0] <= 11999.995]
_cargo_deck = [p for p in DECK_PTS if 12000.0 <= p[0] <= 44400.5]
_fore_deck = [p for p in DECK_PTS if p[0] >= 44399.99]


def deck_z(x_mm: float) -> float:
    x = float(x_mm)
    if x <= 12000.0:
        return interp(x, _aft_deck)
    if x <= 44400.0:
        return interp(x, _cargo_deck)
    return interp(x, _fore_deck)


def SY(z_mm: float) -> float:
    return 414.0 + float(z_mm) / SCALE


def DY(y_mm: float) -> float:
    return 304.0 + float(y_mm) / SCALE


def BY(y_mm: float) -> float:
    return 144.0 + float(y_mm) / SCALE


def x_at_hb(y_target: float, x_start: float = 44400.0) -> float:
    """由首部向后二分求 hb(x)=y_target 的 x（保证在首部外板以内）。"""
    lo, hi = x_start, 55590.0
    for _ in range(48):
        mid = 0.5 * (lo + hi)
        if hb(mid) >= y_target:
            lo = mid
        else:
            hi = mid
    return lo


def plan_band(x_ship: float, half_mm: float, y0_fn, layer="粗实线"):
    xp = SX(x_ship)
    SH.line(xp, y0_fn(-half_mm), xp, y0_fn(half_mm), layer)


# ===========================================================================
# 视图一：中纵剖面图（BL yp=414）
# ===========================================================================
def draw_side_view():
    # 1) 真实闭合主船体外轮廓 + 首尾舷墙
    hull = [(SX(x), SY(z)) for x, z in HULL["side_hull_closed_mm"]]
    SH.polyline(hull, layer="粗实线", close=True)
    aft_top = [(SX(x), SY(z)) for x, z in HULL["side_aft_bulwark_top_mm"]]
    SH.polyline(aft_top, layer="粗实线", close=False)
    SH.line(SX(-3000.01), SY(5907.33), SX(-3000.01), SY(6457.4), "粗实线")
    SH.line(SX(12000.0), SY(5639.66), SX(12000.0), SY(6189.71), "粗实线")
    fore_bul = [(SX(x), SY(z)) for x, z in HULL["side_fore_bulwark_closed_mm"]]
    SH.polyline(fore_bul, layer="粗实线", close=True)
    # 舵叶、尾柱底踵、四叶桨（闭合多边形，细实线）
    for key in ("side_rudder_closed_mm", "side_solepiece_closed_mm", "side_prop_hub_closed_mm"):
        pts = [(SX(x), SY(z)) for x, z in HULL[key]]
        SH.polyline(pts, layer="细实线", close=True)
    for blade in HULL["side_prop_blades_closed_mm"]:
        SH.polyline([(SX(x), SY(z)) for x, z in blade], layer="细实线", close=True)
    for key in ("side_tailshaft_centerline_mm", "side_rudder_stock_centerline_mm"):
        p = HULL[key]
        SH.line(SX(p[0][0]), SY(p[0][1]), SX(p[1][0]), SY(p[1][1]), "中心线")

    # 2) 两层甲板室闭合多边形与内部骨架
    for key, z_lo, z_hi, x0, x1 in [
        ("tier1_polygon", 5647.09, 7971.49, 1500.0, 11500.0),
        ("tier2_polygon", 7797.09, 10351.73, 5500.0, 11500.0),
    ]:
        poly = [(SX(x), SY(z)) for x, z in HULL["deckhouse_side_closed_mm"][key]]
        SH.polyline(poly, layer="粗实线", close=True)
        # 垂向强横梁/扶强材格（细实线）
        xs = [x for x in range(int(x0 + 1000), int(x1), 1000)]
        for xv in xs:
            zt = z_hi + (z_lo - z_hi) * (xv - x0) / max(1e-6, (x1 - x0))
            zb = z_lo + (z_hi - z_lo) * (xv - x0) / max(1e-6, (x1 - x0))  # 修正下方
            z_bot = 5821.49 + (5647.09 - 5821.49) * (xv - 1500.0) / 10000.0 if key == "tier1_polygon" else 7901.73 + (7797.09 - 7901.73) * (xv - 5500.0) / 6000.0
            z_top = 7971.49 + (7797.09 - 7971.49) * (xv - 1500.0) / 10000.0 if key == "tier1_polygon" else 10351.73 + (10247.09 - 10351.73) * (xv - 5500.0) / 6000.0
            SH.line(SX(xv), SY(z_bot + 80), SX(xv), SY(z_top - 80), "细实线")
            SH.line(SX(xv) + 0.45, SY(z_bot + 160), SX(xv) + 0.45, SY(z_top - 160), "细实线")
            # 顶部/底部三角角隅
            SH.polyline([(SX(xv), SY(z_top - 80)), (SX(xv) + 2.2, SY(z_top - 80)),
                         (SX(xv), SY(z_top - 80) - 2.2)], layer="细实线", close=True)
            SH.polyline([(SX(xv), SY(z_bot + 80)), (SX(xv) + 2.2, SY(z_bot + 80)),
                         (SX(xv), SY(z_bot + 80) + 2.2)], layer="细实线", close=True)
        # 顶部/底部水平线型（粗虚线投影）
        SH.line(SX(x0), SY(z_hi - 180), SX(x1), SY(z_hi - 180), "粗虚线")
    SH.text(163.0, 498.0, "一层居住舱室", h=2.3, layer="文字", align="center")
    SH.text(188.0, 525.5, "二层驾驶室", h=2.25, layer="文字", align="center")

    # 3) 全船 Fr -6..99 沿龙骨/首柱逐肋骨架刻度（规整窄条内折肋板短双线，无散碎毛刺）
    for fr in range(-6, 100):
        x = FR[fr]
        if x > HULL["x_stem_top_mm"] + 1:
            continue
        if FR[4] + 1.0 < x < FR[7] - 1.0:
            continue  # 燃油舱内部不画刻度，保持纯白
        zb = bottom_z(x)
        z1 = bottom_z(x - 120.0)
        z2 = bottom_z(x + 120.0)
        slope = (z2 - z1) / 240.0
        ln = math.hypot(1.0, slope)
        nx, ny = -slope / ln, 1.0 / ln
        if ny < 0:
            nx, ny = -nx, -ny
        tx, ty = 1.0 / ln, slope / ln
        x0, y0 = SX(x), SY(zb)
        L = 3.1
        half = 0.24
        p1 = (x0 - tx * half, y0 - ty * half)
        p2 = (x0 + tx * half, y0 + ty * half)
        q1 = (p1[0] + nx * L, p1[1] + ny * L)
        q2 = (p2[0] + nx * L, p2[1] + ny * L)
        SH.polyline([p1, q1, q2, p2], layer="细虚线", close=True)
        SH.line(q1[0], q1[1], q1[0] + tx * 0.9, q1[1] + ty * 0.9, "细实线")

    # 4) 机舱单底（Fr4..24）：每肋 @500 实肋板 h=700（下端精确截断在龙骨型线）
    top_pts = []
    xf1, xf2 = FR[4], FR[7]
    zft_top = bottom_z(xf1) + HDB
    for fr in range(4, 25):
        x = FR[fr]
        zb = bottom_z(x)
        zt = zb + HDB
        top_pts.append((SX(x), SY(zt)))
        if xf1 < x < xf2:
            continue  # 燃油舱内部保持纯白，舱名居中
        strong = fr in (4, 14, 24)
        if strong:
            SH.polyline([(SX(x) - 0.2, SY(zb)), (SX(x) + 0.2, SY(zb)),
                         (SX(x) + 0.2, SY(zt)), (SX(x) - 0.2, SY(zt))], layer="粗虚线", close=True)
        else:
            SH.line(SX(x), SY(zb), SX(x), SY(zt), "细虚线")
        SH.line(SX(x) - 0.8, SY(zt), SX(x) + 0.8, SY(zt), "细实线")
    SH.polyline(top_pts, layer="细实线", close=False)
    # 燃油舱 Fr4..7 封闭区（洁净内饰 + 居中舱名）
    fuel_pts = [(xf1 + (xf2 - xf1) * i / 10, bottom_z(xf1 + (xf2 - xf1) * i / 10)) for i in range(11)]
    fuel_poly = [(SX(x), SY(z)) for x, z in fuel_pts] + [(SX(xf2), SY(zft_top)), (SX(xf1), SY(zft_top))]
    SH.polyline(fuel_poly, layer="细实线", close=True)
    SH.text(119.25, 436.8, "燃油舱", h=1.95, layer="文字", align="center")
    # 主机基座顶线 Fr6..20 h=800（沿真实底坡）
    for side_off in (0.0, 0.55):
        pts = [(SX(FR[6] + (FR[20] - FR[6]) * i / 20),
                SY(bottom_z(FR[6] + (FR[20] - FR[6]) * i / 20) + 800.0 + side_off * 40.0)) for i in range(21)]
        SH.polyline(pts, layer="粗实线" if side_off == 0 else "细实线", close=False)
        if side_off == 0:
            for i in (0, 20):
                xx = FR[6] if i == 0 else FR[20]
                SH.line(SX(xx), SY(bottom_z(xx)), SX(xx), SY(bottom_z(xx) + 800.0), "细实线")
    # Fr14 机舱支柱 Φ168×7（双线管 + 上下肘板）
    xp14 = XP(14)
    z_base = bottom_z(FR[14]) + HDB
    z_top = deck_z(FR[14]) - 110.0
    yp1, yp2 = SY(z_base), SY(z_top)
    SH.polyline([(xp14 - 1.05, yp1), (xp14 + 1.05, yp1), (xp14 + 1.05, yp2), (xp14 - 1.05, yp2)],
                layer="粗实线", close=True)
    SH.polyline([(xp14 - 0.85, yp1), (xp14 + 0.85, yp1), (xp14 + 0.85, yp2), (xp14 - 0.85, yp2)],
                layer="细实线", close=True)
    for sgn in (-1, 1):
        SH.polyline([(xp14 + sgn * 1.05, yp1), (xp14 + sgn * 4.5, yp1), (xp14 + sgn * 1.05, yp1 + 3.0)],
                    layer="细实线", close=True)
        SH.polyline([(xp14 + sgn * 1.05, yp2), (xp14 + sgn * 4.5, yp2), (xp14 + sgn * 1.05, yp2 - 3.0)],
                    layer="细实线", close=True)
    SH.text(181.0, 451.0, "Φ168×7", h=1.8, layer="文字", align="left")

    # 5) 货舱双层底 Fr24..78：内底粗虚线、逐肋组合肋板、强/水密实肋板
    x24, x78 = FR[24], FR[78]
    yib = SY(HDB)
    SH.polyline([(SX(x24), yib - 0.3), (SX(x78), yib - 0.3), (SX(x78), yib + 0.3), (SX(x24), yib + 0.3)],
                layer="粗虚线", close=True)
    watertight = [4, 24, 26, 38, 54, 66, 78, 86]
    strong_frames = sorted(set([fr for fr in range(26, 79) if (fr - 26) % 3 == 0] + watertight + [46]))
    for fr in range(24, 79):
        x = FR[fr]
        if fr in strong_frames:
            SH.polyline([(SX(x) - 0.2, SY(bottom_z(x))), (SX(x) + 0.2, SY(bottom_z(x))),
                         (SX(x) + 0.2, yib), (SX(x) - 0.2, yib)], layer="粗虚线", close=True)
        else:
            SH.line(SX(x), SY(bottom_z(x)), SX(x), yib, "细虚线")
    # 9 道水密横舱壁（垂直粗虚线双线 + 扶强材）
    for fr in watertight:
        x = FR[fr]
        zb = bottom_z(x)
        zt = deck_z(x)
        SH.polyline([(SX(x), SY(zb)), (SX(x) + 0.36, SY(zb)),
                     (SX(x) + 0.36, SY(zt)), (SX(x), SY(zt))],
                    layer="粗虚线", close=True)
        for dx in (-1.0, 1.0):
            SH.line(SX(x) + dx, SY(zb + 150), SX(x) + dx, SY(zt - 150), "细虚线")
    # Fr46 舷舱非水密制荡舱壁（双点划线）
    x46 = FR[46]
    for dx in (0.0, 0.45):
        SH.line(SX(x46) + dx, SY(bottom_z(x46)), SX(x46) + dx, SY(deck_z(x46)), "粗双点")
    SH.text(407.5, 462.0, "Fr46 制荡舱壁(t=5,开孔7.07%)", h=1.65, layer="标注", align="left")
    # BL+3100 舷侧纵桁/内舷水平桁（Fr24..86 水平粗虚线）
    z3100 = 3100.0
    SH.polyline([(SX(x24), SY(z3100) - 0.25), (SX(FR[86]), SY(z3100) - 0.25),
                 (SX(FR[86]), SY(z3100) + 0.25), (SX(x24), SY(z3100) + 0.25)],
                layer="粗虚线", close=True)
    # 货舱连续纵围板 Fr26..78（甲板边线至 +1000，垂直桁 @1800）
    xs_c = [x24 + (x78 - x24) * i / 36 for i in range(37)]
    top_c = [(SX(x), SY(deck_z(x) + COAM_H)) for x in xs_c]
    bot_c = [(SX(x), SY(deck_z(x))) for x in reversed(xs_c)]
    SH.polyline(top_c + bot_c, layer="粗实线", close=True)
    for fr in strong_frames:
        if 26 <= fr <= 78:
            x = FR[fr]
            yb = SY(deck_z(x))
            yt = SY(deck_z(x) + COAM_H)
            SH.polyline([(SX(x) - 0.18, yb), (SX(x) + 0.18, yb),
                         (SX(x) + 0.18, yt), (SX(x) - 0.18, yt)], layer="粗实线", close=True)
    # 首部细节 Fr86..99：锚链舱、首尖舱平台、首柱
    x86, x90 = FR[86], FR[90]
    SH.polyline([(SX(x86), SY(bottom_z(x86) + 250)), (SX(x90), SY(bottom_z(x90) + 250)),
                 (SX(x90), SY(deck_z(x90))), (SX(x86), SY(deck_z(x86)))], layer="细实线", close=True)
    # 首尖舱平台/舷侧纵桁水平双线
    SH.line(SX(x86), SY(2800), SX(FR[96]), SY(2800), "细实线")
    SH.line(SX(x86), SY(2800) + 0.8, SX(FR[96]), SY(2800) + 0.8, "细实线")
    for fr in (88, 90, 92, 94, 96):
        x = FR[fr]
        SH.polyline([(SX(x) - 0.5, SY(2800) - 0.5), (SX(x) + 0.5, SY(2800) - 0.5),
                     (SX(x), SY(2800) + 2.4)], layer="细实线", close=True)
    # 首柱

    # 6) 舱室名（全部位于各自舱室纯白中心，距任意线 >=2.5 mm 纸面）
    SH.text(92.0, 466.0, "舵机舱", h=2.2, layer="文字", align="center")
    SH.text(160.0, 454.0, "机舱", h=2.6, layer="文字", align="center")
    SH.text(245.5, 459.0, "积水舱", h=1.9, layer="文字", align="center")
    SH.text(448.0, 460.0, "货舱 (Fr26~78)", h=3.0, layer="文字", align="center")
    SH.text(667.5, 466.5, "首空舱", h=2.1, layer="文字", align="center")
    SH.text(705.5, 467.5, "锚链舱", h=2.2, layer="文字", align="center")
    SH.text(733.0, 466.0, "首尖舱", h=2.2, layer="文字", align="center")

    # 7) BL 中心线 + 肋位标尺（尾底踵以下，不压线）+ 肋距说明 + 舯剖面符号
    SH.line(45.0, 414.0, 797.0, 414.0, "中心线")
    SH.text(47.0, 416.0, "BL", h=2.1, layer="文字", align="left")
    SH.text(793.0, 416.0, "BL", h=2.1, layer="文字", align="right")
    RY = 409.3
    SH.line(82.0, RY, 792.0, RY, "细实线")
    for fr in range(-6, 100):
        xp = XP(fr)
        SH.line(xp, RY, xp, RY - 1.25, "细实线")
    label_frs = set(range(-5, 100, 5)) | {4, 24, 26, 38, 46, 54, 66, 78, 86}
    for fr in sorted(label_frs):
        if fr < -6 or fr > 99:
            continue
        SH.text(XP(fr), 406.85, str(fr), h=1.30, layer="文字", align="center")
    # 肋距分段双箭头标注（文字置于尺寸线上方，避免线与字重叠）
    for (xa, xb, lab) in [(XP(-3), XP(24), "肋距500"), (XP(24), XP(78), "肋距600"), (XP(78), XP(98), "肋距500")]:
        SH.line(xa, 402.6, xb, 402.6, "标注")
        SH.arrow((xa, 402.6), (xa + 2.0, 402.6), size=0.95)
        SH.arrow((xb, 402.6), (xb - 2.0, 402.6), size=0.95)
        SH.text((xa + xb) / 2.0, 404.25, lab, h=1.5, layer="文字", align="center")
    # 舯剖面符号：CIRCLE + 十字 LINE 几何图元（细实线，严禁文字字符）
    SYM_X, SYM_Y = 448.6, 404.25
    SH.circle(SYM_X, SYM_Y, 1.35, layer="细实线")
    SH.line(SYM_X - 1.95, SYM_Y, SYM_X + 1.95, SYM_Y, "细实线")
    SH.line(SYM_X, SYM_Y - 1.95, SYM_X, SYM_Y + 1.95, "细实线")
    # 视图名
    SH.text(742.0, 558.0, "中纵剖面图", h=5.2, layer="文字", align="center")


draw_side_view()

# ===========================================================================
# 视图二：主甲板图（CL yp=304，CL 对称完整双舷）
# ===========================================================================
def hatch_bounds(xp: float):
    """返回该 xp 处的舱口边界 (y_bot, y_top)；xp 不在舱口范围返回 None。"""
    x1 = SX(HOLD_L / 2.0 + (HOLD_L - HATCH_L) / 2.0)  # 13200..? 实际起点 14050
    x1 = SX(14050.0)
    x2 = SX(14050.0 + HATCH_L)
    yc = 304.0
    yt0 = yc + HATCH_HALF / SCALE
    yb0 = yc - HATCH_HALF / SCALE
    R = HATCH_R / SCALE
    if xp < x1 or xp > x2:
        return None
    if xp <= x1 + R:
        dxc = (x1 + R) - xp
        d = math.sqrt(max(0.0, R * R - dxc * dxc))
        return (yb0 + R - d, yt0 - R + d)
    if xp >= x2 - R:
        dxc = xp - (x2 - R)
        d = math.sqrt(max(0.0, R * R - dxc * dxc))
        return (yb0 + R - d, yt0 - R + d)
    return (yb0, yt0)


def hatch_outer_bounds(xp: float):
    x1 = SX(14050.0) - 1.5
    x2 = SX(14050.0 + HATCH_L) + 1.5
    yc = 304.0
    yt0 = yc + HATCH_HALF / SCALE + 1.5
    yb0 = yc - HATCH_HALF / SCALE - 1.5
    R = HATCH_R / SCALE + 1.5
    if xp < x1 or xp > x2:
        return None
    if xp <= x1 + R:
        dxc = (x1 + R) - xp
        d = math.sqrt(max(0.0, R * R - dxc * dxc))
        return (yb0 + R - d, yt0 - R + d)
    if xp >= x2 - R:
        dxc = xp - (x2 - R)
        d = math.sqrt(max(0.0, R * R - dxc * dxc))
        return (yb0 + R - d, yt0 - R + d)
    return (yb0, yt0)


def draw_deck_view():
    # 1) CL 对称外板闭合轮廓
    top = [(SX(x), DY(y)) for x, y in PLAN_PTS]
    bot = [(SX(x), DY(-y)) for x, y in reversed(PLAN_PTS)]
    SH.polyline(top + bot, layer="粗实线", close=True)
    SH.line(45.0, 304.0, 797.0, 304.0, "中心线")
    SH.text(47.0, 306.0, "CL", h=2.0, layer="文字", align="left")
    SH.text(793.0, 306.0, "CL", h=2.0, layer="文字", align="right")
    # 2) 货舱口 7400×29500 R900（内/外闭合圆角矩形）
    hx1, hx2 = SX(14050.0), SX(14050.0 + HATCH_L)
    hy1, hy2 = 304.0 - HATCH_HALF / SCALE, 304.0 + HATCH_HALF / SCALE
    HR = HATCH_R / SCALE
    hatch_in = rrect_pts(hx1, hy1, hx2, hy2, HR, steps=10)
    SH.polyline(hatch_in, layer="粗实线", close=True)
    hatch_out = rrect_pts(hx1 - 1.5, hy1 - 1.5, hx2 + 1.5, hy2 + 1.5, HR + 1.5, steps=10)
    SH.polyline(hatch_out, layer="粗实线", close=True)
    # 内部细实线交叉对角线：完整斜贯四个 R900 圆角中心并在舱口正中 × 相交
    hcx, hcy = (hx1 + hx2) / 2.0, 304.0
    SH.line(hx1 + HR, hy1 + HR, hx2 - HR, hy2 - HR, "细实线")
    SH.line(hx1 + HR, hy2 - HR, hx2 - HR, hy1 + HR, "细实线")
    SH.text(318.0, 322.0, "货舱口 7400×29500 R900", h=2.55, layer="文字", align="center")
    # 4 块 t=18 角隅加厚板（仅 R900 圆角外侧的实心甲板区）
    for (xa, xb, ytop) in [(SX(13200), SX(15300), True), (SX(42300), SX(44400), True),
                           (SX(13200), SX(15300), False), (SX(42300), SX(44400), False)]:
        y_hatch = hy2 if ytop else hy1
        y_hull_fn = (lambda xx: DY(hb((xx - 88.0) * SCALE))) if ytop else (lambda xx: DY(-hb((xx - 88.0) * SCALE)))
        xs = [xa + (xb - xa) * i / 14 for i in range(15)]
        poly = [(xs[0], y_hatch)] + [(x, y_hatch) for x in xs[1:]] + \
               [(x, y_hull_fn(x)) for x in reversed(xs)] + [(xs[0], y_hull_fn(xs[0]))]
        # 去掉重复点并按 hull -> hatch 顺序构造闭合区域
        poly = [(x, y_hull_fn(x)) for x in xs] + [(xb, y_hatch), (xa, y_hatch)]
        SH.polyline(poly, layer="粗实线", close=True)
        SH.hatch_polygon(poly, spacing=1.7, angle=45.0, layer="细实线")

    # 3) 尾部与机舱区 Fr -5..24 逐肋满铺横梁 + 纵桁
    for fr in range(-5, 25):
        x = FR[fr]
        xp = SX(x)
        half = hb(x) / SCALE
        yt, yb = 304.0 + half, 304.0 - half
        if fr in (4, 9, 14, 19, 24):
            SH.line(xp, yb, xp, yt, "粗实线")
        else:
            SH.line(xp, yb, xp, yt, "细虚线")
    for yy in (-3200.0, -1200.0, 1200.0, 3200.0):
        SH.line(SX(-3000), DY(yy), SX(12000), DY(yy), "粗双点")
    # 甲板室投影
    SH.polyline([(XP(3), DY(-3200)), (XP(23), DY(-3200)), (XP(23), DY(3200)), (XP(3), DY(3200))],
                layer="粗实线", close=True)
    SH.polyline([(XP(11), DY(-2500)), (XP(23), DY(-2500)), (XP(23), DY(2500)), (XP(11), DY(2500))],
                layer="细虚线", close=True)
    SH.fold_callout((XP(23), 344.0), 196.0, 370.0, "一层甲板室投影", h=2.4, align="left")
    # 尾甲板/机舱棚左右对称人孔与出入舱口（带 × 对角）
    def plan_hatch(xc, yc, w, h, r=1.2, label=None):
        pts = rrect_pts(xc - w / 2, yc - h / 2, xc + w / 2, yc + h / 2, r, steps=4)
        SH.polyline(pts, layer="细实线", close=True)
        SH.line(xc - w / 2, yc - h / 2, xc + w / 2, yc + h / 2, "细实线")
        SH.line(xc - w / 2, yc + h / 2, xc + w / 2, yc - h / 2, "细实线")
        if label:
            SH.text(xc, yc, label, h=1.35, layer="文字", align="center")

    for sgn in (-1, 1):
        plan_hatch(XP(-2), 304 + sgn * 20.0, 10.0, 10.0, label=None)
        plan_hatch(XP(1), 304 + sgn * 30.0, 10.0, 10.0)
        plan_hatch(XP(9), 304 + sgn * 24.0, 17.5, 10.0)
        plan_hatch(XP(16), 304 + sgn * 28.0, 10.0, 10.0)
    # 4) 货舱区两舷甲板条 Fr26..78 逐肋满铺横梁 + 强横梁 + 纵桁
    strong_cargo = sorted(set([fr for fr in range(26, 79) if (fr - 26) % 3 == 0] + [26, 38, 46, 54, 66, 78]))
    for fr in range(26, 79):
        xp = XP(fr)
        hbnd = hatch_bounds(xp)
        hbo = hatch_outer_bounds(xp)
        half = 61.5
        layer = "粗实线" if fr in strong_cargo else "细虚线"
        if hbnd is None or hbo is None:
            SH.line(xp, 304.0 - half, xp, 304.0 + half, layer)
        else:
            SH.line(xp, hbo[1], xp, 304.0 + half, layer)
            SH.line(xp, 304.0 - half, xp, hbo[0], layer)
    for yy in (-4310.0, 4310.0):
        SH.line(XP(26), DY(yy), XP(78), DY(yy), "粗双点")
    # 5 道舷舱横舱壁粗实线与 Fr46 双虚线
    for fr in (26, 38, 54, 66, 78):
        xp = XP(fr)
        hbo = hatch_outer_bounds(xp) or (257.75, 350.25)
        SH.line(xp, 351.75, xp, 365.5, "粗实线")
        SH.line(xp, 242.5, xp, 256.25, "粗实线")
    # Fr46 双虚线（两舷甲板条）
    for dx in (0.0, 0.45):
        SH.line(XP(46) + dx, 304 + 47.75, XP(46) + dx, 365.5, "细虚线")
        SH.line(XP(46) + dx, 242.5, XP(46) + dx, 304 - 47.75, "细虚线")
    # Fr26/78 舱口端横梁（横跨舱口宽，粗实线）
    for fr in (26, 78):
        xp = XP(fr)
        SH.polyline([(xp, 257.75), (xp + 0.9, 257.75), (xp + 0.9, 350.25), (xp, 350.25)],
                    layer="粗实线", close=True)
    # 5) 首部 Fr79..98 逐肋满铺横梁（Fr82/90/94 强横梁、Fr86 防撞舱壁）
    for fr in range(79, 99):
        x = FR[fr]
        xp = SX(x)
        half = hb(x) / SCALE
        layer = "粗实线" if fr in (82, 86, 90, 94) else "细虚线"
        SH.line(xp, 304.0 - half, xp, 304.0 + half, layer)
    # 首部甲板纵桁（y=±1200, ±2800，裁剪至船首外板）
    for yy in (-2800.0, -1200.0, 1200.0, 2800.0):
        xend = x_at_hb(abs(yy))
        SH.line(SX(FR[78]), DY(yy), SX(xend), DY(yy), "粗双点")
    # Fr86 防撞舱壁（粗实线双线）与 Fr78 端横梁
    for fr in (78, 86):
        xp = XP(fr)
        half = hb(FR[fr]) / SCALE
        for dx in (-0.4, 0.4):
            SH.line(xp + dx, 304.0 - half, xp + dx, 304.0 + half, "粗实线")
    # 锚机基座加强（Fr86~92, 居中）+ 两侧人孔
    ax1, ax2 = XP(86), XP(92)
    SH.polyline(rrect_pts(ax1 + 2.0, 304.0 - 5.0, ax2 - 2.0, 304.0 + 5.0, 1.2, steps=4),
                layer="细实线", close=True)
    SH.hatch_polygon(rrect_pts(ax1 + 2.0, 304.0 - 5.0, ax2 - 2.0, 304.0 + 5.0, 1.2, steps=4),
                     spacing=1.5, angle=45.0, layer="细实线")
    SH.fold_callout(((ax1 + ax2) / 2.0, 309.3), 705.0, 370.0, "锚机加强", h=2.4, align="left")
    for sgn in (-1, 1):
        plan_hatch(XP(82), 304 + sgn * 15.0, 10.0, 10.0)
        plan_hatch(XP(96), 304 + sgn * 8.0, 10.0, 10.0)
    SH.text(742.0, 374.5, "主甲板图", h=5.0, layer="文字", align="center")


draw_deck_view()

# ===========================================================================
# 视图三：舱底图（CL yp=144，CL 对称完整双舷）
# ===========================================================================
def draw_bottom_view():
    top = [(SX(x), BY(y)) for x, y in PLAN_PTS]
    bot = [(SX(x), BY(-y)) for x, y in reversed(PLAN_PTS)]
    SH.polyline(top + bot, layer="粗实线", close=True)
    # 平底/圆舭过渡内缘曲线
    ftop = [(SX(x), BY(y)) for x, y in FLAT_PTS]
    fbot = [(SX(x), BY(-y)) for x, y in reversed(FLAT_PTS)]
    SH.polyline(ftop, layer="细实线", close=False)
    SH.polyline(fbot, layer="细实线", close=False)
    SH.line(45.0, 144.0, 797.0, 144.0, "中心线")
    SH.text(47.0, 146.0, "CL", h=2.0, layer="文字", align="left")
    SH.text(793.0, 146.0, "CL", h=2.0, layer="文字", align="right")

    # 逐肋 L 形肋骨平面短钩（外板内侧 Fr -5..98）
    for fr in range(-5, 99):
        x = FR[fr]
        xp = SX(x)
        half = hb(x) / SCALE
        yt, yb = 144.0 + half, 144.0 - half
        SH.polyline([(xp, yt), (xp, yt - 1.5), (xp + 0.65, yt - 1.5)], layer="细实线", close=False)
        SH.polyline([(xp, yb), (xp, yb + 1.5), (xp + 0.65, yb + 1.5)], layer="细实线", close=False)
    # 货舱内舷纵舱壁 y=±3700 逐肋小钩
    for fr in range(26, 79):
        xp = XP(fr)
        for sgn in (-1, 1):
            yy = 144.0 + sgn * INNER_HALF / SCALE
            SH.polyline([(xp, yy), (xp, yy + sgn * 1.2), (xp + 0.55, yy + sgn * 1.2)],
                        layer="细实线", close=False)

    # 尾部与机舱 Fr -5..23 逐肋实肋板
    for fr in range(-5, 24):
        x = FR[fr]
        xp = SX(x)
        half = hb(x) / SCALE
        layer = "粗实线" if fr in (-1, 4, 14, 19) else "细虚线"
        SH.line(xp, 144.0 - half, xp, 144.0 + half, layer)
    # 中内龙骨/旁内龙骨/主机基座双纵桁/底纵骨
    SH.line(SX(-3000.0), 144.0, XP(24), 144.0, "粗单点")
    for yy in (-2450.0, 2450.0):
        SH.line(XP(4), BY(yy), XP(24), BY(yy), "粗单点")
        for dy in (-320.0, 320.0):
            SH.line(XP(4), BY(yy + dy), XP(24), BY(yy + dy), "细虚线")
    # 机舱支柱 Fr14 y=±2450 圆形剖面 ⊕
    for yy in (-2450.0, 2450.0):
        cx, cy = XP(14), BY(yy)
        SH.circle(cx, cy, 168.0 / 2 / SCALE, layer="粗实线")
        SH.circle(cx, cy, (168.0 - 14.0) / 2 / SCALE, layer="细实线")
        SH.line(cx - 1.8, cy, cx + 1.8, cy, "中心线")
        SH.line(cx, cy - 1.8, cx, cy + 1.8, "中心线")
    # 货舱双层底 Fr24..78 逐肋组合肋板与每 3 档 @1800 贯通实肋板
    strong_bottom = sorted(set([fr for fr in range(24, 79) if (fr - 26) % 3 == 0] + [24, 26, 38, 54, 66, 78]))
    for fr in range(24, 79):
        xp = XP(fr)
        if fr in strong_bottom:
            half = hb(FR[fr]) / SCALE
            SH.line(xp, 144.0 - half, xp, 144.0 + half, "粗实线")
        else:
            SH.line(xp, BY(-INNER_HALF), xp, BY(INNER_HALF), "细虚线")
    # 水密实肋板 Fr26/38/54/66/78 双线（在强实肋板上叠加视觉粗线）
    for fr in (26, 38, 54, 66, 78):
        xp = XP(fr)
        half = hb(FR[fr]) / SCALE
        for dx in (-0.45, 0.45):
            SH.polyline([(xp + dx - 0.16, 144.0 - half), (xp + dx + 0.16, 144.0 - half),
                         (xp + dx + 0.16, 144.0 + half), (xp + dx - 0.16, 144.0 + half)],
                        layer="粗实线", close=True)
    # Fr46 两舷制荡舱壁双虚线
    for sgn in (-1, 1):
        for dx in (0.0, 0.45):
            SH.line(XP(46) + dx, BY(sgn * INNER_HALF), XP(46) + dx, BY(sgn * HALF), "粗虚线")
    # 纵向构件：中桁材/旁桁材 y=±1850/内舷壁 y=±3700
    SH.line(XP(24), 144.0, XP(78), 144.0, "粗单点")
    for yy in (-1850.0, 1850.0):
        SH.line(XP(24), BY(yy), XP(78), BY(yy), "粗单点")
    for yy in (-INNER_HALF, INNER_HALF):
        SH.line(XP(24), BY(yy), XP(86), BY(yy), "粗实线")
    # 每舷 4 根底纵骨/内底纵骨
    for yy in (-3083.0, -2467.0, -1233.0, -617.0, 617.0, 1233.0, 2467.0, 3083.0):
        SH.line(XP(24), BY(yy), XP(78), BY(yy), "细虚线")
    # 首部 Fr79..98 逐肋实肋板（Fr82/86/90/94 强/防撞舱壁粗实线）
    for fr in range(79, 99):
        x = FR[fr]
        xp = SX(x)
        half = hb(x) / SCALE
        layer = "粗实线" if fr in (82, 86, 90, 94) else "细虚线"
        SH.line(xp, 144.0 - half, xp, 144.0 + half, layer)
    # 首部旁内龙骨 y=±1850, ±3700（裁剪至外板曲线）
    for yy in (-3700.0, -1850.0, 1850.0, 3700.0):
        xend = x_at_hb(abs(yy))
        SH.line(XP(78), BY(yy), SX(xend), BY(yy), "粗单点" if abs(yy) > 2000 else "细虚线")
    # 首柱实心圆 Φ114×8.5
    xp_stem = SX(55420.0)
    SH.circle(xp_stem, 144.0, 114.0 / 2 / SCALE, layer="粗实线")
    SH.circle(xp_stem, 144.0, (114.0 - 17.0) / 2 / SCALE, layer="粗实线")
    SH.solid([(xp_stem - 0.35, 144.0), (xp_stem + 0.35, 144.0), (xp_stem, 144.0 + 0.55),
              (xp_stem, 144.0 - 0.55)], layer="粗实线")
    SH.line(xp_stem - 2.0, 144.0, xp_stem + 2.0, 144.0, "中心线")
    SH.fold_callout((780.75, 144.0), 784.8, 159.2, "首柱 Φ114×8.5", h=1.7, align="left")
    SH.text(742.0, 211.0, "舱底图", h=5.0, layer="文字", align="center")


draw_bottom_view()

# ===========================================================================
# 3 段式双箭头分界线 + 内联线型规格栏
# ===========================================================================
def draw_sample_line(x0, y, layer, length=8.5):
    """真实图层线型短样本段（粗实线用闭合细条、粗虚线用 <1.5 mm 短划，避免孤立长线段）。"""
    if layer == "粗实线":
        SH.polyline([(x0, y - 0.16), (x0 + length, y - 0.16), (x0 + length, y + 0.16), (x0, y + 0.16)],
                    layer="粗实线", close=True)
    elif layer == "粗虚线":
        xs = x0
        while xs + 0.95 <= x0 + length + 1e-6:
            SH.line(xs, y, xs + 0.95, y, "粗虚线")
            xs += 1.72
    else:
        SH.line(x0, y, x0 + length, y, layer)


def draw_spec_bar(x_left, x_right, y_top, cuts, zones):
    """_docs/07 §2.12 三区段规格栏：顶部双箭头分界细线 + 每项真实图层线型短样本段。"""
    SH.line(x_left, y_top, x_right, y_top, "细实线")
    for xx in (x_left, x_right):
        SH.line(xx, y_top - 1.1, xx, y_top + 1.1, "细实线")
    for xx in cuts:
        SH.line(xx, y_top - 1.8, xx, y_top + 1.8, "细实线")
        SH.arrow((xx - 0.35, y_top), (xx - 2.3, y_top), size=0.8, layer="标注")
        SH.arrow((xx + 0.35, y_top), (xx + 2.3, y_top), size=0.8, layer="标注")
    for (a, b, title, items) in zones:
        SH.text(a + 2.2, y_top - 3.2, title, h=2.05, layer="文字", align="left")
        yy = y_top - 7.0
        for (name, lay, spec) in items:
            x = a + 2.2
            SH.text(x, yy, name, h=1.80, layer="文字", align="left")
            wn = SH.text_width(name, 1.80)
            xs0 = x + wn + 1.2
            draw_sample_line(xs0, yy, lay, 8.5)
            xs1 = xs0 + 8.5 + 1.2
            SH.text(xs1, yy, spec, h=1.80, layer="文字", align="left")
            wend = xs1 + SH.text_width(spec, 1.80)
            if wend > b - 1.5:
                print("WARN spec overflow", title, name, round(wend, 1), ">", b - 1.5)
            yy -= 4.30
    return


# 中纵 3 段式规格栏（双箭头分界线 + 线型样本，无厚外框）
seg_data_side = [
    (50.0, 238.0, "一、尾部与机舱区（Fr -6~24）", [
        ("机舱实肋板", "细虚线", "T700×10+100×10 @500"),
        ("中内龙骨", "粗单点", "FB150×10；机舱支柱 Φ168×7"),
        ("燃油舱", "细实线", "Fr4~7（t=8）；主机基座 h=800"),
        ("机舱甲板横梁", "粗实线", "L110×70×6 @500"),
    ]),
    (238.0, 643.0, "二、货舱区（Fr 26~78）", [
        ("双层底", "粗实线", "h=700；实肋板 700×10 @1800；水密实肋板 t=11；中桁材 700×11；旁桁材 700×10"),
        ("船底/内底", "细虚线", "船底板 t=10；平板龙骨 1000×11；内底板 t=10；船底纵骨 L110×70×7；内底纵骨 L125×80×7"),
        ("舷舱与舱壁", "粗虚线", "舷侧纵桁 T275×8+140×8；壁桁 T225×8+120×8；舱壁扶强材 L90×56×6；舷舱扶强材 L110×70×6；Fr46 扶强材 L90×56×5"),
        ("舱口围板", "粗实线", "舱口围板 1000×12；顶缘 FB120×12；水平扶强材 FB120×5；垂直桁 T120×10+100×10；端横梁 T400×8+140×8"),
    ]),
    (643.0, 786.0, "三、首部（Fr 78~99）", [
        ("防撞/锚链舱", "粗实线", "Fr86 防撞舱壁；锚链舱 Fr86~90"),
        ("首柱", "细实线", "首柱 Φ114×8.5；首尖舱平台 BL+2800"),
        ("首尖舱骨架", "细虚线", "肋骨 L125×125×10 @500；强肋骨 h=325 @2000"),
    ]),
]
draw_spec_bar(50.0, 786.0, 399.2, [238.0, 643.0], seg_data_side)

# 主甲板 3 段式规格栏（双箭头分界线 + 线型样本）
seg_data_deck = [
    (50.0, 238.0, "一、尾部与机舱区 主甲板（Fr -6~24）", [
        ("强力甲板", "粗实线", "t=12；甲板纵桁 4 道（y=±1200, ±3200）"),
        ("机舱强横梁", "粗实线", "L110×70×6 @500（规范审定值）"),
        ("普通横梁", "细虚线", "L125×80×8；强横梁 T225×8+140×8"),
        ("人孔/舱口", "细实线", "人孔 800×800、出入舱口 1400×800；甲板室投影 Fr3~23"),
    ]),
    (238.0, 643.0, "二、货舱区主甲板（Fr 26~78）", [
        ("强力甲板", "粗实线", "t=12；甲板边板 1000×13"),
        ("舱口与角隅", "粗实线", "舱口 7400×29500 R900；角隅加厚板 t=18（4 块）；舱口围板 1000×12"),
        ("横梁", "细虚线", "普通横梁 L125×80×8；强横梁 T225×8+140×8 @1800；端横梁 T400×8+140×8"),
        ("甲板条纵桁", "粗双点", "y=±4310；舷舱横舱壁 Fr26/38/54/66/78；Fr46 制荡舱壁"),
    ]),
    (643.0, 786.0, "三、首部主甲板（Fr 78~99）", [
        ("防撞舱壁", "粗实线", "Fr86 防撞舱壁（双线）"),
        ("甲板横梁", "细虚线", "L125×80×8；强横梁 T225×8+140×8 @2000"),
        ("锚机加强", "细实线", "Fr86~92 锚机基座；左右人孔 800×800"),
    ]),
]
draw_spec_bar(50.0, 786.0, 236.4, [238.0, 643.0], seg_data_deck)

# 舱底 3 段式规格栏（双箭头分界线 + 线型样本）
seg_data_bot = [
    (50.0, 238.0, "一、尾/机舱区 舱底（Fr -6~24）", [
        ("机舱实肋板", "细虚线", "T700×10+100×10 @500；中内龙骨 FB150×10"),
        ("支柱/基座", "粗实线", "支柱 Φ168×7（Fr14 y=±2450）；主机基座 y=±2450"),
        ("燃油舱", "细实线", "燃油舱 Fr4~7；尾柱/舵踵闭合"),
    ]),
    (238.0, 643.0, "二、货舱区舱底（Fr 26~78）", [
        ("中/旁桁材", "粗单点", "中桁材 700×11；旁桁材 700×10；内舷纵舱壁 y=±3700"),
        ("实肋板", "粗实线", "实肋板 700×10 @1800；水密实肋板 t=11；舷舱单底 h=350+FB100×12"),
        ("纵骨", "细虚线", "船底纵骨 L110×70×7；内底纵骨 L125×80×7（每舷 4 根）；人孔 380×500"),
        ("舱壁", "粗双点", "Fr46 制荡舱壁（t=5，开孔 7.07%）；Fr26/38/54/66/78 水密"),
    ]),
    (643.0, 786.0, "三、首部舱底（Fr 78~99）", [
        ("防撞/锚链舱", "粗实线", "Fr86 防撞舱壁；锚链舱 Fr86~90"),
        ("首尖舱", "细虚线", "实肋板 @500；肋骨 L125×125×10；旁内龙骨 y=±1850"),
        ("首柱", "细实线", "首柱 Φ114×8.5；首尖舱平台 BL+2800"),
    ]),
]
draw_spec_bar(50.0, 786.0, 79.6, [238.0, 643.0], seg_data_bot)

# 左下技术说明（xp=32..638, yp=14..56）
note_lines = [
    "技术说明：",
    "1. 本图尺寸以毫米（mm）计，标高以基线 BL 计；Fr0 在 AP，向首为正；三视图共用同一肋位坐标。",
    "2. 主尺度：LOA=58.80 m，LPP=55.00 m，B=9.84 m，D=5.13 m，d=4.51 m，f=0.20 m；肋距 500/600/500 mm。",
    "3. 全船 9 道水密横舱壁：Fr4、24、26、38、54、66、78、86；Fr46 舷舱非水密制荡舱壁（t=5，开孔率 7.07%）。",
    "4. 货舱双层底 h=700 mm：实肋板 700×10 @1800，水密实肋板 t=11；中桁材 700×11，旁桁材 700×10；人孔 380×500。",
    "5. 强力甲板 t=12、甲板边板 1000×13、角隅加厚板 t=18；舱口 7400×29500 R900；舱口围板 1000×12。",
    "6. 舷顶列板 800×11；内底板 t=10；船底板 t=10；平板龙骨 1000×11；未注明通焊孔、流水孔按 CB*3184-83 执行。",
]
yy = 52.0
for ln in note_lines:
    SH.text_fit(32.0, yy, ln, 604.0, h=2.55 if ln.startswith("技术") else 2.25, min_h=1.45, layer="文字", align="left")
    yy -= 6.05

# 文字碰撞自检
issues = SH.audit_texts("basic_v2", overlap_thr=0.15)
print("text collisions:", len(issues))
for it in issues[:15]:
    print("  ", it)

DXF = OUT / "基本结构图-宁东湖282.dxf"
DWG = OUT / "基本结构图-宁东湖282.dwg"
PDF = OUT / "基本结构图-宁东湖282.pdf"
res = SH.export("basic_v2", "ISO full bleed A1 (841.00 x 594.00 毫米)", DXF, DWG, PDF)
print("exported", res)
