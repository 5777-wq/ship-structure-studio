#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v6 surgical in-place upgrade on Plan 1 (v4) basic structure DXF.

Starts directly from cad_plan1's basic structure DXF output, preserving the
mother shipyard bow, stern, outer hull curves, rudder/propeller, and real
2-tier structural deckhouse. ZERO fix_outer_half_breadth(), ZERO
fix_longitudinal_ends(), ZERO rebuild_deckhouse_profile().

All 7 cad_plan1-minted entities (titleblock placeholders + note 4 + 4
right-side note lines) are resolved semantically by position and text prefix
rather than brittle newly-minted handles.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Optional

import ezdxf
from ezdxf.enums import TextEntityAlignment

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cad_v5"))
import v5_common as V  # noqa: E402

# Exact mother-DXF handles (inherited unchanged through cad_plan1)
STRIP_DELETE = [
    "66E1A", "66E1B", "66E1C", "66E1D", "66E1E", "66E1F",
    "66F34", "66F35", "66F36", "66F6E", "66F6F", "66F70",
    "66F8D", "66F8E", "66F8F", "66F90", "66F91", "66F92",
    "66F93", "66F94", "66F95",
]
FOREAFT_DELETE = [
    "6787B", "6787E", "67879", "6787A", "6787C", "6787D",  # aft single-skin inner-hull rows
    "67862", "67865", "6785F", "67860", "67863", "67864",  # bow single-skin inner-hull rows
]
PROFILE_RESIDUAL_BOX = ["647C0", "647C1", "647C2", "647C3", "647C4", "647C5", "67A77", "67A8F"]
FAKE_617_DIMS = ["678A9", "678D1", "678E7", "678FD", "67913"]
OLD_SHAFT_CL = ["6710C", "6710D"]
STRAY_BOTTOM_BAR_LINES = ["6782F", "6784C", "6784E", "67850"]

RIGHT_NOTE_UPDATES = [
    (
        "舱口围板",
        "舱口围板 1000×12（顶面板 FB120×12，水平扶强材 FB120×5@500，垂直桁 T120×10/100×10@1800）；"
        "舱口端横梁 T400×8/140×8；甲板强横梁 T225×8/140×8；普通甲板横梁 L125×80×8。",
    ),
    (
        "舱壁扶强材",
        "舱壁扶强材 L110×70×6（货舱 L90×56×6、防撞 L110×70×8）；垂/水平桁 T375×8/120×8"
        "（货舱 T225×8/120×8、防撞 T350×8/120×12）；舷舱横壁扶强材 L110×70×6；水平撑 Φ108×4；"
        "斜撑 Φ60×4；首柱钢管 Φ114×8.5；Fr46 舷舱非水密制荡舱壁 t=5（开孔率 7.07%）。",
    ),
    (
        "首部肋骨",
        "首部普通肋骨 L125×125×10；首强肋骨/舷侧纵桁 T325×10/100×10；甲板边板 1000×13、角隅板 18；"
        "机舱实肋板 T700×10/100×10@500；中内龙骨 FB150×10；旁内龙骨 y=±2450；主机基座 h=800；机舱支柱 Φ168×7。",
    ),
    (
        "货舱双层底：",
        "货舱双层底：实肋板 700×10 @1800（水密 11，Fr26/38/54/66/78）；中桁材 700×11；旁桁材 700×10（y=±1.85 m）；"
        "船底纵骨 L110×70×7；内底纵骨 L125×80×7（每舷 4 根 @617）；舷舱实肋板 350×12+FB100×12；两层甲板室不参与总纵弯曲。",
    ),
]

TITLEBLOCK_PLACEHOLDERS = {"船海1班", "指导教师"}


def _raw_text(e) -> str:
    t = e.dxftype()
    if t == "TEXT":
        return str(e.dxf.text or "")
    if t == "MTEXT":
        return str(e.text or "")
    return ""


def _delete_handles(doc, msp, handles):
    n = 0
    for h in handles:
        e = doc.entitydb.get(h)
        if e is not None and e.is_alive:
            msp.delete_entity(e)
            n += 1
    return n


