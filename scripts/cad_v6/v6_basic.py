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


def _p_str(c: dict, slash: bool = True) -> str:
    if not c:
        return ""
    raw = ""
    act = c.get("actual")
    if isinstance(act, dict):
        pr = act.get("profile")
        if isinstance(pr, dict):
            raw = str(pr.get("name", ""))
        elif act.get("profile_name"):
            raw = str(act["profile_name"])
    if not raw:
        ex = c.get("extra") or {}
        if isinstance(ex, dict) and isinstance(ex.get("profile"), dict):
            raw = str(ex["profile"].get("name", ""))
        elif isinstance(ex, dict) and isinstance(ex.get("profile"), str):
            raw = ex["profile"]
    if not raw and c.get("id") == "P22_coaming_top_flange":
        inp = c.get("inputs") or {}
        raw = f"FB{inp.get('flange_b_mm', 120):g}×{inp.get('flange_t_mm', 12):g}"
    if not raw and c.get("id") == "P24_coaming_vertical_girder":
        ad = c.get("actual_dims") or {}
        raw = f"T{ad.get('web_width_mm',120):g}×{ad.get('web_thick_mm',10):g}+{ad.get('face_b_mm',100):g}×{ad.get('face_t_mm',10):g}"
    if not raw and c.get("id") == "ER03_center_keelson":
        raw = str((c.get("inputs") or {}).get("face", "FB150×10"))
    if not raw and c.get("id") == "EN01_stem_tube":
        inp = c.get("inputs") or {}
        raw = f"Φ{inp.get('outer_mm',114):g}×{inp.get('thick_mm',8.5):g}"
    if not raw and c.get("id") == "EN03_forepeak_strong_frame":
        ex = c.get("extra") or {}
        raw = f"T{ex.get('web_h_mm',325):g}×{ex.get('web_t_mm',10):g}+{str(ex.get('face','FB100×10')).replace('FB','')}"
    s = raw.replace("x", "×").replace("X", "×").replace(".0×", "×").replace(".0+", "+")
    if s.endswith(".0"):
        s = s[:-2]
    if slash and s.startswith("T"):
        s = s.replace("+", "/")
    return s


def _bh_find(cm: dict, role: str, part: str) -> dict:
    suf = f"_{role}_{part}"
    for k, v in cm.items():
        if k.startswith("BH_") and k.endswith(suf):
            return v
    return {}


def _load_data_bundle(spec_path: Optional[Path], struct_path: Optional[Path], d2_path: Optional[Path]) -> Optional[dict]:
    if not (struct_path and Path(struct_path).exists() and d2_path and Path(d2_path).exists()):
        return None
    struct = json.loads(Path(struct_path).read_text(encoding="utf-8"))
    d2 = json.loads(Path(d2_path).read_text(encoding="utf-8"))
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8")) if (spec_path and Path(spec_path).exists()) else {}
    return {"spec": spec, "struct": struct, "d2": d2, "cm": {c["id"]: c for c in struct["components"]}}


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


