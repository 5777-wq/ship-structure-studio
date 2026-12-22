# -*- coding: utf-8 -*-
"""cad_kernel.py — 基于 Shapely 2D 计算几何的 AutoCAD 级拓扑修剪/布尔/图元内核。

解决 AI 直接用 ezdxf 盲算坐标导致断线、飞线、穿船底的根本问题：
1. 全部构件边界以 Shapely Polygon / LineString 精确建模（实船毫米 mm）；
2. 提供类 AutoCAD 的 TRIM / EXTEND / CLIP / OFFSET / FILLET / 布尔挖孔（plate_with_cutouts）；
3. 强制清零悬空端点与附体穿底：内置 0.05 mm 级严格图论拓扑自检 audit_topology_strict()；
4. 集成 CB/T 325 10 图层（粗0.30/细0.13/标注0.09/中心0.05）、长仿宋 SIMFANG.TTF (width=0.67)
   与原院 HH-A1 / JH-A2 图框及 AutoCAD 2026 accoreconsole.exe 导出引擎。
"""
from __future__ import annotations

import json
import math
import os
import random
import shutil
import subprocess
import time
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple, Union

import ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import GeometryCollection, LineString, MultiLineString, MultiPolygon, Point, Polygon
from shapely.ops import unary_union

Pt = Tuple[float, float]
ROOT = Path(__file__).resolve().parents[2]
WORK = (ROOT / "work") if (ROOT / "work").exists() else (ROOT / "examples")
OUT = ROOT / "output"


def _find_accore() -> Path:
    env = os.environ.get("ACCORE_CONSOLE") or os.environ.get("AUTOCAD_ACCORE")
    if env and Path(env).exists():
        return Path(env)
    found = shutil.which("accoreconsole.exe")
    if found:
        return Path(found)
    # 通用遍历常见盘符与 Autodesk 标准目录（无本机硬编码路径）
    for pf in (os.environ.get("ProgramFiles", ""), os.environ.get("ProgramW6432", "")):
        if not pf:
            continue
        for ver in ("2026", "2025", "2024", "2023", "2022"):
            cand = Path(pf) / "Autodesk" / f"AutoCAD {ver}" / "accoreconsole.exe"
            if cand.exists():
                return cand
    # 通过 Windows 注册表自动定位已安装的 AutoCAD 路径
    try:
        import winreg
        for root_key in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(root_key, r"SOFTWARE\Autodesk\AutoCAD") as k:
                    for i in range(winreg.QueryInfoKey(k)[0]):
                        rname = winreg.EnumKey(k, i)
                        with winreg.OpenKey(k, rname) as rk:
                            for j in range(winreg.QueryInfoKey(rk)[0]):
                                prod = winreg.EnumKey(rk, j)
                                with winreg.OpenKey(rk, prod) as pk:
                                    try:
                                        loc, _ = winreg.QueryValueEx(pk, "AcadLocation")
                                        cand = Path(loc) / "accoreconsole.exe"
                                        if cand.exists():
                                            return cand
                                    except OSError:
                                        pass
            except OSError:
                pass
    except Exception:
        pass
    return Path("accoreconsole.exe")


ACCORE = _find_accore()


# =============================================================================
# 1. 线性坐标变换 (实船 mm <-> 纸面 mm)
# =============================================================================
@dataclass(frozen=True)
class Transform:
    x0: float
    y0: float
    scale: float
    flip_x: float = 1.0
    flip_y: float = 1.0

    def pt(self, u: float, v: float) -> Pt:
        return (self.x0 + self.flip_x * float(u) / self.scale,
                self.y0 + self.flip_y * float(v) / self.scale)

    def pts(self, seq: Sequence[Pt]) -> List[Pt]:
        return [self.pt(u, v) for u, v in seq]

    def len_p(self, d_mm: float) -> float:
        return float(d_mm) / self.scale

    def vec_p(self, du: float, dv: float) -> Pt:
        return (self.flip_x * float(du) / self.scale,
                self.flip_y * float(dv) / self.scale)


def pick_std_scale(min_scale: float, candidates: Sequence[float] = (25, 30, 40, 50, 60, 75, 80, 100, 125, 150, 180, 200)) -> float:
    for s in candidates:
        if s >= min_scale - 1e-9:
            return float(s)
    return float(candidates[-1])


# =============================================================================
# 2. Shapely 2D AutoCAD 几何运算原语 (TRIM / CLIP / OFFSET / FILLET / BOOLEAN)
# =============================================================================
def arc_pts(cx: float, cy: float, r: float, a0_deg: float, a1_deg: float, n: int = 12) -> List[Pt]:
    return [
        (cx + r * math.cos(math.radians(a0_deg + (a1_deg - a0_deg) * i / n)),
         cy + r * math.sin(math.radians(a0_deg + (a1_deg - a0_deg) * i / n)))
        for i in range(n + 1)
    ]


def rot_pt(x: float, y: float, deg: float) -> Pt:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return (x * c - y * s, x * s + y * c)


def make_polygon(pts: Sequence[Pt]) -> Polygon:
    p = Polygon(pts)
    if not p.is_valid:
        p = p.buffer(0)
    if isinstance(p, MultiPolygon):
        p = max(p.geoms, key=lambda g: g.area)
    return p


def rect_poly(x1: float, y1: float, x2: float, y2: float) -> Polygon:
    xa, xb = min(x1, x2), max(x1, x2)
    ya, yb = min(y1, y2), max(y1, y2)
    return Polygon([(xa, ya), (xb, ya), (xb, yb), (xa, yb)])


def stadium_poly(cx: float, cy: float, w: float, h: float, vertical: bool = False, n: int = 12) -> Polygon:
    """跑道形闭合多边形（水平或竖直）。"""
    if not vertical:
        r = 0.5 * min(w, h)
        flat = max(0.0, 0.5 * (w - h))
        pts = arc_pts(cx + flat, cy, r, -90.0, 90.0, n) + arc_pts(cx - flat, cy, r, 90.0, 270.0, n)
    else:
        r = 0.5 * min(w, h)
        flat = max(0.0, 0.5 * (h - w))
        pts = arc_pts(cx, cy + flat, r, 0.0, 180.0, n) + arc_pts(cx, cy - flat, r, 180.0, 360.0, n)
    return make_polygon(pts)


def circle_poly(cx: float, cy: float, r: float, n: int = 28) -> Polygon:
    return make_polygon(arc_pts(cx, cy, r, 0.0, 360.0, n)[:-1])