def _small_leader(msp, pts, layer="标注"):
    """Draw a delicate v4-matched thin leader with a small closed-filled arrow."""
    V.line(msp, pts[0][0], pts[0][1], pts[1][0], pts[1][1], layer=layer)
    if len(pts) > 2:
        V.line(msp, pts[1][0], pts[1][1], pts[2][0], pts[2][1], layer=layer)
    x0, y0 = float(pts[0][0]), float(pts[0][1])
    x1, y1 = float(pts[1][0]), float(pts[1][1])
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1.0
    ux, uy = dx / L, dy / L
    px, py = -uy, ux
    alen, ahw = 210.0, 42.0
    p_l = (x0 + ux * alen + px * ahw, y0 + uy * alen + py * ahw)
    p_r = (x0 + ux * alen - px * ahw, y0 + uy * alen - py * ahw)
    msp.add_solid([(x0, y0), p_l, p_r], dxfattribs={"layer": layer})


def _find_note_entity(msp, prefix: str, x_min: float, x_max: float, y_min: float = 43500.0):
    matches = []
    for e in msp:
        if e.dxftype() not in ("TEXT", "MTEXT"):
            continue
        x, y = float(e.dxf.insert.x), float(e.dxf.insert.y)
        if x_min <= x <= x_max and y > y_min and _raw_text(e).strip().startswith(prefix):
            matches.append(e)
    if len(matches) != 1:
        raise RuntimeError(
            f"[v6_basic] semantic note lookup failed for prefix={prefix!r}: matched {len(matches)}"
        )
    return matches[0]


def _find_titleblock_placeholders(msp):
    found = []
    for e in msp:
        if e.dxftype() not in ("TEXT", "MTEXT"):
            continue
        x, y = float(e.dxf.insert.x), float(e.dxf.insert.y)
        if x > 50000.0 and y < 5000.0 and _raw_text(e).strip() in TITLEBLOCK_PLACEHOLDERS:
            found.append(e)
    return found


