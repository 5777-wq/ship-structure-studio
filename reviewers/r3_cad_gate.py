#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R3 V2 门禁：核验 M3-V2 两张 CAD 图纸（A2 中横剖面图 + A1 基本结构图）的
文件/图幅、零 DIMENSION 与内框留白、文字碰撞、三视图肋位对齐、M2 真值同步、
禁用串、AutoCAD 矢量 PDF、GBK 字形安全、引注零压线、主结构拓扑 0 悬空、
模板级密度与首尾满铺、14 张 >=200 DPI 高清切片。输出 output/gates/r3_report.json。"""
from __future__ import annotations

import json
import math
import re
import sys
import traceback
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import ezdxf
import pymupdf

import argparse

_CLI_AP = argparse.ArgumentParser(add_help=False)
_CLI_AP.add_argument("--workspace", default=None)
_CLI_AP.add_argument("--spec", default=None)
_CLI_AP.add_argument("--out-dir", default=None)
_CLI_AP.add_argument("--cad-source", default=None)
_CLI_AP.add_argument("--gate-out", default=None)
_CLI, _ = _CLI_AP.parse_known_args()

ROOT = Path(_CLI.workspace).resolve() if _CLI.workspace else Path.cwd()
OUT = Path(_CLI.out_dir).resolve() if _CLI.out_dir else (ROOT / "output")
CROPS = OUT / "review_crops"
GATE = Path(_CLI.gate_out).resolve() if _CLI.gate_out else (OUT / "gates" / "r3_report.json")
SPEC = Path(_CLI.spec).resolve() if _CLI.spec else (ROOT / "work" / "ndh282_spec.json")
STRUCT = OUT / "structure_components_2026.json"
D2 = OUT / "design2_results.json"
EXTRACT = Path(_CLI.cad_source).resolve() if _CLI.cad_source else (ROOT / "work" / "cad_source_extract.json")

FILES = {
    "midship_dxf": (OUT / "中横剖面图-宁东湖282.dxf", 10000),
    "midship_dwg": (OUT / "中横剖面图-宁东湖282.dwg", 20000),
    "midship_pdf": (OUT / "中横剖面图-宁东湖282.pdf", 15000),
    "basic_dxf": (OUT / "基本结构图-宁东湖282.dxf", 10000),
    "basic_dwg": (OUT / "基本结构图-宁东湖282.dwg", 20000),
    "basic_pdf": (OUT / "基本结构图-宁东湖282.pdf", 15000),
}

LAYERS10 = ["粗实线", "细实线", "粗虚线", "细虚线", "粗单点", "粗双点", "中心线", "文字", "标注", "图框"]
STRUCT_LAYERS = ["粗实线", "细实线", "粗虚线", "细虚线", "粗单点", "粗双点"]
TOPO_ORIGIN_LAYERS = ["粗实线", "粗虚线"]
ALLOWED_TYPES = {"LINE", "LWPOLYLINE", "CIRCLE", "SOLID", "TEXT", "MTEXT"}

CHECKS: List[Dict] = []


def chk(cid: str, desc: str, ok: bool, detail: str = "", values: Optional[Dict] = None) -> bool:
    rec = {"id": cid, "desc": desc, "pass": bool(ok), "detail": detail}
    if values is not None:
        rec["values"] = values
    CHECKS.append(rec)
    return bool(ok)


def norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s))


def text_width(txt: str, h: float, wf: float = 0.82) -> float:
    w = 0.0
    for ch in str(txt):
        o = ord(ch)
        if o > 0x2E7F or ch in "：；，。、“”（）《》【】":
            w += 1.00 * h
        elif ch in "×Φ≥≤°±φ∅":
            w += 0.92 * h
        elif ch == " ":
            w += 0.50 * h
        elif ch in "ilI.,:;'|!":
            w += 0.42 * h
        elif ch.isdigit():
            w += 0.78 * h
        elif ch.isupper():
            w += 0.84 * h
        elif ch.islower():
            w += 0.60 * h
        else:
            w += 0.55 * h
    return w * wf * 1.03


def text_record(e, scale: float) -> Dict:
    txt = e.dxf.text
    h = float(e.dxf.height) / scale
    wf = float(e.dxf.get("width", 1.0)) if e.dxf.hasattr("width") else 1.0
    if wf <= 0.01:
        wf = 1.0
    ha = int(e.dxf.get("halign", 0))
    va = int(e.dxf.get("valign", 0))
    pos = e.dxf.align_point if (ha or va) and e.dxf.hasattr("align_point") else e.dxf.insert
    xp = float(pos[0]) / scale
    yp = float(pos[1]) / scale
    rot = float(e.dxf.get("rotation", 0.0) or 0.0)
    w = text_width(txt, h, wf)
    if abs(rot % 180.0 - 90.0) < 1e-6:
        y0, y1 = yp - w / 2.0, yp + w / 2.0
        x0, x1 = xp - h * 0.58, xp + h * 0.58
    else:
        if ha == 1:
            x0, x1 = xp - w / 2.0, xp + w / 2.0
        elif ha == 2:
            x0, x1 = xp - w, xp
        else:
            x0, x1 = xp, xp + w
        y0, y1 = yp - h * 0.58, yp + h * 0.58
    return {"text": txt, "bbox": (x0, y0, x1, y1), "h": h, "x": xp, "y": yp,
            "layer": str(e.dxf.layer), "rot": rot, "wf": wf}


def ent_segments(e, scale: float):
    t = e.dxftype()
    if t == "LINE":
        return [((e.dxf.start[0] / scale, e.dxf.start[1] / scale),
                 (e.dxf.end[0] / scale, e.dxf.end[1] / scale))]
    if t == "LWPOLYLINE":
        pts = [(float(p[0]) / scale, float(p[1]) / scale) for p in e.get_points("xy")]
        segs = [(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
        if getattr(e, "closed", False) and len(pts) > 2:
            segs.append((pts[-1], pts[0]))
        return segs
    if t == "CIRCLE":
        cx, cy, r = e.dxf.center[0] / scale, e.dxf.center[1] / scale, e.dxf.radius / scale
        n = 16
        pts = [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
        return [(pts[k], pts[(k + 1) % n]) for k in range(n)]
    return []


def ent_bbox(e, scale: float):
    t = e.dxftype()
    if t in ("LINE", "LWPOLYLINE", "CIRCLE"):
        segs = ent_segments(e, scale)
        if not segs:
            return (0, 0, 0, 0)
        xs = [p[0] for s in segs for p in s]
        ys = [p[1] for s in segs for p in s]
        return min(xs), min(ys), max(xs), max(ys)
    if t == "SOLID":
        pts = []
        for i in range(4):
            k = "vtx%d" % i
            if e.dxf.hasattr(k):
                v = e.dxf.get(k)
                pts.append((float(v[0]) / scale, float(v[1]) / scale))
        if not pts:
            return (0, 0, 0, 0)
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs), max(ys)
    if t == "TEXT":
        return text_record(e, scale)["bbox"]
    return (0, 0, 0, 0)


def analyze_pdf(path: Path, exp_w: float, exp_h: float) -> Dict:
    doc = pymupdf.open(str(path))
    pages = len(doc)
    pg = doc[0]
    w_mm = pg.rect.width / 72.0 * 25.4
    h_mm = pg.rect.height / 72.0 * 25.4
    meta = dict(doc.metadata or {})
    info = {
        "pages": pages, "w_mm": w_mm, "h_mm": h_mm,
        "size_ok": pages == 1 and abs(w_mm - exp_w) <= 2.0 and abs(h_mm - exp_h) <= 2.0,
        "creator": meta.get("creator", ""), "producer": meta.get("producer", ""),
        "n_images": len(pg.get_images(full=True)),
        "n_vector_drawings": len(pg.get_drawings()),
    }
    doc.close()
    return info


def seg_hits_box(p1, p2, box, shrink=0.25):
    x0, y0, x1, y1 = box
    x0 += shrink; y0 += shrink; x1 -= shrink; y1 -= shrink
    if x1 <= x0 or y1 <= y0:
        return False
    ox, oy = p1
    dx, dy = p2[0] - ox, p2[1] - oy
    t0, t1 = 0.0, 1.0
    for p, q in [(-dx, ox - x0), (dx, x1 - ox), (-dy, oy - y0), (dy, y1 - oy)]:
        if abs(p) < 1e-12:
            if q < 0.0:
                return False
        else:
            r = q / p
            if p < 0.0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return False
    return True


def dist_point_seg(px, py, a, b):
    ax, ay = a; bx, by = b
    vx, vy = bx - ax, by - ay
    L2 = vx * vx + vy * vy
    if L2 < 1e-18:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / L2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))


def render_crop(name: str, pdf_path: Path, H_paper: float, box_paper, dpi: int = 220):
    doc = pymupdf.open(str(pdf_path))
    pg = doc[0]
    if box_paper is None:
        clip = pg.rect
    else:
        x0, y0, x1, y1 = box_paper
        ytop_pdf = H_paper - y1
        ybot_pdf = H_paper - y0
        clip = pymupdf.Rect(x0 / 25.4 * 72.0, ytop_pdf / 25.4 * 72.0,
                            x1 / 25.4 * 72.0, ybot_pdf / 25.4 * 72.0)
    pix = pg.get_pixmap(dpi=dpi, clip=clip, alpha=False)
    out = CROPS / name
    pix.save(str(out))
    doc.close()
    return {"name": name, "path": str(out), "w": pix.width, "h": pix.height,
            "dpi": dpi, "bytes": out.stat().st_size if out.exists() else 0,
            "box_paper": list(box_paper) if box_paper else None}


def main() -> int:
    try:
        EX = json.load(open(EXTRACT, encoding="utf-8"))
        FRAMES = {int(k): float(v) for k, v in EX["ndh282_hull"]["frames_mm"].items()}

        def XP(fr: float) -> float:
            return 88.0 + FRAMES[int(round(fr))] / 80.0

        # ---------- R3.01 文件存在与体积 ----------
        sizes = {}
        missing = []
        for k, (p, min_size) in FILES.items():
            ok = p.exists() and p.stat().st_size > min_size
            sizes[k] = p.stat().st_size if p.exists() else 0
            if not ok:
                missing.append(k)
        chk("R3.01_files", "两张图 DXF/DWG/PDF 共 6 个文件存在且体积达标（DXF>10KB, DWG>20KB, PDF>15KB）",
            len(missing) == 0, f"missing_or_small={missing}; sizes={sizes}",
            {"sizes": sizes, "missing": missing})

        # ---------- R3.02 PDF 物理图幅与单页 ----------
        pdf_a2 = analyze_pdf(FILES["midship_pdf"][0], 594.0, 420.0)
        pdf_a1 = analyze_pdf(FILES["basic_pdf"][0], 841.0, 594.0)
        ok_pdf = pdf_a2["size_ok"] and pdf_a1["size_ok"]
        chk("R3.02_pdf_format", "PDF 单页且物理图幅精确：A2=594×420±2mm，A1=841×594±2mm",
            ok_pdf,
            f"A2 {pdf_a2['w_mm']:.2f}×{pdf_a2['h_mm']:.2f} pages={pdf_a2['pages']}; "
            f"A1 {pdf_a1['w_mm']:.2f}×{pdf_a1['h_mm']:.2f} pages={pdf_a1['pages']}",
            {"A2": pdf_a2, "A1": pdf_a1})

        # ---------- DXF 解析 ----------
        docs = {}
        dxf_info = {}
        all_texts_by = {}
        all_segments_by = {}
        bad_types = set()
        for tag, (dxf_path, scale, W, H) in {
            "midship": (FILES["midship_dxf"][0], 50.0, 594.0, 420.0),
            "basic": (FILES["basic_dxf"][0], 80.0, 841.0, 594.0),
        }.items():
            doc = ezdxf.readfile(str(dxf_path))
            docs[tag] = doc
            msp = doc.modelspace()
            dim_cnt = len(msp.query("DIMENSION"))
            for blk in doc.blocks:
                dim_cnt += len(blk.query("DIMENSION"))
            out_of_bounds = []
            inner_violations = []
            texts = []
            segments = []
            minx = miny = 1e18
            maxx = maxy = -1e18
            types = {}
            n_ent = 0
            n_geom_nonframe = 0
            for e in msp:
                tp = e.dxftype()
                types[tp] = types.get(tp, 0) + 1
                if tp not in ALLOWED_TYPES:
                    bad_types.add(f"{tag}:{tp}")
                n_ent += 1
                lay = str(e.dxf.layer)
                bb = ent_bbox(e, scale)
                x0, y0, x1, y1 = bb
                minx = min(minx, x0); miny = min(miny, y0)
                maxx = max(maxx, x1); maxy = max(maxy, y1)
                if x0 < -0.1 or y0 < -0.1 or x1 > W + 0.1 or y1 > H + 0.1:
                    if len(out_of_bounds) < 12:
                        out_of_bounds.append({"type": tp, "layer": lay,
                                              "bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]})
                if lay != "图框":
                    if x0 < 25.0 - 0.3 or y0 < 10.0 - 0.3 or x1 > W - 10.0 + 0.3 or y1 > H - 10.0 + 0.3:
                        if len(inner_violations) < 16:
                            inner_violations.append({"type": tp, "layer": lay,
                                                     "bbox": [round(x0, 2), round(y0, 2), round(x1, 2), round(y1, 2)]})
                    if tp not in ("TEXT", "MTEXT"):
                        n_geom_nonframe += 1
                if tp == "TEXT":
                    texts.append(text_record(e, scale))
                segs = ent_segments(e, scale)
                if lay in STRUCT_LAYERS or lay in TOPO_ORIGIN_LAYERS:
                    for seg in segs:
                        segments.append((seg[0], seg[1], lay, tp))
            all_texts_by[tag] = texts
            all_segments_by[tag] = segments
            # 文字碰撞
            serious = []
            worst = 0.0
            n = len(texts)
            for i in range(n):
                bx0, by0, bx1, by1 = texts[i]["bbox"]
                for j in range(i + 1, n):
                    cx0, cy0, cx1, cy1 = texts[j]["bbox"]
                    ix = min(bx1, cx1) - max(bx0, cx0)
                    iy = min(by1, cy1) - max(by0, cy0)
                    if ix > 0.05 and iy > 0.05:
                        a1 = max((bx1 - bx0) * (by1 - by0), 1e-9)
                        a2 = max((cx1 - cx0) * (cy1 - cy0), 1e-9)
                        ratio = ix * iy / min(a1, a2)
                        worst = max(worst, ratio)
                        if ratio > 0.15:
                            serious.append({"a": texts[i]["text"][:40], "b": texts[j]["text"][:40],
                                            "ratio": round(ratio, 3),
                                            "a_xy": [round(texts[i]["x"], 1), round(texts[i]["y"], 1)],
                                            "b_xy": [round(texts[j]["x"], 1), round(texts[j]["y"], 1)]})
            dxf_info[tag] = {
                "scale": scale, "W": W, "H": H, "dims": dim_cnt, "n_entities": n_ent,
                "n_geom_nonframe": n_geom_nonframe, "types": types,
                "out_of_bounds": out_of_bounds, "inner_frame_violations": inner_violations,
                "min_paper": [round(minx, 2), round(miny, 2)],
                "max_paper": [round(maxx, 2), round(maxy, 2)],
                "n_texts": n, "text_worst_overlap": round(worst, 4),
                "serious_text_overlaps": serious[:15],
            }
        ok_dim = dxf_info["midship"]["dims"] == 0 and dxf_info["basic"]["dims"] == 0
        ok_bounds = (not dxf_info["midship"]["out_of_bounds"] and not dxf_info["basic"]["out_of_bounds"]
                     and not bad_types)
        ok_inner = (not dxf_info["midship"]["inner_frame_violations"]
                    and not dxf_info["basic"]["inner_frame_violations"])
        chk("R3.03_dxf_zero_dim_bounds",
            "两张 DXF 零原生 DIMENSION；图元类型仅 LINE/LWPOLYLINE/CIRCLE/SOLID/TEXT/MTEXT；除图框层外全部图元位于内图框 [25,W-10]×[10,H-10] 内",
            ok_dim and ok_bounds and ok_inner,
            f"dims: midship={dxf_info['midship']['dims']}, basic={dxf_info['basic']['dims']}; "
            f"out: midship={dxf_info['midship']['out_of_bounds'][:3]}, basic={dxf_info['basic']['out_of_bounds'][:3]}; "
            f"inner_violations: midship={dxf_info['midship']['inner_frame_violations'][:4]}, "
            f"basic={dxf_info['basic']['inner_frame_violations'][:4]}; types_ok={not bad_types}",
            {k: {kk: vv for kk, vv in v.items() if kk != "serious_text_overlaps"} for k, v in dxf_info.items()})

        n_serious = sum(len(dxf_info[t]["serious_text_overlaps"]) for t in ("midship", "basic"))
        chk("R3.04_text_collision", "两张 DXF 全部 TEXT 近似包围盒两两重叠面积>15% 的严重压字对数为 0",
            n_serious == 0,
            f"midship n={dxf_info['midship']['n_texts']} worst={dxf_info['midship']['text_worst_overlap']} serious={len(dxf_info['midship']['serious_text_overlaps'])}; "
            f"basic n={dxf_info['basic']['n_texts']} worst={dxf_info['basic']['text_worst_overlap']} serious={len(dxf_info['basic']['serious_text_overlaps'])}",
            {"midship": dxf_info["midship"]["serious_text_overlaps"][:5],
             "basic": dxf_info["basic"]["serious_text_overlaps"][:5],
             "worst": {"midship": dxf_info["midship"]["text_worst_overlap"],
                       "basic": dxf_info["basic"]["text_worst_overlap"]}})

        # ---------- R3.05 三视图 9 道舱壁对齐 ----------
        bsegs = all_segments_by["basic"]
        vsegs = []
        for (p1, p2, lay, tp) in bsegs:
            if abs(p1[0] - p2[0]) <= 0.02 and abs(p1[1] - p2[1]) >= 1.5:
                vsegs.append({"x": 0.5 * (p1[0] + p2[0]), "y0": min(p1[1], p2[1]), "y1": max(p1[1], p2[1]),
                              "layer": lay, "len": abs(p1[1] - p2[1])})
        FR_CHECK = [4, 24, 26, 38, 46, 54, 66, 78, 86]
        BAND_SIDE = (400.0, 550.0)
        BAND_DECK = (235.0, 372.0)
        BAND_BOT = (75.0, 212.0)
        frame_rows = []
        missing_slots = []
        max_dev = 0.0
        max_spread = 0.0
        for fr in FR_CHECK:
            xp_exp = XP(fr)
            row = {"fr": fr, "x_expected": round(xp_exp, 4), "views": {}}
            near = [v for v in vsegs if abs(v["x"] - xp_exp) <= 0.05]
            # side view
            side_c = [v for v in near if v["layer"] in ("粗虚线", "粗双点", "粗实线")
                      and v["y0"] < BAND_SIDE[1] and v["y1"] > BAND_SIDE[0]
                      and (min(v["y1"], BAND_SIDE[1]) - max(v["y0"], BAND_SIDE[0])) >= 15.0]
            # deck view
            if fr in (4, 24, 78, 86):
                deck_c = [v for v in near if v["layer"] in ("粗实线", "粗虚线")
                          and v["y0"] < BAND_DECK[1] and v["y1"] > BAND_DECK[0]
                          and (min(v["y1"], BAND_DECK[1]) - max(v["y0"], BAND_DECK[0])) >= 80.0]
            elif fr == 26:
                deck_c = [v for v in near if v["layer"] == "粗实线"
                          and (min(v["y1"], BAND_DECK[1]) - max(v["y0"], BAND_DECK[0])) >= 60.0]
            elif fr in (38, 54, 66):
                top = [v for v in near if v["layer"] == "粗实线" and v["y0"] >= 350.0 and v["y1"] <= 367.0 and v["len"] >= 8.0]
                bot = [v for v in near if v["layer"] == "粗实线" and v["y0"] >= 241.0 and v["y1"] <= 258.0 and v["len"] >= 8.0]
                deck_c = top + bot if (top and bot) else []
            else:  # fr == 46
                top = [v for v in near if v["layer"] in ("细虚线", "粗虚线", "粗双点") and v["y0"] >= 350.0 and v["y1"] <= 367.0 and v["len"] >= 8.0]
                bot = [v for v in near if v["layer"] in ("细虚线", "粗虚线", "粗双点") and v["y0"] >= 241.0 and v["y1"] <= 258.0 and v["len"] >= 8.0]
                deck_c = top + bot if (top and bot) else []
            # bottom view
            if fr in (4, 24, 26, 38, 54, 66, 78, 86):
                bot_c = [v for v in near if v["layer"] in ("粗实线", "粗虚线")
                         and v["y0"] < BAND_BOT[1] and v["y1"] > BAND_BOT[0]
                         and (min(v["y1"], BAND_BOT[1]) - max(v["y0"], BAND_BOT[0])) >= 80.0]
            else:
                top = [v for v in near if v["layer"] in ("粗虚线", "细虚线") and v["y0"] >= 189.0 and v["y1"] <= 207.0 and v["len"] >= 8.0]
                bot = [v for v in near if v["layer"] in ("粗虚线", "细虚线") and v["y0"] >= 81.0 and v["y1"] <= 99.0 and v["len"] >= 8.0]
                bot_c = top + bot if (top and bot) else []
            for band, cands in [("side", side_c), ("deck", deck_c), ("bottom", bot_c)]:
                if not cands:
                    missing_slots.append(f"Fr{fr}:{band}")
                    row["views"][band] = None
                else:
                    cands.sort(key=lambda v: (abs(v["x"] - xp_exp), -v["len"]))
                    xv = cands[0]["x"]
                    max_dev = max(max_dev, abs(xv - xp_exp))
                    row["views"][band] = round(xv, 4)
            vals = [v for v in row["views"].values() if v is not None]
            if vals:
                max_spread = max(max_spread, max(vals) - min(vals))
            frame_rows.append(row)
        ok_align = (not missing_slots) and max_dev <= 0.01 and max_spread <= 0.01
        chk("R3.05_frame_alignment",
            "基本结构图三视图 9 道舱壁（Fr4/24/26/38/46/54/66/78/86）按统一 XP(fr) 竖线筛选，三视图最大偏差≤0.01mm",
            ok_align,
            f"missing={missing_slots[:8]}; max_dev={max_dev:.6f}mm; cross_view_spread={max_spread:.6f}mm; rows={len(frame_rows)}",
            {"missing": missing_slots, "max_dev_mm": round(max_dev, 6),
             "max_spread_mm": round(max_spread, 6), "frames": frame_rows})

        # ---------- R3.06 与 M2 审定 JSON 同步 ----------
        struct = json.load(open(STRUCT, encoding="utf-8"))
        d2 = json.load(open(D2, encoding="utf-8"))
        geo = struct["design_geometry"]
        cm = {c["id"]: c for c in struct["components"]}
        all_texts = [t["text"] for t in all_texts_by["midship"]] + [t["text"] for t in all_texts_by["basic"]]
        joined = "\n".join(all_texts)

        def fx_name(s: str) -> str:
            s = str(s).replace("x", "×")
            return re.sub(r"(\d+)\.0(?=\D|$)", r"\1", s)

        def PROF(cid):
            c = cm[cid]
            a = c.get("actual")
            if isinstance(a, dict):
                if a.get("profile_name"):
                    return fx_name(a["profile_name"])
                if isinstance(a.get("profile"), dict) and a["profile"].get("name"):
                    return fx_name(a["profile"]["name"])
            ex = c.get("extra") or {}
            if isinstance(ex.get("profile"), str):
                return fx_name(ex["profile"])
            if isinstance(ex.get("profile"), dict) and ex["profile"].get("name"):
                return fx_name(ex["profile"]["name"])
            return ""

        tval = lambda cid: float(cm[cid]["actual_mm"])
        T_BOT = tval("P01_bottom_plate"); T_KEEL = tval("P02_keel_plate"); T_SHEER = tval("P05_sheerstrake")
        T_IB = tval("P09_inner_bottom_plate"); T_DECK = tval("P10_strength_deck"); T_EDGE = tval("P11_deck_edge_plate")
        T_CORNER = tval("P12_hatch_corner_insert"); T_COAM = tval("P20_coaming_long_plate")
        T_FLOOR = float(cm["P30_solid_floor"]["extra"]["t_actual_mm"])
        T_WTFLOOR = float(cm["P31_watertight_floor"]["actual"])
        hole_h = float(cm["P30_solid_floor"]["extra"]["manhole"]["h1_mm"])
        hole_b = float(cm["P30_solid_floor"]["extra"]["manhole"]["b1_mm"])
        HDB = geo["h_db_m"] * 1000.0
        req_tokens = [
            ("700", f"{HDB:.0f}"), ("L110×70×7", PROF("P35_bottom_longitudinal")),
            ("L125×80×7", PROF("P34_inner_bottom_longitudinal")),
            ("L125×80×8", PROF("P40_outer_ordinary_frame")),
            ("T275×8+140×8", PROF("P42_outer_strong_frame")),
            ("Φ108×4", PROF("P46_horizontal_strut")), ("Φ60×4", PROF("P47_diagonal_strut")),
            ("Φ168×7", fx_name(cm["ER05_pillar"]["extra"]["profile"]["name"])),
            ("380×500", f"{hole_h:.0f}×{hole_b:.0f}"),
            ("FB120×12", f"FB{geo['coaming_flange_mm'][0]:g}×{geo['coaming_flange_mm'][1]:g}"),
            ("Fr46", "Fr46"), ("CB*3184-83", "CB*3184-83"),
        ]
        miss_req = []
        for label, val in req_tokens:
            if label == "L110×70×7":
                if val not in joined and val.replace("×", "x") not in joined:
                    miss_req.append(f"{label}={val}")
            elif val not in joined:
                miss_req.append(f"{label}={val}")
        sec = d2["section"]; par = d2["parameters"]
        dyn_checks = [
            ("W0", f"{par['W0']:.2f}"), ("I0", f"{par['I0']:.2f}"),
            ("W_bottom", f"{sec['W_bottom_cm2m']:.1f}"), ("W_deck(VD)", f"{sec['W_deck_VD_cm2m']:.1f}"),
            ("I_total", f"{sec['I_total_cm2m2']:.1f}"), ("z_n", f"{sec['z_n_m']:.3f}"),
            ("VD", f"{sec['VD_m']:.3f}"),
            ("plate t_bottom", f"船底板 t={T_BOT:g}"), ("plate t_sheer", f"舷顶列板 800×{T_SHEER:g}"),
            ("plate t_ib", f"内底板 t={T_IB:g}"), ("plate t_deck", f"强力甲板 t={T_DECK:g}"),
            ("plate edge", f"甲板边板 1000×{T_EDGE:g}"),
            ("t_keel label", f"平板龙骨 1000×{T_KEEL:g}"),
            ("hole label", f"人孔 {hole_h:.0f}×{hole_b:.0f}"),
            ("floor", f"实肋板 {HDB:.0f}×{T_FLOOR:g}"), ("wt floor", f"水密实肋板 t={T_WTFLOOR:g}"),
            ("corner", f"t={T_CORNER:g}"), ("coaming", f"1000×{T_COAM:g}"),
            ("prof strong", PROF("P26_deck_strong_beam_outside")),
            ("prof coam girder", "T" + "×".join(f"{v:g}" for v in geo["coaming_vertical_girder_mm"][:2]) + "+" +
             "×".join(f"{v:g}" for v in geo["coaming_vertical_girder_mm"][2:])),
            ("prof er floor", PROF("ER02_floor")), ("prof er beam", PROF("ER07_deck_beam")),
            ("prof bh girder", PROF("BH_fr26_cargo_aft_vertical_girder")),
            ("prof bh stiff", PROF("BH_fr26_cargo_aft_stiffener")),
            ("prof wing girder", PROF("BH_wing_horizontal_girder")),
            ("prof wing stiff", PROF("BH_wing_stiffener")),
            ("prof swash", PROF("BH_swash_stiffener_fr46")),
        ]
        miss_dyn = []
        for label, val in dyn_checks:
            if val and val not in joined:
                miss_dyn.append(f"{label}={val}")
        ok_sync = len(miss_req) == 0 and len(miss_dyn) == 0
        chk("R3.06_m2_sync",
            "两张图文本包含全部 M2 核心真值 token 且板厚/型材/总纵特征数值与 JSON 动态一致（105 项、主尺度、剖面模数、板厚与型材）",
            ok_sync, f"missing_core={miss_req}; missing_dyn={miss_dyn}",
            {"missing_core": miss_req, "missing_dyn": miss_dyn,
             "per_file_texts": {"midship": len(all_texts_by["midship"]), "basic": len(all_texts_by["basic"])}})

        # ---------- R3.07 禁用串/错别字扫描 ----------
        forbidden = [
            "HH" + "4675", "HH" + "40023", "HH" + "4612",
            "94" + "." + "60", "118" + "." + "6",
            "\u90a6\u7ed2", "[14a", "[14b", "[18a",
            "FB90" + "×5", "FB90" + "x5", "450mm" + "双层底",
            "Worker", "worker", "DeepSeek", "TODO", "None", ".json", "M1", "M2", "Python",
        ]
        hits = {}
        for tag in ("midship", "basic"):
            txt = "\n".join(t["text"] for t in all_texts_by[tag])
            for pat in forbidden:
                n = txt.count(pat)
                if n:
                    hits[f"{tag}:{pat}"] = n
        chk("R3.07_forbidden_scan",
            "两张图文本零模板船号/旧图号、零旧指导书错别字、零旧型材/旧双底串、零 Worker/DeepSeek/TODO/None/.json/M1/M2",
            len(hits) == 0, f"hits={hits}", {"hits": hits, "forbidden": forbidden})

        # ---------- R3.08 真实 AutoCAD 矢量 PDF ----------
        vec_ok = True
        vec_detail = {}
        for key in ("midship", "basic"):
            info = pdf_a2 if key == "midship" else pdf_a1
            creator = str(info.get("creator", ""))
            producer = str(info.get("producer", ""))
            ok = ("AutoCAD" in creator) and ("pdfplot" in producer.lower() or "acad" in producer.lower()) \
                 and info.get("n_images", 1) == 0 and info.get("n_vector_drawings", 0) >= 500
            vec_detail[key] = {"creator": creator, "producer": producer,
                               "images": info.get("n_images"), "vector_drawings": info.get("n_vector_drawings"),
                               "ok": ok}
            vec_ok = vec_ok and ok
        chk("R3.08_pdf_vector_authentic",
            "两张 PDF 为真实 AutoCAD 2026 出图：元数据 Creator 含 AutoCAD、Producer 含 pdfplot，0 位图，矢量绘图路径≥500",
            vec_ok, f"detail={vec_detail}", {"detail": vec_detail})

        # ---------- R3.09 严格 GB2312 字符安全（Round 2 升级） ----------
        glyph_bad = []
        glyph_scanned = 0
        for tag, doc in docs.items():
            for e in doc.modelspace().query("TEXT MTEXT"):
                glyph_scanned += 1
                txt = str(e.dxf.text) if e.dxftype() == "TEXT" else (e.plain_text() if hasattr(e, "plain_text") else str(e.text))
                for ch in txt:
                    if ord(ch) < 128:
                        continue
                    try:
                        ch.encode("gb2312")
                    except UnicodeEncodeError:
                        glyph_bad.append({"file": tag, "char": ch, "codepoint": hex(ord(ch)), "text": txt[:70]})
                        break
        chk("R3.09_shx_glyph_safe",
            "两张图全部 TEXT/MTEXT 非 ASCII 字符严格通过 gb2312 编码校验（彻底封杀 – ⊕ · ² ³ ¹ ∅ 等在 gbcbig.shx 出 ? 的非 GB2312 字符）",
            len(glyph_bad) == 0, f"scanned_texts={glyph_scanned}; bad={glyph_bad[:8]}",
            {"scanned_texts": glyph_scanned, "strict_encoding": "gb2312", "bad": glyph_bad})

        # ---------- R3.10 基本结构图构件引注零压线 ----------
        callout_bad = []
        clearance_rows = []
        n_callouts = 0
        for tag in ("basic", "midship"):
            struct_segs = [(p1, p2) for (p1, p2, lay, tp) in all_segments_by[tag] if lay in STRUCT_LAYERS]
            callouts = [t for t in all_texts_by[tag] if t.get("layer") == "标注"]
            n_callouts += len(callouts)
            for tx in callouts:
                box = tx["bbox"]
                hits_lay = []
                for p1, p2, lay, tp in all_segments_by[tag]:
                    if lay not in STRUCT_LAYERS:
                        continue
                    if seg_hits_box(p1, p2, box):
                        hits_lay.append(lay)
                        break
                rec = {"file": tag, "text": tx["text"], "xy": [round(tx["x"], 1), round(tx["y"], 1)],
                       "hits": len(hits_lay), "layers": sorted(set(hits_lay))}
                clearance_rows.append(rec)
                if hits_lay:
                    callout_bad.append(rec)
        chk("R3.10_text_line_clearance",
            "两张图全部标注层（标注）引注文字包围盒 0 压线（不被粗/细实线、粗/细虚线、粗单/双点结构线穿过）",
            n_callouts > 0 and len(callout_bad) == 0,
            f"callouts={n_callouts}; bad={len(callout_bad)}; sample={callout_bad[:8]}",
            {"n_callouts": n_callouts, "bad": callout_bad[:30], "rows": clearance_rows})

        # ---------- R3.11 拓扑闭合（主结构线 0 悬空端点） ----------
        topo_detail = {}
        topo_total_bad = 0
        for tag in ("midship", "basic"):
            segs = all_segments_by[tag]
            # 所有结构线（含中心线）作为吸附目标
            targets = all_segments_by[tag]
            bad = []
            checked_eps = 0
            for idx, (a, b, lay, tp) in enumerate(segs):
                if lay not in TOPO_ORIGIN_LAYERS:
                    continue
                L = math.hypot(b[0] - a[0], b[1] - a[1])
                if L < 1.5:
                    continue
                for pt in (a, b):
                    checked_eps += 1
                    mind = 1e9
                    for j, (c, d, lay2, tp2) in enumerate(targets):
                        if j == idx:
                            continue
                        dist = dist_point_seg(pt[0], pt[1], c, d)
                        if dist < mind:
                            mind = dist
                            if mind <= 0.15:
                                break
                    if mind > 0.15:
                        bad.append({"layer": lay, "pt": [round(pt[0], 2), round(pt[1], 2)],
                                    "len": round(L, 2), "dist": round(mind, 3)})
            topo_total_bad += len(bad)
            topo_detail[tag] = {"checked_long_segments": sum(
                1 for a, b, lay, tp in segs if lay in TOPO_ORIGIN_LAYERS and math.hypot(b[0] - a[0], b[1] - a[1]) >= 1.5),
                "checked_endpoints": checked_eps, "dangling": len(bad), "samples": bad[:16]}
        chk("R3.11_topology_closure",
            "两张 DXF 主结构层（粗实线/粗虚线）长线段（纸面≥1.5 mm）非正常悬空端点总数严格等于 0（吸附阈值 0.15 mm）",
            topo_total_bad == 0,
            f"midship={topo_detail['midship']['dangling']}, basic={topo_detail['basic']['dangling']}; "
            f"midship_sample={topo_detail['midship']['samples'][:6]}; basic_sample={topo_detail['basic']['samples'][:6]}",
            topo_detail)

        # ---------- R3.12 模板级密度与全船覆盖 ----------
        def coverage(view: str, zone: str):
            frs = list(range(-4, 24)) if zone == "aft" else list(range(79, 98))
            band = {"deck": (235.0, 372.0), "bottom": (75.0, 212.0)}[view]
            hit = 0
            miss = []
            for fr in frs:
                xp = XP(fr)
                ok = False
                for v in vsegs:
                    if abs(v["x"] - xp) <= 0.3 and v["len"] >= 8.0:
                        overlap = min(v["y1"], band[1]) - max(v["y0"], band[0])
                        if overlap >= 8.0:
                            ok = True
                            break
                if ok:
                    hit += 1
                else:
                    miss.append(fr)
            return {"hit": hit, "total": len(frs), "fraction": round(hit / len(frs), 4), "miss": miss}
        covers = {f"{v}_{z}": coverage(v, z) for v in ("deck", "bottom") for z in ("aft", "fore")}
        cover_ok = all(c["fraction"] >= 0.85 for c in covers.values())
        midship_tokens = ["#51", "#50", "#26", "#14", "Ⅰ", "Ⅱ", "Ⅲ", "Ⅳ", "旁桁材开孔图",
                          "A-A", "B-B", "舷顶列板", "R2", "封底焊", "CB*3184-83"]
        midship_joined = "\n".join(t["text"] for t in all_texts_by["midship"])
        miss_mid_tokens = [t for t in midship_tokens if t not in midship_joined]
        geom_mid = dxf_info["midship"]["n_geom_nonframe"]
        geom_basic = dxf_info["basic"]["n_geom_nonframe"]
        ok_density = (geom_basic >= 1200 and geom_mid >= 550 and cover_ok and not miss_mid_tokens)
        chk("R3.12_template_density_and_completeness",
            "基本结构图几何图元≥1200且主甲板/舱底图首尾（Fr-4..23 / Fr79..97）横梁/肋板覆盖率≥85%；中横剖面图几何图元≥550且必备标识 #51/#50/#26/#14/Ⅰ-Ⅳ/旁桁材开孔图/A-A/B-B/舷顶列板/R2/封底焊/CB*3184-83 齐全",
            ok_density,
            f"geom_basic={geom_basic}, geom_midship={geom_mid}; covers={ {k: (v['hit'], v['total'], v['fraction']) for k, v in covers.items()} }; miss_mid_tokens={miss_mid_tokens}",
            {"geom_basic": geom_basic, "geom_midship": geom_mid, "coverage": covers,
             "midship_required_tokens": midship_tokens, "missing_midship_tokens": miss_mid_tokens})

        # ---------- R3.13 14 张高清切片 ----------
        CROPS.mkdir(parents=True, exist_ok=True)
        CROP_DEFS = [
            ("midship_full.png", "midship", None, 220),
            ("midship_z1_weak_fr51.png", "midship", (30, 228, 176, 406), 230),
            ("midship_z2_strong_fr50.png", "midship", (170, 222, 336, 406), 230),
            ("midship_z3_bhd_fr26_bb.png", "midship", (30, 22, 206, 200), 230),
            ("midship_z4_er_fr14.png", "midship", (196, 18, 336, 242), 230),
            ("midship_z5_nodes_I_IV.png", "midship", (336, 64, 464, 216), 230),
            ("midship_z6_girder_AA_sheer1to3.png", "midship", (336, 78, 582, 405), 230),
            ("midship_z7_title_dims.png", "midship", (398, 6, 582, 84), 230),
            ("basic_full.png", "basic", None, 220),
            ("basic_z1_aft_er.png", "basic", (36, 60, 258, 560), 220),
            ("basic_z2_cargo_mid.png", "basic", (252, 60, 650, 560), 220),
            ("basic_z3_hatch_corner.png", "basic", (235, 238, 352, 382), 240),
            ("basic_z4_fore_peak.png", "basic", (600, 62, 800, 560), 220),
            ("basic_z5_title_specs.png", "basic", (25, 6, 835, 86), 220),
        ]
        crop_info = []
        crop_err = []
        for nm, which, box, dpi in CROP_DEFS:
            pdfp = FILES["midship_pdf"][0] if which == "midship" else FILES["basic_pdf"][0]
            Hpa = 420.0 if which == "midship" else 594.0
            try:
                info = render_crop(nm, pdfp, Hpa, box, dpi)
                crop_info.append(info)
                if info["bytes"] < 20000 or info["w"] < 400 or info["h"] < 250:
                    crop_err.append(f"{nm}:small({info['bytes']},{info['w']}x{info['h']})")
                if dpi < 220:
                    crop_err.append(f"{nm}:dpi<220")
            except Exception as ex:
                crop_err.append(f"{nm}:{ex}")
        expected_names = [c[0] for c in CROP_DEFS]
        existing = sorted(p.name for p in CROPS.glob("*.png"))
        ok_crops = len(crop_info) == 14 and not crop_err and all(n in existing for n in expected_names)
        chk("R3.13_high_res_zone_crops",
            "从两张最终 AutoCAD PDF 渲染 14 张 ≥220 DPI 分区高清切片至 output/review_crops/（8 张中横 + 6 张基本结构，文件名与规范一致）",
            ok_crops,
            f"count={len(crop_info)}/14; errors={crop_err[:5]}; sample={[(c['name'], c['w'], c['h'], c['dpi'], c['bytes']) for c in crop_info[:4]]}",
            {"crops": crop_info, "expected_names": expected_names, "errors": crop_err})

    except Exception as exc:
        chk("R3.99_gate_exception", "门禁执行无异常", False, f"{exc}\n{traceback.format_exc()[-1600:]}")

    overall = all(c["pass"] for c in CHECKS) and len(CHECKS) > 0
    failures = [c["id"] for c in CHECKS if not c["pass"]]
    report = {
        "gate": "R3",
        "generated_at": "2026-12-22",
        "overall_pass": overall,
        "summary": {"total_checks": len(CHECKS), "passed": len(CHECKS) - len(failures),
                    "failed": len(failures), "failures": failures},
        "checks": CHECKS,
    }
    GATE.parent.mkdir(parents=True, exist_ok=True)
    GATE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[R3 GATE] {'PASS' if overall else 'FAIL'}  checks={len(CHECKS)} passed={len(CHECKS)-len(failures)} failed={len(failures)}")
    for c in CHECKS:
        print(f"  {'PASS' if c['pass'] else 'FAIL'} {c['id']} — {c['detail'][:320]}")
    print(f"report -> {GATE}")
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
