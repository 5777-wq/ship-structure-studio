#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R3V5 Gate: True-topology & overlap verification for v5-R2 CAD deliverables.

Replaces retention-only checking with explicit structural topology assertions:
- V5.01_files: DXF (and DWG/PDF/PNG unless --no-autocad) present & non-empty
- V5.02_midship_section_topology: #51 open bracket floor (0 ellipses), #50 solid floor
  (2 ellipses 380x500 + title '#'), #26 watertight floor (0 ellipses, -10x100 stiffeners),
  vertical chain 700+2400+2030=5130 & 6216.9, bottom chain 6x617 / 2x1850 / 1220, shell/strake ticks
- V5.03_midship_details_and_labels: Detail II (140x8 not 120x8, T275, 1xt=10), Detail III
  (T275, no L90x56x6, 3x20), Detail IV (3xT275, 2xt=10), Detail V (L90x56x6, T225x8/120x8),
  open detail without stray dash, -10x100 restricted to opening/watertight floor
- V5.04_basic_hatch_and_bottom: single continuous hatch 7400x29500 + 4xR900 + t=18 corner inserts
  (empty mid-hatch strip), bottom inner hull exact +-3700 (0 old +-4150), side girders +-1850 (2),
  0 old +-2800 shaft CLs, 0 residual 500/1000 box, 0 fake 617 deck dims
- V5.05_basic_fr46_and_ends: Fr46 strictly inside wing tanks (0 cargo-hold penetration),
  LOA=58800, 22 fore frames @500, fore/aft single-skin spec rows without inner-hull rows,
  profile DB=700, profile deck/coaming aligned (5130/5716.9/6216.9)
- V5.06_basic_deckhouse_and_stern: two-tier deckhouse (41740 / 44190, note5 clearance >= 300 mm),
  stern twin-screw note present
- V5.07_forbidden_and_pdf_overlaps: zero forbidden/old-ship/AI/garble tokens in DXF & PDF;
  when PDFs exist, ZERO unexpected text overlaps on BOTH midship and basic sheets.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import traceback
from datetime import datetime
from pathlib import Path

import ezdxf
from ezdxf import bbox as ezbbox

S = 50.0 / 60.0
RD = 60616.0
CL51, BL51 = 11258.7, 13600.0
CL50, BL50 = 14400.0, 13600.0
CL26, BL26 = 11258.7, 3150.0

MID_DXF_NAME = "中横剖面图-宁东湖282.dxf"
MID_DWG_NAME = "中横剖面图-宁东湖282.dwg"
MID_PDF_NAME = "中横剖面图-宁东湖282.pdf"
MID_PNG_NAME = "中横剖面图-宁东湖282.png"
BAS_DXF_NAME = "基本结构图-宁东湖282.dxf"
BAS_DWG_NAME = "基本结构图-宁东湖282.dwg"
BAS_PDF_NAME = "基本结构图-宁东湖282.pdf"
BAS_PNG_NAME = "基本结构图-宁东湖282.png"

FORBIDDEN = [
    "Stage", "A+B", "Plan 1", "v4_", "模板", "母版", "融合", "终审", "候选",
    ".json", ".py", "(P01)", "(P47)", "(ER01)", "(ER07)", "(EN01)", "(EN06)",
    "h_db", "z_n", "V_D", "\u90a6\u7ed2", "?", "#81", "#89", "#96", "#60", "#110", "#57",
    "36a", "350X450", "400X500", "8300X31200", "[16", "[20a", "%%c133X6",
    "L6X150", "L6X160", "L6X195", "L6X400", "L6X600", "L75x56x6", "L100X63",
    "t=6", "10x270", "12x500", "8x300", "HH40023", "HH4612", "1:50",
]


def _zdeck(y):
    return 5330.0 - RD + math.sqrt(max(0.0, RD * RD - y * y))


ZD3700 = _zdeck(3700.0)
COAM_TOP = ZD3700 + 1000.0
COAM_STIFF = ZD3700 + 500.0


def plain(raw: str) -> str:
    s = str(raw or "")
    for pat in (r"\\[fF][^;]*;", r"\\[Hh][^;]*;", r"\\[Cc][^;]*;", r"\\[Aa][^;]*;", r"\\pt[^;]*;", r"\\p[^;]*;"):
        s = re.sub(pat, "", s)
    s = s.replace("\\S", "").replace("{", "").replace("}", "").replace(";", "").replace("\\P", " ")
    return s.strip()


