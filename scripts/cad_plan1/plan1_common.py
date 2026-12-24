# -*- coding: utf-8 -*-
"""Plan 1 template-in-place CAD engine (generalized for ship-structure-studio).

Consumes a JSON config produced for a given ship/profile and two original template DXFs:
keeps only the main-sheet cluster, applies uniform fit or zero-scale translation, performs
per-handle text replacement and explicit DIMENSION text override, block-text micro-moves,
formal HH-A1 / JH-A2 frame redraw, optional cargo-hold longitudinal-bottom upgrade, and
AutoCAD headless DWG/PDF export with robust ASCII temp dir + $PSTYLEMODE aware CTB/STB.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import ezdxf
from ezdxf import bbox as ezbbox
from ezdxf.enums import TextEntityAlignment
from ezdxf.math import Matrix44

FONT_STYLE = "长仿宋"
ALIGN = {
    "left": TextEntityAlignment.MIDDLE_LEFT,
    "center": TextEntityAlignment.MIDDLE_CENTER,
    "right": TextEntityAlignment.MIDDLE_RIGHT,
}


# ---------------------------------------------------------------------------
# misc helpers
# ---------------------------------------------------------------------------
def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def load_json(path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve_accore(explicit=None) -> Path:
    """Portable locator for AutoCAD accoreconsole.exe (no hardcoded local paths)."""
    for cand in (explicit, os.environ.get("ACCORE_CONSOLE"), os.environ.get("AUTOCAD_ACCORE")):
        if cand:
            p = Path(cand)
            if p.exists():
                return p
    for name in ("accoreconsole.exe", "accoreconsole"):
        w = shutil.which(name)
        if w:
            return Path(w)
    for base_env in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        base = os.environ.get(base_env)
        if not base:
            continue
        try:
            hits = sorted(Path(base).glob("Autodesk/AutoCAD 20*/accoreconsole.exe"))
            if hits:
                return hits[-1]
        except Exception:
            pass
    # Windows registry lookup (AcadLocation) - supports non-default install drives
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


def plain_mtext(raw: str) -> str:
    s = str(raw or "")
    for _ in range(4):
        s2 = re.sub(r"\\[A-Za-z0-9_]+[^;\\{}]*;", "", s)
        if s2 == s:
            break
        s = s2
    return s.replace("\\P", " ").replace("{", "").replace("}", "").replace("\\", "").strip()


def _rep_point(e):
    t = e.dxftype()
    if t in ("INSERT", "TEXT", "MTEXT"):
        p = e.dxf.insert
        return float(p[0]), float(p[1])
    if t == "DIMENSION":
        p = e.dxf.defpoint
        return float(p[0]), float(p[1])
    if t == "LEADER":
        vs = list(e.vertices)
        return (sum(v[0] for v in vs) / len(vs), sum(v[1] for v in vs) / len(vs))
    if t == "POINT":
        p = e.dxf.location
        return float(p[0]), float(p[1])
    bb = ezbbox.extents([e])
    return (bb.extmin.x + bb.extmax.x) / 2.0, (bb.extmin.y + bb.extmax.y) / 2.0


def detect_window(msp, cell: float = 4500.0, pad: float = 1500.0):
    """Fallback main-sheet window detector: largest cluster of entity centres."""
    items = []
    for e in msp:
        try:
            cx, cy = _rep_point(e)
        except Exception:
            continue
        items.append((cx, cy))
    if not items:
        return [0.0, 0.0, 1.0, 1.0]
    grid = {}
    for i, (cx, cy) in enumerate(items):
        grid.setdefault((int(cx // cell), int(cy // cell)), []).append(i)
    parent = list(range(len(items)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for (gx, gy), ids in grid.items():
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                other = grid.get((gx + dx, gy + dy))
                if other:
                    for i in ids:
                        for j in other:
                            union(i, j)
    groups = {}
    for i in range(len(items)):
        groups.setdefault(find(i), []).append(items[i])
    largest = max(groups.values(), key=len)
    xs = [p[0] for p in largest]
    ys = [p[1] for p in largest]
    return [min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad]


# ---------------------------------------------------------------------------
# template loading / transforms / cleanup
# ---------------------------------------------------------------------------
def load_mother(src, window=None):
    doc = ezdxf.readfile(str(src))
    msp = doc.modelspace()
    auto = window is None
    if window is None:
        window = detect_window(msp)
    x0, y0, x1, y1 = [float(v) for v in window]
    keep, dropped = set(), []
    for e in list(msp):
        t = e.dxftype()
        if t == "RAY":
            dropped.append(e)
            continue
        if t == "MTEXT" and not e.text.strip():
            dropped.append(e)
            continue
        try:
            cx, cy = _rep_point(e)
        except Exception:
            dropped.append(e)
            continue
        if x0 - 1.0 <= cx <= x1 + 1.0 and y0 - 1.0 <= cy <= y1 + 1.0:
            keep.add(e.dxf.handle)
        else:
            dropped.append(e)
    for e in dropped:
        msp.delete_entity(e)
    return doc, msp, keep, {"dropped": len(dropped), "auto_window": auto, "window": [x0, y0, x1, y1]}


def apply_layout_transform(msp, doc, keep_handles, window, k: float, tx: float, ty: float):
    x0, y0, x1, y1 = [float(v) for v in window]
    # ezdxf uses row vectors (v' = v * M): uniform scale first, then translate.
    m = Matrix44.scale(float(k), float(k), float(k)) @ Matrix44.translate(float(tx) - float(k) * x0, float(ty) - float(k) * y0, 0.0)
    n = 0
    for h in keep_handles:
        e = doc.entitydb.get(h)
        if e is None:
            continue
        e.transform(m)
        n += 1
    return {"k": k, "tx": tx, "ty": ty, "transformed": n}


def remove_other_layouts(doc):
    for nm in list(doc.layouts.names()):
        if nm.lower() == "model":
            continue
        try:
            doc.layouts.delete(nm)
        except Exception:
            try:
                lay = doc.layouts.get(nm)
                for e in list(lay):
                    lay.delete_entity(e)
            except Exception:
                pass


def purge_after_edits(doc):
    """Delete every block not reachable from ModelSpace (handles nested orphan block chains)."""
    remove_other_layouts(doc)
    protected = {"*Model_Space", "*Paper_Space", "*Paper_Space0"}
    reachable = set()
    stack = []
    for e in doc.modelspace():
        if e.dxftype() == "INSERT":
            stack.append(e.dxf.name)
        elif e.dxftype() == "DIMENSION":
            g = e.dxf.get("geometry", None)
            if g:
                stack.append(g)
    # arrow / dimension style blocks referenced by dimstyles used in ModelSpace dimensions
    for ds in doc.dimstyles:
        for attr in ("dimblk", "dimblk1", "dimblk2", "dimldrblk"):
            try:
                v = ds.dxf.get(attr, None)
                if v:
                    stack.append(v)
            except Exception:
                pass
    while stack:
        nm = stack.pop()
        if nm in reachable or nm in protected:
            continue
        reachable.add(nm)
        blk = doc.blocks.get(nm)
        if blk is None:
            continue
        for be in blk:
            if be.dxftype() == "INSERT":
                stack.append(be.dxf.name)
            elif be.dxftype() == "DIMENSION":
                g = be.dxf.get("geometry", None)
                if g:
                    stack.append(g)
    todo = [b.name for b in list(doc.blocks) if b.name not in protected and b.name not in reachable]
    for nm in todo:
        try:
            doc.blocks.delete_block(nm, safe=False)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# text / dimension replacements
# ---------------------------------------------------------------------------
def ensure_text_style(doc) -> str:
    if FONT_STYLE not in doc.styles:
        st = doc.styles.add(FONT_STYLE, font="simfang.ttf")
        st.dxf.height = 0.0
        st.dxf.width = 0.67
    return FONT_STYLE


def replace_texts_and_dims(doc, msp, dcfg: dict):
    ensure_text_style(doc)
    replace = dcfg.get("replace", {}) or {}
    delete = set(dcfg.get("delete_texts", []) or [])
    dimmap = dcfg.get("dim", {}) or {}
    log = []
    seen = set()
    for e in list(msp):
        t = e.dxftype()
        if t not in ("TEXT", "MTEXT"):
            continue
        h = e.dxf.handle
        old = e.text if t == "MTEXT" else e.dxf.text
        if h in delete:
            log.append({"handle": h, "kind": "text", "action": "delete", "old": plain_mtext(old)})
            msp.delete_entity(e)
            seen.add(h)
            continue
        if h in replace:
            new = str(replace[h])
            if t == "MTEXT":
                e.text = new
                e.dxf.style = FONT_STYLE
                try:
                    e.dxf.width = 0.0
                except Exception:
                    pass
            else:
                e.dxf.text = new
                e.dxf.style = FONT_STYLE
            log.append({"handle": h, "kind": "text", "action": "replace", "old": plain_mtext(old),
                        "new": new, "new_plain": plain_mtext(new)})
            seen.add(h)
        else:
            log.append({"handle": h, "kind": "text", "action": "keep", "old": plain_mtext(old)})
            seen.add(h)
    for h in replace:
        if h not in seen:
            log.append({"handle": h, "kind": "text", "action": "missing", "old": "", "new": str(replace[h])})
    seen_dims = set()
    for e in list(msp):
        if e.dxftype() != "DIMENSION":
            continue
        h = e.dxf.handle
        seen_dims.add(h)
        if h in dimmap:
            new = str(dimmap[h])
            e.dxf.text = new
            e.render()
            log.append({"handle": h, "kind": "dim", "action": "override", "new": new})
        else:
            e.render()
            log.append({"handle": h, "kind": "dim", "action": "keep", "new": str(e.dxf.get("text", ""))})
    for h in dimmap:
        if h not in seen_dims:
            log.append({"handle": h, "kind": "dim", "action": "missing", "new": str(dimmap[h])})
    return log


def missing_handles(log):
    return [r for r in log if r.get("action") == "missing"]


def shift_dim_block_text(doc, handle, dx=0.0, dy=0.0) -> int:
    d = doc.entitydb.get(handle)
    if d is None:
        return 0
    g = d.dxf.get("geometry", None)
    if not g:
        return 0
    blk = doc.blocks.get(g)
    n = 0
    for be in blk:
        if be.dxftype() in ("MTEXT", "TEXT"):
            p = be.dxf.insert
            be.dxf.insert = (p[0] + dx, p[1] + dy, p[2] if len(p) > 2 else 0.0)
            n += 1
    return n


def nudge_text_entity(doc, handle, dx=0.0, dy=0.0) -> bool:
    e = doc.entitydb.get(handle)
    if e is None or e.dxftype() not in ("MTEXT", "TEXT"):
        return False
    p = e.dxf.insert
    e.dxf.insert = (p[0] + dx, p[1] + dy, p[2] if len(p) > 2 else 0.0)
    return True


def trim_polyline_x(doc, handle, xmax: float) -> bool:
    e = doc.entitydb.get(handle)
    if e is None or e.dxftype() != "LWPOLYLINE":
        return False
    pts = [(min(x, xmax), y) for x, y in e.get_points("xy")]
    e.set_points(pts, format="xy")
    return True


# ---------------------------------------------------------------------------
# drawing primitives + formal frame redraw
# ---------------------------------------------------------------------------
def add_text(msp, x, y, txt, h, layer="文字", align="left", wf=0.72, rot=0.0):
    e = msp.add_text(str(txt), height=float(h),
                     dxfattribs={"layer": layer, "style": FONT_STYLE, "rotation": rot})
    e.dxf.width = wf
    e.set_placement((float(x), float(y)), align=ALIGN.get(align, ALIGN["left"]))
    return e


def add_line(msp, x1, y1, x2, y2, layer="细实线"):
    return msp.add_line((float(x1), float(y1)), (float(x2), float(y2)), dxfattribs={"layer": layer})


def add_polyline(msp, pts, layer="细实线", close=False):
    return msp.add_lwpolyline([(float(a), float(b)) for a, b in pts], close=close, dxfattribs={"layer": layer})


def new_canvas(doc, msp) -> dict:
    return {"doc": doc, "msp": msp}


def add_texts(msp, items):
    out = 0
    for it in items or []:
        add_text(msp, it["x"], it["y"], it["text"], it["h"], layer=it.get("layer", "文字"),
                 align=it.get("align", "left"), wf=float(it.get("wf", 0.72)))
        out += 1
    return out


def add_lines(msp, items):
    out = 0
    for it in items or []:
        p1, p2 = it["p1"], it["p2"]
        add_line(msp, p1[0], p1[1], p2[0], p2[1], layer=it.get("layer", "标注"))
        out += 1
    return out


def _frame_text(msp, S, x, y, txt, h, layer, align="center", wf=0.72):
    return add_text(msp, x * S, y * S, txt, h * S, layer=layer, align=align, wf=wf)


def draw_formal_frame(msp, sheet_cfg: dict, frame_cfg: dict, tpl: dict, special: dict | None = None):
    """Draw original-institute HH-A1 / JH-A2 frame + title block in modelspace."""
    special = special or {}
    S = float(sheet_cfg["scale"])
    key = sheet_cfg["frame"]
    f = tpl[key]
    W, H = float(f["sheet_mm"][0]), float(f["sheet_mm"][1])
    add_polyline(msp, [(0, 0), (W * S, 0), (W * S, H * S), (0, H * S)], layer="图框", close=True)
    tick_trim = special.get("center_tick_trim_y")
    for (x1, y1), (x2, y2) in f["lines"]:
        x1, y1, x2, y2 = float(x1), float(y1), float(x2), float(y2)
        if tick_trim is not None and abs(x1 - 420.5) < 0.01 and abs(x2 - 420.5) < 0.01 and {round(y1, 1), round(y2, 1)} == {579.0, 594.0}:
            y2 = float(tick_trim)
        add_line(msp, x1 * S, y1 * S, x2 * S, y2 * S, layer="图框")
    skip = {"HH40023-110-03", "HH4612-110-04", "1:80", "1:60", "1:50",
            "基本结构图", "横剖面图",
            "总    长", "垂线间长", "型    宽", "型    深", "吃    水", "肋    距", "梁    拱",
            "L", "OA", "PP", "B", "D", "d", "s", "f"}
    big_tokens = {"旧底图登记号", "底图登记号", "会     签", "主要尺度"}
    shift_model = float(special.get("primary_title_shift_model", 0.0) or 0.0)
    for item in f["template_texts"]:
        txt = str(item.get("text", ""))
        if txt in skip:
            continue
        x, y, h = float(item["x"]), float(item["y"]), max(1.6, float(item["h"]))
        if txt not in big_tokens:
            h = min(h, 2.4)
        if shift_model and txt == "主要尺度":
            y += shift_model / S
        _frame_text(msp, S, x, y, txt, h, layer="图框", align="center", wf=0.72)
    dims = frame_cfg.get("dims", {})
    ship = frame_cfg.get("ship_name", "")
    class_name = frame_cfg.get("class_name", "船海1班")
    advisor = frame_cfg.get("advisor", "指导教师")
    if key == "frame_HH_A1":
        _frame_text(msp, S, 55.0, 578.0, frame_cfg.get("drawing_no", ""), 4.6, "文字", "center")
        _frame_text(msp, S, 740.6, 42.0, frame_cfg.get("drawing_title", ""), 6.6, "文字", "center")
        _frame_text(msp, S, 822.2, 30.1, frame_cfg.get("scale_text", ""), 3.2, "文字", "center")
        _frame_text(msp, S, 741.0, 54.5, ship, 3.4, "文字", "center")
        _frame_text(msp, S, 676.0, 32.5, class_name, 2.35, "文字", "center")
        _frame_text(msp, S, 676.0, 22.5, advisor, 2.35, "文字", "center")
        rows = [("总长 LOA", "LOA"), ("垂线间长 LPP", "LPP"), ("型宽 B", "B"), ("型深 D", "D"),
                ("吃水 d", "d"), ("肋距 s", "s"), ("梁拱 f", "f")]
        ys = [569.9, 559.5, 550.3, 540.3, 530.6, 519.6, 509.3]
        for yy, (lab, kk) in zip(ys, rows):
            _frame_text(msp, S, 385.8, yy, lab, 2.35, "文字", "left")
            _frame_text(msp, S, 432.0, yy, dims.get(kk, ""), 2.35, "文字", "center")
    else:
        _frame_text(msp, S, 55.0, 404.0, frame_cfg.get("drawing_no", ""), 4.4, "文字", "center")
        _frame_text(msp, S, 494.0, 43.0, frame_cfg.get("drawing_title", ""), 6.2, "文字", "center")
        _frame_text(msp, S, 575.2, 30.1, frame_cfg.get("scale_text", ""), 3.0, "文字", "center")
        _frame_text(msp, S, 494.0, 55.0, ship, 3.3, "文字", "center")
        _frame_text(msp, S, 424.0, 32.5, class_name, 2.25, "文字", "center")
        _frame_text(msp, S, 424.0, 22.5, advisor, 2.25, "文字", "center")
        rows = [("总长 LOA", "LOA"), ("垂线间长 LPP", "LPP"), ("型宽 B", "B"), ("型深 D", "D"),
                ("吃水 d", "d"), ("肋距 s", "s"), ("梁拱 f", "f")]
        ys = [381.0, 370.1, 359.4, 348.0, 336.7, 325.7, 314.8]
        for yy, (lab, kk) in zip(ys, rows):
            _frame_text(msp, S, 476.8, yy, lab, 2.3, "文字", "left")
            _frame_text(msp, S, 529.0, yy, dims.get(kk, ""), 2.3, "文字", "center")
    return {"frame": key, "scale": S, "sheet_mm": (W, H)}


# ---------------------------------------------------------------------------
# optional local longitudinal-bottom framing upgrade (cargo hold bottom plan)
# ---------------------------------------------------------------------------
def run_cargo_upgrade(msp, up: dict):
    tx, ty = float(up["tx"]), float(up["ty"])
    RX0, RX1 = float(up["x0"]), float(up["x1"])
    RY0, RY1 = float(up["y0"]), float(up["y1"])
    WT = [float(v) for v in up.get("watertight_x", [])]
    LONG_Y = [float(v) for v in up.get("old_long_y", [])]
    CL = float(up.get("cl_y", 0.0))
    floor_sp = float(up.get("solid_floor_spacing", 1800.0))
    long_off = [float(v) for v in up.get("long_offsets", [])]
    shaft_off = [float(v) for v in up.get("shaft_offsets", [])]
    shaft_x = up.get("shaft_x", [0.0, 0.0])

    def P(xr, yr):
        return tx + xr, ty + yr

    st = {"vert_trimmed": 0, "vert_deleted_inside": 0, "horiz_trimmed": 0,
          "solid_floors_added": 0, "long_added": 0, "shaft_lines_added": 0}
    # A. vertical floor lines
    for e in list(msp):
        if e.dxftype() != "LINE":
            continue
        x1, y1 = e.dxf.start[0] - tx, e.dxf.start[1] - ty
        x2, y2 = e.dxf.end[0] - tx, e.dxf.end[1] - ty
        if abs(x1 - x2) > 2.0 or abs(y2 - y1) < 1500.0:
            continue
        if not (1500.0 <= min(y1, y2) and max(y1, y2) <= 12800.0):
            continue
        x = (x1 + x2) / 2.0
        ylo, yhi = min(y1, y2), max(y1, y2)
        if not (RX0 + 10.0 < x < RX1 - 10.0):
            continue
        if any(abs(x - wx) < 8.0 for wx in WT):
            continue
        layer = e.dxf.layer
        inside_only = (ylo >= RY0 - 20.0 and yhi <= RY1 + 20.0)
        spans_through = (ylo < RY0 - 5.0 and yhi > RY1 + 5.0)
        if inside_only:
            msp.delete_entity(e)
            st["vert_deleted_inside"] += 1
            continue
        if not spans_through:
            continue
        e.dxf.start = (tx + x, ty + ylo, 0.0)
        e.dxf.end = (tx + x, ty + RY0, 0.0)
        if yhi > RY1 + 5.0:
            add_line(msp, tx + x, ty + RY1, tx + x, ty + yhi, layer=layer)
        st["vert_trimmed"] += 1
    # B. horizontal old longitudinal grid lines
    for e in list(msp):
        if e.dxftype() != "LINE":
            continue
        x1, y1 = e.dxf.start[0] - tx, e.dxf.start[1] - ty
        x2, y2 = e.dxf.end[0] - tx, e.dxf.end[1] - ty
        if abs(y1 - y2) > 2.0 or abs(x2 - x1) < 15000.0:
            continue
        if not any(abs((y1 + y2) / 2.0 - yy) < 8.0 for yy in LONG_Y):
            continue
        xlo, xhi = min(x1, x2), max(x1, x2)
        if not (xlo < RX0 and xhi > RX1):
            continue
        layer = e.dxf.layer
        e.dxf.start = (tx + xlo, ty + (y1 + y2) / 2.0, 0.0)
        e.dxf.end = (tx + RX0, ty + (y1 + y2) / 2.0, 0.0)
        add_line(msp, tx + RX1, ty + (y1 + y2) / 2.0, tx + xhi, ty + (y1 + y2) / 2.0, layer=layer)
        st["horiz_trimmed"] += 1
    # C. new solid floors
    k = 1
    while RX0 + floor_sp * k < RX1 - 10.0:
        x = RX0 + floor_sp * k
        if not any(abs(x - wx) < 8.0 for wx in WT):
            add_line(msp, tx + x, ty + RY0, tx + x, ty + RY1, layer="粗单点")
            st["solid_floors_added"] += 1
        k += 1
    # D. new thin double-dot longitudinal stiffeners
    for dy in long_off:
        for sign in (-1.0, 1.0):
            y = CL + sign * dy
            add_line(msp, tx + RX0, ty + y, tx + RX1, ty + y, layer="细双点")
            st["long_added"] += 1
    # E. shaft centerlines
    for off in shaft_off:
        for sign in (-1.0, 1.0):
            yy = CL + sign * off
            add_line(msp, tx + float(shaft_x[0]), ty + yy, tx + float(shaft_x[1]), ty + yy, layer="中心线")
            st["shaft_lines_added"] += 1
    return st


# ---------------------------------------------------------------------------
# AutoCAD headless export (robust for CAD 2026) + PNG render
# ---------------------------------------------------------------------------
def _ascii_tmp_root() -> Path:
    t = Path(tempfile.gettempdir())
    if str(t).isascii():
        return t
    pub = os.environ.get("PUBLIC")
    if pub and Path(pub).is_dir() and str(pub).isascii():
        return Path(pub)
    sd = os.environ.get("SystemDrive", "C:")
    p = Path(sd + os.sep + "Temp")
    p.mkdir(parents=True, exist_ok=True)
    return p


def _pstyle_mode(dxf_path: Path) -> int:
    try:
        d = ezdxf.readfile(str(dxf_path))
        v = d.header.get("$PSTYLEMODE", 1)
        return int(v)
    except Exception:
        return 1


def export_with_autocad(dxf_path: Path, dwg_path: Path, pdf_path: Path, sheet_cfg: dict,
                        accore=None, keep_tmp: bool = False) -> dict:
    """Save DXF -> DWG/PDF via accoreconsole. Uses ASCII temp dir + CTAB Model + _UCS W + PSTYLEMODE CTB/STB."""
    S = float(sheet_cfg["scale"])
    W, H = [float(v) for v in sheet_cfg["paper_mm"]]
    Wm, Hm = W * S, H * S
    dxf_path = Path(dxf_path).resolve()
    dwg_path = Path(dwg_path).resolve()
    pdf_path = Path(pdf_path).resolve()
    dwg_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    tool = resolve_accore(accore)
    if not Path(tool).exists():
        raise RuntimeError(f"accoreconsole not found ({tool}); pass --accore or set ACCORE_CONSOLE")
    pm = _pstyle_mode(dxf_path)
    ctb = "monochrome.ctb" if pm != 0 else "monochrome.stb"
    tag = f"sst_accore_{int(time.time() * 1000)}_{random.randint(100, 999)}"
    tmpdir = _ascii_tmp_root() / tag
    tmpdir.mkdir(parents=True, exist_ok=True)
    tmp_dxf = tmpdir / "in.dxf"
    tmp_dwg = tmpdir / "out.dwg"
    tmp_pdf = tmpdir / "out.pdf"
    scr = tmpdir / "run.scr"
    shutil.copyfile(dxf_path, tmp_dxf)
    lines = [
        "FILEDIA", "0", "CTAB", "Model", "_UCS", "W",
        "BACKGROUNDPLOT", "0", "LWDISPLAY", "1", "LTSCALE", "1", "PSLTSCALE", "0",
        "REGENALL",
        f'_SAVEAS 2018 "{tmp_dwg}"',
        "_-PLOT", "Y", "Model", "DWG To PDF.pc3", sheet_cfg["media"],
        "M", "L", "N", "W", "0,0", f"{Wm:.3f},{Hm:.3f}",
        f"1={S:g}", "C", "Y", ctb, "Y", "A",
        f'"{tmp_pdf}"', "N", "Y", "_QUIT", "Y",
    ]
    scr.write_bytes(("\r\n".join(lines) + "\r\n").encode("gbk", errors="replace"))
    proc = subprocess.Popen([str(tool), "/i", str(tmp_dxf), "/s", str(scr), "/l", "zh-CN"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=str(tmpdir))
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=300)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        timed_out = True
    txt = out.decode("utf-16le", errors="ignore")
    if "命令" not in txt and "Plot" not in txt:
        txt = out.decode("gbk", errors="ignore")
    log_tail = " | ".join([l.strip() for l in txt.replace("\r", "\n").split("\n") if l.strip()][-20:])
    ok = (not timed_out) and tmp_dwg.exists() and tmp_pdf.exists() and tmp_dwg.stat().st_size > 10000 and tmp_pdf.stat().st_size > 8000
    if ok:
        # guard against blank PDF: require visible page content
        try:
            import fitz
            d = fitz.open(str(tmp_pdf))
            pg = d[0]
            content_n = len(pg.get_drawings()) + len(pg.get_text().strip())
            ok = (d.page_count >= 1) and content_n >= 5
            d.close()
        except Exception:
            ok = False
    if not ok:
        if not keep_tmp:
            shutil.rmtree(tmpdir, ignore_errors=True)
        raise RuntimeError(f"AutoCAD export failed (timeout={timed_out}, dwg={tmp_dwg.exists()}, pdf={tmp_pdf.exists()}, pstyle={pm}): {log_tail}")
    shutil.copyfile(tmp_dwg, dwg_path)
    shutil.copyfile(tmp_pdf, pdf_path)
    res = {"dxf": str(dxf_path), "dwg": str(dwg_path), "pdf": str(pdf_path),
           "dwg_bytes": dwg_path.stat().st_size, "pdf_bytes": pdf_path.stat().st_size,
           "pstyle_mode": pm, "ctb": ctb, "tmp_tag": tag}
    if not keep_tmp:
        shutil.rmtree(tmpdir, ignore_errors=True)
    return res


def render_pdf_png(pdf_path: Path, png_path: Path, dpi: int = 250) -> dict:
    import fitz
    doc = fitz.open(str(pdf_path))
    pix = doc[0].get_pixmap(dpi=dpi)
    Path(png_path).parent.mkdir(parents=True, exist_ok=True)
    pix.save(str(png_path))
    res = {"png": str(png_path), "width": pix.width, "height": pix.height, "dpi": dpi}
    doc.close()
    return res


def save_doc(doc, dxf_path: Path):
    Path(dxf_path).parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(dxf_path))
    return dxf_path
