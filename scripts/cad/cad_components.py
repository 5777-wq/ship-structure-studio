# -*- coding: utf-8 -*-
"""船体结构 CAD 全零部件量化参数化图元库 (C01–C22)。

设计原则：
1. 100% 源自南京海辉原院《基本结构图》(tpl_basic3.dxf) 与《横剖面图》(tpl_midship1.dxf) 实测图元；
2. 全部几何逻辑在【真实实船毫米 mm】空间参数化建模，通过 Transform(x0, y0, scale, flip_x, flip_y)
   线性映射到任意图幅比例（1:50 / 1:60 / 1:80 / 1:100 / 1:125），天然适配 1班(宁东湖282)、
   2班(宁高凤586)、3班(宁高鹏516)、4班(宁高翔16)及任意 CCS 2026 内河钢质货船；
3. 严格执行 CB/T 325-1998 船体结构图 10 图层线宽/线型体系（粗0.30/细0.13/标注0.09/中心0.05）
   与原院字体体系（长仿宋 SIMFANG.TTF width=0.67 + romans.shx/hztxt.shx + MTEXT 上下分式）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Sequence, Tuple

import ezdxf
from ezdxf.enums import TextEntityAlignment

Pt = Tuple[float, float]


# =============================================================================
# 0. 基础坐标变换与 CB/T 325 画布封装 (Transform & CadCanvas)
# =============================================================================
@dataclass(frozen=True)
class Transform:
    """实船坐标 (u_mm, v_mm) -> 纸面坐标 (x_p, y_p) 的线性映射。
    x_p = x0 + flip_x * u_mm / scale
    y_p = y0 + flip_y * v_mm / scale
    """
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


# 原院实测 CB/T 325 10 图层规范（全部实测自 tpl_basic3.dxf / tpl_midship1.dxf）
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

# 纸面毫米线型定义（按原院 虚线(6)=[8,6,-2]、点划线=[30,25,-1.5,2,-1.5]、双点划线=[33,25,-1.6,1.6,-1.6,1.6,-1.6] 换算）
CBT325_LINETYPES = {
    "DASH_CB": ("__  __  __  __", [2.4, 1.8, -0.6]),
    "CENTER_CB": ("____ _ ____ _", [9.0, 7.5, -0.45, 0.6, -0.45]),
    "PHANTOM_CB": ("____ .. ____ ..", [10.0, 7.5, -0.5, 0.5, -0.5, 0.5, -0.5]),
}


class CadCanvas:
    """纸面毫米 (mm) 坐标系 DXF 工程画布，内置 CB/T 325 图层、线型、原院字体与基础图元。"""

    def __init__(self, width_mm: float, height_mm: float, doc: Optional[ezdxf.document.Drawing] = None):
        self.width = float(width_mm)
        self.height = float(height_mm)
        if doc is None:
            self.doc = ezdxf.new("R2010")
            self.doc.header["$INSUNITS"] = 4
            self.doc.header["$MEASUREMENT"] = 1
            self.doc.header["$LTSCALE"] = 1.0
            self.doc.header["$PSLTSCALE"] = 0
            self.doc.header["$LWDISPLAY"] = 1
        else:
            self.doc = doc
        self.msp = self.doc.modelspace()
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
            else:
                ly = self.doc.layers.get(name)
                ly.dxf.linetype = lt
                ly.dxf.lineweight = lw

    def _init_styles(self):
        # 1) 长仿宋 (SIMFANG.TTF, width=0.67) — 南京海辉原院主文字字体，原生支持全部 Unicode（含 Φ、×、°、±、–）
        if "长仿宋" not in self.doc.styles:
            self.doc.styles.add("长仿宋", font="simfang.ttf", dxfattribs={"width": 0.67})
        # 2) hztxt (romans.shx + hztxt.shx, width=0.67) — 原院尺寸与构件型材字体（备用）
        if "hztxt" not in self.doc.styles:
            self.doc.styles.add("hztxt", font="romans.shx", dxfattribs={"bigfont": "hztxt.shx", "width": 0.67})
        # 3) ROMANS (纯英数字体, width=0.70)
        if "ROMANS" not in self.doc.styles:
            self.doc.styles.add("ROMANS", font="romans.shx", dxfattribs={"width": 0.70})

    # --- 基础纸面图元 ---
    def line(self, p1: Pt, p2: Pt, layer: str = "粗实线"):
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1e-6:
            return None
        return self.msp.add_line(p1, p2, dxfattribs={"layer": layer})

    def polyline(self, pts: Sequence[Pt], layer: str = "粗实线", close: bool = False):
        clean = [tuple(p) for p in pts]
        if len(clean) < 2:
            return None
        return self.msp.add_lwpolyline(clean, close=close, dxfattribs={"layer": layer})

    def arc(self, center: Pt, radius: float, start_deg: float, end_deg: float, layer: str = "细实线"):
        if radius <= 1e-6:
            return None
        return self.msp.add_arc(center, radius, start_deg, end_deg, dxfattribs={"layer": layer})

    def circle(self, center: Pt, radius: float, layer: str = "细实线"):
        if radius <= 1e-6:
            return None
        return self.msp.add_circle(center, radius, dxfattribs={"layer": layer})

    def spline(self, fit_pts: Sequence[Pt], layer: str = "细双点"):
        pts3 = [(p[0], p[1], 0.0) for p in fit_pts]
        return self.msp.add_spline(fit_points=pts3, dxfattribs={"layer": layer})

    def solid_tri(self, p1: Pt, p2: Pt, p3: Pt, layer: str = "标注"):
        return self.msp.add_solid([p1, p2, p3, p3], dxfattribs={"layer": layer})

    def solid_quad(self, p1: Pt, p2: Pt, p3: Pt, p4: Pt, layer: str = "粗实线"):
        return self.msp.add_solid([p1, p2, p3, p4], dxfattribs={"layer": layer})

    def text(self, x: float, y: float, s: str, h: float = 2.4, layer: str = "文字",
             align: str = "left", rot: float = 0.0, style: str = "长仿宋", width_factor: float = 0.67):
        amap = {
            "left": TextEntityAlignment.LEFT,
            "center": TextEntityAlignment.CENTER,
            "right": TextEntityAlignment.RIGHT,
            "mc": TextEntityAlignment.MIDDLE_CENTER,
            "ml": TextEntityAlignment.MIDDLE_LEFT,
            "mr": TextEntityAlignment.MIDDLE_RIGHT,
            "bc": TextEntityAlignment.BOTTOM_CENTER,
            "tc": TextEntityAlignment.TOP_CENTER,
        }
        al = amap.get(align, TextEntityAlignment.LEFT)
        t = self.msp.add_text(s, dxfattribs={
            "layer": layer,
            "style": style,
            "height": h,
            "width": width_factor,
            "rotation": rot,
        })
        t.set_placement((x, y), align=al)
        return t

    def mtext(self, x: float, y: float, content: str, h: float = 2.4, layer: str = "文字",
              attach: int = 1, rot: float = 0.0, style: str = "长仿宋", width: float = 0.0):
        """attach: 1=TL, 2=TC, 3=TR, 4=ML, 5=MC, 6=MR, 7=BL, 8=BC, 9=BR."""
        mt = self.msp.add_mtext(content, dxfattribs={
            "layer": layer,
            "style": style,
            "char_height": h,
            "attachment_point": attach,
            "rotation": rot,
            "width": width,
        })
        mt.set_location((x, y))
        return mt

    def arrow(self, tip: Pt, tail: Pt, length: float = 1.6, ratio: float = 1.0 / 3.0, layer: str = "标注"):
        """标准 3:1 实心工程箭头（SOLID 实体，端点无露头）。"""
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

    def save(self, path):
        self.doc.saveas(str(path))


def _rot(x: float, y: float, deg: float) -> Pt:
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return (x * c - y * s, x * s + y * c)


def _arc_pts(cx: float, cy: float, r: float, a0_deg: float, a1_deg: float, n: int = 14) -> List[Pt]:
    return [
        (cx + r * math.cos(math.radians(a0_deg + (a1_deg - a0_deg) * i / n)),
         cy + r * math.sin(math.radians(a0_deg + (a1_deg - a0_deg) * i / n)))
        for i in range(n + 1)
    ]


# =============================================================================
# Group A: 通用船体标准符号与标注图元 (C01 – C07)
# =============================================================================
def draw_continuity_symbol(
    cv: CadCanvas,
    tf: Transform,
    u_mm: float,
    v_mm: float,
    mode: str = "continuous",
    angle_deg: float = 0.0,
    size_mm: Optional[float] = None,
    size_paper_mm: float = 6.6,
    layer: str = "标注",
):
    """C01 构件连续/间断符号（精确复刻 tpl_midship1 块 lianxi / lianxide da）。

    参数：
    - mode="continuous"  (←──→, lianxi): 箭尖朝外，表示构件连续穿过交接板；
    - mode="interrupted" (──→|←──, lianxide da): 箭尖朝内相抵，表示构件止于交接板；
    - angle_deg: 0=水平跨过竖板，90=竖直跨过横板；
    - size_mm: 实船毫米总长（若为 None 则按纸面恒定长度 size_paper_mm 换算，保证任意比例清晰一致）。
    实测比例：总长 L，单箭头长 0.25L，箭尾宽 0.0833L (3:1)，杆长 0.50L。
    """
    cx, cy = tf.pt(u_mm, v_mm)
    L = tf.len_p(size_mm) if size_mm is not None else float(size_paper_mm)
    a_len = 0.25 * L
    hw = 0.0417 * L
    half = 0.50 * L

    def xf(lx: float, ly: float) -> Pt:
        rx, ry = _rot(lx, ly, angle_deg)
        return (cx + rx, cy + ry)

    if mode == "continuous":
        # 杆: (-0.25L .. +0.25L)，左右箭头朝外指至 ±0.50L
        cv.line(xf(-a_len, 0.0), xf(a_len, 0.0), layer=layer)
        cv.solid_tri(xf(half, 0.0), xf(a_len, hw), xf(a_len, -hw), layer=layer)
        cv.solid_tri(xf(-half, 0.0), xf(-a_len, hw), xf(-a_len, -hw), layer=layer)
    else:
        # 间断符号: 左右尾杆 (-0.50L..-0.25L) & (+0.25L..+0.50L)，箭尖向中心 0 相抵
        cv.line(xf(-half, 0.0), xf(-a_len, 0.0), layer=layer)
        cv.line(xf(a_len, 0.0), xf(half, 0.0), layer=layer)
        cv.solid_tri(xf(0.0, 0.0), xf(-a_len, hw), xf(-a_len, -hw), layer=layer)
        cv.solid_tri(xf(0.0, 0.0), xf(a_len, hw), xf(a_len, -hw), layer=layer)


def draw_plate_seam_mark(
    cv: CadCanvas,
    tf: Transform,
    u_mm: float,
    v_mm: float,
    nx: float,
    ny: float,
    stem_paper_mm: float = 2.0,
    fork_paper_mm: float = 0.9,
    layer: str = "标注",
):
    """C02 外板/底板列板板缝对接符号（人字叉 <─ 符号，实测自 tpl_midship1 #89）。

    (u_mm, v_mm) 为板外表面接缝点，(nx, ny) 为指向板外侧的法向单位向量（实船坐标系）。
    """
    bx, by = tf.pt(u_mm, v_mm)
    vnx, vny = tf.vec_p(nx, ny)
    nlen = math.hypot(vnx, vny)
    if nlen < 1e-9:
        return
    ux, uy = vnx / nlen, vny / nlen
    tx, ty = -uy, ux
    gap = 0.35
    p_apex = (bx + ux * (gap + fork_paper_mm * 0.72), by + uy * (gap + fork_paper_mm * 0.72))
    p_end = (p_apex[0] + ux * stem_paper_mm, p_apex[1] + uy * stem_paper_mm)
    p_f1 = (bx + ux * gap + tx * fork_paper_mm * 0.70, by + uy * gap + ty * fork_paper_mm * 0.70)
    p_f2 = (bx + ux * gap - tx * fork_paper_mm * 0.70, by + uy * gap - ty * fork_paper_mm * 0.70)
    cv.line(p_apex, p_end, layer=layer)
    cv.line(p_f1, p_apex, layer=layer)
    cv.line(p_f2, p_apex, layer=layer)


def draw_stacked_profile_label(
    cv: CadCanvas,
    x_paper: float,
    y_paper: float,
    prefix: str,
    numerator: str,
    denominator: str,
    h_paper: float = 2.3,
    attach: int = 7,
    layer: str = "文字",
    style: str = "长仿宋",
):
    """C03 原院组合型材/折边肘板上下分式标注（如 L 10×280/80 或 L 6×300×300/60）。

    直接使用 AutoCAD 原生 MTEXT 堆叠语法 `\\A1;{prefix}{\\H0.72x;\\S{num}/{den};}`。
    """
    content = f"\\A1;{prefix}{{\\H0.72x;\\S{numerator}/{denominator};}}"
    return cv.mtext(x_paper, y_paper, content, h=h_paper, layer=layer, attach=attach, style=style)


def draw_compartment_label(
    cv: CadCanvas,
    x_paper: float,
    y_paper: float,
    name: str,
    h_paper: float = 3.0,
    vertical: bool = False,
    underline: bool = True,
    layer: str = "文字",
):
    """C03b 舱室名称标准标注（仿原院 tpl_basic3：水平带下划线 `{\\L机 舱\\l}` 或窄舱竖排 `积\\P水\\P舱`）。"""
    if vertical:
        body = "\\P".join(list(name.replace(" ", "")))
        return cv.mtext(x_paper, y_paper, body, h=h_paper, layer=layer, attach=5, style="长仿宋")
    body = f"{{\\L{name}\\l}}" if underline else name
    return cv.mtext(x_paper, y_paper, body, h=h_paper, layer=layer, attach=5, style="长仿宋")


def draw_leader_callout(
    cv: CadCanvas,
    tip_paper: Pt,
    elbow_paper: Pt,
    text: str = "",
    stacked: Optional[Tuple[str, str, str]] = None,
    shelf_len: Optional[float] = None,
    direction: Optional[int] = None,
    h_paper: float = 2.1,
    arrow_len: float = 1.4,
    layer_line: str = "标注",
    layer_text: str = "文字",
):
    """C04 标准折线引出标注（实心 3:1 箭头 + 斜引线 + 水平横线 + 普通文字或上下分式）。"""
    if direction is None:
        direction = 1 if elbow_paper[0] >= tip_paper[0] else -1
    if shelf_len is None:
        if stacked is not None:
            est_chars = len(stacked[0]) + max(len(stacked[1]), len(stacked[2])) * 0.72
        else:
            est_chars = sum(1.0 if ord(c) > 127 else 0.58 for c in text)
        shelf_len = max(5.5, est_chars * h_paper * 0.78 + 1.4)
    end_pt = (elbow_paper[0] + direction * shelf_len, elbow_paper[1])
    cv.polyline([tip_paper, elbow_paper, end_pt], layer=layer_line, close=False)
    cv.arrow(tip_paper, elbow_paper, length=arrow_len, layer=layer_line)
    tx = elbow_paper[0] + (0.6 if direction > 0 else -0.6)
    ty = elbow_paper[1] + 0.45
    if stacked is not None:
        attach = 7 if direction > 0 else 9
        draw_stacked_profile_label(cv, tx, ty, stacked[0], stacked[1], stacked[2],
                                   h_paper=h_paper, attach=attach, layer=layer_text)
    else:
        al = "left" if direction > 0 else "right"
        cv.text(tx, ty, text, h=h_paper, layer=layer_text, align=al)


def draw_dim_chain(
    cv: CadCanvas,
    coords_paper: Sequence[float],
    anchor_paper: float,
    offset_paper: float,
    horizontal: bool = True,
    labels: Optional[Sequence[str]] = None,
    scale_for_auto_label: float = 50.0,
    h_paper: float = 1.9,
    arrow_len: float = 1.3,
    ext_overhang: float = 1.2,
    layer: str = "标注",
):
    """C05 船体标准连续尺寸链（仿 tpl_midship1 #110 底纵骨间距链与舱壁标高链）。

    horizontal=True: coords_paper 为 X 序列，尺寸线位于 y = anchor_paper + offset_paper；
    horizontal=False: coords_paper 为 Y 序列，尺寸线位于 x = anchor_paper + offset_paper。
    """
    pts = list(coords_paper)
    if len(pts) < 2:
        return
    sgn = 1.0 if offset_paper >= 0 else -1.0
    line_pos = anchor_paper + offset_paper
    ext_end = line_pos + sgn * ext_overhang

    # 延伸线
    for c in pts:
        if horizontal:
            cv.line((c, anchor_paper + sgn * 0.6), (c, ext_end), layer=layer)
        else:
            cv.line((anchor_paper + sgn * 0.6, c), (ext_end, c), layer=layer)

    # 尺寸主线 + 分段箭头 + 文字
    if horizontal:
        cv.line((pts[0], line_pos), (pts[-1], line_pos), layer=layer)
    else:
        cv.line((line_pos, pts[0]), (line_pos, pts[-1]), layer=layer)

    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        span = abs(b - a)
        mid = 0.5 * (a + b)
        lab = labels[i] if (labels is not None and i < len(labels)) else f"{int(round(span * scale_for_auto_label))}"
        if horizontal:
            p_a, p_b = (a, line_pos), (b, line_pos)
            if span >= arrow_len * 2.4:
                cv.arrow(p_a, p_b, length=arrow_len, layer=layer)
                cv.arrow(p_b, p_a, length=arrow_len, layer=layer)
            else:
                cv.line((a - 0.5, line_pos - 0.5), (a + 0.5, line_pos + 0.5), layer=layer)
                cv.line((b - 0.5, line_pos - 0.5), (b + 0.5, line_pos + 0.5), layer=layer)
            cv.text(mid, line_pos + 0.55, lab, h=h_paper, layer="文字", align="bc")
        else:
            p_a, p_b = (line_pos, a), (line_pos, b)
            if span >= arrow_len * 2.4:
                cv.arrow(p_a, p_b, length=arrow_len, layer=layer)
                cv.arrow(p_b, p_a, length=arrow_len, layer=layer)
            else:
                cv.line((line_pos - 0.5, a - 0.5), (line_pos + 0.5, a + 0.5), layer=layer)
                cv.line((line_pos - 0.5, b - 0.5), (line_pos + 0.5, b + 0.5), layer=layer)
            cv.text(line_pos - 0.65, mid, lab, h=h_paper, layer="文字", align="bc", rot=90.0)


def draw_section_cut_mark(
    cv: CadCanvas,
    p1: Pt,
    p2: Pt,
    label: str,
    view_dir: Pt,
    bar_len: float = 3.2,
    arrow_len: float = 2.8,
):
    """C06 剖切符号 A-A / B-B（仿 tpl_midship1 #110，粗短切线 + 投射方向箭头 + 字母）。"""
    vlen = math.hypot(view_dir[0], view_dir[1])
    vx, vy = view_dir[0] / vlen, view_dir[1] / vlen
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    slen = math.hypot(dx, dy)
    ux, uy = dx / slen, dy / slen

    for end_pt, sgn in ((p1, -1.0), (p2, 1.0)):
        b_out = (end_pt[0] + sgn * ux * bar_len, end_pt[1] + sgn * uy * bar_len)
        cv.line(end_pt, b_out, layer="粗实线")
        a_tip = (b_out[0] + vx * arrow_len, b_out[1] + vy * arrow_len)
        cv.line(b_out, a_tip, layer="标注")
        cv.arrow(a_tip, b_out, length=1.3, layer="标注")
        lx = a_tip[0] + vx * 1.4
        ly = a_tip[1] + vy * 1.4
        cv.text(lx, ly, label, h=2.6, layer="文字", align="mc")


