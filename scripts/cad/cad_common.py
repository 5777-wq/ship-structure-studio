# -*- coding: utf-8 -*-
"""M3-V2 公共 CAD 后端：10 个原院图层/清晰线型、原院 HH-A1 / JH-A2 图框回填、
纸面 mm（左下角原点、Y 向上）与 1:1 真实坐标映射、手工尺寸标注（零 DIMENSION）、
双线板壁/截面线/波浪线辅助，以及 AutoCAD 2026 accoreconsole 无头 DWG/矢量 PDF 导出。"""
from __future__ import annotations

import json
import math
import os
import random
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

import ezdxf
from ezdxf.enums import TextEntityAlignment

PKG_ROOT = Path(__file__).resolve().parents[2]
ROOT = PKG_ROOT  # compatibility alias


def _resolve_accore() -> Path:
    """Portable locator for AutoCAD accoreconsole (env ACCORE_CONSOLE / PATH / ProgramFiles)."""
    env = os.environ.get("ACCORE_CONSOLE")
    if env:
        return Path(env)
    found = shutil.which("accoreconsole")
    if found:
        return Path(found)
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)")):
        if base:
            hits = sorted(Path(base).glob("Autodesk/AutoCAD 20*/accoreconsole.exe"))
            if hits:
                return hits[-1]
    return Path("accoreconsole")


SPEC_PATH = PKG_ROOT / "examples" / "ndh282_spec.json"
OUT = Path.cwd() / "studio_out"
WORK = OUT / "_work"
SRC_PATH = PKG_ROOT / "examples" / "cad_source_extract.json"
DET_PATH = PKG_ROOT / "examples" / "cad_template_details_exact.json"
ACCORE = _resolve_accore()
NO_AUTOCAD = False
SHEET = json.load(open(SRC_PATH, encoding="utf-8"))
HULL = SHEET["ndh282_hull"]
TPL = SHEET["nanjing_haihui_templates"]


def configure(spec=None, out_dir=None, cad_source=None, cad_details=None, no_autocad=False):
    """按命令行/调用方参数重定向契约、CAD 真源与输出目录（可移植封装关键）。"""
    global SPEC_PATH, OUT, WORK, SRC_PATH, DET_PATH, ACCORE, NO_AUTOCAD, SHEET, HULL, TPL
    SPEC_PATH = Path(spec).resolve() if spec else (PKG_ROOT / "examples" / "ndh282_spec.json")
    OUT = Path(out_dir).resolve() if out_dir else (Path.cwd() / "studio_out")
    WORK = OUT / "_work"
    SRC_PATH = Path(cad_source).resolve() if cad_source else (PKG_ROOT / "examples" / "cad_source_extract.json")
    DET_PATH = Path(cad_details).resolve() if cad_details else (PKG_ROOT / "examples" / "cad_template_details_exact.json")
    NO_AUTOCAD = bool(no_autocad)
    ACCORE = _resolve_accore()
    SHEET = json.load(open(SRC_PATH, encoding="utf-8"))
    HULL = SHEET["ndh282_hull"]
    TPL = SHEET["nanjing_haihui_templates"]

FONT_SHX = "txt.shx"
FONT_BIG = "gbcbig.shx"

# 10 个原院标准图层（名称严格与 cad_source_extract.json 一致）
LAYER_ORDER = ["粗实线", "细实线", "粗虚线", "细虚线", "粗单点", "粗双点", "中心线", "文字", "标注", "图框"]
LAYER_LTYPE = {
    "粗实线": "Continuous", "细实线": "Continuous",
    "粗虚线": "HH_DASH_THICK", "细虚线": "HH_DASH_THIN",
    "粗单点": "HH_CENTER_THICK", "粗双点": "HH_PHANTOM",
    "中心线": "HH_CENTER_THIN", "文字": "Continuous",
    "标注": "Continuous", "图框": "Continuous",
}

ALIGN = {
    "left": TextEntityAlignment.MIDDLE_LEFT,
    "center": TextEntityAlignment.MIDDLE_CENTER,
    "right": TextEntityAlignment.MIDDLE_RIGHT,
}


def load_truth() -> Dict:
    spec = json.load(open(SPEC_PATH, encoding="utf-8"))
    struct = json.load(open(OUT / "structure_components_2026.json", encoding="utf-8"))
    d2 = json.load(open(OUT / "design2_results.json", encoding="utf-8"))
    cm = {c["id"]: c for c in struct["components"]}
    return {"spec": spec, "struct": struct, "d2": d2, "cm": cm}


def fx(name) -> str:
    s = str(name).replace("x", "×")
    s = re.sub(r"(\d+)\.0(?=\D|$)", r"\1", s)
    return s