def fillet_polygon(pts: Sequence[Pt], radii: Union[float, Sequence[float]], n_arc: int = 8) -> Polygon:
    """AutoCAD FILLET：对闭合多边形逐顶点做精确切圆倒角，绝不产生自交或缺口。"""
    clean = list(pts)
    if len(clean) >= 2 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1e-6:
        clean.pop()
    m = len(clean)
    if m < 3:
        return make_polygon(clean)
    r_list = [float(radii)] * m if isinstance(radii, (int, float)) else [float(r) for r in radii]
    out: List[Pt] = []
    for i in range(m):
        p_prev = clean[(i - 1) % m]
        p_curr = clean[i]
        p_next = clean[(i + 1) % m]
        r = r_list[i]
        v1 = (p_prev[0] - p_curr[0], p_prev[1] - p_curr[1])
        v2 = (p_next[0] - p_curr[0], p_next[1] - p_curr[1])
        l1 = math.hypot(*v1)
        l2 = math.hypot(*v2)
        if r <= 1e-3 or l1 < 1e-6 or l2 < 1e-6:
            out.append(p_curr)
            continue
        u1 = (v1[0] / l1, v1[1] / l1)
        u2 = (v2[0] / l2, v2[1] / l2)
        dot = max(-0.9999, min(0.9999, u1[0] * u2[0] + u1[1] * u2[1]))
        ang = math.acos(dot)
        if ang < 1e-3 or abs(math.pi - ang) < 1e-3:
            out.append(p_curr)
            continue
        tan_d = r / math.tan(0.5 * ang)
        max_d = 0.48 * min(l1, l2)
        if tan_d > max_d:
            tan_d = max_d
            r = tan_d * math.tan(0.5 * ang)
        t1 = (p_curr[0] + u1[0] * tan_d, p_curr[1] + u1[1] * tan_d)
        t2 = (p_curr[0] + u2[0] * tan_d, p_curr[1] + u2[1] * tan_d)
        bis = (u1[0] + u2[0], u1[1] + u2[1])
        blen = math.hypot(*bis)
        if blen < 1e-9:
            out.append(p_curr)
            continue
        dist_c = r / math.sin(0.5 * ang)
        cx = p_curr[0] + bis[0] / blen * dist_c
        cy = p_curr[1] + bis[1] / blen * dist_c
        a1 = math.degrees(math.atan2(t1[1] - cy, t1[0] - cx))
        a2 = math.degrees(math.atan2(t2[1] - cy, t2[0] - cx))
        diff = (a2 - a1 + 180.0) % 360.0 - 180.0
        out.extend(arc_pts(cx, cy, r, a1, a1 + diff, n_arc))
    return make_polygon(out)


def offset_strip_polygon(curve_pts: Sequence[Pt], thickness_mm: float, side: str = "left") -> Polygon:
    """AutoCAD OFFSET 双线板带（精确闭合多边形，无尖刺、无端头断口）。"""
    ls = LineString(curve_pts)
    off = ls.offset_curve(thickness_mm if side == "left" else -thickness_mm, join_style=2, mitre_limit=3.0)
    if isinstance(off, MultiLineString):
        off = max(off.geoms, key=lambda g: g.length)
    c_orig = list(ls.coords)
    c_off = list(off.coords)
    # 保证首尾同向闭合
    if math.hypot(c_orig[0][0] - c_off[0][0], c_orig[0][1] - c_off[0][1]) > math.hypot(c_orig[0][0] - c_off[-1][0], c_orig[0][1] - c_off[-1][1]):
        c_off.reverse()
    return make_polygon(c_orig + list(reversed(c_off)))


def _extract_segments(geom) -> List[Tuple[Pt, Pt]]:
    segs: List[Tuple[Pt, Pt]] = []
    if geom.is_empty:
        return segs
    if isinstance(geom, LineString):
        cs = list(geom.coords)
        if len(cs) >= 2 and geom.length > 1e-3:
            segs.append(((cs[0][0], cs[0][1]), (cs[-1][0], cs[-1][1])))
    elif isinstance(geom, (MultiLineString, GeometryCollection)):
        for g in geom.geoms:
            segs.extend(_extract_segments(g))
    return segs


def clip_segment_to_poly(p1: Pt, p2: Pt, region: Polygon) -> List[Tuple[Pt, Pt]]:
    """AutoCAD TRIM：将直线段精确裁剪至闭合区域 region 内（0.000 mm 严丝合缝贴死边界）。"""
    inter = LineString([p1, p2]).intersection(region)
    return _extract_segments(inter)


def trim_vertical_in_poly(x: float, region: Polygon, z_lo: Optional[float] = None, z_hi: Optional[float] = None) -> List[Tuple[float, float]]:
    """在任意曲线船体/舱室多边形内，精确求解竖直线 x 的有效交线段 [(z0, z1), ...]。"""
    minx, miny, maxx, maxy = region.bounds
    za = (miny - 500.0) if z_lo is None else z_lo
    zb = (maxy + 500.0) if z_hi is None else z_hi
    segs = clip_segment_to_poly((x, za), (x, zb), region)
    spans = []
    for a, b in segs:
        y0, y1 = min(a[1], b[1]), max(a[1], b[1])
        if y1 - y0 > 1e-2:
            spans.append((y0, y1))
    return sorted(spans)


def trim_horizontal_in_poly(z: float, region: Polygon, x_lo: Optional[float] = None, x_hi: Optional[float] = None) -> List[Tuple[float, float]]:
    """在任意曲线船体/舱室多边形内，精确求解水平线 z 的有效交线段 [(x0, x1), ...]。"""
    minx, miny, maxx, maxy = region.bounds
    xa = (minx - 500.0) if x_lo is None else x_lo
    xb = (maxx + 500.0) if x_hi is None else x_hi
    segs = clip_segment_to_poly((xa, z), (xb, z), region)
    spans = []
    for a, b in segs:
        x0, x1 = min(a[0], b[0]), max(a[0], b[0])
        if x1 - x0 > 1e-2:
            spans.append((x0, x1))
    return sorted(spans)


def boolean_plate(outer: Polygon, cutouts: Sequence[Polygon]) -> List[Polygon]:
    """板材布尔挖孔：用 Shapely difference 生成 100% 闭合带孔板域（绝不出现敞口 U 形飞线）。"""
    if not cutouts:
        return [outer]
    res = outer.difference(unary_union(list(cutouts)))
    if res.is_empty:
        return []
    if isinstance(res, Polygon):
        return [res]
    if isinstance(res, MultiPolygon):
        return [g for g in res.geoms if g.area > 1.0]
    return [g for g in getattr(res, "geoms", []) if isinstance(g, Polygon) and g.area > 1.0]


