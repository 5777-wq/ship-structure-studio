# -*- coding: utf-8 -*-
"""Dynamic target spec strings loader for v5 topology-fixed CAD."""
from __future__ import annotations

import json
import re
from pathlib import Path


def _strip_zeros(s):
    s = str(s)
    return s[:-2] if s.endswith(".0") else s


def t_stack(spec):
    s = str(spec)
    if not s.startswith("T"):
        return s
    return r"\A1;T{\H0.7x;\S" + s[1:] + ";}"


def canon_profile(raw):
    s = str(raw).strip()
    m = re.match(r"^T([0-9.]+)x([0-9.]+)\+([0-9.]+)x([0-9.]+)$", s, re.I)
    if m:
        return (f"T{_strip_zeros(m.group(1))}×{_strip_zeros(m.group(2))}/"
                f"{_strip_zeros(m.group(3))}×{_strip_zeros(m.group(4))}")
    return s.replace("x", "×").replace("X", "×")


def load_targets(spec_path: Path, struct_path: Path, d2_path: Path) -> dict:
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
    struct = json.loads(Path(struct_path).read_text(encoding="utf-8"))
    d2 = json.loads(Path(d2_path).read_text(encoding="utf-8"))
    cm = {c["id"]: c for c in struct["components"]}

    def prof_name(cid):
        c = cm[cid]
        a = c.get("actual")
        if isinstance(a, dict):
            if a.get("profile_name"):
                return str(a["profile_name"])
            p = a.get("profile")
            if isinstance(p, dict) and p.get("name"):
                return str(p["name"])
        ex = c.get("extra") or {}
        if isinstance(ex, dict):
            p = ex.get("profile")
            if isinstance(p, str):
                return p
            if isinstance(p, dict) and p.get("name"):
                return str(p["name"])
            if ex.get("profile_name"):
                return str(ex["profile_name"])
        return ""

    def prof(cid):
        return canon_profile(prof_name(cid))

    def actual_mm(cid):
        c = cm[cid]
        if c.get("actual_mm") is not None:
            v = float(c["actual_mm"])
        elif isinstance(c.get("actual"), (int, float)):
            v = float(c["actual"])
        else:
            raise KeyError(cid)
        return _strip_zeros(f"{v:.1f}")

    V = {}
    _pd = spec["principal_dims"]
    V["LOA"] = f"{_pd['LOA_m']:.2f} m"
    V["LPP"] = f"{_pd['LPP_m']:.2f} m"
    V["B"] = f"{_pd['B_m']:.2f} m"
    V["D"] = f"{_pd['D_m']:.2f} m"
    V["D_mm"] = str(int(round(_pd["D_m"] * 1000)))
    V["d"] = f"{_pd['d_design_m']:.2f} m"
    V["f"] = f"{_pd['camber_f_m'] * 1000:.0f} mm"
    _s = []
    for z in spec["frame_system"]["zones"]:
        sp = str(int(z["spacing_mm"]))
        if not _s or _s[-1] != sp:
            _s.append(sp)
    V["s"] = "/".join(_s) + " mm"
    V["s_er"] = str(int(round(float(cm["ER02_floor"]["inputs"]["s_m"]) * 1000)))
    V["coaming_h"] = str(int(round(cm["P20_coaming_long_plate"]["height_m"] * 1000)))
    V["t_bottom"] = actual_mm("P01_bottom_plate")
    V["t_keel"] = actual_mm("P02_keel_plate")
    V["t_bilge"] = actual_mm("P03_bilge_strake")
    V["t_side"] = actual_mm("P04_side_plate")
    V["t_sheer"] = actual_mm("P05_sheerstrake")
    V["t_inner_mid"] = actual_mm("P06_inner_hull_mid")
    V["t_inner_top"] = actual_mm("P07_inner_hull_top")
    V["t_inner_bot"] = actual_mm("P08_inner_hull_bottom")
    V["t_inner_bottom"] = actual_mm("P09_inner_bottom_plate")
    V["t_deck"] = actual_mm("P10_strength_deck")
    V["t_deck_edge"] = actual_mm("P11_deck_edge_plate")
    V["t_corner"] = str(int(round(cm["P12_hatch_corner_insert"]["actual_mm"])))
    V["t_coaming"] = actual_mm("P20_coaming_long_plate")
    V["t_inner_hull"] = f"{V['t_inner_top']}/{V['t_inner_mid']}/{V['t_inner_bot']}"
    V["t_wing_bulkhead"] = actual_mm("BH_wing_plate")
    V["t_inner_hull_bulk"] = V["t_wing_bulkhead"]
    V["t_bh_bottom"] = actual_mm("BH_fr26_cargo_aft_bottom_strake")
    V["t_bh_top"] = actual_mm("BH_fr26_cargo_aft_top_strake")
    V["t_bh_coll_bottom"] = actual_mm("BH_fr86_collision_bottom_strake")
    V["t_bh_coll_top"] = actual_mm("BH_fr86_collision_top_strake")
    V["coaming_plate"] = f"{V['coaming_h']}×{V['t_coaming']}"
    _p22i = cm["P22_coaming_top_flange"]["inputs"]
    V["coaming_flange"] = f"FB{int(_p22i['flange_b_mm'])}×{int(_p22i['flange_t_mm'])}"
    V["coaming_hstiff"] = prof("P23_coaming_horiz_stiffener")
    _p24i = cm["P24_coaming_vertical_girder"]["actual_dims"]
    V["coaming_vgirder"] = (f"T{_strip_zeros(str(_p24i['web_width_mm']))}×{_strip_zeros(str(_p24i['web_thick_mm']))}/"
                            f"{_strip_zeros(str(_p24i['face_b_mm']))}×{_strip_zeros(str(_p24i['face_t_mm']))}")
    V["hatch_end_beam"] = prof("P25_hatch_end_beam")
    V["deck_strong_beam"] = prof("P26_deck_strong_beam_outside")
    V["deck_beam"] = prof("P27_deck_beam_outside")
    V["t_solid_floor"] = _strip_zeros(f"{float(cm['P30_solid_floor']['extra']['t_actual_mm']):.1f}")
    V["t_wt_floor"] = actual_mm("P31_watertight_floor")
    V["t_center_girder"] = actual_mm("P32_center_girder")
    V["t_side_girder"] = actual_mm("P33_side_girder")
    V["h_db"] = str(int(round(struct["design_geometry"]["h_db_m"] * 1000)))
    V["center_girder"] = f"{V['h_db']}×{V['t_center_girder']}"
    V["side_girder"] = f"{V['h_db']}×{V['t_side_girder']}"
    V["solid_floor"] = f"{V['h_db']}×{V['t_solid_floor']}"
    V["bottom_long"] = prof("P35_bottom_longitudinal")
    V["inner_bottom_long"] = prof("P34_inner_bottom_longitudinal")
    wfx = cm["P36_wing_tank_floor"]["extra"]
    V["wing_floor"] = (f"{_strip_zeros(str(cm['P36_wing_tank_floor']['actual']))}×"
                       f"{_strip_zeros(str(wfx['web_t_mm']))}+{canon_profile(wfx['face'])}")
    V["s_bottom_long"] = str(int(round(struct["design_geometry"]["s_bottom_long_m"] * 1000)))
    V["ordinary_frame"] = prof("P40_outer_ordinary_frame")
    V["ordinary_frame_inner"] = prof("P41_inner_ordinary_frame")
    V["strong_frame"] = prof("P42_outer_strong_frame")
    V["strong_frame_inner"] = prof("P43_inner_strong_frame")
    V["side_long_girder"] = prof("P44_side_longitudinal_girder")
    V["inner_horiz_girder"] = prof("P45_inner_horizontal_girder")
    V["horiz_strut"] = cm["P46_horizontal_strut"]["extra"]["profile"]
    V["diag_strut"] = cm["P47_diagonal_strut"]["extra"]["profile"]
    V["bh_stiff"] = prof("BH_fr4_aft_peak_stiffener")
    V["bh_stiff_cargo"] = prof("BH_fr26_cargo_aft_stiffener")
    V["bh_stiff_coll"] = prof("BH_fr86_collision_stiffener")
    V["bh_girder"] = prof("BH_fr4_aft_peak_vertical_girder")
    V["bh_girder_cargo"] = prof("BH_fr26_cargo_aft_vertical_girder")
    V["bh_girder_coll"] = prof("BH_fr86_collision_vertical_girder")
    V["wing_bh_stiff"] = prof("BH_wing_stiffener")
    V["wing_bh_girder"] = prof("BH_wing_horizontal_girder")
    V["fore_frame"] = prof("EN02_forepeak_frame")
    V["fore_strong_frame"] = f"T{int(cm['EN03_forepeak_strong_frame']['actual'])}×10/100×10"
    V["stem_tube"] = f"Φ{int(cm['EN01_stem_tube']['inputs']['outer_mm'])}×{_strip_zeros(str(cm['EN01_stem_tube']['inputs']['thick_mm']))}"
    V["eng_floor"] = canon_profile(prof_name("ER02_floor"))
    V["pillar"] = prof("ER05_pillar")
    V["er_deck_beam"] = prof("ER07_deck_beam")
    V["hatch_w"] = str(int(round(spec["structural_geometry"]["hatch_opening_width_m"] * 1000)))
    V["hatch_l"] = str(int(round(spec["structural_geometry"]["hatch_coaming_straight_len_m"] * 1000)))
    V["hatch_r"] = str(int(round(spec["structural_geometry"]["hatch_corner_radius_m"] * 1000)))

    return {"V": V, "SPEC": spec, "STRUCT": struct, "D2": d2, "CM": cm}