def draw_wave_break(cv: CadCanvas, p1: Pt, p2: Pt, amp_paper: float = 0.65, waves: float = 2.0, n: int = 24):
    """C07a 标准波浪形结构折断线（细实线）。"""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    L = math.hypot(dx, dy)
    if L < 1e-6:
        return
    nx, ny = -dy / L, dx / L
    pts = []
    for i in range(n + 1):
        t = i / n
        off = amp_paper * math.sin(2.0 * math.pi * waves * t)
        pts.append((p1[0] + dx * t + nx * off, p1[1] + dy * t + ny * off))
    cv.polyline(pts, layer="细实线", close=False)


def draw_node_circle(
    cv: CadCanvas,
    cx: float,
    cy: float,
    r_paper: float,
    roman: str,
    elbow_paper: Pt,
    note: str = "详见放大图",
    direction: Optional[int] = None,
):
    """C07b 节点放大圈（如 Ⅰ 详见放大图，原院细实线圈 + 折线引出 + 上下标注）。"""
    cv.circle((cx, cy), r_paper, layer="细实线")
    dx, dy = elbow_paper[0] - cx, elbow_paper[1] - cy
    d = math.hypot(dx, dy)
    p_edge = (cx + dx / max(1e-6, d) * r_paper, cy + dy / max(1e-6, d) * r_paper)
    if direction is None:
        direction = 1 if elbow_paper[0] >= cx else -1
    shelf = 12.5
    p_end = (elbow_paper[0] + direction * shelf, elbow_paper[1])
    cv.polyline([p_edge, elbow_paper, p_end], layer="标注", close=False)
    mid_x = 0.5 * (elbow_paper[0] + p_end[0])
    cv.text(mid_x, elbow_paper[1] + 0.9, roman, h=2.6, layer="文字", align="bc")
    cv.text(mid_x, elbow_paper[1] - 0.9, note, h=2.1, layer="文字", align="tc")


# =============================================================================
# Group B: 《基本结构图》全零部件参数化库 (C08 – C17)
# =============================================================================
# 源自 tpl_basic3.dxf 实测归一化 4 叶斜桨型线（相对桨毂中心 (0,0)，以半径 R_prop 归一化）
_PROP_HUB_NORM = {
    "x_cap_tip": -0.4761,
    "r_cap_tip": 0.0290,
    "x_hub_aft": -0.2722,
    "r_hub_aft": 0.0982,
    "x_hub_fwd": 0.2722,
    "r_hub_fwd": 0.2019,
    "x_boss_aft": 0.3237,
    "x_boss_fwd": 0.5398,
    "r_neck": 0.1360,
    "x_sternpost": 0.6520,
}

# 6 条真实斜叶水动力光滑型线（上叶前后缘、下叶前后缘、水平侧叶前后缘）
_PROP_BLADES_NORM: List[List[Pt]] = [
    # 0: 水平侧叶上轮廓
    [(-0.2200, 0.2803), (-0.2187, 0.2990), (-0.2081, 0.3163), (-0.1861, 0.3325),
     (-0.1616, 0.3351), (-0.1350, 0.3284), (-0.1066, 0.3167), (-0.0335, 0.2846),
     (0.0429, 0.2508), (0.1177, 0.2171), (0.1858, 0.1855)],
    # 1: 水平侧叶斜跨桨毂下轮廓
    [(-0.2200, 0.2803), (-0.2087, 0.2403), (-0.1667, 0.1658), (-0.0690, 0.0376),
     (0.0250, -0.0720), (0.1107, -0.1711)],
    # 2: 下叶随边（左缘，带后掠叶梢）
    [(0.0263, -0.9527), (0.0040, -0.9848), (-0.0199, -0.9999), (-0.0694, -0.9905),
     (-0.1161, -0.9472), (-0.1541, -0.8931), (-0.1770, -0.8509), (-0.1908, -0.8161),
     (-0.2032, -0.7592), (-0.2200, -0.6337), (-0.2300, -0.5136), (-0.2312, -0.3989),
     (-0.2214, -0.2895), (-0.2043, -0.2012), (-0.1834, -0.1151)],
    # 3: 下叶导边（右缘）
    [(0.0263, -0.9527), (0.0367, -0.9113), (0.0560, -0.8311), (0.0757, -0.7283),
     (0.0818, -0.6698), (0.0979, -0.5479), (0.1228, -0.4267), (0.1532, -0.3060),
     (0.1858, -0.1854)],
    # 4: 上叶导边（右缘）
    [(0.0263, 0.9527), (0.0367, 0.9113), (0.0560, 0.8311), (0.0757, 0.7283),
     (0.0818, 0.6698), (0.0979, 0.5479), (0.1228, 0.4268), (0.1532, 0.3061),
     (0.1858, 0.1855)],
    # 5: 上叶随边（左缘，带后掠叶梢）
    [(0.0263, 0.9527), (0.0040, 0.9849), (-0.0199, 1.0000), (-0.0694, 0.9905),
     (-0.1161, 0.9473), (-0.1541, 0.8932), (-0.1770, 0.8510), (-0.1908, 0.8161),
     (-0.2032, 0.7592), (-0.2200, 0.6337), (-0.2300, 0.5137), (-0.2312, 0.3990),
     (-0.2214, 0.2896), (-0.2043, 0.2012), (-0.1834, 0.1151)],
]


