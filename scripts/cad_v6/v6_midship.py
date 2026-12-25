#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v6 surgical in-place upgrade on Plan 1 (v4) midship DXF.

Starts directly from cad_plan1's midship DXF output (preserving 95%+ of the
mother shipyard drafting entities: racetrack manholes, curved-toe bracket floor
cutouts, wing tubular struts, thin arrows, and native DIMENSION styles).

All 24 cad_plan1-minted entities (titleblock placeholders, top-right 7-line
summary block, and principal-dimensions table) are resolved semantically by
position and text content rather than brittle newly-minted handles.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

import ezdxf
from ezdxf import bbox as ezbbox
from ezdxf.math import Matrix44

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "cad_v5"))
import v5_common as V  # noqa: E402

SUMMARY_PREFIXES = [
    "剖面模数：",
    "板材：",
    "型材：",
    "构件：",
    "#26 舱壁：",
    "舱口围板",
    "垂向：",
]

DIM_TABLE_TEXTS = {
    "主要尺度", "总长 LOA", "58.80 m", "垂线间长 LPP", "55.00 m",
    "型宽 B", "9.84 m", "型深 D", "5.13 m", "吃水 d", "4.51 m",
    "肋距 s", "500/600/500 mm", "梁拱 f", "200 mm",
}

TITLEBLOCK_PLACEHOLDERS = {"船海1班", "指导教师"}


def _raw_text(e) -> str:
    t = e.dxftype()
    if t == "TEXT":
        return str(e.dxf.text or "")
    if t == "MTEXT":
        return str(e.text or "")
    return ""


def _clone_group(msp, ents, dx=0.0, dy=0.0):
    m = Matrix44.translate(dx, dy, 0.0)
    out = []
    for e in ents:
        c = e.copy()
        c.transform(m)
        msp.add_entity(c)
        out.append(c)
    return out


def _delete_handles(doc, msp, handles):
    n = 0
    for h in handles:
        e = doc.entitydb.get(h)
        if e is not None and e.is_alive:
            try:
                msp.delete_entity(e)
                n += 1
            except Exception:
                pass
    return n


def _set_leader_tip(doc, h, x, y, dx_all=None):
    e = doc.entitydb.get(h)
    if e is None or e.dxftype() != "LEADER":
        return
    vs = [(float(p[0]), float(p[1])) for p in e.vertices]
    if not vs:
        return
    if dx_all is not None:
        vs = [(vx + dx_all, vy) for vx, vy in vs]
    else:
        vs[0] = (float(x), float(y))
    e.set_vertices([(vx, vy, 0.0) for vx, vy in vs])


def _move_entity(e, dx, dy):
    if e is None or not e.is_alive:
        return
    t = e.dxftype()
    if t == "MTEXT":
        ins = e.dxf.insert
        e.dxf.insert = (float(ins[0]) + dx, float(ins[1]) + dy, 0.0)
    elif t == "TEXT":
        ins = e.dxf.insert
        e.dxf.insert = (float(ins[0]) + dx, float(ins[1]) + dy, 0.0)
        if e.dxf.hasattr("align_point"):
            ap = e.dxf.align_point
            e.dxf.align_point = (float(ap[0]) + dx, float(ap[1]) + dy, 0.0)
    else:
        e.transform(Matrix44.translate(dx, dy, 0.0))


def _set_dim_text_mid(doc, h, x, y):
    e = doc.entitydb.get(h)
    if e is None or e.dxftype() != "DIMENSION":
        return
    e.dxf.text_midpoint = (float(x), float(y), 0.0)
    bn = e.dxf.get("geometry", None)
    if bn and bn in doc.blocks:
        blk = doc.blocks[bn]
        for be in blk:
            if be.dxftype() in ("MTEXT", "TEXT"):
                be.dxf.insert = (float(x), float(y), 0.0)
                if be.dxftype() == "TEXT" and be.dxf.hasattr("align_point"):
                    be.dxf.align_point = (float(x), float(y), 0.0)
    try:
        e.dxf.dimtype = int(e.dxf.get("dimtype", 32)) | 128
    except Exception:
        pass