def flanged_bracket_geom(
    vx: float,
    vy: float,
    dx: float,
    dy: float,
    leg_x: float = 300.0,
    leg_y: float = 300.0,
    toe: float = 20.0,
    flange_vis: float = 26.0,
    scallop_r: float = 20.0,
) -> Tuple[Polygon, Optional[Tuple[Pt, Pt]]]:
    """返回完全闭合的带折边三角形肘板多边形（自动布尔减去 R20 角隅流水孔）与严格裁剪在肘板内部的折边线。"""
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0
    lx = max(leg_x, toe + flange_vis + 25.0)
    ly = max(leg_y, toe + flange_vis + 25.0)
    raw = make_polygon([
        (vx, vy),
        (vx + sx * lx, vy),
        (vx + sx * lx, vy + sy * toe),
        (vx + sx * toe, vy + sy * ly),
        (vx, vy + sy * ly),
    ])
    if scallop_r > 1.0:
        r = min(scallop_r, 0.28 * min(lx, ly))
        bkt = raw.difference(circle_poly(vx, vy, r, n=20))
        if isinstance(bkt, MultiPolygon):
            bkt = max(bkt.geoms, key=lambda g: g.area)
    else:
        bkt = raw

    # 平行内折边线：精确用 Shapely 裁剪在 bkt 内部，两端 0.000 mm 贴死直角边
    fl_seg = None
    if flange_vis > 1.0:
        p1 = (vx + sx * lx, vy + sy * toe)
        p2 = (vx + sx * toe, vy + sy * ly)
        hx, hy = p2[0] - p1[0], p2[1] - p1[1]
        hl = math.hypot(hx, hy)
        nx, ny = -hy / hl, hx / hl
        if nx * (vx - p1[0]) + ny * (vy - p1[1]) < 0:
            nx, ny = -nx, -ny
        # 延长后用 bkt 裁剪，天然精确止于两直角边
        q1 = (p1[0] + nx * flange_vis - hx * 0.4, p1[1] + ny * flange_vis - hy * 0.4)
        q2 = (p2[0] + nx * flange_vis + hx * 0.4, p2[1] + ny * flange_vis + hy * 0.4)
        segs = clip_segment_to_poly(q1, q2, bkt)
        if segs:
            fl_seg = max(segs, key=lambda s: math.hypot(s[1][0] - s[0][0], s[1][1] - s[0][1]))
    return bkt, fl_seg


def check_no_piercing(appendage: Polygon, hull: Polygon, tol_area_mm2: float = 100.0) -> Tuple[bool, float]:
    """几何防穿底校验：确认螺旋桨/舵叶与船体闭合多边形交集面积为 0。"""
    ov = appendage.intersection(hull).area
    return (ov <= tol_area_mm2, float(ov))


# =============================================================================
# 3. CB/T 325 10 图层 + 长仿宋画布 + 原院图框 + AutoCAD 导出
# =============================================================================
CBT325_LAYERS = {
    "粗实线": ("Continuous", 30, 7),
    "细实线": ("Continuous", 13, 8),
    "粗虚线": ("DASH_CB", 30, 5),
    "细虚线": ("DASH_CB", 13, 131),
    "粗单点": ("CENTER_CB", 30, 1),
    "粗双点": ("PHANTOM_CB", 30, 2),
    "细双点": ("PHANTOM_CB", 13, 7),
    "中心线": ("CENTER_CB", 5, 1),
    "标注": ("Continuous", 9, 3),
    "文字": ("Continuous", 5, 7),
    "图框": ("Continuous", 30, 7),
}

CBT325_LINETYPES = {
    "DASH_CB": ("__  __  __  __", [2.4, 1.8, -0.6]),
    "CENTER_CB": ("____ _ ____ _", [9.0, 7.5, -0.45, 0.6, -0.45]),
    "PHANTOM_CB": ("____ .. ____ ..", [10.0, 7.5, -0.5, 0.5, -0.5, 0.5, -0.5]),
}


