#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""R3-Plan1 gate: hard checks for template-in-place CAD deliverables (anti-gaming).

P1.01 files & sizes; P1.02 geometry retention >=95%; P1.03 old-ship residual zero;
P1.04 AI/garble zero; P1.05 text overlap / frame crossing / bounds; P1.06 CCS key tokens;
P1.07 unit-error regex zero; P1.08 DIMENSION text collision zero; P1.09 title scale/forbidden;
P1.10 high-res review crops + manual visual checklist.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys
from pathlib import Path

PKG_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PKG_ROOT / "scripts" / "cad_plan1"))
import plan1_common as C
import plan1_audit as A


def crop_pdf(pdf_path: Path, box, dpi: int, out_path: Path):
    import fitz
    x0, y0, x1, y1 = [float(v) for v in box]
    M = 72.0 / 25.4
    d = fitz.open(str(pdf_path))
    pg = d[0]
    H = pg.rect.height
    clip = fitz.Rect(x0 * M, H - y1 * M, x1 * M, H - y0 * M)
    pix = pg.get_pixmap(dpi=int(dpi), clip=clip, alpha=False)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pix.save(str(out_path))
    w, h = pix.width, pix.height
    d.close()
    return {"path": str(out_path), "width": w, "height": h, "dpi": dpi, "box_mm": [x0, y0, x1, y1]}


