#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R3V6 Gate: Verification for v6 surgical in-place CAD deliverables.

Checks (6):
- V6.01_files: DXF (and DWG/PDF/PNG unless --no-autocad) present & non-empty
- V6.02_midship_topology: 2-bay double bottom on #50/#51/#26 (exact mid side
  girders), #26 bottom dims (610, 6x617, 1220, 2x1850) & vertical chain
  (700, 2400, 2030, 5130, 6130), BL+3100 single wing stringer (extra deleted),
  #50 racetrack manholes retained
- V6.03_midship_details_and_notes: duplicate 385A9 deleted, #51 bottom leaders
  preserved, 380x500 oval texts shrunk/centered (h=62, w=0.65), Detail II/III/IV
  specs accurate, top-right 7-line summary stacked below border, titleblock
  placeholders blanked
- V6.04_basic_hatch_fr46_and_hull: single continuous 7400x29500 hatchway
  (4xR900, 4xR1350 corner inserts, empty mid-hatch strip), side girders y=+-1850,
  Fr46 wash bulkhead strictly in wing tanks (0 penetration), residual box / fake
  617 dims / old shaft CLs deleted
- V6.05_basic_specs_and_bottom_bar: fore/aft single-skin inner-hull rows deleted,
  L125x125x10 & T325x10/100x10 & 700x10 @1800 & @500 present, stray bottom dashes
  deleted, notes 4/5 & right-side 4 notes synced, titleblock blanked
- V6.06_forbidden_and_pdf_check: zero typo/AI/host-path/old-ship tokens in DXF
  & PDF; when PDFs exist, paper size matches A2/A1 and vector drawings meet
  mother-preserved richness thresholds (midship >= 1400, basic >= 20000).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import traceback
from datetime import datetime
from pathlib import Path

import ezdxf
from ezdxf import bbox as ezbbox

MID_DXF_NAME = "中横剖面图-宁东湖282.dxf"
MID_DWG_NAME = "中横剖面图-宁东湖282.dwg"
MID_PDF_NAME = "中横剖面图-宁东湖282.pdf"
MID_PNG_NAME = "中横剖面图-宁东湖282.png"
BAS_DXF_NAME = "基本结构图-宁东湖282.dxf"
BAS_DWG_NAME = "基本结构图-宁东湖282.dwg"
BAS_PDF_NAME = "基本结构图-宁东湖282.pdf"
BAS_PNG_NAME = "基本结构图-宁东湖282.png"

FORBIDDEN = [
    "Stage", "A+B", "Plan 1", "v4_", "v6_", ".json", ".py",
    "\u90a6\u7ed2", "HH40023", "HH4612",
]
HOST_PATH_RE = re.compile(r"[A-Za-z]:\\")

FOREAFT_DELETE = [
    "6787B", "6787E", "67879", "6787A", "6787C", "6787D",
    "67862", "67865", "6785F", "67860", "67863", "67864",
]
PROFILE_RESIDUAL_BOX = ["647C0", "647C1", "647C2", "647C3", "647C4", "647C5", "67A77", "67A8F"]
FAKE_617_DIMS = ["678A9", "678D1", "678E7", "678FD", "67913"]
OLD_SHAFT_CL = ["6710C", "6710D"]
STRAY_BOTTOM_BAR_LINES = ["6782F", "6784C", "6784E", "67850"]
EXTRA_WING_STRINGERS = ["356AD", "356AE", "356B1", "356B2", "356B3", "356B4"]


def plain(raw: str) -> str:
    s = str(raw or "")
    for pat in (r"\\[fF][^;]*;", r"\\[Hh][^;]*;", r"\\[Cc][^;]*;", r"\\[Aa][^;]*;", r"\\pt[^;]*;", r"\\p[^;]*;"):
        s = re.sub(pat, "", s)
    s = s.replace("\\S", "").replace("{", "").replace("}", "").replace(";", "").replace("\\P", " ")
    return s.strip()