def draw_propeller_assembly(
    cv: CadCanvas,
    tf: Transform,
    x_prop_mm: float,
    z_shaft_mm: float,
    D_prop_mm: float,
    x_sternpost_mm: Optional[float] = None,
    layer: str = "细双点",
    draw_centerlines: bool = True,
):
    """C08 标准四叶斜桨 + 导流帽 + 锥形桨毂 + 尾轴出口毂/轴颈总成（实船 mm 参数化）。

    直接缩放自 tpl_basic3.dxf 实测水动力样条，任意船径 D_prop_mm（1.2m~3.2m）均自动保真。
    默认船尾在左（-x）、船首在右（+x）；自动适配 Transform。
    """
    R = 0.5 * float(D_prop_mm)
    h = _PROP_HUB_NORM

    def P(u: float, v: float) -> Pt:
        return tf.pt(x_prop_mm + u * R, z_shaft_mm + v * R)

    # 1) 导流帽（左尖端圆角锥台）
    cap_pts = [
        P(h["x_hub_aft"], h["r_hub_aft"]),
        P(h["x_cap_tip"], h["r_cap_tip"]),
        P(h["x_cap_tip"] - 0.025, 0.0),
        P(h["x_cap_tip"], -h["r_cap_tip"]),
        P(h["x_hub_aft"], -h["r_hub_aft"]),
    ]
    cv.polyline(cap_pts, layer=layer, close=True)

    # 2) 锥形桨毂（含与叶片衔接的上下斜边及前后端面）
    hub_pts = [
        P(h["x_hub_aft"], h["r_hub_aft"]),
        P(h["x_hub_fwd"], h["r_hub_fwd"]),
        P(h["x_hub_fwd"], -h["r_hub_fwd"]),
        P(h["x_hub_aft"], -h["r_hub_aft"]),
    ]
    cv.polyline(hub_pts, layer=layer, close=True)

    # 3) 防缠网间隙 + 尾轴出口法兰毂
    boss_pts = [
        P(h["x_boss_aft"], h["r_hub_fwd"]),
        P(h["x_boss_fwd"], h["r_hub_fwd"]),
        P(h["x_boss_fwd"], -h["r_hub_fwd"]),
        P(h["x_boss_aft"], -h["r_hub_fwd"]),
    ]
    cv.polyline(boss_pts, layer=layer, close=True)

    # 4) 尾轴管轴颈延伸至尾柱 / 尾轴架
    x_post_u = (x_sternpost_mm - x_prop_mm) / R if x_sternpost_mm is not None else h["x_sternpost"]
    if x_post_u > h["x_boss_fwd"] + 0.02:
        cv.line(P(h["x_boss_fwd"], h["r_neck"]), P(x_post_u, h["r_neck"]), layer=layer)
        cv.line(P(h["x_boss_fwd"], -h["r_neck"]), P(x_post_u, -h["r_neck"]), layer=layer)

    # 5) 4 片真实斜叶样条轮廓（上下叶 + 水平透视侧叶）
    for curve in _PROP_BLADES_NORM:
        cv.polyline([P(u, v) for u, v in curve], layer=layer, close=False)

    # 6) 尾轴中心线 + 桨盘面垂线
    if draw_centerlines:
        cv.line(P(h["x_cap_tip"] - 0.35, 0.0), P(max(x_post_u, h["x_boss_fwd"]) + 0.45, 0.0), layer="中心线")
        cv.line(P(0.0, -1.18), P(0.0, 1.18), layer="中心线")


def draw_rudder_and_solepiece(
    cv: CadCanvas,
    tf: Transform,
    x_stock_mm: float,
    z_bot_mm: float,
    z_top_aft_mm: float,
    z_top_fwd_mm: float,
    chord_aft_mm: float,
    chord_fwd_mm: float,
    x_sternpost_mm: float,
    z_hull_at_stock_mm: float,
    z_hull_at_post_mm: float,
    z_hull_fn: Optional[Callable[[float], float]] = None,
    sole_depth_mm: float = 200.0,
    sole_thick_mm: float = 75.0,
    stock_dia_mm: float = 110.0,
    draw_aperture: bool = True,
    layer: str = "细双点",
):
    """C09 平衡舵叶 + 舵杆法兰 + 舵杆筒 + 尾柱底踵 + 螺旋桨窗总成（实船 mm 参数化）。

    严格按 tpl_basic3.dxf 实测圆角与承座结构生成：
    - 若传入 z_hull_fn(x)，自动保证舵顶、尾框桨窗顶与尾柱完全贴死船底型线下方（绝不穿出船底）；
    - 底踵内外双线同心圆弧平滑弯升对接尾柱。
    """
    x_aft = x_stock_mm - chord_aft_mm
    x_fwd = x_stock_mm + chord_fwd_mm
    if z_hull_fn is not None:
        z_hull_at_stock_mm = float(z_hull_fn(x_stock_mm))
        z_hull_at_post_mm = float(z_hull_fn(x_sternpost_mm))
        z_top_aft_mm = min(z_top_aft_mm, float(z_hull_fn(x_aft)) - 120.0)
        z_top_fwd_mm = min(z_top_fwd_mm, float(z_hull_fn(x_fwd)) - 140.0)
    r_at = min(300.0, 0.25 * chord_aft_mm)
    r_ab = min(200.0, 0.20 * chord_aft_mm)
    r_ft = min(150.0, 0.25 * chord_fwd_mm)
    r_fb = min(150.0, 0.25 * chord_fwd_mm)

    # 1) 舵叶闭合圆角轮廓（斜顶边贴合尾底斜率）
    x_palm_l = x_stock_mm - 1.3 * stock_dia_mm
    x_palm_r = x_stock_mm + 1.3 * stock_dia_mm
    rudder_pts = []
    rudder_pts.extend(_arc_pts(x_aft + r_ab, z_bot_mm + r_ab, r_ab, 180.0, 270.0, 8))
    rudder_pts.extend(_arc_pts(x_fwd - r_fb, z_bot_mm + r_fb, r_fb, 270.0, 360.0, 8))
    rudder_pts.extend(_arc_pts(x_fwd - r_ft, z_top_fwd_mm - r_ft, r_ft, 0.0, 90.0, 8))
    rudder_pts.append((x_palm_l, z_top_fwd_mm))
    rudder_pts.append((x_palm_l, z_top_fwd_mm + 50.0))
    rudder_pts.extend(_arc_pts(x_aft + r_at, z_top_aft_mm - r_at, r_at, 90.0, 180.0, 8))
    cv.polyline(tf.pts(rudder_pts), layer=layer, close=True)

    # 2) 舵杆耦合水平法兰盘 (palm) + 双线舵杆上升至船底外板
    palm_h = 50.0
    cv.polyline(tf.pts([
        (x_palm_l + 30.0, z_top_fwd_mm), (x_palm_r, z_top_fwd_mm),
        (x_palm_r, z_top_fwd_mm + palm_h), (x_palm_l + 30.0, z_top_fwd_mm + palm_h),
    ]), layer=layer, close=True)
    hs = 0.5 * stock_dia_mm
    cv.line(tf.pt(x_stock_mm - hs, z_top_fwd_mm + palm_h), tf.pt(x_stock_mm - hs, z_hull_at_stock_mm), layer=layer)
    cv.line(tf.pt(x_stock_mm + hs, z_top_fwd_mm + palm_h), tf.pt(x_stock_mm + hs, z_hull_at_stock_mm), layer=layer)
    cv.line(tf.pt(x_stock_mm, z_bot_mm - sole_depth_mm - 160.0),
            tf.pt(x_stock_mm, z_hull_at_stock_mm + 700.0), layer="中心线")

    # 3) 舵底销 (pintle) + 双线尾柱底踵 (solepiece) 同心圆弧闭环绕至尾柱
    z_pin_bot = z_bot_mm - 70.0
    z_sole_top = z_bot_mm - sole_depth_mm + sole_thick_mm
    z_sole_bot = z_bot_mm - sole_depth_mm
    hp = 0.42 * stock_dia_mm
    cv.line(tf.pt(x_stock_mm - hp, z_bot_mm), tf.pt(x_stock_mm - hp, z_pin_bot), layer=layer)
    cv.line(tf.pt(x_stock_mm + hp, z_bot_mm), tf.pt(x_stock_mm + hp, z_pin_bot), layer=layer)

    r_turn_out = min(300.0, 0.35 * max(200.0, x_sternpost_mm - x_fwd))
    r_turn_in = max(60.0, r_turn_out - sole_thick_mm)
    sole_outer = [
        (x_stock_mm - 0.85 * stock_dia_mm, z_pin_bot),
        (x_stock_mm - 0.85 * stock_dia_mm, z_sole_bot + 50.0),
    ]
    sole_outer.extend(_arc_pts(x_stock_mm - 0.85 * stock_dia_mm + 50.0, z_sole_bot + 50.0, 50.0, 180.0, 270.0, 6))
    sole_outer.extend(_arc_pts(x_sternpost_mm - r_turn_out, z_sole_bot + r_turn_out, r_turn_out, 270.0, 360.0, 8))
    sole_outer.append((x_sternpost_mm, z_hull_at_post_mm))
    cv.polyline(tf.pts(sole_outer), layer=layer, close=False)

    sole_inner = [
        (x_stock_mm - 0.85 * stock_dia_mm, z_pin_bot),
        (x_stock_mm + 0.85 * stock_dia_mm, z_pin_bot),
        (x_stock_mm + 0.85 * stock_dia_mm, z_sole_top + 20.0),
    ]
    sole_inner.extend(_arc_pts(x_stock_mm + 0.85 * stock_dia_mm + 20.0, z_sole_top + 20.0, 20.0, 180.0, 270.0, 5))
    sole_inner.extend(_arc_pts(x_sternpost_mm - r_turn_out, z_sole_bot + r_turn_out, r_turn_in, 270.0, 360.0, 8))
    z_post_in = float(z_hull_fn(x_sternpost_mm - sole_thick_mm)) if z_hull_fn is not None else z_hull_at_post_mm
    sole_inner.append((x_sternpost_mm - sole_thick_mm, z_post_in))
    cv.polyline(tf.pts(sole_inner), layer=layer, close=False)

    # 4) 螺旋桨尾框窗（顶边严格贴合尾底斜线下方，绝不穿出船底）
    if draw_aperture and x_sternpost_mm - x_fwd > 700.0:
        x_ap_aft = x_fwd + 180.0
        x_ap_fwd = x_sternpost_mm - sole_thick_mm - 120.0
        r_ap = min(240.0, 0.25 * (x_ap_fwd - x_ap_aft))
        z_ap_bot = z_sole_top
        z_ap_top_a = (float(z_hull_fn(x_ap_aft)) - 60.0) if z_hull_fn is not None else (z_hull_at_stock_mm - 180.0)
        z_ap_top_f = (float(z_hull_fn(x_ap_fwd)) - 60.0) if z_hull_fn is not None else (z_hull_at_post_mm - 60.0)
        if z_ap_top_f > z_ap_bot + 2.2 * r_ap:
            ap_pts = []
            ap_pts.extend(_arc_pts(x_ap_aft + r_ap, z_ap_bot + r_ap, r_ap, 180.0, 270.0, 7))
            ap_pts.extend(_arc_pts(x_ap_fwd - r_ap, z_ap_bot + r_ap, r_ap, 270.0, 360.0, 7))
            ap_pts.extend(_arc_pts(x_ap_fwd - r_ap, z_ap_top_f - r_ap, r_ap, 0.0, 75.0, 7))
            ap_pts.extend(_arc_pts(x_ap_aft + r_ap, z_ap_top_a - r_ap, r_ap, 75.0, 180.0, 7))
            cv.polyline(tf.pts(ap_pts), layer=layer, close=True)


def draw_floor_envelope_band(
    cv: CadCanvas,
    tf: Transform,
    x_frames_mm: Sequence[float],
    z_keel_fn: Callable[[float], float],
    h_floor_fn: Callable[[float], float],
    strong_xs: Optional[Sequence[float]] = None,
    flange_w_mm: float = 80.0,
    style: str = "L",
    ord_ratio: float = 0.52,
    skip_ranges: Sequence[Tuple[float, float]] = (),
):
    """C10 中纵剖面船底实肋板包络带（支持 tpl_basic3 的 'L' 样式与 tpl_basic1 block 10000 的 'T_alt' 样式）。

    - style="L" (tpl_basic3): 光滑肋板顶包络线 + 每肋竖板顶部 80 mm 单侧折边；
    - style="T_alt" (tpl_basic1): 光滑肋板顶包络线 + 强肋位全高 T 形面板 (150 mm) 与普通肋位矮 T 形面板交替。
    """
    xs = sorted(float(x) for x in x_frames_mm)
    if len(xs) < 2:
        return
    strong_set = set(round(float(x), 1) for x in (strong_xs or []))

    # 1) 光滑肋板顶包络线（粗实线连续分段，避开 skip_ranges）
    seg = []
    for x in xs:
        if any(a < x < b for a, b in skip_ranges):
            if len(seg) >= 2:
                cv.polyline(tf.pts(seg), layer="粗实线", close=False)
            seg = []
            continue
        seg.append((x, z_keel_fn(x) + h_floor_fn(x)))
    if len(seg) >= 2:
        cv.polyline(tf.pts(seg), layer="粗实线", close=False)

    # 2) 逐肋竖向肋板
    for x in xs:
        if any(a < x < b for a, b in skip_ranges):
            continue
        zb = z_keel_fn(x)
        hf = h_floor_fn(x)
        is_strong = round(x, 1) in strong_set
        if style == "T_alt":
            h_draw = hf if is_strong else hf * ord_ratio
            zt = zb + h_draw
            hw = 0.5 * max(flange_w_mm, 140.0)
            ly = "粗实线" if is_strong else "细实线"
            cv.line(tf.pt(x, zb), tf.pt(x, zt), layer=ly)
            cv.line(tf.pt(x - hw, zt), tf.pt(x + hw, zt), layer="粗实线")
        else:
            zt = zb + hf
            ly = "粗实线" if is_strong else "细实线"
            cv.polyline(tf.pts([(x, zb), (x, zt), (x + flange_w_mm, zt)]), layer=ly, close=False)