MANUAL_CHECKS = [
    "中横标题栏：船名 宁东湖 282 / 图名 中横剖面图 / 图号 NDH282-110-04 / 比例 1:60 / 共1页第1页",
    "中横 #51/#50 剖面标题与围板标注：FB120×12、1000×12、1000/500 尺寸、R200 无压字",
    "中横 #26 竖向尺寸链：700 + 1200 + 1200 + 1000 + 1030 = 5130，总高 +1000 = 6130；5130 与 1200 不再重叠",
    "中横 #26 底部横向尺寸链：610 / 1220 + 1850 + 1850 = 4920；A/B 剖切字母不压数字",
    "中横 A-A：308.5（非 308.3）已避开竖线；1:3 节点保留 50 / 45° / 2 / R2",
    "中横右上 6 行 CCS 2026 剖面模数摘要：字号放大、不压主要尺度表头、不越右框",
    "中横 #51 左上 L125×80×8、#50 右下 350×12+FB100×12 不压引线；#50 Ⅳ 详见放大图下划线无游离尾段",
    "基本图主要尺度表头：上移后不再压总长 LOA，图框中心短线未穿过标题",
    "基本图舱底图：货舱内 16 道 @1800 粗单点实肋板 + 5 道水密肋板 + 4+4 根 @617 细双点纵骨；机舱双桨双舵 y=±2450 标签在舱外留白并以引线指向",
    "基本图顶部 4 条规范说明（含 BL+5130 mm / BL+3100 mm 单位）、右侧规格补充、底部无微缩标尺；货舱顶 1000/500 小尺寸正确",
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="R3-Plan1 anti-gaming gate for Plan 1 template-in-place CAD")
    ap.add_argument("--workspace", default=str(Path.cwd()))
    ap.add_argument("--out-dir", default=None)
    ap.add_argument("--gate-out", default=None)
    ap.add_argument("--config", default=str(PKG_ROOT / "examples" / "plan1_ndh282_config.json"))
    ap.add_argument("--cad-source", default=str(PKG_ROOT / "examples" / "cad_source_extract.json"))
    ap.add_argument("--template-midship", default=os.environ.get("SST_TEMPLATE_MIDSHIP", ""))
    ap.add_argument("--template-basic", default=os.environ.get("SST_TEMPLATE_BASIC", ""))
    ap.add_argument("--crop-dir", default=None)
    args = ap.parse_args(argv)

    ws = Path(args.workspace).resolve()
    out_dir = Path(args.out_dir).resolve() if args.out_dir else (ws / "output")
    gate_dir = out_dir / "gates"
    gate_dir.mkdir(parents=True, exist_ok=True)
    gate_out = Path(args.gate_out).resolve() if args.gate_out else (gate_dir / "r3p_report.json")
    crop_dir = Path(args.crop_dir).resolve() if args.crop_dir else (out_dir / "plan1_review_crops")
    cfg = C.load_json(args.config)
    tpl = C.load_json(args.cad_source)["nanjing_haihui_templates"]
    checks = []

    def chk(cid, desc, ok, detail="", values=None):
        rec = {"id": cid, "desc": desc, "pass": bool(ok), "detail": detail}
        if values is not None:
            rec["values"] = values
        checks.append(rec)
        print(f"[r3p] {'PASS' if ok else 'FAIL'} {cid}: {detail[:160]}", flush=True)
        return bool(ok)

    try:
        tm = Path(args.template_midship).resolve() if args.template_midship else None
        tb = Path(args.template_basic).resolve() if args.template_basic else None
        have_tpl = bool(tm and tb and tm.exists() and tb.exists())
        if not have_tpl:
            raise RuntimeError("template-midship / template-basic not supplied (or not found); retention gate requires source templates")
        templates = {"midship": tm, "basic": tb}
        # P1.01 files
        ok_files, det = True, []
        for kind in ("midship", "basic"):
            sh = cfg["drawings"][kind]["sheet"]
            for key, min_b in (("dxf_name", 50000), ("dwg_name", 20000), ("pdf_name", 30000), ("png_name", 100000)):
                p = out_dir / sh[key]
                ok = p.exists() and p.stat().st_size > min_b
                ok_files &= ok
                det.append(f"{kind}:{key}={p.stat().st_size if p.exists() else 0}{'' if ok else '!'}")
        chk("P1.01_files", "两图 DXF/DWG/PDF/PNG 存在且体积达标", ok_files, "; ".join(det))
        audit = A.run_audit(out_dir, cfg, templates, tpl, out_json=(out_dir / "plan1_audit_report.json"))
        A.print_summary(audit)
        dm, db = audit["drawings"]["midship"], audit["drawings"]["basic"]
        # P1.02 retention
        r_m, r_b = dm.get("A01_geometry_retention", {}).get("retention", 0), db.get("A01_geometry_retention", {}).get("retention", 0)
        chk("P1.02_geometry_retention", "原模板主窗口结构几何保留率 ≥95%（中横/基本）", r_m >= 0.95 and r_b >= 0.95,
            f"midship={r_m:.4f}, basic={r_b:.4f}")
        # P1.03 old ship
        ok = dm.get("A02_old_ship_residuals", {}).get("pass", False) and db.get("A02_old_ship_residuals", {}).get("pass", False)
        chk("P1.03_old_ship_residuals", "旧船残词/旧数值黑名单（DXF 全库 + PDF）== 0", ok, "see A02 details")
        # P1.04 AI/garble
        ok = dm.get("A03_ai_and_garble", {}).get("pass", False) and db.get("A03_ai_and_garble", {}).get("pass", False)
        chk("P1.04_ai_and_garble", "AI 废话/代码词/乱码/缺字方框 == 0", ok, "see A03 details")
        # P1.05 text & bounds
        key = "A04_text_and_bounds"
        ok = all(dm.get(key, {}).get("pass", False) for _ in (0,)) and db.get(key, {}).get("pass", False)
        chk("P1.05_text_and_bounds", "文字互压/压框/越界/非图框几何越框 == 0", ok,
            f"mid_ov={len(dm[key]['text_overlaps_nonexempt'])} basic_ov={len(db[key]['text_overlaps_nonexempt'])} cross={len(dm[key]['text_crossing_frame_lines'])+len(db[key]['text_crossing_frame_lines'])}")
        # P1.06 key tokens
        ok = dm.get("A05_ccs2026_consistency", {}).get("pass", False) and db.get("A05_ccs2026_consistency", {}).get("pass", False)
        chk("P1.06_ccs2026_key_tokens", "CCS 2026 关键规格/板厚/模数 token 全部命中", ok,
            f"miss_mid={list(dm.get('A05_ccs2026_consistency', {}).get('missing_in_dxf', {}).keys())} miss_basic={list(db.get('A05_ccs2026_consistency', {}).get('missing_in_dxf', {}).keys())}")
        # P1.07 unit errors
        uh = dm.get("A06_unit_errors", {}).get("hits", []) + db.get("A06_unit_errors", {}).get("hits", [])
        chk("P1.07_unit_regex", "单位笔误正则巡检（如 BL+5.13 mm）== 0", not uh, f"hits={uh[:4]}")
        # P1.08 dim collision
        dc = dm.get("A07_dimension_text_collision", {}).get("close_pairs", []) + db.get("A07_dimension_text_collision", {}).get("close_pairs", [])
        chk("P1.08_dimension_collision", "DIMENSION 尺寸块文字异常重叠/同点 == 0", not dc, f"close_pairs={dc[:3]}")
        # P1.09 title scale & forbidden
        ok = dm.get("A08_title_scale_and_forbidden", {}).get("pass", False) and db.get("A08_title_scale_and_forbidden", {}).get("pass", False)
        chk("P1.09_title_scale", "标题栏比例正确（中横 1:60 / 基本 1:80）且无指定禁写文字", ok,
            f"must_mid={cfg['drawings']['midship']['audit'].get('must_contain')} must_basic={cfg['drawings']['basic']['audit'].get('must_contain')}")
        # P1.10 crops + checklist
        crop_dir.mkdir(parents=True, exist_ok=True)
        crops_out, ok_crops = [], True
        for kind in ("midship", "basic"):
            sh = cfg["drawings"][kind]["sheet"]
            pdf = out_dir / sh["pdf_name"]
            for name, box, dpi in cfg["drawings"][kind].get("review_crops", []):
                rec = crop_pdf(pdf, box, dpi, crop_dir / f"{name}.png")
                rec["kind"] = kind
                rec["ok"] = Path(rec["path"]).exists() and Path(rec["path"]).stat().st_size > 4000
                ok_crops &= rec["ok"]
                crops_out.append(rec)
        checklist = {"schema": "plan1_visual_checklist.v1",
                     "manual_visual_review_required": True,
                     "note": "自动门禁无法替代人眼；请在 300 DPI 特写下核对以下条目（DIMENSION 矢量文字如 308.5/R200 不被 PDF 文本抽取，必须目检）",
                     "items": MANUAL_CHECKS, "crops": crops_out}
        (crop_dir / "plan1_visual_checklist.json").write_text(json.dumps(checklist, ensure_ascii=False, indent=1), encoding="utf-8")
        chk("P1.10_review_crops_checklist", "高分辨率局部放大切片与人工目视复核清单已生成", ok_crops and len(crops_out) > 0,
            f"crops={len(crops_out)} dir={crop_dir}")
    except Exception as exc:
        import traceback
        chk("P1.99_gate_exception", "门禁执行无异常", False, f"{exc}\n{traceback.format_exc()[-1200:]}")

    overall = all(c["pass"] for c in checks)
    report = {"schema": "ship-structure-studio.r3_plan1_report.v1",
              "generated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
              "gate": "R3P", "out_dir": str(out_dir), "overall_pass": overall,
              "summary": {"total": len(checks), "passed": sum(1 for c in checks if c["pass"]),
                          "failed": [c["id"] for c in checks if not c["pass"]]},
              "checks": checks}
    gate_out.parent.mkdir(parents=True, exist_ok=True)
    gate_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[r3_plan1_gate] overall_pass={overall} passed={report['summary']['passed']}/{len(checks)} -> {gate_out}")
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