def scan_forbidden(blob: str):
    hits = [tok for tok in FORBIDDEN if tok in blob]
    if HOST_PATH_RE.search(blob):
        hits.append("HOST_PATH")
    return hits


def collect_texts(doc):
    out = []
    for e in doc.modelspace():
        t = e.dxftype()
        if t == "TEXT":
            raw = e.dxf.text
            out.append({"h": e.dxf.handle, "t": t, "layer": e.dxf.layer,
                        "x": float(e.dxf.insert.x), "y": float(e.dxf.insert.y),
                        "raw": raw, "plain": plain(raw)})
        elif t == "MTEXT":
            raw = e.text
            out.append({"h": e.dxf.handle, "t": t, "layer": e.dxf.layer,
                        "x": float(e.dxf.insert.x), "y": float(e.dxf.insert.y),
                        "raw": raw, "plain": plain(raw)})
        elif t == "DIMENSION":
            raw = str(e.dxf.get("text", ""))
            out.append({"h": e.dxf.handle, "t": t, "layer": e.dxf.layer,
                        "x": float(e.dxf.defpoint.x), "y": float(e.dxf.defpoint.y),
                        "raw": raw, "plain": plain(raw)})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="R3V6 surgical in-place CAD gate")
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--spec", default=None)
    ap.add_argument("--offsets", default=None)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--gate-out", default=None)
    ap.add_argument("--no-autocad", action="store_true")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    gate_out = Path(args.gate_out).resolve() if args.gate_out else (out_dir / "gates" / "r3v6_report.json")
    checks = []

    def chk(cid, desc, ok, detail="", values=None):
        rec = {"id": cid, "desc": desc, "pass": bool(ok), "detail": detail}
        if values is not None:
            rec["values"] = values
        checks.append(rec)
        print(f"[r3v6] {'PASS' if ok else 'FAIL'} {cid}: {detail[:200]}", flush=True)
        return bool(ok)

    try:
        m_dxf, b_dxf = out_dir / MID_DXF_NAME, out_dir / BAS_DXF_NAME
        m_dwg, b_dwg = out_dir / MID_DWG_NAME, out_dir / BAS_DWG_NAME
        m_pdf, b_pdf = out_dir / MID_PDF_NAME, out_dir / BAS_PDF_NAME
        m_png, b_png = out_dir / MID_PNG_NAME, out_dir / BAS_PNG_NAME

        # V6.01 files
        req = [(m_dxf, 50000), (b_dxf, 50000)]
        if not args.no_autocad:
            req += [(m_dwg, 20000), (b_dwg, 20000), (m_pdf, 30000), (b_pdf, 30000),
                    (m_png, 100000), (b_png, 100000)]
        fdet = [f"{p.name}={p.stat().st_size if p.exists() else 0}" for p, _ in req]
        ok_files = all(p.exists() and p.stat().st_size > mn for p, mn in req)
        chk("V6.01_files", "v6 原地精修图纸文件齐全且体积达标", ok_files, "; ".join(fdet))

        dm = ezdxf.readfile(str(m_dxf))
        db = ezdxf.readfile(str(b_dxf))
        mmsp, bmsp = dm.modelspace(), db.modelspace()
        mt = collect_texts(dm)
        bt = collect_texts(db)
        m_blob = " | ".join((x["raw"] + " " + x["plain"]) for x in mt)
        b_blob = " | ".join((x["raw"] + " " + x["plain"]) for x in bt)

        # V6.02 midship topology
        def has_vline(msp, xv, y0, y1, tol=2.0):
            return any(
                e.dxftype() == "LINE" and e.dxf.layer == "粗实线"
                and abs(float(e.dxf.start.x) - float(e.dxf.end.x)) < 1.0
                and abs(float(e.dxf.start.x) - xv) < tol
                and min(float(e.dxf.start.y), float(e.dxf.end.y)) <= y0 + 20.0
                and max(float(e.dxf.start.y), float(e.dxf.end.y)) >= y1 - 20.0
                for e in msp
            )

        sg50_ok = has_vline(mmsp, 16383.2, 11556.4, 12410.4)
        sg51_ok = has_vline(mmsp, 8692.2, 11556.4, 12410.4)
        sg26_ok = has_vline(mmsp, 8692.2, 1573.7, 2427.7)
        extra_wing_left = sum(1 for h in EXTRA_WING_STRINGERS if dm.entitydb.get(h) is not None)
        dims_m = [e for e in mmsp if e.dxftype() == "DIMENSION"]
        dim_counts = {
            t: sum(1 for e in dims_m if str(e.dxf.get("text", "")).strip() == t)
            for t in ("610", "617", "1220", "1850", "700", "2400", "2030", "5130", "6130")
        }
        dims_ok = (
            dim_counts["610"] == 1 and dim_counts["617"] == 6 and dim_counts["1220"] == 1
            and dim_counts["1850"] == 2 and dim_counts["700"] >= 1 and dim_counts["2400"] == 1
            and dim_counts["2030"] == 1 and dim_counts["5130"] == 1 and dim_counts["6130"] == 1
        )
        mh50_ok = sum(
            1 for e in mmsp
            if e.dxftype() in ("ARC", "LWPOLYLINE")
            and (lambda bb: bb.has_data and 13830.0 < (bb.extmin.x + bb.extmax.x) / 2 < 18935.0
                 and 11600.0 < (bb.extmin.y + bb.extmax.y) / 2 < 12350.0)(ezbbox.extents([e]))
        ) >= 12
        ok_m_topo = sg50_ok and sg51_ok and sg26_ok and extra_wing_left == 0 and dims_ok and mh50_ok
        chk(
            "V6.02_midship_topology",
            "中横三剖面 2 跨双底旁桁材、#26 底链/竖链、单道舷侧纵桁及 #50 跑道形人孔保留",
            ok_m_topo,
            f"sg=({sg50_ok},{sg51_ok},{sg26_ok}) extra_wing={extra_wing_left} dims={dim_counts} mh50_ok={mh50_ok}",
        )

        # V6.03 midship details & notes
        dup_385a9 = dm.entitydb.get("385A9") is not None
        leaders_ok = all(dm.entitydb.get(h) is not None for h in ("3497C", "37380", "388E3"))
        oval_ok = all(
            dm.entitydb.get(h) is not None
            and abs(float(dm.entitydb.get(h).dxf.height) - 62.0) < 1.0
            and abs(float(dm.entitydb.get(h).dxf.width) - 0.65) < 0.05
            for h in ("37A3E", "37A62")
        )
        specs_ok = (
            dm.entitydb.get("3F343") is not None and "225×8/140×8" in dm.entitydb.get("3F343").text
            and dm.entitydb.get("3F357") is not None and "275×8/140×8" in dm.entitydb.get("3F357").text
            and dm.entitydb.get("3F296") is not None and "275×8/140×8" in dm.entitydb.get("3F296").text
            and dm.entitydb.get("38AA0") is not None and "350×12+FB100×12" in dm.entitydb.get("38AA0").text
            and all(dm.entitydb.get(h) is not None and "275×8/140×8" in dm.entitydb.get(h).text
                    for h in ("37968", "37E5E", "39480", "37E62"))
        )
        sum_prefs = ["剖面模数：", "板材：", "型材：", "构件：", "#26 舱壁：", "舱口围板", "垂向："]
        sum_ys = [
            round(x["y"], 1) for p in sum_prefs
            for x in mt if x["x"] > 22500.0 and x["y"] > 14500.0 and x["plain"].startswith(p)
        ]
        sum_ok = len(sum_ys) == 7 and max(sum_ys) <= 20250.0 and min(sum_ys) >= 19400.0
        tb_left_m = [x["plain"] for x in mt if x["x"] > 20000.0 and x["y"] < 3000.0 and x["plain"] in ("船海1班", "指导教师")]
        ok_m_det = (not dup_385a9) and leaders_ok and oval_ok and specs_ok and sum_ok and len(tb_left_m) == 0
        chk(
            "V6.03_midship_details_and_notes",
            "中横细节：去重 385A9、引线保留、380×500 居中、节点规格准确、右上 7 行归整、标题栏留白",
            ok_m_det,
            f"dup385A9={dup_385a9} leaders={leaders_ok} oval={oval_ok} specs={specs_ok} sum_n={len(sum_ys)} tb_left={tb_left_m}",
        )

        # V6.04 basic hatch, Fr46 & hull (incl. V7 exact 29500x7400 + single diagonal)
        import math
        barcs = [e for e in bmsp if e.dxftype() == "ARC"]
        exp_centers = {
            (21549.9, 28330.7), (49249.9, 28330.7),
            (21549.9, 22730.7), (49249.9, 22730.7),
        }
        r900_arcs = [e for e in barcs if abs(e.dxf.radius - 900.0) < 0.2]
        r1350_arcs = [e for e in barcs if abs(e.dxf.radius - 1350.0) < 0.2]
        r800_arcs = [e for e in barcs if abs(e.dxf.radius - 800.0) < 1.0]
        r900 = len(r900_arcs)
        r1350 = len(r1350_arcs)
        r900_c = {(round(float(e.dxf.center.x), 1), round(float(e.dxf.center.y), 1)) for e in r900_arcs}
        r1350_c = {(round(float(e.dxf.center.x), 1), round(float(e.dxf.center.y), 1)) for e in r1350_arcs}
        centers_ok = (r900_c == exp_centers and r1350_c == exp_centers and len(r800_arcs) == 0)
        # Straight edges: 2x27700 + 2x5600 on 细实线
        h_27700 = sum(
            1 for e in bmsp if e.dxftype() == "LINE" and e.dxf.layer == "细实线"
            and abs(float(e.dxf.start.y) - float(e.dxf.end.y)) < 0.1
            and abs(abs(float(e.dxf.end.x) - float(e.dxf.start.x)) - 27700.0) < 0.2
            and (abs(float(e.dxf.start.y) - 29230.7) < 0.2 or abs(float(e.dxf.start.y) - 21830.7) < 0.2)
        )
        v_5600 = sum(
            1 for e in bmsp if e.dxftype() == "LINE" and e.dxf.layer == "细实线"
            and abs(float(e.dxf.start.x) - float(e.dxf.end.x)) < 0.1
            and abs(abs(float(e.dxf.end.y) - float(e.dxf.start.y)) - 5600.0) < 0.2
            and (abs(float(e.dxf.start.x) - 20649.9) < 0.2 or abs(float(e.dxf.start.x) - 50149.9) < 0.2)
        )
        # Interior diagonal(s): must be exactly 1 细实线 BL->TR with endpoints 900+-0.05 from R900 centers
        diags = [
            e for e in bmsp if e.dxftype() == "LINE"
            and abs(float(e.dxf.end.x) - float(e.dxf.start.x)) > 1000.0
            and abs(float(e.dxf.end.y) - float(e.dxf.start.y)) > 1000.0
            and 20600.0 <= min(float(e.dxf.start.x), float(e.dxf.end.x))
            and max(float(e.dxf.start.x), float(e.dxf.end.x)) <= 50200.0
            and 21800.0 <= min(float(e.dxf.start.y), float(e.dxf.end.y))
            and max(float(e.dxf.start.y), float(e.dxf.end.y)) <= 29300.0
        ]
        diag_ok = False
        if len(diags) == 1 and diags[0].dxf.layer == "细实线":
            pts = sorted([(float(diags[0].dxf.start.x), float(diags[0].dxf.start.y)),
                          (float(diags[0].dxf.end.x), float(diags[0].dxf.end.y))])
            d_bl = math.hypot(pts[0][0] - 21549.9, pts[0][1] - 22730.7)
            d_tr = math.hypot(pts[1][0] - 49249.9, pts[1][1] - 28330.7)
            diag_ok = abs(d_bl - 900.0) <= 0.05 and abs(d_tr - 900.0) <= 0.05
        sg1850 = sum(
            1 for e in bmsp if e.dxftype() == "LINE" and e.dxf.layer == "粗单点"
            and abs(e.dxf.start.y - e.dxf.end.y) < 0.5
            and abs(abs(e.dxf.start.y - 12945.2) - 1850.0) < 0.5
            and abs(e.dxf.end.x - e.dxf.start.x) > 25000.0
        )
        strip_ent = [
            e.dxf.handle for e in bmsp
            if e.dxf.layer != "图框" and e.dxftype() in ("LINE", "LWPOLYLINE", "ARC", "TEXT", "MTEXT", "DIMENSION")
            and (lambda bb: bb.has_data and bb.extmin.x > 35450.0 and bb.extmax.x < 36550.0
                 and bb.extmin.y > 21900.0 and bb.extmax.y < 29150.0)(ezbbox.extents([e]))
        ]
        fr46 = [
            e for e in bmsp if e.dxftype() == "LINE" and e.dxf.layer == "细双点"
            and abs(e.dxf.start.x - 31799.9) < 1.0 and abs(e.dxf.end.x - 31799.9) < 1.0
        ]
        fr46_pen = []
        for e in fr46:
            ylo, yhi = sorted((float(e.dxf.start.y), float(e.dxf.end.y)))
            if 21381.0 < ylo < 29680.0 or 21381.0 < yhi < 29680.0 or (ylo <= 21381.0 and yhi >= 29680.0):
                fr46_pen.append(("deck", e.dxf.handle))
            if 8796.0 < ylo < 17094.0 or 8796.0 < yhi < 17094.0 or (ylo <= 8796.0 and yhi >= 17094.0):
                fr46_pen.append(("bottom", e.dxf.handle))
        resid_left = sum(1 for h in (PROFILE_RESIDUAL_BOX + FAKE_617_DIMS + OLD_SHAFT_CL) if db.entitydb.get(h) is not None)
        fr46_notes = sum(1 for x in bt if "Fr46 舷舱非水密制荡舱壁" in x["plain"])
        ok_bh = (
            r900 == 4 and r1350 == 4 and centers_ok and h_27700 == 2 and v_5600 == 2 and diag_ok
            and sg1850 == 2 and len(strip_ent) == 0
            and len(fr46) >= 5 and len(fr46_pen) == 0 and resid_left == 0
            and fr46_notes >= 3 and "7400×29500" in b_blob and "角隅加厚板 t=18" in b_blob
        )
        chk(
            "V6.04_basic_hatch_fr46_and_hull",
            "基本图单一大舱口精确 29500×7400/4×R900/4×R1350/单斜线、旁桁材±1850、Fr46 仅限舷舱(0贯舱)、无残余框/假617",
            ok_bh,
            f"r900={r900} r1350={r1350} centers_ok={centers_ok} edges=({h_27700},{v_5600}) diags={len(diags)}(ok={diag_ok}) sg1850={sg1850} strip={len(strip_ent)} fr46={len(fr46)} pen={fr46_pen} resid={resid_left} notes={fr46_notes}",
        )

        # V6.05 basic specs & bottom bar
        foreaft_left = sum(1 for h in FOREAFT_DELETE if db.entitydb.get(h) is not None)
        stray_left = sum(1 for h in STRAY_BOTTOM_BAR_LINES if db.entitydb.get(h) is not None)
        tb_left_b = [x["plain"] for x in bt if x["x"] > 50000.0 and x["y"] < 5000.0 and x["plain"] in ("船海1班", "指导教师")]
        specs_b_ok = (
            "L125×125×10" in b_blob and "325×10/100×10" in b_blob
            and "700×10 @1800" in b_blob and "@500" in b_blob
            and "舷侧顶列板" not in b_blob and "舷顶列板" in b_blob
            and "5. 舷顶列板不兼作护舷材" in b_blob
            and "角隅加厚板 t=18" in b_blob
        )
        ok_bs = foreaft_left == 0 and stray_left == 0 and len(tb_left_b) == 0 and specs_b_ok
        chk(
            "V6.05_basic_specs_and_bottom_bar",
            "基本图首尾单壳无内舷、规格/底栏 @500/@1800 规范同步、备注 4/5 与标题栏留白",
            ok_bs,
            f"foreaft_left={foreaft_left} stray_left={stray_left} tb_left={tb_left_b} specs_b_ok={specs_b_ok}",
        )

        # V6.06 forbidden tokens, $INSUNITS=4, zero superscript-2 & PDF richness check
        ins_m = dm.header.get("$INSUNITS")
        ins_b = db.header.get("$INSUNITS")
        sup2_m = sum(1 for x in mt if "²" in x["raw"])
        sup2_b = sum(1 for x in bt if "²" in x["raw"])
        mf_dxf = scan_forbidden(m_blob)
        bf_dxf = scan_forbidden(b_blob)
        mf_pdf, bf_pdf = [], []
        m_draw, b_draw = None, None
        m_size, b_size = None, None
        pdf_ok = True
        if not args.no_autocad and m_pdf.exists() and b_pdf.exists():
            import pymupdf as fitz
            mm = 25.4 / 72.0
            dm_p = fitz.open(str(m_pdf))
            pg_m = dm_p[0]
            m_size = (round(pg_m.rect.width * mm, 1), round(pg_m.rect.height * mm, 1))
            m_draw = len(pg_m.get_drawings())
            mf_pdf = scan_forbidden(pg_m.get_text("text"))
            dm_p.close()

            db_p = fitz.open(str(b_pdf))
            pg_b = db_p[0]
            b_size = (round(pg_b.rect.width * mm, 1), round(pg_b.rect.height * mm, 1))
            b_draw = len(pg_b.get_drawings())
            bf_pdf = scan_forbidden(pg_b.get_text("text"))
            db_p.close()

            pdf_ok = (
                abs(m_size[0] - 594.0) < 2.0 and abs(m_size[1] - 420.0) < 2.0 and m_draw >= 1400
                and abs(b_size[0] - 841.0) < 2.0 and abs(b_size[1] - 594.0) < 2.0 and b_draw >= 20000
            )
        ok_f = (not mf_dxf and not bf_dxf and not mf_pdf and not bf_pdf and pdf_ok
                and ins_m == 4 and ins_b == 4 and sup2_m == 0 and sup2_b == 0)
        chk(
            "V6.06_forbidden_and_pdf_check",
            "零错别字/AI/本机路径泄漏；$INSUNITS=4；全图零 ²；PDF 图幅 A2/A1 与矢量丰富度达标",
            ok_f,
            f"ins=({ins_m},{ins_b}) sup2=({sup2_m},{sup2_b}) forb_dxf=({mf_dxf},{bf_dxf}) forb_pdf=({mf_pdf},{bf_pdf}) m_pdf=({m_size},{m_draw}) b_pdf=({b_size},{b_draw})",
        )

    except Exception as exc:
        chk("V6.99_gate_exception", "门禁执行无异常", False, f"{exc}\n{traceback.format_exc()[-1200:]}")

    overall = all(c["pass"] for c in checks) and len(checks) > 0
    rep = {
        "schema": "ship-structure-studio.r3v6_report.v1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "gate": "R3V6",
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
    print(f"[r3_v6_surgical_gate] overall_pass={overall} passed={rep['summary']['passed']}/{len(checks)} -> {gate_out}")
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
