# -*- coding: utf-8 -*-
"""CLI entry for 《中横剖面图》 (V3 Shapely CAD Kernel + Archetype 1)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

CAD_DIR = Path(__file__).resolve().parent
PKG_ROOT = CAD_DIR.parents[1]
if str(CAD_DIR) not in sys.path:
    sys.path.insert(0, str(CAD_DIR))
if str(CAD_DIR / "archetypes") not in sys.path:
    sys.path.insert(0, str(CAD_DIR / "archetypes"))

from archetype_1_hybrid import build_midship_section, load_ship_bundle


def main(argv=None) -> int:
    ex = PKG_ROOT / "examples"
    ap = argparse.ArgumentParser(description="Generate A2 Midship Section via Shapely CAD Kernel")
    ap.add_argument("--spec", default=str(ex / "ndh282_spec.json"))
    ap.add_argument("--cad-source", default=str(ex / "cad_source_extract.json"))
    ap.add_argument("--cad-details", default=str(ex / "cad_template_details_exact.json"))
    ap.add_argument("--out-dir", default=str(PKG_ROOT / "studio_out"))
    ap.add_argument("--no-autocad", action="store_true")
    args = ap.parse_args(argv)

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle = load_ship_bundle(
        spec_path=Path(args.spec).resolve(),
        comp_path=out_dir / "structure_components_2026.json",
        d2_path=out_dir / "design2_results.json",
        source_path=Path(args.cad_source).resolve(),
        details_path=Path(args.cad_details).resolve(),
    )
    import os
    ship_name = os.environ.get("SHIP_STUDIO_SHIP_NAME") or bundle["spec"]["project"]["ship_name"]
    ship_tag = ship_name.replace(" ", "")
    res = build_midship_section(
        bundle,
        out_dxf=out_dir / f"中横剖面图-{ship_tag}.dxf",
        out_dwg=out_dir / f"中横剖面图-{ship_tag}.dwg",
        out_pdf=out_dir / f"中横剖面图-{ship_tag}.pdf",
        run_autocad=not args.no_autocad,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
