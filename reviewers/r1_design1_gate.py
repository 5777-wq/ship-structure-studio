#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R1 独立门禁：审核 M1《船舶结构设计 1》全部红线并输出 output/gates/r1_report.json。
退出码：0 = overall_pass true；1 = 存在失败项。
"""
from __future__ import annotations
import json
import math
import sys
from datetime import datetime
from pathlib import Path

import numpy as np

import argparse

_CLI_AP = argparse.ArgumentParser(add_help=False)
_CLI_AP.add_argument("--workspace", default=None)
_CLI_AP.add_argument("--spec", default=None)
_CLI_AP.add_argument("--offsets", default=None)
_CLI_AP.add_argument("--out-dir", default=None)
_CLI_AP.add_argument("--gate-out", default=None)
_CLI, _ = _CLI_AP.parse_known_args()

ROOT = Path(_CLI.workspace).resolve() if _CLI.workspace else Path.cwd()
_OUT_DIR = Path(_CLI.out_dir).resolve() if _CLI.out_dir else (ROOT / "output")
SPEC_PATH = Path(_CLI.spec).resolve() if _CLI.spec else (ROOT / "work" / "ndh282_spec.json")
REF_PATH = Path(_CLI.offsets).resolve() if _CLI.offsets else (ROOT / "work" / "ndh282_offsets_and_bonjean_ref.json")
DATA_PATH = _OUT_DIR / "design1_results.json"
FIGDIR = _OUT_DIR / "figs"
GATES_DIR = _OUT_DIR / "gates"
REPORT_PATH = Path(_CLI.gate_out).resolve() if _CLI.gate_out else (GATES_DIR / "r1_report.json")


def _rel(p):
    return (_OUT_DIR / p[len("output/"):]) if p.startswith("output/") else (ROOT / p)

FORBIDDEN_TERM = chr(0x90A6) + chr(0x7ED2)
CORRECT_TERM = "邦戎曲线"

spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
ref = json.loads(REF_PATH.read_text(encoding="utf-8"))
data = json.loads(DATA_PATH.read_text(encoding="utf-8"))

DIMS = spec["principal_dims"]
G = float(DIMS["g_m_s2"])
RHO = float(DIMS["water_density_t_m3"])
K_APP = float(DIMS["shell_appendage_factor_k"])
L = float(DIMS["L_rule_m"])
B = float(DIMS["B_m"])
D = float(DIMS["D_m"])
WT = float(spec["loading_departure_A"]["total_weight_t"])
XG = float(spec["loading_departure_A"]["Xg_mid_total_m"])
V_REQ = WT / (RHO * K_APP)
DL = L / 20.0
CCS_MW = 10888.0

checks = {}


def add_check(name, passed, detail, **extra):
    rec = {"pass": bool(passed), "detail": detail}
    rec.update(extra)
    checks[name] = rec
    return passed


def close(a, b, atol=1e-6, rtol=0.0):
    return abs(float(a) - float(b)) <= atol + rtol * abs(float(b))


def is_finite(x):
    try:
        return math.isfinite(float(x))
    except Exception:
        return False


def check_files():
    required = {
        "scripts/calc/calc_design1.py": 3000,
        "scripts/calc/plot_design1.py": 3000,
        "reviewers/r1_design1_gate.py": 3000,
        "output/design1_results.json": 10000,
        "output/figs/bonjean_20st.png": 20000,
        "output/figs/bonjean_20st.pdf": 20000,
        "output/figs/bonjean_20st.dxf": 10000,
        "output/figs/qnm_r125_hog_sag.png": 20000,
        "output/figs/qnm_r125_hog_sag.pdf": 20000,
        "output/figs/qnm_r250_compare.png": 20000,
        "output/figs/qnm_r250_compare.pdf": 20000,
    }
    info = {}
    ok = True
    for rel, min_bytes in required.items():
        p = _rel(rel)
        if not p.exists():
            info[rel] = {"exists": False, "pass": False, "min_bytes": min_bytes}
            ok = False
            continue
        size = p.stat().st_size
        passed = size > min_bytes
        rec = {"exists": True, "size_bytes": size, "min_bytes": min_bytes, "pass": passed}
        if p.suffix == ".png":
            rec["magic_ok"] = p.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
            passed = passed and rec["magic_ok"]
        elif p.suffix == ".pdf":
            rec["magic_ok"] = p.read_bytes()[:5] == b"%PDF-"
            passed = passed and rec["magic_ok"]
        rec["pass"] = passed
        ok = ok and passed
        info[rel] = rec
    # PNG dimensions
    for rel in ["output/figs/bonjean_20st.png", "output/figs/qnm_r125_hog_sag.png", "output/figs/qnm_r250_compare.png"]:
        try:
            from PIL import Image
            with Image.open(_rel(rel)) as im:
                info[rel]["width_px"], info[rel]["height_px"] = im.size
                dim_ok = im.size[0] >= 2500 and im.size[1] >= 1900
                info[rel]["dimension_pass"] = dim_ok
                info[rel]["pass"] = info[rel]["pass"] and dim_ok
                ok = ok and dim_ok
        except Exception as e:
            info[rel]["dimension_error"] = str(e)
            info[rel]["pass"] = False
            ok = False
    # DXF structure check
    try:
        import ezdxf
        doc = ezdxf.readfile(str(FIGDIR / "bonjean_20st.dxf"))
        msp = doc.modelspace()
        ents = list(msp)
        layer_names = {l.dxf.name for l in doc.layers}
        dxf_ok = len(ents) >= 300 and {"BONJEAN", "STATION", "WATERLINE", "DECK", "EQ_WL"}.issubset(layer_names)
        info["output/figs/bonjean_20st.dxf"]["entity_count"] = len(ents)
        info["output/figs/bonjean_20st.dxf"]["has_required_layers"] = dxf_ok
        info["output/figs/bonjean_20st.dxf"]["pass"] = bool(info["output/figs/bonjean_20st.dxf"]["pass"] and dxf_ok)
        ok = ok and dxf_ok
    except Exception as e:
        info["output/figs/bonjean_20st.dxf"]["dxf_error"] = str(e)
        info["output/figs/bonjean_20st.dxf"]["pass"] = False
        ok = False
    add_check("files_exist_and_size_magic", ok, "脚本/JSON/PNG/PDF/DXF 均存在、大小达标、PNG/PDF 签名正确且 DXF 可加载", files=info)
    return ok


def check_bonjean_validation():
    rep = data.get("bonjean_validation_0_to_10", {})
    stations_calc = rep.get("stations", {})
    max_rel = 0.0
    n = 0
    problems = []
    ref_b = ref["bonjean_pdf_0_to_10"]
    for st in range(11):
        for wl in [0.0, 0.5, 1.0, 2.0, 3.0, 4.51, 4.62, 5.13]:
            row = ref_b[str(st)].get(str(wl))
            if not row:
                continue
            key = f"{wl:g}"
            cr = stations_calc.get(str(st), {}).get(key)
            if cr is None or "calc_m2" not in cr:
                problems.append(f"station {st} wl {wl} missing")
                continue
            ref_a = float(row["area_m2"])
            calc_a = float(cr["calc_m2"])
            rel = 0.0 if ref_a == 0.0 else abs(calc_a - ref_a) / abs(ref_a) * 100.0
            max_rel = max(max_rel, rel)
            n += 1
            if rel >= 0.5:
                problems.append(f"station {st} wl {wl} rel={rel:.5f}%")
        for key in ["main_deck", "with_camber"]:
            row = ref_b[str(st)].get(key)
            if not row:
                continue
            cr = stations_calc.get(str(st), {}).get(key)
            if cr is None or "calc_m2" not in cr:
                problems.append(f"station {st} {key} missing")
                continue
            ref_a = float(row["area_m2"])
            calc_a = float(cr["calc_m2"])
            rel = 0.0 if ref_a == 0.0 else abs(calc_a - ref_a) / abs(ref_a) * 100.0
            max_rel = max(max_rel, rel)
            n += 1
            if rel >= 0.5:
                problems.append(f"station {st} {key} rel={rel:.5f}%")
    reported = float(rep.get("max_rel_err_pct", 999.0))
    passed = (max_rel < 0.5) and close(reported, max_rel, atol=1e-4) and not problems
    add_check("bonjean_pdf_validation_0_to_10", passed,
              "0–10站/各水线/主甲板/含梁拱邦戎面积逐点对照 PDF 真值，最大相对误差须 <0.5%",
              computed_max_rel_err_pct=max_rel, reported_max_rel_err_pct=reported,
              threshold_pct=0.5, n_points_checked=n, problems=problems[:10])
    return passed


def check_bonjean_20st():
    bj = data.get("bonjean_20st", {})
    stations = bj.get("stations", [])
    curve_z = np.array(bj.get("curve_z_m", []), dtype=float)
    curve_area = np.array(bj.get("curve_area_m2", []), dtype=float)
    levels = bj.get("waterline_levels_m", [])
    table = bj.get("area_table_m2_by_levels", {})
    problems = []
    if len(stations) != 21:
        problems.append(f"stations len={len(stations)}")
    for i, st in enumerate(stations):
        if st.get("i") != i or not close(st.get("x_mid_m", 999), -27.5 + i * DL, atol=1e-5):
            problems.append(f"station {i} i/x mismatch")
    if curve_area.shape != (21, len(curve_z)):
        problems.append(f"curve_area shape {curve_area.shape} vs (21,{len(curve_z)})")
    else:
        if np.any(np.diff(curve_z) <= 0):
            problems.append("curve_z not increasing")
        for i in range(21):
            a = curve_area[i]
            cap = float(stations[i]["area_with_camber_cap_m2"])
            if not np.all(np.isfinite(a)) or np.any(a < -1e-8):
                problems.append(f"station {i} negative/nonfinite area")
            if np.any(np.diff(a) < -1e-7):
                problems.append(f"station {i} area not monotone nondecreasing in z")
            if float(np.max(a)) > cap + 1e-3 or abs(float(a[-1]) - cap) > 2e-3:
                problems.append(f"station {i} cap mismatch max={float(np.max(a)):.5f} last={float(a[-1]):.5f} cap={cap:.5f}")
    for wl in [0.5, 1.0, 2.0, 3.0, 4.51, 4.62, 5.13]:
        if len(table.get(f"{wl:g}", [])) != 21:
            problems.append(f"table level {wl} len !=21")
    tail = bj.get("tail_overhang", {})
    if not close(tail.get("length_m", 0), 2.8, atol=1e-9) or not close(tail.get("x_mid_start_m", 0), -30.3, atol=1e-9):
        problems.append("tail overhang geometry mismatch")
    vtail = float(tail.get("at_T451_volume_m3", 0.0))
    if not (20.0 <= vtail <= 30.0):
        problems.append(f"tail volume at T=4.51 out of expected ~24.3 range: {vtail}")
    passed = not problems
    add_check("bonjean_20st_structure_cap_transom", passed,
              "20站邦戎表完整(21站,i=0..20,ΔL=2.75m)、面积垂向单调且封顶=with_camber、尾悬体段[-30.3,-27.5]显式记录",
              n_stations=len(stations), n_curve_z=int(len(curve_z)), tail_volume_at_T451_m3=vtail,
              tail_volume_expected_approx_m3=24.3, problems=problems[:15])
    return passed


def check_weights():
    wd = data.get("weight_distribution", {})
    comps = wd.get("components", [])
    recomputed = []
    problems = []
    for c in comps:
        a, b = float(c["x_start_m"]), float(c["x_end_m"])
        ln = b - a
        model = c.get("model")
        if model == "uniform":
            dens = float(c["density_t_m"])
            mass = dens * ln
            xc = 0.5 * (a + b)
        elif model == "linear":
            ra = float(c["density_aft_t_m"])
            rb = float(c["density_fwd_t_m"])
            mass = 0.5 * (ra + rb) * ln
            tbar = (ra * 0.5 + (rb - ra) / 3.0) / (0.5 * (ra + rb))
            xc = a + ln * tbar
        else:
            problems.append(f"unknown model {model} for {c.get('key')}")
            continue
        if not close(mass, c["mass_t"], atol=1e-4, rtol=1e-5):
            problems.append(f"{c.get('key')} mass {mass} vs {c.get('mass_t')}")
        if not close(xc, c["centroid_m"], atol=1e-4):
            problems.append(f"{c.get('key')} centroid {xc} vs {c.get('centroid_m')}")
        recomputed.append((c.get("key"), mass, xc))
    mass_sum = sum(m for _, m, _ in recomputed)
    mom_sum = sum(m * xc for _, m, xc in recomputed)
    xg_calc = mom_sum / mass_sum if mass_sum else float("nan")
    total_err_pct = abs(mass_sum - WT) / WT * 100.0
    xg_err_m = abs(xg_calc - XG)
    rep_total = float(wd.get("total_weight_integrated_t", float("nan")))
    rep_xg = float(wd.get("Xg_integrated_m", float("nan")))
    rep_err_pct = float(wd.get("weight_total_err_pct", 999.0))
    rep_xg_err = float(wd.get("weight_xg_err_m", 999.0))
    passed = (total_err_pct < 0.05 and xg_err_m < 0.005 and not problems
              and close(rep_total, mass_sum, atol=1e-4)
              and close(rep_xg, xg_calc, atol=1e-5)
              and close(rep_err_pct, total_err_pct, atol=1e-4)
              and close(rep_xg_err, xg_err_m, atol=1e-5))
    add_check("weight_total_and_xg_closure", passed,
              "由重量分量解析复算总重与总重心：总重误差<0.05%、Xg误差<0.005m，且与JSON上报一致",
              computed_total_weight_t=mass_sum, target_total_weight_t=WT,
              computed_xg_mid_m=xg_calc, target_xg_mid_m=XG,
              weight_total_err_pct=total_err_pct, threshold_total_err_pct=0.05,
              weight_xg_err_m=xg_err_m, threshold_xg_err_m=0.005,
              reported_total_weight_t=rep_total, reported_xg_mid_m=rep_xg,
              reported_weight_total_err_pct=rep_err_pct, reported_weight_xg_err_m=rep_xg_err,
              component_count=len(comps), problems=problems[:10])
    # source item totals consistency (7 items)
    items = {it["name"]: float(it["weight_t"]) for it in wd.get("items_source", [])}
    grouped = {}
    for c in comps:
        k = c.get("key", "")
        if k.startswith("empty_"):
            grouped["空船"] = grouped.get("空船", 0.0) + c["mass_t"]
        elif k.startswith("cargo_"):
            grouped["货物"] = grouped.get("货物", 0.0) + c["mass_t"]
        elif k == "fuel_oil":
            grouped["燃油"] = grouped.get("燃油", 0.0) + c["mass_t"]
        elif k == "fresh_water":
            grouped["淡水"] = grouped.get("淡水", 0.0) + c["mass_t"]
        elif k == "crew_luggage":
            grouped["船员及行李"] = grouped.get("船员及行李", 0.0) + c["mass_t"]
        elif k == "stores":
            grouped["备品"] = grouped.get("备品", 0.0) + c["mass_t"]
    item_ok = True
    item_detail = {}
    for nm in ["空船", "船员及行李", "备品", "淡水", "燃油"]:
        ok_i = close(grouped.get(nm, 0.0), items.get(nm, -1), atol=1e-4)
        item_detail[nm] = {"computed": grouped.get(nm, 0.0), "source": items.get(nm), "pass": ok_i}
        item_ok = item_ok and ok_i
    # cargo = cargo + 10% moisture
    cargo_src = items.get("货物", 0.0) + items.get("货物10%水份", 0.0)
    ok_c = close(grouped.get("货物", 0.0), cargo_src, atol=1e-3)
    item_detail["货物+10%水份"] = {"computed": grouped.get("货物", 0.0), "source": cargo_src, "pass": ok_c}
    item_ok = item_ok and ok_c
    add_check("weight_items_source_consistency", item_ok,
              "7项满载出港重量逐项映射到分量，空船/货物(含10%水份)/燃油/淡水/船员/备品质量一致",
              items=item_detail)
    return passed and item_ok


def closure_metrics(load):
    ends = load.get("ends", {})
    Np = float(ends.get("N_peak_abs_kN", 0.0))
    Mp = float(ends.get("M_peak_abs_kNm", 0.0))
    Nd = abs(float(ends.get("N_at_fwd_end_kN", 0.0)))
    Md = abs(float(ends.get("M_at_fwd_end_kNm", 0.0)))
    shear = Nd / Np * 100.0 if Np > 0 else float("inf")
    moment = Md / Mp * 100.0 if Mp > 0 else float("inf")
    return shear, moment


def check_common_state(key, eq, load, bonjean_st, Tf_key=None, Ta_key=None):
    """Equilibrium + load + closure common checks; returns (metrics, problems, passes)."""
    probs = []
    # equilibrium values can live in eq dict
    vtot = float(eq.get("V_total_molded_m3", float("nan")))
    disp_t = float(eq.get("disp_mass_with_k_t", float("nan")))
    xb = float(eq.get("Xb_mid_m", float("nan")))
    if not all(is_finite(x) for x in (vtot, disp_t, xb)):
        probs.append("non-finite equilibrium primary values")
    disp_from_v = RHO * K_APP * vtot
    if not close(disp_t, disp_from_v, atol=1e-3, rtol=1e-6):
        probs.append(f"disp_mass {disp_t} != k*rho*V {disp_from_v}")
    vmain = float(eq.get("V_main_0_20_m3", float("nan")))
    vtail = float(eq.get("V_tail_overhang_m3", float("nan")))
    if not close(vmain + vtail, vtot, atol=1e-4):
        probs.append("V_main+V_tail != V_total")
    disp_err_calc = abs(disp_t - WT) / WT * 100.0
    xb_err_calc = abs(xb - XG) / L * 100.0
    disp_err_rep = float(eq.get("disp_err_pct", 999.0))
    xb_err_rep = float(eq.get("xb_err_pct_L", 999.0))
    if not close(disp_err_calc, disp_err_rep, atol=2e-5):
        probs.append(f"disp_err_pct mismatch calc={disp_err_calc} rep={disp_err_rep}")
    if not close(xb_err_calc, xb_err_rep, atol=2e-5):
        probs.append(f"xb_err_pct_L mismatch calc={xb_err_calc} rep={xb_err_rep}")
    disp_pass = disp_err_calc <= 0.5
    xb_pass = xb_err_calc <= 0.1
    if not disp_pass:
        probs.append(f"disp_err_pct {disp_err_calc:.5f} > 0.5")
    if not xb_pass:
        probs.append(f"xb_err_pct_L {xb_err_calc:.5f} > 0.1")
    # closure
    shear_calc, moment_calc = closure_metrics(load)
    shear_rep = float(load.get("ends", {}).get("shear_closure_pct", 999.0))
    moment_rep = float(load.get("ends", {}).get("moment_closure_pct", 999.0))
    if not close(shear_calc, shear_rep, atol=2e-5):
        probs.append(f"shear closure mismatch calc={shear_calc} rep={shear_rep}")
    if not close(moment_calc, moment_rep, atol=2e-5):
        probs.append(f"moment closure mismatch calc={moment_calc} rep={moment_rep}")
    shear_pass = shear_calc < 1.0
    moment_pass = moment_calc < 1.0
    if not shear_pass:
        probs.append(f"shear closure {shear_calc:.4f}% >= 1%")
    if not moment_pass:
        probs.append(f"moment closure {moment_calc:.4f}% >= 1%")
    # station table integrity + cap
    rows = load.get("stations", [])
    if len(rows) != 21:
        probs.append(f"load stations len={len(rows)}")
    cap_ok = True
    for i, r in enumerate(rows[:21]):
        cap = float(bonjean_st[i]["area_with_camber_cap_m2"])
        a = float(r.get("immersed_area_m2", float("nan")))
        if not (a <= cap + 5e-3):
            cap_ok = False
            probs.append(f"station {i} immersed area {a} > cap {cap}")
        if not close(r.get("q_kN_per_m", 0), r.get("W_kN_per_m", 0) - r.get("b_kN_per_m", 0), atol=0.05):
            probs.append(f"station {i} q != W-b")
        if not close(r.get("b_kN_per_m", 0), G * RHO * K_APP * a, atol=0.05):
            probs.append(f"station {i} b != g*rho*k*A")
    # curves consistency
    cur = load.get("curves", {})
    x = np.array(cur.get("x_mid_m", []), dtype=float)
    if len(x) < 100:
        probs.append("load curves too short")
        Ncur = Mcur = np.array([])
    else:
        Ncur = np.array(cur.get("N_kN", []), dtype=float)
        Mcur = np.array(cur.get("M_kNm", []), dtype=float)
        ends = load.get("ends", {})
        if float(np.max(np.abs(Ncur))) > float(ends.get("N_peak_abs_kN", 0.0)) * 1.02 + 1.0:
            probs.append("curve max|N| exceeds N_peak_abs_kN")
        if float(np.max(np.abs(Mcur))) > float(ends.get("M_peak_abs_kNm", 0.0)) * 1.02 + 10.0:
            probs.append("curve max|M| exceeds M_peak_abs_kNm")
        # extrema fields must be present and consistent with peak abs
        for nm, pk in [("N_kN", "N_peak_abs_kN"), ("M_kNm", "M_peak_abs_kNm")]:
            ex = load.get("extremes", {}).get(nm, {})
            if "max_abs" not in ex:
                probs.append(f"extremes {nm} missing")
            else:
                if float(ex["max_abs"]["value"]) > float(ends.get(pk, 0.0)) + 1e-3:
                    probs.append(f"extreme {nm} exceeds peak")
    metrics = {
        "V_main_m3": vmain, "V_tail_m3": vtail, "V_total_m3": vtot,
        "disp_mass_with_k_t": disp_t,
        "disp_err_pct": disp_err_calc, "xb_err_pct_L": xb_err_calc,
        "Xb_mid_m": xb,
        "shear_closure_pct": shear_calc, "moment_closure_pct": moment_calc,
        "N_peak_abs_kN": float(load.get("ends", {}).get("N_peak_abs_kN", 0.0)),
        "M_peak_abs_kNm": float(load.get("ends", {}).get("M_peak_abs_kNm", 0.0)),
        "cap_ok": cap_ok,
    }
    passed = disp_pass and xb_pass and shear_pass and moment_pass and not probs
    return passed, metrics, probs


def check_static():
    se = data.get("static_equilibrium", {})
    eq = se.get("equilibrium", {})
    load = se.get("load", {})
    iters = se.get("iterations", [])
    probs = []
    if len(iters) < 2:
        probs.append("static iterations < 2")
    if iters:
        first = iters[0]
        if not (close(first.get("Tf_m", 0), 4.369, atol=1e-6) and close(first.get("Ta_m", 0), 4.630, atol=1e-6)):
            probs.append("static initial waterline != 4.369/4.630")
        if not (close(iters[-1].get("Tf_m", 0), eq.get("Tf_m", -1), atol=1e-5)
                and close(iters[-1].get("Ta_m", 0), eq.get("Ta_m", -1), atol=1e-5)):
            probs.append("last static iteration != equilibrium Tf/Ta")
    # PDF initial check presence
    pic = se.get("pdf_initial_check", {})
    if not pic:
        probs.append("pdf_initial_check missing")
    passed_common, metrics, p2 = check_common_state("static", eq, load, data["bonjean_20st"]["stations"])
    probs.extend(p2)
    passed = passed_common and not probs
    rec = {
        "pass": passed,
        "Tf_m": eq.get("Tf_m"), "Ta_m": eq.get("Ta_m"),
        "mean_draft_m": eq.get("mean_draft_m"), "trim_m": eq.get("trim_m"),
        "iterations_count": len(iters), "guide_polish_used": se.get("method", {}).get("newton_polish_used"),
        "pdf_initial_check": {"Tf_m": pic.get("Tf_m"), "Ta_m": pic.get("Ta_m"),
                              "disp_err_pct": pic.get("disp_err_pct"), "xb_err_pct_L": pic.get("xb_err_pct_L")},
        "metrics": metrics, "problems": probs[:20],
        "thresholds": {"disp_err_pct_max": 0.5, "xb_err_pct_L_max": 0.1,
                       "shear_closure_pct_max": 1.0, "moment_closure_pct_max": 1.0},
        "detail": "静水平衡浮态、排水量/浮心误差、首端剪力/弯矩闭合、21站面积与封顶校核",
    }
    add_check("state_static", passed, "静水平衡：disp_err<=0.5%、xb_err<=0.1%L、闭合<1%、封顶/站表一致", state=rec)
    return passed, metrics


def verify_linear_solve(sums, eps, xi, b, tol_solve=2e-3, tol_res=0.1):
    S2, S3, S5, S6, S7 = [float(sums[k]) for k in ("sum2", "sum3", "sum5", "sum6", "sum7")]
    A = np.array([[S5 / eps, S6 / (20.0 * eps)], [S6 / eps, S7 / (20.0 * eps)]], dtype=float)
    rhs = np.array([V_REQ / DL - S2, V_REQ * (XG + 27.5) / (DL * DL) - S3], dtype=float)
    sol = np.linalg.solve(A, rhs)
    res = A @ np.array([xi, b], dtype=float) - rhs
    ok = abs(sol[0] - xi) <= tol_solve and abs(sol[1] - b) <= tol_solve and float(np.max(np.abs(res))) <= tol_res
    return ok, [float(sol[0]), float(sol[1])], [float(res[0]), float(res[1])]


def sums_from_rows(rows, i_key="i"):
    FA = np.array([float(r["FA_m2"]) for r in rows], dtype=float)
    FB = np.array([float(r["FB_m2"]) for r in rows], dtype=float)
    dF = FB - FA
    i = np.array([float(r[i_key]) for r in rows], dtype=float)
    w = np.ones(len(rows))
    w[0] = w[-1] = 0.5
    return {"sum2": float(np.sum(w * FA)), "sum3": float(np.sum(w * i * FA)),
            "sum5": float(np.sum(w * dF)), "sum6": float(np.sum(w * i * dF)),
            "sum7": float(np.sum(w * i * i * dF))}


def check_muckle_iterations(st, eq, static_eq, kind, r):
    iters = st.get("muckle_iterations", [])
    probs = []
    if len(iters) < 2:
        probs.append("muckle iterations < 2")
    if len(iters) != int(st.get("iterations_count", -1)):
        probs.append("iterations_count mismatch")
    EPS = -0.5 if kind == "hog" else 0.5
    if not close(st.get("epsilon_m", 0), EPS, atol=1e-12):
        probs.append("epsilon sign/value wrong")
    if not close(st.get("lambda_m", 0), 55.0, atol=1e-9):
        probs.append("lambda != 55")
    if not close(st.get("r_m", 0), r, atol=1e-9):
        probs.append("r mismatch")
    if iters:
        if not (close(iters[0]["Tf_before_m"], static_eq["Tf_m"], atol=1e-6)
                and close(iters[0]["Ta_before_m"], static_eq["Ta_m"], atol=1e-6)):
            probs.append("first Muckle trial axis != static equilibrium waterline")
    max_main_sum_diff = 0.0
    max_tail_sum_diff = 0.0
    max_row_diff = 0.0
    max_solve_diff = 0.0
    max_res_20 = 0.0
    max_res_ref = 0.0
    for k, it in enumerate(iters):
        tab = it.get("table_3_5_20st", {})
        rows = tab.get("rows", [])
        tail_rows = tab.get("tail_rows", [])
        if len(rows) != 21:
            probs.append(f"iter {k}: rows len={len(rows)}")
            continue
        if [int(r["i"]) for r in rows] != list(range(21)):
            probs.append(f"iter {k}: row i not 0..20")
        # row arithmetic
        for row in rows:
            i = float(row["i"])
            diffs = [abs(float(row["i_FA"]) - i * float(row["FA_m2"])),
                     abs(float(row["i_dF"]) - i * float(row["dF_m2"])),
                     abs(float(row["i2_dF"]) - i * i * float(row["dF_m2"])),
                     abs(float(row["dF_m2"]) - (float(row["FB_m2"]) - float(row["FA_m2"])))]
            max_row_diff = max(max_row_diff, max(diffs))
            if max(diffs) > 2e-2:
                probs.append(f"iter {k}: row {i} arithmetic diff {max(diffs):.4g}")
                break
        calc_main = sums_from_rows(rows)
        sm = tab.get("sums_main", {})
        for key in calc_main:
            d = abs(calc_main[key] - float(sm.get(key, float("nan"))))
            max_main_sum_diff = max(max_main_sum_diff, d)
            if d > max(0.05, 2e-4 * abs(calc_main[key])):
                probs.append(f"iter {k}: sums_main {key} diff {d:.4g}")
        # tail rows: weight, station_index_i, FA,FB,dF
        tFA = np.array([float(tr["FA_m2"]) for tr in tail_rows], dtype=float)
        tFB = np.array([float(tr["FB_m2"]) for tr in tail_rows], dtype=float)
        tdF = tFB - tFA
        tN = np.array([float(tr["station_index_i"]) for tr in tail_rows], dtype=float)
        tW = np.array([float(tr["weight"]) for tr in tail_rows], dtype=float)
        if len(tail_rows) == 0:
            probs.append(f"iter {k}: tail_rows empty")
        else:
            if not close(float(np.sum(tW)), 2.8 / DL, atol=2e-4):
                probs.append(f"iter {k}: tail weight sum {np.sum(tW)} != 2.8/2.75")
            stails = tab.get("sums_tail", {})
            tail_calc = {"sum2": float(np.sum(tW * tFA)), "sum3": float(np.sum(tW * tN * tFA)),
                         "sum5": float(np.sum(tW * tdF)), "sum6": float(np.sum(tW * tN * tdF)),
                         "sum7": float(np.sum(tW * tN * tN * tdF))}
            for key in tail_calc:
                d = abs(tail_calc[key] - float(stails.get(key, float("nan"))))
                max_tail_sum_diff = max(max_tail_sum_diff, d)
                if d > max(0.02, 1e-3 * abs(tail_calc[key])):
                    probs.append(f"iter {k}: sums_tail {key} diff {d:.4g}")
            # total = main + tail
            stot = tab.get("sums_total", {})
            for key in ["sum2", "sum3", "sum5", "sum6", "sum7"]:
                if not close(stot.get(key, 0), sm.get(key, 0) + stails.get(key, 0), atol=0.02):
                    probs.append(f"iter {k}: sums_total {key} != main+tail")
            # linear solve checks
            ok20, sol20, res20 = verify_linear_solve(stot, EPS, float(tab.get("xi0_m", 0)), float(tab.get("b_m", 0)))
            max_res_20 = max(max_res_20, float(np.max(np.abs(res20))))
            d20 = max(abs(sol20[0] - float(tab.get("xi0_m", 0))), abs(sol20[1] - float(tab.get("b_m", 0))))
            max_solve_diff = max(max_solve_diff, d20)
            if not ok20:
                probs.append(f"iter {k}: 20st linear solve check failed solDiff={d20:.4g} res={res20}")
            qr = it.get("quadrature_refined", {})
            okr, solr, resr = verify_linear_solve(qr.get("sums", {}), EPS, float(qr.get("xi0_m", 0)), float(qr.get("b_m", 0)))
            max_res_ref = max(max_res_ref, float(np.max(np.abs(resr))))
            dr = max(abs(solr[0] - float(qr.get("xi0_m", 0))), abs(solr[1] - float(qr.get("b_m", 0))))
            max_solve_diff = max(max_solve_diff, dr)
            if not okr:
                probs.append(f"iter {k}: refined linear solve check failed solDiff={dr:.4g} res={resr}")
            # damping/axis consistency
            lam = float(qr.get("damping_lambda", -1))
            if not (0 < lam <= 1.0):
                probs.append(f"iter {k}: invalid damping lambda {lam}")
            xi = float(qr.get("xi0_m", 0))
            bb = float(qr.get("b_m", 0))
            Tf_b = float(it["Tf_before_m"]); Ta_b = float(it["Ta_before_m"])
            if not close(it["df_m"], Tf_b + xi + bb, atol=3e-6):
                probs.append(f"iter {k}: df_m mismatch raw")
            if not close(it["da_m"], Ta_b + xi, atol=3e-6):
                probs.append(f"iter {k}: da_m mismatch raw")
            if not close(qr.get("df_applied_m", 0), Tf_b + lam * (xi + bb), atol=3e-6):
                probs.append(f"iter {k}: df_applied != damped update")
            if not close(qr.get("da_applied_m", 0), Ta_b + lam * xi, atol=3e-6):
                probs.append(f"iter {k}: da_applied != damped update")
            if not close(it.get("df_applied_m", 0), Tf_b + lam * (xi + bb), atol=3e-6):
                probs.append(f"iter {k}: top df_applied mismatch")
            for kk in ("disp_err_pct", "xb_err_pct_L"):
                if not is_finite(it.get(kk, float("nan"))):
                    probs.append(f"iter {k}: missing {kk}")
        # chain to next
        if k < len(iters) - 1:
            nxt = iters[k + 1]
            if not (close(nxt["Tf_before_m"], it["df_applied_m"], atol=1e-6)
                    and close(nxt["Ta_before_m"], it["da_applied_m"], atol=1e-6)):
                probs.append(f"iter {k}: next Tf/Ta_before != applied axis")
    # final chain to polish
    if iters:
        last = iters[-1]
        pol = st.get("post_muckle_polish", {})
        if not pol.get("used", False):
            probs.append("post_muckle_polish not used")
        if not (close(pol.get("Tf_before_m", 0), last["df_applied_m"], atol=1e-6)
                and close(pol.get("Ta_before_m", 0), last["da_applied_m"], atol=1e-6)):
            probs.append("polish before != last applied axis")
        if not (close(pol.get("Tf_after_m", eq.get("Tf_axis_m", 0)), eq.get("Tf_axis_m", -1), atol=1e-5)
                and close(pol.get("Ta_after_m", 0), eq.get("Ta_axis_m", -1), atol=1e-5)):
            probs.append("polish after != final equilibrium axis")
    passed = not probs
    detail = {
        "iterations": len(iters), "epsilon_m": EPS,
        "max_row_arithmetic_diff": max_row_diff,
        "max_main_sums_diff": max_main_sum_diff,
        "max_tail_sums_diff": max_tail_sum_diff,
        "max_linear_solve_diff": max_solve_diff,
        "max_linear_residual_20st": max_res_20,
        "max_linear_residual_refined": max_res_ref,
        "problems": probs[:20],
    }
    return passed, detail


def check_wave_state(key, kind, r, static_eq):
    hk = "hog" if kind == "hog" else "sag"
    rk = f"r_{r:.2f}".replace("0.25", "1.25").replace("0.50", "2.50")
    # explicit mapping because dict keys are r_1.25 / r_2.50
    rk = "r_1.25" if abs(r - 1.25) < 1e-9 else "r_2.50"
    st = data["wave_states"][rk][hk]
    eq = st["equilibrium"]
    load = st["load"]
    problems = []
    bonjean_st = data["bonjean_20st"]["stations"]
    passed_common, metrics, p2 = check_common_state(key, eq, load, bonjean_st)
    problems.extend(p2)
    # wave equilibrium keys
    if not (close(st.get("r_m", 0), r, atol=1e-9) and st.get("kind") == kind):
        problems.append("wave state key/kind/r mismatch")
    # deck / wave surface geometry and capping
    xs = np.array([-27.5 + i * DL for i in range(21)])
    Tf_a, Ta_a = float(eq.get("Tf_axis_m", 0.0)), float(eq.get("Ta_axis_m", 0.0))
    zaxis = Ta_a + (Tf_a - Ta_a) * (xs - (-27.5)) / 55.0
    term = (math.pi * r * r / L) * (1.0 - np.cos(4.0 * math.pi * xs / L))
    yw = (r if kind == "hog" else -r) * np.cos(2.0 * math.pi * xs / L) + term
    zsurf_calc = zaxis + yw
    zsurf_rep = np.array(eq.get("z_surface_20_m", []), dtype=float)
    zdeck = np.array([float(b["main_deck_z_m"]) for b in bonjean_st], dtype=float)
    zcap = np.array([float(b["deck_camber_top_z_m"]) for b in bonjean_st], dtype=float)
    if len(zsurf_rep) != 21 or float(np.max(np.abs(zsurf_calc - zsurf_rep))) > 2e-3:
        problems.append("z_surface_20 mismatch with wave formula")
    edge_calc = [i for i in range(21) if zsurf_calc[i] > zdeck[i] + 1e-9]
    cap_calc = [i for i in range(21) if zsurf_calc[i] >= zcap[i] - 1e-9]
    if list(eq.get("deck_edge_submerged_stations", [])) != edge_calc:
        problems.append("deck_edge_submerged_stations mismatch")
    if list(eq.get("camber_cap_stations", [])) != cap_calc:
        problems.append("camber_cap_stations mismatch")
    areas = np.array(eq.get("station_areas_equilibrium_m2", []), dtype=float)
    caps = np.array([float(b["area_with_camber_cap_m2"]) for b in bonjean_st], dtype=float)
    if len(areas) != 21:
        problems.append("equilibrium station areas len !=21")
    else:
        if np.any(areas > caps + 2e-3):
            problems.append("equilibrium station area exceeds with_camber cap")
        for i in cap_calc:
            if abs(areas[i] - caps[i]) > 0.02:
                problems.append(f"capped station {i} area {areas[i]:.4f} != cap {caps[i]:.4f}")
    # Muckle iterations
    m_ok, m_detail = check_muckle_iterations(st, eq, static_eq, kind, r)
    if not m_ok:
        problems.extend(m_detail["problems"])
    # Mw consistency
    sc = data["static_equilibrium"]["load"]["curves"]
    wc = load["curves"]
    Ms = np.array(sc["M_kNm"], dtype=float)
    Mwv = np.array(wc["M_kNm"], dtype=float)
    xcurve = np.array(wc["x_mid_m"], dtype=float)
    if len(Ms) == len(Mwv) and len(xcurve) == len(Ms):
        diff = Mwv - Ms
        mw_curve = np.array(wc.get("Mw_kNm", []), dtype=float)
        mw_err = float(np.max(np.abs(mw_curve - diff))) if len(mw_curve) == len(diff) else 999.0
        amp_curve = float(np.max(np.abs(diff)))
        mw = load.get("Mw", {})
        amp_rep = float(mw.get("amplitude_kNm", 0.0))
        amp_ok = abs(amp_rep - amp_curve) <= max(0.01 * amp_rep, 50.0)
        mid_diff = float(np.interp(0.0, xcurve, diff))
        mid_ok = abs(float(mw.get("at_midship_kNm", 0.0)) - mid_diff) <= max(0.01 * abs(amp_rep), 50.0)
        if mw_err > 0.2:
            problems.append(f"Mw curve diff err {mw_err:.3f}")
        if not amp_ok:
            problems.append(f"Mw amplitude rep {amp_rep} vs curve {amp_curve}")
        if not mid_ok:
            problems.append(f"Mw at midship rep {mw.get('at_midship_kNm')} vs curve {mid_diff}")
        if kind == "hog" and not (mid_diff > 0):
            problems.append("hog Mw at midship not positive")
        if kind == "sag" and not (mid_diff < 0):
            problems.append("sag Mw at midship not negative")
        ratio_calc = amp_rep / CCS_MW
        ratio_rep = float(mw.get("ratio_to_CCS2026", data.get("comparison", {}).get("states", {}).get(key, {}).get("Mw_ratio_to_CCS2026", 0.0)))
        if not close(ratio_calc, ratio_rep, atol=1e-3):
            problems.append("Mw ratio mismatch")
        metrics.update({
            "Mw_amplitude_kNm": amp_rep, "Mw_at_midship_kNm": float(mw.get("at_midship_kNm", 0.0)),
            "Mw_ratio_to_CCS2026": ratio_calc, "Mw_curve_max_diff_kNm": mw_err,
            "deck_edge_submerged_stations": edge_calc, "camber_cap_stations": cap_calc,
        })
    else:
        problems.append("static/wave curve arrays length mismatch")
    # iteration log metrics
    iters = st.get("muckle_iterations", [])
    if iters:
        last = iters[-1]
        last_disp = float(last.get("disp_err_pct", 999.0))
        last_xb = float(last.get("xb_err_pct_L", 999.0))
        if last_disp > 0.5 or last_xb > 0.1:
            problems.append(f"last Muckle iteration errors {last_disp:.4f}%/{last_xb:.4f}%L not within threshold")
        metrics["muckle_iterations"] = len(iters)
        metrics["last_iter_disp_err_pct"] = last_disp
        metrics["last_iter_xb_err_pct_L"] = last_xb
        metrics["polish"] = st.get("post_muckle_polish", {})
    passed = passed_common and m_ok and not problems
    rec = {
        "reported_eq": {
            "Tf_axis_m": eq.get("Tf_axis_m_m", eq.get("Tf_axis_m")),
            "Ta_axis_m": eq.get("Ta_axis_m"),
            "mean_axis_draft_m": eq.get("mean_axis_draft_m"),
            "axis_trim_m": eq.get("axis_trim_m"),
            "disp_err_pct": eq.get("disp_err_pct"),
            "xb_err_pct_L": eq.get("xb_err_pct_L"),
            "Xb_mid_m": eq.get("Xb_mid_m"),
            "Xg_mid_m": XG,
            "deck_edge_submerged_stations": eq.get("deck_edge_submerged_stations"),
            "camber_cap_stations": eq.get("camber_cap_stations"),
        },
        "metrics": metrics,
        "muckle_check": m_detail,
        "problems": problems[:25],
        "thresholds": {"disp_err_pct_max": 0.5, "xb_err_pct_L_max": 0.1,
                       "shear_closure_pct_max": 1.0, "moment_closure_pct_max": 1.0},
    }
    add_check(f"state_{key}", passed,
              f"{'中拱' if kind=='hog' else '中垂'} r={r}m：平衡误差、闭合、封顶截断、麦卡尔20站表与细分求解、Mw一致性",
              state=rec)
    return passed, metrics


def check_ccs_level(metrics_all):
    problems = []
    ratios = {}
    for k, m in metrics_all.items():
        if "Mw_ratio_to_CCS2026" not in m:
            continue
        ratio = float(m["Mw_ratio_to_CCS2026"])
        r = float(m.get("r_m", 0.0)) if "r_m" in m else (1.25 if "1.25" in k else 2.5)
        lo, hi = (0.8, 2.0) if abs(r - 1.25) < 1e-9 else (1.0, 3.2)
        ok = lo <= ratio <= hi
        ratios[k] = {"ratio_to_CCS2026": ratio, "expected_range": [lo, hi], "pass": ok,
                     "Mw_amplitude_kNm": m.get("Mw_amplitude_kNm")}
        if not ok:
            problems.append(f"{k} ratio {ratio:.3f} outside [{lo},{hi}]")
    # ensure r2.5 > r1.25 amplitude
    for kind in ("hog", "sag"):
        a125 = ratios.get(f"r_1.25_{kind}", {}).get("Mw_amplitude_kNm", 0.0)
        a250 = ratios.get(f"r_2.50_{kind}", {}).get("Mw_amplitude_kNm", 0.0)
        if not (a250 > a125 > 0):
            problems.append(f"{kind} amplitude not increasing r1.25->r2.50")
    passed = not problems and len(ratios) == 4
    add_check("CCS2026_Mw_level_cross_check", passed,
              "四种波浪工况 Mw 幅值与 CCS 2026 §2.2.4.5 基准 10,888 kN·m 量级交叉校验（主工况 0.8–2.0×、对照 1.0–3.2×）",
              CCS2026_Mw_ref_kNm=CCS_MW, ratios=ratios, problems=problems[:10])
    return passed


def _dxf_polyline_xy(msp, layer):
    cand = []
    for e in msp:
        if e.dxftype() == "LWPOLYLINE" and e.dxf.layer == layer:
            pts = list(e.get_points("xy"))
            if len(pts) >= 2:
                cand.append(np.array(pts, dtype=float))
    if not cand:
        return None
    return max(cand, key=lambda a: len(a))


def _gate_wave_y(xmid, r, kind):
    term = (math.pi * r * r / 55.0) * (1.0 - np.cos(4.0 * math.pi * xmid / 55.0))
    sgn = 1.0 if kind == "hog" else -1.0
    return sgn * r * np.cos(2.0 * math.pi * xmid / 55.0) + term


def check_dxf_geometry_and_text():
    """Audit Round 1 加固：
    1) DXF 的 EQ_WL/WAVE_HOG/WAVE_SAG 多段线在 AP(-27.5) 与 FP(+27.5) 的 z 值必须与 JSON 一致(<1e-3m)；
    2) 顶部标题三行与 7 条水线 TEXT 的垂直区间不得重叠；
    3) 比例尺位于 x<-30.5 左侧留白，且水线不进入该留白区。"""
    import ezdxf
    problems = []
    try:
        doc = ezdxf.readfile(str(FIGDIR / "bonjean_20st.dxf"))
        msp = doc.modelspace()
    except Exception as e:
        add_check("dxf_geometry_and_text_integrity", False,
                  "DXF 多段线端点/文本坐标核验（读取 DXF 失败）", error=str(e))
        return False
    seq = data["static_equilibrium"]["equilibrium"]
    hog = data["wave_states"]["r_1.25"]["hog"]["equilibrium"]
    sag = data["wave_states"]["r_1.25"]["sag"]["equilibrium"]

    def zaxis_gate(Ta, Tf, x):
        return Ta + (Tf - Ta) * (x + 27.5) / 55.0

    expected = {
        "EQ_WL": {
            -27.5: float(seq["Ta_m"]),
            27.5: float(seq["Tf_m"]),
        },
        "WAVE_HOG": {
            -27.5: zaxis_gate(hog["Ta_axis_m"], hog["Tf_axis_m"], -27.5) + float(_gate_wave_y(-27.5, 1.25, "hog")),
            27.5: zaxis_gate(hog["Ta_axis_m"], hog["Tf_axis_m"], 27.5) + float(_gate_wave_y(27.5, 1.25, "hog")),
        },
        "WAVE_SAG": {
            -27.5: zaxis_gate(sag["Ta_axis_m"], sag["Tf_axis_m"], -27.5) + float(_gate_wave_y(-27.5, 1.25, "sag")),
            27.5: zaxis_gate(sag["Ta_axis_m"], sag["Tf_axis_m"], 27.5) + float(_gate_wave_y(27.5, 1.25, "sag")),
        },
    }
    poly_detail = {}
    max_poly_err = 0.0
    for layer, exp_map in expected.items():
        poly = _dxf_polyline_xy(msp, layer)
        if poly is None:
            problems.append(f"DXF layer {layer} LWPOLYLINE missing")
            poly_detail[layer] = {"present": False, "pass": False}
            continue
        x = poly[:, 0]
        y = poly[:, 1]
        order = np.argsort(x)
        x_s, y_s = x[order], y[order]
        rec = {"present": True, "n_vertices": int(len(poly)), "points": {}}
        layer_ok = True
        for target, exp in exp_map.items():
            if target < x_s[0] - 1e-6 or target > x_s[-1] + 1e-6:
                problems.append(f"{layer} x range {x_s[0]:.3f}..{x_s[-1]:.3f} does not cover {target}")
                layer_ok = False
                rec["points"][f"{target:g}"] = {"expected_z_m": exp, "dxf_z_m": None, "abs_err_m": None}
                continue
            zd = float(np.interp(target, x_s, y_s))
            err = abs(zd - exp)
            max_poly_err = max(max_poly_err, err)
            rec["points"][f"{target:g}"] = {"expected_z_m": exp, "dxf_z_m": zd, "abs_err_m": err}
            if err >= 1e-3:
                problems.append(f"{layer} @x={target}: dxf z={zd:.6f} expected={exp:.6f} err={err:.6f} >=1e-3")
                layer_ok = False
        rec["pass"] = layer_ok
        poly_detail[layer] = rec

    # text entities
    texts = []
    for e in msp:
        if e.dxftype() == "TEXT":
            ins = e.dxf.insert
            texts.append({"text": str(e.dxf.text), "x": float(ins.x), "y": float(ins.y),
                          "h": float(e.dxf.height), "layer": str(e.dxf.layer)})
    title_texts = [t for t in texts if any(k in t["text"] for k in ("邦戎曲线图", "静水平衡水线", "附体系数"))]
    title_texts_sorted = sorted(title_texts, key=lambda t: -t["y"])
    title_gaps = []
    title_ok = len(title_texts) >= 3
    if len(title_texts) < 3:
        problems.append(f"DXF top title TEXT entities found {len(title_texts)} < 3")
    for i in range(len(title_texts_sorted) - 1):
        up = title_texts_sorted[i]
        lo = title_texts_sorted[i + 1]
        gap = up["y"] - (lo["y"] + lo["h"])
        title_gaps.append(gap)
        if gap < 0.02:
            problems.append(f"DXF title vertical overlap: '{up['text'][:16]}' y={up['y']:.2f} vs '{lo['text'][:16]}' top={lo['y']+lo['h']:.2f} gap={gap:.3f}")
            title_ok = False
    wl_texts = [t for t in texts if t["layer"] == "WATERLINE" and t["text"].startswith("WL ")]
    wl_sorted = sorted(wl_texts, key=lambda t: t["y"])
    wl_gaps = []
    wl_ok = len(wl_texts) == 7
    if len(wl_texts) != 7:
        problems.append(f"DXF WL TEXT entities found {len(wl_texts)} != 7")
    for i in range(len(wl_sorted) - 1):
        lo = wl_sorted[i]
        up = wl_sorted[i + 1]
        gap = up["y"] - (lo["y"] + lo["h"])
        wl_gaps.append(gap)
        if gap < 0.01:
            problems.append(f"DXF WL label overlap: {lo['text']} top={lo['y']+lo['h']:.3f} vs {up['text']} y={up['y']:.3f} gap={gap:.3f}")
            wl_ok = False
    # scale bar location & waterline clearance from left annotation band
    scale_titles = [t for t in texts if "横向面积比例尺" in t["text"]]
    scale_lines = []
    wl_line_min_x = None
    for e in msp:
        if e.dxftype() == "LINE":
            x0 = float(e.dxf.start.x); y0 = float(e.dxf.start.y)
            x1 = float(e.dxf.end.x); y1 = float(e.dxf.end.y)
            if e.dxf.layer == "TEXT" and 5.95 <= y0 <= 6.16 and abs(y1 - y0) < 1e-9:
                scale_lines.append({"x0": x0, "x1": x1, "y": y0})
            if e.dxf.layer == "WATERLINE":
                mn = min(x0, x1)
                wl_line_min_x = mn if wl_line_min_x is None else min(wl_line_min_x, mn)
    scale_ok = (len(scale_titles) == 1 and scale_titles[0]["x"] < -30.5
                and len(scale_lines) >= 1 and all(max(l["x0"], l["x1"]) < -30.5 for l in scale_lines)
                and wl_line_min_x is not None and wl_line_min_x >= -30.31)
    if not scale_ok:
        problems.append("DXF scale bar / left annotation band clearance failed")
    passed = not problems
    add_check("dxf_geometry_and_text_integrity", passed,
              "Audit Round1 加固：DXF EQ_WL/WAVE_HOG/WAVE_SAG 在 AP/FP 处 z 值误差<1e-3m；标题三行与7条水线标签垂直不重叠；比例尺位于 x<-30.5 留白且水线不侵入",
              polyline_checks=poly_detail, max_polyline_z_abs_err_m=max_poly_err,
              title_texts=[{"text": t["text"][:36], "y": t["y"], "h": t["h"]} for t in title_texts_sorted],
              min_title_vertical_gap_m=min(title_gaps) if title_gaps else None,
              waterline_texts=[{"text": t["text"], "y": t["y"], "h": t["h"]} for t in wl_sorted],
              min_waterline_label_vertical_gap_m=min(wl_gaps) if wl_gaps else None,
              scale_bar_x=scale_titles[0]["x"] if scale_titles else None,
              scale_bar_lines=scale_lines, waterline_min_x=wl_line_min_x,
              problems=problems[:20])
    return passed


def check_terminology():
    def _rel_disp(p: Path) -> str:
        try:
            return str(p.relative_to(ROOT))
        except ValueError:
            try:
                return str(p.relative_to(_OUT_DIR))
            except ValueError:
                return str(p)

    files = []
    for base in [ROOT / "scripts", ROOT / "reviewers"]:
        if base.exists():
            files += sorted(base.rglob("*.py"))
    out_dir = _OUT_DIR
    if out_dir.exists():
        files += [p for p in sorted(out_dir.rglob("*.json")) if "gates" not in p.relative_to(out_dir).parts]
    hits = []
    correct_hits = 0
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        c = text.count(FORBIDDEN_TERM)
        if c:
            hits.append({"file": _rel_disp(f), "count": c})
        correct_hits += text.count(CORRECT_TERM)
    # 误译词专项扫描（Audit Round 1）：仅扫描 scripts/ 下 .py，避免门禁自身模式串自命中
    mis_patterns = ["平衡误差：位移", "位移 %.4f", "位移误差"]
    mis_hits = []
    script_files = sorted((ROOT / "scripts").rglob("*.py"))
    for f in script_files:
        try:
            text = f.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for pat in mis_patterns:
            cc = text.count(pat)
            if cc:
                mis_hits.append({"file": _rel_disp(f), "pattern": pat, "count": cc})
    plot_src = (ROOT / "scripts" / "calc" / "plot_design1.py").read_text(encoding="utf-8")
    plot_correct_drainage = "平衡误差：排水量" in plot_src
    passed = (len(hits) == 0 and correct_hits > 0 and len(mis_hits) == 0 and plot_correct_drainage)
    add_check("terminology_forbidden_typo_scan", passed,
              "scripts/、reviewers/ 全部 .py 与 output/ 全部 .json 扫描旧指导书错别字须为 0；正确术语‘邦戎曲线’须出现；scripts/ 不得把排水量误写为‘位移’且 plot_design1.py 须包含‘平衡误差：排水量’",
              files_scanned=len(files), forbidden_occurrences=sum(h["count"] for h in hits),
              hits=hits, correct_term_occurrences=correct_hits,
              mistranslation_scan_files=[_rel_disp(f) for f in script_files],
              mistranslation_hits=mis_hits, plot_correct_drainage_phrase=plot_correct_drainage)
    return passed


def main():
    ok_all = True
    ok_all &= check_files()
    ok_all &= check_dxf_geometry_and_text()
    ok_all &= check_bonjean_validation()
    ok_all &= check_bonjean_20st()
    ok_all &= check_weights()
    ok_static, static_metrics = check_static()
    ok_all &= ok_static
    static_eq_full = {
        "Tf_m": data["static_equilibrium"]["equilibrium"]["Tf_m"],
        "Ta_m": data["static_equilibrium"]["equilibrium"]["Ta_m"],
    }
    metrics_all = {"static": static_metrics}
    wave_specs = [("r_1.25_hog", "hog", 1.25), ("r_1.25_sag", "sag", 1.25),
                  ("r_2.50_hog", "hog", 2.50), ("r_2.50_sag", "sag", 2.50)]
    for key, kind, r in wave_specs:
        ok, m = check_wave_state(key, kind, r, static_eq_full)
        ok_all &= ok
        m["r_m"] = r
        m["kind"] = kind
        metrics_all[key] = m
    ok_all &= check_ccs_level(metrics_all)
    ok_all &= check_terminology()

    # summary metrics
    summary = {
        "bonjean_pdf_max_rel_err_pct": data.get("summary", {}).get("bonjean_pdf_max_rel_err_pct"),
        "weight_total_err_pct": data.get("summary", {}).get("weight_total_err_pct"),
        "weight_xg_err_m": data.get("summary", {}).get("weight_xg_err_m"),
        "static": {k: static_metrics.get(k) for k in ("disp_err_pct", "xb_err_pct_L", "shear_closure_pct", "moment_closure_pct")},
        "wave_states": {k: {kk: metrics_all[k].get(kk) for kk in
                            ("disp_err_pct", "xb_err_pct_L", "shear_closure_pct", "moment_closure_pct",
                             "Mw_amplitude_kNm", "Mw_ratio_to_CCS2026", "muckle_iterations")}
                        for k in ["r_1.25_hog", "r_1.25_sag", "r_2.50_hog", "r_2.50_sag"]},
    }
    failed = [k for k, v in checks.items() if not v.get("pass")]
    report = {
        "gate": "R1",
        "milestone": "M1",
        "title": "《船舶结构设计 1》计算、20站邦戎曲线与静水/波浪总纵载荷门禁报告",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "overall_pass": bool(ok_all and not failed),
        "thresholds": {
            "bonjean_pdf_max_rel_err_pct": 0.5,
            "weight_total_err_pct": 0.05,
            "weight_xg_err_m": 0.005,
            "disp_err_pct": 0.5,
            "xb_err_pct_L": 0.1,
            "shear_closure_pct": 1.0,
            "moment_closure_pct": 1.0,
            "figure_png_pdf_min_bytes": 20000,
            "figure_dxf_min_bytes": 10000,
            "forbidden_typo_occurrences": 0,
            "dxf_polyline_z_abs_err_m": 1e-3,
        },
        "summary": summary,
        "checks": checks,
        "failed_checks": failed,
    }
    GATES_DIR.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[R1 GATE] overall_pass = {report['overall_pass']}")
    for k, v in checks.items():
        print(f"  [{'PASS' if v['pass'] else 'FAIL'}] {k}: {v['detail']}")
    if failed:
        print("[R1 GATE] failed:", failed)
    return 0 if report["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