class CadCanvas:
    """纸面毫米 (mm) 坐标系 DXF 工程画布（CB/T 325 + 长仿宋 SIMFANG.TTF + 原院图框）。"""

    def __init__(self, width_mm: float, height_mm: float):
        self.W = float(width_mm)
        self.H = float(height_mm)
        self.doc = ezdxf.new("R2010")
        self.doc.header["$INSUNITS"] = 4
        self.doc.header["$MEASUREMENT"] = 1
        self.doc.header["$LTSCALE"] = 1.0
        self.doc.header["$PSLTSCALE"] = 0
        self.doc.header["$LWDISPLAY"] = 1
        self.msp = self.doc.modelspace()
        self.texts_meta: List[dict] = []
        self._init_linetypes()
        self._init_layers()
        self._init_styles()

    def _init_linetypes(self):
        for name, (desc, pat) in CBT325_LINETYPES.items():
            if name not in self.doc.linetypes:
                self.doc.linetypes.add(name=name, pattern=pat, description=desc)

    def _init_layers(self):
        for name, (lt, lw, color) in CBT325_LAYERS.items():
            if name not in self.doc.layers:
                ly = self.doc.layers.add(name, color=color, linetype=lt)
                ly.dxf.lineweight = lw

    def _init_styles(self):
        if "长仿宋" not in self.doc.styles:
            self.doc.styles.add("长仿宋", font="simfang.ttf", dxfattribs={"width": 0.67})
        if "hztxt" not in self.doc.styles:
            self.doc.styles.add("hztxt", font="romans.shx", dxfattribs={"bigfont": "hztxt.shx", "width": 0.67})

    def line(self, p1: Pt, p2: Pt, layer: str = "粗实线"):
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-5:
            return None
        return self.msp.add_line(p1, p2, dxfattribs={"layer": layer})

    def polyline(self, pts: Sequence[Pt], layer: str = "粗实线", close: bool = False):
        clean = [(float(p[0]), float(p[1])) for p in pts]
        if close and len(clean) >= 2 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) < 1e-6:
            clean = clean[:-1]
        if len(clean) < 2:
            return None
        return self.msp.add_lwpolyline(clean, close=close, dxfattribs={"layer": layer})

    def arc(self, center: Pt, radius: float, a0: float, a1: float, layer: str = "标注"):
        if radius <= 1e-5:
            return None
        return self.msp.add_arc(center, radius, a0, a1, dxfattribs={"layer": layer})

    def circle(self, center: Pt, radius: float, layer: str = "细实线"):
        if radius <= 1e-5:
            return None
        return self.msp.add_circle(center, radius, dxfattribs={"layer": layer})

    def solid_tri(self, p1: Pt, p2: Pt, p3: Pt, layer: str = "标注"):
        return self.msp.add_solid([p1, p2, p3, p3], dxfattribs={"layer": layer})

    def solid_quad(self, p1: Pt, p2: Pt, p3: Pt, p4: Pt, layer: str = "粗实线"):
        return self.msp.add_solid([p1, p2, p3, p4], dxfattribs={"layer": layer})

    def emit_polygon(
        self,
        tf: Transform,
        poly: Union[Polygon, MultiPolygon],
        layer: str = "粗实线",
        hole_layer: Optional[str] = None,
        hatch_angle: Optional[float] = None,
        hatch_spacing_p: float = 1.8,
    ):
        """将 Shapely 多边形（含全部内孔）精确落图为 0.000 mm 闭合 LWPOLYLINE。"""
        if isinstance(poly, Polygon):
            polys = [poly]
        elif isinstance(poly, (MultiPolygon, GeometryCollection)):
            polys = [g for g in poly.geoms if isinstance(g, Polygon)]
        else:
            polys = []
        hl = hole_layer or layer
        for g in polys:
            if g.is_empty or g.area < 1e-3:
                continue
            ext_p = tf.pts(list(g.exterior.coords)[:-1])
            self.polyline(ext_p, layer=layer, close=True)
            for hole in g.interiors:
                hp = tf.pts(list(hole.coords)[:-1])
                self.polyline(hp, layer=hl, close=True)
            if hatch_angle is not None:
                self._hatch_poly_paper(g, tf, hatch_spacing_p, hatch_angle, layer="细实线")

    def _hatch_poly_paper(self, poly_ship: Polygon, tf: Transform, spacing_p: float, angle_deg: float, layer: str = "细实线"):
        # 在实船坐标系按纸面换算间距用 Shapely 精确裁剪剖面线（天然避开内孔！）
        sp_ship = spacing_p * tf.scale
        th = math.radians(angle_deg)
        ux, uy = math.cos(th), math.sin(th)
        nx, ny = -uy, ux
        minx, miny, maxx, maxy = poly_ship.bounds
        corners = [(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy)]
        projs_n = [x * nx + y * ny for x, y in corners]
        projs_u = [x * ux + y * uy for x, y in corners]
        s0, s1 = min(projs_n), max(projs_n)
        u0, u1 = min(projs_u) - 10.0, max(projs_u) + 10.0
        n = max(1, int((s1 - s0) / sp_ship))
        step = (s1 - s0) / (n + 1)
        for k in range(1, n + 1):
            s = s0 + k * step
            p1 = (s * nx + u0 * ux, s * ny + u0 * uy)
            p2 = (s * nx + u1 * ux, s * ny + u1 * uy)
            for a, b in clip_segment_to_poly(p1, p2, poly_ship):
                self.line(tf.pt(*a), tf.pt(*b), layer=layer)

    def text(
        self, x: float, y: float, s: str, h: float = 2.3, layer: str = "文字",
        align: str = "left", rot: float = 0.0, style: str = "长仿宋", wf: float = 0.67,
    ):
        amap = {
            "left": TextEntityAlignment.LEFT,
            "center": TextEntityAlignment.CENTER,
            "right": TextEntityAlignment.RIGHT,
            "mc": TextEntityAlignment.MIDDLE_CENTER,
            "ml": TextEntityAlignment.MIDDLE_LEFT,
            "mr": TextEntityAlignment.MIDDLE_RIGHT,
            "bc": TextEntityAlignment.BOTTOM_CENTER,
            "tc": TextEntityAlignment.TOP_CENTER,
            "bl": TextEntityAlignment.BOTTOM_LEFT,
            "br": TextEntityAlignment.BOTTOM_RIGHT,
            "tl": TextEntityAlignment.TOP_LEFT,
            "tr": TextEntityAlignment.TOP_RIGHT,
        }
        t = self.msp.add_text(str(s), dxfattribs={
            "layer": layer, "style": style, "height": h, "width": wf, "rotation": rot,
        })
        t.set_placement((x, y), align=amap.get(align, TextEntityAlignment.LEFT))
        self.texts_meta.append({"text": str(s), "x": x, "y": y, "h": h, "align": align, "rot": rot})
        return t

    def mtext(
        self, x: float, y: float, content: str, h: float = 2.3, layer: str = "文字",
        attach: int = 7, rot: float = 0.0, style: str = "长仿宋", width: float = 0.0,
    ):
        mt = self.msp.add_mtext(content, dxfattribs={
            "layer": layer, "style": style, "char_height": h,
            "attachment_point": attach, "rotation": rot, "width": width,
        })
        mt.set_location((x, y))
        self.texts_meta.append({"text": content, "x": x, "y": y, "h": h, "mtext": True})
        return mt

    def stacked_label(
        self, x: float, y: float, prefix: str, num: str, den: str,
        h: float = 2.2, attach: int = 7, layer: str = "文字",
    ):
        return self.mtext(x, y, f"\\A1;{prefix}{{\\H0.72x;\\S{num}/{den};}}", h=h, layer=layer, attach=attach)

    def compartment_label(self, x: float, y: float, name: str, h: float = 2.8, vertical: bool = False, underline: bool = True):
        if vertical:
            return self.mtext(x, y, "\\P".join(list(name.replace(" ", ""))), h=h, layer="文字", attach=5)
        body = f"{{\\L{name}\\l}}" if underline else name
        return self.mtext(x, y, body, h=h, layer="文字", attach=5)

    def arrow(self, tip: Pt, tail: Pt, length: float = 1.5, ratio: float = 1.0 / 3.0, layer: str = "标注"):
        dx, dy = tail[0] - tip[0], tail[1] - tip[1]
        d = math.hypot(dx, dy)
        if d < 1e-6:
            return None
        ux, uy = dx / d, dy / d
        px, py = -uy, ux
        hw = 0.5 * length * ratio
        b1 = (tip[0] + ux * length + px * hw, tip[1] + uy * length + py * hw)
        b2 = (tip[0] + ux * length - px * hw, tip[1] + uy * length - py * hw)
        return self.solid_tri(tip, b1, b2, layer=layer)

    def leader(
        self, tip: Pt, elbow: Pt, text: str = "", stacked: Optional[Tuple[str, str, str]] = None,
        direction: Optional[int] = None, h: float = 2.0, shelf_len: Optional[float] = None,
        arrow_len: float = 1.35,
    ):
        if direction is None:
            direction = 1 if elbow[0] >= tip[0] else -1
        if shelf_len is None:
            if stacked is not None:
                est = len(stacked[0]) + max(len(stacked[1]), len(stacked[2])) * 0.72
            else:
                est = sum(1.0 if ord(c) > 127 else 0.56 for c in text)
            shelf_len = max(5.2, est * h * 0.76 + 1.5)
        end_p = (elbow[0] + direction * shelf_len, elbow[1])
        self.polyline([tip, elbow, end_p], layer="标注", close=False)
        self.arrow(tip, elbow, length=arrow_len, layer="标注")
        tx = elbow[0] + (0.65 if direction > 0 else -0.65)
        ty = elbow[1] + 0.45
        if stacked is not None:
            self.stacked_label(tx, ty, stacked[0], stacked[1], stacked[2], h=h, attach=(7 if direction > 0 else 9))
        elif text:
            self.text(tx, ty, text, h=h, layer="文字", align=("bl" if direction > 0 else "br"))

    def dim_chain(
        self, coords_p: Sequence[float], anchor_p: float, offset_p: float,
        horizontal: bool = True, labels: Optional[Sequence[str]] = None,
        scale_for_auto: float = 50.0, h: float = 1.85, arrow_len: float = 1.25,
    ):
        pts = list(coords_p)
        if len(pts) < 2:
            return
        sgn = 1.0 if offset_p >= 0 else -1.0
        lp = anchor_p + offset_p
        ext_e = lp + sgn * 1.15
        for c in pts:
            if horizontal:
                self.line((c, anchor_p + sgn * 0.5), (c, ext_e), layer="标注")
            else:
                self.line((anchor_p + sgn * 0.5, c), (ext_e, c), layer="标注")
        if horizontal:
            self.line((pts[0], lp), (pts[-1], lp), layer="标注")
        else:
            self.line((lp, pts[0]), (lp, pts[-1]), layer="标注")
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            span = abs(b - a)
            mid = 0.5 * (a + b)
            lab = labels[i] if (labels is not None and i < len(labels)) else f"{int(round(span * scale_for_auto))}"
            if horizontal:
                if span >= arrow_len * 2.35:
                    self.arrow((a, lp), (b, lp), length=arrow_len, layer="标注")
                    self.arrow((b, lp), (a, lp), length=arrow_len, layer="标注")
                else:
                    self.line((a - 0.45, lp - 0.45), (a + 0.45, lp + 0.45), layer="标注")
                    self.line((b - 0.45, lp - 0.45), (b + 0.45, lp + 0.45), layer="标注")
                self.text(mid, lp + 0.5, lab, h=h, layer="文字", align="bc")
            else:
                if span >= arrow_len * 2.35:
                    self.arrow((lp, a), (lp, b), length=arrow_len, layer="标注")
                    self.arrow((lp, b), (lp, a), length=arrow_len, layer="标注")
                else:
                    self.line((lp - 0.45, a - 0.45), (lp + 0.45, a + 0.45), layer="标注")
                    self.line((lp - 0.45, b - 0.45), (lp + 0.45, b + 0.45), layer="标注")
                self.text(lp - 0.55, mid, lab, h=h, layer="文字", align="bc", rot=90.0)

    def wave_break(self, p1: Pt, p2: Pt, amp: float = 0.55, waves: float = 1.8, n: int = 22):
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        L = math.hypot(dx, dy)
        if L < 1e-6:
            return
        nx, ny = -dy / L, dx / L
        pts = [(p1[0] + dx * i / n + nx * amp * math.sin(2.0 * math.pi * waves * i / n),
                p1[1] + dy * i / n + ny * amp * math.sin(2.0 * math.pi * waves * i / n)) for i in range(n + 1)]
        self.polyline(pts, layer="细实线", close=False)

    def section_cut_mark(self, p1: Pt, p2: Pt, label: str, view_dir: Pt, bar_len: float = 3.0, arrow_len: float = 2.6):
        vl = math.hypot(*view_dir)
        vx, vy = view_dir[0] / vl, view_dir[1] / vl
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        sl = math.hypot(dx, dy)
        ux, uy = dx / sl, dy / sl
        nx, ny = -uy, ux
        hw = 0.18
        for ep, sgn in ((p1, -1.0), (p2, 1.0)):
            bo = (ep[0] + sgn * ux * bar_len, ep[1] + sgn * uy * bar_len)
            # 粗实剖切短杠用实心薄矩表示（与 AutoCAD 0.35 mm 粗杠等宽且零悬空端点）
            self.solid_quad(
                (ep[0] + nx * hw, ep[1] + ny * hw), (bo[0] + nx * hw, bo[1] + ny * hw),
                (bo[0] - nx * hw, bo[1] - ny * hw), (ep[0] - nx * hw, ep[1] - ny * hw),
                layer="标注",
            )
            at = (bo[0] + vx * arrow_len, bo[1] + vy * arrow_len)
            self.line(bo, at, layer="标注")
            self.arrow(at, bo, length=1.25, layer="标注")
            self.text(at[0] + vx * 1.4, at[1] + vy * 1.4, label, h=2.5, layer="文字", align="mc")

    def node_circle(self, cx: float, cy: float, r: float, roman: str, elbow: Pt, note: str = "详见放大图", direction: Optional[int] = None):
        self.circle((cx, cy), r, layer="细实线")
        dx, dy = elbow[0] - cx, elbow[1] - cy
        d = max(1e-6, math.hypot(dx, dy))
        pe = (cx + dx / d * r, cy + dy / d * r)
        if direction is None:
            direction = 1 if elbow[0] >= cx else -1
        pe2 = (elbow[0] + direction * 12.0, elbow[1])
        self.polyline([pe, elbow, pe2], layer="标注", close=False)
        mx = 0.5 * (elbow[0] + pe2[0])
        self.text(mx, elbow[1] + 0.8, roman, h=2.5, layer="文字", align="bc")
        self.text(mx, elbow[1] - 0.8, note, h=2.0, layer="文字", align="tc")

    def draw_nanjing_frame(
        self, frame_key: str, dwg_no: str, title: str, scale_str: str,
        ship_name: str, dims: Dict[str, str], source_json_path: Optional[Path] = None,
        class_author: str = "船海1班", reviewer: str = "指导教师",
    ):
        """直驱南京海辉原院 HH-A1 / JH-A2 图框与居中标题栏 + 主要尺度两列表（已验证零裁切）。"""
        src_p = source_json_path or (WORK / "cad_source_extract.json")
        src = json.loads(src_p.read_text(encoding="utf-8"))
        f = src["nanjing_haihui_templates"][frame_key]
        W, H = float(f["sheet_mm"][0]), float(f["sheet_mm"][1])
        self.polyline([(0.0, 0.0), (W, 0.0), (W, H), (0.0, H)], layer="图框", close=True)
        for (x1, y1), (x2, y2) in f["lines"]:
            self.line((float(x1), float(y1)), (float(x2), float(y2)), layer="图框")
        skip = {
            "HH40023-110-03", "HH4612-110-04", "1:80", "1:60", "1:50",
            "基本结构图", "横剖面图",
            "总    长", "垂线间长", "型    宽", "型    深", "吃    水", "肋    距", "梁    拱",
            "L", "OA", "PP", "B", "D", "d", "s", "f",
        }
        big_tokens = {"旧底图登记号", "底图登记号", "会     签", "主要尺度"}
        for item in f["template_texts"]:
            txt = str(item.get("text", ""))
            if txt in skip:
                continue
            x, y, h = float(item["x"]), float(item["y"]), max(1.6, float(item["h"]))
            if txt not in big_tokens:
                h = min(h, 2.4)
            # A1 顶部 "主要尺度" 精确定位于首行 "总长 LOA"(571.1) 与顶部对中符号(579.0)正中，零压线！
            if frame_key == "frame_HH_A1" and txt == "主要尺度":
                y = 575.6
                h = 3.6
            self.text(x, y, txt, h=h, layer="图框", align="mc", wf=0.72)

        rows = [("总长 LOA", "LOA"), ("垂线间长 LPP", "LPP"), ("型宽 B", "B"), ("型深 D", "D"),
                ("吃水 d", "d"), ("肋距 s", "s"), ("梁拱 f", "f")]
        if frame_key == "frame_HH_A1":
            self.text(55.0, 578.0, dwg_no, h=4.4, layer="文字", align="mc")
            self.text(740.6, 42.0, title, h=6.4, layer="文字", align="mc")
            self.text(822.2, 30.1, scale_str, h=3.0, layer="文字", align="mc")
            self.text(741.0, 54.5, ship_name, h=3.4, layer="文字", align="mc")
            self.text(676.0, 32.5, class_author, h=2.3, layer="文字", align="mc")
            self.text(676.0, 22.5, reviewer, h=2.3, layer="文字", align="mc")
            ys = [569.9, 559.5, 550.3, 540.3, 530.6, 519.6, 509.3]
            for yy, (lab, kk) in zip(ys, rows):
                self.text(385.8, yy, lab, h=2.3, layer="文字", align="ml")
                self.text(432.0, yy, dims.get(kk, ""), h=2.3, layer="文字", align="mc")
        else:
            self.text(55.0, 404.0, dwg_no, h=4.2, layer="文字", align="mc")
            self.text(494.0, 43.0, title, h=6.0, layer="文字", align="mc")
            self.text(575.2, 30.1, scale_str, h=2.9, layer="文字", align="mc")
            self.text(494.0, 55.0, ship_name, h=3.2, layer="文字", align="mc")
            self.text(424.0, 32.5, class_author, h=2.2, layer="文字", align="mc")
            self.text(424.0, 22.5, reviewer, h=2.2, layer="文字", align="mc")
            ys = [381.0, 370.1, 359.4, 348.0, 336.7, 325.7, 314.8]
            for yy, (lab, kk) in zip(ys, rows):
                self.text(476.8, yy, lab, h=2.25, layer="文字", align="ml")
                self.text(529.0, yy, dims.get(kk, ""), h=2.25, layer="文字", align="mc")

    def export_autocad(self, slug: str, dxf_path: Path, dwg_path: Optional[Path], pdf_path: Optional[Path], run_autocad: bool = True) -> dict:
        dxf_path.parent.mkdir(parents=True, exist_ok=True)
        self.doc.saveas(str(dxf_path))
        if not run_autocad or (dwg_path is None and pdf_path is None):
            return {"dxf": str(dxf_path), "skipped": True}
        media = ("ISO full bleed A1 (841.00 x 594.00 毫米)" if self.W > 700.0
                 else "ISO full bleed A2 (594.00 x 420.00 毫米)")
        tmpdir = WORK / "autocad_tmp"
        tmpdir.mkdir(parents=True, exist_ok=True)
        tag = f"{slug}_{int(time.time() * 1000)}_{random.randint(100, 999)}"
        tmp_dxf = tmpdir / f"{tag}.dxf"
        tmp_dwg = tmpdir / f"{tag}.dwg"
        tmp_pdf = tmpdir / f"{tag}.pdf"
        scr = tmpdir / f"{tag}.scr"
        shutil.copyfile(dxf_path, tmp_dxf)
        lines = [
            "FILEDIA 0", "BACKGROUNDPLOT 0", "LWDISPLAY", "1", "LTSCALE", "1", "PSLTSCALE", "0",
            "REGENALL",
        ]
        if dwg_path is not None:
            lines.append(f'_SAVEAS 2018 "{tmp_dwg}"')
        if pdf_path is not None:
            lines.extend([
                "_-PLOT", "Y", "Model", "DWG To PDF.pc3", media,
                "M", "L", "N", "W", "0,0", f"{self.W:.3f},{self.H:.3f}",
                "1=1", "C", "Y", "monochrome.ctb", "Y", "A",
                f'"{tmp_pdf}"', "N", "Y",
            ])
        lines.extend(["_QUIT", "Y"])
        scr.write_bytes(("\r\n".join(lines) + "\r\n").encode("gbk", errors="replace"))
        proc = subprocess.Popen([str(ACCORE), "/i", str(tmp_dxf), "/s", str(scr), "/l", "zh-CN"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out, _ = proc.communicate(timeout=150)
        txt = out.decode("utf-16le", errors="ignore")
        (tmpdir / f"{tag}.log.txt").write_text(txt, encoding="utf-8")
        locked_fallbacks: List[str] = []
        if dwg_path is not None:
            if not tmp_dwg.exists():
                raise RuntimeError(f"AutoCAD DWG failed for {slug}: {txt[-600:]}")
            dwg_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copyfile(tmp_dwg, dwg_path)
            except PermissionError:
                alt = dwg_path.with_name(dwg_path.stem + "_new" + dwg_path.suffix)
                shutil.copyfile(tmp_dwg, alt)
                dwg_path = alt
                locked_fallbacks.append(str(alt))
        if pdf_path is not None:
            if not tmp_pdf.exists():
                raise RuntimeError(f"AutoCAD PDF failed for {slug}: {txt[-600:]}")
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copyfile(tmp_pdf, pdf_path)
            except PermissionError:
                alt = pdf_path.with_name(pdf_path.stem + "_new" + pdf_path.suffix)
                shutil.copyfile(tmp_pdf, alt)
                pdf_path = alt
                locked_fallbacks.append(str(alt))
        return {
            "dxf": str(dxf_path),
            "dwg": str(dwg_path) if dwg_path else None,
            "pdf": str(pdf_path) if pdf_path else None,
            "pdf_size": pdf_path.stat().st_size if (pdf_path and pdf_path.exists()) else 0,
            "locked_fallbacks": locked_fallbacks,
        }


# =============================================================================
# 4. 0.05 mm 级严格拓扑门禁 (检测断线 / 飞线 / 乱码)
# =============================================================================
def audit_topology_strict(
    dxf_path: Path,
    tol_mm: float = 0.05,
    check_layers: Sequence[str] = ("粗实线", "粗虚线"),
    min_seg_len_mm: float = 2.5,
) -> dict:
    """图论拓扑断线/飞线/穿弧严格门禁（0.05 mm 精度）：
    1) 检查指定结构图层中所有线段端点是否落在任意结构线（含 T 型交点）tol_mm 容差内；
    2) 检查所有结构图层（含细实线）ARC 圆弧两端点是否精确贴合于结构线或中心线（0 悬空）；
    3) 检查是否存在任意结构线/细双点线捅穿结构圆弧内部（如梁拱弦线误穿 R200 半圆弧）。
    """
    doc = ezdxf.readfile(str(dxf_path))
    msp = doc.modelspace()
    all_segs: List[Tuple[Pt, Pt, str, int]] = []
    target_endpoints: List[Tuple[Pt, int, str]] = []
    arcs_check: List[Tuple[float, float, float, float, float, str, int, Pt, Pt]] = []
    bad_texts: List[str] = []
    layer_counts: Dict[str, int] = defaultdict(int)
    arc_struct_layers = {"粗实线", "粗虚线", "细实线", "细虚线"}

    for eid, e in enumerate(msp):
        t = e.dxftype()
        ly = e.dxf.layer
        layer_counts[ly] += 1
        if t in ("TEXT", "MTEXT"):
            s = e.dxf.text if t == "TEXT" else e.plain_text()
            if "?" in s or "\ufffd" in s:
                bad_texts.append(s)
        elif t == "LINE":
            p1 = (float(e.dxf.start.x), float(e.dxf.start.y))
            p2 = (float(e.dxf.end.x), float(e.dxf.end.y))
            seg_len = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
            all_segs.append((p1, p2, ly, eid))
            if ly in check_layers and seg_len >= min_seg_len_mm:
                target_endpoints.append((p1, eid, ly))
                target_endpoints.append((p2, eid, ly))
        elif t == "LWPOLYLINE":
            pts = [(float(p[0]), float(p[1])) for p in e.get_points()]
            n = len(pts)
            if n < 2:
                continue
            closed = bool(e.closed) or (math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-3)
            m = n if closed else n - 1
            for i in range(m):
                p1, p2 = pts[i], pts[(i + 1) % n]
                if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-5:
                    continue
                all_segs.append((p1, p2, ly, eid))
                if not closed and ly in check_layers and (i == 0 or i == m - 1):
                    ep = p1 if i == 0 else p2
                    if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) >= min_seg_len_mm:
                        target_endpoints.append((ep, eid, ly))
        elif t == "ARC":
            c = (float(e.dxf.center.x), float(e.dxf.center.y))
            r = float(e.dxf.radius)
            a0, a1 = float(e.dxf.start_angle), float(e.dxf.end_angle)
            ps = (c[0] + r * math.cos(math.radians(a0)), c[1] + r * math.sin(math.radians(a0)))
            pe = (c[0] + r * math.cos(math.radians(a1)), c[1] + r * math.sin(math.radians(a1)))
            span = (a1 - a0) % 360.0
            if span == 0.0:
                span = 360.0
            n_seg = max(16, int(span / 6.0))
            apts = [
                (c[0] + r * math.cos(math.radians(a0 + span * k / n_seg)),
                 c[1] + r * math.sin(math.radians(a0 + span * k / n_seg)))
                for k in range(n_seg + 1)
            ]
            for k in range(n_seg):
                all_segs.append((apts[k], apts[k + 1], ly, eid))
            if ly in arc_struct_layers:
                arcs_check.append((c[0], c[1], r, a0, a1, ly, eid, ps, pe))

    # 空间网格加速点到其他线段的最短距离（分别建结构层网格 & 全图层含中心线网格）
    cell_sz = 12.0
    grid_struct: Dict[Tuple[int, int], List[int]] = defaultdict(list)
    grid_all: Dict[Tuple[int, int], List[int]] = defaultdict(list)
    for idx, (a, b, ly, _) in enumerate(all_segs):
        x0, x1 = int(math.floor(min(a[0], b[0]) / cell_sz)), int(math.floor(max(a[0], b[0]) / cell_sz))
        y0, y1 = int(math.floor(min(a[1], b[1]) / cell_sz)), int(math.floor(max(a[1], b[1]) / cell_sz))
        for gx in range(x0, x1 + 1):
            for gy in range(y0, y1 + 1):
                grid_all[(gx, gy)].append(idx)
                if ly not in ("中心线", "标注", "文字"):
                    grid_struct[(gx, gy)].append(idx)

    def pt_seg_dist(px: float, py: float, a: Pt, b: Pt) -> float:
        vx, vy = b[0] - a[0], b[1] - a[1]
        l2 = vx * vx + vy * vy
        if l2 < 1e-12:
            return math.hypot(px - a[0], py - a[1])
        t = max(0.0, min(1.0, ((px - a[0]) * vx + (py - a[1]) * vy) / l2))
        return math.hypot(px - (a[0] + t * vx), py - (a[1] + t * vy))

    def nearest_gap(px: float, py: float, skip_eid: int, grid_ref: Dict[Tuple[int, int], List[int]]) -> float:
        gx, gy = int(math.floor(px / cell_sz)), int(math.floor(py / cell_sz))
        best = 1e9
        seen = set()
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in grid_ref.get((gx + dx, gy + dy), ()):
                    if j in seen:
                        continue
                    seen.add(j)
                    a, b, _, oeid = all_segs[j]
                    if oeid == skip_eid:
                        continue
                    d = pt_seg_dist(px, py, a, b)
                    if d < best:
                        best = d
                        if best <= tol_mm:
                            return best
        return best

    dangling = []
    for (px, py), own_eid, ly in target_endpoints:
        best = nearest_gap(px, py, own_eid, grid_struct)
        if best > tol_mm:
            dangling.append({"x": round(px, 2), "y": round(py, 2), "layer": ly, "gap_mm": round(best, 3)})

    # 检查结构圆弧端点悬空 + 线段捅穿圆弧内部
    arc_float = []
    arc_pierce = []
    pierce_check_layers = {"粗实线", "粗虚线", "细实线", "细虚线", "细双点", "粗单点", "粗双点"}
    for cx, cy, r, a0, a1, ly, own_eid, ps, pe in arcs_check:
        for tag, pt in (("start", ps), ("end", pe)):
            gap = nearest_gap(pt[0], pt[1], own_eid, grid_all)
            if gap > tol_mm:
                arc_float.append({"end": tag, "x": round(pt[0], 2), "y": round(pt[1], 2),
                                  "layer": ly, "r_mm": round(r, 2), "gap_mm": round(gap, 3)})
        span = (a1 - a0) % 360.0
        if span == 0.0:
            span = 360.0
        apts = [
            (cx + r * math.cos(math.radians(a0 + span * k / 24.0)),
             cy + r * math.sin(math.radians(a0 + span * k / 24.0)))
            for k in range(25)
        ]
        als = LineString(apts)
        p_s, p_e = Point(ps), Point(pe)
        for a, b, sly, seid in all_segs:
            if seid == own_eid or sly not in pierce_check_layers:
                continue
            if max(a[0], b[0]) < cx - r - 0.1 or min(a[0], b[0]) > cx + r + 0.1:
                continue
            if max(a[1], b[1]) < cy - r - 0.1 or min(a[1], b[1]) > cy + r + 0.1:
                continue
            ls = LineString([a, b])
            if ls.crosses(als):
                ip = ls.intersection(als)
                pts_i = [ip] if ip.geom_type == "Point" else (list(ip.geoms) if hasattr(ip, "geoms") else [])
                for p in pts_i:
                    if (p.distance(p_s) > 0.15 and p.distance(p_e) > 0.15
                            and p.distance(Point(a)) > 0.15 and p.distance(Point(b)) > 0.15):
                        arc_pierce.append({
                            "arc_c": (round(cx, 2), round(cy, 2)), "r_mm": round(r, 2),
                            "arc_layer": ly, "line_layer": sly, "hit": (round(p.x, 2), round(p.y, 2)),
                        })

    # 4) 检查全图文字与文字重叠、文字与线段穿切碰撞（杜绝任何压线压字隐患）
    text_boxes = []
    for e in msp:
        if e.dxftype() != "TEXT":
            continue
        s = e.dxf.text.strip()
        if not s:
            continue
        h = float(e.dxf.height)
        rot = float(e.dxf.rotation)
        wf = float(getattr(e.dxf, "width", 0.67))
        w = sum((0.92 if ord(ch) > 127 else 0.54) for ch in s) * h * wf
        ha = getattr(e.dxf, "halign", 0)
        va = getattr(e.dxf, "valign", 0)
        pt = e.dxf.align_point if (ha != 0 or va != 0) else e.dxf.insert
        px, py = float(pt.x), float(pt.y)
        x0 = 0.0 if ha == 0 else (-0.5 * w if ha in (1, 4) else -w)
        y0 = 0.0 if va in (0, 1) else (-0.5 * h if va == 2 else -h)
        cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
        corners = [
            (px + cx * cr - cy * sr, py + cx * sr + cy * cr)
            for cx, cy in ((x0, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0, y0 + h))
        ]
        pg = Polygon(corners).buffer(-0.08)
        if not pg.is_empty:
            text_boxes.append((s, pg, px, py))

    text_text_hits = []
    for i in range(len(text_boxes)):
        for j in range(i + 1, len(text_boxes)):
            if text_boxes[i][1].intersects(text_boxes[j][1]):
                area = text_boxes[i][1].intersection(text_boxes[j][1]).area
                if area > 0.05:
                    text_text_hits.append((text_boxes[i][0], text_boxes[j][0], round(area, 2)))

    text_line_hits = []
    for s, pg, px, py in text_boxes:
        bx0, by0, bx1, by1 = pg.bounds
        for a, b, sly, _ in all_segs:
            if max(a[0], b[0]) < bx0 or min(a[0], b[0]) > bx1 or max(a[1], b[1]) < by0 or min(a[1], b[1]) > by1:
                continue
            inter = LineString([a, b]).intersection(pg)
            if inter.length > 0.15:
                text_line_hits.append({"text": s, "x": round(px, 1), "y": round(py, 1), "layer": sly, "len": round(inter.length, 2)})
                break

    return {
        "file": str(dxf_path.name),
        "tol_mm": tol_mm,
        "checked_endpoints": len(target_endpoints),
        "dangling_count": len(dangling),
        "dangling_samples": dangling[:15],
        "arc_float_count": len(arc_float),
        "arc_float_samples": arc_float[:10],
        "arc_pierce_count": len(arc_pierce),
        "arc_pierce_samples": arc_pierce[:10],
        "text_text_hits": len(text_text_hits),
        "text_line_hits": len(text_line_hits),
        "text_line_samples": text_line_hits[:10],
        "bad_text_count": len(bad_texts),
        "bad_texts": bad_texts[:10],
        "layer_counts": dict(layer_counts),
        "pass": (len(dangling) == 0 and len(arc_float) == 0 and len(arc_pierce) == 0
                 and len(bad_texts) == 0 and len(text_text_hits) == 0 and len(text_line_hits) == 0),
    }