def draw_stem_band_and_breasthooks(
    cv: CadCanvas,
    tf: Transform,
    stem_outer_mm: Sequence[Pt],
    band_w_mm: float = 380.0,
    hook_zs_mm: Optional[Sequence[float]] = None,
):
    """C11 首柱平行双线结构带 + 胸肋板/水平扶强材（实测自 tpl_basic3_bow.png）。

    stem_outer_mm 需按从底至顶顺序排列 [(x0,z0), ..., (xn,zn)]。
    """
    pts = list(stem_outer_mm)
    if len(pts) < 2:
        return
    inner = []
    for i, (x, z) in enumerate(pts):
        if i == 0:
            dx, dz = pts[1][0] - x, pts[1][1] - z
        elif i == len(pts) - 1:
            dx, dz = x - pts[i - 1][0], z - pts[i - 1][1]
        else:
            dx, dz = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dz)
        if ln < 1e-6:
            continue
        # 指向船内侧（-x 方向）法向量
        nx, nz = -dz / ln, dx / ln
        if nx > 0:
            nx, nz = -nx, -nz
        inner.append((x + nx * band_w_mm, z + nz * band_w_mm))
    cv.polyline(tf.pts(inner), layer="粗实线", close=False)
    cv.line(tf.pt(*pts[0]), tf.pt(*inner[0]), layer="粗实线")
    cv.line(tf.pt(*pts[-1]), tf.pt(*inner[-1]), layer="粗实线")

    # 胸肋板（法向跨越首柱双线带）
    if hook_zs_mm is None:
        z_lo, z_hi = pts[0][1] + 500.0, pts[-1][1] - 400.0
        n_hooks = max(3, int((z_hi - z_lo) / 900.0))
        hook_zs_mm = [z_lo + (z_hi - z_lo) * (i + 0.5) / n_hooks for i in range(n_hooks)]

    def interp_x(curve: Sequence[Pt], z_t: float) -> Optional[float]:
        for j in range(len(curve) - 1):
            z1, z2 = curve[j][1], curve[j + 1][1]
            if (z1 <= z_t <= z2) or (z2 <= z_t <= z1):
                if abs(z2 - z1) < 1e-6:
                    return curve[j][0]
                t = (z_t - z1) / (z2 - z1)
                return curve[j][0] + t * (curve[j + 1][0] - curve[j][0])
        return None

    for zh in hook_zs_mm:
        xo = interp_x(pts, zh)
        xi = interp_x(inner, zh)
        if xo is not None and xi is not None:
            cv.line(tf.pt(xi, zh), tf.pt(xo, zh), layer="粗实线")


def draw_flanged_bracket(
    cv: CadCanvas,
    tf: Transform,
    vx_mm: float,
    vy_mm: float,
    dx: float,
    dy: float,
    leg_x_mm: float = 300.0,
    leg_y_mm: float = 300.0,
    toe_mm: float = 20.0,
    flange_vis_mm: float = 28.0,
    scallop_r_mm: float = 20.0,
    layer: str = "细实线",
):
    """C18 标准带折边三角形肘板 + 角隅 R20 流水/通焊孔（实测自 tpl_midship1 #81/#89）。

    (vx_mm, vy_mm): 直角交点（实船 mm）；
    dx, dy ∈ {-1, +1}: 肘板两条直角边伸展方向；
    leg_x_mm, leg_y_mm: 肘板两臂长（如 150×150 或 300×300）；
    toe_mm: 端部 20 mm 切趾；flange_vis_mm: 平行内折边线投影间距（~20–28 mm）；scallop_r_mm: 角隅圆弧半径。
    """
    sx = 1.0 if dx >= 0 else -1.0
    sy = 1.0 if dy >= 0 else -1.0
    lx = max(leg_x_mm, toe_mm + flange_vis_mm + 20.0)
    ly = max(leg_y_mm, toe_mm + flange_vis_mm + 20.0)

    # 1) 外斜边（带 20 mm 端部趾高垂直小段，闭死在两构件面上）
    p_x0 = (vx_mm + sx * lx, vy_mm)
    p_x1 = (vx_mm + sx * lx, vy_mm + sy * toe_mm)
    p_y1 = (vx_mm + sx * toe_mm, vy_mm + sy * ly)
    p_y0 = (vx_mm, vy_mm + sy * ly)
    cv.polyline(tf.pts([p_x0, p_x1, p_y1, p_y0]), layer=layer, close=False)

    # 2) 平行折边线（内缩 flange_vis_mm）
    hx, hy = p_y1[0] - p_x1[0], p_y1[1] - p_x1[1]
    hlen = math.hypot(hx, hy)
    if hlen > 1e-6 and flange_vis_mm > 1.0:
        # 指向直角顶点 (vx, vy) 的单位法向量
        nx, ny = -hy / hlen, hx / hlen
        if (nx * (vx_mm - p_x1[0]) + ny * (vy_mm - p_x1[1])) < 0:
            nx, ny = -nx, -ny
        # 与两直角边的交点
        off_x = flange_vis_mm / max(0.2, abs(nx))
        off_y = flange_vis_mm / max(0.2, abs(ny))
        if lx - off_x > scallop_r_mm + 10.0 and ly - off_y > scallop_r_mm + 10.0:
            pf1 = (vx_mm + sx * (lx - off_x), vy_mm + sy * toe_mm)
            pf2 = (vx_mm + sx * toe_mm, vy_mm + sy * (ly - off_y))
            cv.line(tf.pt(*pf1), tf.pt(*pf2), layer=layer)

    # 3) 角隅 R20 通焊孔圆弧
    if scallop_r_mm > 1.0:
        r = min(scallop_r_mm, 0.25 * min(lx, ly))
        if sx > 0 and sy > 0:
            a0, a1 = 0.0, 90.0
        elif sx < 0 and sy > 0:
            a0, a1 = 90.0, 180.0
        elif sx < 0 and sy < 0:
            a0, a1 = 180.0, 270.0
        else:
            a0, a1 = 270.0, 360.0
        cv.polyline(tf.pts(_arc_pts(vx_mm, vy_mm, r, a0, a1, 8)), layer=layer, close=False)


def draw_side_bulkhead_with_brackets(
    cv: CadCanvas,
    tf: Transform,
    x_mm: float,
    z_bot_mm: float,
    z_top_mm: float,
    stiff_depth_mm: float = 160.0,
    stiff_side: float = -1.0,
    n_horiz_ticks: int = 5,
    top_bkt_mm: float = 350.0,
    bot_bkt_mm: float = 350.0,
    bkt_sides: Sequence[int] = (-1, 1),
    is_watertight: bool = True,
):
    """C12 中纵剖面横舱壁（双线板带 + 水平扶强材刻度 + 顶底折边三角形肘板，仿 tpl_basic3）。"""
    layer_main = "粗实线" if is_watertight else "粗双点"
    x_fl = x_mm + stiff_side * stiff_depth_mm
    cv.line(tf.pt(x_mm, z_bot_mm), tf.pt(x_mm, z_top_mm), layer=layer_main)
    cv.line(tf.pt(x_fl, z_bot_mm), tf.pt(x_fl, z_top_mm), layer="细实线")
    # 水平扶强材/桁材小横筋
    span = z_top_mm - z_bot_mm
    if span > 600.0 and n_horiz_ticks > 0:
        for i in range(1, n_horiz_ticks + 1):
            zh = z_bot_mm + span * i / (n_horiz_ticks + 1)
            cv.line(tf.pt(x_mm, zh), tf.pt(x_fl, zh), layer="细实线")
    # 顶底折边三角形肘板
    for sgn in bkt_sides:
        vx = x_fl if sgn * stiff_side > 0 else x_mm
        if top_bkt_mm > 50.0:
            draw_flanged_bracket(cv, tf, vx, z_top_mm, sgn, -1.0,
                                 leg_x_mm=top_bkt_mm, leg_y_mm=top_bkt_mm,
                                 toe_mm=20.0, flange_vis_mm=25.0, scallop_r_mm=0.0)
        if bot_bkt_mm > 50.0:
            draw_flanged_bracket(cv, tf, vx, z_bot_mm, sgn, 1.0,
                                 leg_x_mm=bot_bkt_mm, leg_y_mm=bot_bkt_mm,
                                 toe_mm=20.0, flange_vis_mm=25.0, scallop_r_mm=0.0)


def draw_deck_beam_lticks(
    cv: CadCanvas,
    tf: Transform,
    x_frames_mm: Sequence[float],
    z_deck_fn: Callable[[float], float],
    girder_depth_mm: float = 180.0,
    strong_xs: Optional[Sequence[float]] = None,
    ord_w_mm: float = 45.0,
    ord_h_mm: float = 70.0,
    strong_w_mm: float = 70.0,
    strong_h_mm: float = 180.0,
):
    """C13 中纵剖面甲板下纵桁 + 逐肋 L 形普通/强横梁剖切符号（实测自 tpl_basic3: 40×63 / 60×200）。"""
    xs = sorted(float(x) for x in x_frames_mm)
    if len(xs) < 2:
        return
    strong_set = set(round(float(x), 1) for x in (strong_xs or []))
    # 甲板纵桁下缘连续细实线
    cv.polyline(tf.pts([(x, z_deck_fn(x) - girder_depth_mm) for x in xs]), layer="细实线", close=False)
    for x in xs:
        zd = z_deck_fn(x)
        is_s = round(x, 1) in strong_set
        w, h = (strong_w_mm, strong_h_mm) if is_s else (ord_w_mm, ord_h_mm)
        cv.polyline(tf.pts([(x, zd), (x, zd - h), (x + w, zd - h)]), layer="粗实线", close=False)


def draw_deckhouse_side_structure(
    cv: CadCanvas,
    tf: Transform,
    tiers: Sequence[dict],
    x_frames_mm: Sequence[float],
):
    """C14 中纵剖面甲板室真实结构（仿 tpl_basic3：外围壁 + 顶纵桁 L-tick + 真实竖向支柱/舱壁带肘板 + 驾驶室前倾窗）。

    每个 tier 字典含：
      x_aft, x_fwd, z_bot_aft, z_bot_fwd, z_top_aft, z_top_fwd,
      web_xs (真实围壁/支柱 x 列表), overhang_aft (默认250), front_rake_mm (如驾驶室前倾180), label (舱名)。
    """
    for tier in tiers:
        xa, xf = float(tier["x_aft"]), float(tier["x_fwd"])
        zba, zbf = float(tier["z_bot_aft"]), float(tier["z_bot_fwd"])
        zta, ztf = float(tier["z_top_aft"]), float(tier["z_top_fwd"])
        rake = float(tier.get("front_rake_mm", 0.0))
        ovh = float(tier.get("overhang_aft", 220.0))

        def z_bot(x: float) -> float:
            t = (x - xa) / max(1e-6, xf - xa)
            return zba + t * (zbf - zba)

        def z_top(x: float) -> float:
            t = (x - xa) / max(1e-6, xf - xa)
            return zta + t * (ztf - zta)

        # 围壁闭合主轮廓（含顶部尾檐和前倾驾驶窗）
        poly = [(xa, zba), (xf, zbf), (xf + rake, ztf), (xa - ovh, zta), (xa, zta)]
        cv.polyline(tf.pts(poly), layer="粗实线", close=True)
        # 顶甲板下纵桁与每肋 L-tick
        in_xs = [x for x in x_frames_mm if xa + 50.0 < x < xf - 50.0]
        if len(in_xs) >= 2:
            draw_deck_beam_lticks(cv, tf, [xa] + in_xs + [xf], z_top, girder_depth_mm=140.0,
                                  ord_w_mm=40.0, ord_h_mm=60.0)
        # 真实内部结构围壁/强支柱（仅画实际设有的 2~3 道，绝不画等距假栅栏）
        for xw in tier.get("web_xs", []):
            zb, zt = z_bot(xw), z_top(xw)
            cv.line(tf.pt(xw, zb), tf.pt(xw, zt - 140.0), layer="粗实线")
            cv.line(tf.pt(xw + 60.0, zb), tf.pt(xw + 60.0, zt - 140.0), layer="细实线")
            draw_flanged_bracket(cv, tf, xw, zt - 140.0, -1.0, -1.0, 220.0, 220.0, 15.0, 18.0, 0.0)
            draw_flanged_bracket(cv, tf, xw + 60.0, zt - 140.0, 1.0, -1.0, 220.0, 220.0, 15.0, 18.0, 0.0)
        if tier.get("label"):
            # 自动避开内部支柱：选最宽净跨中点放置舱室名
            cuts = sorted([xa] + [float(w) for w in tier.get("web_xs", []) if xa < w < xf] + [xf])
            best_bay = max(zip(cuts[:-1], cuts[1:]), key=lambda ab: ab[1] - ab[0])
            x_lab = 0.5 * (best_bay[0] + best_bay[1])
            cx, cy = tf.pt(x_lab, 0.5 * (z_bot(x_lab) + z_top(x_lab)))
            draw_compartment_label(cv, cx, cy, tier["label"], h_paper=2.4, underline=True)


