#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run Plan 1 template-in-place CAD engine (generalized).

Usage:
  python scripts/cad_plan1/run_plan1.py \
    --template-midship path/to/tpl_midship1.dxf --template-basic path/to/tpl_basic3.dxf \
    --config examples/plan1_ndh282_config.json --out-dir ./plan1_out [--no-autocad] [--accore path]
"""
from __future__ import annotations

import argparse
import datetime
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG_ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import plan1_common as C
import plan1_audit as A


def _run_drawing(kind: str, cfg: dict, template_path: Path, out_dir: Path, tpl: dict, accore, no_autocad: bool):
    dcfg = cfg["drawings"][kind]
    sheet = dcfg["sheet"]
    out_dir.mkdir(parents=True, exist_ok=True)
    doc, msp, keep, lmeta = C.load_mother(template_path, dcfg.get("window"))
    window = lmeta["window"]
    stats = {"kind": kind, "template": str(template_path), "dropped": lmeta,
             "kept_entities": len(keep)}
    tr = dcfg.get("transform", {"k": 1.0, "tx": 0.0, "ty": 0.0})
    stats["transform"] = C.apply_layout_transform(msp, doc, keep, window, tr["k"], tr["tx"], tr["ty"])
    deleted_geom = []
    for h in dcfg.get("geom_delete", []) or []:
        e = doc.entitydb.get(h)
        if e is not None:
            msp.delete_entity(e)
            deleted_geom.append(h)
    stats["geom_deleted"] = deleted_geom
    log = C.replace_texts_and_dims(doc, msp, dcfg)
    miss = C.missing_handles(log)
    if miss:
        raise RuntimeError(f"mapping handles missing in template ({kind}): {miss[:6]}")
    stats["replace_log_rows"] = len(log)
    stats["replace_actions"] = {a: sum(1 for r in log if r.get("action") == a) for a in ("replace", "keep", "delete", "override", "missing")}
    moves = {}
    for h, dxy in (dcfg.get("dim_block_moves", {}) or {}).items():
        moves[h] = C.shift_dim_block_text(doc, h, float(dxy[0]), float(dxy[1]))
    stats["dim_block_moves"] = moves
    nudges = {}
    for h, dxy in (dcfg.get("label_nudges", {}) or {}).items():
        if C.nudge_text_entity(doc, h, float(dxy[0]), float(dxy[1])):
            nudges[h] = dxy
    stats["label_nudges"] = nudges
    trims = {}
    for h, xmax in (dcfg.get("poly_trims", {}) or {}).items():
        if C.trim_polyline_x(doc, h, float(xmax)):
            trims[h] = xmax
    stats["poly_trims"] = trims
    if dcfg.get("cargo_upgrade"):
        stats["cargo_upgrade"] = C.run_cargo_upgrade(msp, dcfg["cargo_upgrade"])
    C.purge_after_edits(doc)
    C.ensure_text_style(doc)
    stats["frame"] = C.draw_formal_frame(msp, sheet, dcfg["frame"], tpl, dcfg.get("frame_special"))
    stats["added_texts"] = C.add_texts(msp, dcfg.get("add_texts", []))
    stats["added_lines"] = C.add_lines(msp, dcfg.get("add_lines", []))
    dxf_path = out_dir / sheet["dxf_name"]
    C.save_doc(doc, dxf_path)
    res = {"dxf": str(dxf_path)}
    if not no_autocad:
        exp = C.export_with_autocad(dxf_path, out_dir / sheet["dwg_name"], out_dir / sheet["pdf_name"], sheet, accore=accore)
        res.update(exp)
        res.update(C.render_pdf_png(out_dir / sheet["pdf_name"], out_dir / sheet["png_name"], dpi=250))
    stats["outputs"] = res
    return {"log": log, "stats": stats}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ship-structure-studio Plan 1 template-in-place CAD engine")
    ap.add_argument("--template-midship", required=True)
    ap.add_argument("--template-basic", required=True)
    ap.add_argument("--config", default=str(PKG_ROOT / "examples" / "plan1_ndh282_config.json"))
    ap.add_argument("--cad-source", default=str(PKG_ROOT / "examples" / "cad_source_extract.json"))
    ap.add_argument("--out-dir", default=str(Path.cwd() / "plan1_out"))
    ap.add_argument("--only", choices=["midship", "basic"], default=None)
    ap.add_argument("--no-autocad", action="store_true")
    ap.add_argument("--accore", default=None)
    ap.add_argument("--no-audit", action="store_true")
    args = ap.parse_args(argv)

    cfg = C.load_json(args.config)
    tpl = C.load_json(args.cad_source)["nanjing_haihui_templates"]
    templates = {"midship": Path(args.template_midship).resolve(), "basic": Path(args.template_basic).resolve()}
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    kinds = [args.only] if args.only else ["midship", "basic"]
    t0 = time.time()
    alllog, allstats = {}, {}
    for kind in kinds:
        res = _run_drawing(kind, cfg, templates[kind], out_dir, tpl, args.accore, args.no_autocad)
        alllog[kind] = res["log"]
        allstats[kind] = res["stats"]
        print(f"[plan1] {kind}: kept={res['stats']['kept_entities']} transform={res['stats']['transform']} "
              f"actions={res['stats']['replace_actions']} outputs={res['stats']['outputs'].get('dxf')}")
    (out_dir / "plan1_replace_log.json").write_text(json.dumps(
        {"schema": "ship-structure-studio.plan1_replace_log.v1",
         "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
         "config": str(Path(args.config).resolve()), "drawings": {k: {"stats": allstats[k], "log": alllog[k]} for k in kinds}},
        ensure_ascii=False, indent=1), encoding="utf-8")
    (out_dir / "plan1_build_report.json").write_text(json.dumps(
        {"schema": "ship-structure-studio.plan1_build.v1", "elapsed_s": round(time.time() - t0, 1),
         "config": str(Path(args.config).resolve()), "stats": allstats}, ensure_ascii=False, indent=1), encoding="utf-8")
    rc = 0
    if not args.no_audit and not args.only and not args.no_autocad:
        report = A.run_audit(out_dir, cfg, templates, tpl, out_json=out_dir / "plan1_audit_report.json")
        A.print_summary(report)
        rc = 0 if report["overall_pass"] else 1
    elif args.no_autocad:
        print("[plan1] --no-autocad: PDF/DWG-dependent audit skipped (DXF only). Run with AutoCAD for full audit.")
    print(f"[plan1] done in {time.time() - t0:.1f}s -> {out_dir}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