def comp_profile(c: Dict) -> str:
    a = c.get("actual")
    if isinstance(a, dict):
        if a.get("profile_name"):
            return fx(a["profile_name"])
        if isinstance(a.get("profile"), dict) and a["profile"].get("name"):
            return fx(a["profile"]["name"])
    ex = c.get("extra") or {}
    if isinstance(ex, dict):
        if isinstance(ex.get("profile"), str):
            return fx(ex["profile"])
        if isinstance(ex.get("profile"), dict) and ex["profile"].get("name"):
            return fx(ex["profile"]["name"])
        if ex.get("profile_name"):
            return fx(ex["profile_name"])
    if isinstance(a, str):
        return fx(a)
    return ""


def interp(x: float, pts: Sequence[Sequence[float]], clamp: bool = True) -> float:
    pts = list(pts)
    if not pts:
        return 0.0
    if x <= pts[0][0]:
        return float(pts[0][1]) if clamp else float("nan")
    if x >= pts[-1][0]:
        return float(pts[-1][1]) if clamp else float("nan")
    for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
        if x0 <= x <= x1:
            if abs(x1 - x0) < 1e-12:
                return float(y0)
            t = (x - x0) / (x1 - x0)
            return float(y0 + (y1 - y0) * t)
    return float(pts[-1][1])