def scan_forbidden(blob: str):
    hits = [tok for tok in FORBIDDEN if tok in blob]
    for tok in ("965", "1057", "7760", "1581"):
        if re.search(r"(?<![0-9])" + tok + r"(?![0-9])", blob):
            hits.append(tok)
    return hits


def collect_texts(doc):
    out = []
    for e in doc.modelspace():
        t = e.dxftype()
        if t == "TEXT":
            raw = e.dxf.text
            out.append({"h": e.dxf.handle, "t": t, "layer": e.dxf.layer,
                        "x": float(e.dxf.insert[0]), "y": float(e.dxf.insert[1]),
                        "raw": raw, "plain": plain(raw)})
        elif t == "MTEXT":
            raw = e.text
            out.append({"h": e.dxf.handle, "t": t, "layer": e.dxf.layer,
                        "x": float(e.dxf.insert[0]), "y": float(e.dxf.insert[1]),
                        "raw": raw, "plain": plain(raw)})
        elif t == "DIMENSION":
            raw = str(e.dxf.get("text", ""))
            out.append({"h": e.dxf.handle, "t": t, "layer": e.dxf.layer,
                        "x": float(e.dxf.defpoint[0]), "y": float(e.dxf.defpoint[1]),
                        "raw": raw, "plain": plain(raw)})
    return out


def pdf_spans(pdf_path: Path):
    import pymupdf as fitz
    doc = fitz.open(str(pdf_path))
    pg = doc[0]
    mm = 25.4 / 72.0
    spans = []
    for b in pg.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                t = s["text"].strip()
                if t:
                    x0, y0, x1, y1 = s["bbox"]
                    spans.append((t, x0 * mm, y0 * mm, x1 * mm, y1 * mm))
    page_mm = (pg.rect.width * mm, pg.rect.height * mm)
    n_draw = len(pg.get_drawings())
    doc.close()
    return spans, page_mm, n_draw


