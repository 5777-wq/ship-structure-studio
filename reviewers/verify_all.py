#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run R1-R4 gates in sequence and write an aggregate verify_report.json."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

RV = Path(__file__).resolve().parent
GATES = [
    ("R1", "r1_design1_gate.py"),
    ("R2", "r2_structure_gate.py"),
    ("R3", "r3_cad_gate.py"),
    ("R4", "r4_doc_gate.py"),
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ship-structure-studio composite verifier (R1-R4)")
    ap.add_argument("--workspace", default=str(Path.cwd()))
    ap.add_argument("--spec", default=None)
    ap.add_argument("--offsets", default=None)
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--report-name", default="verify_report.json")
    ap.add_argument("--cad-mode", choices=["code", "template_in_place", "template_topology_fixed", "template_surgical"], default="code")
    ap.add_argument("--plan1-midship-template", default=None, help="若提供则追加 R3P Plan 1 门禁的中横母图 DXF 路径")
    ap.add_argument("--plan1-basic-template", default=None, help="若提供则追加 R3P Plan 1 门禁的基本图母图 DXF 路径")
    ap.add_argument("--plan1-config", default=None, help="Plan 1 数据配置 JSON（默认使用包内 examples/plan1_ndh282_config.json）")
    args = ap.parse_args(argv)

    ws = Path(args.workspace).resolve()
    out_dir = Path(args.out_dir).resolve() if args.out_dir else (ws / "output")
    gate_dir = out_dir / "gates"
    gate_dir.mkdir(parents=True, exist_ok=True)
    spec = str(Path(args.spec).resolve()) if args.spec else str(ws / "work" / "ndh282_spec.json")
    offsets = str(Path(args.offsets).resolve()) if args.offsets else str(ws / "work" / "ndh282_offsets_and_bonjean_ref.json")

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    if args.cad_mode == "template_surgical":
        gates = [
            ("R1", "r1_design1_gate.py"),
            ("R2", "r2_structure_gate.py"),
            ("R3V6", "r3_v6_surgical_gate.py"),
            ("R4", "r4_doc_gate.py"),
        ]
    elif args.cad_mode == "template_topology_fixed":
        gates = [
            ("R1", "r1_design1_gate.py"),
            ("R2", "r2_structure_gate.py"),
            ("R3V5", "r3_v5_topology_gate.py"),
            ("R4", "r4_doc_gate.py"),
        ]
    else:
        gates = list(GATES)
        if args.plan1_midship_template and args.plan1_basic_template:
            gates.append(("R3P", "r3_plan1_gate.py"))
    results = []
    t0 = time.time()
    for name, script in gates:
        gate_out = gate_dir / f"{name.lower()}_report.json"
        cmd = [sys.executable, str(RV / script), "--workspace", str(ws), "--spec", spec,
               "--offsets", offsets, "--out-dir", str(out_dir), "--gate-out", str(gate_out)]
        if script == "r3_plan1_gate.py":
            cfg_path = Path(args.plan1_config).resolve() if args.plan1_config else (RV.parent / "examples" / "plan1_ndh282_config.json")
            cmd += ["--template-midship", str(Path(args.plan1_midship_template).resolve()),
                    "--template-basic", str(Path(args.plan1_basic_template).resolve()),
                    "--config", str(cfg_path)]
        print(f"[verify_all] RUN {name}: {script}", flush=True)
        proc = subprocess.run(cmd, env=env)
        rec = {"gate": name, "script": script, "exit_code": proc.returncode,
               "report": str(gate_out), "overall_pass": False}
        if gate_out.exists():
            try:
                rep = json.loads(gate_out.read_text(encoding="utf-8"))
                rec["overall_pass"] = bool(rep.get("overall_pass"))
                rec["summary"] = rep.get("summary")
            except Exception as exc:
                rec["error"] = f"report parse error: {exc}"
        results.append(rec)
    all_pass = all(r["exit_code"] == 0 and r["overall_pass"] for r in results)
    agg = {
        "schema": "ship-structure-studio.verify_all.v1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "workspace": str(ws),
        "out_dir": str(out_dir),
        "elapsed_s": round(time.time() - t0, 1),
        "overall_pass": all_pass,
        "gates": results,
    }
    report_path = out_dir / args.report_name
    report_path.write_text(json.dumps(agg, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[verify_all] overall_pass={all_pass}; report -> {report_path}")
    return 0 if all_pass else 1


if __name__ == "__main__":
    sys.exit(main())
