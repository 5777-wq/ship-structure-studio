#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Unified CLI entrypoint for the v6 surgical in-place CAD engine.

Chains:
  1) Mother DXFs -> cad_plan1/run_plan1.py (--no-autocad --no-audit) -> _v4_stage/
     (or reuse an existing --v4-dir)
  2) _v4_stage/ -> v6_midship.build_midship & v6_basic.build_basic -> out_dir/
  3) Optional AutoCAD headless export (DWG 2018 + monochrome.ctb PDF + 250 DPI PNG)
  4) Optional 300 DPI verification crops -> out_dir/v6_zoom300/
  5) Optional R3V6 surgical gate -> out_dir/v6_audit_report.json
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG_ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "cad_v5"))

import v5_common as V  # noqa: E402
import v6_basic  # noqa: E402
import v6_midship  # noqa: E402

ZOOM_BOXES = {
    "midship": [
        ("M01_51.png", (90.0, 30.0, 230.0, 196.0)),
        ("M02_50.png", (270.0, 30.0, 430.0, 196.0)),
        ("M03_26_BB.png", (70.0, 228.0, 240.0, 408.0)),
        ("M07_open_AA.png", (444.0, 113.0, 578.0, 240.0)),
        ("M08_1to3.png", (504.0, 246.0, 583.0, 334.0)),
    ],
    "basic": [
        ("B02_deckhouse_stern.png", (37.5, 12.8, 275.0, 206.5)),
        ("B03_hatch_fr46.png", (237.5, 100.3, 650.0, 375.3)),
        ("B05_fore_bottom.png", (600.0, 344.0, 793.8, 512.8)),
    ],
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ship-structure-studio v6 surgical in-place CAD builder")
    ap.add_argument("--template-midship", default="", help="原院中横母图 DXF 路径（与 --template-basic 成对使用）")
    ap.add_argument("--template-basic", default="", help="原院基本结构母图 DXF 路径")
    ap.add_argument("--v4-dir", default="", help="可选：已生成的 Plan 1 v4 DXF 目录，跳过 cad_plan1 阶段")
    ap.add_argument("--spec", default=str(PKG_ROOT / "examples" / "ndh282_spec.json"))
    ap.add_argument("--config", default=str(PKG_ROOT / "examples" / "plan1_ndh282_config.json"))
    ap.add_argument("--cad-source", default=str(PKG_ROOT / "examples" / "cad_source_extract.json"))
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--accore", default="", help="accoreconsole.exe 路径（也可通过 ACCORE_CONSOLE 环境变量）")
    ap.add_argument("--no-autocad", action="store_true")
    ap.add_argument("--no-crops", action="store_true")
    ap.add_argument("--no-audit", action="store_true")
    ap.add_argument("--keep-stage", action="store_true")
    args = ap.parse_args(argv)

    t0 = time.time()
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    spec_path = Path(args.spec).resolve()

    stage_dir = None
    if args.v4_dir:
        src_dir = Path(args.v4_dir).resolve()
    else:
        tm = Path(args.template_midship).resolve() if args.template_midship else None
        tb = Path(args.template_basic).resolve() if args.template_basic else None
        if not (tm and tb and tm.exists() and tb.exists()):
            raise SystemExit("[cad_v6] Provide either --v4-dir OR existing --template-midship and --template-basic DXFs.")
        stage_dir = out_dir / "_v4_stage"
        if stage_dir.exists():
            shutil.rmtree(stage_dir)
        stage_dir.mkdir(parents=True, exist_ok=True)
        plan1_cmd = [
            sys.executable, str(PKG_ROOT / "scripts" / "cad_plan1" / "run_plan1.py"),
            "--template-midship", str(tm),
            "--template-basic", str(tb),
            "--config", str(Path(args.config).resolve()),
            "--cad-source", str(Path(args.cad_source).resolve()),
            "--out-dir", str(stage_dir),
            "--no-autocad", "--no-audit",
        ]
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        print("[cad_v6] STAGE1 cad_plan1:", " ".join(plan1_cmd), flush=True)
        subprocess.run(plan1_cmd, check=True, env=env)
        src_dir = stage_dir

    import json as _json
    _spec_obj = _json.loads(spec_path.read_text(encoding="utf-8")) if spec_path.exists() else {}
    _ship_name = os.environ.get("SHIP_STUDIO_SHIP_NAME") or str((_spec_obj.get("project") or {}).get("ship_name") or "宁东湖 282")
    _ship_tag = _ship_name.replace(" ", "")
    _struct_p = out_dir / "structure_components_2026.json"
    _d2_p = out_dir / "design2_results.json"

    m_src = src_dir / V.SHEET_INFO["midship"]["dxf"]
    b_src = src_dir / V.SHEET_INFO["basic"]["dxf"]
    m_dst = out_dir / f"中横剖面图-{_ship_tag}.dxf"
    b_dst = out_dir / f"基本结构图-{_ship_tag}.dxf"

    print("[cad_v6] STAGE2 build_midship ->", m_dst, flush=True)
    v6_midship.build_midship(
        m_src, m_dst, out_dir / "v6_midship_log.json",
        spec_path=spec_path,
        struct_path=_struct_p if _struct_p.exists() else None,
        d2_path=_d2_p if _d2_p.exists() else None,
    )
    print("[cad_v6] STAGE2 build_basic   ->", b_dst, flush=True)
    v6_basic.build_basic(
        b_src, b_dst, out_dir / "v6_basic_log.json",
        spec_path=spec_path,
        struct_path=_struct_p if _struct_p.exists() else None,
        d2_path=_d2_p if _d2_p.exists() else None,
    )

    if stage_dir is not None and not args.keep_stage:
        shutil.rmtree(stage_dir, ignore_errors=True)

    if not args.no_autocad:
        accore = V.resolve_accore(args.accore or None)
        print(f"[cad_v6] STAGE3 AutoCAD export via {accore}", flush=True)
        for kind in ("midship", "basic"):
            info = V.SHEET_INFO[kind]
            res = V.export_autocad(
                kind,
                out_dir / info["dxf"],
                out_dir / info["dwg"],
                out_dir / info["pdf"],
                accore,
            )
            png_res = V.render_pdf_png(out_dir / info["pdf"], out_dir / info["png"], dpi=250)
            print(
                f"[cad_v6]   {kind}: dwg={res['dwg_bytes']} B, pdf={res['pdf_bytes']} B, "
                f"drawings={res['pdf_drawings']}, png={png_res['width']}x{png_res['height']}",
                flush=True,
            )
        if not args.no_crops:
            crop_dir = out_dir / "v6_zoom300"
            n_crops = 0
            for kind, items in ZOOM_BOXES.items():
                pdf_p = out_dir / V.SHEET_INFO[kind]["pdf"]
                for fname, box in items:
                    V.crop_pdf(pdf_p, crop_dir / fname, box, dpi=300)
                    n_crops += 1
            print(f"[cad_v6] STAGE4 zoom crops generated: {n_crops} -> {crop_dir}", flush=True)
    else:
        print("[cad_v6] --no-autocad: skipped DWG/PDF/PNG export and zoom crops.", flush=True)

    rc = 0
    if not args.no_audit:
        gate_script = PKG_ROOT / "reviewers" / "r3_v6_surgical_gate.py"
        audit_out = out_dir / "v6_audit_report.json"
        cmd = [
            sys.executable, str(gate_script),
            "--spec", str(spec_path),
            "--out-dir", str(out_dir),
            "--gate-out", str(audit_out),
        ]
        if args.no_autocad:
            cmd.append("--no-autocad")
        env = os.environ.copy()
        env["PYTHONIOENCODING"] = "utf-8"
        print("[cad_v6] STAGE5 R3V6 surgical audit:", " ".join(cmd), flush=True)
        rc = subprocess.run(cmd, env=env).returncode

    print(f"[cad_v6] done in {time.time() - t0:.1f}s rc={rc} -> {out_dir}", flush=True)
    return rc


if __name__ == "__main__":
    sys.exit(main())