def draw_rounded_deck_opening(
    cv: CadCanvas,
    tf: Transform,
    cx_mm: float,
    cy_mm: float,
    w_mm: float,
    h_mm: float,
    r_mm: Optional[float] = None,
    label: Optional[str] = None,
    label_side: str = "top",
):
    """C15 甲板平面圆角出入口/人孔（实测自 tpl_basic3: R = min(W,H)/6 + 对角细叉线 + 贴边尺寸标注）。"""
    r = float(r_mm) if r_mm is not None else min(w_mm, h_mm) / 6.0
    hw, hh = 0.5 * w_mm, 0.5 * h_mm
    pts = []
    pts.extend(_arc_pts(cx_mm + hw - r, cy_mm + hh - r, r, 0.0, 90.0, 6))
    pts.extend(_arc_pts(cx_mm - hw + r, cy_mm + hh - r, r, 90.0, 180.0, 6))
    pts.extend(_arc_pts(cx_mm - hw + r, cy_mm - hh + r, r, 180.0, 270.0, 6))
    pts.extend(_arc_pts(cx_mm + hw - r, cy_mm - hh + r, r, 270.0, 360.0, 6))
    cv.polyline(tf.pts(pts), layer="粗实线", close=True)
    # 细实线对角叉线（从圆角弦心相连，避免冲出圆角外侧）
    off = r * 0.293
    cv.line(tf.pt(cx_mm - hw + off, cy_mm - hh + off), tf.pt(cx_mm + hw - off, cy_mm + hh - off), layer="细实线")
    cv.line(tf.pt(cx_mm - hw + off, cy_mm + hh - off), tf.pt(cx_mm + hw - off, cy_mm - hh + off), layer="细实线")
    if label:
        ly_off = hh + 160.0 if label_side == "top" else -(hh + 160.0)
        lx, ly = tf.pt(cx_mm, cy_mm + ly_off)
        cv.text(lx, ly, label, h=1.8, layer="文字", align=("bc" if label_side == "top" else "tc"))


def draw_engine_seating_plan(
    cv: CadCanvas,
    tf: Transform,
    x_aft_mm: float,
    x_fwd_mm: float,
    x_taper_a_mm: float,
    x_taper_b_mm: float,
    y_seat_centers_mm: Sequence[float],
    seat_half_w_mm: float = 350.0,
    y_cargo_girder_mm: float = 1850.0,
    dim_x_mm: Optional[float] = None,
):
    """C16 舱底图主机基座纵桁及折弯过渡段（实测自 tpl_basic3_deck_bot_aft.png）。"""
    for yc in y_seat_centers_mm:
        for sgn_side in (-1.0, 1.0):
            y_in = sgn_side * (abs(yc) - seat_half_w_mm)
            y_out = sgn_side * (abs(yc) + seat_half_w_mm)
            y_cg = sgn_side * abs(y_cargo_girder_mm)
            # 内纵桁（尾端直线 -> 折弯过渡 -> 对接货舱旁桁材）
            cv.polyline(tf.pts([
                (x_aft_mm, y_in), (x_taper_a_mm, y_in), (x_taper_b_mm, y_cg), (x_fwd_mm, y_cg)
            ]), layer="粗双点", close=False)
            # 外纵桁
            cv.polyline(tf.pts([
                (x_aft_mm, y_out), (x_fwd_mm, y_out)
            ]), layer="粗双点", close=False)
            # 轴中心线
            cv.line(tf.pt(x_aft_mm - 300.0, sgn_side * abs(yc)),
                    tf.pt(x_fwd_mm + 200.0, sgn_side * abs(yc)), layer="中心线")
    if dim_x_mm is not None and y_seat_centers_mm:
        y_ref = abs(y_seat_centers_mm[0])
        p0 = tf.pt(dim_x_mm, 0.0)
        p1 = tf.pt(dim_x_mm, y_ref)
        draw_dim_chain(cv, [p0[1], p1[1]], anchor_paper=p0[0], offset_paper=0.0,
                       horizontal=False, labels=[f"{int(round(y_ref))}"], h_paper=1.7)


def draw_hull_frame_lticks_plan(
    cv: CadCanvas,
    tf: Transform,
    x_frames_mm: Sequence[float],
    y_hb_fn: Callable[[float], float],
    tick_in_mm: float = 170.0,
    tick_flange_mm: float = 95.0,
):
    """C17 平面图舷侧肋骨 L 形剖切符号（仿 tpl_basic3 舱底图，两舷对称贴合船体外板）。"""
    for x in x_frames_mm:
        hb = y_hb_fn(x)
        if hb < tick_in_mm + 120.0:
            continue
        for sgn in (1.0, -1.0):
            y_out = sgn * hb
            y_in = sgn * (hb - tick_in_mm)
            cv.polyline(tf.pts([(x, y_out), (x, y_in), (x + tick_flange_mm, y_in)]),
                        layer="粗实线", close=False)


# =============================================================================
# Group C: 《中横剖面图》全零部件参数化库 (C19 – C22，C18 已定义于上)
# =============================================================================
def draw_racetrack_manhole_ring(
    cv: CadCanvas,
    tf: Transform,
    cx_mm: float,
    cy_mm: float,
    w_mm: float = 500.0,
    h_mm: float = 380.0,
    ring_t_mm: float = 22.0,
    draw_centerlines: bool = True,
):
    """C19 跑道形人孔/减轻孔 + 同心外圈扁钢加强环 + 十字中心线（实测自 tpl_midship1 350×450）。"""
    def stadium(w: float, h: float) -> List[Pt]:
        r = 0.5 * h
        flat = max(0.0, 0.5 * (w - h))
        pts = _arc_pts(cx_mm + flat, cy_mm, r, -90.0, 90.0, 10)
        pts.extend(_arc_pts(cx_mm - flat, cy_mm, r, 90.0, 270.0, 10))
        return pts

    # 内孔闭合轮廓
    cv.polyline(tf.pts(stadium(w_mm, h_mm)), layer="细实线", close=True)
    # 加强扁钢外环
    if ring_t_mm > 1.0:
        cv.polyline(tf.pts(stadium(w_mm + 2.0 * ring_t_mm, h_mm + 2.0 * ring_t_mm)),
                    layer="细实线", close=True)
    if draw_centerlines:
        ov = max(80.0, 0.18 * h_mm)
        cv.line(tf.pt(cx_mm - 0.5 * w_mm - ov, cy_mm), tf.pt(cx_mm + 0.5 * w_mm + ov, cy_mm), layer="中心线")
        cv.line(tf.pt(cx_mm, cy_mm - 0.5 * h_mm - ov), tf.pt(cx_mm, cy_mm + 0.5 * h_mm + ov), layer="中心线")


def draw_profile_section(
    cv: CadCanvas,
    tf: Transform,
    u_mm: float,
    v_mm: float,
    kind: str = "L",
    h_mm: float = 125.0,
    b_mm: float = 80.0,
    tw_mm: float = 22.0,
    tf_mm: float = 22.0,
    angle_deg: float = 0.0,
    mirror: bool = False,
    layer: str = "粗实线",
):
    """C20 标准船用型材剖切截面（角钢 L/Γ、T 型材、扁钢 FB、槽钢 C、圆管支柱 PIPE）。

    原点 (u_mm, v_mm) 位于构件焊于板面的基点，局部 +Y 垂直离开板面，angle_deg 控制旋转，mirror 左右翻折。
    """
    sx = -1.0 if mirror else 1.0

    def map_local(pts_local: Sequence[Pt]) -> List[Pt]:
        out = []
        for lx, ly in pts_local:
            rx, ry = _rot(sx * lx, ly, angle_deg)
            out.append(tf.pt(u_mm + rx, v_mm + ry))
        return out

    k = kind.upper()
    if k == "L":
        pts = [(0.0, 0.0), (tw_mm, 0.0), (tw_mm, h_mm - tf_mm),
               (b_mm, h_mm - tf_mm), (b_mm, h_mm), (0.0, h_mm)]
        cv.polyline(map_local(pts), layer=layer, close=True)
    elif k == "T":
        hw, hb = 0.5 * tw_mm, 0.5 * b_mm
        pts = [(-hw, 0.0), (hw, 0.0), (hw, h_mm - tf_mm), (hb, h_mm - tf_mm),
               (hb, h_mm), (-hb, h_mm), (-hb, h_mm - tf_mm), (-hw, h_mm - tf_mm)]
        cv.polyline(map_local(pts), layer=layer, close=True)
    elif k == "FB":
        hw = 0.5 * tw_mm
        pts = [(-hw, 0.0), (hw, 0.0), (hw, h_mm), (-hw, h_mm)]
        cv.polyline(map_local(pts), layer=layer, close=True)
    elif k == "C":
        pts = [(0.0, 0.0), (b_mm, 0.0), (b_mm, tf_mm), (tw_mm, tf_mm),
               (tw_mm, h_mm - tf_mm), (b_mm, h_mm - tf_mm), (b_mm, h_mm), (0.0, h_mm)]
        cv.polyline(map_local(pts), layer=layer, close=True)
    elif k == "PIPE":
        ro = 0.5 * h_mm
        ri = max(0.2 * ro, ro - tw_mm)
        c = tf.pt(u_mm, v_mm)
        cv.circle(c, tf.len_p(ro), layer=layer)
        cv.circle(c, tf.len_p(ri), layer="细实线")


def draw_coaming_and_stay_bracket(
    cv: CadCanvas,
    tf: Transform,
    y_inner_mm: float,
    z_deck_mm: float,
    h_coam_mm: float = 1000.0,
    t_vis_mm: float = 45.0,
    stay_b_mm: float = 400.0,
    stay_top_b_mm: float = 100.0,
    top_flange_w_mm: float = 140.0,
    has_stay: bool = True,
    horiz_bar_z_mm: float = 500.0,
):
    """C21 货舱口纵围板 + 顶部防撞槽钢/扁钢 + 梯形带折边围板肘板 + 水平扶强材（实测自 tpl_midship1 #81/#89）。"""
    z0, z1 = z_deck_mm, z_deck_mm + h_coam_mm
    # 1) 围板立板带（闭合双线）
    cv.polyline(tf.pts([
        (y_inner_mm, z0), (y_inner_mm + t_vis_mm, z0),
        (y_inner_mm + t_vis_mm, z1), (y_inner_mm, z1),
    ]), layer="粗实线", close=True)
    # 2) 顶部防撞压条（居中或外挑扁钢/槽钢）
    tf_h = 40.0
    cv.polyline(tf.pts([
        (y_inner_mm - 0.35 * top_flange_w_mm, z1),
        (y_inner_mm + t_vis_mm + 0.65 * top_flange_w_mm, z1),
        (y_inner_mm + t_vis_mm + 0.65 * top_flange_w_mm, z1 + tf_h),
        (y_inner_mm - 0.35 * top_flange_w_mm, z1 + tf_h),
    ]), layer="粗实线", close=True)
    # 3) 中高水平防挠扁钢（z0 + horiz_bar_z_mm）
    zh = z0 + horiz_bar_z_mm
    cv.polyline(tf.pts([
        (y_inner_mm + t_vis_mm, zh),
        (y_inner_mm + t_vis_mm + 120.0, zh),
        (y_inner_mm + t_vis_mm + 120.0, zh + 32.0),
        (y_inner_mm + t_vis_mm, zh + 32.0),
    ]), layer="粗实线", close=True)
    # 4) 外侧梯形带折边围板肘板（仅强框架或每隔 1~2 肋设置，外斜边 + 平行折边线）
    if has_stay:
        y_a = y_inner_mm + t_vis_mm
        p_bot = (y_a + stay_b_mm, z0)
        p_top = (y_a + stay_top_b_mm, z1 - 30.0)
        cv.polyline(tf.pts([(y_a, z1 - 30.0), p_top, p_bot, (y_a, z0)]), layer="细实线", close=False)
        # 平行折边线（内偏 28 mm）
        cv.line(tf.pt(p_top[0] - 28.0, p_top[1]), tf.pt(p_bot[0] - 28.0, p_bot[1]), layer="细实线")


def _hatch_poly_lines(cv: CadCanvas, poly: Sequence[Pt], spacing_paper: float = 1.6, angle_deg: float = 45.0, layer: str = "细实线"):
    """纯向量 45°/-45° 钢板剖面斜线填充（无需 AutoCAD HATCH 图案依赖，100% 确定性渲染）。"""
    if len(poly) < 3:
        return
    th = math.radians(angle_deg)
    ux, uy = math.cos(th), math.sin(th)
    nx, ny = -uy, ux
    projs = [x * nx + y * ny for x, y in poly]
    s0, s1 = min(projs), max(projs)
    n = max(1, int((s1 - s0) / spacing_paper))
    step = (s1 - s0) / (n + 1)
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
                cuts.append((x1 + (x2 - x1) * t) * ux + (y1 + (y2 - y1) * t) * uy)
        cuts.sort()
        for i in range(0, len(cuts) - 1, 2):
            if cuts[i + 1] - cuts[i] > 0.12:
                cv.line((s * nx + cuts[i] * ux, s * ny + cuts[i] * uy),
                        (s * nx + cuts[i + 1] * ux, s * ny + cuts[i + 1] * uy), layer=layer)