def overlap_pairs(spans):
    out = []
    for i in range(len(spans)):
        for j in range(i + 1, len(spans)):
            a, b = spans[i], spans[j]
            ix = min(a[3], b[3]) - max(a[1], b[1])
            iy = min(a[4], b[4]) - max(a[2], b[2])
            if ix > 0.25 and iy > 0.25:
                out.append((round(ix * iy, 1), a[0], round(a[1], 1), round(a[2], 1),
                            b[0], round(b[1], 1), round(b[2], 1)))
    out.sort(reverse=True)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="R3V5 true-topology CAD gate")
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--spec", default=None)
    ap.add_argument("--offsets", default=None)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--gate-out", default=None)
    ap.add_argument("--no-autocad", action="store_true")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    gate_out = Path(args.gate_out).resolve() if args.gate_out else (out_dir / "gates" / "r3v5_report.json")
    checks = []

    def chk(cid, desc, ok, detail="", values=None):
        rec = {"id": cid, "desc": desc, "pass": bool(ok), "detail": detail}
        if values is not None:
            rec["values"] = values
        checks.append(rec)
        print(f"[r3v5] {'PASS' if ok else 'FAIL'} {cid}: {detail[:180]}", flush=True)
        return bool(ok)

    try:
        m_dxf, b_dxf = out_dir / MID_DXF_NAME, out_dir / BAS_DXF_NAME
        m_pdf, b_pdf = out_dir / MID_PDF_NAME, out_dir / BAS_PDF_NAME
        m_dwg, b_dwg = out_dir / MID_DWG_NAME, out_dir / BAS_DWG_NAME
        m_png, b_png = out_dir / MID_PNG_NAME, out_dir / BAS_PNG_NAME

        # V5.01 files
        req = [(m_dxf, 50000), (b_dxf, 50000)]
        if not args.no_autocad:
            req += [(m_dwg, 20000), (b_dwg, 20000), (m_pdf, 30000), (b_pdf, 30000),
                    (m_png, 100000), (b_png, 100000)]
        file_det = [f"{p.name}={p.stat().st_size if p.exists() else 0}" for p, _ in req]
        ok_files = all(p.exists() and p.stat().st_size > mn for p, mn in req)
        chk("V5.01_files", "v5-R2 图纸文件齐全且体积达标", ok_files, "; ".join(file_det))

        dm = ezdxf.readfile(str(m_dxf))
        db = ezdxf.readfile(str(b_dxf))
        mmsp, bmsp = dm.modelspace(), db.modelspace()
        mt = collect_texts(dm)
        bt = collect_texts(db)
        m_blob = " | ".join((x["raw"] + " " + x["plain"]) for x in mt)
        b_blob = " | ".join((x["raw"] + " " + x["plain"]) for x in bt)

        # V5.02 midship section topology
        ell = [e for e in mmsp if e.dxftype() == "ELLIPSE"]
        arcs = [e for e in mmsp if e.dxftype() == "ARC"]
        lines = [e for e in mmsp if e.dxftype() == "LINE"]
        geo = {}
        for name, (cl, bl, d) in (("51", (CL51, BL51, -1)), ("50", (CL50, BL50, 1)), ("26", (CL26, BL26, -1))):
            def P(y, z, cl=cl, bl=bl, d=d):
                return (cl + d * y * S, bl + z * S)
            e_ok = sum(1 for yc in (925.0, 2775.0)
                       if any(abs(e.dxf.center.x - P(yc, 350.0)[0]) < 3 and abs(e.dxf.center.y - P(yc, 350.0)[1]) < 3 for e in ell))
            bilge_ok = any(abs(e.dxf.radius - 450 * S) < 2 and abs(e.dxf.center.x - P(4470, 450)[0]) < 3
                           and abs(e.dxf.center.y - P(4470, 450)[1]) < 3 for e in arcs)
            camber_ok = sum(1 for e in arcs if abs(e.dxf.radius - RD * S) < 20
                            and abs(e.dxf.center.x - P(0, 5330)[0]) < 60
                            and abs(e.dxf.center.y - P(0, 5330 - RD)[1]) < 120)

            def has_v(yl, z0, z1, P=P):
                xv = P(yl, 0)[0]
                return any(e.dxf.layer in ("粗实线", "细实线")
                           and abs(e.dxf.start.x - e.dxf.end.x) <= 1 and abs(e.dxf.start.x - xv) <= 3
                           and min(e.dxf.start.y, e.dxf.end.y) <= P(0, z0)[1] + 30
                           and max(e.dxf.start.y, e.dxf.end.y) >= P(0, z1)[1] - 30 for e in lines)

            def has_h(zv, xa, xb, P=P):
                yv = P(0, zv)[1]
                x1, x2 = sorted((P(xa, 0)[0], P(xb, 0)[0]))
                return any(e.dxf.layer in ("粗实线", "细实线")
                           and abs(e.dxf.start.y - e.dxf.end.y) <= 1 and abs(e.dxf.start.y - yv) <= 3
                           and min(e.dxf.start.x, e.dxf.end.x) <= x1 + 5
                           and max(e.dxf.start.x, e.dxf.end.x) >= x2 - 5 for e in lines)

            geo[name] = {
                "ellipses": e_ok, "bilge": bilge_ok, "camber": camber_ok >= 2,
                "inner_hull": has_v(3700, 700, 5100), "shell": has_v(4920, 500, 5000),
                "side_girder": has_v(1850, 0, 700), "inner_bottom": has_h(700, 300, 3500),
                "coaming_v": has_v(3700, ZD3700, COAM_TOP),
                "keel_tick": has_v(500, 0, 90), "sheer_tick": has_h(4330, 4780, 4920),
                "deck_edge_tick": has_v(3920, _zdeck(3920) - 80, _zdeck(3920) - 2),
                "inner_ticks": has_h(1726, 3560, 3700) and has_h(4361, 3560, 3700),
                "bh_strake": has_h(2200, 0, 3700) if name == "26" else True,
            }
        sec50_hash = any(x["plain"].strip() == "#" and 14800 <= x["x"] <= 15600 and 19900 <= x["y"] <= 20400 for x in mt)
        dims_m = [e for e in mmsp if e.dxftype() == "DIMENSION"]

        def dims_with(txt, angle=None):
            return [e for e in dims_m if str(e.dxf.get("text", "")).strip() == txt
                    and (angle is None or abs(float(e.dxf.get("angle", 0)) - angle) <= 0.1)]

        vchain = {}
        for txt, (z0, z1) in {"700": (0, 700), "2400": (700, 3100), "2030": (3100, 5130),
                              "1000": (ZD3700, COAM_TOP), "5130": (0, 5130), "6216.9": (0, COAM_TOP)}.items():
            ya, yb = BL26 + z0 * S, BL26 + z1 * S
            vchain[txt] = any(abs(min(e.dxf.defpoint2.y, e.dxf.defpoint3.y) - ya) < 2
                              and abs(max(e.dxf.defpoint2.y, e.dxf.defpoint3.y) - yb) < 2 for e in dims_with(txt, 90))
        c617 = sum(1 for e in dims_with("617", 0) if abs(e.dxf.defpoint.y - (BL26 - 245)) < 2
                   and abs(abs(e.dxf.defpoint3.x - e.dxf.defpoint2.x) - 1850 * S / 3) < 2)
        c1850 = sum(1 for e in dims_with("1850", 0) if abs(e.dxf.defpoint.y - (BL26 - 520)) < 2
                    and abs(abs(e.dxf.defpoint3.x - e.dxf.defpoint2.x) - 1850 * S) < 2)
        c1220 = sum(1 for e in dims_with("1220", 0) if abs(e.dxf.defpoint.y - (BL26 - 520)) < 2
                    and abs(abs(e.dxf.defpoint3.x - e.dxf.defpoint2.x) - 1220 * S) < 2)
        ok_m_topo = (
            geo["51"]["ellipses"] == 0 and geo["50"]["ellipses"] == 2 and geo["26"]["ellipses"] == 0
            and sec50_hash
            and all(all(v for k, v in g.items() if k != "ellipses") for g in geo.values())
            and all(vchain.values()) and c617 == 6 and c1850 == 2 and c1220 == 1
        )
        chk("V5.02_midship_section_topology",
            "中横三剖面拓扑：#51组合肋板(0孔)、#50双人孔(2孔+#)、#26水密(0孔)、竖链/底链与板列分界",
            ok_m_topo,
            f"ell={[geo[k]['ellipses'] for k in ('51','50','26')]} sec50#={sec50_hash} vchain={all(vchain.values())} bot=({c617},{c1850},{c1220})",
            {"geo": geo, "vchain": vchain, "bottom_chain": {"617": c617, "1850": c1850, "1220": c1220}})

        # V5.03 midship details & labels
        def in_box(x, y, x0, x1, y0, y1):
            return x0 <= x <= x1 and y0 <= y <= y1
        d2 = [x for x in mt if in_box(x["x"], x["y"], 17000, 21500, 6800, 10200)]
        d3 = [x for x in mt if in_box(x["x"], x["y"], 13000, 16800, 2300, 6400)]
        d4 = [x for x in mt if in_box(x["x"], x["y"], 16800, 21500, 2200, 6400)]
        d5 = [x for x in mt if in_box(x["x"], x["y"], 22500, 26300, 4400, 9000)]
        neg = [x for x in mt if x["plain"].strip() == "-10×100"]
        neg_bad = [x for x in neg if not ((22500 <= x["x"] <= 28200 and 11800 <= x["y"] <= 14700)
                                          or (8500 <= x["x"] <= 11300 and 3150 <= x["y"] <= 7500))]
        lab20 = sum(1 for x in mt if x["plain"].strip() == "20" and 12900 <= x["x"] <= 13300)
        ok_det = (
            any("225×8/140×8" in x["raw"] for x in d2) and not any("225×8/120×8" in x["raw"] for x in d2)
            and any("275×8/140×8" in x["raw"] for x in d2) and sum(1 for x in d2 if x["plain"].strip() == "t=10") == 1
            and any("275×8/140×8" in x["raw"] for x in d3) and any("L125×80×8" in x["plain"] for x in d3)
            and not any("L90×56×6" in x["plain"] for x in d3) and lab20 == 3
            and sum(1 for x in d4 if "275×8/140×8" in x["raw"]) == 3 and sum(1 for x in d4 if x["plain"].strip() == "t=10") == 2
            and any("225×8/120×8" in x["raw"] for x in d5) and any("L90×56×6" in x["plain"] for x in d5)
            and len(neg) == 3 and len(neg_bad) == 0 and dm.entitydb.get("3464A") is None
            and not any(("船海1班" in x["plain"] or "指导教师" in x["plain"]) for x in mt)
            and "NDH282-110-04" in m_blob and "1:60" in m_blob and "加强筋 -10×100" in m_blob
        )
        chk("V5.03_midship_details_and_labels",
            "放大图 I-V 规格与肘板 t=10 准确、无多余 -10×100 / 短横线、比例 1:60 与图号正确",
            ok_det,
            f"neg={len(neg)}(bad={len(neg_bad)}) lab20={lab20} d4_T275={sum(1 for x in d4 if '275×8/140×8' in x['raw'])} d4_t10={sum(1 for x in d4 if x['plain'].strip()=='t=10')}")

        # V5.04 basic hatch & bottom
        barcs = [e for e in bmsp if e.dxftype() == "ARC"]
        r900 = sum(1 for e in barcs if abs(e.dxf.radius - 900) < 1)
        r1350 = sum(1 for e in barcs if abs(e.dxf.radius - 1350) < 1)
        strip_ent = [
            e.dxf.handle for e in bmsp
            if e.dxf.layer != "图框" and e.dxftype() in ("LINE", "LWPOLYLINE", "ARC", "TEXT", "MTEXT", "DIMENSION")
            and (lambda bb: bb.has_data and bb.extmin.x > 35450 and bb.extmax.x < 36550 and bb.extmin.y > 21900 and bb.extmax.y < 29150)(ezbbox.extents([e]))
        ]

        def hlong(yv):
            return sum(1 for e in bmsp if e.dxftype() == "LINE"
                       and abs(e.dxf.start.y - yv) < 0.5 and abs(e.dxf.end.y - yv) < 0.5
                       and abs(e.dxf.end.x - e.dxf.start.x) > 20000.0)

        sg1850 = sum(1 for e in bmsp if e.dxftype() == "LINE" and e.dxf.layer == "粗单点"
                     and abs(e.dxf.start.y - e.dxf.end.y) < 0.5
                     and abs(abs(e.dxf.start.y - 12945.2) - 1850.0) < 0.5
                     and abs(e.dxf.end.x - e.dxf.start.x) > 25000.0)
        deck_n = hlong(20610.7) + hlong(30450.7)
        bot_n = hlong(8025.2) + hlong(17865.2)
        in_3700 = hlong(12945.2 - 3700.0) + hlong(12945.2 + 3700.0)
        in_old = sum(hlong(y) for y in (12945.2 - 4150.0, 12945.2 + 4150.0, 12945.2 - 4116.4, 12945.2 + 4116.4))
        old_5400 = sum(hlong(y) for y in (20130.7, 30930.7, 7545.2, 18345.2))
        resid_box = sum(1 for h in ("647C0", "647C1", "647C2", "647C3", "647C4", "647C5", "67A77", "67A8F") if db.entitydb.get(h) is not None)
        fake_617 = sum(1 for h in ("678A9", "678D1", "678E7", "678FD", "67913") if db.entitydb.get(h) is not None)
        old_shaft = sum(1 for h in ("6710C", "6710D") if db.entitydb.get(h) is not None)
        ok_hb = (
            r900 == 4 and r1350 == 4 and len(strip_ent) == 0
            and deck_n == 2 and bot_n == 2 and in_3700 >= 2 and in_old == 0 and old_5400 == 0
            and sg1850 == 2 and resid_box == 0 and fake_617 == 0 and old_shaft == 0
            and "7400×29500" in b_blob and "R900" in b_blob and "角隅加厚板 t=18" in b_blob
        )
        chk("V5.04_basic_hatch_and_bottom",
            "基本图单一大舱口 7400×29500/R900/t=18、舱底内舷±3700、旁桁材±1850、无残框/假617/旧轴线",
            ok_hb,
            f"r900={r900} r1350={r1350} strip={len(strip_ent)} in3700={in_3700} old4150={in_old} sg1850={sg1850} resid={resid_box} fake617={fake_617} oldShaft={old_shaft}")

        # V5.05 basic Fr46, longitudinal ends, single-skin rows, profile DB/deck
        fr46 = [e for e in bmsp if e.dxftype() == "LINE" and abs(e.dxf.start.x - 31799.9) < 1 and abs(e.dxf.end.x - 31799.9) < 1]
        fr46_pen = []
        for e in fr46:
            if e.dxf.layer != "细双点":
                continue
            ylo, yhi = sorted((float(e.dxf.start.y), float(e.dxf.end.y)))
            if 21831.0 < ylo < 29230.0 or 21831.0 < yhi < 29230.0 or (ylo <= 21831.0 and yhi >= 29230.0):
                fr46_pen.append(("deck", e.dxf.handle))
            if 9246.0 < ylo < 16644.0 or 9246.0 < yhi < 16644.0 or (ylo <= 9246.0 and yhi >= 16644.0):
                fr46_pen.append(("bottom", e.dxf.handle))
        fr46_dw = sum(1 for e in fr46 if e.dxf.layer == "细双点" and (
            (abs(min(e.dxf.start.y, e.dxf.end.y) - 29230.7) < 2 and abs(max(e.dxf.start.y, e.dxf.end.y) - 30450.7) < 2) or
            (abs(min(e.dxf.start.y, e.dxf.end.y) - 20610.7) < 2 and abs(max(e.dxf.start.y, e.dxf.end.y) - 21830.7) < 2)))
        fr46_bw = sum(1 for e in fr46 if e.dxf.layer == "细双点" and (
            (abs(min(e.dxf.start.y, e.dxf.end.y) - (12945.2 + 3700.0)) < 2 and abs(max(e.dxf.start.y, e.dxf.end.y) - (12945.2 + 4920.0)) < 2) or
            (abs(min(e.dxf.start.y, e.dxf.end.y) - (12945.2 - 4920.0)) < 2 and abs(max(e.dxf.start.y, e.dxf.end.y) - (12945.2 - 3700.0)) < 2)))
        prof_cu = [ezbbox.extents([e]) for e in bmsp if e.dxf.layer == "粗实线"]
        prof_cu = [(bb.extmin.x, bb.extmax.x) for bb in prof_cu if bb.has_data and bb.extmin.y >= 33500.0 and bb.extmax.y <= 40600.0]
        stern_min = round(min(a for a, _ in prof_cu), 1)
        bow_max = round(max(b for _, b in prof_cu), 1)
        fore_v = sorted({round(float(e.dxf.start.x), 1) for e in bmsp if e.dxftype() == "LINE"
                         and abs(e.dxf.start.x - e.dxf.end.x) < 0.5
                         and 8000.0 <= min(e.dxf.start.y, e.dxf.end.y) and max(e.dxf.start.y, e.dxf.end.y) <= 17900.0
                         and 50500.0 < e.dxf.start.x < 62000.0})
        exp_f = [round(50999.9 + 500.0 * i, 1) for i in range(22)]
        inner_left = sum(1 for x in bt if any(k in x["plain"] for k in ("内舷肋骨", "内舷强肋骨", "内舷壁水平桁"))
                         and x["y"] >= 30500 and (x["x"] < 17500 or x["x"] > 52000))
        db_lines = [round(float(e.dxf.start.y), 1) for e in bmsp
                    if e.dxftype() == "LINE" and abs(e.dxf.start.y - e.dxf.end.y) < 0.5
                    and 34000.0 < e.dxf.start.y < 35000.0 and abs(e.dxf.end.x - e.dxf.start.x) > 20000.0]
        new_db = [y for y in db_lines if 34410.0 <= y <= 34460.0]
        old_db = [y for y in db_lines if 34315.0 <= y <= 34360.0]
        ok_f = (
            len(fr46_pen) == 0 and fr46_dw == 2 and fr46_bw == 2
            and abs(stern_min - 3599.9) < 1.0 and abs(bow_max - 62399.9) < 1.0
            and fore_v == exp_f and inner_left == 0 and len(new_db) == 2 and len(old_db) == 0
            and sum(1 for x in bt if "Fr46 舷舱非水密制荡舱壁" in x["plain"]) >= 3
            and "L125×125×10" in b_blob and "325×10/100×10" in b_blob
        )
        chk("V5.05_basic_fr46_and_ends",
            "Fr46 仅限舷舱(0贯舱)、LOA=58800、Fr78~99 共22肋位@500、首尾单壳无内舷、纵剖双底700",
            ok_f,
            f"fr46_pen={fr46_pen} dw={fr46_dw} bw={fr46_bw} loa={bow_max-stern_min:.1f} fore_ok={fore_v==exp_f} inner_left={inner_left} db={new_db}")

        # V5.06 deckhouse & stern twin-screw
        dh_r1 = any(e.dxftype() == "LINE" and e.dxf.layer == "粗实线"
                    and abs(e.dxf.start.y - 41740.0) < 2.0 and abs(e.dxf.end.y - 41740.0) < 2.0
                    and abs(e.dxf.end.x - e.dxf.start.x) >= 9900.0 for e in bmsp)
        dh_r2 = any(e.dxftype() == "LINE" and e.dxf.layer == "粗实线"
                    and abs(e.dxf.start.y - 44190.0) < 2.0 and abs(e.dxf.end.y - 44190.0) < 2.0
                    and abs(e.dxf.end.x - e.dxf.start.x) >= 5900.0 for e in bmsp)
        note5_ys = [x["y"] for x in bt if x["plain"].startswith("5. 舷顶列板")]
        clr = round((note5_ys[0] - 76.0) - 44190.0, 1) if note5_ys else -1.0
        ok_dh = dh_r1 and dh_r2 and clr >= 300.0 and "双桨 y=±2450 投影" in b_blob
        chk("V5.06_basic_deckhouse_and_stern",
            "两层甲板室（一层 41740 / 二层 44190 / 注5间距≥300）与双桨虚线投影标注",
            ok_dh,
            f"dh_r1={dh_r1} dh_r2={dh_r2} note5_clearance_mm={clr} twin_screw={'双桨 y=±2450 投影' in b_blob}")

        # V5.07 forbidden & PDF overlaps
        mf_dxf = scan_forbidden(m_blob)
        bf_dxf = scan_forbidden(b_blob)
        mf_pdf, bf_pdf = [], []
        m_ov_unexp, b_ov_unexp = [], []
        if not args.no_autocad and m_pdf.exists() and b_pdf.exists():
            mspans, _, _ = pdf_spans(m_pdf)
            bspans, _, _ = pdf_spans(b_pdf)
            mf_pdf = scan_forbidden(" ".join(s[0] for s in mspans))
            bf_pdf = scan_forbidden(" ".join(s[0] for s in bspans))
            mov = overlap_pairs(mspans)
            m_ov_unexp = [o for o in mov if not ("#" in o[1] or "#" in o[4] or o[1] in ("7400×29500", "R900") or o[4] in ("7400×29500", "R900"))]
            b_ov_unexp = overlap_pairs(bspans)
        ok_ov = (not mf_dxf and not bf_dxf and not mf_pdf and not bf_pdf
                 and len(m_ov_unexp) == 0 and len(b_ov_unexp) == 0)
        chk("V5.07_forbidden_and_pdf_overlaps",
            "旧船/AI/乱码黑名单 == 0 且两张 PDF 非预期文字重叠 == 0",
            ok_ov,
            f"forb_dxf=({mf_dxf},{bf_dxf}) forb_pdf=({mf_pdf},{bf_pdf}) ov_mid={len(m_ov_unexp)} ov_bas={len(b_ov_unexp)}",
            {"mid_unexp_ov": m_ov_unexp[:10], "bas_unexp_ov": b_ov_unexp[:10]})

    except Exception as exc:
        chk("V5.99_gate_exception", "门禁执行无异常", False, f"{exc}\n{traceback.format_exc()[-1200:]}")

    overall = all(c["pass"] for c in checks) and len(checks) > 0
    rep = {
        "schema": "ship-structure-studio.r3v5_report.v1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "gate": "R3V5",
        "out_dir": str(out_dir),
        "overall_pass": overall,
        "summary": {
            "total": len(checks),
            "passed": sum(1 for c in checks if c["pass"]),
            "failed": [c["id"] for c in checks if not c["pass"]],
        },
        "checks": checks,
    }
    gate_out.parent.mkdir(parents=True, exist_ok=True)
    gate_out.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[r3_v5_topology_gate] overall_pass={overall} passed={rep['summary']['passed']}/{len(checks)} -> {gate_out}")
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
