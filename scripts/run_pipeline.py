#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ship-structure-studio unified CLI orchestrator.

Stages: calc1, calc2, cad, doc, verify, verify_calc
All paths are resolved from CLI arguments or package-relative examples/.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]
SC = PKG_ROOT / "scripts"
RV = PKG_ROOT / "reviewers"
EX = PKG_ROOT / "examples"


def _log(msg: str) -> None:
    print(f"[run_pipeline] {msg}", flush=True)


def _run(cmd) -> None:
    _log("RUN " + " ".join(str(c) for c in cmd))
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    subprocess.run([str(c) for c in cmd], check=True, env=env)


def _finite(x) -> bool:
    try:
        return math.isfinite(float(x))
    except Exception:
        return False


def verify_calc(out_dir: Path, spec_path: Path) -> int:
    """Aggregate deterministic cross-checks of calc1/calc2 outputs; writes verify_calc.json."""
    checks = []
    metrics = {}

    def add(cid, ok, detail, **vals):
        rec = {"id": cid, "pass": bool(ok), "detail": detail}
        if vals:
            rec["values"] = vals
        checks.append(rec)
        return bool(ok)

    p_d1 = out_dir / "design1_results.json"
    p_st = out_dir / "structure_components_2026.json"
    p_d2 = out_dir / "design2_results.json"
    p_xlsx = out_dir / "结构计算及剖面模数校核_2026.xlsx"
    ok_files = all(p.exists() and p.stat().st_size > 5000 for p in (p_d1, p_st, p_d2)) and p_xlsx.exists()
    add("files_present", ok_files, f"d1={p_d1.exists()} struct={p_st.exists()} d2={p_d2.exists()} xlsx={p_xlsx.exists()}")

    d1 = json.loads(p_d1.read_text(encoding="utf-8")) if p_d1.exists() else {}
    st = json.loads(p_st.read_text(encoding="utf-8")) if p_st.exists() else {}
    d2 = json.loads(p_d2.read_text(encoding="utf-8")) if p_d2.exists() else {}
    spec = json.loads(spec_path.read_text(encoding="utf-8")) if spec_path.exists() else {}

    static = ((d1.get("summary") or {}).get("states") or {}).get("static") or {}
    waves = (d1.get("summary") or {}).get("states") or {}
    metrics["M_s_max_kNm"] = (static.get("M_max") or {}).get("value")
    metrics["M_s_min_kNm"] = (static.get("M_min") or {}).get("value")
    metrics["N_s_max_kN"] = (static.get("N_max") or {}).get("value")
    metrics["N_s_min_kN"] = (static.get("N_min") or {}).get("value")
    for k in ("r_1.25_hog", "r_1.25_sag", "r_2.50_hog", "r_2.50_sag"):
        stt = waves.get(k) or {}
        metrics[f"{k}_Mw_amplitude_kNm"] = stt.get("Mw_amplitude_kNm")
    params = st.get("parameters") or d2.get("parameters") or {}
    for k in ("W0", "I0", "Mw_CCS", "Fw_CCS_mid", "Fw_CCS_env"):
        metrics[k] = params.get(k)
    sec = d2.get("section") or {}
    for k in ("A_total_cm2", "z_n_m", "I_total_cm2m2", "VD_m", "W_bottom_cm2m", "W_deck_VD_cm2m"):
        metrics[k] = sec.get(k)
    meta = st.get("meta") or {}
    comps = st.get("components") or []
    metrics["component_count"] = int(meta.get("component_count") or len(comps))
    metrics["pass_count"] = int(meta.get("pass_count") or sum(1 for c in comps if c.get("pass")))
    metrics["all_components_pass"] = bool(meta.get("all_components_pass")) and all(bool(c.get("pass")) for c in comps)
    metrics["overall_pass"] = bool((d2.get("closure") or {}).get("overall_pass"))

    add("metrics_finite", all(_finite(metrics[k]) for k in (
        "M_s_max_kNm", "M_s_min_kNm", "N_s_max_kN", "N_s_min_kN", "W0", "I0", "A_total_cm2",
        "z_n_m", "I_total_cm2m2", "VD_m", "W_bottom_cm2m", "W_deck_VD_cm2m")),
        "M_s/N_s/W0/I0/A/z_n/I/VD/W_bottom/W_deck 全部有限数值")
    add("components_pass", metrics["component_count"] >= 90 and metrics["pass_count"] == metrics["component_count"] and metrics["all_components_pass"],
        f"component_count={metrics['component_count']}, pass_count={metrics['pass_count']}, all_pass={metrics['all_components_pass']}")
    clo = d2.get("closure") or {}
    add("closure_overall_pass", bool(clo.get("overall_pass")), f"closure={ {k: clo.get(k) for k in ('W_bottom_ge_W0','W_deck_VD_ge_W0','I_ge_I0','static_stress_le_137','voyage_stress_le_157','shear_static_le_80','shear_voyage_le_91','buckling_all_pass','components_all_pass','overall_pass')} }")
    mw_ref = float((d1.get("comparison") or {}).get("CCS2026_2_2_4_5_Mw_ref_kNm") or 0.0)
    mw_ccs = float((st.get("parameters") or {}).get("Mw_CCS") or 0.0)
    add("CCS2026_Mw_ref", mw_ref > 0 and mw_ccs > 0 and abs(mw_ref - mw_ccs) < 5.0,
        f"CCS2026 Mw ref={mw_ref:.3f} kN*m vs structure Mw_CCS={mw_ccs:.3f} kN*m")
    wt = (spec.get("loading_departure_A") or {}).get("total_weight_t")
    wt_s = (st.get("parameters") or {}).get("delta_total_t")
    add("total_weight_sync", wt is not None and wt_s is not None and abs(float(wt) - float(wt_s)) < 1e-6,
        f"spec total_weight_t={wt}, structure delta_total_t={wt_s}")

    passed = all(c["pass"] for c in checks)
    out = {
        "schema": "ship-structure-studio.verify_calc.v1",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "out_dir": str(out_dir),
        "passed": passed,
        "metrics": metrics,
        "checks": checks,
    }
    (out_dir / "verify_calc.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    _log(f"verify_calc passed={passed} checks={sum(1 for c in checks if c['pass'])}/{len(checks)} -> {out_dir / 'verify_calc.json'}")
    return 0 if passed else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="ship-structure-studio unified 5-stage pipeline")
    ap.add_argument("--spec", default=str(EX / "ndh282_spec.json"))
    ap.add_argument("--offsets", default=str(EX / "ndh282_offsets_and_bonjean_ref.json"))
    ap.add_argument("--cad-source", default=str(EX / "cad_source_extract.json"))
    ap.add_argument("--cad-details", default=str(EX / "cad_template_details_exact.json"))
    ap.add_argument("--out-dir", default=str(Path.cwd() / "studio_out"))
    ap.add_argument("--stages", default="calc1,calc2,cad,doc,verify")
    ap.add_argument("--no-autocad", action="store_true")
    ap.add_argument("--accore", default="", help="accoreconsole.exe 路径（Plan 1 模式；也可设环境变量 ACCORE_CONSOLE）")
    ap.add_argument("--no-word", action="store_true")
    ap.add_argument("--no-handwritten", action="store_true", help="doc 阶段跳过生成手写抄写精简版（3 份 DOCX/PDF + 指南）")
    ap.add_argument("--no-plot", action="store_true", help="calc1 中跳过 matplotlib 工程图绘制")
    ap.add_argument("--cad-mode", choices=["code", "template_in_place", "template_topology_fixed", "template_surgical"], default="code",
                    help="cad 阶段模式：code=V3.2 Shapely 纯代码原型（默认）；template_in_place=Plan 1 v4 原地无损精改引擎；template_topology_fixed=v5-R2 真实拓扑重修引擎；template_surgical=v6 基于 v4 原地拓扑精修引擎（推荐）")
    ap.add_argument("--template-midship", default="", help="Plan 1/v5/v6 中横母图 DXF")
    ap.add_argument("--template-basic", default="", help="Plan 1/v5/v6 基本图母图 DXF")
    ap.add_argument("--plan1-config", default=str(EX / "plan1_ndh282_config.json"), help="Plan 1/v5/v6 数据配置 JSON")
    ap.add_argument("--crop-layout", default="auto", help="doc 阶段 M4 裁剪布局：auto | v6_v4_surgical | v5_topology_fixed | v4_template_in_place | v3_code")
    ap.add_argument("--workspace", default=None, help="verify 阶段传递给 verify_all.py 的工程根目录（默认当前目录）")
    ap.add_argument("--ship-name", default="", help="覆盖契约中的船名（导出至 SHIP_STUDIO_SHIP_NAME）")
    ap.add_argument("--class-name", default="", help="覆盖班级名称（导出至 SHIP_STUDIO_CLASS_NAME）")
    ap.add_argument("--author", default="", help="封面作者姓名（导出至 SHIP_STUDIO_AUTHOR）")
    ap.add_argument("--student-id", default="", help="封面学号（导出至 SHIP_STUDIO_STUDENT_ID）")
    ap.add_argument("--advisor", default="", help="封面指导教师（导出至 SHIP_STUDIO_ADVISOR）")
    ap.add_argument("--date", default="", help="封面编制日期（导出至 SHIP_STUDIO_DATE）")
    ap.add_argument("--load-case", default="", help="计算工况名称（如 满载出港工况 / 满载到港工况 / 空载到港工况）")
    args = ap.parse_args(argv)

    spec = str(Path(args.spec).resolve())
    offsets = str(Path(args.offsets).resolve())
    cad_source = str(Path(args.cad_source).resolve())
    cad_details = str(Path(args.cad_details).resolve())
    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    os.environ["SHIP_STUDIO_SPEC"] = spec
    for flag, env_key in (
        (args.ship_name, "SHIP_STUDIO_SHIP_NAME"),
        (args.class_name, "SHIP_STUDIO_CLASS_NAME"),
        (args.author, "SHIP_STUDIO_AUTHOR"),
        (args.student_id, "SHIP_STUDIO_STUDENT_ID"),
        (args.advisor, "SHIP_STUDIO_ADVISOR"),
        (args.date, "SHIP_STUDIO_DATE"),
        (args.load_case, "SHIP_STUDIO_LOAD_CASE"),
    ):
        if flag:
            os.environ[env_key] = flag
    stages = [s.strip() for s in args.stages.split(",") if s.strip()]
    t0 = time.time()
    _log(f"stages={stages} out_dir={out_dir}")

    for stage in stages:
        if stage == "calc1":
            _run([sys.executable, SC / "calc" / "calc_design1.py", "--spec", spec, "--offsets", offsets, "--out-dir", out_dir])
            if not args.no_plot:
                _run([sys.executable, SC / "calc" / "plot_design1.py", "--out-dir", out_dir])
        elif stage == "calc2":
            _run([sys.executable, SC / "calc" / "calc_structure_2026.py", "--spec", spec, "--out-dir", out_dir])
            _run([sys.executable, SC / "calc" / "calc_midship_modulus.py", "--spec", spec, "--out-dir", out_dir])
        elif stage in ("cad", "cad_plan1", "cad_code", "cad_v5", "cad_v6"):
            if stage == "cad_v6":
                mode = "template_surgical"
            elif stage == "cad_v5":
                mode = "template_topology_fixed"
            elif stage == "cad_plan1":
                mode = "template_in_place"
            elif stage == "cad_code":
                mode = "code"
            else:
                mode = args.cad_mode
            if mode == "template_surgical":
                tm = Path(args.template_midship).resolve() if args.template_midship else None
                tb = Path(args.template_basic).resolve() if args.template_basic else None
                if not (tm and tb and tm.exists() and tb.exists()):
                    raise SystemExit("--cad-mode template_surgical requires existing --template-midship and --template-basic DXF files")
                cmd = [sys.executable, SC / "cad_v6" / "run_v6.py",
                       "--template-midship", tm, "--template-basic", tb,
                       "--spec", spec,
                       "--config", str(Path(args.plan1_config).resolve()),
                       "--cad-source", cad_source, "--out-dir", out_dir]
                if args.accore:
                    cmd += ["--accore", str(Path(args.accore).resolve())]
                if args.no_autocad:
                    cmd.append("--no-autocad")
                _run(cmd)
            elif mode == "template_topology_fixed":
                tm = Path(args.template_midship).resolve() if args.template_midship else None
                tb = Path(args.template_basic).resolve() if args.template_basic else None
                if not (tm and tb and tm.exists() and tb.exists()):
                    raise SystemExit("--cad-mode template_topology_fixed requires existing --template-midship and --template-basic DXF files")
                cmd = [sys.executable, SC / "cad_v5" / "run_v5.py",
                       "--template-midship", tm, "--template-basic", tb,
                       "--spec", spec,
                       "--config", str(Path(args.plan1_config).resolve()),
                       "--cad-source", cad_source, "--out-dir", out_dir]
                if args.accore:
                    cmd += ["--accore", str(Path(args.accore).resolve())]
                if args.no_autocad:
                    cmd.append("--no-autocad")
                _run(cmd)
            elif mode == "template_in_place":
                tm = Path(args.template_midship).resolve() if args.template_midship else None
                tb = Path(args.template_basic).resolve() if args.template_basic else None
                if not (tm and tb and tm.exists() and tb.exists()):
                    raise SystemExit("--cad-mode template_in_place requires existing --template-midship and --template-basic DXF files")
                cmd = [sys.executable, SC / "cad_plan1" / "run_plan1.py",
                       "--template-midship", tm, "--template-basic", tb,
                       "--config", str(Path(args.plan1_config).resolve()),
                       "--cad-source", cad_source, "--out-dir", out_dir]
                if args.accore:
                    cmd += ["--accore", str(Path(args.accore).resolve())]
                if args.no_autocad:
                    cmd.append("--no-autocad")
                _run(cmd)
            else:
                common = ["--spec", spec, "--out-dir", out_dir, "--cad-source", cad_source, "--cad-details", cad_details]
                if args.no_autocad:
                    common.append("--no-autocad")
                _run([sys.executable, SC / "cad" / "cad_midship_struct.py"] + common)
                _run([sys.executable, SC / "cad" / "cad_basic_struct.py"] + common)
        elif stage == "doc":
            if args.crop_layout != "auto":
                os.environ["M4_CROP_LAYOUT"] = args.crop_layout
            elif args.cad_mode == "template_surgical":
                os.environ["M4_CROP_LAYOUT"] = "v6_v4_surgical"
            elif args.cad_mode == "template_topology_fixed":
                os.environ["M4_CROP_LAYOUT"] = "v5_topology_fixed"
            elif args.cad_mode == "template_in_place":
                os.environ["M4_CROP_LAYOUT"] = "v4_template_in_place"
            crop_script = SC / "doc" / "make_m4_crops.py"
            if crop_script.exists():
                _run([sys.executable, crop_script, "--out-dir", out_dir, "--layout", os.environ.get("M4_CROP_LAYOUT", "auto")])
            for fn in ("build_doc_design1.py", "build_doc_structure.py", "build_doc_modulus.py"):
                _run([sys.executable, SC / "doc" / fn, "--out-dir", out_dir])
            toc_cmd = [sys.executable, SC / "doc" / "export_pdf_toc.py", "--out-dir", out_dir]
            if args.no_word:
                toc_cmd.append("--no-word")
            _run(toc_cmd)
            hw_script = SC / "doc" / "build_handwritten_docs.py"
            if hw_script.exists() and not args.no_handwritten:
                hw_cmd = [sys.executable, hw_script, "--out-dir", out_dir]
                if args.no_word:
                    hw_cmd.append("--no-word")
                _run(hw_cmd)
        elif stage == "verify_calc":
            rc = verify_calc(out_dir, Path(spec))
            if rc != 0:
                return rc
        elif stage == "verify":
            ws = str(Path(args.workspace).resolve()) if args.workspace else str(PKG_ROOT)
            vcmd = [sys.executable, RV / "verify_all.py", "--workspace", ws, "--spec", spec, "--offsets", offsets,
                    "--out-dir", out_dir, "--cad-mode", args.cad_mode]
            if args.cad_mode == "template_in_place" and args.template_midship and args.template_basic:
                vcmd += ["--plan1-midship-template", str(Path(args.template_midship).resolve()),
                         "--plan1-basic-template", str(Path(args.template_basic).resolve()),
                         "--plan1-config", str(Path(args.plan1_config).resolve())]
            _run(vcmd)
        else:
            raise SystemExit(f"unknown stage: {stage}")
    _log(f"done in {time.time() - t0:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