def draw_sheer_deck_weld_detail_1to3(
    cv: CadCanvas,
    cx_paper: float,
    cy_paper: float,
    t_sheer_mm: float = 11.0,
    t_deck_mm: float = 13.0,
    overlap_mm: float = 50.0,
    gap_mm: float = 2.0,
    detail_scale: float = 3.0,
    hatch_plates: bool = True,
):
    """C22a 1:3 舷顶列板与甲板边板焊接详图（融合 tpl_midship1 与 tpl_midship3 全部要素，完全参数化）。

    - 舷顶列板竖直延伸，顶端 R2 打磨圆角，顶部高出甲板边板上表面 overlap_mm (50 mm)；
    - 甲板边板水平左伸，右端 45° 坡口 + 2 mm 根部间隙 + 黑色实心焊缝 + 背面封底焊 (2 mm)；
    - 双方向对比 45°/-45° 钢板剖面斜线（实测自 tpl_midship3）、45° 弧形角度标注、双向 2 mm 间隙/封底焊尺寸、50 mm 竖向尺寸。
    """
    tf = Transform(cx_paper, cy_paper, detail_scale)
    h_down = 85.0
    l_deck = 115.0

    # 1) 舷顶列板（x ∈ [0, t_sheer]，y ∈ [-h_down, overlap_mm]，顶部两角 R2 圆角）
    r2 = min(2.0, 0.35 * t_sheer_mm)
    sheer_pts = [(0.0, -h_down)]
    sheer_pts.extend(_arc_pts(r2, overlap_mm - r2, r2, 180.0, 90.0, 5))
    sheer_pts.extend(_arc_pts(t_sheer_mm - r2, overlap_mm - r2, r2, 90.0, 0.0, 5))
    sheer_pts.append((t_sheer_mm, -h_down))
    cv.polyline(tf.pts(sheer_pts), layer="粗实线", close=False)
    if hatch_plates:
        _hatch_poly_lines(cv, tf.pts(sheer_pts), spacing_paper=1.9, angle_deg=45.0, layer="细实线")
    draw_wave_break(cv, tf.pt(-4.0, -h_down), tf.pt(t_sheer_mm + 4.0, -h_down), amp_paper=0.5, waves=1.5)

    # 2) 甲板边板（x ∈ [-l_deck, -gap_mm]，y ∈ [-t_deck_mm, 0]，右端 45° V 型坡口）
    bev = t_deck_mm - 2.0
    deck_pts = [
        (-l_deck, 0.0),
        (-gap_mm - bev, 0.0),
        (-gap_mm, -bev),
        (-gap_mm, -t_deck_mm),
        (-l_deck, -t_deck_mm),
    ]
    cv.polyline(tf.pts(deck_pts), layer="粗实线", close=False)
    if hatch_plates:
        _hatch_poly_lines(cv, tf.pts(deck_pts), spacing_paper=1.9, angle_deg=-45.0, layer="细实线")
    draw_wave_break(cv, tf.pt(-l_deck, 4.0), tf.pt(-l_deck, -t_deck_mm - 4.0), amp_paper=0.5, waves=1.5)

    # 3) 实心黑色焊缝坡口填充 + 底部封底焊三角
    cv.solid_quad(
        tf.pt(-gap_mm - bev, 0.0),
        tf.pt(0.0, 0.0),
        tf.pt(0.0, -t_deck_mm),
        tf.pt(-gap_mm, -bev),
        layer="粗实线",
    )
    cv.solid_tri(tf.pt(0.0, -t_deck_mm), tf.pt(-6.0, -t_deck_mm), tf.pt(0.0, -t_deck_mm - 6.0), layer="粗实线")
    # 坡口延长虚/细线 + 45° 弧形角度标注（源自 tpl_midship3）
    p_apex = tf.pt(0.0, -bev - gap_mm)
    cv.line(tf.pt(-gap_mm - bev, 0.0), tf.pt(-gap_mm - bev - 18.0, 18.0), layer="标注")
    r_ang = tf.len_p(28.0)
    cv.arc(p_apex, r_ang, 90.0, 135.0, layer="标注")
    ang_p1 = (p_apex[0] + r_ang * math.cos(math.radians(90.0)), p_apex[1] + r_ang * math.sin(math.radians(90.0)))
    ang_p2 = (p_apex[0] + r_ang * math.cos(math.radians(135.0)), p_apex[1] + r_ang * math.sin(math.radians(135.0)))
    cv.arrow(ang_p1, (ang_p1[0] - 2.0, ang_p1[1]), length=1.1, layer="标注")
    cv.arrow(ang_p2, (ang_p2[0] + 1.5, ang_p2[1] + 1.5), length=1.1, layer="标注")
    cv.text(p_apex[0] - r_ang * 0.48, p_apex[1] + r_ang * 1.15, "45°", h=1.8, layer="文字", align="bc")

    # 4) 精准标注：50、2(根部间隙)、2(封底焊)、R2、封底焊、甲板边板、舷顶列板
    draw_dim_chain(cv, [tf.pt(0, 0)[1], tf.pt(0, overlap_mm)[1]],
                   anchor_paper=tf.pt(t_sheer_mm, 0)[0], offset_paper=7.5,
                   horizontal=False, labels=[f"{int(round(overlap_mm))}"], h_paper=1.9)
    # 2 mm 根部钝边/间隙标注（右下方，源自 tpl_midship3）
    p_g1 = tf.pt(0.0, -bev)
    p_g2 = tf.pt(0.0, -t_deck_mm)
    gx = tf.pt(t_sheer_mm, 0)[0] + 4.5
    cv.line(p_g1, (gx + 1.5, p_g1[1]), layer="标注")
    cv.line(p_g2, (gx + 1.5, p_g2[1]), layer="标注")
    cv.line((gx, p_g1[1] + 2.5), (gx, p_g2[1] - 2.5), layer="标注")
    cv.arrow((gx, p_g1[1]), (gx, p_g1[1] + 2.5), length=1.0, layer="标注")
    cv.arrow((gx, p_g2[1]), (gx, p_g2[1] - 2.5), length=1.0, layer="标注")
    cv.text(gx + 1.2, 0.5 * (p_g1[1] + p_g2[1]), f"{int(round(gap_mm))}", h=1.8, layer="文字", align="ml")

    # R2 标注
    draw_leader_callout(cv, tf.pt(0.5 * t_sheer_mm, overlap_mm),
                        (tf.pt(0.5 * t_sheer_mm, overlap_mm)[0] + 5.5, tf.pt(0.5 * t_sheer_mm, overlap_mm)[1] + 7.0),
                        text="R2: 打磨、磨光、磨圆", h_paper=1.9)
    # 封底焊 + 底部 2 mm 焊脚标注
    draw_leader_callout(cv, tf.pt(-2.5, -t_deck_mm - 2.5),
                        (tf.pt(-35.0, -t_deck_mm - 22.0)[0], tf.pt(-35.0, -t_deck_mm - 22.0)[1]),
                        text="封底焊", direction=-1, h_paper=1.9)
    # 板名标注
    cv.text(tf.pt(-0.62 * l_deck, 4.0)[0], tf.pt(-0.62 * l_deck, 4.0)[1],
            f"甲板边板 t={int(round(t_deck_mm))}", h=2.0, layer="文字", align="bc")
    cv.text(tf.pt(t_sheer_mm + 4.5, -52.0)[0], tf.pt(t_sheer_mm + 4.5, -52.0)[1],
            f"舷顶列板 t={int(round(t_sheer_mm))}", h=2.0, layer="文字", align="left")
    # 标题
    cv.text(cx_paper - 8.0, tf.pt(0, overlap_mm)[1] + 13.5,
            "舷顶列板与甲板边板节点  1:3", h=2.5, layer="文字", align="center")


def draw_parametric_bracket_joint_1to30(
    cv: CadCanvas,
    cx_paper: float,
    cy_paper: float,
    title_roman: str,
    member_h_label: Tuple[str, str, str],
    member_v_label: Tuple[str, str, str],
    bracket_label: Tuple[str, str, str],
    leg_mm: float = 300.0,
    web_h_mm: float = 225.0,
    web_v_mm: float = 275.0,
    flip_x: float = 1.0,
    detail_scale: float = 30.0,
    has_lower_bracket: bool = False,
):
    """C22b 1:30 梁肘板/纵桁节点放大详图（完全参数化，适配任意船型的 Ⅰ/Ⅱ/Ⅲ/Ⅳ/Ⅴ 节点）。

    自动生成：外板/甲板双线带、纵横强构件腹板/面板、上下带折边三角形肘板 + R20 流水孔、
    端部 20/50 焊趾标注、波浪折断线及堆叠分式型材引出标注。
    """
    tf = Transform(cx_paper, cy_paper, detail_scale, flip_x=flip_x, flip_y=1.0)
    span_h = leg_mm + 450.0
    span_v_up = 380.0 if has_lower_bracket else 80.0
    span_v_dn = leg_mm + 420.0
    t_plate = 28.0
    t_fl = 24.0

    # 1) 竖向边板（外板或内舷板，x ∈ [0, t_plate]）
    cv.line(tf.pt(0.0, -span_v_dn), tf.pt(0.0, span_v_up), layer="粗实线")
    cv.line(tf.pt(t_plate, -span_v_dn), tf.pt(t_plate, span_v_up), layer="粗实线")
    draw_wave_break(cv, tf.pt(-40.0, -span_v_dn), tf.pt(web_v_mm + 60.0, -span_v_dn), amp_paper=0.45, waves=1.8)
    if has_lower_bracket:
        draw_wave_break(cv, tf.pt(-40.0, span_v_up), tf.pt(web_v_mm + 60.0, span_v_up), amp_paper=0.45, waves=1.8)

    # 2) 水平构件（甲板强横梁或舷侧纵桁，y ∈ [-web_h_mm, 0]）
    cv.line(tf.pt(t_plate, 0.0), tf.pt(span_h, 0.0), layer="粗实线")
    cv.line(tf.pt(t_plate, -t_plate), tf.pt(span_h, -t_plate), layer="粗实线")
    cv.line(tf.pt(web_v_mm, -web_h_mm), tf.pt(span_h, -web_h_mm), layer="粗实线")
    cv.line(tf.pt(web_v_mm, -web_h_mm + t_fl), tf.pt(span_h, -web_h_mm + t_fl), layer="细实线")
    draw_wave_break(cv, tf.pt(span_h, 50.0), tf.pt(span_h, -web_h_mm - 50.0), amp_paper=0.45, waves=1.8)

    # 3) 竖向强肋骨腹板与面板（x ∈ [t_plate, web_v_mm]）
    cv.line(tf.pt(web_v_mm, -span_v_dn), tf.pt(web_v_mm, -web_h_mm), layer="粗实线")
    cv.line(tf.pt(web_v_mm - t_fl, -span_v_dn), tf.pt(web_v_mm - t_fl, -web_h_mm), layer="细实线")
    if has_lower_bracket:
        cv.line(tf.pt(web_v_mm, 0.0), tf.pt(web_v_mm, span_v_up), layer="粗实线")
        cv.line(tf.pt(web_v_mm - t_fl, 0.0), tf.pt(web_v_mm - t_fl, span_v_up), layer="细实线")

    # 4) 主角隅带折边肘板（下角）+ 可选上角折边肘板
    draw_flanged_bracket(cv, tf, web_v_mm, -web_h_mm, 1.0, -1.0,
                         leg_x_mm=leg_mm, leg_y_mm=leg_mm, toe_mm=20.0, flange_vis_mm=26.0, scallop_r_mm=25.0)
    if has_lower_bracket:
        draw_flanged_bracket(cv, tf, web_v_mm, 0.0, 1.0, 1.0,
                             leg_x_mm=leg_mm * 0.85, leg_y_mm=leg_mm * 0.85,
                             toe_mm=20.0, flange_vis_mm=24.0, scallop_r_mm=25.0)

    # 5) 20 mm 切趾标注与堆叠型材引出标注
    p_bkt_mid = tf.pt(web_v_mm + 0.45 * leg_mm, -web_h_mm - 0.45 * leg_mm)
    draw_leader_callout(cv, p_bkt_mid, (p_bkt_mid[0] + flip_x * 6.5, p_bkt_mid[1] - 5.5),
                        stacked=bracket_label, direction=(1 if flip_x > 0 else -1), h_paper=2.0)
    p_h_mid = tf.pt(span_h - 140.0, -0.5 * web_h_mm)
    draw_leader_callout(cv, p_h_mid, (p_h_mid[0] + flip_x * 2.0, p_h_mid[1] + 6.5),
                        stacked=member_h_label, direction=(1 if flip_x > 0 else -1), h_paper=2.0)
    p_v_mid = tf.pt(0.5 * web_v_mm, -span_v_dn + 140.0)
    draw_leader_callout(cv, p_v_mid, (p_v_mid[0] - flip_x * 6.0, p_v_mid[1] - 2.0),
                        stacked=member_v_label, direction=(-1 if flip_x > 0 else 1), h_paper=2.0)

    # 6) 详图标题（罗马编号 + 横线 + 1:30）
    ty = tf.pt(0, span_v_up)[1] + 6.5
    tx = cx_paper + flip_x * 8.0
    cv.text(tx, ty + 1.0, title_roman, h=2.8, layer="文字", align="bc")
    cv.line((tx - 4.5, ty), (tx + 4.5, ty), layer="细实线")
    cv.text(tx, ty - 0.8, f"1:{int(round(detail_scale))}", h=2.2, layer="文字", align="tc")


