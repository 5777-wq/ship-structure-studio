# -*- coding: utf-8 -*-
"""Portable v5 topology-fixed CAD common helpers for ship-structure-studio.

Zero hardcoded host paths. Supports optional AutoCAD headless export via
--accore, ACCORE_CONSOLE env var, Windows registry, or standard Program Files.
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
import sys
import tempfile
import time
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment
from PIL import Image

FONT_STYLE = "长仿宋"
ALIGN = {
    "left": TextEntityAlignment.MIDDLE_LEFT,
    "center": TextEntityAlignment.MIDDLE_CENTER,
    "right": TextEntityAlignment.MIDDLE_RIGHT,
}
ATTACH = {"left": 4, "center": 5, "right": 6}

SHEET_INFO = {
    "midship": {
        "paper_mm": (594.0, 420.0), "scale": 50.0,
        "media": "ISO full bleed A2 (594.00 x 420.00 毫米)",
        "dxf": "中横剖面图-宁东湖282.dxf", "dwg": "中横剖面图-宁东湖282.dwg",
        "pdf": "中横剖面图-宁东湖282.pdf", "png": "中横剖面图-宁东湖282.png",
        "plot_scale": "1:60", "drawing_no": "NDH282-110-04",
    },
    "basic": {
        "paper_mm": (841.0, 594.0), "scale": 80.0,
        "media": "ISO full bleed A1 (841.00 x 594.00 毫米)",
        "dxf": "基本结构图-宁东湖282.dxf", "dwg": "基本结构图-宁东湖282.dwg",
        "pdf": "基本结构图-宁东湖282.pdf", "png": "基本结构图-宁东湖282.png",
        "plot_scale": "1:80", "drawing_no": "NDH282-110-03",
    },
}


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def ensure_style(doc):
    if FONT_STYLE not in doc.styles:
        st = doc.styles.add(FONT_STYLE, font="simfang.ttf")
        st.dxf.height = 0.0
        st.dxf.width = 0.67
    return FONT_STYLE


def mt(msp, x, y, text, h=130.0, layer="标注", align="left", wf=0.72):
    """MTEXT in 长仿宋, width=0 (no wrap), attachment left/center/right-middle."""
    e = msp.add_mtext(str(text), dxfattribs={
        "layer": layer, "style": FONT_STYLE, "char_height": float(h),
        "width": 0.0, "attachment_point": ATTACH[align],
    })
    e.dxf.insert = (float(x), float(y), 0.0)
    try:
        e.dxf.line_spacing_factor = 1.0
    except Exception:
        pass
    return e


def txt(msp, x, y, text, h=130.0, layer="文字", align="left", wf=0.72, rot=0.0):
    e = msp.add_text(str(text), height=float(h), dxfattribs={
        "layer": layer, "style": FONT_STYLE, "rotation": float(rot),
    })
    e.dxf.width = wf
    e.set_placement((float(x), float(y)), align=ALIGN.get(align, ALIGN["left"]))
    return e


def line(msp, x1, y1, x2, y2, layer="粗实线"):
    return msp.add_line((float(x1), float(y1)), (float(x2), float(y2)), dxfattribs={"layer": layer})


def pline(msp, pts, layer="细实线", close=False):
    return msp.add_lwpolyline([(float(a), float(b)) for a, b in pts], close=close, dxfattribs={"layer": layer})


def arc_short(msp, c, r, p_start, p_end, layer="细实线"):
    a0 = math.degrees(math.atan2(p_start[1] - c[1], p_start[0] - c[0])) % 360.0
    a1 = math.degrees(math.atan2(p_end[1] - c[1], p_end[0] - c[0])) % 360.0
    if (a1 - a0) % 360.0 <= 180.0:
        s, e = a0, a1
    else:
        s, e = a1, a0
    if (e - s) % 360.0 < 1e-4:
        e = s + 360.0
    return msp.add_arc((float(c[0]), float(c[1])), float(r), s, e, dxfattribs={"layer": layer})


def leader(msp, pts, layer="标注", color=None, hdir=1.0):
    ld = msp.add_leader([(float(x), float(y)) for x, y in pts], dimstyle="ISO-25",
                        dxfattribs={"layer": layer})
    try:
        ld.dxf.horizontal_direction = (0.885 * (1 if hdir >= 0 else -1), 0.0, 0.0)
    except Exception:
        pass
    if color is not None:
        ld.dxf.color = color
    return ld


def dim_clone(doc, msp, src, p1, p2, dimline, text, angle, text_mid=None):
    src_e = doc.entitydb.get(src) if isinstance(src, str) else src
    d = src_e.copy()
    msp.add_entity(d)
    d.dxf.defpoint = (float(dimline[0]), float(dimline[1]), 0.0)
    d.dxf.defpoint2 = (float(p1[0]), float(p1[1]), 0.0)
    d.dxf.defpoint3 = (float(p2[0]), float(p2[1]), 0.0)
    d.dxf.angle = float(angle)
    d.dxf.text = str(text)
    if text_mid is not None:
        d.dxf.text_midpoint = (float(text_mid[0]), float(text_mid[1]), 0.0)
    try:
        d.dxf.dimtype = 32
    except Exception:
        pass
    d.render()
    return d


def set_mtext(e, raw):
    e.text = raw
    e.dxf.style = FONT_STYLE
    try:
        e.dxf.width = 0.0
    except Exception:
        pass


def set_text(e, s):
    e.dxf.text = str(s)
    e.dxf.style = FONT_STYLE


def estimate_text_width(txt_, h, wf=0.72):
    w = 0.0
    for ch in str(txt_):
        o = ord(ch)
        if o > 0x2E7F or ch in "：；，。、“”（）《》【】":
            w += 1.00 * h
        elif ch in "×Φ≥≤°±φ∅":
            w += 0.92 * h
        elif ch == " ":
            w += 0.45 * h
        elif ch in "ilI.,:;'|!()":
            w += 0.36 * h
        elif ch.isdigit():
            w += 0.72 * h
        elif ch.isupper():
            w += 0.80 * h
        elif ch.islower():
            w += 0.58 * h
        else:
            w += 0.55 * h
    return w * wf * 1.05


def purge_unused_blocks(doc):
    root_refs = set()
    for e in doc.modelspace():
        t = e.dxftype()
        if t == "INSERT":
            root_refs.add(e.dxf.name)
        elif t == "DIMENSION":
            g = e.dxf.get("geometry", None)
            if g:
                root_refs.add(g)
    for ds in doc.dimstyles:
        for attr in ("dimblk", "dimblk1", "dimblk2", "dimldrblk"):
            try:
                v = ds.dxf.get(attr, None)
                if v:
                    root_refs.add(v)
            except Exception:
                pass
    reachable = set()

    def visit(name):
        if not name or name in reachable:
            return
        blk = doc.blocks.get(name) if name in doc.blocks else None
        if blk is None:
            return
        reachable.add(name)
        for be in blk:
            if be.dxftype() == "INSERT":
                visit(be.dxf.name)
            elif be.dxftype() == "DIMENSION":
                g = be.dxf.get("geometry", None)
                if g:
                    visit(g)

    for n in root_refs:
        visit(n)
    protected = {"*Model_Space", "*Paper_Space", "*Paper_Space0"}
    removed = 0
    for b in list(doc.blocks):
        if b.name in protected or b.name in reachable:
            continue
        try:
            doc.blocks.delete_block(b.name, safe=False)
            removed += 1
        except Exception:
            pass
    return removed


def remove_other_layouts(doc):
    for nm in list(doc.layouts.names()):
        if nm.lower() == "model":
            continue
        try:
            doc.layouts.delete(nm)
        except Exception:
            lay = doc.layouts.get(nm)
            for e in list(lay):
                lay.delete_entity(e)


def save_doc(doc, path: Path):
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(str(path))
    return path


def _is_ascii(s: str) -> bool:
    try:
        s.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def _ascii_tmp_dir() -> Path:
    env_tmp = os.environ.get("ACAD_TMP_DIR")
    if env_tmp:
        p = Path(env_tmp)
        p.mkdir(parents=True, exist_ok=True)
        return p
    cand_tmp = Path(tempfile.gettempdir()) / "acad_v5_tmp"
    if _is_ascii(str(cand_tmp)):
        cand_tmp.mkdir(parents=True, exist_ok=True)
        return cand_tmp
    pub = os.environ.get("PUBLIC", "")
    if pub and _is_ascii(pub):
        p = Path(pub) / "acad_v5_tmp"
        p.mkdir(parents=True, exist_ok=True)
        return p
    p = Path("D:/acad_v5_tmp") if Path("D:/").exists() else Path(tempfile.gettempdir()) / "acad_v5_tmp"
    p.mkdir(parents=True, exist_ok=True)
    return p


def resolve_accore(cli_accore=None) -> Path:
    cand = []
    if cli_accore:
        cand.append(Path(cli_accore))
    env_ac = os.environ.get("ACCORE_CONSOLE")
    if env_ac:
        cand.append(Path(env_ac))
    which_ac = shutil.which("accoreconsole.exe") or shutil.which("accoreconsole")
    if which_ac:
        cand.append(Path(which_ac))
    if sys.platform == "win32":
        import winreg
        for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Autodesk\AutoCAD"),
                          (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Autodesk\AutoCAD")):
            try:
                with winreg.OpenKey(hive, sub) as root:
                    i = 0
                    while True:
                        try:
                            ver = winreg.EnumKey(root, i)
                        except OSError:
                            break
                        i += 1
                        try:
                            with winreg.OpenKey(root, ver) as k1:
                                j = 0
                                while True:
                                    try:
                                        prod = winreg.EnumKey(k1, j)
                                    except OSError:
                                        break
                                    j += 1
                                    try:
                                        with winreg.OpenKey(k1, prod) as k2:
                                            loc, _ = winreg.QueryValueEx(k2, "AcadLocation")
                                            cand.append(Path(loc) / "accoreconsole.exe")
                                    except OSError:
                                        pass
                        except OSError:
                            pass
            except OSError:
                pass
        for env in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
            base = os.environ.get(env, "")
            if base:
                for yr in ("2026", "2025", "2024", "2023", "2022"):
                    cand.append(Path(base) / "Autodesk" / f"AutoCAD {yr}" / "accoreconsole.exe")
    for p in cand:
        if p and p.exists():
            return p
    raise FileNotFoundError("accoreconsole.exe not found; pass --accore or set ACCORE_CONSOLE")


def export_autocad(kind: str, dxf_path: Path, dwg_path: Path, pdf_path: Path, accore: Path):
    info = SHEET_INFO[kind]
    S = info["scale"]
    W, H = info["paper_mm"]
    Wm, Hm = W * S, H * S
    tmpdir = _ascii_tmp_dir()
    tag = f"v5_{kind}_{int(time.time()*1000)}_{random.randint(100,999)}"
    tmp_dxf, tmp_dwg, tmp_pdf, scr = (tmpdir / f"{tag}.{s}" for s in ("dxf", "dwg", "pdf", "scr"))
    shutil.copyfile(dxf_path, tmp_dxf)
    lines = [
        "FILEDIA 0", "CTAB", "Model", "_UCS", "W",
        "BACKGROUNDPLOT", "0", "LWDISPLAY", "1", "LTSCALE", "1", "PSLTSCALE", "0",
        "REGENALL",
        f'_SAVEAS 2018 "{tmp_dwg}"',
        "_-PLOT", "Y", "Model", "DWG To PDF.pc3", info["media"],
        "M", "L", "N", "W", "0,0", f"{Wm:.3f},{Hm:.3f}",
        f"1={S:g}", "C", "Y", "monochrome.ctb", "Y", "A",
        f'"{tmp_pdf}"', "N", "Y", "_QUIT", "Y",
    ]
    scr.write_bytes(("\r\n".join(lines) + "\r\n").encode("gbk", errors="replace"))
    proc = subprocess.Popen([str(accore), "/i", str(tmp_dxf), "/s", str(scr), "/l", "zh-CN"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=300)
    except subprocess.TimeoutExpired:
        proc.kill()
        out, _ = proc.communicate()
        timed_out = True
    txtx = out.decode("utf-16le", errors="ignore")
    if "命令" not in txtx and "Plot" not in txtx and "plot" not in txtx:
        txtx = out.decode("gbk", errors="ignore")
    (tmpdir / f"{tag}.log.txt").write_text(txtx, encoding="utf-8")
    ok = (not timed_out) and tmp_dwg.exists() and tmp_pdf.exists() \
        and tmp_dwg.stat().st_size > 10000 and tmp_pdf.stat().st_size > 5000
    if not ok:
        tail = " | ".join([l.strip() for l in txtx.replace("\r", "\n").split("\n") if l.strip()][-25:])
        raise RuntimeError(f"AutoCAD export failed kind={kind} timeout={timed_out} "
                           f"dwg={tmp_dwg.exists()} pdf={tmp_pdf.exists()} tail={tail}")
    import pymupdf as fitz
    d = fitz.open(str(tmp_pdf))
    pg = d[0]
    n_draw = len(pg.get_drawings())
    n_text = len(pg.get_text("text"))
    d.close()
    if n_draw < 5 or n_text < 5:
        raise RuntimeError(f"PDF looks blank kind={kind}: drawings={n_draw} text={n_text}")
    dwg_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(tmp_dwg, dwg_path)
    shutil.copyfile(tmp_pdf, pdf_path)
    return {"dxf": str(dxf_path), "dwg": str(dwg_path), "pdf": str(pdf_path),
            "dwg_bytes": dwg_path.stat().st_size, "pdf_bytes": pdf_path.stat().st_size,
            "pdf_drawings": n_draw, "pdf_text_chars": n_text, "tmp_tag": tag}


def render_pdf_png(pdf_path: Path, png_path: Path, dpi=250):
    import pymupdf as fitz
    doc = fitz.open(str(pdf_path))
    pg = doc[0]
    pix = pg.get_pixmap(dpi=dpi)
    png_path.parent.mkdir(parents=True, exist_ok=True)
    pix.save(str(png_path))
    doc.close()
    return {"png": str(png_path), "width": pix.width, "height": pix.height, "dpi": dpi}


def crop_pdf(pdf_path: Path, out_png: Path, box_mm, dpi=300):
    import pymupdf as fitz
    doc = fitz.open(str(pdf_path))
    pg = doc[0]
    k = 72.0 / 25.4
    x0, y0, x1, y1 = box_mm
    clip = fitz.Rect(x0 * k, y0 * k, x1 * k, y1 * k)
    pix = pg.get_pixmap(dpi=dpi, clip=clip)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    pix.save(str(out_png))
    doc.close()
    return {"png": str(out_png), "w": pix.width, "h": pix.height}


def stitch(paths, out_path: Path, cols=1, labels=None, pad=14, bg=(255, 255, 255)):
    from PIL import ImageDraw, ImageFont
    imgs = [Image.open(p).convert("RGB") for p in paths]
    if cols <= 0:
        cols = len(imgs)
    rows = (len(imgs) + cols - 1) // cols
    col_w = [0] * cols
    row_h = [0] * rows
    for i, im in enumerate(imgs):
        r, c = divmod(i, cols)
        col_w[c] = max(col_w[c], im.width)
        row_h[r] = max(row_h[r], im.height)
    title_h = 46 if labels else 0
    W = sum(col_w) + pad * (cols + 1)
    H = sum(row_h) + pad * (rows + 1) + rows * title_h
    canvas = Image.new("RGB", (W, H), bg)
    dr = ImageDraw.Draw(canvas)
    font = None
    windir = Path(os.environ.get("WINDIR", "C:/Windows"))
    for fp in (windir / "Fonts" / "msyh.ttc", windir / "Fonts" / "simhei.ttf", windir / "Fonts" / "simsun.ttc"):
        if fp.exists():
            try:
                font = ImageFont.truetype(str(fp), 26)
                break
            except Exception:
                pass
    y = pad
    for r in range(rows):
        x = pad
        for c in range(cols):
            i = r * cols + c
            if i >= len(imgs):
                break
            im = imgs[i]
            if labels and i < len(labels) and labels[i]:
                dr.text((x + 4, y + 6), str(labels[i]), fill=(0, 0, 0), font=font)
            canvas.paste(im, (x, y + title_h))
            x += col_w[c] + pad
        y += row_h[r] + pad + title_h
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path)
    return {"plate": str(out_path), "w": W, "h": H}
