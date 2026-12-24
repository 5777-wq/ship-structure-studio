# -*- coding: utf-8 -*-
"""Plan 1 template-in-place hard audit (generalized).

Checks: A01 geometry retention >=95% vs source template; A02 old-ship residuals; A03 AI/garble;
A04 text overlap / frame crossing / out-of-border + non-frame geometry bounds; A05 CCS 2026 key
tokens; A06 unit-error regex (e.g. BL+5.13 mm); A07 DIMENSION text collision (block-text insert
proximity); A08 title-block scale & forbidden text. Writes JSON report and returns dict.
"""
from __future__ import annotations

import datetime
import json
import math
import re
from pathlib import Path

import ezdxf
import fitz
from ezdxf import bbox as ezbbox

import plan1_common as C

GEOM_TYPES = {"LINE", "LWPOLYLINE", "ARC", "SPLINE", "CIRCLE", "ELLIPSE", "HATCH", "SOLID", "LEADER", "INSERT", "POINT"}


def _template_geom_handles(template_path: Path, window):
    doc = ezdxf.readfile(str(template_path))
    msp = doc.modelspace()
    x0, y0, x1, y1 = [float(v) for v in window]
    keep = set()
    for e in msp:
        if e.dxftype() not in GEOM_TYPES:
            continue
        try:
            cx, cy = C._rep_point(e)
        except Exception:
            continue
        if x0 - 1.0 <= cx <= x1 + 1.0 and y0 - 1.0 <= cy <= y1 + 1.0:
            keep.add(e.dxf.handle)
    return keep


def pdf_spans(pdf_path: Path):
    doc = fitz.open(str(pdf_path))
    pg = doc[0]
    mm = 25.4 / 72.0
    H = pg.rect.height * mm
    spans = []
    for b in pg.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                txt = s["text"]
                if not txt.strip():
                    continue
                r = s["bbox"]
                x0, x1 = r[0] * mm, r[2] * mm
                yb0, yb1 = H - r[3] * mm, H - r[1] * mm
                spans.append({"text": txt, "x0": x0, "y0": yb0, "x1": x1, "y1": yb1,
                              "size_mm": s["size"] * mm, "font": s.get("font", "")})
    res = (spans, (pg.rect.width * mm, H))
    doc.close()
    return res