def rrect_pts(x1: float, y1: float, x2: float, y2: float, r: float, steps: int = 8) -> List[Tuple[float, float]]:
    if x1 > x2:
        x1, x2 = x2, x1
    if y1 > y2:
        y1, y2 = y2, y1
    r = max(0.0, min(r, (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    pts: List[Tuple[float, float]] = []
    if r <= 1e-9:
        return [(x1, y1), (x2, y1), (x2, y2), (x1, y2)]
    for cx, cy, a0 in [(x2 - r, y1 + r, -90.0), (x2 - r, y2 - r, 0.0),
                       (x1 + r, y2 - r, 90.0), (x1 + r, y1 + r, 180.0)]:
        for i in range(steps + 1):
            a = math.radians(a0 + 90.0 * i / steps)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def ellipse_pts(cx: float, cy: float, rx: float, ry: float, n: int = 28) -> List[Tuple[float, float]]:
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


class Sheet:
    def __init__(self, width_mm: float, height_mm: float, scale: float):
        self.W = float(width_mm)
        self.H = float(height_mm)
        self.S = float(scale)
        self.doc = ezdxf.new("R2018", setup=True)
        self.doc.units = 4
        self.doc.header["$INSUNITS"] = 4
        self.doc.header["$MEASUREMENT"] = 1
        self.doc.header["$LUNITS"] = 2
        self.doc.header["$LUPREC"] = 3
        self.doc.header["$LTSCALE"] = 1.0
        self.doc.header["$PSLTSCALE"] = 0
        try:
            self.doc.header["$LWDISPLAY"] = 1
        except Exception:
            pass
        # 清晰可见的缩放线型（按 Model Space mm，乘 SCALE），AutoCAD monochrome.ctb 出图后可辨
        lt_defs = {
            "HH_DASH_THICK": [3.0 * self.S, -1.5 * self.S],
            "HH_DASH_THIN": [2.2 * self.S, -1.2 * self.S],
            "HH_CENTER_THICK": [5.0 * self.S, -1.2 * self.S, 0.8 * self.S, -1.2 * self.S],
            "HH_PHANTOM": [5.0 * self.S, -1.0 * self.S, 0.8 * self.S, -1.0 * self.S, 0.8 * self.S, -1.0 * self.S],
            "HH_CENTER_THIN": [6.0 * self.S, -1.2 * self.S, 1.0 * self.S, -1.2 * self.S],
        }
        for nm, elems in lt_defs.items():
            if nm in self.doc.linetypes:
                self.doc.linetypes.remove(nm)
            total = sum(abs(v) for v in elems)
            self.doc.linetypes.add(nm, pattern=[total] + list(elems), description=nm)
        std = TPL["layers_standard"]
        for name in LAYER_ORDER:
            meta = std[name]
            if name not in self.doc.layers:
                self.doc.layers.add(name, color=int(meta["aci"]), linetype=LAYER_LTYPE[name],
                                    lineweight=int(meta["lw_100mm"]))
        st = self.doc.styles.add("HZ", font=FONT_SHX)
        st.dxf.bigfont = FONT_BIG
        st.dxf.height = 0.0
        st.dxf.width = 0.8
        self.doc.header["$TEXTSTYLE"] = "HZ"
        self.msp = self.doc.modelspace()
        self.texts: List[Dict] = []
        self.leaders: List[Dict] = []
        self._text_seq = 0

    # ---------- 坐标 ----------
    def pt(self, x: float, y: float) -> Tuple[float, float]:
        return (float(x) * self.S, float(y) * self.S)

    def _len(self, v: float) -> float:
        return float(v) * self.S

    # ---------- 图元 ----------
    def line(self, x1, y1, x2, y2, layer="细实线"):
        self.msp.add_line(self.pt(x1, y1), self.pt(x2, y2), dxfattribs={"layer": layer})

    def polyline(self, pts: Sequence[Tuple[float, float]], layer="细实线", close=False):
        if len(pts) < 2:
            return
        self.msp.add_lwpolyline([self.pt(x, y) for x, y in pts], close=close, dxfattribs={"layer": layer})

    def rect(self, x1, y1, x2, y2, layer="细实线"):
        if x1 > x2:
            x1, x2 = x2, x1
        if y1 > y2:
            y1, y2 = y2, y1
        self.polyline([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], layer=layer, close=True)

    def circle(self, cx, cy, r, layer="粗实线"):
        self.msp.add_circle(self.pt(cx, cy), self._len(r), dxfattribs={"layer": layer})

    def solid(self, pts: Sequence[Tuple[float, float]], layer="粗实线"):
        if len(pts) == 3:
            pts = [pts[0], pts[1], pts[2], pts[2]]
        if len(pts) != 4:
            return
        self.msp.add_solid([self.pt(x, y) for x, y in pts], dxfattribs={"layer": layer})

    def arrow(self, tip, tail, size=1.3, layer="标注"):
        dx, dy = tail[0] - tip[0], tail[1] - tip[1]
        L = math.hypot(dx, dy)
        if L < 1e-9:
            return
        ux, uy = dx / L, dy / L
        px, py = -uy, ux
        base = (tip[0] + ux * size, tip[1] + uy * size)
        half = size * 0.24
        self.solid([tip, (base[0] + px * half, base[1] + py * half),
                    (base[0] - px * half, base[1] - py * half)], layer=layer)

    def arc_pts(self, cx, cy, r, a0, a1, steps=14):
        return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / steps)),
                 cy + r * math.sin(math.radians(a0 + (a1 - a0) * i / steps))) for i in range(steps + 1)]

    def arc(self, cx, cy, r, a0, a1, layer="细实线", steps=14):
        self.polyline(self.arc_pts(cx, cy, r, a0, a1, steps), layer=layer)

    def wave_break(self, x1, y1, x2, y2, amp=0.9, waves=2.0, n=28, layer="细实线"):
        dx, dy = x2 - x1, y2 - y1
        L = math.hypot(dx, dy)
        if L < 1e-6:
            return
        ux, uy = dx / L, dy / L
        px, py = -uy, ux
        pts = []
        for i in range(n + 1):
            t = i / n
            off = amp * math.sin(2 * math.pi * waves * t)
            pts.append((x1 + dx * t + px * off, y1 + dy * t + py * off))
        self.polyline(pts, layer=layer)

    def hatch_polygon(self, poly: Sequence[Tuple[float, float]], spacing=2.0, angle=45.0, layer="细实线"):
        if len(poly) < 3:
            return
        th = math.radians(angle)
        ux, uy = math.cos(th), math.sin(th)
        nx, ny = -uy, ux
        proj = [x * nx + y * ny for x, y in poly]
        s0, s1 = min(proj), max(proj)
        n = max(1, int((s1 - s0) / spacing))
        step = (s1 - s0) / (n + 1) if n > 0 else spacing
        m = len(poly)
        for k in range(1, n + 1):
            s = s0 + k * step
            cuts = []
            for i in range(m):
                x1, y1 = poly[i]
                x2, y2 = poly[(i + 1) % m]
                d1 = x1 * nx + y1 * ny - s
                d2 = x2 * nx + y2 * ny - s
                if (d1 <= 0 < d2) or (d2 <= 0 < d1):
                    t = d1 / (d1 - d2) if abs(d1 - d2) > 1e-12 else 0.0
                    x = x1 + (x2 - x1) * t
                    y = y1 + (y2 - y1) * t
                    cuts.append(x * ux + y * uy)
            cuts.sort()
            for i in range(0, len(cuts) - 1, 2):
                t0, t1 = cuts[i], cuts[i + 1]
                if t1 - t0 > 0.05:
                    self.line(s * nx + t0 * ux, s * ny + t0 * uy,
                              s * nx + t1 * ux, s * ny + t1 * uy, layer=layer)

    # ---------- 文字 ----------
    @staticmethod
    def text_width(txt: str, h: float, wf: float = 0.82) -> float:
        w = 0.0
        for ch in str(txt):
            o = ord(ch)
            if o > 0x2E7F or ch in "：；，。、“”（）《》【】":
                w += 1.00 * h
            elif ch in "×Φ≥≤°±φ∅":
                w += 0.92 * h
            elif ch == " ":
                w += 0.50 * h
            elif ch in "ilI.,:;'|!":
                w += 0.42 * h
            elif ch.isdigit():
                w += 0.78 * h
            elif ch.isupper():
                w += 0.84 * h
            elif ch.islower():
                w += 0.60 * h
            else:
                w += 0.55 * h
        return w * wf * 1.03

    def _bbox(self, txt, x, y, h, align, wf=0.82, rot=0.0):
        w = self.text_width(txt, h, wf)
        if abs(rot % 180.0 - 90.0) < 1e-6 or abs(rot % 180.0 + 90.0) < 1e-6:
            if align == "left":
                return (x - h * 0.55, y, x + h * 0.55, y + w)
            if align == "right":
                return (x - h * 0.55, y - w, x + h * 0.55, y)
            return (x - h * 0.55, y - w / 2, x + h * 0.55, y + w / 2)
        if align == "left":
            x0, x1 = x, x + w
        elif align == "center":
            x0, x1 = x - w / 2.0, x + w / 2.0
        else:
            x0, x1 = x - w, x
        return (x0, y - h * 0.58, x1, y + h * 0.58)

    def text(self, x, y, txt, h=2.4, layer="文字", align="left", rot=0.0, wf=0.82):
        s = str(txt)
        if not s:
            return None
        e = self.msp.add_text(s, height=self._len(h),
                              dxfattribs={"layer": layer, "style": "HZ", "rotation": rot})
        e.dxf.width = wf
        e.set_placement(self.pt(x, y), align=ALIGN.get(align, ALIGN["left"]))
        bb = self._bbox(s, x, y, h, align, wf, rot)
        self._text_seq += 1
        self.texts.append({"id": self._text_seq, "text": s, "x": float(x), "y": float(y), "h": float(h),
                           "align": align, "rot": rot, "wf": wf, "bbox": bb, "layer": layer})
        return e

    def text_fit(self, x, y, txt, max_w, h=2.2, min_h=1.5, align="left", **kw):
        w = self.text_width(txt, h, kw.get("wf", 0.82))
        if w > max_w and w > 0:
            h2 = max(min_h, h * max_w / w * 0.97)
            return self.text(x, y, txt, h=h2, align=align, **kw)
        return self.text(x, y, txt, h=h, align=align, **kw)

    # ---------- 引线标注 ----------
    def leader(self, pts, tx, ty, txt, h=1.7, align="left", arrow=True, arrow_size=1.2,
               line_layer="标注", text_layer="标注"):
        if len(pts) >= 2:
            self.polyline(pts, layer=line_layer)
            if arrow:
                self.arrow(pts[0], pts[1], size=arrow_size, layer=line_layer)
        self.text(tx, ty, txt, h=h, layer=text_layer, align=align)
        self.leaders.append({"pts": [(float(x), float(y)) for x, y in pts],
                             "txt": str(txt), "tx": float(tx), "ty": float(ty), "h": float(h)})

    def callout(self, target, tx, ty, txt, align="left", h=1.65, elbow=None, landing=None,
                text_layer="标注", line_layer="标注"):
        w = self.text_width(txt, h)
        if align == "left":
            x0, x1 = tx, tx + w
        elif align == "center":
            x0, x1 = tx - w / 2.0, tx + w / 2.0
        else:
            x0, x1 = tx - w, tx
        if landing is not None:
            land = landing
        elif target[0] < x0 - 0.2:
            land = (x0 - 0.8, ty)
        elif target[0] > x1 + 0.2:
            land = (x1 + 0.8, ty)
        else:
            cx = (x0 + x1) / 2.0
            land = (cx, ty + h * 0.82) if target[1] > ty else (cx, ty - h * 0.82)
        pts = [target]
        if elbow:
            if isinstance(elbow[0], (list, tuple)):
                pts.extend(elbow)
            else:
                pts.append(elbow)
        pts.append(land)
        self.leader(pts, tx, ty, txt, h=h, align=align, text_layer=text_layer, line_layer=line_layer)

    # ---------- 手工尺寸标注 ----------
    def dim_h(self, x1, x2, y, label, y_from=None, side="above", h=1.9, arrow=1.15,
              ext_gap=0.5, ext_over=1.0, text_x=None, text_dy=None):
        if x1 > x2:
            x1, x2 = x2, x1
        self.line(x1, y, x2, y, "标注")
        if y_from is not None:
            yf = y_from if not isinstance(y_from, (tuple, list)) else sum(y_from) / len(y_from)
            sgn = 1.0 if y > yf else -1.0
            for xx in (x1, x2):
                self.line(xx, yf + sgn * ext_gap, xx, y + sgn * ext_over, "标注")
        self.arrow((x1, y), (x2, y), size=arrow)
        self.arrow((x2, y), (x1, y), size=arrow)
        tx = (x1 + x2) / 2.0 if text_x is None else text_x
        ty = (y + (h * 0.95 if text_dy is None else text_dy)) if side == "above" else (y - (h * 0.95 if text_dy is None else text_dy))
        if text_dy is not None:
            ty = y + text_dy
        self.text(tx, ty, label, h=h, align="center", layer="文字")

    def dim_v(self, y1, y2, x, label, x_from=None, side="right", h=1.9, arrow=1.15,
              ext_gap=0.5, ext_over=1.0, text_dy=0.0, text_dx=None):
        if y1 > y2:
            y1, y2 = y2, y1
        self.line(x, y1, x, y2, "标注")
        if x_from is not None:
            xf = x_from if not isinstance(x_from, (tuple, list)) else sum(x_from) / len(x_from)
            sgn = 1.0 if x > xf else -1.0
            for yy in (y1, y2):
                self.line(xf + sgn * ext_gap, yy, x + sgn * ext_over, yy, "标注")
        self.arrow((x, y1), (x, y2), size=arrow)
        self.arrow((x, y2), (x, y1), size=arrow)
        ty = (y1 + y2) / 2.0 + text_dy
        if side == "right":
            tx = x + (1.25 if text_dx is None else text_dx)
            self.text(tx, ty, label, h=h, align="left", layer="文字")
        else:
            tx = x - (1.25 if text_dx is None else text_dx)
            self.text(tx, ty, label, h=h, align="right", layer="文字")

    # ---------- 原院图框 ----------
    def draw_frame(self, which: str, drawing_no: str, drawing_title: str, scale_text: str,
                   dims: Dict[str, str], ship_name: str = "宁东湖282"):
        f = TPL[which]
        W, H = float(f["sheet_mm"][0]), float(f["sheet_mm"][1])
        self.polyline([(0, 0), (W, 0), (W, H), (0, H)], layer="图框", close=True)
        for (x1, y1), (x2, y2) in f["lines"]:
            self.line(x1, y1, x2, y2, layer="图框")
        skip = {"HH40023-110-03", "HH4612-110-04", "1:80", "1:60", "1:50",
                "基本结构图", "横剖面图",
                "总    长", "垂线间长", "型    宽", "型    深", "吃    水", "肋    距", "梁    拱",
                "L", "OA", "PP", "B", "D", "d", "s", "f"}
        big_tokens = {"旧底图登记号", "底图登记号", "会     签", "主要尺度"}
        # Round 2 修复（M3-R2-04）：原院 template_texts 的 (x, y) 均为各自单元格几何中心；
        # 全部按单元格中心居中、字高封顶 2.4 mm（大标题除外）、width=0.72，杜绝右缘"比 例"被裁切与左栏压线。
        for item in f["template_texts"]:
            txt = str(item.get("text", ""))
            if txt in skip:
                continue
            x, y, h = float(item["x"]), float(item["y"]), max(1.6, float(item["h"]))
            if txt not in big_tokens:
                h = min(h, 2.4)
            self.text(x, y, txt, h=h, layer="图框", align="center", wf=0.72)
        # 动态替换：图号 / 图名 / 比例（A1 与 A2 各自标题栏位置）
        if which == "frame_HH_A1":
            self.text(55.0, 578.0, drawing_no, h=4.6, layer="文字", align="center")
            self.text(740.6, 42.0, drawing_title, h=6.6, layer="文字", align="center")
            self.text(822.2, 30.1, scale_text, h=3.2, layer="文字", align="center")
            self.text(741.0, 54.5, ship_name, h=3.4, layer="文字", align="center")
            self.text(676.0, 32.5, "船海1班", h=2.35, layer="文字", align="center")
            self.text(676.0, 22.5, "指导教师", h=2.35, layer="文字", align="center")
            # 主要尺度表：规范两列（名目 + 数值），避免模板空格与符号叠印
            rows = [("总长 LOA", "LOA"), ("垂线间长 LPP", "LPP"), ("型宽 B", "B"), ("型深 D", "D"),
                    ("吃水 d", "d"), ("肋距 s", "s"), ("梁拱 f", "f")]
            ys = [569.9, 559.5, 550.3, 540.3, 530.6, 519.6, 509.3]
            for yy, (lab, kk) in zip(ys, rows):
                self.text(385.8, yy, lab, h=2.35, layer="文字", align="left")
                self.text(432.0, yy, dims.get(kk, ""), h=2.35, layer="文字", align="center")
        else:
            self.text(55.0, 404.0, drawing_no, h=4.4, layer="文字", align="center")
            self.text(494.0, 43.0, drawing_title, h=6.2, layer="文字", align="center")
            self.text(575.2, 30.1, scale_text, h=3.0, layer="文字", align="center")
            self.text(494.0, 55.0, ship_name, h=3.3, layer="文字", align="center")
            self.text(424.0, 32.5, "船海1班", h=2.25, layer="文字", align="center")
            self.text(424.0, 22.5, "指导教师", h=2.25, layer="文字", align="center")
            rows = [("总长 LOA", "LOA"), ("垂线间长 LPP", "LPP"), ("型宽 B", "B"), ("型深 D", "D"),
                    ("吃水 d", "d"), ("肋距 s", "s"), ("梁拱 f", "f")]
            ys = [381.0, 370.1, 359.4, 348.0, 336.7, 325.7, 314.8]
            for yy, (lab, kk) in zip(ys, rows):
                self.text(476.8, yy, lab, h=2.3, layer="文字", align="left")
                self.text(529.0, yy, dims.get(kk, ""), h=2.3, layer="文字", align="center")

    # ---------- 原院精确详图落图（_docs/07 §1 place_exact_detail 纸面版） ----------
    def exact_detail(self, detail_obj: Dict, cx: float, cy: float, denom: float,
                     mirror_x: bool = False, close_gaps: bool = True) -> Tuple[float, float, float, float]:
        """将 work/cad_template_details_exact.json 的原院详图按 1:denom 纸面比例
        （denom=50 即 1:50，denom=30 即 1:30）落在纸面中心 (cx, cy)（纸面 mm）。
        返回落图后的纸面包围盒 (x0, y0, x1, y1)。所有点线均按原图层落图。"""
        sx = -1.0 if mirror_x else 1.0
        xs: List[float] = []
        ys: List[float] = []
        polys: List[Tuple[str, List[Tuple[float, float]], bool]] = []
        for pl in detail_obj["polylines"]:
            lyr = pl["layer"]
            pts = [(cx + sx * p[0] / denom, cy + p[1] / denom) for p in pl["pts"]]
            closed = len(pts) > 2 and math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) < 1e-3
            polys.append((lyr, pts, closed))
            if len(pts) == 2:
                self.line(pts[0][0], pts[0][1], pts[1][0], pts[1][1], layer=lyr)
            elif len(pts) > 2:
                self.polyline(pts[:-1] if closed else pts, layer=lyr, close=closed)
            for x, y in pts:
                xs.append(x)
                ys.append(y)
        # 拓扑封口：原院详图少数粗实线板边端点在抽提边界留有 0.2~1.7 mm 空隙，
        # 以细实线封口段接回最近的真实构件线，保证 R3.11（>=1.5 mm 主结构线 0 悬空）。
        if close_gaps:
            all_segs = []
            for i, (lyr, pts, closed) in enumerate(polys):
                for k in range(len(pts) - 1):
                    all_segs.append((i, pts[k], pts[k + 1]))
                if closed and len(pts) > 2:
                    all_segs.append((i, pts[-1], pts[0]))
            for i, (lyr, pts, closed) in enumerate(polys):
                if lyr not in ("粗实线", "粗虚线"):
                    continue
                ends = [pts[0]] if closed else [pts[0], pts[-1]]
                for e in ends:
                    bd, bq = 1e9, None
                    for (j, a, b) in all_segs:
                        if j == i:
                            continue
                        vx, vy = b[0] - a[0], b[1] - a[1]
                        L2 = vx * vx + vy * vy
                        t = 0.0 if L2 < 1e-18 else max(0.0, min(1.0, ((e[0] - a[0]) * vx + (e[1] - a[1]) * vy) / L2))
                        q = (a[0] + t * vx, a[1] + t * vy)
                        dd = math.hypot(e[0] - q[0], e[1] - q[1])
                        if dd < bd:
                            bd, bq = dd, q
                    if bq is not None and 0.08 < bd < 6.0:
                        self.line(e[0], e[1], bq[0], bq[1], layer="细实线")
        return (min(xs), min(ys), max(xs), max(ys))

    def sheer_strake_node(self, ss_obj: Dict, ox: float, oy: float, sf: float = 0.62) -> Tuple[float, float, float, float]:
        """直接落图 1:3 舷顶列板与甲板边板节点（work/cad_source_extract.json 真源）。
        (ox, oy) 为原点（甲板边板上表面与舷顶列板内表面交点）纸面坐标；sf 为真实 mm→纸面 mm。"""
        def tp(pt):
            return (ox + pt[0] * sf, oy + pt[1] * sf)

        for ln in ss_obj["template_lines_mm"]:
            p1, p2 = tp(ln["p1"]), tp(ln["p2"])
            lr = math.hypot(ln["p2"][0] - ln["p1"][0], ln["p2"][1] - ln["p1"][1])
            is_hatch = (abs(ln["p2"][0] - ln["p1"][0]) > 1.0 and abs(ln["p2"][1] - ln["p1"][1]) > 1.0 and lr < 28.0)
            self.line(p1[0], p1[1], p2[0], p2[1], layer=("细实线" if is_hatch else "粗实线"))
        for ar in ss_obj["template_arcs_mm"]:
            cx, cy = tp((ar["cx"], ar["cy"]))
            pts = [(cx + ar["r"] * sf * math.cos(math.radians(ar["a1"] + (ar["a2"] - ar["a1"]) * i / 8.0)),
                    cy + ar["r"] * sf * math.sin(math.radians(ar["a1"] + (ar["a2"] - ar["a1"]) * i / 8.0)))
                   for i in range(9)]
            self.polyline(pts, layer="粗实线", close=False)
        for sp in ss_obj["template_break_splines_mm"]:
            self.polyline([tp(p) for p in sp], layer="细实线", close=False)
        for poly in ss_obj["solid_weld_polygons_mm"]:
            pts = [tp(p) for p in poly[:-1]]
            if len(pts) == 3:
                self.solid([pts[0], pts[1], pts[2]], layer="粗实线")
            elif len(pts) >= 4:
                for k in range(1, len(pts) - 1):
                    self.solid([pts[0], pts[k], pts[k + 1]], layer="粗实线")
        corners = [tp(p) for p in [(-131.96, 0), (10.0, 50.0), (10.0, -129.07), (-131.96, -12.0)]]
        xs = [p[0] for p in corners]
        ys = [p[1] for p in corners]
        return (min(xs), min(ys), max(xs), max(ys))

    def fold_callout(self, target, tx, ty, txt, h=1.55, align="left", pad=0.9,
                     side=None, text_layer="标注", line_layer="标注"):
        """短折引线：1 段水平托字线 + 1 段斜引线（实心箭头精确指向 target）。"""
        w = self.text_width(txt, h, 0.82)
        if align == "left":
            x0, x1 = tx, tx + w
        elif align == "right":
            x0, x1 = tx - w, tx
        else:
            x0, x1 = tx - w / 2.0, tx + w / 2.0
        yl = ty - h * 0.66
        mid = (x0 + x1) / 2.0
        if side == "left" or (side is None and target[0] <= mid):
            lx = x0 - pad
            ux0, ux1 = lx, x1 + 0.6
        else:
            lx = x1 + pad
            ux0, ux1 = x0 - 0.6, lx
        self.line(ux0, yl, ux1, yl, line_layer)
        self.polyline([(lx, yl), (float(target[0]), float(target[1]))], layer=line_layer)
        self.arrow((float(target[0]), float(target[1])), (lx, yl), size=1.0, layer=line_layer)
        self.text(tx, ty, txt, h=h, layer=text_layer, align=align)
        return (x0, ty - h * 0.58, x1, ty + h * 0.58)

    def dim_v_compact(self, y1, y2, x, label, side="right", h=1.55, text_dy=0.0):
        """紧凑竖向尺寸链（仅标注线+双箭头+文本，无外伸尺寸界线）。"""
        if y1 > y2:
            y1, y2 = y2, y1
        self.line(x, y1, x, y2, "标注")
        self.arrow((x, y1), (x, y2), size=1.0, layer="标注")
        self.arrow((x, y2), (x, y1), size=1.0, layer="标注")
        ty = (y1 + y2) / 2.0 + text_dy
        if side == "right":
            self.text(x + 1.15, ty, label, h=h, layer="文字", align="left")
        else:
            self.text(x - 1.15, ty, label, h=h, layer="文字", align="right")

    # ---------- 文本框/碰撞自检 ----------
    def audit_texts(self, label="sheet", overlap_thr=0.15):
        issues = []
        n = len(self.texts)
        for i in range(n):
            a = self.texts[i]
            ax0, ay0, ax1, ay1 = a["bbox"]
            if ax0 < 0.5 or ay0 < 0.5 or ax1 > self.W - 0.5 or ay1 > self.H - 0.5:
                issues.append({"type": "out_of_page", "a": a["text"], "box": a["bbox"]})
            for j in range(i + 1, n):
                b = self.texts[j]
                bx0, by0, bx1, by1 = b["bbox"]
                ix = min(ax1, bx1) - max(ax0, bx0)
                iy = min(ay1, by1) - max(ay0, by0)
                if ix > 0.08 and iy > 0.08:
                    aa = max((ax1 - ax0) * (ay1 - ay0), 1e-9)
                    ba = max((bx1 - bx0) * (by1 - by0), 1e-9)
                    ratio = ix * iy / min(aa, ba)
                    if ratio > overlap_thr:
                        issues.append({"type": "overlap", "ratio": round(ratio, 3),
                                       "a": a["text"], "b": b["text"],
                                       "a_xy": [round(a["x"], 1), round(a["y"], 1)],
                                       "b_xy": [round(b["x"], 1), round(b["y"], 1)]})
        WORK.mkdir(exist_ok=True)
        (WORK / f"m3v2_text_audit_{label}.json").write_text(
            json.dumps({"label": label, "n_texts": n, "issues": issues}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        return issues

    # ---------- 保存与 AutoCAD 导出 ----------
    def export(self, slug: str, media_name: str, dxf_path: Path, dwg_path: Path, pdf_path: Path):
        OUT.mkdir(exist_ok=True)
        dxf_path.parent.mkdir(parents=True, exist_ok=True)
        self.doc.saveas(dxf_path)
        if NO_AUTOCAD or os.environ.get("M3_NO_EXPORT") == "1":
            return {"dxf": str(dxf_path), "dwg": str(dwg_path), "pdf": str(pdf_path),
                    "dwg_size": dwg_path.stat().st_size if dwg_path.exists() else 0,
                    "pdf_size": pdf_path.stat().st_size if pdf_path.exists() else 0, "skipped": True}
        tmpdir = WORK / "autocad_tmp"
        tmpdir.mkdir(parents=True, exist_ok=True)
        tag = f"{slug}_{int(time.time()*1000)}_{random.randint(100,999)}"
        tmp_dxf = tmpdir / f"{tag}.dxf"
        tmp_dwg = tmpdir / f"{tag}.dwg"
        tmp_pdf = tmpdir / f"{tag}.pdf"
        scr = tmpdir / f"{tag}.scr"
        shutil.copyfile(dxf_path, tmp_dxf)
        Wm = self.W * self.S
        Hm = self.H * self.S
        lines = [
            "FILEDIA 0", "BACKGROUNDPLOT 0", "LWDISPLAY", "1", "LTSCALE", "1", "PSLTSCALE", "0",
            "REGENALL",
            f'_SAVEAS 2018 "{tmp_dwg}"',
            "_-PLOT", "Y", "Model", "DWG To PDF.pc3", media_name,
            "M", "L", "N", "W", "0,0", f"{Wm:.3f},{Hm:.3f}",
            f"1={self.S:g}", "C", "Y", "monochrome.ctb", "Y", "A",
            f'"{tmp_pdf}"', "N", "Y", "_QUIT", "Y",
        ]
        scr.write_bytes(("\r\n".join(lines) + "\r\n").encode("gbk", errors="replace"))
        proc = subprocess.Popen([str(ACCORE), "/i", str(tmp_dxf), "/s", str(scr), "/l", "zh-CN"],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        timed_out = False
        try:
            out, _ = proc.communicate(timeout=150)
        except subprocess.TimeoutExpired:
            proc.kill()
            out, _ = proc.communicate()
            timed_out = True
        txt = out.decode("utf-16le", errors="ignore")
        if "命令" not in txt and "Plot" not in txt:
            txt = out.decode("gbk", errors="ignore")
        (tmpdir / f"{tag}.log.txt").write_text(txt, encoding="utf-8")
        ok = (not timed_out) and tmp_dwg.exists() and tmp_pdf.exists() and tmp_dwg.stat().st_size > 20000 and tmp_pdf.stat().st_size > 15000
        if not ok:
            tail = " | ".join([l.strip() for l in txt.replace("\r", "\n").split("\n") if l.strip()][-25:])
            raise RuntimeError(f"AutoCAD export failed slug={slug} timeout={timed_out} dwg={tmp_dwg.exists()} pdf={tmp_pdf.exists()} tail={tail}")
        shutil.copyfile(tmp_dwg, dwg_path)
        shutil.copyfile(tmp_pdf, pdf_path)
        return {"dxf": str(dxf_path), "dwg": str(dwg_path), "pdf": str(pdf_path),
                "dwg_size": dwg_path.stat().st_size, "pdf_size": pdf_path.stat().st_size, "tmp_tag": tag}