def _clone_dim(doc, msp, src_handle, p1, p2, dimline, text, angle, text_mid=None):
    src = doc.entitydb.get(src_handle)
    d = src.copy()
    msp.add_entity(d)
    d.dxf.defpoint = (float(dimline[0]), float(dimline[1]), 0.0)
    d.dxf.defpoint2 = (float(p1[0]), float(p1[1]), 0.0)
    d.dxf.defpoint3 = (float(p2[0]), float(p2[1]), 0.0)
    d.dxf.angle = float(angle)
    d.dxf.text = str(text)
    if text_mid is not None:
        d.dxf.text_midpoint = (float(text_mid[0]), float(text_mid[1]), 0.0)
    d.dxf.dimtype = 32
    d.render()
    return d


def _interior_entities(msp, x0, x1, y0, y1, skip_handles=None, types=None):
    skip = set(skip_handles or [])
    out = []
    for e in list(msp):
        if e.dxf.handle in skip:
            continue
        if types and e.dxftype() not in types:
            continue
        try:
            bb = ezbbox.extents([e])
            if not bb.has_data:
                continue
        except Exception:
            continue
        cx = (bb.extmin.x + bb.extmax.x) / 2.0
        cy = (bb.extmin.y + bb.extmax.y) / 2.0
        if x0 <= cx <= x1 and y0 <= cy <= y1:
            out.append(e)
    return out


def _find_summary_lines(msp):
    """Locate the 7 cad_plan1-minted top-right summary lines by position + prefix."""
    candidates = []
    for e in msp:
        if e.dxftype() not in ("TEXT", "MTEXT"):
            continue
        x, y = float(e.dxf.insert.x), float(e.dxf.insert.y)
        if x > 22500.0 and y > 14500.0:
            candidates.append((e, _raw_text(e).strip()))
    found = []
    missing = []
    for pref in SUMMARY_PREFIXES:
        matches = [e for e, txt in candidates if txt.startswith(pref)]
        if len(matches) != 1:
            missing.append(f"{pref}({len(matches)})")
        else:
            found.append(matches[0])
    if missing:
        raise RuntimeError(f"[v6_midship] semantic summary lookup failed: {missing}")
    return found


def _find_dim_table_entities(msp):
    """Locate the 15 cad_plan1-minted 主要尺度 table TEXT entities."""
    found = []
    seen = set()
    for e in msp:
        if e.dxftype() != "TEXT":
            continue
        x, y = float(e.dxf.insert.x), float(e.dxf.insert.y)
        txt = e.dxf.text.strip()
        if x > 23000.0 and 15400.0 <= y <= 19700.0 and txt in DIM_TABLE_TEXTS:
            found.append(e)
            seen.add(txt)
    missing = sorted(DIM_TABLE_TEXTS - seen)
    if missing or len(found) != len(DIM_TABLE_TEXTS):
        raise RuntimeError(
            f"[v6_midship] semantic dim-table lookup failed: found={len(found)}, missing={missing}"
        )
    return found


def _find_titleblock_placeholders(msp):
    found = []
    for e in msp:
        if e.dxftype() not in ("TEXT", "MTEXT"):
            continue
        x, y = float(e.dxf.insert.x), float(e.dxf.insert.y)
        if x > 20000.0 and y < 3000.0 and _raw_text(e).strip() in TITLEBLOCK_PLACEHOLDERS:
            found.append(e)
    return found