def build_basic(src_dxf: Path, dst_dxf: Path, log_path: Optional[Path] = None) -> dict:
    src_dxf = Path(src_dxf)
    dst_dxf = Path(dst_dxf)
    dst_dxf.parent.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.readfile(str(src_dxf))
    msp = doc.modelspace()
    log: dict = {}

    # ------------------------------------------------------------------
    # 1. Exact 29500x7400 hatchway centered at (35399.9, 25530.7) + R900/R1350 + 1 diag
    # ------------------------------------------------------------------
    log["strip_deleted"] = _delete_handles(doc, msp, STRIP_DELETE)
    for x in (35399.9, 35999.9, 36599.9):
        for y0, y1 in ((20130.7, 21380.7), (29680.7, 30930.7)):
            eb = V.line(msp, x, y0, x, y1, layer="粗双点")
            eb.dxf.ltscale = 60.0

    new_r900 = {
        "66D97": (21549.9, 28330.7, 90.0, 180.0),   # TL
        "66D95": (49249.9, 28330.7, 0.0, 90.0),     # TR
        "66DC0": (49249.9, 22730.7, 270.0, 360.0),  # BR
        "66DC1": (21549.9, 22730.7, 180.0, 270.0),  # BL
    }
    for h, (cx, cy, a0, a1) in new_r900.items():
        ea = doc.entitydb.get(h)
        if ea is not None:
            ea.dxf.center = (cx, cy, 0.0)
            ea.dxf.radius = 900.0
            ea.dxf.start_angle = a0
            ea.dxf.end_angle = a1
            ea.dxf.layer = "细实线"

    new_edges = {
        "66D8E": ((21549.9, 29230.7, 0.0), (49249.9, 29230.7, 0.0)),  # top
        "66DBE": ((21549.9, 21830.7, 0.0), (49249.9, 21830.7, 0.0)),  # bot
        "66D96": ((20649.9, 22730.7, 0.0), (20649.9, 28330.7, 0.0)),  # left
        "66D94": ((50149.9, 22730.7, 0.0), (50149.9, 28330.7, 0.0)),  # right
    }
    for h, (p0, p1) in new_edges.items():
        el = doc.entitydb.get(h)
        if el is not None:
            el.dxf.start = p0
            el.dxf.end = p1
            el.dxf.layer = "细实线"

    for (x1, y1, x2, y2) in (
        (19799.9, 29680.7, 50999.9, 29680.7),
        (19799.9, 21380.7, 50999.9, 21380.7),
        (19799.9, 22130.7, 19799.9, 28930.7),
        (50999.9, 22249.8, 50999.9, 28780.7),
    ):
        eu = V.line(msp, x1, y1, x2, y2, layer="粗虚线")
        eu.dxf.ltscale = 50.0

    corners = [
        (21549.9, 28330.7, 90, 180),
        (49249.9, 28330.7, 0, 90),
        (49249.9, 22730.7, 270, 360),
        (21549.9, 22730.7, 180, 270),
    ]
    R1, R2 = 1350.0, 900.0
    for cx, cy, a0, a1 in corners:
        msp.add_arc((cx, cy), R1, a0, a1, dxfattribs={"layer": "细实线"})
        for ang in (a0, a1):
            ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
            V.line(msp, cx + R2 * ca, cy + R2 * sa, cx + R1 * ca, cy + R1 * sa, layer="细实线")

    _delete_handles(doc, msp, ["66C7B", "66C7C"])
    V.line(msp, 21109.28, 21945.94, 49690.52, 29115.47, layer="细实线")

    V.mt(msp, 22400.0, 28380.0, "R900", h=230.0, layer="标注", align="left")
    _small_leader(msp, [(20913.5, 28967.1), (21750.0, 28380.0), (22350.0, 28380.0)])
    V.mt(msp, 22300.0, 26500.0, "角隅加厚板 t=18（4 块）", h=220.0, layer="标注", align="left")
    _small_leader(msp, [(20595.3, 29285.3), (21450.0, 26500.0), (22250.0, 26500.0)])
    V.mt(msp, 48020.0, 22850.0, "R900", h=230.0, layer="标注", align="right")
    _small_leader(msp, [(49886.3, 22094.3), (48950.0, 22850.0), (48100.0, 22850.0)])
    e_sz = doc.entitydb.get("66D71")
    e_r9 = doc.entitydb.get("66D72")
    if e_sz is not None:
        e_sz.dxf.insert = (40900.0, 27380.0, 0.0)
    if e_r9 is not None:
        V.set_mtext(e_r9, "R900")
        e_r9.dxf.insert = (41450.0, 26620.0, 0.0)

    # ------------------------------------------------------------------
    # 2. Delete residual template junk (500/1000 box, fake 617 dims, old +-2800 CLs)
    # ------------------------------------------------------------------
    log["residual_deleted"] = _delete_handles(doc, msp, PROFILE_RESIDUAL_BOX + FAKE_617_DIMS + OLD_SHAFT_CL)

    # ------------------------------------------------------------------
    # 3. Bottom plan: add cargo side girders y=±1850
    # ------------------------------------------------------------------
    cl_bot = 12945.2
    for sgn in (-1.0, 1.0):
        es = V.line(msp, 19799.9, cl_bot + sgn * 1850.0, 50999.9, cl_bot + sgn * 1850.0, layer="粗单点")
        es.dxf.ltscale = 50.0

    # ------------------------------------------------------------------
    # 4. Fr46 non-watertight wash bulkhead: WING TANKS ONLY (0 penetration!)
    # ------------------------------------------------------------------
    X46 = 31799.9
    fr46_note = "Fr46 舷舱非水密制荡舱壁 t=5（开孔率 7.07%）"

    def hidden(x1, y1, x2, y2):
        e = V.line(msp, x1, y1, x2, y2, layer="细双点")
        e.dxf.ltscale = 30.0
        return e

    hidden(X46, 34336.0, X46, 38866.0)
    V.mt(msp, 32500.0, 36000.0, fr46_note, h=220.0, layer="标注", align="left")
    _small_leader(msp, [(X46, 36600.0), (32150.0, 36000.0), (32450.0, 36000.0)])
    hidden(X46, 20130.7, X46, 21380.7)
    hidden(X46, 29680.7, X46, 30930.7)
    V.mt(msp, 32300.0, 31480.0, fr46_note, h=200.0, layer="标注", align="left")
    _small_leader(msp, [(X46, 30930.7), (32050.0, 31480.0), (32260.0, 31480.0)])
    hidden(X46, 7545.2, X46, 8795.2)
    hidden(X46, 17095.2, X46, 18345.2)
    V.mt(msp, 32300.0, 18820.0, fr46_note, h=200.0, layer="标注", align="left")
    _small_leader(msp, [(X46, 18345.2), (32050.0, 18820.0), (32260.0, 18820.0)])

    # ------------------------------------------------------------------
    # 5. Bow/aft single-skin spec rows + CCS 2026 notes (semantic lookup)
    # ------------------------------------------------------------------
    log["foreaft_deleted"] = _delete_handles(doc, msp, FOREAFT_DELETE)
    e = doc.entitydb.get("6785B")
    if e is not None:
        V.set_text(e, "普通肋骨")
    e = doc.entitydb.get("6785D")
    if e is not None:
        V.set_mtext(e, "L125×125×10")
        e.dxf.insert = (55520.0, e.dxf.insert[1], 0.0)
    e = doc.entitydb.get("677B4")
    if e is not None:
        V.set_text(e, "首强肋骨/舷侧纵桁")
    e = doc.entitydb.get("679AE")
    if e is not None:
        V.set_mtext(e, "T{\\H0.7x;\\S325×10/100×10;}")
        e.dxf.insert = (60520.0, e.dxf.insert[1], 0.0)

    e_note4 = _find_note_entity(msp, "4. 双层底高", 0.0, 25000.0)
    V.set_text(
        e_note4,
        "4. 双层底高 700 mm；舷侧纵桁/内舷水平桁 BL+3100 mm；主甲板 BL+5130 mm；"
        "舱口围板高 1000 mm；梁拱 f=200 mm；货舱口 7400×29500 R900（角隅加厚板 t=18）。",
    )
    V.txt(
        msp, 7360.0, 43920.0,
        "5. 舷顶列板不兼作护舷材，另设护舷材；舵托骨材 T275×10/80×8；尾轴出口船底板局部加厚 t=12；尾轴架穿过处外板 t=15。",
        152.0, layer="文字", align="left", wf=0.72,
    )
    right_updated = 0
    for pref, new_txt in RIGHT_NOTE_UPDATES:
        en = _find_note_entity(msp, pref, 35000.0, 100000.0)
        V.set_text(en, new_txt)
        right_updated += 1

    # ------------------------------------------------------------------
    # 6. Bottom bar cleanup: delete stray dashes + clean @500 spacing
    # ------------------------------------------------------------------
    log["stray_bottom_lines_deleted"] = _delete_handles(doc, msp, STRAY_BOTTOM_BAR_LINES)
    for h in ("6784B", "67835"):
        e = doc.entitydb.get(h)
        if e is not None:
            V.set_mtext(e, "T{\\H0.7x;\\S700×10/100×10;}")
            x, y = float(e.dxf.insert[0]), float(e.dxf.insert[1])
            e.dxf.insert = (x, y, 0.0)
            V.txt(msp, x + 1220.0, y - 220.0, "@500", 240.0, layer="文字层", align="left", wf=0.72)

    # ------------------------------------------------------------------
    # 7. Minor text overlap nudges + term sync + titleblock blank
    # ------------------------------------------------------------------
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
    for e in msp:
        if e.dxftype() == "TEXT" and e.dxf.text.strip() == "舷侧顶列板":
            V.set_text(e, "舷顶列板")
    e_18 = doc.entitydb.get("67836")
    if e_18 is not None:
        V.set_mtext(e_18, "700×10 @1800")
    e_t12 = doc.entitydb.get("6702F")
    if e_t12 is not None:
        e_t12.dxf.insert = (57440.0, 26050.0, 0.0)

    tb_ents = _find_titleblock_placeholders(msp)
    for e in tb_ents:
        msp.delete_entity(e)

    # V7 standards: $INSUNITS=4 (mm) and zero superscript ² across DXF texts
    doc.header["$INSUNITS"] = 4
    sup2_replaced = 0
    for e in msp:
        if e.dxftype() == "TEXT" and "²" in e.dxf.text:
            e.dxf.text = e.dxf.text.replace("²", "2")
            sup2_replaced += 1
        elif e.dxftype() == "MTEXT" and "²" in e.text:
            e.text = e.text.replace("²", "2")
            sup2_replaced += 1
    log["insunits"] = 4
    log["sup2_replaced"] = sup2_replaced

    log["semantic_matches"] = {
        "note4_updated": 1,
        "right_notes_updated": right_updated,
        "titleblock_deleted": len(tb_ents),
    }

    V.remove_other_layouts(doc)
    removed = V.purge_unused_blocks(doc)
    V.save_doc(doc, dst_dxf)
    log["blocks_removed"] = removed
    log["output"] = str(dst_dxf)
    if log_path is not None:
        log_path = Path(log_path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
    print("[v6_basic] saved", dst_dxf, json.dumps(log, ensure_ascii=False), flush=True)
    return log


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="v6 surgical in-place basic structure DXF builder")
    ap.add_argument("--src", required=True, help="Plan 1 (v4) basic structure DXF input")
    ap.add_argument("--dst", required=True, help="v6 basic structure DXF output")
    ap.add_argument("--log", default="", help="Optional JSON log path")
    args = ap.parse_args(argv)
    build_basic(Path(args.src), Path(args.dst), Path(args.log) if args.log else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
