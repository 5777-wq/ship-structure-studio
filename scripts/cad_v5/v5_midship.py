# -*- coding: utf-8 -*-
"""v5 midship drawing: true-topology rebuild of #51/#50/#26 + B-B at exact 1:60,
keeping the Nanjing Haihui JH-A2 frame/title block, details I-V, A-A, opening
detail and 1:3 weld node from v4.  All frozen data untouched.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v5_common as V
from v5_targets import t_stack

_TV = {}
_D2 = {}

S = 50.0 / 60.0            # exact 1:60 in a 1:50 model space (paper mm = real/60)
D_MM = 5130.0
HDB = 700.0
COAM_H = 1000.0
# COAM_BOT / COAM_TOP / COAM_STIFF are derived after zdeck() below (per calc book:
# coaming base z=5.2169 m at y=3.70 m, top z_T=6.2169 m, horizontal stiffener +0.50 m)
B2 = 4920.0
WIH = 3700.0
BILGE_R = 450.0
SPAN = 1850.0
LONG = SPAN / 3.0          # 616.6667
GIRD_Z = 3100.0
CAMBER = 200.0
RD = (B2 * B2 + CAMBER * CAMBER) / (2.0 * CAMBER)   # 60616.0

# layout anchors (model units, paper = model/50)
CL51, BL51 = 11258.7, 13600.0
CL50, BL50 = 14400.0, 13600.0
CL26, BL26 = 11258.7, 3150.0
BB_PLATE_X, BB_BL = 4375.0, 3150.0

DIM_H = "38C37"
DIM_V = "346AA"

PROTECT = {"345A5", "345A6", "3868E", "3868D", "345A4",      # #51 title + underline
           "38694", "38695", "38693", "38697", "38696",       # #50 title + underline + '#'
           "34599", "34598", "3459C", "3459B", "3459A"}       # #26 title + underline

SUMMARY_PREFIXES = ("剖面模数：", "板材：", "型材：", "构件：", "#26 舱壁：", "舱口围板")


def _find_text_by_prefix(msp, prefix, layer="文字"):
    for e in msp:
        if e.dxftype() == "TEXT" and e.dxf.layer == layer and e.dxf.text.strip().startswith(prefix):
            return e
    return None


def _resolve_main_dims(msp):
    texts, lines = [], []
    for e in msp:
        t = e.dxftype()
        if t == "TEXT" and e.dxf.layer in ("图框", "文字"):
            x, y = float(e.dxf.insert[0]), float(e.dxf.insert[1])
            s = e.dxf.text.strip()
            if 23500.0 <= x <= 27600.0 and 15300.0 <= y <= 19600.0:
                if not any(s.startswith(p) for p in SUMMARY_PREFIXES + ("垂向：", "工况：")):
                    texts.append(e)
        elif t == "LINE" and e.dxf.layer == "图框":
            x1, y1 = float(e.dxf.start.x), float(e.dxf.start.y)
            x2, y2 = float(e.dxf.end.x), float(e.dxf.end.y)
            if abs(y1 - y2) < 1.0 and 15300.0 <= y1 <= 18900.0:
                lo, hi = sorted((x1, x2))
                if 23600.0 <= lo <= 23850.0 and 27250.0 <= hi <= 27500.0:
                    lines.append(e)
    return texts, lines


def zdeck(y):
    return 5330.0 - RD + math.sqrt(max(0.0, RD * RD - y * y))


ZD3700 = zdeck(WIH)
ZD4310 = zdeck(4310.0)
ZD4920 = zdeck(B2)
COAM_BOT = ZD3700                 # 5216.889
COAM_TOP = ZD3700 + COAM_H        # 6216.889 (calc book z_T)
COAM_STIFF = ZD3700 + 500.0       # 5716.889 (FB120x5 @500)


class Sec:
    def __init__(self, cl_x, bl_y, d):
        self.cl_x = cl_x
        self.bl_y = bl_y
        self.d = d   # -1: side to the left (port half, CL at right); +1: side right

    def P(self, y, z):
        return (self.cl_x + self.d * y * S, self.bl_y + z * S)

    def R(self, real_mm):
        return real_mm * S


# ---------------------------------------------------------------------------
# drawing helpers
# ---------------------------------------------------------------------------
def L(msp, sec, pts, layer="粗实线", close=False):
    return V.pline(msp, [sec.P(y, z) for y, z in pts], layer=layer, close=close)


def ln(msp, sec, y1, z1, y2, z2, layer="粗实线"):
    x1, yy1 = sec.P(y1, z1)
    x2, yy2 = sec.P(y2, z2)
    return V.line(msp, x1, yy1, x2, yy2, layer=layer)


def arc(msp, sec, c, r, p0, p1, layer="粗实线"):
    cM = sec.P(*c)
    p0M = sec.P(*p0)
    p1M = sec.P(*p1)
    return V.arc_short(msp, cM, r * S, p0M, p1M, layer=layer)


def label(msp, sec, ty, tz, text, targets=(), elbows=(), h=132.0, layer="标注",
          align="left", ldr_layer=None, raw=False):
    x, y = sec.P(ty, tz)
    e = V.mt(msp, x, y, text, h=h, layer=layer, align=align)
    for tgt, elb in zip(targets, elbows):
        V.leader(msp, [sec.P(*tgt), sec.P(*elb), (x, y)], layer=ldr_layer or layer)
    return e


def label_abs(msp, x, y, text, targets=(), elbows=(), h=132.0, layer="标注", align="left"):
    e = V.mt(msp, x, y, text, h=h, layer=layer, align=align)
    for tgt, elb in zip(targets, elbows):
        V.leader(msp, [tgt, elb, (x, y)], layer=layer)
    return e


def bracket(msp, sec, pts, layer="粗实线"):
    return V.pline(msp, [sec.P(y, z) for y, z in pts], layer=layer, close=True)


# ---------------------------------------------------------------------------
# shared section geometry
# ---------------------------------------------------------------------------
def draw_shell(msp, sec):
    # outer bottom shell, bilge radius 450, side shell
    ln(msp, sec, 0, 0, B2 - BILGE_R, 0, "粗实线")
    arc(msp, sec, (B2 - BILGE_R, BILGE_R), BILGE_R, (B2 - BILGE_R, 0), (B2, BILGE_R), "粗实线")
    ln(msp, sec, B2, BILGE_R, B2, D_MM, "粗实线")
    # deck (outside hatch: 3700..4920) + camber reference over hatch (0..3700)
    arc(msp, sec, (0.0, 5330.0 - RD), RD, (B2, D_MM), (WIH, ZD3700), "粗实线")
    arc(msp, sec, (0.0, 5330.0 - RD), RD, (WIH, ZD3700), (0.0, 5330.0), "中心线")
    # coaming: plate 0.988 m (z=5.2169->6.2049) + top flange FB120x12 to z_T=6.2169
    ln(msp, sec, WIH, ZD3700, WIH, COAM_TOP, "粗实线")
    ln(msp, sec, WIH + 8, ZD3700, WIH + 8, COAM_TOP, "细实线")
    L(msp, sec, [(WIH, COAM_TOP), (WIH + 120, COAM_TOP), (WIH + 120, COAM_TOP - 12), (WIH, COAM_TOP - 12)], "粗实线", close=True)
    L(msp, sec, [(WIH, COAM_STIFF), (WIH + 120, COAM_STIFF), (WIH + 120, COAM_STIFF - 5)], "粗实线")
    # strake boundaries per calc book tables 2-1 / 3-1:
    # keel plate 1.0 m t=11 | bottom/bilge/side t=10 | sheerstrake 0.80 m (z=4.33..5.13) t=11
    # deck inner strip 0.22 m t=12 + deck edge plate 1.0 m t=13 | inner hull 11/10/11
    ln(msp, sec, 500.0, 0.0, 500.0, 90.0, "细实线")
    ln(msp, sec, B2, 4330.0, B2 - 140.0, 4330.0, "细实线")
    ln(msp, sec, 3920.0, zdeck(3920.0), 3920.0, zdeck(3920.0) - 80.0, "细实线")
    ln(msp, sec, WIH, 1726.0, WIH - 140.0, 1726.0, "细实线")
    ln(msp, sec, WIH, 4361.0, WIH - 140.0, 4361.0, "细实线")


def draw_inner_hull(msp, sec, cl_top=6800.0):
    ln(msp, sec, 0, HDB, WIH, HDB, "粗实线")
    ln(msp, sec, WIH, 0, WIH, ZD3700, "粗实线")
    ln(msp, sec, WIH, HDB, B2, HDB, "细实线")       # wing tank floor continuation
    ln(msp, sec, 0, -520, 0, cl_top, "中心线")        # CL


def draw_db(msp, sec, mode="solid"):
    """Double bottom (2 bays per side: CL -> 1850 -> 3700).
    mode="solid"      (#50 strong frame): solid floor + 2 manholes 380x500
    mode="watertight" (#26 watertight bhd): solid watertight floor, NO manholes,
                      vertical flat-bar stiffeners -10x100
    mode="bracket"    (#51 ordinary frame): bracket floor (open bays), NO manholes,
                      t=10 flanged brackets at CL, side girder and inner hull
    """
    # centre girder 700x11 (at CL)
    ln(msp, sec, 0, 0, 0, HDB, "粗实线")
    ln(msp, sec, 11, 0, 11, HDB, "粗实线")
    # side girder y=1850 (700x10)
    ln(msp, sec, SPAN, 0, SPAN, HDB, "粗实线")
    ln(msp, sec, SPAN + 10, 0, SPAN + 10, HDB, "粗实线")
    # bottom + inner-bottom longitudinals: 2 per span (616.7 / 1233.3)
    ys = [LONG, 2 * LONG, SPAN + LONG, SPAN + 2 * LONG]
    if mode == "bracket":
        # Open bracket floor: only longitudinals + corner brackets, no full plate/manholes
        for y0 in ys:
            ln(msp, sec, y0, -10, y0, HDB + 10, "中心线")
            L(msp, sec, [(y0 - 70, 0), (y0, 0), (y0, 110)], "粗实线")
            L(msp, sec, [(y0 - 80, HDB), (y0, HDB), (y0, HDB - 125)], "粗实线")
            # vertical angle strut tick connecting bottom & inner-bottom longitudinal
            ln(msp, sec, y0, 110, y0, HDB - 125, "细实线")
        # Brackets (t=10) at CL right, side girder both sides, inner hull left (single triangle each, no X!)
        for pts in (
            [(11, 0), (420, 0), (11, HDB)],
            [(SPAN, 0), (SPAN - 380, 0), (SPAN, HDB)],
            [(SPAN + 10, 0), (SPAN + 390, 0), (SPAN + 10, HDB)],
            [(WIH, 0), (WIH - 380, 0), (WIH, HDB)],
        ):
            bracket(msp, sec, pts)
        # Wing-tank ordinary side bracket already drawn in draw_section51
        return
    for y0 in ys:
        ln(msp, sec, y0, -10, y0, HDB + 10, "中心线")
        L(msp, sec, [(y0 - 70, 0), (y0, 0), (y0, 110)], "粗实线")
        L(msp, sec, [(y0 - 80, HDB), (y0, HDB), (y0, HDB - 125)], "粗实线")
    if mode == "watertight":
        # Watertight solid floor (#26/#78): NO manholes; vertical stiffeners -10x100
        for ys_st in (LONG, 925.0, 2 * LONG, SPAN + LONG, 2775.0, SPAN + 2 * LONG):
            ln(msp, sec, ys_st, 0, ys_st, HDB, "细实线")
            ln(msp, sec, ys_st + 10, 0, ys_st + 10, HDB, "细实线")
        return
    # mode == "solid": manholes 380x500, one per span (centred on 925 & 2775, z=350)
    for yc in (925.0, 2775.0):
        cx, cy = sec.P(yc, 350.0)
        msp.add_ellipse((cx, cy), (0.0, 250.0 * S), ratio=190.0 / 250.0,
                        dxfattribs={"layer": "细实线"})
        ln(msp, sec, yc - 265, 350.0, yc + 265, 350.0, "中心线")


def draw_girder_level(msp, sec, strut=True, diagonal=False, flange_pairs=True, hold_girder=True):
    """BL+3100 horizontal girder: inner-hull horizontal girder stub (275) + side
    longitudinal girder (275) at shell; horizontal strut across wing tank."""
    ln(msp, sec, 3425, GIRD_Z, WIH, GIRD_Z, "粗实线")            # inner stub into hold
    if hold_girder:
        ln(msp, sec, WIH, GIRD_Z, B2, GIRD_Z, "粗实线")           # wing strut / platform
    ln(msp, sec, B2 - 275, GIRD_Z, B2, GIRD_Z, "粗实线")          # side girder stub
    if flange_pairs:
        ln(msp, sec, 3425, GIRD_Z - 70, 3425, GIRD_Z + 70, "粗实线")
        ln(msp, sec, B2 - 275, GIRD_Z - 70, B2 - 275, GIRD_Z + 70, "粗实线")
    if diagonal:
        ln(msp, sec, WIH, 900, B2, 4900, "粗实线")


def draw_section51(msp, sec):
    draw_shell(msp, sec)
    draw_inner_hull(msp, sec, cl_top=6150.0)
    draw_db(msp, sec, mode="bracket")
    draw_girder_level(msp, sec, strut=False, diagonal=False, flange_pairs=True, hold_girder=False)
    # ordinary frames L125x80x8 on inner hull (hold side) & outer shell (wing side)
    ln(msp, sec, WIH - 80, 760, WIH - 80, ZD3700 - 30, "细实线")
    ln(msp, sec, B2 - 80, 730, B2 - 80, 5050, "细实线")
    # brackets (t=10) at inner bottom, girder level, deck level
    for pts in (
        [(WIH, 700), (WIH - 250, 700), (WIH, 950)],
        [(WIH, 2850), (WIH - 200, 3100), (WIH, 3100)],
        [(WIH, 4950), (WIH, 5200), (WIH - 250, 5200)],
        [(B2, 700), (B2 - 250, 700), (B2, 950)],
        [(B2, 2850), (B2 - 200, 3100), (B2, 3100)],
        [(B2, 4950), (B2, 5200), (B2 - 250, 5200)],
    ):
        bracket(msp, sec, pts)
    # ordinary deck beam L125x80x8 under wing deck (mid wing)
    L(msp, sec, [(4310 - 80, ZD4310), (4310, ZD4310), (4310, ZD4310 - 125)], "粗实线")


def draw_section50(msp, sec):
    draw_shell(msp, sec)
    draw_inner_hull(msp, sec, cl_top=6150.0)
    draw_db(msp, sec, mode="solid")
    draw_girder_level(msp, sec, strut=True, diagonal=True)
    # strong web frame T275x8/140x8 on inner hull (hold side): web edge line at 3425
    ln(msp, sec, 3425, HDB, 3425, ZD3700 - 20, "粗实线")
    # strong bracket knees
    for pts in (
        [(WIH, 700), (3425, 700), (3425, 950)],
        [(WIH, 2860), (3425, 3100), (3425, 2860)],
        [(WIH, 5000), (3425, 5200), (3425, 5000)],
        [(B2, 700), (B2 - 250, 700), (B2, 950)],
        [(B2, 4950), (B2, 5200), (B2 - 250, 5200)],
    ):
        bracket(msp, sec, pts)
    # strong deck beam T225x8/140x8 under wing deck at y=4310
    zd = ZD4310
    ln(msp, sec, 4310, zd, 4310, zd - 225, "粗实线")
    ln(msp, sec, 4310 - 70, zd - 225, 4310 + 70, zd - 225, "粗实线")
    # wing tank floor label (350x12+FB100x12)


def draw_section26(msp, sec):
    draw_shell(msp, sec)
    draw_inner_hull(msp, sec)
    draw_db(msp, sec, mode="watertight")
    draw_girder_level(msp, sec, strut=False, diagonal=False, hold_girder=True)
    # bulkhead horizontal girder T225x8/120x8 across hold at BL+3100 (mid-height, 1 line)
    ln(msp, sec, 0, GIRD_Z, WIH, GIRD_Z, "粗实线")
    ln(msp, sec, 0, GIRD_Z + 225, WIH, GIRD_Z + 225, "细实线")
    # bulkhead strake boundary: bottom strake t=8 (z=0.70..2.20), top strake t=7 (z=2.20..5.13)
    ln(msp, sec, 0, 2200.0, WIH, 2200.0, "细实线")
    # vertical bulkhead stiffeners L90x56x6 at longitudinal grid (4 per side)
    for y0 in (LONG, 2 * LONG, SPAN + LONG, SPAN + 2 * LONG):
        ln(msp, sec, y0, HDB, y0, zdeck(y0) - 15, "细实线")
        bracket(msp, sec, [(y0, HDB), (y0 - 150, HDB), (y0, HDB + 150)])
    # (wing-tank vertical stiffener not shown in #26: keeps wing strip clean for labels)


# ---------------------------------------------------------------------------
# B-B small vertical section
# ---------------------------------------------------------------------------
class BB:
    def __init__(self):
        self.x = BB_PLATE_X
        self.bl = BB_BL
        self.zt = zdeck(4310.0)

    def P(self, u, z):
        return (self.x - u * S, self.bl + z * S)


def draw_bb(msp, bb):
    # plate 8mm (two vertical lines)
    V.line(msp, *bb.P(0, 0), *bb.P(0, bb.zt), layer="粗实线")
    V.line(msp, *bb.P(-8, 0), *bb.P(-8, bb.zt), layer="粗实线")
    # stiffener L90x56x6 at 90mm from plate, from inner bottom to deck
    V.line(msp, *bb.P(90, HDB), *bb.P(90, bb.zt - 20), layer="粗实线")
    V.line(msp, *bb.P(30, HDB), *bb.P(90, HDB), layer="粗实线")
    # brackets t=10 at bottom & at girder level
    for z0, z1, z2 in ((HDB, HDB + 260, 330), (GIRD_Z - 260, GIRD_Z, 330)):
        pts = [bb.P(0, z0), bb.P(z1 - z0, z0), bb.P(0, z2)] if False else None
    V.pline(msp, [bb.P(0, HDB), bb.P(300, HDB), bb.P(0, HDB + 300)], layer="粗实线", close=True)
    V.pline(msp, [bb.P(0, GIRD_Z), bb.P(340, GIRD_Z), bb.P(0, GIRD_Z + 300)], layer="粗实线", close=True)
    V.pline(msp, [bb.P(0, GIRD_Z - 280), bb.P(300, GIRD_Z), bb.P(0, GIRD_Z)], layer="粗实线", close=True)
    # top T-girder T225x8/120x8 under deck
    zd = bb.zt - 15
    V.line(msp, *bb.P(-40, zd), *bb.P(470, zd), layer="粗实线")        # deck plate
    V.line(msp, *bb.P(45, zd), *bb.P(45, zd - 225), layer="粗实线")   # web
    V.line(msp, *bb.P(45 - 60, zd - 225), *bb.P(45 + 60, zd - 225), layer="粗实线")  # flange 120
    return bb


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def clear_regions(doc, msp):
    """Delete old main-section geometry/texts/dims in 3 regions (keep frame layer,
    protected titles and the detail zone)."""
    regions = [
        (2600, 12300, 10900, 20500),   # #51
        (12400, 22500, 10900, 20500),  # #50
        (1500, 12300, 600, 10700),     # #26 + B-B
    ]
    deleted = []
    for e in list(msp):
        h = e.dxf.handle
        if e.dxf.layer == "图框" or h in PROTECT:
            continue
        t = e.dxftype()
        if t in ("TEXT", "MTEXT"):
            cx, cy = float(e.dxf.insert[0]), float(e.dxf.insert[1])
        elif t == "DIMENSION":
            cx, cy = float(e.dxf.defpoint[0]), float(e.dxf.defpoint[1])
        elif t == "LEADER":
            vs = list(e.vertices)
            cx = sum(v[0] for v in vs) / len(vs)
            cy = sum(v[1] for v in vs) / len(vs)
        else:
            try:
                from ezdxf import bbox as ezbbox
                bb = ezbbox.extents([e])
                if bb.has_data:
                    cx, cy = (bb.extmin.x + bb.extmax.x) / 2.0, (bb.extmin.y + bb.extmax.y) / 2.0
                else:
                    cx = cy = -99999
            except Exception:
                cx = cy = -99999
        for x0, x1, y0, y1 in regions:
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                msp.delete_entity(e)
                deleted.append(h)
                break
    return deleted


def fix_details(doc, msp, src_v, src_h):
    log = []
    # --- label corrections on retained details ---
    edits = {
        # detail II: deck strong beam T225x8/140x8 (was 120) + inner strong frame T275x8/140x8
        "3F343": t_stack(_TV["deck_strong_beam"]),
        "37968": t_stack(_TV["strong_frame_inner"]),
        # detail III: side node horizontal girder T275x8/140x8 (was L90x56x6)
        "3F357": t_stack(_TV["side_long_girder"]),
        # detail IV: strong frames & side longitudinal girder (NOT t=10 brackets!)
        "37E5E": t_stack(_TV["strong_frame"]),
        "39480": t_stack(_TV["strong_frame"]),
        "37E62": t_stack(_TV["side_long_girder"]),
    }
    # Only genuine triangular brackets remain t=10
    t10_handles = ["376F2",                       # detail I
                   "37965",                       # detail II (middle bracket only)
                   "37D1B", "37D17",              # detail III
                   "37D1F", "37D05",              # detail IV (upper & lower brackets only)
                   "38054"]                       # detail V
    for h in t10_handles:
        edits[h] = "t=10"
    for h, new in edits.items():
        e = doc.entitydb.get(h)
        if e is None:
            log.append({"handle": h, "action": "missing"})
            continue
        old = e.text if e.dxftype() == "MTEXT" else e.dxf.text
        if e.dxftype() == "MTEXT":
            V.set_mtext(e, new)
        else:
            V.set_text(e, new)
        log.append({"handle": h, "action": "edit", "old": old, "new": new})

    # Remove stray short dash line between '加强筋' (34648) and '-10×100' (34649)
    e_dash = doc.entitydb.get("3464A")
    if e_dash is not None:
        msp.delete_entity(e_dash)
        log.append({"handle": "3464A", "action": "deleted_extra_dash"})

    # --- Open-detail 380x500 text: shrink and centre inside oval ---
    for h, cx in (("37A3E", 24386.85), ("37A62", 25979.85)):
        e = doc.entitydb.get(h)
        if e is not None:
            e.dxf.height = 80.0
            e.dxf.width = 0.72
            e.dxf.style = V.FONT_STYLE
            e.set_placement((cx, 13125.0), align=TextEntityAlignment.MIDDLE_CENTER)
            log.append({"handle": h, "action": "oval_center", "cx": cx})

    # --- background mask for retained tiny plate-gap dims (details I, II, IV, V) ---
    for h in ("375EA", "376A1", "376F8", "37922", "37867", "3789D",
              "37D20", "37D9E", "37DC7", "38064", "380B6", "380EA"):
        e = doc.entitydb.get(h)
        if e is None:
            continue
        blk = doc.blocks.get(e.dxf.geometry)
        for be in blk:
            if be.dxftype() == "MTEXT":
                try:
                    be.set_bg_color("canvas", 1.3)
                except Exception as ex:
                    log.append({"handle": h, "mask_error": str(ex)})

    # --- 1:3 weld title ratio moved below underline (line y=8305) ---
    e = doc.entitydb.get("384DB")
    if e is not None:
        e.dxf.insert = (e.dxf.insert[0], 8235.0, 0.0)
        log.append({"handle": "384DB", "action": "moved_1:3_below_line"})

    # --- detail III: replace 3 cramped '20' dims with staggered leader labels ---
    for h in ("37AD6", "37C54", "37B64"):
        e = doc.entitydb.get(h)
        if e is not None:
            msp.delete_entity(e)

    def lab20(x, y, tx, ty, ex, ey):
        V.mt(msp, x, y, "20", h=110.0, layer="标注", align="left")
        V.leader(msp, [(tx, ty), (ex, ey), (x + 30.0, y)], layer="标注")

    lab20(13100.0, 4210.0, 14200.0, 3840.0, 13640.0, 4085.0)   # upper weld gap
    lab20(13100.0, 3880.0, 14200.0, 3803.8, 13680.0, 3825.0)   # lower weld gap
    lab20(13100.0, 3490.0, 14337.0, 3666.0, 13740.0, 3555.0)   # slot width
    log.append({"action": "detail3_20_labels_staggered"})
    return log

def fix_topright(doc, msp):
    log = []
    X0 = 22800.0  # 456 mm paper: summary block widened 5 mm (frame inner right = 584 mm)
    budget = (584.0 - 456.0) * 50.0

    # ---- summary texts resolved semantically (stable across fresh cad_plan1 runs)
    sec_d2 = _D2.get("section", {})
    par_d2 = _D2.get("parameters", {})
    mod_line = (
        f"剖面模数：A={sec_d2.get('A_total_cm2', 4807.562):.3f} cm²；"
        f"zn={sec_d2.get('z_n_m', 2.01625):.5f} m；"
        f"VD={sec_d2.get('VD_m', 4.0965):.4f} m；"
        f"W底={sec_d2.get('W_bottom_cm2m', 9187.33):.2f}>W0={par_d2.get('W0', 1804.97):.2f}；"
        f"W甲={sec_d2.get('W_deck_VD_cm2m', 4521.93):.2f}>W0；"
        f"I={sec_d2.get('I_total_cm2m2', 18523.97):.2f}>I0={par_d2.get('I0', 2421.82):.2f}"
    )
    new_texts = {
        "剖面模数：": mod_line,
        "板材：": ("板材：平板龙骨 11；船底/舭列/舷侧外板/内底 10；舷顶列板 11；"
                  "内舷板 11/10/11；强力甲板 12；甲板边板 1000×13；角隅板 18；#26 舱壁 8/7"),
        "#26 舱壁：": ("#26 舱壁：扶强材 L90×56×6；垂/水平桁 T225×8/120×8（垂直桁 y=0、±1.85）；"
                      "舷舱实肋板 350×12+FB100×12；舷舱横壁 8、扶强材 L110×70×6"),
        "舱口围板": ("舱口围板 1000×12（顶板 FB120×12、水平扶强材 FB120×5@500、垂直桁 T120×10/100×10@1800）；"
                    "端横梁 T400×8/140×8；余见基本结构图"),
    }
    tops = [20380.0, 20240.0, 20100.0, 19960.0, 19820.0, 19680.0]
    for pfx, y in zip(SUMMARY_PREFIXES, tops):
        e = _find_text_by_prefix(msp, pfx)
        if e is None:
            raise RuntimeError(f"midship summary line missing prefix={pfx!r}")
        if pfx in new_texts:
            e.dxf.text = new_texts[pfx]
            e.dxf.style = V.FONT_STYLE
        w = V.estimate_text_width(e.dxf.text, 90.0, 0.72) * 1.17
        assert w <= budget, f"summary {pfx} too wide {w:.0f}>{budget:.0f}"
        e.dxf.insert = (X0, y, 0.0)
        if e.dxf.hasattr("align_point"):
            e.dxf.align_point = (X0, y, 0.0)
        log.append({"summary_line": pfx, "width_mm": round(w / 50.0, 1)})
    # delete old isolated vertical-dims line
    e_old = _find_text_by_prefix(msp, "垂向：")
    if e_old is not None:
        msp.delete_entity(e_old)
    # 7th line: vertical dims (calc book: coaming z=5.2169..6.2169 at y=3.70)
    vline = ("垂向：双层底 700；内底至舷侧纵桁 2400（BL+3100）；纵桁至主甲板（舷侧）2030；型深 5130；"
             "舱口围板高 1000（底 z=5216.9、顶缘 z=6216.9）")
    cline = "工况：内河 A 级航区 · 满载出港工况；规范依据：CCS《钢质内河船舶建造规范》（2026）"
    for txt_, y in ((vline, 19540.0), (cline, 19400.0)):
        w = V.estimate_text_width(txt_, 90.0, 0.72) * 1.17
        assert w <= budget, f"summary extra line too wide {w:.0f}>{budget:.0f}"
        V.txt(msp, X0, y, txt_, 90.0, layer="文字", align="left", wf=0.72)
    # shift main-dimensions block down 8 mm (400 model) to open room above (semantic lookup)
    dy = -400.0
    md_texts, md_lines = _resolve_main_dims(msp)
    for e in md_texts:
        e.dxf.insert = (e.dxf.insert[0], e.dxf.insert[1] + dy, 0.0)
        if e.dxf.hasattr("align_point"):
            e.dxf.align_point = (e.dxf.align_point[0], e.dxf.align_point[1] + dy, 0.0)
    for e in md_lines:
        e.dxf.start = (e.dxf.start[0], e.dxf.start[1] + dy, 0.0)
        e.dxf.end = (e.dxf.end[0], e.dxf.end[1] + dy, 0.0)
    log.append({"action": "summary_8lines+main_dims_shift", "lines": 8, "x0": X0, "dy": dy})
    # drawing number per task book (JH-A2 top-left registration box 25..85 x 398..410 mm)
    no_txt = V.SHEET_INFO["midship"]["drawing_no"]
    V.txt(msp, 2750.0, 20200.0, no_txt, 230.0, layer="文字", align="center", wf=0.72)
    # clear designer/reviewer placeholders semantically in bottom-right titleblock
    cleared = []
    for e in list(msp):
        if e.dxftype() == "TEXT":
            x, y = float(e.dxf.insert[0]), float(e.dxf.insert[1])
            s = e.dxf.text.strip()
            if x > 21000.0 and y < 3500.0 and s in ("船海1班", "指导教师"):
                cleared.append(s)
                msp.delete_entity(e)
    log.append({"action": "drawing_no+titleblock_cleanup", "drawing_no": no_txt,
                "insert": [2750.0, 20200.0], "h": 230.0, "cleared": cleared})
    return log


def add_dims(msp, doc, src_v, src_h):
    out = {}
    # ---------------- #51: 700 vertical dim at right of CL, coaming 1000/500
    sec = Sec(CL51, BL51, -1)
    xcl, ybl = sec.cl_x, sec.bl_y
    dims = []
    # 700 (right of CL)
    V.dim_clone(doc, msp, src_v, (xcl, ybl), (xcl, ybl + HDB * S), (xcl + 260, ybl + 1000.0), "700", 90,
                text_mid=(xcl + 260 + 112.5, ybl + 350.0 * S))
    # coaming 1000 / 500 measured at coaming: deck z=5216.9 -> z_T=6216.9 / stiffener 5716.9
    xcoam = sec.P(WIH, 0)[0]
    V.dim_clone(doc, msp, src_v, (xcoam, ybl + COAM_BOT * S), (xcoam, ybl + COAM_TOP * S),
                (xcoam + 420, ybl + COAM_STIFF * S), "1000", 90,
                text_mid=(xcoam + 420 + 112.5, ybl + COAM_STIFF * S))
    V.dim_clone(doc, msp, src_v, (xcoam, ybl + COAM_BOT * S), (xcoam, ybl + COAM_STIFF * S),
                (xcoam + 250, ybl + (COAM_BOT + 250.0) * S), "500", 90,
                text_mid=(xcoam + 250 + 112.5, ybl + (COAM_BOT + 250.0) * S))
    # ---------------- #50: 700 vertical dim left of CL; coaming 1000/500
    sec5 = Sec(CL50, BL50, 1)
    xcl5, ybl5 = sec5.cl_x, sec5.bl_y
    V.dim_clone(doc, msp, src_v, (xcl5, ybl5), (xcl5, ybl5 + HDB * S), (xcl5 - 260, ybl5 + 350.0 * S), "700", 90,
                text_mid=(xcl5 - 260 + 112.5, ybl5 + 350.0 * S))
    xcoam5 = sec5.P(WIH, 0)[0]
    V.dim_clone(doc, msp, src_v, (xcoam5, ybl5 + COAM_BOT * S), (xcoam5, ybl5 + COAM_TOP * S),
                (xcoam5 - 800, ybl5 + COAM_STIFF * S), "1000", 90,
                text_mid=(xcoam5 - 800 + 112.5, ybl5 + COAM_STIFF * S))
    V.dim_clone(doc, msp, src_v, (xcoam5, ybl5 + COAM_BOT * S), (xcoam5, ybl5 + COAM_STIFF * S),
                (xcoam5 - 600, ybl5 + (COAM_BOT + 250.0) * S), "500", 90,
                text_mid=(xcoam5 - 600 + 112.5, ybl5 + (COAM_BOT + 250.0) * S))
    # ---------------- #26 vertical chain (calc book): 700 + 2400 + 2030 = 5130 (depth at side);
    # coaming 1000 measured at coaming from z=5216.9 to z_T=6216.9; overall top 6216.9
    sec6 = Sec(CL26, BL26, -1)
    xcl6, ybl6 = sec6.cl_x, sec6.bl_y
    xside6 = sec6.P(B2, 0)[0]
    xcoam6 = sec6.P(WIH, 0)[0]
    x_chainA = xside6 - 225.0
    zs = [0.0, HDB, GIRD_Z, D_MM]
    texts = ["700", "2400", "2030"]
    for i, t in enumerate(texts):
        z1, z2 = zs[i], zs[i + 1]
        p1 = (xside6 - 45.0, ybl6 + z1 * S)
        p2 = (xside6 - 45.0, ybl6 + z2 * S)
        V.dim_clone(doc, msp, src_v, p1, p2, (x_chainA, ybl6 + (z1 + z2) / 2.0 * S), t, 90,
                    text_mid=(x_chainA + 112.5, ybl6 + (z1 + z2) / 2.0 * S))
    # total moulded depth 5130 (BL -> deck at side z=5.13)
    V.dim_clone(doc, msp, src_v, (xside6 - 45, ybl6), (xside6 - 45, ybl6 + D_MM * S),
                (x_chainA - 360, ybl6 + D_MM / 2.0 * S), "5130", 90,
                text_mid=(x_chainA - 360 + 112.5, ybl6 + D_MM / 2.0 * S))
    # coaming height 1000 at coaming (z=5216.9 -> 6216.9)
    V.dim_clone(doc, msp, src_v, (xcoam6, ybl6 + COAM_BOT * S), (xcoam6, ybl6 + COAM_TOP * S),
                (xcoam6 + 250, ybl6 + COAM_STIFF * S), "1000", 90,
                text_mid=(xcoam6 + 250 + 112.5, ybl6 + COAM_STIFF * S))
    # overall top edge z_T = 6216.9 (BL -> coaming top)
    V.dim_clone(doc, msp, src_v, (xside6 - 45, ybl6), (xcoam6, ybl6 + COAM_TOP * S),
                (x_chainA - 600, ybl6 + COAM_TOP / 2.0 * S), "6216.9", 90,
                text_mid=(x_chainA - 600 + 112.5, ybl6 + COAM_TOP / 2.0 * S))
    # ---------------- #26 bottom chains: upper 6 x 617; lower 1850,1850,1220
    y_dim_u = ybl6 - 245.0
    y_dim_l = ybl6 - 520.0
    bnd_u = [i * LONG for i in range(7)]      # 0..3700
    for i in range(6):
        x1 = sec6.P(bnd_u[i], 0)[0]
        x2 = sec6.P(bnd_u[i + 1], 0)[0]
        xm = 0.5 * (x1 + x2)
        V.dim_clone(doc, msp, src_h, (x1, ybl6), (x2, ybl6), (xm, y_dim_u), "617", 0,
                    text_mid=(xm, y_dim_u - 112.5))
    bnd_l = [0.0, SPAN, WIH, B2]
    txt_l = ["1850", "1850", "1220"]
    for i in range(3):
        x1 = sec6.P(bnd_l[i], 0)[0]
        x2 = sec6.P(bnd_l[i + 1], 0)[0]
        xm = 0.5 * (x1 + x2)
        V.dim_clone(doc, msp, src_h, (x1, ybl6), (x2, ybl6), (xm, y_dim_l), txt_l[i], 0,
                    text_mid=(xm, y_dim_l - 112.5))
    return True


def build_midship(src_dxf: Path, dst_dxf: Path, targets: dict) -> dict:
    global _TV, _D2
    _TV = targets["V"]
    _D2 = targets["D2"]
    doc = ezdxf.readfile(str(src_dxf))
    msp = doc.modelspace()
    V.ensure_style(doc)
    src_h = doc.entitydb.get(DIM_H).copy()
    src_v = doc.entitydb.get(DIM_V).copy()
    deleted = clear_regions(doc, msp)
    print("deleted entities:", len(deleted))

    # ---------------- sections
    sec51 = Sec(CL51, BL51, -1)
    sec50 = Sec(CL50, BL50, 1)
    sec26 = Sec(CL26, BL26, -1)
    draw_section51(msp, sec51)
    draw_section50(msp, sec50)
    draw_section26(msp, sec26)
    bb = BB()
    draw_bb(msp, bb)

    # ---------------- labels: #51
    t275 = t_stack(_TV["side_long_girder"])
    t225_140 = t_stack(_TV["deck_strong_beam"])
    t225_120 = t_stack(_TV["bh_girder_cargo"])
    H_PAPER = 50.0

    def abs_label(px, py, text, target=None, elbow=None, h=128.0, layer="标注", align="center"):
        x, y = px * H_PAPER, py * H_PAPER
        e = V.mt(msp, x, y, text, h=h, layer=layer, align=align)
        if target is not None:
            tx, ty = target[0] * H_PAPER, target[1] * H_PAPER
            pts = [(tx, ty)]
            if elbow is not None:
                pts.append((elbow[0] * H_PAPER, elbow[1] * H_PAPER))
            att = (x, y + h * 0.62)
            pts.append(att)
            V.leader(msp, pts, layer=layer)
        return e

    # ---- #51 bottom schedule (paper mm; BL = 272 mm, rows below BL)
    abs_label(231.0, 266.5, "700×11", target=(225.2, 277.5))
    abs_label(195.5, 266.5, "700×10", target=(194.3, 277.5))
    abs_label(214.0, 266.5, "平板龙骨 11", target=(221.0, 272.8))
    abs_label(186.1, 261.5, "L110×70×7", target=(186.1, 273.0))
    abs_label(175.8, 256.5, "L125×80×7", target=(175.8, 282.0))
    abs_label(152.5, 256.5, _TV["wing_floor"], target=(152.7, 283.7))
    V.mt(msp, 150.0 * 50.0, 276.8 * 50.0, "R450", h=110.0, layer="标注", align="left")
    V.leader(msp, [(145.6 * 50.0, 274.4 * 50.0), (147.8 * 50.0, 276.8 * 50.0), (150.0 * 50.0, 276.8 * 50.0)], layer="标注")
    # ---- #51 hold labels (ordinary frame: NO Φ108×4 strut, NO solid floor/manhole!)
    label(msp, sec51, 2450, 4620, "L125×80×8", targets=[(3620, 4720)], elbows=[(3150, 4720)], h=122)
    label(msp, sec51, 2300, 4050, "L125×80×8", targets=[(4310, ZD4310 - 100)], elbows=[(3800, 4330)], h=122)
    label(msp, sec51, 1500, 3420, t275, targets=[(3560, 3100), (4720, 3100)],
          elbows=[(3150, 3230), (4150, 3230)], h=122)
    label(msp, sec51, 2850, 1280, "t=10", targets=[(3560, 840)], elbows=[(3150, 1050)], h=122)
    V.mt(msp, 209.0 * 50.0, 357.8 * 50.0, "f=200", h=122.0, layer="标注", align="right")
    V.leader(msp, [(220.2 * 50.0, 360.8 * 50.0), (214.0 * 50.0, 360.6 * 50.0), (209.0 * 50.0, 357.8 * 50.0)], layer="标注")
    label(msp, sec51, 2500, 4980, "甲板边板 1000×13", targets=[(4327, zdeck(4327) - 10)], elbows=[(3850, 5000)], h=112)
    label(msp, sec51, 2750, 4270, "舷顶列板 11（0.80m）", targets=[(4920, 4500)], elbows=[(4300, 4450)], h=112)
    label(msp, sec51, 4030, 5892, "1000×12", targets=[(3708, 5860)], elbows=[(3830, 5892)], h=110, align="right")
    label(msp, sec51, 4180, 5640, "FB120×12", targets=[(3780, 6211)], elbows=[(4000, 5980)], h=110, align="right")
    label(msp, sec51, 3350, 4640, "12", targets=[(3800, zdeck(3800) - 15)], elbows=[(3600, 4900)], h=110)
    label(msp, sec51, 900, 1080, "组合肋板肘板 t=10", targets=[(1660, 260)], elbows=[(1420, 820)], h=108)
    V.txt(msp, CL51, 270.2 * H_PAPER, "CL", 132, "0", "center")
    V.txt(msp, *sec51.P(B2 + 380, -40), "BL", 132, "基线", "center")

    # ---- #50 bottom schedule (paper mm; BL = 272 mm, rows below BL — zero leader crossing!)
    abs_label(284.2, 266.5, "700×11", target=(288.2, 277.5), elbow=(286.0, 270.0), align="right")
    abs_label(292.6, 266.5, "平板龙骨 11", target=(292.0, 272.8), align="center")
    abs_label(322.5, 266.5, "700×10", target=(318.9, 277.5))
    abs_label(303.4, 260.0, "人孔 380×500", target=(303.4, 277.8))
    abs_label(329.4, 261.5, "L110×70×7", target=(329.4, 273.0))
    abs_label(354.0, 261.5, _TV["wing_floor"], target=(360.5, 283.7))
    abs_label(338.5, 256.5, "L125×80×7", target=(338.5, 282.0))
    V.mt(msp, 354.0 * 50.0, 276.8 * 50.0, "R450", h=110.0, layer="标注", align="left")
    V.leader(msp, [(367.9 * 50.0, 274.4 * 50.0), (362.0 * 50.0, 276.8 * 50.0), (358.6 * 50.0, 276.8 * 50.0)], layer="标注")
    # ---- #50 hold labels
    abs_label(290.0, 354.0, t225_140, target=(360.5, 361.2), elbow=(326.0, 358.0), h=122, align="left")
    abs_label(290.0, 342.0, t275, target=(345.1, 355.0), elbow=(320.0, 349.0), h=122, align="left")
    abs_label(290.0, 331.0, t275, target=(347.3, 330.9), elbow=(326.0, 334.0), h=122, align="left")
    abs_label(290.0, 320.0, t275, target=(366.3, 330.9), elbow=(340.0, 325.0), h=122, align="left")
    abs_label(290.0, 309.0, "Φ108×4", target=(354.7, 330.9), elbow=(330.0, 317.0), h=122, align="left")
    abs_label(290.0, 298.5, "Φ60×4", target=(359.7, 326.2), elbow=(328.0, 308.0), h=122, align="left")
    # '12' sits strictly ABOVE 甲板边板 1000×13 (y=351.3) in open white space, zero oblique slash!
    V.mt(msp, 328.0 * 50.0, 360.8 * 50.0, "12", h=110.0, layer="标注", align="right")
    V.leader(msp, [(351.3 * 50.0, 358.7 * 50.0), (340.0 * 50.0, 360.8 * 50.0), (329.0 * 50.0, 360.8 * 50.0)], layer="标注")
    abs_label(297.0, 372.0, "f=200", target=(293.0, 368.3), elbow=(294.0, 370.0), h=122, align="left")
    V.mt(msp, 332.8 * 50.0, 351.3 * 50.0, "甲板边板 1000×13", h=112.0, layer="标注", align="right")
    V.leader(msp, [(354.0 * 50.0, 358.3 * 50.0), (338.0 * 50.0, 351.8 * 50.0), (332.8 * 50.0, 351.3 * 50.0)], layer="标注")
    V.mt(msp, 333.0 * 50.0, 343.5 * 50.0, "舷顶列板 11（0.80m）", h=112.0, layer="标注", align="right")
    V.leader(msp, [(370.0 * 50.0, 351.0 * 50.0), (350.0 * 50.0, 346.5 * 50.0), (333.0 * 50.0, 343.5 * 50.0)], layer="标注")
    V.mt(msp, 365.0 * 50.0, 295.8 * 50.0, "t=10", h=122.0, layer="标注", align="right")
    V.leader(msp, [(369.0 * 50.0, 293.2 * 50.0), (367.0 * 50.0, 294.6 * 50.0), (365.0 * 50.0, 295.8 * 50.0)], layer="标注")
    abs_label(359.8, 371.8, "1000×12", target=(349.9, 371.0), align="left", h=110)
    abs_label(359.8, 367.4, "FB120×12", target=(351.2, 375.4), align="left", h=110)
    label(msp, sec50, 1400, 1000, "实肋板 700×10", targets=[(1700, 300)], elbows=[(1560, 700)], h=110)
    V.txt(msp, CL50, 270.2 * H_PAPER, "CL", 132, "0", "center")
    V.txt(msp, *sec50.P(B2 + 380, -40), "BL", 132, "基线", "center")

    # ---------------- labels: #26 (paper mm; 1:60 => px = 225.17 - y/60, py = 63 + z/60)
    def plabel(px, py, text, h=110.0, align="left", layer="标注"):
        return V.mt(msp, px * 50.0, py * 50.0, text, h=h, layer=layer, align=align)

    def ldr(pts, layer="标注"):
        V.leader(msp, [(px * 50.0, py * 50.0) for px, py in pts], layer=layer)

    def wmm(text, h):
        if "\\S" in text:
            return 5.9
        base = text.replace("\\A1;T{\\H0.7x;", "").split(";")[0]
        return V.estimate_text_width(text, h, 0.72) / 50.0 * 0.96

    # central column in the wide gap (NO manholes & NO Φ108×4 in watertight #26!)
    plabel(185.0, 145.2, _TV["bh_stiff_cargo"], h=120)
    ldr([(184.06, 140.0), (180.5, 142.0), (185.0, 145.2)])
    ldr([(204.61, 140.0), (203.0, 141.5), (196.1, 145.2)])
    plabel(185.0, 136.0, t225_120, h=120)
    ldr([(200.17, 114.67), (194.0, 131.0), (190.9, 136.0)])
    plabel(185.0, 121.0, "水密实肋板 700×11", h=110)
    ldr([(199.83, 68.83), (200.5, 98.0), (201.5, 119.5)])
    # route longitudinal leaders to the LEFT of text so they never slash lower lines!
    plabel(185.5, 107.0, _TV["bottom_long"], h=110)
    ldr([(184.06, 64.0), (183.4, 90.0), (183.8, 107.0), (185.3, 107.0)])
    plabel(185.5, 97.0, _TV["inner_bottom_long"], h=110)
    ldr([(173.78, 73.0), (179.0, 88.0), (180.5, 97.0), (185.3, 97.0)])
    plabel(185.5, 86.5, "-10×100", h=108)
    ldr([(178.92, 70.0), (180.8, 86.5), (185.3, 86.5)])
    # girder labels in the narrow gaps
    plabel(217.0, 121.0, "700×11", h=110)
    ldr([(224.7, 68.83), (224.3, 100.0), (224.1, 121.0)])
    plabel(206.0, 104.0, "700×10", h=110)
    ldr([(194.33, 68.83), (203.0, 92.0), (206.0, 104.0)])
    plabel(208.0, 131.5, "t=7", h=110)
    ldr([(210.17, 131.0), (209.2, 131.3), (208.0, 131.5)])
    plabel(208.0, 92.0, "t=8", h=110)
    ldr([(210.17, 88.0), (209.0, 90.5), (208.0, 92.0)])
    # wing-tank strip labels (left of inner hull; NO Φ108×4, non-crossing leaders!)
    plabel(144.8, 131.0, t275, h=120)
    ldr([(147.75, 114.67), (146.2, 124.0), (144.8, 131.0)])
    ldr([(168.08, 114.67), (157.0, 127.0), (150.7, 131.0)])
    plabel(144.3, 94.0, _TV["wing_floor"], h=105)
    ldr([(152.67, 74.67), (148.5, 86.0), (147.2, 92.5)])
    plabel(144.0, 79.5, "舷舱横壁 t=8", h=105)
    ldr([(160.8, 83.8), (159.2, 79.5), (157.2, 79.5)])
    plabel(144.8, 143.0, "L110×70×6", h=105)
    ldr([(156.0, 139.67), (156.0, 143.0)])
    plabel(150.0, 67.5, "R450", h=105)
    ldr([(145.5, 65.4), (147.5, 66.8), (150.0, 67.5)])
    label(msp, sec26, 900, 5880, "f=200", targets=[(300, 5325)], elbows=[(1350, 5520)], h=122)
    V.txt(msp, CL26, 8680.0, "CL", 132, "0", "center")
    V.txt(msp, *sec26.P(B2 + 520, -60), "BL", 132, "基线", "center")
    # A / B section marks (clear of dimension figures)
    V.txt(msp, CL26 + 220, BL26 - 245, "A", 150, "文字", "center")
    V.leader(msp, [(CL26 + 600, BL26 - 245), (CL26 + 330, BL26 - 245)], layer="文字", color=3)
    V.txt(msp, 7675, BL26 - 900, "B", 150, "文字", "center")
    V.leader(msp, [(7675 - 500, BL26 - 900), (7675 - 200, BL26 - 900)], layer="文字", color=3)

    # ---------------- B-B labels
    zd_bb = zdeck(4310.0) - 15.0
    bcx, bcy = bb.P(90, zd_bb - 120)
    msp.add_circle((bcx, bcy), 430.0, dxfattribs={"layer": "标注"})
    V.txt(msp, *bb.P(150, 6160), "B-B", 360.0, "文字", "center")
    V.mt(msp, 3740.0, 7720.0, "Ⅴ", h=250.0, layer="文字层", align="right")
    V.mt(msp, 3740.0, 7420.0, "详见放大图", h=185.0, layer="文字层", align="right")
    V.line(msp, 3740.0 - 900.0, 7255.0, 3740.0, 7255.0, layer="文字层")
    V.line(msp, 3870.0, 7300.0, 3740.0, 7255.0, layer="文字层")
    V.mt(msp, *bb.P(1350, 3080), "L90×56×6", h=118.0, layer="标注", align="left")
    V.leader(msp, [bb.P(90, 2700), bb.P(420, 2700), bb.P(1350, 3080)], layer="标注")
    V.mt(msp, *bb.P(1350, 3600), "t=10", h=118.0, layer="标注", align="left")
    V.leader(msp, [bb.P(210, 3300), bb.P(650, 3300), bb.P(1350, 3600)], layer="标注")
    V.mt(msp, 3650.0, 6770.0, t225_120, h=118.0, layer="标注", align="right")
    V.leader(msp, [bb.P(45, zd_bb - 225), bb.P(700, 4650), (3650.0, 6770.0)], layer="标注")

    # ---------------- callouts I/II/III/IV
    def callout(sec, cy, cz, num, side, r=360.0, x_text=None):
        cx, cyy = sec.P(cy, cz)
        msp.add_circle((cx, cyy), r, dxfattribs={"layer": "标注"})
        wtxt = V.estimate_text_width("详见放大图", 190.0, 0.72) * 1.17
        align = "right" if side < 0 else "left"
        x_end = x_text * 50.0 if x_text is not None else cx + side * (r + 330.0)
        y_txt = cyy + 150.0
        V.mt(msp, x_end, y_txt, "详见放大图", h=190.0, layer="文字层", align=align)
        V.mt(msp, x_end, y_txt + 390.0, num, h=250.0, layer="文字层", align=align)
        y_ul = y_txt - 145.0
        if side < 0:
            xa, xb = x_end - wtxt, x_end
        else:
            xa, xb = x_end, x_end + wtxt
        V.line(msp, xa, y_ul, xb, y_ul, layer="文字层")
        dx, dy = x_end - cx, y_ul - cyy
        Ld = math.hypot(dx, dy)
        px, py = cx + r * dx / Ld, cyy + r * dy / Ld
        V.line(msp, px, py, x_end, y_ul, layer="文字层")
    callout(sec51, 4820, 5050, "Ⅰ", -1)
    callout(sec51, 4800, 3100, "Ⅲ", -1)
    callout(sec50, 3780, 5340, "Ⅱ", +1, x_text=375.5)
    callout(sec50, 4820, 3100, "Ⅳ", +1)

    # ---------------- details / top right / dims
    flog = fix_details(doc, msp, src_v, src_h)
    tlog = fix_topright(doc, msp)
    add_dims(msp, doc, src_v, src_h)

    # ---------------- cleanup
    V.remove_other_layouts(doc)
    removed = V.purge_unused_blocks(doc)
    V.save_doc(doc, Path(dst_dxf))
    return {
        "deleted": len(deleted), "detail_fixes": flog, "topright": tlog, "blocks_removed": removed,
        "scale": "1:60 exact (real mm x 50/60 model units; plot 1=50)",
        "anchors": {"51": [CL51, BL51], "50": [CL50, BL50], "26": [CL26, BL26]},
    }