def build_midship(src_dxf: Path, dst_dxf: Path, log_path: Optional[Path] = None) -> dict:
    src_dxf = Path(src_dxf)
    dst_dxf = Path(dst_dxf)
    dst_dxf.parent.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.readfile(str(src_dxf))
    msp = doc.modelspace()
    log: dict = {}

    # ------------------------------------------------------------------
    # 1. #50 double bottom: 4 bays -> 2 bays using v4's REAL racetrack manholes
    # ------------------------------------------------------------------
    mh_handles = ["3566C", "3566D", "3566E", "3566F", "35670", "35671", "35672", "35673", "3567A"]
    long50_handles = ["38AAA", "38AAB", "38AB9"]
    mh_proto = [doc.entitydb.get(h).copy() for h in mh_handles]
    long50_proto = [doc.entitydb.get(h).copy() for h in long50_handles]
    t10_proto = doc.entitydb.get("38CA1").copy()

    old50_int = _interior_entities(
        msp, 13830.0, 18935.0, 11562.0, 12405.0,
        skip_handles={"36FBD", "356D1", "356D4", "36F62", "3641A"},
    )
    for e in old50_int:
        msp.delete_entity(e)
    log["sec50_db_deleted"] = len(old50_int)

    x_cl50, x_ih50 = 13816.7, 18949.7
    w_db = x_ih50 - x_cl50  # 5133.0
    x_sg50 = (x_cl50 + x_ih50) / 2.0  # 16383.2
    V.line(msp, x_sg50, 11556.4, x_sg50, 12410.4, layer="粗实线")
    for k in (1, 2, 4, 5):
        tx = x_cl50 + k * (w_db / 6.0)
        _clone_group(msp, long50_proto, dx=tx - 15218.5, dy=0.0)
    mh_cx0 = 15450.75
    _clone_group(msp, mh_proto, dx=(x_cl50 + x_sg50) / 2.0 - mh_cx0, dy=0.0)
    _clone_group(msp, mh_proto, dx=(x_sg50 + x_ih50) / 2.0 - mh_cx0, dy=0.0)
    for lx in (14100.0, 16660.0):
        c = t10_proto.copy()
        c.dxf.insert = (lx, 12038.4, 0.0)
        msp.add_entity(c)
    b1_mh_cx = (x_cl50 + x_sg50) / 2.0
    for e in msp:
        if e.dxftype() == "LEADER":
            vs = [(float(p[0]), float(p[1])) for p in e.vertices]
            if vs and 15000 < vs[0][0] < 16200 and 12050 < vs[0][1] < 12350:
                vs[0] = (b1_mh_cx + 100.0, 12115.0)
                e.set_vertices([(vx, vy, 0.0) for vx, vy in vs])
    _set_leader_tip(doc, "38AD8", b1_mh_cx - 210.0, 12060.0)
    _set_leader_tip(doc, "356C1", x_sg50, 12410.1)
    for h, dx in (("34681", -600.0), ("34685", -600.0), ("34682", -600.0), ("34683", -600.0)):
        _move_entity(doc.entitydb.get(h), dx, 0.0)
    _move_entity(doc.entitydb.get("38AD9"), -420.0, 0.0)
    _set_leader_tip(doc, "38AD8", 14672.2, 12210.0)
    e_ad8 = doc.entitydb.get("38AD8")
    if e_ad8 is not None:
        e_ad8.set_vertices([(14672.2, 12210.0, 0.0), (14460.0, 12658.6, 0.0), (14920.0, 12658.6, 0.0)])

    # ------------------------------------------------------------------
    # 2. #51 double bottom: 4 bays -> 2 bays using v4's REAL curved-toe brackets
    # ------------------------------------------------------------------
    brk_r_handles = ["36F21", "36F22", "36F23", "36F25", "36F26"]
    brk_l_handles = ["36F0F", "36F10", "36F11", "36F12", "36F13"]
    long51_handles = ["34E26", "36F02", "36F24"]
    brk_r_proto = [doc.entitydb.get(h).copy() for h in brk_r_handles]
    brk_l_proto = [doc.entitydb.get(h).copy() for h in brk_l_handles]
    long51_proto = [doc.entitydb.get(h).copy() for h in long51_handles]
    t10_51_proto = doc.entitydb.get("34912").copy()

    old51_int = _interior_entities(
        msp, 6140.0, 11243.0, 11562.0, 12405.0,
        skip_handles={"349B1", "349B4", "349B6", "3F2AC", "34981", "36ED6",
                      "3497C", "37380", "388E3"},
    )
    for e in old51_int:
        msp.delete_entity(e)
    log["sec51_db_deleted"] = len(old51_int)

    x_ih51, x_cl51 = 6125.7, 11258.7
    x_sg51 = (x_ih51 + x_cl51) / 2.0  # 8692.2
    V.line(msp, x_sg51, 11556.4, x_sg51, 12410.4, layer="粗实线")
    ks51 = [x_ih51 + k * (w_db / 6.0) for k in (1, 2, 4, 5)]
    for tx in ks51:
        _clone_group(msp, long51_proto, dx=tx - 7991.3, dy=0.0)
    _clone_group(msp, brk_r_proto, dx=ks51[0] - 7991.3, dy=0.0)
    _clone_group(msp, brk_l_proto, dx=ks51[1] - 8457.7, dy=0.0)
    _clone_group(msp, brk_r_proto, dx=ks51[2] - 7991.3, dy=0.0)
    _clone_group(msp, brk_l_proto, dx=ks51[3] - 8457.7, dy=0.0)
    for lx in (6360.0, 8920.0):
        c = t10_51_proto.copy()
        c.dxf.insert = (lx, 11996.1, 0.0)
        msp.add_entity(c)
    _delete_handles(doc, msp, ["34E32", "34E43", "36F44"])
    _set_leader_tip(doc, "34693", ks51[2], 12299.8)
    _set_leader_tip(doc, "34695", ks51[2], 11667.0)
    _set_leader_tip(doc, "3497C", x_sg51, 12039.7)
    _set_leader_tip(doc, "37380", ks51[1] + 95.0, 12160.0)
    e_8e3 = doc.entitydb.get("388E3")
    if e_8e3 is not None:
        e_8e3.set_vertices([(ks51[3] + 95.0, 12160.0, 0.0), (10620.0, 12615.0, 0.0), (11050.0, 12615.0, 0.0)])
    _move_entity(doc.entitydb.get("388E4"), -280.0, 0.0)

    # ------------------------------------------------------------------
    # 3. #26 watertight double bottom: 4 bays -> 2 bays + exact bottom/vert dims
    # ------------------------------------------------------------------
    long26_handles = ["38B7C", "38B7D", "38B89"]
    long26_proto = [doc.entitydb.get(h).copy() for h in long26_handles]
    t10_26_proto = doc.entitydb.get("38C9D").copy()

    old26_int = _interior_entities(
        msp, 6140.0, 11243.0, 1580.0, 2420.0,
        skip_handles={"34813", "34810", "3480E", "3481E", "372FB", "37472", "3758B", "3758E"},
    )
    for e in old26_int:
        msp.delete_entity(e)
    log["sec26_db_deleted"] = len(old26_int)

    V.line(msp, x_sg51, 1573.7, x_sg51, 2427.7, layer="粗实线")
    for tx in ks51:
        _clone_group(msp, long26_proto, dx=tx - 7991.3, dy=0.0)
    for sx in ((x_ih51 + x_sg51) / 2.0, (x_sg51 + x_cl51) / 2.0):
        V.line(msp, sx, 1573.7, sx, 2427.7, layer="细实线")
        V.line(msp, sx + 14.0, 1573.7, sx + 14.0, 2427.7, layer="细实线")
    for lx in (6420.0, 8980.0):
        c = t10_26_proto.copy()
        V.set_mtext(c, "11")
        c.dxf.insert = (lx, 2055.4, 0.0)
        msp.add_entity(c)
    _delete_handles(doc, msp, ["38C9D", "38C9C", "38C99", "3738F"])
    _set_leader_tip(doc, "37472", (x_sg51 + x_cl51) / 2.0 + 7.0, 2060.0)
    e_72 = doc.entitydb.get("37472")
    if e_72 is not None:
        e_72.set_vertices([(9975.5, 2060.0, 0.0), (10120.0, 2546.7, 0.0), (10480.0, 2546.7, 0.0)])
    _move_entity(doc.entitydb.get("37473"), 1200.0, 0.0)

    old_bot_dims = ["34756", "34757", "3747E", "374AE", "374C6", "374C9", "374CC",
                    "38BF3", "38BF4", "38BF5", "38C35", "38C36", "38C37"]
    dim_big_src = doc.entitydb.get("38BF5").copy()
    dim_sm_src = doc.entitydb.get("38C35").copy()
    msp.add_entity(dim_big_src)
    msp.add_entity(dim_sm_src)
    _delete_handles(doc, msp, old_bot_dims)

    xs6 = [x_ih51 + k * (w_db / 6.0) for k in range(7)]
    y_top_dim, y_bot_dim = 1280.0, 960.0
    _clone_dim(doc, msp, dim_sm_src.dxf.handle, (5329.2, 1573.7), (x_ih51, 1573.7), (x_ih51, y_top_dim), "610", 0)
    for k in range(6):
        _clone_dim(doc, msp, dim_sm_src.dxf.handle, (xs6[k], 1573.7), (xs6[k + 1], 1573.7),
                   (xs6[k + 1], y_top_dim), "617", 0)
    _clone_dim(doc, msp, dim_big_src.dxf.handle, (4532.7, 1573.7), (x_ih51, 1573.7), (x_ih51, y_bot_dim), "1220", 0)
    _clone_dim(doc, msp, dim_big_src.dxf.handle, (x_ih51, 1573.7), (x_sg51, 1573.7), (x_sg51, y_bot_dim), "1850", 0)
    _clone_dim(doc, msp, dim_big_src.dxf.handle, (x_sg51, 1573.7), (x_cl51, 1573.7), (x_cl51, y_bot_dim), "1850", 0)
    msp.delete_entity(dim_big_src)
    msp.delete_entity(dim_sm_src)

    old_v_dims = ["3469E", "346A4", "346A7", "38D45", "3991A", "346A1", "3F4F2", "346AA"]
    dim_v_src = doc.entitydb.get("346A1").copy()
    msp.add_entity(dim_v_src)
    _delete_handles(doc, msp, old_v_dims)
    _clone_dim(doc, msp, dim_v_src.dxf.handle, (4532.7, 1573.7), (4532.7, 2370.2), (4300.0, 2370.2), "700", 90)
    _clone_dim(doc, msp, dim_v_src.dxf.handle, (4532.7, 2370.2), (4532.7, 5733.2), (4300.0, 5733.2), "2400", 90)
    _clone_dim(doc, msp, dim_v_src.dxf.handle, (4532.7, 5733.2), (4532.7, 8211.2), (4300.0, 8211.2), "2030", 90)
    _clone_dim(doc, msp, dim_v_src.dxf.handle, (4532.7, 1573.7), (4532.7, 8211.2), (4010.0, 8211.2), "5130", 90)
    _clone_dim(doc, msp, dim_v_src.dxf.handle, (4532.7, 1573.7), (6125.7, 9086.1), (3720.0, 9086.1), "6130", 90)
    msp.delete_entity(dim_v_src)
    log["sec26_dims_rebuilt"] = True

    # ------------------------------------------------------------------
    # 4. #50 wing tank: remove upper & lower extra stringers; keep BL+3100
    # ------------------------------------------------------------------
    upper_extra = ["356AD", "356AE", "3723B", "3723C", "3723D", "3723E", "3723F", "37240", "37241",
                   "39911", "37349"]
    lower_extra = ["356B1", "356B2", "356B3", "356B4",
                   "3582E", "3582F", "35830", "35831", "35832", "35833", "35834",
                   "35835", "35836", "35837", "3583C", "3583D",
                   "358A8", "358A9", "398FC", "398FE",
                   "37330", "3732F", "39902", "39903", "3F457"]
    log["sec50_wing_deleted"] = _delete_handles(doc, msp, upper_extra + lower_extra)

    # ------------------------------------------------------------------
    # 5. Bracket labels: -10x100 -> t=10 + fix Detail II/III/IV specs
    # ------------------------------------------------------------------
    bracket_t10 = [
        "34698", "388E4", "34914", "34919", "349A1", "349A7", "3F28C", "37407",
        "35890", "38CFC", "37CCE", "3736F",
        "37F03", "37F0D", "37F15", "3F32D",
        "376F2", "37965", "37968", "37D17", "37D1B", "37D05", "37D1F", "37E5E", "37E62", "39480", "38054",
    ]
    for h in bracket_t10:
        e = doc.entitydb.get(h)
        if e is not None:
            V.set_mtext(e, "t=10")
    for h_web in ("37968", "37E5E", "39480", "37E62"):
        ew = doc.entitydb.get(h_web)
        if ew is not None:
            V.set_mtext(ew, "T{\\H0.7x;\\S275×8/140×8;}")
    e_aa0 = doc.entitydb.get("38AA0")
    if e_aa0 is not None:
        V.set_mtext(e_aa0, "350×12+FB100×12")
    e_343 = doc.entitydb.get("3F343")
    if e_343 is not None:
        V.set_mtext(e_343, "T{\\H0.7x;\\S225×8/140×8;}")
    e_357 = doc.entitydb.get("3F357")
    if e_357 is not None:
        V.set_mtext(e_357, "T{\\H0.7x;\\S275×8/140×8;}")
    e_296 = doc.entitydb.get("3F296")
    if e_296 is not None:
        V.set_mtext(e_296, "T{\\H0.7x;\\S275×8/140×8;}")

    # ------------------------------------------------------------------
    # 6. Fix 7 small visual collisions + semantic lookup for cad_plan1 entities
    # ------------------------------------------------------------------
    _delete_handles(doc, msp, ["385A9"])
    _move_entity(doc.entitydb.get("349A7"), -180.0, -280.0)
    _set_dim_text_mid(doc, "37AD6", 13680.0, 4120.0)
    _set_dim_text_mid(doc, "37B64", 13680.0, 3836.0)
    _set_dim_text_mid(doc, "37C54", 13680.0, 3540.0)
    _set_dim_text_mid(doc, "37D9E", 19780.0, 3980.0)
    _set_dim_text_mid(doc, "37DC7", 19780.0, 3660.0)
    _set_dim_text_mid(doc, "37D20", 18892.7, 3090.0)
    _move_entity(doc.entitydb.get("3789D"), 140.0, 60.0)
    for h, cx in (("37A3E", 24386.85), ("37A62", 25979.85)):
        e = doc.entitydb.get(h)
        if e is not None:
            e.dxf.height = 62.0
            e.dxf.width = 0.65
            e.dxf.insert = (cx - 122.0, 13095.0, 0.0)
            if e.dxf.hasattr("align_point"):
                e.dxf.align_point = (cx - 122.0, 13095.0, 0.0)
    e_61c = doc.entitydb.get("3461C")
    if e_61c is not None:
        V.set_mtext(e_61c, "船底纵骨")
        e_61c.dxf.insert = (24560.0, 9910.0, 0.0)
    _move_entity(doc.entitydb.get("384DB"), 0.0, -140.0)

    # Semantic lookup: top-right 7-line summary block
    summary_ents = _find_summary_lines(msp)
    y_top, dy = 20230.0, 122.0
    for idx, e in enumerate(summary_ents):
        e.dxf.height = 86.0
        ny = y_top - idx * dy
        e.dxf.insert = (23050.0, ny, 0.0)
        if e.dxf.hasattr("align_point"):
            e.dxf.align_point = (23050.0, ny, 0.0)

    # Semantic lookup: 主要尺度 table (header + 7 rows = 15 TEXT entities)
    dim_tbl_ents = _find_dim_table_entities(msp)
    for e in dim_tbl_ents:
        _move_entity(e, 0.0, -150.0)

    # Semantic lookup: blank titleblock placeholder names
    tb_ents = _find_titleblock_placeholders(msp)
    for e in tb_ents:
        msp.delete_entity(e)

    # V7 standards: $INSUNITS=4 (mm) and zero superscript ² (cm² -> cm2)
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
        "summary_lines": len(summary_ents),
        "dim_table_texts": len(dim_tbl_ents),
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
    print("[v6_midship] saved", dst_dxf, json.dumps(log, ensure_ascii=False), flush=True)
    return log


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="v6 surgical in-place midship DXF builder")
    ap.add_argument("--src", required=True, help="Plan 1 (v4) midship DXF input")
    ap.add_argument("--dst", required=True, help="v6 midship DXF output")
    ap.add_argument("--log", default="", help="Optional JSON log path")
    args = ap.parse_args(argv)
    build_midship(Path(args.src), Path(args.dst), Path(args.log) if args.log else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
