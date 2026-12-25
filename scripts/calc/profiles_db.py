#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M2 型材截面库（GB/T 706 热轧角钢/槽钢/扁钢/组合 T 材/折边板）+ CCS 2026 §1.2.2.8 精确带板截面
计算器 + CCS 2026 表 2.11.3.1 管形支柱（Φ32~Φ219）与 §2.11.3.3 许用负荷。

所有截面特性均由矩形单元解析积分（cm 单位），不依赖外部截面表数据库：
  A_net_cm2       型材自身剖面积
  A_eff_cm2       型材 + 有效带板剖面积
  z_na_cm         组合截面中和轴（自带板外缘量起）
  I_cm4           组合截面对水平中和轴惯性矩
  W_min_cm3       组合截面最小剖面模数 = I / max(z_na, z_top - z_na)
  W_flange_cm3    型材自由缘（上缘）剖面模数
  W_plate_cm3     带板外缘剖面模数
  a_web_cm2       腹板/竖向单元剖面积（主要构件 §1.2.2.4 校核用）
  W_rolled_allow_cm3  轧制型材按 §1.2.2.7 允许降低 3% 后的控制值（W_min×0.97）
"""
from __future__ import annotations

import math
from typing import Dict, Iterable, List, Optional, Tuple

REH_MPA = 235.0
E_MPA = 206000.0
MU = 0.30
K_FACTOR = 1.0


# ---------------------------------------------------------------------------
# 基础矩形几何 → 截面特性（输入 mm，输出 cm）
# ---------------------------------------------------------------------------
def _rects_to_section(rects_cm: List[Tuple[float, float, float, float]],
                      web_area_cm2: float = 0.0,
                      rolled: bool = False,
                      extra: Optional[Dict] = None) -> Dict:
    """rects_cm: list of (b_cm, h_cm, y_center_cm, z_center_cm). Returns section dict."""
    A_tot = 0.0
    Mz = 0.0
    z_max = -1e9
    for b, h, yc, zc in rects_cm:
        a = b * h
        A_tot += a
        Mz += a * zc
        z_max = max(z_max, zc + 0.5 * h)
    z_na = Mz / A_tot
    I = 0.0
    for b, h, yc, zc in rects_cm:
        a = b * h
        I += a * (zc - z_na) ** 2 + (b * h ** 3) / 12.0
    z_top = z_max
    W_flange = I / max(z_top - z_na, 1e-9)
    W_plate = I / max(z_na, 1e-9)
    W_min = min(W_flange, W_plate)
    out = {
        "A_net_cm2": None,  # caller fills when profile only
        "A_eff_cm2": round(A_tot, 4),
        "z_na_cm": round(z_na, 4),
        "z_top_cm": round(z_top, 4),
        "I_cm4": round(I, 2),
        "W_flange_cm3": round(W_flange, 3),
        "W_plate_cm3": round(W_plate, 3),
        "W_min_cm3": round(W_min, 3),
        "a_web_cm2": round(web_area_cm2, 4),
        "rolled": bool(rolled),
        "W_rolled_allow_cm3": round(0.97 * W_min, 3) if rolled else round(W_min, 3),
        "note_1_2_2_7": "轧制型材（含有效带板）剖面模数可按 §1.2.2.7 降低 3%；本库同时输出严格 W_min 与 W_rolled_allow 供双核对。",
    }
    if extra:
        out.update(extra)
    return out


def _profile_rects_cm(profile: Dict) -> Tuple[List[Tuple[float, float, float, float]], float, float]:
    """Return profile rectangles sitting on top of plate (z=0 at plate outer edge,
    plate itself added separately). z offset (plate thickness) applied by compute_section."""
    fam = profile["family"]
    if fam in ("equal_angle", "unequal_angle", "folded_plate"):
        a = float(profile["a_mm"]) / 10.0      # vertical leg height (long leg), cm
        b = float(profile["b_mm"]) / 10.0      # horizontal leg width (short leg), cm
        t = float(profile["t_mm"]) / 10.0
        # 船用倒角钢 Γ（vertical web at shell + free horizontal flange at top, not L）
        # vertical web: width t, height a-t (z in [0, a-t]); top free flange: width b, thickness t (z in [a-t, a])
        rects = [(t, max(a - t, 0.0), 0.0, 0.5 * max(a - t, 0.0)),
                 (b, t, 0.0, a - 0.5 * t)]
        web_area = t * max(a - t, 0.0)
        return rects, web_area, a
    if fam == "channel":
        h = float(profile["h_mm"]) / 10.0
        b = float(profile["b_mm"]) / 10.0
        tw = float(profile["tw_mm"]) / 10.0
        tf = float(profile["tf_mm"]) / 10.0
        rects = [(b, tf, 0.0, 0.5 * tf),
                 (tw, max(h - 2 * tf, 0.0), 0.0, 0.5 * h),
                 (b, tf, 0.0, h - 0.5 * tf)]
        web_area = tw * max(h - 2 * tf, 0.0)
        return rects, web_area, h
    if fam == "flat_bar":
        # vertical flat bar: width (thickness) t, height h
        h = float(profile["h_mm"]) / 10.0
        t = float(profile["t_mm"]) / 10.0
        rects = [(t, h, 0.0, 0.5 * h)]
        return rects, t * h, h
    if fam == "built_T":
        hw = float(profile["web_h_mm"]) / 10.0
        tw = float(profile["web_t_mm"]) / 10.0
        bf = float(profile["face_b_mm"]) / 10.0
        tf = float(profile["face_t_mm"]) / 10.0
        rects = [(tw, hw, 0.0, 0.5 * hw), (bf, tf, 0.0, hw + 0.5 * tf)]
        return rects, tw * hw, hw + tf
    if fam == "pipe":
        raise ValueError("pipe 截面请使用 pipe_section_props()，不用于带板梁计算")
    raise ValueError(f"unknown profile family: {fam}")


def profile_net_area_cm2(profile: Dict) -> float:
    rects, _, _ = _profile_rects_cm(profile)
    return sum(b * h for b, h, _, _ in rects)


def section_with_plate(profile: Dict, plate_width_mm: float = 0.0, plate_thick_mm: float = 0.0) -> Dict:
    """精确组合截面：有效带板（可为零/单侧已折减）置于 z∈[0, tp]，
    型材位于带板上方。返回 §1.2.2.8 要求的全部字段。"""
    rects_p, web_area, h_prof = _profile_rects_cm(profile)
    tp = float(plate_thick_mm) / 10.0
    bw = float(plate_width_mm) / 10.0
    rects = []
    if tp > 0 and bw > 0:
        rects.append((bw, tp, 0.0, 0.5 * tp))
    for b, h, yc, zc in rects_p:
        rects.append((b, h, yc, zc + tp))
    sec = _rects_to_section(rects, web_area_cm2=web_area, rolled=bool(profile.get("rolled", True)))
    sec["A_net_cm2"] = round(profile_net_area_cm2(profile), 4)
    sec["plate_width_mm"] = float(plate_width_mm)
    sec["plate_thick_mm"] = float(plate_thick_mm)
    sec["profile_height_mm"] = round(h_prof * 10.0, 1)
    sec["profile"] = profile_descriptor(profile)
    return sec


def profile_descriptor(profile: Dict) -> Dict:
    keys = ["name", "family", "rolled", "a_mm", "b_mm", "t_mm", "h_mm", "tw_mm", "tf_mm",
            "web_h_mm", "web_t_mm", "face_b_mm", "face_t_mm"]
    return {k: profile[k] for k in keys if k in profile}


# ---------------------------------------------------------------------------
# 目录：GB/T 706 角钢 / 槽钢 / 扁钢（覆盖 L50×32 ~ L200×125 与 [10 ~ [36a）
# ---------------------------------------------------------------------------
def _angle(name: str, a: float, b: float, t: float, equal: bool) -> Dict:
    return {"name": name, "family": "equal_angle" if equal else "unequal_angle",
            "a_mm": a, "b_mm": b, "t_mm": t, "rolled": True}


def _build_catalog() -> List[Dict]:
    cat: List[Dict] = []
    # GB/T 706 等边角钢
    equal_specs = [
        (50, [4, 5, 6]), (56, [5, 6, 8]), (63, [5, 6, 8, 10]), (70, [6, 7, 8]),
        (75, [6, 7, 8, 10]), (80, [6, 7, 8, 10]), (90, [6, 8, 10, 12]),
        (100, [8, 10, 12]), (110, [8, 10, 12]), (125, [8, 10, 12, 14]),
        (140, [10, 12, 14, 16]), (160, [12, 14, 16]), (180, [12, 14, 16, 18]),
        (200, [14, 16, 18, 20]),
    ]
    for a, ts in equal_specs:
        for t in ts:
            cat.append(_angle(f"L{a}x{a}x{t}", a, a, t, True))
    # GB/T 706 不等边角钢（长边 a, 短边 b）
    unequal_specs = [
        (50, 32, [4, 5]), (56, 36, [4, 5]), (63, 40, [4, 5, 6, 7]), (70, 45, [5, 6, 7]),
        (75, 50, [5, 6, 8, 10]), (80, 50, [5, 6, 7, 8]), (90, 56, [5, 6, 7, 8]),
        (100, 63, [6, 7, 8, 10]), (100, 75, [6, 7, 8, 10]), (110, 70, [6, 7, 8, 10]),
        (125, 80, [7, 8, 10, 12]), (140, 90, [8, 10, 12, 14]), (160, 100, [10, 12, 14, 16]),
        (180, 110, [10, 12, 14, 16]), (200, 125, [12, 14, 16, 18]),
    ]
    for a, b, ts in unequal_specs:
        for t in ts:
            cat.append(_angle(f"L{a}x{b}x{t}", a, b, t, False))
    # GB/T 706 热轧槽钢 [10 ~ [36a（几何按腹板+两翼缘，忽略内圆角/斜度）
    channel_specs = [
        ("[10", 100, 48, 5.3, 8.5), ("[12", 120, 53, 5.5, 9.0), ("[12.6", 126, 53, 5.5, 9.0),
        ("[14a", 140, 58, 6.0, 9.5), ("[14b", 140, 60, 8.0, 9.5),
        ("[16a", 160, 63, 6.5, 10.0), ("[16b", 160, 65, 8.5, 10.0),
        ("[18a", 180, 68, 7.0, 10.5), ("[18b", 180, 70, 9.0, 10.5),
        ("[20a", 200, 73, 7.0, 11.0), ("[20b", 200, 75, 9.0, 11.0),
        ("[22a", 220, 77, 7.0, 11.5), ("[22b", 220, 79, 9.0, 11.5),
        ("[25a", 250, 78, 7.0, 12.0), ("[25b", 250, 80, 9.0, 12.0), ("[25c", 250, 82, 11.0, 12.0),
        ("[28a", 280, 82, 7.5, 12.5), ("[28b", 280, 84, 9.5, 12.5), ("[28c", 280, 86, 11.5, 12.5),
        ("[30a", 300, 85, 7.5, 13.5), ("[30b", 300, 87, 9.5, 13.5), ("[30c", 300, 89, 11.5, 13.5),
        ("[32a", 320, 88, 8.0, 14.0), ("[32b", 320, 90, 10.0, 14.0), ("[32c", 320, 92, 12.0, 14.0),
        ("[36a", 360, 96, 9.0, 15.0), ("[36b", 360, 98, 11.0, 15.0), ("[36c", 360, 100, 13.0, 15.0),
    ]
    for name, h, b, tw, tf in channel_specs:
        cat.append({"name": name, "family": "channel", "h_mm": h, "b_mm": b,
                    "tw_mm": tw, "tf_mm": tf, "rolled": True})
    # 扁钢（可用于压筋/面板/小型次要构件；库中按常用规格生成）
    for h in [40, 50, 60, 70, 80, 90, 100, 120, 150, 200]:
        for t in [5, 6, 8, 10, 12, 14, 16, 20]:
            if t <= h / 4:
                cat.append({"name": f"FB{h}x{t}", "family": "flat_bar", "h_mm": h, "t_mm": t, "rolled": True})
    # 船用折边板（按倒角钢 Γ 建模，非轧制）
    folded_specs = [
        (80, 50, [6, 8]), (90, 56, [6, 8]), (100, 65, [6, 8, 10]), (110, 70, [6, 8, 10]),
        (125, 80, [8, 10, 12]), (140, 90, [8, 10, 12]), (160, 100, [10, 12, 14]),
        (180, 110, [10, 12, 14]), (200, 120, [12, 14, 16]),
    ]
    for a, b, ts in folded_specs:
        for t in ts:
            cat.append({"name": f"FL{a}x{b}x{t}", "family": "folded_plate",
                        "a_mm": a, "b_mm": b, "t_mm": t, "rolled": False})
    return cat


CATALOG: List[Dict] = _build_catalog()
CATALOG_BY_NAME: Dict[str, Dict] = {p["name"]: p for p in CATALOG}


# ---------------------------------------------------------------------------
# §1.2.2.8 有效带板宽；§1.2.2.4 腹板面积/高厚比
# ---------------------------------------------------------------------------
def effective_plate_width_mm(kind: str, span_m: float, spacing_or_load_width_m: float,
                             ordinary_spacing_m: Optional[float] = None,
                             one_sided: bool = False,
                             one_side_ratio: float = 0.5) -> Dict:
    """kind='ordinary'：带板宽=骨材间距（传入 spacing_or_load_width_m）；
    kind='primary'：b=min(l/6, 负荷平均宽度) 且不小于普通骨材间距；单侧再乘 50%（或给定比例）。"""
    if kind == "ordinary":
        b_m = float(spacing_or_load_width_m)
        basis = "普通骨材：带板宽度取骨材间距 s (§1.2.2.8)"
    elif kind == "primary":
        l6 = float(span_m) / 6.0
        b0 = min(l6, float(spacing_or_load_width_m))
        if ordinary_spacing_m is not None:
            b0 = max(b0, float(ordinary_spacing_m))
        b_m = b0
        basis = "主要构件：b=min(l/6, 负荷平均宽度) 且不小于普通骨材间距 (§1.2.2.8)"
    else:
        raise ValueError(kind)
    if one_sided:
        b_m *= one_side_ratio
        basis += "；仅单侧有带板，取 50%"
    return {"width_mm": round(b_m * 1000.0, 2), "width_m": b_m, "basis": basis}


def web_area_check(W_cm3: float, span_m: float) -> Dict:
    """§1.2.2.4 主要构件腹板剖面积 a >= 0.154 W / l (cm²)。"""
    req = 0.154 * float(W_cm3) / max(float(span_m), 1e-9)
    return {"required_a_web_cm2": round(req, 4),
            "basis": "§1.2.2.4: a >= 0.154 W / l (cm²)，W 为规范要求剖面模数，l 为跨距 m"}


def h_t_ratio_check(h_mm: float, t_mm: float, limit: float = 75.0) -> Dict:
    ratio = float(h_mm) / float(t_mm) if t_mm > 0 else float("inf")
    return {"h_mm": h_mm, "t_mm": t_mm, "h_over_t": round(ratio, 3),
            "limit_75sqrtK": limit, "pass": ratio <= limit + 1e-9,
            "note": "超过 75√K 须按 §1.2.2.5 设加强筋；本库选型默认强制 h/t ≤ 75√K。"}


# ---------------------------------------------------------------------------
# 自动选型
# ---------------------------------------------------------------------------
def select_rolled(required_W_cm3: float, plate_width_mm: float, plate_thick_mm: float,
                  families: Tuple[str, ...] = ("unequal_angle", "equal_angle", "channel"),
                  min_height_mm: float = 0.0,
                  use_rolled_3pct: bool = False,
                  exclude_names: Optional[Iterable[str]] = None) -> Optional[Dict]:
    """从目录自动选满足 W_min>=要求 的最小截面积轧制型材（默认严格不依赖3%折减）。
    返回字段含 profile、section、required_W_cm3、utilization、pass。"""
    ex = set(exclude_names or [])
    cands = []
    for p in CATALOG:
        if p["family"] not in families or p["name"] in ex:
            continue
        if profile_height_mm(p) < float(min_height_mm) - 1e-9:
            continue
        sec = section_with_plate(p, plate_width_mm, plate_thick_mm)
        wchk = sec["W_rolled_allow_cm3"] if use_rolled_3pct else sec["W_min_cm3"]
        if wchk + 1e-9 >= float(required_W_cm3):
            cands.append((sec["A_net_cm2"], profile_height_mm(p), p["name"], p, sec))
    if not cands:
        return None
    cands.sort(key=lambda x: (x[0], x[1], x[2]))
    _, _, _, p, sec = cands[0]
    return {"profile": profile_descriptor(p), "section": sec,
            "required_W_cm3": round(required_W_cm3, 4),
            "W_check_basis": "rolled_allow_0.97" if use_rolled_3pct else "strict_W_min",
            "W_check_cm3": sec["W_rolled_allow_cm3"] if use_rolled_3pct else sec["W_min_cm3"],
            "utilization": round(required_W_cm3 / max(sec["W_min_cm3"], 1e-9), 4),
            "pass": True, "candidate_count": len(cands)}


def profile_height_mm(profile: Dict) -> float:
    return float(_profile_rects_cm(profile)[2] * 10.0)


def built_T_section(web_h_mm: float, web_t_mm: float, face_b_mm: float, face_t_mm: float,
                    plate_width_mm: float = 0.0, plate_thick_mm: float = 0.0,
                    name: Optional[str] = None) -> Dict:
    p = {"name": name or f"T{web_h_mm}x{web_t_mm}+{face_b_mm}x{face_t_mm}",
         "family": "built_T", "web_h_mm": web_h_mm, "web_t_mm": web_t_mm,
         "face_b_mm": face_b_mm, "face_t_mm": face_t_mm, "rolled": False}
    sec = section_with_plate(p, plate_width_mm, plate_thick_mm)
    return {"profile": profile_descriptor(p), "section": sec}


def select_built_T(required_W_cm3: float, plate_width_mm: float, plate_thick_mm: float,
                   span_m_for_web_area: float = 0.0,
                   max_height_mm: float = 600.0, min_height_mm: float = 120.0,
                   web_t_options: Tuple[float, ...] = (8.0, 10.0, 12.0, 14.0),
                   face_b_options: Tuple[float, ...] = (60, 80, 100, 120, 140),
                   face_t_options: Tuple[float, ...] = (8.0, 10.0, 12.0, 14.0)) -> Optional[Dict]:
    """自动选最小面积组合 T 材（带板），强制 W_min>=W_req、h/t<=75√K、a_web>=0.154W/l。"""
    req_a = web_area_check(required_W_cm3, span_m_for_web_area)["required_a_web_cm2"] if span_m_for_web_area > 0 else 0.0
    cands = []
    h = float(min_height_mm)
    while h <= max_height_mm + 1e-9:
        for tw in web_t_options:
            if h / tw > 75.0 + 1e-9:
                continue
            for fb in face_b_options:
                for ft in face_t_options:
                    if fb < 10.0 * ft - 1e-9:
                        continue  # 面板宽度一般不小于其厚度 10 倍
                    rec = built_T_section(h, tw, fb, ft, plate_width_mm, plate_thick_mm)
                    sec = rec["section"]
                    if sec["W_min_cm3"] + 1e-9 < required_W_cm3:
                        continue
                    if span_m_for_web_area > 0 and sec["a_web_cm2"] + 1e-9 < req_a:
                        continue
                    cands.append((sec["A_net_cm2"], h, rec["profile"]["name"], h, tw, fb, ft, rec))
        h += 25.0
    if not cands:
        return None
    cands.sort(key=lambda x: (x[0], x[1], x[2]))
    _, _, _, h, tw, fb, ft, rec = cands[0]
    sec = rec["section"]
    return {"profile": rec["profile"], "section": sec,
            "required_W_cm3": round(required_W_cm3, 4), "W_check_basis": "strict_W_min",
            "W_check_cm3": sec["W_min_cm3"],
            "web_area_required_cm2": req_a,
            "web_area_actual_cm2": sec["a_web_cm2"],
            "h_over_t": round(h / tw, 3),
            "utilization": round(required_W_cm3 / max(sec["W_min_cm3"], 1e-9), 4),
            "pass": True, "candidate_count": len(cands)}


def flat_bar(height_mm: float, thick_mm: float) -> Dict:
    p = {"name": f"FB{height_mm:g}x{thick_mm:g}", "family": "flat_bar",
         "h_mm": float(height_mm), "t_mm": float(thick_mm), "rolled": True}
    return {"profile": profile_descriptor(p), "section": section_with_plate(p)}


def folded_plate(a_mm: float, b_mm: float, t_mm: float) -> Dict:
    p = {"name": f"折边板{a_mm:g}x{b_mm:g}x{t_mm:g}", "family": "folded_plate",
         "a_mm": float(a_mm), "b_mm": float(b_mm), "t_mm": float(t_mm), "rolled": False}
    return {"profile": profile_descriptor(p), "section": section_with_plate(p)}


# ---------------------------------------------------------------------------
# CCS 2026 表 2.11.3.1 管形支柱 Φ32~Φ219 + §2.11.3.3 许用应力
# ---------------------------------------------------------------------------
def pipe_section_props(outer_mm: float, thick_mm: float) -> Dict:
    d = float(outer_mm)
    t = float(thick_mm)
    di = d - 2.0 * t
    if di <= 0:
        raise ValueError("pipe wall too thick")
    A_mm2 = math.pi / 4.0 * (d ** 2 - di ** 2)
    I_mm4 = math.pi / 64.0 * (d ** 4 - di ** 4)
    A_cm2 = A_mm2 / 100.0
    I_cm4 = I_mm4 / 1e4
    r_cm = math.sqrt(I_cm4 / A_cm2)
    return {"outer_mm": d, "thick_mm": t, "A_cm2": round(A_cm2, 3),
            "I_cm4": round(I_cm4, 2), "r_cm": round(r_cm, 3)}


def pillar_allow_stress_mpa(l0_cm: float, r_cm: float, K: float = K_FACTOR) -> Dict:
    """§2.11.3.3 支柱/斜杆许用压应力 [σ] (N/mm²)。"""
    lam = float(l0_cm) / float(r_cm)
    k = float(K)
    if lam <= 120.0 * math.sqrt(k):
        sigma = 119.56 / k - 4.9e-3 * (lam ** 2) / (k ** 2)
        branch = "lambda <= 120*sqrt(K)"
    else:
        sigma = 7.056e5 / (lam ** 2) * (1.0 / k if k != 1.0 else 1.0)
        branch = "lambda > 120*sqrt(K)"
    return {"lambda": round(lam, 3), "allow_stress_MPa": round(sigma, 4),
            "branch": branch, "K": k}


def pipe_allowable_load_kN(outer_mm: float, thick_mm: float, length_m: float,
                           K: float = K_FACTOR) -> Dict:
    prop = pipe_section_props(outer_mm, thick_mm)
    st = pillar_allow_stress_mpa(length_m * 100.0, prop["r_cm"], K)
    P = st["allow_stress_MPa"] * prop["A_cm2"] * 0.1  # N/mm² × cm² ×0.1 = kN
    return {**prop, **st, "length_m": length_m, "P_allow_kN": round(P, 2)}


# 壁厚按表 2.11.3.1 列出的常用规格（mm）扩展
_PIPE_T_SPECS = {
    32: [4, 5], 42: [3, 4, 5], 45: [4, 5, 6], 50: [4, 5, 6], 54: [4, 5, 6],
    60: [4, 5, 6], 63: [4, 5, 6], 70: [4, 5, 6], 76: [4, 5, 6], 89: [4, 5, 6, 8],
    108: [4, 5, 6, 8, 10], 114: [5, 6, 7, 8, 10], 133: [5, 6, 7, 8, 10],
    140: [6, 7, 8, 10, 12], 159: [6, 7, 8, 10, 12], 168: [7, 8, 9, 11, 12],
    180: [7, 8, 9, 11, 12], 194: [8, 9, 10, 12, 14], 219: [6, 7, 8, 10, 12],
}


def pipe_table_rows() -> List[Dict]:
    rows = []
    for d, ts in _PIPE_T_SPECS.items():
        for t in ts:
            rec = pipe_section_props(d, t)
            loads = {}
            for ln in [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]:
                loads[f"{ln:.1f}"] = pipe_allowable_load_kN(d, t, ln)["P_allow_kN"]
            rows.append({**rec, "P_allow_kN_by_length_m": loads})
    return rows


PIPE_TABLE: List[Dict] = pipe_table_rows()


def select_pipe(P_required_kN: float, length_m: float, K: float = K_FACTOR) -> Optional[Dict]:
    cands = []
    for row in PIPE_TABLE:
        res = pipe_allowable_load_kN(row["outer_mm"], row["thick_mm"], length_m, K)
        if res["P_allow_kN"] + 1e-9 >= float(P_required_kN):
            cands.append((row["A_cm2"], row["outer_mm"], row["thick_mm"], res))
    if not cands:
        return None
    cands.sort(key=lambda x: (x[0], x[1], x[2]))
    _, _, _, res = cands[0]
    return {"profile": {"name": f"Φ{res['outer_mm']:g}x{res['thick_mm']:g}", "family": "pipe",
                        "outer_mm": res["outer_mm"], "thick_mm": res["thick_mm"], "rolled": False},
            "section": res, "P_required_kN": round(P_required_kN, 3),
            "P_allow_kN": res["P_allow_kN"],
            "utilization": round(P_required_kN / max(res["P_allow_kN"], 1e-9), 4),
            "pass": True, "candidate_count": len(cands)}


if __name__ == "__main__":
    print("catalog:", len(CATALOG), "angles:", sum(1 for p in CATALOG if "angle" in p["family"]),
          "channels:", sum(1 for p in CATALOG if p["family"] == "channel"),
          "flats:", sum(1 for p in CATALOG if p["family"] == "flat_bar"))
    print("pipe rows:", len(PIPE_TABLE), "sizes:", len(_PIPE_T_SPECS))
    s = section_with_plate(CATALOG_BY_NAME["L100x75x10"], 600.0, 12.0)
    print("L100x75x10 w/ 600x12 plate:", {k: s[k] for k in ["A_net_cm2", "A_eff_cm2", "z_na_cm", "I_cm4", "W_min_cm3", "W_flange_cm3", "W_plate_cm3", "a_web_cm2", "W_rolled_allow_cm3"]})
    print("pipe 89x6 @2.0m:", pipe_allowable_load_kN(89, 6, 2.0))
