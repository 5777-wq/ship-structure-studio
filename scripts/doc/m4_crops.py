# -*- coding: utf-8 -*-
"""M4 figure crop helpers (config-driven layouts for v4 Plan 1 / legacy v3 code)."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_LAYOUT_FILE = PKG_ROOT / "examples" / "m4_crop_layout.json"
def _default_cad_names(out_dir: Path):
    tag = "宁东湖282"
    d1 = Path(out_dir) / "design1_results.json"
    if os.environ.get("SHIP_STUDIO_SHIP_NAME"):
        tag = os.environ["SHIP_STUDIO_SHIP_NAME"].replace(" ", "")
    elif d1.exists():
        try:
            tag = str(json.loads(d1.read_text(encoding="utf-8")).get("meta", {}).get("ship") or tag).replace(" ", "")
        except Exception:
            pass
    return f"中横剖面图-{tag}.pdf", f"基本结构图-{tag}.pdf", f"基本结构图-{tag}.png"


def load_layout(out_dir, layout=None):
    """Return (layout_cfg, selected_layout_id). Never throws on missing config."""
    cfg_path = Path(os.environ.get("M4_CROP_LAYOUT_FILE") or DEFAULT_LAYOUT_FILE)
    cfg = {}
    if cfg_path.exists():
        try:
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        except Exception:
            cfg = {}
    layouts = cfg.get("layouts", {})
    sel = layout if layout not in (None, "", "auto") else (os.environ.get("M4_CROP_LAYOUT") or "auto")
    if sel in ("", "auto"):
        sel = None
        out_dir = Path(out_dir)
        for mp in (out_dir.parent / "cad_versions" / "version_manifest.json", out_dir / "version_manifest.json"):
            if mp.exists():
                try:
                    man = json.loads(mp.read_text(encoding="utf-8"))
                    act = str(man.get("active_output_version") or man.get("active") or "")
                    if act:
                        if "v6" in act or "surgical" in act:
                            sel = "v6_v4_surgical"
                        elif "v5" in act or "topology" in act:
                            sel = "v5_topology_fixed"
                        elif "v4" in act or "template" in act:
                            sel = "v4_template_in_place"
                        elif act in layouts:
                            sel = act
                        break
                except Exception:
                    pass
        if sel is None:
            if (out_dir / "v6_audit_report.json").exists() or (out_dir / "gates" / "r3v6_report.json").exists():
                sel = "v6_v4_surgical"
            elif (out_dir / "v5_audit_report.json").exists() or (out_dir / "gates" / "r3v5_report.json").exists():
                sel = "v5_topology_fixed"
            elif (out_dir / "plan1_audit_report.json").exists():
                sel = "v4_template_in_place"
            else:
                sel = "v3_code"
    return layouts.get(sel, {}), sel


def crop_mm(pdf_path: Path, box, dpi: int = 280):
    """Crop a paper-mm box (TOP-LEFT origin, PyMuPDF coordinates) from PDF page 1 -> PIL RGB image."""
    import fitz
    from PIL import Image
    x0, y0, x1, y1 = [float(v) for v in box]
    k = 72.0 / 25.4
    d = fitz.open(str(pdf_path))
    pg = d[0]
    pix = pg.get_pixmap(dpi=int(dpi), clip=fitz.Rect(x0 * k, y0 * k, x1 * k, y1 * k), alpha=False)
    im = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    d.close()
    return im


def hstack(images, gap_px: int = 24):
    from PIL import Image
    images = list(images)
    if not images:
        return None
    h = max(im.height for im in images)
    w = sum(im.width for im in images) + int(gap_px) * (len(images) - 1)
    out = Image.new("RGB", (w, h), (255, 255, 255))
    x = 0
    for im in images:
        out.paste(im, (x, (h - im.height) // 2))
        x += im.width + int(gap_px)
    return out


def render_from_pdf(pdf_path: Path, spec: dict):
    boxes = spec.get("boxes", [])
    dpi = int(spec.get("dpi", 280))
    if not boxes:
        return None
    if len(boxes) == 1 and spec.get("combine", "single") != "hstack":
        return crop_mm(pdf_path, boxes[0], dpi)
    return hstack([crop_mm(pdf_path, b, dpi) for b in boxes], int(spec.get("gap_px", 24)))


def make_all(out_dir, layout=None, midship_pdf=None, basic_pdf=None, basic_png=None):
    """Generate the 4 M4 embedding figures into out_dir/{figs_m4,review_crops}."""
    import fitz  # noqa: F401
    from PIL import Image  # noqa: F401
    out_dir = Path(out_dir)
    layout_cfg, sel = load_layout(out_dir, layout)
    d_mid, d_bas, d_png = _default_cad_names(out_dir)
    pdf_mid = Path(midship_pdf) if midship_pdf else out_dir / d_mid
    pdf_bas = Path(basic_pdf) if basic_pdf else out_dir / d_bas
    png_bas = Path(basic_png) if basic_png else out_dir / d_png
    fig_dir = out_dir / "figs_m4"
    crop_dir = out_dir / "review_crops"
    res = {"layout": sel, "files": [], "skipped": []}
    for spec_name, dst, src in (
        ("midship_nodes_AB", fig_dir / "midship_nodes_AB.png", pdf_mid),
        ("midship_node_C", fig_dir / "midship_node_C.png", pdf_mid),
        ("midship_crop_cargo", crop_dir / "midship_crop_cargo.png", pdf_mid),
    ):
        spec = layout_cfg.get(spec_name)
        if spec is None:
            res["skipped"].append(f"{spec_name}: not in layout '{sel}'")
            continue
        if not Path(src).exists():
            res["skipped"].append(f"{spec_name}: source missing {src}")
            continue
        im = render_from_pdf(Path(src), spec)
        if im is None:
            res["skipped"].append(f"{spec_name}: empty boxes")
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        im.save(dst)
        res["files"].append(str(dst))
    bfull = layout_cfg.get("basic_full", {"mode": "copy_png"})
    if png_bas.exists() and bfull.get("mode", "copy_png") == "copy_png":
        crop_dir.mkdir(parents=True, exist_ok=True)
        dst = crop_dir / "basic_full.png"
        shutil.copyfile(png_bas, dst)
        res["files"].append(str(dst))
    elif not png_bas.exists():
        res["skipped"].append(f"basic_full: source missing {png_bas}")
    return res