# =============================================================================
# Group D: 补齐全部 6 份原院模板的剩余独有零部件 (C23 – C34)
# 覆盖：基本结构图1 (9,713实体) / 基本结构图2 (6,883实体) / 典型横剖图2 (1,307实体) / 横剖面图3 (1,128实体)
# =============================================================================
def draw_hatch_opening_with_inserts(
    cv: CadCanvas,
    tf: Transform,
    x_aft_mm: float,
    x_fwd_mm: float,
    half_b_mm: float,
    corner_r_mm: float = 900.0,
    insert_len_mm: float = 1200.0,
    insert_w_mm: float = 700.0,
    insert_t_mm: float = 18.0,
    label: Optional[str] = None,
    miter_seams: bool = True,
    show_radius_callout: bool = True,
):
    """C24 货舱口圆角开口 + 四角嵌补加厚角隅板 + 斜拼焊缝 + 半径标注 + 对角细长虚线尺寸（融合 tpl_basic1/2）。

    支持单货舱、双货舱（tpl_basic1）、三货舱（tpl_basic2）任意舱数重复调用。
    """
    r = float(corner_r_mm)
    pts = []
    pts.extend(_arc_pts(x_fwd_mm - r, half_b_mm - r, r, 0.0, 90.0, 10))
    pts.extend(_arc_pts(x_aft_mm + r, half_b_mm - r, r, 90.0, 180.0, 10))
    pts.extend(_arc_pts(x_aft_mm + r, -half_b_mm + r, r, 180.0, 270.0, 10))
    pts.extend(_arc_pts(x_fwd_mm - r, -half_b_mm + r, r, 270.0, 360.0, 10))
    cv.polyline(tf.pts(pts), layer="粗实线", close=True)

    # 贯通四角圆弧弦心的细双点/细实线对角线
    off = r * 0.293
    p_bl = tf.pt(x_aft_mm + off, -half_b_mm + off)
    p_tr = tf.pt(x_fwd_mm - off, half_b_mm - off)
    p_tl = tf.pt(x_aft_mm + off, half_b_mm - off)
    p_br = tf.pt(x_fwd_mm - off, -half_b_mm + off)
    cv.line(p_bl, p_tr, layer="细实线")
    cv.line(p_tl, p_br, layer="细实线")

    # 四角嵌补角隅加厚板（含 45° 斜接焊缝与 t=18 标号，源自 tpl_basic1/2）
    for sx, x_end in ((-1.0, x_aft_mm), (1.0, x_fwd_mm)):
        for sy in (-1.0, 1.0):
            y_e = sy * half_b_mm
            y_out = sy * (half_b_mm + insert_w_mm)
            x_in = x_end - sx * insert_len_mm
            x_out = x_end + sx * insert_w_mm
            if miter_seams:
                # 南京泛洋 tpl_basic2 样式：45° 斜接过渡板缝
                cv.polyline(tf.pts([
                    (x_in, y_e), (x_in - sx * 0.45 * insert_w_mm, y_out),
                    (x_out, y_out), (x_out, y_e - sy * 0.35 * insert_w_mm),
                ]), layer="粗实线", close=False)
            else:
                # 南京海辉 tpl_basic1 样式：直角矩形加厚嵌补板
                cv.polyline(tf.pts([
                    (x_in, y_e), (x_in, y_out), (x_out, y_out), (x_out, y_e),
                ]), layer="细实线", close=False)
            if sx < 0 and sy > 0:
                tx, ty = tf.pt(x_end - 0.35 * insert_len_mm, half_b_mm + 0.55 * insert_w_mm)
                cv.text(tx, ty, f"t={int(round(insert_t_mm))}", h=1.8, layer="文字", align="mc")

    # 左上角 R 半径箭头标注（源自 tpl_basic1 R1160）
    if show_radius_callout:
        cx_r, cy_r = x_aft_mm + r, half_b_mm - r
        px_arc = cx_r - r * math.cos(math.radians(45.0))
        py_arc = cy_r + r * math.sin(math.radians(45.0))
        p_c = tf.pt(cx_r, cy_r)
        p_a = tf.pt(px_arc, py_arc)
        cv.line(p_c, p_a, layer="标注")
        cv.arrow(p_a, p_c, length=1.2, layer="标注")
        cv.text(p_c[0] + 0.8, p_c[1] + 1.4,
                f"R{int(round(r))}", h=1.8, layer="文字", align="bl")

    # 沿主对角线标注货舱口尺寸（如 7400×29500 R900）
    if label:
        ang = math.degrees(math.atan2(p_tr[1] - p_bl[1], p_tr[0] - p_bl[0]))
        mx = 0.5 * (p_bl[0] + p_tr[0]) + 4.0
        my = 0.5 * (p_bl[1] + p_tr[1]) + 2.8
        cv.text(mx, my, label, h=2.3, layer="文字", align="bc", rot=ang)


def draw_tween_deck_platform_side(
    cv: CadCanvas,
    tf: Transform,
    x_aft_mm: float,
    x_fwd_mm: float,
    z_plat_mm: float,
    x_frames_mm: Sequence[float],
    girder_h_mm: float = 160.0,
    bkt_mm: float = 300.0,
):
    """C25 中纵剖面舱内平台甲板（机舱/舵机舱/首尖舱双层平台，源自 tpl_basic1）。"""
    cv.line(tf.pt(x_aft_mm, z_plat_mm), tf.pt(x_fwd_mm, z_plat_mm), layer="粗实线")
    in_xs = [x for x in x_frames_mm if x_aft_mm <= x <= x_fwd_mm]
    if len(in_xs) >= 2:
        draw_deck_beam_lticks(cv, tf, in_xs, lambda x: z_plat_mm, girder_depth_mm=girder_h_mm)
    else:
        cv.line(tf.pt(x_aft_mm, z_plat_mm - girder_h_mm), tf.pt(x_fwd_mm, z_plat_mm - girder_h_mm), layer="细实线")
    draw_flanged_bracket(cv, tf, x_aft_mm, z_plat_mm - girder_h_mm, 1.0, -1.0, bkt_mm, bkt_mm, 18.0, 22.0, 0.0)
    draw_flanged_bracket(cv, tf, x_fwd_mm, z_plat_mm - girder_h_mm, -1.0, -1.0, bkt_mm, bkt_mm, 18.0, 22.0, 0.0)


def draw_insert_plate_butt_weld_1to20(
    cv: CadCanvas,
    cx_paper: float,
    cy_paper: float,
    t_deck_mm: float = 12.0,
    t_insert_mm: float = 18.0,
    slope_ratio: float = 4.0,
    detail_scale: float = 2.0,
):
    """C26 角隅加厚板削斜 1:4 对接焊节点详图（源自 tpl_basic2 嵌于甲板图内的 1:20 节点）。

    自动根据薄板 t_deck_mm 与加厚角隅板 t_insert_mm 计算 1:4 削斜长度、60° 坡口、2 mm 钝边与双向 45° 剖面线。
    """
    tf = Transform(cx_paper, cy_paper, detail_scale)
    dt = max(2.0, t_insert_mm - t_deck_mm)
    l_chamfer = dt * slope_ratio
    l_side = 44.0
    gap = 2.0
    bev_half = 0.5 * (t_deck_mm - 2.0) * math.tan(math.radians(30.0))

    # 左侧普通甲板板 (t_deck)
    left_poly = [(-l_side, 0.0), (-gap * 0.5 - bev_half, 0.0), (-gap * 0.5, -(t_deck_mm - 2.0)),
                 (-gap * 0.5, -t_deck_mm), (-l_side, -t_deck_mm)]
    cv.polyline(tf.pts(left_poly), layer="粗实线", close=True)
    _hatch_poly_lines(cv, tf.pts(left_poly), spacing_paper=1.4, angle_deg=45.0, layer="细实线")

    # 右侧角隅加厚板 (t_insert，下平齐或上削斜 1:4 过渡)
    right_poly = [(gap * 0.5 + bev_half, 0.0), (gap * 0.5 + bev_half + l_chamfer, dt),
                  (gap * 0.5 + bev_half + l_chamfer + l_side, dt),
                  (gap * 0.5 + bev_half + l_chamfer + l_side, -t_deck_mm),
                  (gap * 0.5, -t_deck_mm), (gap * 0.5, -(t_deck_mm - 2.0))]
    cv.polyline(tf.pts(right_poly), layer="粗实线", close=True)
    _hatch_poly_lines(cv, tf.pts(right_poly), spacing_paper=1.4, angle_deg=-45.0, layer="细实线")

    # 实心焊缝（60° V 坡口）
    cv.solid_quad(tf.pt(-gap * 0.5 - bev_half, 0.0), tf.pt(gap * 0.5 + bev_half, 0.0),
                  tf.pt(gap * 0.5, -t_deck_mm), tf.pt(-gap * 0.5, -t_deck_mm), layer="粗实线")

    # 标注
    cv.text(cx_paper + 6.0, tf.pt(0, dt)[1] + 10.5, "角隅板焊接节点图  1:20", h=2.1, layer="文字", align="bc")
    cv.text(tf.pt(-0.68 * l_side, 3.0)[0], tf.pt(-0.68 * l_side, 3.0)[1],
            f"甲板板 t={int(round(t_deck_mm))}", h=1.8, layer="文字", align="bc")
    cv.text(tf.pt(l_chamfer + 0.68 * l_side, dt + 3.0)[0], tf.pt(l_chamfer + 0.68 * l_side, dt + 3.0)[1],
            f"角隅板 t={int(round(t_insert_mm))}", h=1.8, layer="文字", align="bc")
    cv.text(tf.pt(0.0, 9.0)[0], tf.pt(0.0, 9.0)[1], f"60° / 1:{int(round(slope_ratio))}", h=1.7, layer="文字", align="bc")


def draw_perforated_swash_grid(
    cv: CadCanvas,
    tf: Transform,
    x_cols_mm: Sequence[float],
    z_rows_mm: Sequence[float],
    hole_w_mm: float = 400.0,
    hole_h_mm: float = 600.0,
    z_min_fn: Optional[Callable[[float], float]] = None,
    z_max_fn: Optional[Callable[[float], float]] = None,
):
    """C27 首尖舱/制荡舱壁开孔格子墙（源自 tpl_basic2 block RK: 400×600 竖向跑道减轻孔+十字轴线）。"""
    for i in range(len(x_cols_mm) - 1):
        xm = 0.5 * (x_cols_mm[i] + x_cols_mm[i + 1])
        for j in range(len(z_rows_mm) - 1):
            zm = 0.5 * (z_rows_mm[j] + z_rows_mm[j + 1])
            # 交错排布（仿 tpl_basic2 首尖舱）
            zm_adj = zm + (0.18 * (z_rows_mm[j + 1] - z_rows_mm[j]) if (i % 2 == 1) else 0.0)
            if z_min_fn is not None and zm_adj - 0.55 * hole_h_mm < z_min_fn(xm):
                continue
            if z_max_fn is not None and zm_adj + 0.55 * hole_h_mm > z_max_fn(xm):
                continue
            draw_vertical_passage_hole(cv, tf, xm, zm_adj, w_mm=hole_w_mm, h_mm=hole_h_mm)


def draw_superstructure_deck_plan(
    cv: CadCanvas,
    tf: Transform,
    title: str,
    x_aft_mm: float,
    x_fwd_mm: float,
    half_b_mm: float,
    x_frames_mm: Sequence[float],
    girder_ys_mm: Sequence[float],
    spec_text: str,
    wing_x_start_mm: Optional[float] = None,
    wing_half_b_mm: Optional[float] = None,
):
    """C28 独立上层建筑各层甲板平面图（顶蓬/驾驶/居住甲板，源自 tpl_basic2 右侧附图）。

    若传入 wing_x_start_mm 与 wing_half_b_mm，自动绘制驾驶室梯形两翼翼桥！
    """
    if wing_x_start_mm is not None and wing_half_b_mm is not None and wing_half_b_mm > half_b_mm:
        poly = [
            (x_aft_mm, -half_b_mm), (wing_x_start_mm, -half_b_mm),
            (x_fwd_mm - 500.0, -wing_half_b_mm), (x_fwd_mm, -wing_half_b_mm),
            (x_fwd_mm, wing_half_b_mm), (x_fwd_mm - 500.0, wing_half_b_mm),
            (wing_x_start_mm, half_b_mm), (x_aft_mm, half_b_mm),
        ]
    else:
        poly = [(x_aft_mm, -half_b_mm), (x_fwd_mm, -half_b_mm),
                (x_fwd_mm, half_b_mm), (x_aft_mm, half_b_mm)]
    cv.polyline(tf.pts(poly), layer="粗实线", close=True)

    # CL 中心线
    cv.line(tf.pt(x_aft_mm - 600.0, 0.0), tf.pt(x_fwd_mm + 600.0, 0.0), layer="中心线")
    cv.text(*tf.pt(x_aft_mm - 800.0, 0.0), "CL", h=1.8, layer="文字", align="mr")
    cv.text(*tf.pt(x_fwd_mm + 800.0, 0.0), "CL", h=1.8, layer="文字", align="ml")

    # 逐肋普通横梁（细虚线）
    for xf in x_frames_mm:
        if x_aft_mm < xf < x_fwd_mm:
            hb_loc = half_b_mm
            if wing_x_start_mm is not None and wing_half_b_mm is not None and xf > wing_x_start_mm:
                t = min(1.0, (xf - wing_x_start_mm) / max(1.0, x_fwd_mm - 500.0 - wing_x_start_mm))
                hb_loc = half_b_mm + t * (wing_half_b_mm - half_b_mm)
            cv.line(tf.pt(xf, -hb_loc), tf.pt(xf, hb_loc), layer="细虚线")

    # 甲板纵桁（粗双点）
    for yg in girder_ys_mm:
        if abs(yg) < half_b_mm:
            cv.line(tf.pt(x_aft_mm, yg), tf.pt(x_fwd_mm, yg), layer="粗双点")

    # 上方下划线标题 + 下方规格栏
    max_hb = max(half_b_mm, wing_half_b_mm or half_b_mm)
    draw_compartment_label(cv, *tf.pt(0.5 * (x_aft_mm + x_fwd_mm), max_hb + 700.0), title, h_paper=2.4, underline=True)
    y_bar = -max_hb - 650.0
    cv.line(tf.pt(x_aft_mm, y_bar), tf.pt(x_fwd_mm, y_bar), layer="标注")
    cv.line(tf.pt(x_aft_mm, y_bar - 220.0), tf.pt(x_aft_mm, y_bar + 220.0), layer="标注")
    cv.line(tf.pt(x_fwd_mm, y_bar - 220.0), tf.pt(x_fwd_mm, y_bar + 220.0), layer="标注")
    cv.text(*tf.pt(0.5 * (x_aft_mm + x_fwd_mm), y_bar + 120.0), spec_text, h=1.75, layer="文字", align="bc")


