#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the 4 M4 embedding figures (midship_nodes_AB / midship_node_C / midship_crop_cargo /
basic_full) from the current CAD PDFs/PNG using examples/m4_crop_layout.json."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from m4_crops import make_all


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ship-structure-studio M4 crop generator")
    ap.add_argument("--out-dir", default=str(Path.cwd() / "output"))
    ap.add_argument("--layout", default="auto", help="auto | v4_template_in_place | v3_code | any layout id in examples/m4_crop_layout.json")
    ap.add_argument("--midship-pdf", default=None)
    ap.add_argument("--basic-pdf", default=None)
    ap.add_argument("--basic-png", default=None)
    args = ap.parse_args(argv)
    res = make_all(args.out_dir, layout=args.layout, midship_pdf=args.midship_pdf, basic_pdf=args.basic_pdf, basic_png=args.basic_png)
    print("[make_m4_crops] " + json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