def _rect_inter(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    return (x1 - x0) * (y1 - y0) if x1 > x0 and y1 > y0 else 0.0


def _seg_rect_cross(p1, p2, rect, shrink=0.35):
    x0, y0, x1, y1 = rect[0] + shrink, rect[1] + shrink, rect[2] - shrink, rect[3] - shrink
    if x1 <= x0 or y1 <= y0:
        return False
    ax, ay = p1
    bx, by = p2
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
        if abs(p) < 1e-12:
            if q < 0:
                return False
        else:
            r = q / p
            if p < 0:
                if r > t1:
                    return False
                t0 = max(t0, r)
            else:
                if r < t0:
                    return False
                t1 = min(t1, r)
    return t0 <= t1 and (t1 - t0) > 1e-9


def _frame_lines(tpl: dict, frame_key: str, frame_special: dict | None = None):
    f = tpl[frame_key]
    out = []
    tick_trim = (frame_special or {}).get("center_tick_trim_y")
    for a, b in f["lines"]:
        x1, y1, x2, y2 = float(a[0]), float(a[1]), float(b[0]), float(b[1])
        if tick_trim is not None and abs(x1 - 420.5) < 0.01 and abs(x2 - 420.5) < 0.01 and {round(y1, 1), round(y2, 1)} == {579.0, 594.0}:
            y2 = float(tick_trim)
        out.append(((x1, y1), (x2, y2)))
    return out


def _dimension_inserts(doc):
    items = []
    for e in doc.modelspace():
        if e.dxftype() != "DIMENSION":
            continue
        g = e.dxf.get("geometry", None)
        if not g:
            continue
        blk = doc.blocks.get(g)
        if blk is None:
            continue
        for be in blk:
            if be.dxftype() not in ("MTEXT", "TEXT"):
                continue
            txt = (be.text if be.dxftype() == "MTEXT" else be.dxf.text or "").strip()
            if not txt:
                continue
            h = float(be.dxf.get("char_height", 0) or 0) if be.dxftype() == "MTEXT" else float(be.dxf.get("height", 0) or 0)
            p = be.dxf.insert
            items.append({"dim": e.dxf.handle, "text": txt, "x": float(p[0]), "y": float(p[1]), "h": h})
    return items


def audit_drawing(kind: str, out_dir: Path, cfg: dict, template_path: Path, tpl: dict):
    dcfg = cfg["drawings"][kind]
    sheet = dcfg["sheet"]
    audit = dcfg.get("audit", {})
    dxf_path = out_dir / sheet["dxf_name"]
    pdf_path = out_dir / sheet["pdf_name"]
    dwg_path = out_dir / sheet["dwg_name"]
    png_path = out_dir / sheet["png_name"]
    res = {"kind": kind, "files": {k: (out_dir / sheet[n]).exists() for k, n in (
        ("dxf", "dxf_name"), ("dwg", "dwg_name"), ("pdf", "pdf_name"), ("png", "png_name"))}}
    if not dxf_path.exists() or not pdf_path.exists():
        res["error"] = "missing dxf/pdf"
        res["overall_pass"] = False
        return res
    doc = ezdxf.readfile(str(dxf_path))
    # A01 retention
    tmpl_handles = _template_geom_handles(template_path, dcfg.get("window"))
    present = [h for h in tmpl_handles if doc.entitydb.get(h) is not None]
    retention = len(present) / len(tmpl_handles) if tmpl_handles else 0.0
    res["A01_geometry_retention"] = {
        "template_geom_count": len(tmpl_handles), "retained_handles": len(present),
        "retention": round(retention, 6), "threshold": 0.95, "pass": retention >= 0.95,
        "removed_handles": sorted(set(tmpl_handles) - set(present))[:20]}
    # text rows from entitydb (incl blocks/layouts)
    rows = []
    for e in doc.entitydb.values():
        typ = e.dxftype()
        if typ == "MTEXT":
            raw = e.text or ""
        elif typ == "TEXT":
            raw = e.dxf.text or ""
        elif typ == "DIMENSION":
            raw = str(e.dxf.get("text", ""))
        elif typ in ("ATTDEF", "ATTRIB"):
            raw = str(e.dxf.get("text", ""))
        else:
            continue
        rows.append((e.dxf.handle, typ, raw))
    bl = cfg.get("blacklists", {})
    old_list = bl.get("old", [])
    ai_list = bl.get("ai", [])
    pats = [re.compile(p, re.I) for p in bl.get("old_patterns", [])]
    hits_old, hits_ai, hits_pat = [], [], []
    for h, typ, raw in rows:
        for bad in old_list:
            if bad in raw:
                hits_old.append({"handle": h, "type": typ, "token": bad, "raw": raw[:60]})
        for bad in ai_list:
            if bad in raw:
                hits_ai.append({"handle": h, "type": typ, "token": bad, "raw": raw[:60]})
        for pat in pats:
            if pat.search(raw):
                hits_pat.append({"handle": h, "type": typ, "raw": raw[:80]})
    spans, page_mm = pdf_spans(pdf_path)
    pdf_text = " ".join(s["text"] for s in spans)
    pdf_old = [b for b in old_list if b in pdf_text]
    pdf_ai = [b for b in ai_list if b in pdf_text]
    pdf_pat = []
    for pat in pats:
        pdf_pat += pat.findall(pdf_text)
    dxf_q = [h for h, typ, raw in rows if "?" in raw]
    pdf_q = [s["text"] for s in spans if "?" in s["text"] or "\ufffd" in s["text"] or "□" in s["text"] or "⊠" in s["text"]]
    res["A02_old_ship_residuals"] = {"dxf_blacklist_hits": hits_old, "dxf_extra_old_pattern_hits": hits_pat,
                                      "pdf_blacklist_hits": pdf_old, "pdf_extra_old_pattern_hits": pdf_pat,
                                      "pass": not (hits_old or hits_pat or pdf_old or pdf_pat)}
    res["A03_ai_and_garble"] = {"dxf_ai_hits": hits_ai, "pdf_ai_hits": pdf_ai, "dxf_question_marks": dxf_q,
                                "pdf_question_or_box": pdf_q, "pass": not (hits_ai or pdf_ai or dxf_q or pdf_q)}
    # A04 text & bounds
    inner = [float(v) for v in audit.get("inner_border_paper", [25, 10, 584, 410])]
    oob = []
    for s in spans:
        if s["x1"] <= 25.5 and s["x0"] >= 0.0:
            continue  # frame-owned left registration strip
        if s["x0"] < inner[0] - 0.6 or s["x1"] > inner[2] + 0.6 or s["y0"] < inner[1] - 0.6 or s["y1"] > inner[3] + 0.6:
            oob.append({"text": s["text"][:50], "bbox": [round(v, 1) for v in (s["x0"], s["y0"], s["x1"], s["y1"])]})
    overlaps, exempt = [], []
    for i in range(len(spans)):
        a = spans[i]
        ra = (a["x0"], a["y0"], a["x1"], a["y1"])
        aa = (a["x1"] - a["x0"]) * (a["y1"] - a["y0"])
        for j in range(i + 1, len(spans)):
            b = spans[j]
            rb = (b["x0"], b["y0"], b["x1"], b["y1"])
            inter = _rect_inter(ra, rb)
            if inter <= 0:
                continue
            bb = (b["x1"] - b["x0"]) * (b["y1"] - b["y0"])
            smaller = min(aa, bb)
            if smaller <= 0:
                continue
            ratio = inter / smaller
            if ratio > 0.30:
                ta, tb = a["text"].strip(), b["text"].strip()
                item = {"a": ta[:50], "b": tb[:50], "ratio": round(ratio, 3)}
                is_hash_pair = ((ta == "#" and (tb.startswith("与 ") or tb.isdigit())) or
                                (tb == "#" and (ta.startswith("与 ") or ta.isdigit())))
                if is_hash_pair:
                    exempt.append(item)
                else:
                    overlaps.append(item)
    f_lines = _frame_lines(tpl, sheet["frame"], dcfg.get("frame_special"))
    cross = []
    for s in spans:
        r = (s["x0"], s["y0"], s["x1"], s["y1"])
        for p1, p2 in f_lines:
            if _seg_rect_cross(p1, p2, r, shrink=0.45):
                cross.append({"text": s["text"][:50], "bbox": [round(v, 1) for v in r],
                              "line": [[round(p1[0], 1), round(p1[1], 1)], [round(p2[0], 1), round(p2[1], 1)]]})
                break
    mb = [float(v) for v in audit.get("inner_border_model", [0, 0, 1, 1])]
    geom_oob = []
    for e in doc.modelspace():
        if e.dxf.get("layer", "") == "图框" or e.dxftype() in ("TEXT", "MTEXT"):
            continue
        try:
            bb = ezbbox.extents([e])
        except Exception:
            continue
        if bb.extmin.x < mb[0] - 60 or bb.extmin.y < mb[1] - 60 or bb.extmax.x > mb[2] + 60 or bb.extmax.y > mb[3] + 60:
            geom_oob.append({"type": e.dxftype(), "handle": e.dxf.handle, "layer": e.dxf.get("layer", ""),
                             "bbox": [round(bb.extmin.x), round(bb.extmin.y), round(bb.extmax.x), round(bb.extmax.y)]})
    res["A04_text_and_bounds"] = {"spans": len(spans), "page_mm": [round(page_mm[0], 2), round(page_mm[1], 2)],
        "out_of_inner_border": oob, "text_overlaps_nonexempt": overlaps,
        "text_overlaps_exempt_title_hash": exempt, "text_crossing_frame_lines": cross,
        "nonframe_geometry_out_of_inner_border": geom_oob,
        "pass": not (oob or overlaps or cross or geom_oob)}

    def strip_fmt(raw):
        s = str(raw)
        s = re.sub(r"\\S([^;]*);", r"\1", s)
        for _ in range(4):
            s2 = re.sub(r"\\[A-Za-z0-9_]+[^;\\{}]*;", "", s)
            if s2 == s:
                break
            s = s2
        return s.replace("{", "").replace("}", "").replace("\\", "")

    dxf_plain = " ".join(strip_fmt(raw) for _, _, raw in rows)
    key_tokens = audit.get("key_tokens", {})
    missing = {k: {"token": tok, "in_pdf": tok in pdf_text} for k, tok in key_tokens.items() if tok not in dxf_plain}
    res["A05_ccs2026_consistency"] = {"key_tokens": key_tokens, "missing_in_dxf": missing,
        "missing_in_pdf": [k for k, tok in key_tokens.items() if tok not in pdf_text], "pass": not missing}
    # A06 unit errors
    unit_hits = []
    for pat_s in cfg.get("unit_error_patterns", []):
        pat = re.compile(pat_s)
        for h, typ, raw in rows:
            if pat.search(raw or ""):
                unit_hits.append({"source": "dxf", "handle": h, "pattern": pat_s, "text": raw[:80]})
        for sp in spans:
            if pat.search(sp["text"]):
                unit_hits.append({"source": "pdf", "pattern": pat_s, "text": sp["text"][:80]})
    res["A06_unit_errors"] = {"patterns": cfg.get("unit_error_patterns", []), "hits": unit_hits, "pass": not unit_hits}
    # A07 DIMENSION block text insert proximity (catches 5130/1200 same-point collision)
    dim_items = _dimension_inserts(doc)
    close = []
    for i in range(len(dim_items)):
        for j in range(i + 1, len(dim_items)):
            a, b = dim_items[i], dim_items[j]
            d = math.hypot(a["x"] - b["x"], a["y"] - b["y"])
            hm = max(a["h"], b["h"], 1.0)
            if d < 0.45 * hm:
                close.append({"a": a, "b": b, "distance": round(d, 1), "ratio": round(d / hm, 3)})
    res["A07_dimension_text_collision"] = {"dim_text_count": len(dim_items), "close_pairs": close,
                                             "threshold_ratio": 0.45, "pass": not close}
    # A08 title scale / must / forbidden
    combined = dxf_plain + " " + pdf_text
    missing_must = [t for t in audit.get("must_contain", []) if t not in combined]
    forbidden = [t for t in audit.get("forbidden_text", []) if t in combined]
    res["A08_title_scale_and_forbidden"] = {"must_contain": audit.get("must_contain", []),
        "missing_must": missing_must, "forbidden_text": audit.get("forbidden_text", []), "forbidden_hits": forbidden,
        "pass": not (missing_must or forbidden)}
    res["files_summary"] = {k: ((out_dir / sheet[n]).stat().st_size if (out_dir / sheet[n]).exists() else 0)
                            for k, n in (("dxf", "dxf_name"), ("dwg", "dwg_name"), ("pdf", "pdf_name"), ("png", "png_name"))}
    keys = ("A01_geometry_retention", "A02_old_ship_residuals", "A03_ai_and_garble", "A04_text_and_bounds",
            "A05_ccs2026_consistency", "A06_unit_errors", "A07_dimension_text_collision", "A08_title_scale_and_forbidden")
    res["overall_pass"] = all(res[k]["pass"] for k in keys)
    return res


def run_audit(out_dir: Path, cfg: dict, templates: dict, tpl: dict, out_json: Path | None = None):
    out_dir = Path(out_dir)
    report = {"schema": "ship-structure-studio.plan1_audit.v1",
              "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "audit_dir": str(out_dir), "drawings": {}}
    for kind in ("midship", "basic"):
        report["drawings"][kind] = audit_drawing(kind, out_dir, cfg, Path(templates[kind]), tpl)
    report["overall_pass"] = all(d.get("overall_pass", False) for d in report["drawings"].values())
    if out_json:
        Path(out_json).write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    return report


def print_summary(report):
    for k, d in report["drawings"].items():
        if "error" in d:
            print(k, "ERROR", d["error"])
            continue
        keys = ("A01_geometry_retention", "A02_old_ship_residuals", "A03_ai_and_garble", "A04_text_and_bounds",
                "A05_ccs2026_consistency", "A06_unit_errors", "A07_dimension_text_collision", "A08_title_scale_and_forbidden")
        print(k, {kk: d[kk]["pass"] for kk in keys})
        print("  retention", d["A01_geometry_retention"]["retention"],
              "| oob", len(d["A04_text_and_bounds"]["out_of_inner_border"]),
              "| ov", len(d["A04_text_and_bounds"]["text_overlaps_nonexempt"]),
              "| cross", len(d["A04_text_and_bounds"]["text_crossing_frame_lines"]),
              "| geom_oob", len(d["A04_text_and_bounds"]["nonframe_geometry_out_of_inner_border"]),
              "| unit", len(d["A06_unit_errors"]["hits"]),
              "| dim_close", len(d["A07_dimension_text_collision"]["close_pairs"]))
        for kk in keys:
            val = d[kk]
            if kk in ("A02_old_ship_residuals", "A03_ai_and_garble", "A05_ccs2026_consistency", "A08_title_scale_and_forbidden") and not val["pass"]:
                print("   FAIL", kk, {a: b for a, b in val.items() if a != "pass" and b})
    print("OVERALL", report["overall_pass"])
