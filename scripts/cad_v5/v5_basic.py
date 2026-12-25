# -*- coding: utf-8 -*-
"""v5 basic structure drawing: targeted P0 edits on the v4 base
(single continuous hatch 7400x29500 R900 + corner inserts t=18, fore/aft
single-skin spec rows, Fr46 non-watertight wash bulkhead, bottom bar spacing,
title-block placeholder cleanup).  Frozen files untouched.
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

H_CL = 25530.7
HX0, HX1 = 19799.9, 50999.9          # Fr26 .. Fr78 (31200 = 52 x 600)
HY0, HY1 = 21830.7, 29230.7          # 7400 wide (half 3700)
HR = 900.0

# strip between the two old hatches (about Fr52): delete completely
STRIP_DELETE = ["66E1A", "66E1B", "66E1C", "66E1D", "66E1E", "66E1F",
                "66F34", "66F35", "66F36", "66F6E", "66F6F", "66F70",
                "66F8D", "66F8E", "66F8F", "66F90", "66F91", "66F92",
                "66F93", "66F94", "66F95"]

FOREAFT_DELETE = ["6787B", "6787E", "67879", "6787A", "6787C", "6787D",     # aft single-skin inner-hull rows
                  "67862", "67865", "6785F", "67860", "67863", "67864"]     # bow single-skin inner-hull rows

# Residual template 500/1000 box in profile cargo hold (keep 638F1/638F2 coaming vertical stiffeners!)
PROFILE_RESIDUAL_BOX = ["647C0", "647C1", "647C2", "647C3", "647C4", "647C5", "67A77", "67A8F"]

# Residual template fake '617' dimensions at Fr78 deck (actual spacing ~829.8 mm, transverse deck!)
FAKE_617_DIMS = ["678A9", "678D1", "678E7", "678FD", "67913"]

# Residual template engine-room shaft centerlines at y=+-2800 (true twin-screw is y=+-2450)
OLD_SHAFT_CL = ["6710C", "6710D"]

# Stern propeller handles in profile view (shown dashed with twin-screw note)
STERN_PROP_HANDLES = ["637FC", "637FD", "637FF", "63800", "63801", "63802", "63803",
                      "6380A", "6380B", "6380C", "6380D"]

def _find_text_by_prefix(msp, prefix, layer="文字"):
    for e in msp:
        if e.dxftype() == "TEXT" and e.dxf.layer == layer and e.dxf.text.strip().startswith(prefix):
            return e
    return None


def _resolve_cargo_bot_longs(msp):
    """Match cargo bottom-plan longitudinal lines semantically (+-617/+-1233/+-2467/+-3083)."""
    cl_bot = 12945.2
    targets_d = (616.7, 1233.3, 2466.7, 3083.3)
    handles = set()
    for e in msp:
        if e.dxftype() != "LINE" or e.dxf.layer != "细双点":
            continue
        x1, y1 = float(e.dxf.start.x), float(e.dxf.start.y)
        x2, y2 = float(e.dxf.end.x), float(e.dxf.end.y)
        if abs(y1 - y2) > 1.0:
            continue
        lo, hi = sorted((x1, x2))
        if lo < 19790.0 or hi > 51010.0 or (hi - lo) < 25000.0:
            continue
        if any(abs(abs(y1 - cl_bot) - d) < 5.0 for d in targets_d):
            handles.add(e.dxf.handle)
    return handles


def arc_quadrant(msp, c, r, a0, a1, layer="细实线"):
    return msp.add_arc((float(c[0]), float(c[1])), float(r), float(a0), float(a1),
                       dxfattribs={"layer": layer})


def edit_basic(doc, msp):
    log = {}
    by_handle = {e.dxf.handle: e for e in msp}

    # ------------------------------------------------------------------ hatch
    # 1) delete the middle strip (hatch end beams & corner arcs of the split hatch)
    miss = [h for h in STRIP_DELETE if h not in doc.entitydb]
    for h in STRIP_DELETE:
        e = doc.entitydb.get(h)
        if e is not None:
            msp.delete_entity(e)
    log["strip_deleted"] = len(STRIP_DELETE)
    log["strip_missing"] = miss
    # re-add the three frames (Fr52/53/54) as split side-strip beams (600 spacing kept)
    for x in (35399.9, 35999.9, 36599.9):
        for yy0, yy1 in ((20130.7, 21830.7), (29230.7, 30930.7)):
            eb = V.line(msp, x, yy0, x, yy1, layer="粗双点")
            eb.dxf.ltscale = 60.0

    # 2) narrow the opening to 7400 wide (y 21830.7..29230.7) and move corner arcs
    def set_line_y(h, y):
        e = doc.entitydb.get(h)
        e.dxf.start = (20699.9, y, 0.0)
        e.dxf.end = (50099.9, y, 0.0)

    set_line_y("66D8E", HY1)
    set_line_y("66DBE", HY0)
    for h, dx, oldy, newy in (("66D95", 50099.9, 28780.7, 28330.7), ("66D97", 20699.9, 28780.7, 28330.7),
                              ("66DC0", 50099.9, 22280.7, 22730.7), ("66DC1", 20699.9, 22280.7, 22730.7)):
        e = doc.entitydb.get(h)
        e.dxf.center = (dx, newy, 0.0)
    # hatch end vertical lines shortened to tangent points (+-150 like template)
    for h in ("66D96", "66D94"):
        e = doc.entitydb.get(h)
        x = e.dxf.start[0]
        e.dxf.start = (x, 22580.7, 0.0)
        e.dxf.end = (x, 28480.7, 0.0)
    # diagonals: from corner arc centre to opposite corner arc centre
    e = doc.entitydb.get("66C7B")
    e.dxf.start = (20699.9, 28330.7, 0.0)
    e.dxf.end = (50099.9, 22730.7, 0.0)
    e = doc.entitydb.get("66C7C")
    e.dxf.start = (50099.9, 28330.7, 0.0)
    e.dxf.end = (20699.9, 22730.7, 0.0)

    # 3) extend all transverse deck beams (粗双点) in the side strips to the new hatch edge
    n_ext = 0
    for e in msp:
        if e.dxftype() != "LINE" or e.dxf.layer != "粗双点":
            continue
        x1, y1 = e.dxf.start[0], e.dxf.start[1]
        x2, y2 = e.dxf.end[0], e.dxf.end[1]
        if abs(x1 - x2) > 2.0 or not (19800.0 <= x1 <= 51200.0):
            continue
        ylo, yhi = min(y1, y2), max(y1, y2)
        if abs(yhi - 21380.7) < 3.0 and 20000.0 <= ylo <= 20150.0:
            if y1 > y2:
                e.dxf.start = (x1, HY0, 0.0)
            else:
                e.dxf.end = (x2, HY0, 0.0)
            n_ext += 1
        elif abs(ylo - 29680.7) < 3.0 and 30800.0 <= yhi <= 31000.0:
            if y1 < y2:
                e.dxf.start = (x1, HY1, 0.0)
            else:
                e.dxf.end = (x2, HY1, 0.0)
            n_ext += 1
    log["beams_extended"] = n_ext

    # 4) four hatch corner insert plates t=18: quarter annulus R900->R1350
    corners = [(20699.9, 28330.7, 90, 180), (50099.9, 28330.7, 0, 90),
               (50099.9, 22730.7, 270, 360), (20699.9, 22730.7, 180, 270)]
    R1, R2 = 1350.0, 900.0
    for cx, cy, a0, a1 in corners:
        arc_quadrant(msp, (cx, cy), R1, a0, a1, "细实线")
        for ang in (a0, a1):
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            V.line(msp, cx + R2 * ca, cy + R2 * sa, cx + R1 * ca, cy + R1 * sa, layer="细实线")
    log["corner_plates"] = 4

    # 5) hatch labels: 7400x29500 / R900 + corner notes (zero overlap!)
    e = doc.entitydb.get("66D72")
    if e is not None:
        V.set_mtext(e, "R900")
        e.dxf.insert = (41450.0, 26420.0, 0.0)
    # R900 leader at top-left corner + 角隅加厚板 t=18 note inside hatch left part
    V.mt(msp, 21150.0, 28650.0, "R900", h=240.0, layer="标注", align="left")
    V.leader(msp, [(20063.5, 28967.0), (20600.0, 28780.0), (21150.0, 28650.0)], layer="标注")
    corner_txt = f"角隅加厚板 t={_TV['t_corner']}（4 块）"
    V.mt(msp, 20950.0, 25900.0, corner_txt, h=240.0, layer="标注", align="left")
    V.leader(msp, [(19745.3, 29285.3), (20250.0, 27550.0), (20950.0, 25900.0)], layer="标注")
    # second R900 leader at bottom-right corner
    V.mt(msp, 49450.0, 23950.0, "R900", h=240.0, layer="标注", align="left")
    V.leader(msp, [(50736.3, 21994.3), (50150.0, 23350.0), (49450.0, 23950.0)], layer="标注")
    log["hatch_labels"] = ["R900（4 处）", corner_txt]

    # 5b) delete residual template 500/1000 profile box, fake 617 deck dims, old +-2800 shaft CLs
    resid_deleted = []
    for h in PROFILE_RESIDUAL_BOX + FAKE_617_DIMS + OLD_SHAFT_CL:
        e = doc.entitydb.get(h)
        if e is not None:
            msp.delete_entity(e)
            resid_deleted.append(h)
    log["residual_deleted"] = resid_deleted

    # 5c) eliminate the remaining slight text overlaps in cargo/deck tables
    nudges = []
    # Trim trailing spaces on 内舷板 (677C7) and widen gap around t=11/10/11 (677C6)
    e_ih = doc.entitydb.get("677C7")
    if e_ih is not None:
        e_ih.dxf.text = "内舷板"
    for h, dx in (("677C6", 120.0), ("677CC", 360.0), ("677CD", 360.0), ("6781A", 360.0), ("67810", 360.0)):
        e = doc.entitydb.get(h)
        if e is not None:
            ins = e.dxf.insert
            nx = float(ins[0]) + dx
            if e.dxftype() == "TEXT":
                e.set_placement((nx, float(ins[1])), align=TextEntityAlignment.MIDDLE_LEFT)
            else:
                e.dxf.insert = (nx, float(ins[1]), float(ins[2]))
            nudges.append({"handle": h, "dx": dx})
    log["overlap_nudges"] = nudges

    # --------------------------------------------------- fore/aft spec tables
    for h in FOREAFT_DELETE:
        e = doc.entitydb.get(h)
        if e is not None:
            msp.delete_entity(e)
    # bow single-skin rows corrected per CCS table 8-2
    e = doc.entitydb.get("6785B")
    if e is not None:
        V.set_text(e, "普通肋骨")
    e = doc.entitydb.get("6785D")
    if e is not None:
        V.set_mtext(e, _TV["fore_frame"])           # L125×125×10
        e.dxf.insert = (55520.0, e.dxf.insert[1], 0.0)
    e = doc.entitydb.get("677B4")
    if e is not None:
        V.set_text(e, "首强肋骨/舷侧纵桁")
    e = doc.entitydb.get("679AE")
    if e is not None:
        V.set_mtext(e, t_stack(_TV["fore_strong_frame"]))
        e.dxf.insert = (60600.0, e.dxf.insert[1], 0.0)
    log["foreaft_deleted"] = len(FOREAFT_DELETE)
    log["bow_specs"] = {"frame": _TV["fore_frame"], "strong_frame": _TV["fore_strong_frame"]}

    # ------------------------------------------------- calc-book alignment notes
    # Move top-left 5 notes up to clear the rebuilt two-tier deckhouse (roof y=44190, frame top y=46720)
    # Note: TEXT entities have valign=2 (MIDDLE_LEFT), so set_placement moves BOTH insert and align_point!
    note_ys = [46240.0, 45870.0, 45500.0, 45130.0, 44760.0]
    top_pfxs = ("注：1.", "2. 全船板厚", "3. 货舱区双层底", "4. 双层底高")
    top_notes = {}
    for pfx, ny in zip(top_pfxs, note_ys[:4]):
        e = _find_text_by_prefix(msp, pfx)
        if e is None:
            raise RuntimeError(f"basic top note missing prefix={pfx!r}")
        e.dxf.height = 152.0
        e.set_placement((7360.0, ny), align=TextEntityAlignment.MIDDLE_LEFT)
        top_notes[pfx] = e
    V.set_text(top_notes["4. 双层底高"],
               "4. 双层底高 700 mm；舷侧纵桁/内舷水平桁 BL+3100 mm；主甲板（强力甲板 t=12）BL+5130 mm；"
               "舱口围板高 1000 mm（底 z=5216.9、顶缘 z=6216.9，y=±3.70 m）；梁拱 f=200 mm（R=60.62 m）；"
               "货舱口 7400×29500 R900（角隅加厚板 t=18）。")
    right_updates = {
        "舱口围板": ("舱口围板 1000×12（顶面板 FB120×12，水平扶强材 FB120×5@500，垂直桁 T120×10/100×10@1800）；"
                    "舱口端横梁 T400×8/140×8；甲板强横梁 T225×8/140×8；普通甲板横梁 L125×80×8。"),
        "舱壁扶强材": ("舱壁扶强材 L110×70×6（货舱 L90×56×6、防撞 L110×70×8）；垂/水平桁 T375×8/120×8"
                      "（货舱 T225×8/120×8、防撞 T350×8/120×12）；舷舱横壁扶强材 L110×70×6；水平撑 Φ108×4；"
                      "斜撑 Φ60×4；首柱钢管 Φ114×8.5；Fr46 舷舱非水密制荡舱壁 t=5（开孔率 7.07%）。"),
        "首部肋骨": ("首部普通肋骨 L125×125×10；首强肋骨/舷侧纵桁 T325×10/100×10；甲板边板 1000×13、角隅板 18；"
                    "机舱实肋板 T700×10/100×10@500；中内龙骨 FB150×10；旁内龙骨 y=±2450；主机基座 h=800"
                    "（面板 16/腹板 11/隔板 8.5）；机舱支柱 Φ168×7。"),
        "货舱双层底：": ("货舱双层底：实肋板 700×10 @1800（水密 11，Fr26/38/54/66/78）；中桁材 700×11；"
                       "旁桁材 700×10（y=±1.85 m）；船底纵骨 L110×70×7；内底纵骨 L125×80×7（每舷 4 根 @617）；"
                       "舷舱实肋板 350×12+FB100×12；舷舱水密横舱壁 t=8（Fr26/38/54/66/78）。"),
    }
    for pfx, new_txt in right_updates.items():
        e = _find_text_by_prefix(msp, pfx)
        if e is None:
            raise RuntimeError(f"basic right note missing prefix={pfx!r}")
        V.set_text(e, new_txt)
    V.txt(msp, 7360.0, note_ys[4],
          "5. 舷顶列板不兼作护舷材，另设护舷材；舵托骨材 T275×10/80×8；尾轴出口处船底板局部加厚 t=12；"
          "尾轴架穿过处外板 t=15。", 152.0, layer="文字", align="left", wf=0.72)
    V.txt(msp, 37600.0, 44160.0,
          "机舱：船底板 t=10；机舱甲板横梁 L110×70×6（@500）；主机基座 h=800（Ne=440 kW×2）；"
          "机舱支柱 Φ168×7（Fr14，y=±2.45 m，共 2 根）；中内龙骨 FB150×10、旁内龙骨 y=±2.45 m。",
          168.0, layer="文字", align="left", wf=0.72)
    V.txt(msp, 37600.0, 43792.0,
          "甲板室（不参与总纵弯曲）：一层围壁/起居甲板 t=4，L50×32×4/L90×56×5/L70×45×5/L110×70×7；"
          "二层围壁 t=4、顶篷 t=3.5，L56×36×4/L90×56×6/L50×32×4/L75×50×5/L70×45×5。",
          168.0, layer="文字", align="left", wf=0.72)
    # component-level gaps found by full 105-item structure_components_2026.json sweep
    V.txt(msp, 37600.0, 43424.0,
          "舷舱横壁板 t=8、扶强材 L110×70×6，水平桁 T275×8/140×8（BL+3100）；"
          "Fr46 制荡舱壁扶强材 L90×56×5@600，开孔 d=180@600×600（开孔率 7.07%）。",
          168.0, layer="文字", align="left", wf=0.72)
    V.txt(msp, 37600.0, 43056.0,
          "货舱长 31.2 m（Fr26~Fr78，52×600）；舱口端部横向围板 t=12；机舱旁内龙骨 y=±2450（同实肋板）。",
          168.0, layer="文字", align="left", wf=0.72)
    V.txt(msp, 37600.0, 42688.0,
          "甲板室按计算书 §8.16（§2.16.1.1）：一层 10.0×6.40×2.15 m（Fr3~Fr23，Nt=1）；"
          "二层驾驶室 6.00×5.00×2.45 m（Nt=0）；不参与总纵弯曲。",
          168.0, layer="文字", align="left", wf=0.72)
    log["notes_calc_aligned"] = True
    log["component_gap_notes"] = ["舷舱横壁板/扶强材/水平桁 BL+3100", "Fr46 扶强材 L90×56×5@600 + 开孔 d=180@600×600", "货舱长 31.2 m（Fr26~Fr78，52×600）", "舱口横向围板 t=12", "旁内龙骨同实肋板"]

    # align table wording with CCS 2026 calc book (舷顶列板, not 舷侧顶列板)
    renamed = []
    for e in msp:
        if e.dxftype() == "TEXT" and e.dxf.text.strip() == "舷侧顶列板":
            V.set_text(e, "舷顶列板")
            renamed.append(e.dxf.handle)
    log["table_label_terms"] = {"舷侧顶列板->舷顶列板": renamed}

    # -------------------------------------------------------- bottom bar text
    for h in ("6784B", "67835"):
        e = doc.entitydb.get(h)
        if e is not None:
            V.set_mtext(e, t_stack(_TV["eng_floor"]))
            e.dxf.insert = (e.dxf.insert[0], e.dxf.insert[1], 0.0)
    # separate '@500' text
    for h, dx in (("6784B", 1010.0), ("67835", 1010.0)):
        e = doc.entitydb.get(h)
        if e is None:
            continue
        x, y = e.dxf.insert[0] + dx, e.dxf.insert[1] - 250.0
        V.txt(msp, x, y, "@" + _TV["s_er"], 250.0, layer="文字层", align="left", wf=0.72)
    log["bottom_bar"] = "split stacked T and @500"

    # ----------------------------------------------------- title block cleanup (semantic)
    for e in list(msp):
        if e.dxftype() == "TEXT":
            x, y = float(e.dxf.insert[0]), float(e.dxf.insert[1])
            if x > 50000.0 and y < 7000.0 and e.dxf.text.strip() in ("船海1班", "指导教师"):
                msp.delete_entity(e)
    log["titleblock_cleared"] = ["船海1班", "指导教师"]

    # ------------------------------------------------ outer shell half breadth 5400 -> 4920
    # and bottom-plan inner hull 4150 -> 3700 (exact alignment with main deck & midship!)
    log["outer_half_breadth"] = fix_outer_half_breadth(msp)
    # ------------------------------------------------ add cargo bottom side girders y=±1850
    cl_bot = 12945.2
    sg_handles = []
    for sgn in (-1.0, 1.0):
        es = V.line(msp, 19799.9, cl_bot + sgn * 1850.0, 50999.9, cl_bot + sgn * 1850.0, layer="粗单点")
        es.dxf.ltscale = 50.0
        sg_handles.append(es.dxf.handle)
    log["bottom_side_girders_1850"] = sg_handles
    # ------------------------------------------------ Fr46 wing-tank ONLY wash bulkhead
    # Added AFTER fix_outer_half_breadth so bottom-plan wing bounds stay EXACTLY +-3700..+-4920!
    X46 = 31799.9

    def hidden(x1, y1, x2, y2):
        e = V.line(msp, x1, y1, x2, y2, layer="细双点")
        e.dxf.ltscale = 30.0
        return e

    note = "Fr46 舷舱非水密制荡舱壁 t=5（开孔率 7.07%）"
    # profile view: vertical hidden line from inner bottom (BL+700) to deck (BL+5130)
    hidden(X46, 34436.3, X46, 38866.3)
    V.mt(msp, 32400.0, 35850.0, note, h=240.0, layer="标注", align="left")
    V.leader(msp, [(X46, 36600.0), (32080.0, 36000.0), (32380.0, 35850.0)], layer="标注")
    # deck plan: ONLY in left/right wing tanks (NEVER across the cargo hatch!)
    hidden(X46, 29230.7, X46, 30450.7)
    hidden(X46, 20610.7, X46, 21830.7)
    V.mt(msp, 32300.0, 28620.0, note, h=220.0, layer="标注", align="left")
    V.leader(msp, [(X46, 29840.0), (32020.0, 29050.0), (32280.0, 28620.0)], layer="标注")
    # bottom plan: ONLY in left/right wing tanks (+-3700..+-4920, NEVER across cargo hold!)
    hidden(X46, cl_bot + 3700.0, X46, cl_bot + 4920.0)
    hidden(X46, cl_bot - 4920.0, X46, cl_bot - 3700.0)
    V.mt(msp, 32100.0, 18680.0, note, h=200.0, layer="标注", align="left")
    V.leader(msp, [(X46, cl_bot + 4920.0), (31900.0, 18420.0), (32080.0, 18680.0)], layer="标注")
    log["fr46"] = {"x": X46, "note": note, "wing_only": True}
    # ------------------------------------------------ profile double bottom 600 -> 700
    log["profile_db_height"] = fix_profile_double_bottom_height(msp)
    # ------------------------------------------------ profile cargo deck 5050->5130 & coaming 1000
    log["profile_deck_coaming"] = fix_profile_deck_coaming_height(msp)
    # ------------------------------------------------ longitudinal ends per GA truth (LOA 58.8)
    log["longitudinal_ends"] = fix_longitudinal_ends(msp)
    # ------------------------------------------------ rebuild 2-tier deckhouse per calc §8.16
    # Executed AFTER longitudinal_ends so deckhouse coordinates stay exact!
    log["deckhouse_rebuild"] = rebuild_deckhouse_profile(doc, msp)
    # ------------------------------------------------ stern twin-screw dashed projection
    log["stern_prop_dashed"] = mark_stern_twin_screw(doc, msp)
    return log


def fix_outer_half_breadth(msp):
    """Per-view width mapping:
    - Main deck (cy=25530.7): C1 quadratic 3700..5400 -> 3700..4920 (hatch/inner hull fixed at +-3700).
    - Bottom plan (cy=12945.2): keep cargo longitudinal lines (|dy|<=3350, incl. +-617/+-1233/+-2467/+-3083)
      untouched; piecewise linear 3350..4150 -> 3350..3700 and 4150..5400 -> 3700..4920 so the
      inner-hull longitudinal bulkheads snap EXACTLY to +-3700.0 (wing tank = 1220.0 mm), aligned with deck!
    """
    from ezdxf import bbox as ezbbox
    layers = {"粗实线", "细实线", "粗单点", "粗双点", "细双点", "细虚线", "粗虚线", "肋骨线", "中心线"}
    bands = (("主甲板", 25530.7, 19000.0, 32000.0), ("舱底图", 12945.2, 6000.0, 19500.0))
    INS, OLD_HW, NEW_HW = 3700.0, 5400.0, 4920.0
    U = OLD_HW - INS
    b = -(OLD_HW - NEW_HW) / (U * U)
    BOT_KEEP, BOT_OLD_IH = 3350.0, 4150.0

    def fmap(y, cy, bname):
        dy = float(y) - cy
        ad = abs(dy)
        if bname == "主甲板":
            if ad <= INS + 0.01 or ad > OLD_HW + 5.0:
                return float(y)
            u = min(ad - INS, U)
            return cy + math.copysign(INS + u + b * u * u, dy)
        # 舱底图: piecewise linear mapping to align inner hull +-4150 -> +-3700 and shell +-5400 -> +-4920
        if ad <= BOT_KEEP + 0.01 or ad > OLD_HW + 5.0:
            return float(y)
        if ad <= BOT_OLD_IH:
            new_ad = BOT_KEEP + (ad - BOT_KEEP) * (INS - BOT_KEEP) / (BOT_OLD_IH - BOT_KEEP)
        else:
            u = min(ad - BOT_OLD_IH, OLD_HW - BOT_OLD_IH)
            new_ad = INS + u * (NEW_HW - INS) / (OLD_HW - BOT_OLD_IH)
        return cy + math.copysign(new_ad, dy)

    cargo_bot_longs = _resolve_cargo_bot_longs(msp)
    stats = {"主甲板": {}, "舱底图": {}}
    skipped_partial = 0
    for e in list(msp):
        if e.dxf.layer not in layers or e.dxf.handle in cargo_bot_longs:
            continue
        t = e.dxftype()
        if t not in ("LINE", "LWPOLYLINE", "SPLINE"):
            continue
        bb = ezbbox.extents([e])
        if not bb.has_data:
            continue
        bname = cy = None
        for nm, c, ylo, yhi in bands:
            if ylo <= bb.extmin.y and bb.extmax.y <= yhi:
                bname, cy = nm, c
                break
        if cy is None:
            continue
        thresh = INS + 2.0 if bname == "主甲板" else BOT_KEEP + 2.0
        if max(abs(bb.extmin.y - cy), abs(bb.extmax.y - cy)) <= thresh:
            continue
        if bb.extmin.x < 4000.0 or bb.extmax.x > 65000.0:
            continue
        if max(abs(bb.extmin.y - cy), abs(bb.extmax.y - cy)) > OLD_HW + 5.0:
            skipped_partial += 1
            continue
        changed = False
        if t == "LINE":
            sy, ey = float(e.dxf.start.y), float(e.dxf.end.y)
            ny1, ny2 = fmap(sy, cy, bname), fmap(ey, cy, bname)
            if abs(ny1 - sy) > 1e-6 or abs(ny2 - ey) > 1e-6:
                e.dxf.start = (float(e.dxf.start.x), ny1, float(e.dxf.start.z))
                e.dxf.end = (float(e.dxf.end.x), ny2, float(e.dxf.end.z))
                changed = True
        elif t == "LWPOLYLINE":
            pts = list(e.get_points("xyseb"))
            new = []
            for p in pts:
                ny = fmap(p[1], cy, bname)
                if abs(ny - p[1]) > 1e-6:
                    changed = True
                new.append((p[0], ny, p[2], p[3], p[4]))
            if changed:
                e.set_points(new, format="xyseb")
        elif t == "SPLINE":
            cps = list(e.control_points)
            new = []
            for p in cps:
                ny = fmap(p[1], cy, bname)
                if abs(ny - p[1]) > 1e-6:
                    changed = True
                new.append((float(p[0]), ny, float(p[2])))
            if changed:
                e.control_points = new
        if changed:
            stats[bname][t] = stats[bname].get(t, 0) + 1
    # annotation extension lines that terminated on the old ±5400 shell boundary
    ext_fixed = []
    for e in list(msp):
        if e.dxftype() != "LINE":
            continue
        sx, ex = float(e.dxf.start.x), float(e.dxf.end.x)
        sy, ey = float(e.dxf.start.y), float(e.dxf.end.y)
        if abs(sx - ex) > 0.5:
            continue
        if not ((abs(sx - 52199.9) < 0.6) or (abs(sx - 18599.9) < 0.6)):
            continue
        lo, hi = sorted((sy, ey))
        new_hi = None
        if abs(hi - 20130.8) < 1.0 and lo > 18500.0:
            new_hi = round(25530.7 - NEW_HW, 1)      # deck outer shell
        elif abs(hi - 7545.2) < 1.0 and lo < 7000.0:
            new_hi = round(12945.2 - NEW_HW, 1)      # bottom outer shell
        if new_hi is not None:
            if sy > ey:
                e.dxf.start = (sx, new_hi, float(e.dxf.start.z))
            else:
                e.dxf.end = (sx, new_hi, float(e.dxf.end.z))
            ext_fixed.append({"handle": e.dxf.handle, "x": round(sx, 1), "old_y": hi, "new_y": new_hi})
    return {"old_half_mm": OLD_HW, "new_half_mm": NEW_HW, "inner_hull_mm": INS,
            "mapping": "deck: C1 quadratic 3700..5400->3700..4920; bottom: piecewise linear 3350..4150->3350..3700, 4150..5400->3700..4920",
            "deck_outer_y": [round(25530.7 - NEW_HW, 1), round(25530.7 + NEW_HW, 1)],
            "bottom_outer_y": [round(12945.2 - NEW_HW, 1), round(12945.2 + NEW_HW, 1)],
            "bottom_inner_hull_y": [round(12945.2 - INS, 1), round(12945.2 + INS, 1)],
            "entities": stats, "skipped_partial_band": skipped_partial,
            "extension_lines_snapped": ext_fixed}


def fix_profile_double_bottom_height(msp):
    """Raise template old-ship cargo double bottom 600 -> design 700 mm in the
    basic-sheet longitudinal profile only (x 18600..52200; the coupled fore-end
    length/frame-grid legacy stays documented in audit).  Points in the bottom
    band scale about BL (y=33736.3) by 7/6; inner bottom lines become
    y=34424.6/34448.0 (mean 34436.3 = BL+700), floor symbols reach 34436.9.
    """
    from ezdxf import bbox as ezbbox
    base = 33736.3
    old_hi = 34410.0
    factor = 7.0 / 6.0
    def gy(y):
        y = float(y)
        return base + (y - base) * factor if (base + 0.01 < y <= old_hi) else y
    stats = {"LINE": 0, "LWPOLYLINE": 0, "SPLINE": 0, "ARC": 0}
    changed_pts = 0
    for e in list(msp):
        t = e.dxftype()
        if t not in ("LINE", "LWPOLYLINE", "SPLINE", "ARC"):
            continue
        if e.dxf.layer not in ("粗实线", "细实线", "细双点", "粗双点"):
            continue
        bb = ezbbox.extents([e])
        if not bb.has_data:
            continue
        if not (bb.extmax.x >= 18590.0 and bb.extmin.x <= 52210.0
                and bb.extmin.y <= old_hi + 20.0 and bb.extmax.y >= base - 5.0):
            continue
        changed = False
        if t == "LINE":
            pts = []
            for p in (e.dxf.start, e.dxf.end):
                x, y, z = float(p[0]), float(p[1]), float(p[2])
                ny = gy(y) if 18590.0 <= x <= 52210.0 else y
                if abs(ny - y) > 1e-6:
                    changed = True
                    changed_pts += 1
                pts.append((x, ny, z))
            if changed:
                e.dxf.start, e.dxf.end = pts
                stats["LINE"] += 1
        elif t == "LWPOLYLINE":
            raw = list(e.get_points("xyseb"))
            new = []
            for p in raw:
                x, y = float(p[0]), float(p[1])
                ny = gy(y) if 18590.0 <= x <= 52210.0 else y
                if abs(ny - y) > 1e-6:
                    changed = True
                    changed_pts += 1
                new.append((x, ny, p[2], p[3], p[4]))
            if changed:
                e.set_points(new, format="xyseb")
                stats["LWPOLYLINE"] += 1
        elif t == "SPLINE":
            cps = []
            for p in e.control_points:
                x, y = float(p[0]), float(p[1])
                ny = gy(y) if 18590.0 <= x <= 52210.0 else y
                if abs(ny - y) > 1e-6:
                    changed = True
                    changed_pts += 1
                cps.append((x, ny, float(p[2])))
            if changed:
                e.control_points = cps
                stats["SPLINE"] += 1
        elif t == "ARC":
            cx, cy = float(e.dxf.center.x), float(e.dxf.center.y)
            if 18590.0 <= cx <= 52210.0 and base < cy <= old_hi:
                ny = gy(cy)
                if abs(ny - cy) > 1e-6:
                    e.dxf.center = (cx, ny, float(e.dxf.center.z))
                    changed = True
                    changed_pts += 1
            if changed:
                stats["ARC"] += 1
    return {"baseline_y_mm": base, "old_h_mm": 600.0, "new_h_mm": 700.0,
            "mapping": "y' = BL + (y-BL)*7/6 for points inside x 18600..52200 and BL<y<=34410",
            "inner_bottom_lines_y_mm": [round(gy(34326.3), 1), round(gy(34346.3), 1)],
            "floor_top_y_mm": round(gy(34336.8), 1),
            "entities": stats, "changed_points": changed_pts}


def fix_profile_deck_coaming_height(msp):
    """Align cargo-zone profile deck (5050->5130 mm) and coaming (5580->5716.9, 6110->6216.9 mm)
    to CCS 2026 calculation book values."""
    base = 33736.3

    def gz(z):
        if z < 5040.0 or z > 6600.0:
            return z
        if z <= 5580.0:
            return 5130.0 + (z - 5050.0) * ((5716.9 - 5130.0) / (5580.0 - 5050.0))
        if z <= 6110.0:
            return 5716.9 + (z - 5580.0) * ((6216.9 - 5716.9) / (6110.0 - 5580.0))
        return z + (6216.9 - 6110.0)

    def gy(y):
        return base + gz(float(y) - base)

    from ezdxf import bbox as ezbbox
    target_handles = {"637BC", "637BD", "638D7", "638D8", "638D9", "638DA"}
    changed = 0
    for e in list(msp):
        t = e.dxftype()
        if t not in ("LINE", "SPLINE", "LWPOLYLINE"):
            continue
        h = e.dxf.handle
        bb = ezbbox.extents([e])
        if not bb.has_data:
            continue
        in_cargo = (bb.extmin.x >= 19790.0 and bb.extmax.x <= 51010.0
                    and bb.extmin.y >= base + 5040.0 and bb.extmax.y <= base + 6500.0
                    and (bb.extmax.y - bb.extmin.y) < 1600.0)
        if h not in target_handles and not in_cargo:
            continue
        if e.dxf.layer not in ("粗实线", "细实线", "细双点", "粗双点"):
            continue
        if t == "SPLINE":
            e.control_points = [(float(p[0]), gy(p[1]), float(p[2])) for p in e.control_points]
            changed += 1
        elif t == "LINE":
            x1, y1 = float(e.dxf.start.x), float(e.dxf.start.y)
            x2, y2 = float(e.dxf.end.x), float(e.dxf.end.y)
            e.dxf.start = (x1, gy(y1), float(e.dxf.start.z))
            e.dxf.end = (x2, gy(y2), float(e.dxf.end.z))
            changed += 1
        elif t == "LWPOLYLINE":
            raw = list(e.get_points("xyseb"))
            e.set_points([(p[0], gy(p[1]), p[2], p[3], p[4]) for p in raw], format="xyseb")
            changed += 1
    # Also snap Fr78 coaming end vertical line 63900 top/bottom gently if present
    e_fr78 = msp.doc.entitydb.get("63900")
    if e_fr78 is not None and e_fr78.dxftype() == "LINE":
        y0, y1 = float(e_fr78.dxf.start.y), float(e_fr78.dxf.end.y)
        e_fr78.dxf.start = (float(e_fr78.dxf.start.x), gy(y0), float(e_fr78.dxf.start.z))
        e_fr78.dxf.end = (float(e_fr78.dxf.end.x), gy(y1), float(e_fr78.dxf.end.z))
    return {"mapping": "z 5050->5130, 5580->5716.9, 6110->6216.9", "entities_mapped": changed}


def rebuild_deckhouse_profile(doc, msp):
    """Replace template old-ship 0.85 m stepped deckhouse with two-tier deckhouse
    per CCS 2026 calc book §8.16 (§2.16.1.1):
      - Tier 1: Fr3~Fr23 (x=8099.9..18099.9, L=10.0 m, B=6.40 m, H=2.15 m), roof y=41740.0
      - Tier 2 (wheelhouse): x=11599.9..17599.9 (L=6.00 m, B=5.00 m, H=2.45 m), roof y=44190.0
    """
    from ezdxf import bbox as ezbbox
    aft_sp = doc.entitydb.get("637BF")
    # Sample aft deck spline 637BF to get accurate y_aft_deck(x)
    samples = []
    if aft_sp is not None and aft_sp.dxftype() == "SPLINE":
        try:
            pts = list(aft_sp.flattening(10.0))
            samples = sorted((float(p.x), float(p.y)) for p in pts)
        except Exception:
            samples = sorted((float(p[0]), float(p[1])) for p in aft_sp.control_points)

    def y_aft(x):
        if not samples:
            return 39590.0
        if x <= samples[0][0]:
            return samples[0][1]
        if x >= samples[-1][0]:
            return samples[-1][1]
        for i in range(len(samples) - 1):
            x0, y0 = samples[i]
            x1, y1 = samples[i + 1]
            if x0 <= x <= x1:
                t = (x - x0) / max(1e-6, x1 - x0)
                return y0 + t * (y1 - y0)
        return 39590.0

    # Delete old superstructure entities (preserve aft deck spline 637BF & main deck below!)
    deleted = 0
    for e in list(msp):
        h = e.dxf.handle
        if h == "637BF" or e.dxf.layer in ("图框", "文字", "文字层", "标注"):
            continue
        bb = ezbbox.extents([e])
        if not bb.has_data:
            continue
        cx = 0.5 * (bb.extmin.x + bb.extmax.x)
        if not (5800.0 <= cx <= 20500.0):
            continue
        yd = y_aft(cx)
        if bb.extmax.y <= 43200.0 and bb.extmin.y >= yd - 90.0 and bb.extmax.y > yd + 120.0:
            msp.delete_entity(e)
            deleted += 1

    # Also ensure Fr26 vertical mast/wall remnant 6383E & 6383A are handled (6383E already deleted)
    if doc.entitydb.get("6383A") is None:
        # Keep clean coaming end stub at Fr26 up to mapped coaming top
        V.line(msp, 19799.9, 39499.4, 19799.9, 39953.2, layer="粗实线")

    # Tier 1: Fr3~Fr23 (x=8099.9..18099.9, L=10.0 m, H=2.15 m above mid deck y=39590)
    T1_X0, T1_X1 = 8099.9, 18099.9
    T1_ROOF = 41740.0
    V.line(msp, T1_X0, y_aft(T1_X0), T1_X0, T1_ROOF, layer="粗实线")
    V.line(msp, T1_X1, y_aft(T1_X1), T1_X1, T1_ROOF, layer="粗实线")
    V.line(msp, T1_X0 - 150.0, T1_ROOF, T1_X1 + 150.0, T1_ROOF, layer="粗实线")
    V.line(msp, T1_X0 - 150.0, T1_ROOF - 35.0, T1_X1 + 150.0, T1_ROOF - 35.0, layer="细实线")
    # Strong stiffeners (@2500) & internal divider (skip central line crossing label)
    for sx in (10599.9, 15599.9):
        V.line(msp, sx, y_aft(sx), sx, T1_ROOF, layer="细实线")
    # 4 rectangular portholes/windows along tier 1 side wall
    for wx in (9050.0, 11450.0, 13950.0, 16450.0):
        V.pline(msp, [(wx, 40500.0), (wx + 700.0, 40500.0), (wx + 700.0, 41050.0), (wx, 41050.0)],
                layer="细实线", close=True)

    # Tier 2 (wheelhouse): x=11599.9..17599.9 (L=6.00 m, H=2.45 m, completely inside Fr3~Fr23)
    T2_X0, T2_X1 = 11599.9, 17599.9
    T2_ROOF = T1_ROOF + 2450.0     # 44190.0
    V.line(msp, T2_X0, T1_ROOF, T2_X0, T2_ROOF, layer="粗实线")
    V.line(msp, T2_X1, T1_ROOF, T2_X1, T2_ROOF, layer="粗实线")
    V.line(msp, T2_X0 - 150.0, T2_ROOF, T2_X1 + 250.0, T2_ROOF, layer="粗实线")   # forward visor overhang 250
    V.line(msp, T2_X0 - 150.0, T2_ROOF - 35.0, T2_X1 + 250.0, T2_ROOF - 35.0, layer="细实线")
    # Wheelhouse panoramic front/side windows (no central line crossing label)
    for wx in (12200.0, 13400.0, 15000.0, 16200.0):
        V.pline(msp, [(wx, 42850.0), (wx + 900.0, 42850.0), (wx + 900.0, 43700.0), (wx, 43700.0)],
                layer="细实线", close=True)
    # Clean labels inside/beside each tier
    V.txt(msp, 13100.0, 40050.0, "一层甲板室 10.0×6.40×2.15 m（Fr3~Fr23）", 170.0, layer="文字", align="center", wf=0.72)
    V.txt(msp, 14600.0, 42320.0, "二层驾驶室 6.00×5.00×2.45 m", 170.0, layer="文字", align="center", wf=0.72)
    return {
        "deleted_old_entities": deleted,
        "tier1": {"x": [T1_X0, T1_X1], "roof_y": T1_ROOF, "H_mm": 2150.0, "L_mm": 10000.0},
        "tier2": {"x": [T2_X0, T2_X1], "roof_y": T2_ROOF, "H_mm": 2450.0, "L_mm": 6000.0},
        "note5_clearance_mm": round(44760.0 - 152.0 / 2.0 - T2_ROOF, 1),
    }


def mark_stern_twin_screw(doc, msp):
    """Switch profile stern propeller outline to 细虚线 and add twin-screw projection note."""
    changed = 0
    for h in STERN_PROP_HANDLES:
        e = doc.entitydb.get(h)
        if e is not None:
            e.dxf.layer = "细虚线"
            try:
                e.dxf.ltscale = 25.0
            except Exception:
                pass
            changed += 1
    V.mt(msp, 4500.0, 32950.0, "双桨 y=±2450 投影", h=160.0, layer="标注", align="left")
    V.leader(msp, [(7780.0, 34560.0), (6500.0, 33150.0), (5950.0, 32950.0)], layer="标注")
    return {"dashed_entities": changed, "note": "双桨 y=±2450 投影"}


def fix_longitudinal_ends(msp):
    """Apply GA-truth longitudinal mapping to the basic sheet (three views):
    - stern transom x=4349.9 -> 3599.9 (AP-3.0 m), LOA target 58800 mm
    - delete template extra fore frames at x=55199.9/55699.9/56199.9/56699.9/64199.9
      plus their attached floor/bracket symbols and the old-ship 800x800 deck opening
      symbol centered at x=56699.9
    - piecewise C0 x map on x>50999.9:
        [50999.9,51599.9]->[50999.9,51499.9]; [51599.9,52199.9]->[51499.9,51999.9]
        [52199.9,54699.9]->shift -200; [54699.9,57199.9]->[54499.9,54999.9] (0.2x)
        [57199.9,63699.9]->shift -2200; [63699.9,64949.9]->[61499.9,62399.99] (0.72x)
    - fore ARCs are sampled to LWPOLYLINE so piecewise map deforms them smoothly;
      attached 文字层 labels in forepeak (首尖舱/空舱/t=12) move with map.
    All cargo-zone geometry x 18599.9..50999.9 is untouched.
    """
    from ezdxf import bbox as ezbbox
    BANDS = (("profile", 33500.0, 40600.0), ("deck", 20600.0, 30500.0), ("bottom", 8000.0, 17900.0))
    STRUCT = {"粗实线", "细实线", "细实线2", "粗单点", "粗双点", "细双点", "细虚线", "粗虚线", "肋骨线", "中心线"}
    DELX = [55199.9, 55699.9, 56199.9, 56699.9, 64199.9]

    def band_of(bb):
        for nm, ylo, yhi in BANDS:
            if bb.extmin.y >= ylo - 250.0 and bb.extmax.y <= yhi + 250.0:
                return nm
        return None

    def f_fore(x):
        x = float(x)
        if x <= 50999.9:
            return x
        if x <= 51599.9:
            return 50999.9 + (x - 50999.9) * (500.0 / 600.0)
        if x <= 52199.9:
            return 51499.9 + (x - 51599.9) * (500.0 / 600.0)
        if x <= 54699.9:
            return x - 200.0
        if x <= 57199.9:
            return 54499.9 + (x - 54699.9) * 0.2
        if x <= 63699.9:
            return x - 2200.0
        return 61499.9 + (x - 63699.9) * (900.0 / 1250.0)

    def f_aft(x):
        x = float(x)
        if x <= 4349.9:
            return x
        if x < 4599.9:
            return 3599.9 + (x - 4349.9) * 4.0
        return x

    # 0) rigid t=12 fore-deck trunk/cover frame (old bbox 56900..59000 x 23571..27478) must
    #    translate rigidly x-2200 instead of being distorted by piecewise mapping
    rigid_handles = set()
    for e in msp:
        bb = ezbbox.extents([e])
        if not bb.has_data:
            continue
        if 56850.0 <= bb.extmin.x and bb.extmax.x <= 59150.0 and 23450.0 <= bb.extmin.y and bb.extmax.y <= 27600.0:
            rigid_handles.add(e.dxf.handle)

    # 1) delete extra fore frames & old 800x800 opening symbol at frame x=56699.9
    deleted = []
    for e in list(msp):
        if e.dxf.layer not in STRUCT or e.dxf.handle in rigid_handles:
            continue
        bb = ezbbox.extents([e])
        if not bb.has_data or band_of(bb) is None:
            continue
        cx = (bb.extmin.x + bb.extmax.x) / 2.0
        w = bb.extmax.x - bb.extmin.x
        hit = any(abs(cx - x0) <= 120.0 and w <= 800.0 for x0 in DELX)
        if bb.extmin.x >= 56240.0 and bb.extmax.x <= 57160.0 and 27900.0 <= bb.extmin.y <= 29000.0:
            hit = True
        if hit:
            deleted.append((e.dxf.handle, e.dxftype(), e.dxf.layer))
            msp.delete_entity(e)
    # 1b) rigid-translate the t=12 fore-deck trunk x-2200
    rigid_moved = 0
    for e in list(msp):
        if e.dxf.handle not in rigid_handles:
            continue
        t = e.dxftype()
        if t == "LINE":
            e.dxf.start = (float(e.dxf.start.x) - 2200.0, float(e.dxf.start.y), float(e.dxf.start.z))
            e.dxf.end = (float(e.dxf.end.x) - 2200.0, float(e.dxf.end.y), float(e.dxf.end.z))
        elif t == "LWPOLYLINE":
            pts = list(e.get_points("xyseb"))
            e.set_points([(p[0] - 2200.0, p[1], p[2], p[3], p[4]) for p in pts], format="xyseb")
        elif t == "ARC":
            e.dxf.center = (float(e.dxf.center.x) - 2200.0, float(e.dxf.center.y), float(e.dxf.center.z))
        elif t == "SPLINE":
            e.control_points = [(float(p[0]) - 2200.0, float(p[1]), float(p[2])) for p in e.control_points]
        elif t in ("TEXT", "MTEXT"):
            ins = e.dxf.insert
            e.dxf.insert = (float(ins[0]) - 2200.0, float(ins[1]), float(ins[2]))
            if e.dxf.hasattr("align_point"):
                ap = e.dxf.align_point
                e.dxf.align_point = (float(ap[0]) - 2200.0, float(ap[1]), float(ap[2]))
        rigid_moved += 1

    # 2) convert forepeak ARCs to sampled LWPOLYLINE
    arcs_conv = 0
    for e in list(msp):
        if e.dxftype() != "ARC" or e.dxf.layer not in STRUCT or e.dxf.handle in rigid_handles:
            continue
        bb = ezbbox.extents([e])
        if not bb.has_data or float(e.dxf.center.x) <= 50999.9 or band_of(bb) is None:
            continue
        c = e.dxf.center
        r = float(e.dxf.radius)
        a0, a1 = float(e.dxf.start_angle), float(e.dxf.end_angle)
        if a1 <= a0:
            a1 += 360.0
        pts = [(c.x + r * math.cos(math.radians(a0 + (a1 - a0) * i / 16.0)),
                c.y + r * math.sin(math.radians(a0 + (a1 - a0) * i / 16.0))) for i in range(17)]
        layer = e.dxf.layer
        msp.delete_entity(e)
        msp.add_lwpolyline(pts, dxfattribs={"layer": layer})
        arcs_conv += 1
    # 3) apply piecewise x maps to structural geometry inside three views
    mapped = {"LINE": 0, "LWPOLYLINE": 0, "SPLINE": 0}
    for e in list(msp):
        if e.dxf.layer not in STRUCT or e.dxf.handle in rigid_handles:
            continue
        bb = ezbbox.extents([e])
        if not bb.has_data or band_of(bb) is None:
            continue
        use_fore = bb.extmax.x > 50999.9
        use_aft = bb.extmin.x < 4650.0
        if not (use_fore or use_aft):
            continue
        t = e.dxftype()
        if t == "LINE":
            pts = [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
            new = []
            for x, y in pts:
                nx = f_fore(x) if (use_fore and x > 50999.9) else (f_aft(x) if (use_aft and 4349.9 < x < 4599.9) else x)
                new.append((nx, y))
            if abs(new[0][0] - pts[0][0]) > 1e-6 or abs(new[1][0] - pts[1][0]) > 1e-6:
                e.dxf.start = (new[0][0], new[0][1], float(e.dxf.start.z))
                e.dxf.end = (new[1][0], new[1][1], float(e.dxf.end.z))
                mapped["LINE"] += 1
        elif t == "LWPOLYLINE":
            raw = list(e.get_points("xyseb"))
            new = []
            changed = False
            for p in raw:
                x, y = float(p[0]), float(p[1])
                nx = f_fore(x) if (use_fore and x > 50999.9) else (f_aft(x) if (use_aft and 4349.9 < x < 4599.9) else x)
                if abs(nx - x) > 1e-6:
                    changed = True
                new.append((nx, y, p[2], p[3], p[4]))
            if changed:
                e.set_points(new, format="xyseb")
                mapped["LWPOLYLINE"] += 1
        elif t == "SPLINE":
            cps = []
            changed = False
            for p in e.control_points:
                x, y = float(p[0]), float(p[1])
                nx = f_fore(x) if (use_fore and x > 50999.9) else (f_aft(x) if (use_aft and 4349.9 < x < 4599.9) else x)
                if abs(nx - x) > 1e-6:
                    changed = True
                cps.append((nx, y, float(p[2])))
            if changed:
                e.control_points = cps
                mapped["SPLINE"] += 1
    # 3b) move the two table callout extension lines that sat on template x=52199.9
    callout_fixed = 0
    for e in list(msp):
        if e.dxftype() != "LINE" or e.dxf.layer not in ("细实线", "细实线2"):
            continue
        sx, ex = float(e.dxf.start.x), float(e.dxf.end.x)
        if abs(sx - 52199.9) < 1.0 and abs(ex - 52199.9) < 1.0:
            nx = f_fore(52199.9)
            e.dxf.start = (nx, float(e.dxf.start.y), float(e.dxf.start.z))
            e.dxf.end = (nx, float(e.dxf.end.y), float(e.dxf.end.z))
            callout_fixed += 1
    # 4) move attached forepeak labels (文字层 only; titles/BL/cL are other layers and stay)
    texts_moved = []
    for e in list(msp):
        if e.dxftype() not in ("TEXT", "MTEXT") or e.dxf.layer != "文字层" or e.dxf.handle in rigid_handles:
            continue
        bb = ezbbox.extents([e])
        if not bb.has_data or band_of(bb) is None:
            continue
        ins = e.dxf.insert
        x, y = float(ins[0]), float(ins[1])
        if x <= 50999.9:
            continue
        nx = f_fore(x)
        e.dxf.insert = (nx, y, float(ins[2]))
        if e.dxf.hasattr("align_point"):
            ap = e.dxf.align_point
            ax = f_fore(ap[0]) if ap[0] > 50999.9 else ap[0]
            e.dxf.align_point = (ax, ap[1], ap[2])
        texts_moved.append({"handle": e.dxf.handle, "old_x": round(x, 1), "new_x": round(nx, 1)})
    return {
        "stern_before_mm": 4349.9, "stern_after_mm": 3599.9,
        "bow_before_mm": 64949.9, "bow_after_mm": 62399.9, "loa_after_mm": 58800.0,
        "deleted_entities": len(deleted), "converted_arcs": arcs_conv,
        "callout_lines_moved": callout_fixed, "rigid_box_moved": rigid_moved,
        "mapped": mapped, "texts_moved": texts_moved,
        "removed_frames_x_mm": DELX,
        "removed_old_opening": "800x800 rounded opening + X cross at x=56699.9 (old ship template)"
    }


def build_basic(src_dxf: Path, dst_dxf: Path, targets: dict) -> dict:
    global _TV
    _TV = targets["V"]
    doc = ezdxf.readfile(str(src_dxf))
    msp = doc.modelspace()
    V.ensure_style(doc)
    log = edit_basic(doc, msp)
    V.remove_other_layouts(doc)
    removed = V.purge_unused_blocks(doc)
    V.save_doc(doc, Path(dst_dxf))
    return {"log": log, "blocks_removed": removed}