def build_basic(
    src_dxf: Path,
    dst_dxf: Path,
    log_path: Optional[Path] = None,
    spec_path: Optional[Path] = None,
    struct_path: Optional[Path] = None,
    d2_path: Optional[Path] = None,
) -> dict:
    import os as _os
    import re as _re
    src_dxf = Path(src_dxf)
    dst_dxf = Path(dst_dxf)
    dst_dxf.parent.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.readfile(str(src_dxf))
    msp = doc.modelspace()
    log: dict = {}
    bundle = _load_data_bundle(spec_path, struct_path, d2_path)
    cm = bundle["cm"] if bundle else {}
    geo = bundle["struct"]["design_geometry"] if bundle else {}
    spec = bundle["spec"] if bundle else {}
    h_db_mm = int(round(float(geo.get("h_db_m", 0.70)) * 1000))
    z_str_mm = int(round(float(geo.get("wing_stringer_z_m", 3.10)) * 1000))
    D_mm = int(round(float(geo.get("D", 5.13)) * 1000))
    coam_mm = int(round(float(geo.get("coaming_height_m", 1.00)) * 1000))
    cam_mm = int(round(float(geo.get("camber", 0.20)) * 1000))
    hb_mm = int(round(float(geo.get("hatch_b_m", 7.4)) * 1000))
    hl_mm = int(round(float(geo.get("hatch_len_m", 29.5)) * 1000))
    hr_mm = int(round(float(geo.get("hatch_corner_r_m", 0.9)) * 1000))
    s_fl_mm = int(round(float(geo.get("s_floor_m", 1.80)) * 1000))
    t_fl = int(round(float(geo.get("t_floor_mm", 10))))
    t_wt_fl = int(round(float(geo.get("t_wt_floor_mm", 11))))
    t_keel = int(round(float(geo.get("t_keel_mm", 11))))
    t_bot = int(round(float(geo.get("t_bottom_mm", 10))))
    t_edge = int(round(float(geo.get("t_deck_edge_mm", 13))))
    w_edge_mm = int(round(float(geo.get("deck_edge_width_m", 1.00)) * 1000))
    t_corner = int(round(float(geo.get("t_corner_mm", 18))))
    t_coam = int(round(float(geo.get("t_coaming_mm", 12))))
    t_sheer = int(round(float(geo.get("t_sheer_mm", 11))))
    y_in_m = float(geo.get("y_inner_m", 3.70))
    er_keel_mm = int(round(float(geo.get("er_keel_offset_m", 2.45)) * 1000))
    n_long_s = int(geo.get("n_bottom_long_per_side", 4))
    s_bl_mm = int(round(float(geo.get("s_bottom_long_m", 0.6167)) * 1000))
    s_fr_mm = int(round(float(geo.get("s_frame_m", 0.60)) * 1000))
    s_er_mm = int(round(float(geo.get("s_frame_er_m", 0.50)) * 1000))
    sw_frs = geo.get("swash_frames") if bundle else [46]
    if sw_frs is None:
        sw_frs = [geo["swash_frame"]] if geo.get("swash_frame") is not None else []
    wt_frs = geo.get("wing_bulk_frames") or [26, 38, 54, 66, 78]
    wt_txt = "Fr" + "/".join(str(x) for x in wt_frs)
    sheer_is_fender = bool(geo.get("sheerstrake_acts_as_fender", False))
    _raw_lc = _os.environ.get("SHIP_STUDIO_LOAD_CASE") or str((spec.get("project") or {}).get("load_case") or "满载出港工况")
    lc_short = _re.sub(r"[（(][^）)]*[）)]", "", _raw_lc).strip() or "满载出港工况"
    corner_lbl = f"角隅加厚板 t={t_corner}（4 块）"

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
    V.mt(msp, 22300.0, 26500.0, corner_lbl, h=220.0, layer="标注", align="left")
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
    # 4. Non-watertight wash bulkhead(s): WING TANKS ONLY (0 penetration!)
    # ------------------------------------------------------------------
    if sw_frs:
        X46 = 31799.9
        fr_sw_str = "Fr" + "/".join(str(x) for x in sw_frs)
        fr46_note = f"{fr_sw_str} 舷舱非水密制荡舱壁 t=5（开孔率 7.07%）"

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
    fp_ord_s = _p_str(cm.get("EN02_forepeak_frame", {})) or "L125×125×10"
    fp_str_s = _p_str(cm.get("EN03_forepeak_strong_frame", {})) or "T325×10/100×10"
    er_fl_s = _p_str(cm.get("ER02_floor", {})) or f"T{h_db_mm}×10/100×10"
    e = doc.entitydb.get("6785B")
    if e is not None:
        V.set_text(e, "普通肋骨")
    e = doc.entitydb.get("6785D")
    if e is not None:
        V.set_mtext(e, fp_ord_s)
        e.dxf.insert = (55520.0, e.dxf.insert[1], 0.0)
    e = doc.entitydb.get("677B4")
    if e is not None:
        V.set_text(e, "首强肋骨/舷侧纵桁")
    e = doc.entitydb.get("679AE")
    if e is not None:
        V.set_mtext(e, f"T{{\\H0.7x;\\S{fp_str_s[1:]};}}" if fp_str_s.startswith("T") else fp_str_s)
        e.dxf.insert = (60520.0, e.dxf.insert[1], 0.0)

    if bundle:
        e_note2 = _find_note_entity(msp, "2. 全船板厚", 0.0, 25000.0)
        V.set_text(e_note2, f"2. 全船板厚、型材与构件规格按 CCS《钢质内河船舶建造规范》（2026）第 1 篇第 1/2/8 章计算选取，适用于 A 级航区{lc_short}。")
        e_note3 = _find_note_entity(msp, "3. 货舱区双层底", 0.0, 25000.0)
        V.set_text(e_note3, f"3. 货舱区双层底为纵骨架式（实肋板 @{s_fl_mm}、船底/内底纵骨 @{s_bl_mm}、每舷 {n_long_s} 根）；舷侧与甲板开口外为横骨架式（普通肋骨 @{s_fr_mm}、强肋骨/强横梁 @{s_fl_mm}）。")
    e_note4 = _find_note_entity(msp, "4. 双层底高", 0.0, 25000.0)
    V.set_text(
        e_note4,
        f"4. 双层底高 {h_db_mm} mm；舷侧纵桁/内舷水平桁 BL+{z_str_mm} mm；主甲板 BL+{D_mm} mm；"
        f"舱口围板高 {coam_mm} mm；梁拱 f={cam_mm} mm；货舱口 {hb_mm}×{hl_mm} R{hr_mm}（角隅加厚板 t={t_corner}）。",
    )
    rh_s = _p_str(cm.get("EN04_rudder_horn", {})) or "T275×10/80×8"
    t_ex = int(round(float((cm.get("EN05_shaft_exit_plate") or {}).get("actual_mm", 12))))
    t_st = int(round(float((cm.get("EN06_shaft_strut_penetration") or {}).get("actual_mm", 15))))
    fender_txt = (f"5. 舷顶列板兼作护舷材（§2.3.5.3，t={t_sheer}）" if sheer_is_fender else "5. 舷顶列板不兼作护舷材，另设护舷材")
    V.txt(
        msp, 7360.0, 43920.0,
        f"{fender_txt}；舵托骨材 {rh_s}；尾轴出口船底板局部加厚 t={t_ex}；尾轴架穿过处外板 t={t_st}。",
        152.0, layer="文字", align="left", wf=0.72,
    )
    if bundle:
        coam_fl = _p_str(cm.get("P22_coaming_top_flange", {})) or "FB120×12"
        coam_hs = _p_str(cm.get("P23_coaming_horiz_stiffener", {})) or "FB120×5"
        coam_vg = _p_str(cm.get("P24_coaming_vertical_girder", {})) or "T120×10/100×10"
        eb_s = _p_str(cm.get("P25_hatch_end_beam", {})) or "T400×8/140×8"
        sb_s = _p_str(cm.get("P26_deck_strong_beam_outside", {})) or "T225×8/140×8"
        db_s = _p_str(cm.get("P27_deck_beam_outside", {})) or "L125×80×8"
        ap_st = _p_str(_bh_find(cm, "aft_peak", "stiffener")) or "L110×70×6"
        cg_st = _p_str(_bh_find(cm, "cargo_aft", "stiffener")) or "L90×56×6"
        co_st = _p_str(_bh_find(cm, "collision", "stiffener")) or "L110×70×8"
        ap_vg = _p_str(_bh_find(cm, "aft_peak", "vertical_girder")) or "T375×8/120×8"
        cg_vg = _p_str(_bh_find(cm, "cargo_aft", "vertical_girder")) or "T225×8/120×8"
        co_vg = _p_str(_bh_find(cm, "collision", "vertical_girder")) or "T350×8/120×12"
        wt_st = _p_str(cm.get("BH_wing_stiffener", {})) or "L110×70×6"
        hs_s = _p_str(cm.get("P46_horizontal_strut", {})) or "Φ108×4"
        ds_s = _p_str(cm.get("P47_diagonal_strut", {})) or "Φ60×4"
        stem_s = _p_str(cm.get("EN01_stem_tube", {})) or "Φ114×8.5"
        ck_s = _p_str(cm.get("ER03_center_keelson", {})) or "FB150×10"
        pl_s = _p_str(cm.get("ER05_pillar", {})) or "Φ168×7"
        bl_s = _p_str(cm.get("P35_bottom_longitudinal", {})) or "L110×70×7"
        ibl_s = _p_str(cm.get("P34_inner_bottom_longitudinal", {})) or "L125×80×7"
        wf_h = int(round(float((cm.get("P36_wing_tank_floor") or {}).get("actual", 350))))
        wf_ex = (cm.get("P36_wing_tank_floor") or {}).get("extra") or {}
        wf_s = f"{wf_h}×{int(round(float(wf_ex.get('web_t_mm', 12))))}+{str(wf_ex.get('face', 'FB100×12')).replace('x', '×')}"
        sw_clause = (f"Fr{'/'.join(str(x) for x in sw_frs)} 舷舱非水密制荡舱壁 t=5（开孔率 7.07%）"
                     if sw_frs else f"舷舱横壁最大间距 ≤ {0.25*float(geo.get('hold_len_m',31.2)):.1f} m（无须制荡舱壁）")
        right_updates = [
            ("舱口围板", f"舱口围板 {coam_mm}×{t_coam}（顶面板 {coam_fl}，水平扶强材 {coam_hs}@500，垂直桁 {coam_vg}@{s_fl_mm}）；舱口端横梁 {eb_s}；甲板强横梁 {sb_s}；普通甲板横梁 {db_s}。"),
            ("舱壁扶强材", f"舱壁扶强材 {ap_st}（货舱 {cg_st}、防撞 {co_st}）；垂/水平桁 {ap_vg}（货舱 {cg_vg}、防撞 {co_vg}）；舷舱横壁扶强材 {wt_st}；水平撑 {hs_s}；斜撑 {ds_s}；首柱钢管 {stem_s}；{sw_clause}。"),
            ("首部肋骨", f"首部普通肋骨 {fp_ord_s}；首强肋骨/舷侧纵桁 {fp_str_s}；甲板边板 {w_edge_mm}×{t_edge}、角隅板 {t_corner}；机舱实肋板 {er_fl_s}@{s_er_mm}；中内龙骨 {ck_s}；旁内龙骨 y=±{er_keel_mm}；主机基座 h=800；机舱支柱 {pl_s}。"),
            ("货舱双层底：", f"货舱双层底：实肋板 {h_db_mm}×{t_fl} @{s_fl_mm}（水密 {t_wt_fl}，{wt_txt}）；中桁材 {h_db_mm}×{t_keel}；旁桁材 {h_db_mm}×{t_bot}（y=±{float(geo.get('b_inner_m',7.40))/4.0:.2f} m）；船底纵骨 {bl_s}；内底纵骨 {ibl_s}（每舷 {n_long_s} 根 @{s_bl_mm}）；舷舱实肋板 {wf_s}；两层甲板室不参与总纵弯曲。"),
        ]
    else:
        right_updates = RIGHT_NOTE_UPDATES
    right_updated = 0
    for pref, new_txt in right_updates:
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
            V.set_mtext(e, f"T{{\\H0.7x;\\S{er_fl_s[1:]};}}" if er_fl_s.startswith("T") else er_fl_s)
            x, y = float(e.dxf.insert[0]), float(e.dxf.insert[1])
            e.dxf.insert = (x, y, 0.0)
            V.txt(msp, x + 1220.0, y - 220.0, f"@{s_er_mm}", 240.0, layer="文字层", align="left", wf=0.72)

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
        V.set_mtext(e_18, f"{h_db_mm}×{t_fl} @{s_fl_mm}")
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
    ap.add_argument("--spec", default="", help="Optional ship spec JSON for dynamic data-binding")
    ap.add_argument("--struct", default="", help="Optional structure_components_2026.json path")
    ap.add_argument("--d2", default="", help="Optional design2_results.json path")
    args = ap.parse_args(argv)
    build_basic(
        Path(args.src), Path(args.dst),
        Path(args.log) if args.log else None,
        spec_path=Path(args.spec) if args.spec else None,
        struct_path=Path(args.struct) if args.struct else None,
        d2_path=Path(args.d2) if args.d2 else None,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