def draw_boxed_x_marker(cv: CadCanvas, tf: Transform, cx_mm: float, cy_mm: float, w_mm: float = 120.0, h_mm: float = 420.0):
    """C29 平面图细实线矩形叉块标记（源自 tpl_basic2 block kk / 424234234，用于竖向支柱/强肋板加强节点投影）。"""
    hw, hh = 0.5 * w_mm, 0.5 * h_mm
    cv.polyline(tf.pts([(cx_mm - hw, cy_mm - hh), (cx_mm + hw, cy_mm - hh),
                        (cx_mm + hw, cy_mm + hh), (cx_mm - hw, cy_mm + hh)]), layer="细实线", close=True)
    cv.line(tf.pt(cx_mm - hw, cy_mm - hh), tf.pt(cx_mm + hw, cy_mm + hh), layer="细实线")
    cv.line(tf.pt(cx_mm - hw, cy_mm + hh), tf.pt(cx_mm + hw, cy_mm - hh), layer="细实线")


def draw_longitudinal_slot_cn3(
    cv: CadCanvas,
    tf: Transform,
    u_mm: float,
    v_mm: float,
    h_web_mm: float = 140.0,
    b_flange_mm: float = 90.0,
    r_corner_mm: float = 25.0,
    lug_w_mm: float = 50.0,
    angle_deg: float = 0.0,
    mirror: bool = False,
    show_enlarged_dims: bool = False,
):
    """C30 纵骨穿强肋板/强框架标准开孔及补板节点 CN-3（精确复刻 tpl_midship2 block 001 × 58 处）。

    - (u_mm, v_mm) 为纵骨腹板根部贴板点；
    - 绘制纵骨倒角钢截面 + R25 圆角穿过切口 + 贴焊补板 (lug_w_mm=50) + R25 通焊孔；
    - 若 show_enlarged_dims=True，自动绘制独立的 CN-3 放大详图全部尺寸（50(30) / 140 / R25）。
    """
    sx = -1.0 if mirror else 1.0
    tw = max(16.0, 0.14 * h_web_mm)

    def mp(lx: float, ly: float) -> Pt:
        rx, ry = _rot(sx * lx, ly, angle_deg)
        return tf.pt(u_mm + rx, v_mm + ry)

    # 1) 纵骨截面（L 型，粗实线）
    cv.polyline([
        mp(0.0, 0.0), mp(tw, 0.0), mp(tw, h_web_mm - tw),
        mp(b_flange_mm, h_web_mm - tw), mp(b_flange_mm, h_web_mm), mp(0.0, h_web_mm),
    ], layer="粗实线", close=True)

    # 2) 强肋板标准开孔轮廓（绕过纵骨顶部与翼缘，带 R25 圆角，细实线）
    clear_h = h_web_mm + r_corner_mm
    clear_w = b_flange_mm + 0.55 * r_corner_mm + 20.0
    slot_local = [(0.0, clear_h), (clear_w - r_corner_mm, clear_h)]
    # 外上 R25 圆角
    for i in range(6):
        a = math.radians(90.0 - 90.0 * i / 5.0)
        slot_local.append((clear_w - r_corner_mm + r_corner_mm * math.cos(a),
                           clear_h - r_corner_mm + r_corner_mm * math.sin(a)))
    slot_local.extend([(clear_w, r_corner_mm + 10.0), (clear_w - 25.0, 0.0)])
    cv.polyline([mp(x, y) for x, y in slot_local], layer="细实线", close=False)

    # 3) 补板/防倾焊片 (collar lug，位于腹板背面 -lug_w_mm .. 0)
    cv.polyline([
        mp(-lug_w_mm, 0.0), mp(-lug_w_mm, h_web_mm - 15.0),
        mp(-15.0, h_web_mm + 15.0), mp(0.0, h_web_mm + 15.0),
    ], layer="细实线", close=False)

    # 4) 根部 R25 通焊弧
    scallop = [(r_corner_mm * math.cos(math.radians(90.0 * i / 5.0)),
                r_corner_mm * math.sin(math.radians(90.0 * i / 5.0))) for i in range(6)]
    cv.polyline([mp(x, y) for x, y in scallop], layer="细实线", close=False)

    if show_enlarged_dims:
        cv.text(*mp(0.3 * clear_w, clear_h + 60.0), "CN-3", h=2.5, layer="文字", align="bc")
        cv.text(*mp(-0.5 * lug_w_mm, clear_h + 25.0), f"{int(round(lug_w_mm))}(30)", h=1.8, layer="文字", align="bc")
        cv.text(*mp(clear_w + 18.0, 0.5 * clear_h), f"R{int(round(r_corner_mm))}", h=1.8, layer="文字", align="ml")


def draw_r200_bracket_floor_opening(
    cv: CadCanvas,
    tf: Transform,
    x_left_mm: float,
    x_right_mm: float,
    z_bot_mm: float,
    z_top_mm: float,
    margin_x_mm: float = 220.0,
    margin_z_mm: float = 160.0,
    corner_r_mm: float = 200.0,
    add_stiffeners: bool = True,
    weld_code: str = "S",
):
    """C31 弱框架组合肋板 R200 四角圆弧大减轻孔 + 垂向扁钢加强筋 + S/W 焊缝代号（源自 tpl_midship2 弱框架）。"""
    xa, xb = x_left_mm + margin_x_mm, x_right_mm - margin_x_mm
    za, zb = z_bot_mm + margin_z_mm, z_top_mm - margin_z_mm
    r = min(corner_r_mm, 0.42 * (xb - xa), 0.42 * (zb - za))
    if xb - xa > 40.0 and zb - za > 40.0:
        pts = []
        pts.extend(_arc_pts(xb - r, zb - r, r, 0.0, 90.0, 7))
        pts.extend(_arc_pts(xa + r, zb - r, r, 90.0, 180.0, 7))
        pts.extend(_arc_pts(xa + r, za + r, r, 180.0, 270.0, 7))
        pts.extend(_arc_pts(xb - r, za + r, r, 270.0, 360.0, 7))
        cv.polyline(tf.pts(pts), layer="细实线", close=True)
        # 标注 R200
        cv.text(*tf.pt(xa + 0.5 * r + 40.0, zb - 0.5 * r - 20.0), f"R{int(round(corner_r_mm))}",
                h=1.55, layer="文字", align="ml")
    if add_stiffeners:
        # 两侧垂向扁钢加强筋（粗实线/细实线）+ 焊缝代号 S/W
        for xs_bar in (x_left_mm + 0.45 * margin_x_mm, x_right_mm - 0.45 * margin_x_mm):
            cv.line(tf.pt(xs_bar, z_bot_mm), tf.pt(xs_bar, z_top_mm), layer="细实线")
            if weld_code:
                cv.text(*tf.pt(xs_bar, z_bot_mm + 60.0), weld_code, h=1.5, layer="文字", align="bc")
                cv.text(*tf.pt(xs_bar, z_top_mm - 60.0), weld_code, h=1.5, layer="文字", align="tc")


def draw_circular_lightening_hole(
    cv: CadCanvas,
    tf: Transform,
    cx_mm: float,
    cy_mm: float,
    dia_mm: float = 420.0,
    label: bool = True,
):
    """C31b 强框架实肋板圆形减轻孔 Φ420 + 十字中心线（源自 tpl_midship2 强框架）。"""
    r = 0.5 * dia_mm
    cv.circle(tf.pt(cx_mm, cy_mm), tf.len_p(r), layer="细实线")
    ov = 1.22 * r
    cv.line(tf.pt(cx_mm - ov, cy_mm), tf.pt(cx_mm + ov, cy_mm), layer="中心线")
    cv.line(tf.pt(cx_mm, cy_mm - ov), tf.pt(cx_mm, cy_mm + ov), layer="中心线")
    if label:
        cv.text(*tf.pt(cx_mm, cy_mm + 0.15 * r), f"Φ{int(round(dia_mm))}", h=1.65, layer="文字", align="bc")


def draw_vertical_passage_hole(
    cv: CadCanvas,
    tf: Transform,
    cx_mm: float,
    cy_mm: float,
    w_mm: float = 550.0,
    h_mm: float = 1000.0,
    label: Optional[str] = None,
):
    """C32 竖向跑道通行孔/减轻孔（源自 tpl_midship2 block 550x1000 与 tpl_basic2 block RK 400×600）。"""
    r = 0.5 * w_mm
    flat = max(0.0, 0.5 * (h_mm - w_mm))
    pts = _arc_pts(cx_mm, cy_mm + flat, r, 0.0, 180.0, 10)
    pts.extend(_arc_pts(cx_mm, cy_mm - flat, r, 180.0, 360.0, 10))
    cv.polyline(tf.pts(pts), layer="细实线", close=True)
    ov_x = max(70.0, 0.25 * w_mm)
    ov_y = max(90.0, 0.18 * h_mm)
    cv.line(tf.pt(cx_mm - r - ov_x, cy_mm), tf.pt(cx_mm + r + ov_x, cy_mm), layer="中心线")
    cv.line(tf.pt(cx_mm, cy_mm - 0.5 * h_mm - ov_y), tf.pt(cx_mm, cy_mm + 0.5 * h_mm + ov_y), layer="中心线")
    if label:
        cv.text(*tf.pt(cx_mm, cy_mm + 0.5 * h_mm + 50.0), label, h=1.7, layer="文字", align="bc")


def draw_wing_strut_and_bilge_x_bracket(
    cv: CadCanvas,
    tf: Transform,
    y_inner_mm: float,
    y_outer_mm: float,
    z_strut_mm: float,
    strut_h_mm: float = 100.0,
    bkt_mm: float = 180.0,
    is_bilge_x: bool = False,
    z_bilge_bot_mm: float = 0.0,
    z_bilge_top_mm: float = 650.0,
):
    """C34 翼舱水平撑材+两端三角肘板 & 舭部双斜交叉肘板（源自 tpl_midship3 #36/#37 横骨架翼舱）。"""
    ya, yb = min(y_inner_mm, y_outer_mm), max(y_inner_mm, y_outer_mm)
    if is_bilge_x:
        # 舭部双斜交叉加强肘板（X 型双线带）
        cv.polyline(tf.pts([(ya, z_bilge_bot_mm), (yb, z_bilge_top_mm)]), layer="细实线")
        cv.polyline(tf.pts([(ya, z_bilge_top_mm), (yb, z_bilge_bot_mm)]), layer="细实线")
        cv.polyline(tf.pts([(ya, z_bilge_bot_mm), (yb, z_bilge_bot_mm),
                            (yb, z_bilge_top_mm), (ya, z_bilge_top_mm)]), layer="粗实线", close=True)
    else:
        # 翼舱水平撑材（粗实线双线带 + 两端上下 45° 小肘板）
        hh = 0.5 * strut_h_mm
        cv.polyline(tf.pts([(ya, z_strut_mm - hh), (yb, z_strut_mm - hh),
                            (yb, z_strut_mm + hh), (ya, z_strut_mm + hh)]), layer="粗实线", close=True)
        for dy in (-1.0, 1.0):
            z_edge = z_strut_mm + dy * hh
            draw_flanged_bracket(cv, tf, ya, z_edge, 1.0, dy, bkt_mm, bkt_mm, 15.0, 18.0, 0.0)
            draw_flanged_bracket(cv, tf, yb, z_edge, -1.0, dy, bkt_mm, bkt_mm, 15.0, 18.0, 0.0)
