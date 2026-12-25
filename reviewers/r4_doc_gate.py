#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M4 门禁：三份正式计算书 DOCX+PDF 的 A4 幅面/页数、目录真实页码 0 误差、
页脚 PAGE 域、M1/M2 动态真值同步、嵌图完整性、禁用串/None 扫描，并渲染 12 张
150 DPI 排版抽检切片至 output/review_crops_m4/。输出 output/gates/r4_report.json。
"""
from __future__ import annotations

import io
import json
import math
import re
import sys
import traceback
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import docx
import pymupdf
from PIL import Image

import argparse

_CLI_AP = argparse.ArgumentParser(add_help=False)
_CLI_AP.add_argument("--workspace", default=None)
_CLI_AP.add_argument("--spec", default=None)
_CLI_AP.add_argument("--out-dir", default=None)
_CLI_AP.add_argument("--gate-out", default=None)
_CLI, _ = _CLI_AP.parse_known_args()

ROOT = Path(_CLI.workspace).resolve() if _CLI.workspace else Path.cwd()
OUT = Path(_CLI.out_dir).resolve() if _CLI.out_dir else (ROOT / "output")
CROPS = OUT / "review_crops_m4"
GATE = Path(_CLI.gate_out).resolve() if _CLI.gate_out else (OUT / "gates" / "r4_report.json")
_SPEC_PATH = Path(_CLI.spec).resolve() if _CLI.spec else (ROOT / "work" / "ndh282_spec.json")

DOC_DEFS = [
    {
        "key": "design1",
        "label": "《船舶结构设计1》大作业计算书",
        "stem": "《船舶结构设计1》大作业计算书-宁东湖282",
        "min_pages": 8,
        "min_docx": 50 * 1024,
        "min_pdf": 100 * 1024,
        "min_images": 3,
    },
    {
        "key": "structure",
        "label": "《结构规范计算书》",
        "stem": "《结构规范计算书》-宁东湖282",
        "min_pages": 18,
        "min_docx": 50 * 1024,
        "min_pdf": 100 * 1024,
        "min_images": 2,
    },
    {
        "key": "modulus",
        "label": "《总纵强度计算书》",
        "stem": "《总纵强度计算书》-宁东湖282",
        "min_pages": 8,
        "min_docx": 50 * 1024,
        "min_pdf": 100 * 1024,
        "min_images": 2,
    },
]

CHECKS: List[Dict] = []


def chk(cid: str, desc: str, ok: bool, detail: str = "", values: Optional[Dict] = None) -> bool:
    rec = {"id": cid, "desc": desc, "pass": bool(ok), "detail": detail}
    if values is not None:
        rec["values"] = values
    CHECKS.append(rec)
    return bool(ok)


def norm(s: str) -> str:
    return re.sub(r"\s+", "", str(s).replace("\u00a0", " "))


def docx_full_text(path: Path) -> Tuple[str, docx.Document]:
    d = docx.Document(str(path))
    parts: List[str] = []
    for p in d.paragraphs:
        parts.append(p.text)
    for t in d.tables:
        for row in t.rows:
            parts.append(" | ".join(c.text for c in row.cells))
    for sec in d.sections:
        for hf in (sec.header, sec.footer, sec.first_page_header, sec.first_page_footer):
            for p in hf.paragraphs:
                parts.append(p.text)
    return "\n".join(parts), d


def pdf_open_text(path: Path):
    doc = pymupdf.open(str(path))
    return doc, [pg.get_text() for pg in doc]


def cluster_lines(page, tol: float = 5.0):
    words = [(w[0], (w[1] + w[3]) / 2.0, w[4]) for w in page.get_text("words")]
    words.sort(key=lambda t: t[1])
    groups = []
    for x, y, t in words:
        if not groups or abs(y - groups[-1][0]) > tol:
            groups.append([y, [(x, t)]])
        else:
            groups[-1][0] = (groups[-1][0] + y) / 2.0
            groups[-1][1].append((x, t))
    lines = []
    for y, items in groups:
        items.sort(key=lambda t: t[0])
        lines.append((y, [t for _, t in items]))
    return lines


def find_toc_pages(texts: List[str]) -> List[int]:
    out = []
    for i in range(min(5, len(texts))):
        nt = norm(texts[i])
        if "目录" in nt[:40]:
            out.append(i)
    return out


def parse_toc_rows(pdf_doc, entries, toc_pages):
    rows = []
    raw_lines = []
    for pi in toc_pages:
        for y, toks in cluster_lines(pdf_doc[pi]):
            if not toks:
                continue
            line = " ".join(toks)
            raw_lines.append((pi, line))
            line_clean = re.sub(r"[·…•\.]{2,}", " ", line).strip()
            m_pg = re.match(r"^(.*?)\s+(\d{1,3})$", line_clean)
            if m_pg:
                title_txt = m_pg.group(1).strip()
                rows.append({"page": int(m_pg.group(2)), "title": title_txt, "nt": norm(title_txt), "toc_page": pi + 1})
    parsed = {}
    missing = []
    for ent in entries:
        nt = norm(ent["title"])
        hit = None
        for r in rows:
            if r["nt"] == nt:
                hit = r
                break
        if hit is None:
            for r in rows:
                if nt and nt in r["nt"] and abs(len(r["nt"]) - len(nt)) <= 6:
                    hit = r
                    break
        if hit is None:
            missing.append(ent["title"])
        else:
            parsed[ent["title"]] = hit["page"]
    return parsed, missing, raw_lines


def heading_pages(pdf_texts, entries, body_start):
    norm_pages = [norm(t) for t in pdf_texts]
    out = {}
    missing = []
    for ent in entries:
        nt = norm(ent["title"])
        found = None
        for pi in range(body_start, len(pdf_texts)):
            if nt in norm_pages[pi]:
                found = pi + 1
                break
        if found is None:
            missing.append(ent["title"])
        else:
            out[ent["title"]] = found
    return out, missing


def find_page_with(pdf_doc, needle: str, start: int = 0) -> Optional[int]:
    nn = norm(needle)
    for i in range(start, len(pdf_doc)):
        if nn in norm(pdf_doc[i].get_text()):
            return i
    return None


def main() -> int:
    try:
        D1 = json.load(open(OUT / "design1_results.json", encoding="utf-8"))
        D2 = json.load(open(OUT / "design2_results.json", encoding="utf-8"))
        S = json.load(open(OUT / "structure_components_2026.json", encoding="utf-8"))
        SPEC = json.load(open(_SPEC_PATH, encoding="utf-8"))
        docs_info = {}
        rows_dispatch = []
        pdf_docs = {}
        docx_texts = {}
        pdf_texts_all = {}

        # ---------- R4.01 文件、DOCX/PDF 体积、A4 全页与页数 ----------
        file_problems = []
        page_info = {}
        for cfg in DOC_DEFS:
            k, stem = cfg["key"], cfg["stem"]
            dx = OUT / (stem + ".docx")
            pf = OUT / (stem + ".pdf")
            side = OUT / (stem + ".toc.json")
            ok_files = dx.exists() and dx.stat().st_size > cfg["min_docx"] and pf.exists() and pf.stat().st_size > cfg["min_pdf"] and side.exists()
            if not ok_files:
                file_problems.append(f"{k}:missing_or_small(docx={dx.exists()},{pf.exists()},{side.exists()})")
            d_text, d_obj = docx_full_text(dx) if dx.exists() else ("", None)
            docx_texts[k] = d_text
            if pf.exists():
                pdoc, ptexts = pdf_open_text(pf)
                pdf_docs[k] = pdoc
                pdf_texts_all[k] = ptexts
                n_pages = len(pdoc)
                # 核对每页 A4 竖放 210×297±2 mm
                bad_a4 = []
                for i, pg in enumerate(pdoc):
                    wmm = pg.rect.width / 72.0 * 25.4
                    hmm = pg.rect.height / 72.0 * 25.4
                    if abs(wmm - 210.0) > 2.0 or abs(hmm - 297.0) > 2.0:
                        if len(bad_a4) < 5:
                            bad_a4.append([i + 1, round(wmm, 2), round(hmm, 2)])
                if n_pages < cfg["min_pages"]:
                    file_problems.append(f"{k}:pages={n_pages}<{cfg['min_pages']}")
                if bad_a4:
                    file_problems.append(f"{k}:a4_bad={bad_a4}")
                # DOCX section 页面宽高
                sec = d_obj.sections[0] if d_obj is not None else None
                page_info[k] = {
                    "pages": n_pages, "docx_bytes": dx.stat().st_size, "pdf_bytes": pf.stat().st_size,
                    "sizes_mm": [round(pdoc[0].rect.width / 72.0 * 25.4, 2), round(pdoc[0].rect.height / 72.0 * 25.4, 2)],
                    "bad_a4": bad_a4,
                    "docx_page_mm": [round(sec.page_width.cm * 10.0, 1), round(sec.page_height.cm * 10.0, 1)] if sec else None,
                }
            else:
                page_info[k] = {"pages": 0, "docx_bytes": dx.stat().st_size if dx.exists() else 0, "pdf_bytes": 0}
        chk("R4.01_files_and_a4", "6个DOCX/PDF文件存在且体积达标（DOCX>50KB、PDF>100KB）；全部页面为标准A4竖放210×297±2mm；页数设计1≥8、结构≥18、总纵≥8",
            len(file_problems) == 0,
            f"problems={file_problems}; pages={ {k: v.get('pages') for k, v in page_info.items()} }",
            {"files": page_info, "problems": file_problems})

        # ---------- R4.02 目录真实页码逐条核对 + 页脚 PAGE 域 ----------
        toc_detail = {}
        toc_problems = []
        for cfg in DOC_DEFS:
            k = cfg["key"]
            side = json.load(open(OUT / (cfg["stem"] + ".toc.json"), encoding="utf-8"))
            entries = side["entries"]
            if k not in pdf_docs:
                toc_problems.append(f"{k}:no_pdf")
                continue
            pdoc, ptexts = pdf_docs[k], pdf_texts_all[k]
            toc_pages = find_toc_pages(ptexts)
            if not toc_pages:
                toc_problems.append(f"{k}:toc_page_not_found")
                toc_detail[k] = {"entries": len(entries), "toc_pages": [], "mismatch": ["no_toc"]}
                continue
            parsed, missing_toc, raw_lines = parse_toc_rows(pdoc, entries, toc_pages)
            body_start = max(toc_pages) + 1
            actual, missing_act = heading_pages(ptexts, entries, body_start)
            mismatch = []
            max_dev = 0
            for ent in entries:
                t = ent["title"]
                tp = parsed.get(t)
                ap = actual.get(t)
                if tp is None or ap is None:
                    mismatch.append({"title": t, "toc": tp, "actual": ap})
                else:
                    dev = abs(tp - ap)
                    max_dev = max(max_dev, dev)
                    if dev != 0:
                        mismatch.append({"title": t, "toc": tp, "actual": ap})
            all_one = all(parsed.get(e["title"]) == 1 for e in entries) if entries else True
            toc_raw = "\n".join(ptexts[i] for i in toc_pages)
            placeholder_hit = ("··" in toc_raw) or ("??" in toc_raw) or bool(re.search(r"\bXX\b", toc_raw)) or bool(re.search(r"\b00\b", toc_raw))
            # 页脚 PAGE 域真实页码
            footer_bad = []
            for i in range(1, len(pdoc)):
                m = re.search(r"第\s*(\d+)\s*页", ptexts[i])
                if not m or int(m.group(1)) != i + 1:
                    footer_bad.append([i + 1, m.group(0) if m else "NO_FOOTER"])
            footer_xml = ""
            if k in [c["key"] for c in DOC_DEFS]:
                d_obj = docx.Document(str(OUT / (cfg["stem"] + ".docx")))
                footer_xml = d_obj.sections[0].footer._element.xml
            has_page_field = ("PAGE" in footer_xml) and ("fldChar" in footer_xml or "fldSimple" in footer_xml)
            side_pages_ok = all(ent.get("page") == actual.get(ent["title"]) for ent in entries)
            ok_doc = (not missing_toc and not missing_act and not mismatch and not all_one and not placeholder_hit
                      and not footer_bad and has_page_field and side_pages_ok and len(entries) > 0)
            if not ok_doc:
                toc_problems.append(f"{k}: missing_toc={len(missing_toc)}, missing_act={len(missing_act)}, mismatch={len(mismatch)}, footer_bad={len(footer_bad)}, field={has_page_field}, placeholder={placeholder_hit}")
            toc_detail[k] = {
                "entries": len(entries), "toc_pages": [i + 1 for i in toc_pages], "body_start_page": body_start + 1,
                "parsed_rows": len(parsed), "actual_pages": [actual.get(e["title"]) for e in entries],
                "toc_pages_values": [parsed.get(e["title"]) for e in entries], "max_dev": max_dev,
                "missing_toc": missing_toc, "missing_actual": missing_act, "mismatch": mismatch[:8],
                "placeholder_hit": placeholder_hit, "all_one": all_one,
                "footer_bad": footer_bad[:5], "has_page_field": has_page_field, "sidecar_ok": side_pages_ok,
            }
        chk("R4.02_toc_exact_pages", "独立解析3份最终PDF目录页全部条目与页码，与正文标题实际所在页逐条核对100%为0偏差；页脚PAGE域实测页码=PDF页序；无占位符/漏配",
            len(toc_problems) == 0,
            f"problems={toc_problems}; summary={ {k: (v.get('entries'), v.get('max_dev'), v.get('has_page_field')) for k, v in toc_detail.items()} }",
            {"per_doc": toc_detail, "problems": toc_problems})

        # ---------- R4.03 与 M1/M2 JSON 真值一致 ----------
        all_docx = "\n".join(docx_texts.values())
        all_pdf = "\n".join("\n".join(v) for v in pdf_texts_all.values())
        def f2(v): return f"{float(v):.2f}"
        def f3(v): return f"{float(v):.3f}"
        m_s = float(D1["static_equilibrium"]["load"]["extremes"]["M_kNm"]["max_abs"]["value"])
        n_s = float(D1["static_equilibrium"]["load"]["extremes"]["N_kN"]["max_abs"]["value"])
        total_w = float(D1["inputs_lock"]["loading_departure_A"]["total_weight_t"])
        W0 = float(D2["parameters"]["W0"])
        I0 = float(D2["parameters"]["I0"])
        Mw = float(D2["parameters"]["Mw_CCS"])
        A = float(D2["section"]["A_total_cm2"])
        zn = float(D2["section"]["z_n_m"])
        I = float(D2["section"]["I_total_cm2m2"])
        VD = float(D2["section"]["VD_m"])
        Wb = float(D2["section"]["W_bottom_cm2m"])
        Wd = float(D2["section"]["W_deck_VD_cm2m"])
        st = D2["stress"]["static"]
        vy = D2["stress"]["voyage"]
        shs = D2["stress"]["shear_static"]
        shv = D2["stress"]["shear_voyage"]
        h_inner = float(D2["design_geometry"]["h_inner_bottom_m"])
        p30 = {c["id"]: c for c in S["components"]}["P30_solid_floor"]
        shear_A = float(p30["extra"]["shear_area"]["A_actual_cm2"])
        shear_req = float(p30["extra"]["shear_area"]["A_req_cm2"])
        sum_t = float(shs["sum_t_mm"])
        b01 = D2["buckling"][0]
        expected = [
            f3(total_w), f2(m_s), f2(n_s), f2(W0), f2(I0), f2(Mw), f"{h_inner:.3f}",
            f2(A), f"{zn:.3f}", f2(I), f"{VD:.3f}", f"{Wb:.1f}", f"{Wd:.1f}",
            f2(st["sigma_deck_VD_MPa"]), f2(vy["sigma_deck_VD_MPa"]),
            f2(shs["tau_max_MPa"]), f2(shv["tau_max_MPa"]),
            f2(b01["sigma_comp_MPa"]), f2(b01["governing_allow_MPa"]),
            f"{shear_A:.1f}", f"{sum_t:.1f}",
            "L110×70×7", "L125×80×7", "L125×80×8", "T275×8+140×8", "Φ168×7", "Fr46", str(S["meta"]["component_count"]),
        ]
        missing_docx = [t for t in expected if t not in all_docx]
        missing_pdf = [t for t in expected if t not in all_pdf]
        # 105 项全量构件必须在“专章计算表 + 第9章总表”中至少出现 2 次（防专章表漏行/空表）
        id_multi_missing = [c["id"] for c in S["components"] if all_docx.count(c["name"]) < 2]
        ok_json = (not missing_docx and not missing_pdf and not id_multi_missing
                   and int(S["meta"]["component_count"]) == 105 and int(S["meta"]["pass_count"]) == 105
                   and bool(D2["closure"]["overall_pass"]))
        chk("R4.03_json_consistency", "3份PDF与DOCX全文校验M1/M2关键真值 token 100%一致（含 2138.860、-34227.77、W0/I0、Mw、VD、应力、屈曲允许值、型材名、105等动态值）",
            ok_json,
            f"missing_docx={missing_docx}; missing_pdf={missing_pdf}; comp_count={S['meta']['component_count']}/{S['meta']['pass_count']}; id_min2_missing={id_multi_missing[:8]}; closure={D2['closure']['overall_pass']}",
            {"expected_tokens": expected, "missing_docx": missing_docx, "missing_pdf": missing_pdf,
             "component_ids_min2_missing": id_multi_missing,
             "m2_meta": {"component_count": S["meta"]["component_count"], "pass_count": S["meta"]["pass_count"]}})

        # ---------- R4.04 嵌图完整 ----------
        img_info = {}
        img_problems = []
        for cfg in DOC_DEFS:
            k, stem = cfg["key"], cfg["stem"]
            dx = OUT / (stem + ".docx")
            pf = OUT / (stem + ".pdf")
            n_docx_img = 0
            media_ok = 0
            media_n = 0
            media_details = []
            try:
                with zipfile.ZipFile(dx) as z:
                    media = [n for n in z.namelist() if n.startswith("word/media/")]
                    media_n = len(media)
                    for n in media:
                        try:
                            data = z.read(n)
                            im = Image.open(io.BytesIO(data))
                            im.verify()
                            media_ok += 1
                            media_details.append([n, len(data), im.size])
                        except Exception as e:
                            media_details.append([n, 0, str(e)])
                d_obj = docx.Document(str(dx))
                n_docx_img = len(d_obj.inline_shapes)
            except Exception as e:
                img_problems.append(f"{k}:docx_img_error={e}")
            pdf_img_count = 0
            pdf_pages_with_img = []
            if pf.exists():
                pdoc = pymupdf.open(str(pf))
                xrefs = set()
                for i, pg in enumerate(pdoc):
                    imgs = pg.get_images(full=True)
                    if imgs:
                        pdf_pages_with_img.append(i + 1)
                        for im in imgs:
                            xrefs.add(im[0])
                pdf_img_count = len(xrefs)
            ok_im = (n_docx_img >= cfg["min_images"] and media_n >= cfg["min_images"] and media_ok == media_n
                     and pdf_img_count >= cfg["min_images"])
            if not ok_im:
                img_problems.append(f"{k}:inline={n_docx_img},media={media_ok}/{media_n},pdf_xref={pdf_img_count}")
            img_info[k] = {"inline_shapes": n_docx_img, "media_files": media_n, "media_ok": media_ok,
                           "pdf_image_xrefs": pdf_img_count, "pdf_pages_with_img": pdf_pages_with_img,
                           "min_required": cfg["min_images"], "media_details": media_details}
        chk("R4.04_images_embedded", "3份DOCX嵌图数达标（设计1≥3、结构≥2、总纵≥2）；media图像可被PIL解码无破损；最终PDF渲染页确有位图图像",
            len(img_problems) == 0, f"problems={img_problems}; info={ {k: (v['inline_shapes'], v['pdf_image_xrefs']) for k, v in img_info.items()} }",
            {"per_doc": img_info, "problems": img_problems})

        # ---------- R4.05 禁用串/None 扫描 + 正确术语/假设关键词 ----------
        forbidden = ["\u90a6\u7ed2", "HH4675", "HH40023", "HH4612", "94.60", "118.6", "[14a", "[14b", "[18a",
                     "FB90×5", "FB90x5", "84cm²", "84cm2", "zT=6.13", "之和48mm", "Worker", "DeepSeek",
                     "TODO", "待补充", "None", "cm?"]
        hits_docx = {p: all_docx.count(p) for p in forbidden if all_docx.count(p)}
        hits_pdf = {p: all_pdf.count(p) for p in forbidden if all_pdf.count(p)}
        required_terms = ["邦戎曲线", "ReH=235", "0.65", "700", "450", "31.2", "Fr46", "护舷材", "440", "3.5", "双桨"]
        miss_docx = [t for t in required_terms if t not in all_docx]
        miss_pdf = [t for t in required_terms if t not in all_pdf]
        # 28 条工程假设须以规范中文类别名完整出现在计算书2的假设清单表（DOCX/PDF）
        req_assump_cn = [
            "材料性能", "散货特性", "双层底高度", "货舱总长", "舷侧肋骨跨距", "舷侧纵桁",
            "舱口围板", "舱口端横梁", "舷舱横舱壁", "机舱单底", "机舱支柱", "主机基座",
            "首柱与舵托", "双桨尾轴局部加强", "两层甲板室", "护舷材设置", "混合骨架式",
            "剖面计入范围", "板厚圆整与梯度", "型材倒角钢方向", "统一术语", "总纵剖面范围",
            "等效甲板距规定", "弯矩符号约定", "波浪外力与剪力系数", "静矩与腹板厚度和",
            "屈曲腐蚀折减与包络", "电子表格动态校核",
        ]
        st_docx_n = norm(docx_texts.get("structure", ""))
        st_pdf_n = norm("\n".join(pdf_texts_all.get("structure", [])))
        miss_assump_docx = [k for k in req_assump_cn if k not in st_docx_n]
        miss_assump_pdf = [k for k in req_assump_cn if k not in st_pdf_n]
        ok_forb = (not hits_docx and not hits_pdf and not miss_docx and not miss_pdf
                   and len(req_assump_cn) == 28 and not miss_assump_docx and not miss_assump_pdf)
        chk("R4.05_forbidden_and_none_scan", "3份DOCX与3份PDF全文禁用词/错别字/旧串数/Worker/DeepSeek/TODO/None/cm? 次数全为0；正确术语“邦戎曲线”与28条假设清单关键项齐全；计算书2假设表28个规范中文类别全命中",
            ok_forb,
            f"hits_docx={hits_docx}; hits_pdf={hits_pdf}; miss_terms_docx={miss_docx}; miss_terms_pdf={miss_pdf}; assump_cn={len(req_assump_cn)}, miss_assump_docx={miss_assump_docx}, miss_assump_pdf={miss_assump_pdf}",
            {"forbidden": forbidden, "hits_docx": hits_docx, "hits_pdf": hits_pdf,
             "required_terms": required_terms, "miss_terms_docx": miss_docx, "miss_terms_pdf": miss_pdf,
             "assumption_categories_cn": req_assump_cn, "miss_assump_docx": miss_assump_docx,
             "miss_assump_pdf": miss_assump_pdf})

        # ---------- R4.06 12 张 150 DPI 排版抽检切片 ----------
        CROPS.mkdir(parents=True, exist_ok=True)
        crop_plan = []
        # 每份 4 张：封面、目录、关键复杂表格页、典型嵌图页
        plan_specs = [
            ("design1", "cover", None), ("design1", "toc", None),
            ("design1", "table", "表4-1"), ("design1", "figure", "图5-1"),
            ("structure", "cover", None), ("structure", "toc", None),
            ("structure", "table", "表9-2"), ("structure", "figure", "图6-1"),
            ("modulus", "cover", None), ("modulus", "toc", None),
            ("modulus", "table", "表2-1"), ("modulus", "figure", "图1-1"),
        ]
        crop_results = []
        crop_errors = []
        for key, kind, needle in plan_specs:
            cfg = next(c for c in DOC_DEFS if c["key"] == key)
            pf = OUT / (cfg["stem"] + ".pdf")
            pdoc = pdf_docs.get(key)
            if pdoc is None:
                crop_errors.append(f"{key}:{kind}:no_pdf")
                continue
            if kind == "cover":
                pg_idx = 0
            elif kind == "toc":
                tps = find_toc_pages(pdf_texts_all[key])
                pg_idx = tps[0] if tps else 1
            elif kind == "table":
                pg_idx = find_page_with(pdoc, needle)
                if pg_idx is None:
                    crop_errors.append(f"{key}:table_not_found:{needle}")
                    continue
            else:
                pg_idx = find_page_with(pdoc, needle)
                if pg_idx is None:
                    crop_errors.append(f"{key}:figure_caption_not_found:{needle}")
                    continue
                if not pdoc[pg_idx].get_images(full=True):
                    # 回退到第一张含位图的页
                    found = None
                    for i in range(len(pdoc)):
                        if pdoc[i].get_images(full=True):
                            found = i
                            break
                    if found is not None:
                        pg_idx = found
            name = f"{key}_{kind}.png"
            try:
                pix = pdoc[pg_idx].get_pixmap(dpi=150, alpha=False)
                out = CROPS / name
                pix.save(str(out))
                rec = {"name": name, "doc": key, "kind": kind, "page": pg_idx + 1,
                       "width": pix.width, "height": pix.height, "dpi": 150,
                       "bytes": out.stat().st_size if out.exists() else 0,
                       "caption_hint": needle}
                crop_results.append(rec)
                if rec["bytes"] < 30000 or pix.width < 800 or pix.height < 1000:
                    crop_errors.append(f"{name}:small({rec['bytes']},{pix.width}x{pix.height})")
            except Exception as e:
                crop_errors.append(f"{name}:{e}")
        expected_names = [f"{k}_{kind}.png" for k, kind, _ in plan_specs]
        existing = sorted(p.name for p in CROPS.glob("*.png"))
        ok_crops = (len(crop_results) == 12 and not crop_errors
                    and all(n in existing for n in expected_names))
        chk("R4.06_review_crops_m4", "从3份最终PDF以150 DPI渲染12张排版抽检切片至output/review_crops_m4/（每份：封面/目录/关键复杂表格页/典型嵌图页各1张，均清晰非空）",
            ok_crops,
            f"count={len(crop_results)}/12; errors={crop_errors[:5]}; sample={[(c['name'], c['page'], c['width'], c['height'], c['bytes']) for c in crop_results[:4]]}",
            {"crops": crop_results, "expected_names": expected_names, "errors": crop_errors})

        # ---------- R4.07 代码痕迹/科学计数法/题注与列头专项扫描 ----------
        code_forbidden = [
            ".json", "design1_results", "design2_results", "structure_components", "ndh282_spec",
            "assumptions_ledger", "profiles_db", "r2_structure_gate",
            "Tf_axis_m", "Ta_axis_m", "mean_axis_draft_m", "axis_trim_m", "V_main_0_20_m3",
            "V_tail_overhang_m3", "V_total_molded_m3", "disp_mass_with_k_t", "disp_err_pct",
            "Xb_mid_m", "xb_from_AP_m", "xb_err_pct_L", "with_camber", "converged_tight_tol",
            "n_points_checked", "i_local", "I_parallel", "I_contrib", "overall_pass",
            "all_components_pass", "M1 审定", "M2 审定", "M1 外力", "。。",
            "qty_basis", "full_ship", "M_voyage", "tau_max", "plate_width_mm", "clamp(",
            "Excel", "Python", "契约",
        ]
        leaks = {}
        leak_problems = []
        for cfg in DOC_DEFS:
            k = cfg["key"]
            tx_d = docx_texts.get(k, "")
            tx_p = "\n".join(pdf_texts_all.get(k, []))
            hd = {t: tx_d.count(t) for t in code_forbidden if tx_d.count(t)}
            hp = {t: tx_p.count(t) for t in code_forbidden if tx_p.count(t)}
            m12_d = re.findall(r"(?<![A-Za-z0-9_])M[12](?![0-9])", tx_d)
            m12_p = re.findall(r"(?<![A-Za-z0-9_])M[12](?![0-9])", tx_p)
            sci_d = re.findall(r"\d(?:\.\d+)?[eE][-+]\d+", tx_d)
            sci_p = re.findall(r"\d(?:\.\d+)?[eE][-+]\d+", tx_p)
            bare_d = re.findall(r"(?<![A-Za-z0-9])(?:cm|m)[234](?![0-9A-Za-z])", tx_d)
            bare_p = re.findall(r"(?<![A-Za-z0-9])(?:cm|m)[234](?![0-9A-Za-z])", tx_p)
            leaks[k] = {"docx_forbidden": hd, "pdf_forbidden": hp,
                        "docx_M1M2": len(m12_d), "pdf_M1M2": len(m12_p),
                        "docx_sci": sci_d[:8], "pdf_sci": sci_p[:8],
                        "docx_bare_unit": bare_d[:8], "pdf_bare_unit": bare_p[:8]}
            if hd or hp:
                leak_problems.append(f"{k}:forbidden docx={hd} pdf={hp}")
            if m12_d or m12_p:
                leak_problems.append(f"{k}:M1/M2残留 docx={len(m12_d)} pdf={len(m12_p)}")
            if sci_d or sci_p:
                leak_problems.append(f"{k}:科学计数法 docx={sci_d[:3]} pdf={sci_p[:3]}")
            if bare_d or bare_p:
                leak_problems.append(f"{k}:单位未上标 docx={bare_d[:3]} pdf={bare_p[:3]}")

        # 三份封面“计算依据”正式表述
        cover_req = {
            "design1": "4194G 型线图、总布置图及静水力/稳性资料",
            "structure": "CCS《钢质内河船舶建造规范》（2026）及全船布置参数",
            "modulus": "《船舶结构设计1》总纵外力计算与《结构规范计算书》构件选型",
        }
        cover_missing = []
        for k, s in cover_req.items():
            if norm(s) not in norm(docx_texts.get(k, "")):
                cover_missing.append(f"{k}:{s}")
        if cover_missing:
            leak_problems.append(f"cover_missing={cover_missing}")

        # 全部 表X-Y / 图X-Y 题注必须含非空中文标题，且 DOCX 题注与 PDF 归一化文本一一对应
        cap_re = re.compile(r"^((?:表|图)\s*[0-9A-Z]+[-–][0-9]+)\s*(.*)$")
        cap_counts = {}
        for cfg in DOC_DEFS:
            k, stem = cfg["key"], cfg["stem"]
            d_obj = docx.Document(str(OUT / (stem + ".docx")))
            caps = []
            for p in d_obj.paragraphs:
                s = p.text.strip()
                m = cap_re.match(s)
                if not m:
                    continue
                rest = m.group(2).strip()
                if not re.search(r"[\u4e00-\u9fff]{2,}", rest):
                    leak_problems.append(f"{k}:题注缺中文标题:{s[:48]}")
                caps.append(s)
            if not caps:
                leak_problems.append(f"{k}:no_captions")
            pdf_norm = norm("\n".join(pdf_texts_all.get(k, [])))
            for c in caps:
                if norm(c) not in pdf_norm:
                    leak_problems.append(f"{k}:PDF缺题注:{c[:48]}")
            pdf_cap_lines = 0
            for pi, tx in enumerate(pdf_texts_all.get(k, [])):
                for line in tx.splitlines():
                    line = line.strip()
                    m = cap_re.match(line)
                    if not m:
                        continue
                    pdf_cap_lines += 1
                    rest = m.group(2).strip()
                    if not re.search(r"[\u4e00-\u9fff]{2,}", rest):
                        leak_problems.append(f"{k}:PDF题注行无标题:p{pi + 1}:{line[:48]}")
            cap_counts[k] = {"docx_captions": len(caps), "pdf_caption_lines": pdf_cap_lines}

        # 计算书1 表4-1/4-2 列头纠错与精确表题；计算书1 表4-3 中文项名；计算书2/3 关键表题
        d1_docx = docx_texts.get("design1", "")
        d1_pdf = "\n".join(pdf_texts_all.get("design1", []))
        bad_headers = ["ΔTf (m)", "ΔTa (m)", "Tf (m)ΔTa", "ΔTf", "ΔTa"]
        bad_hdr_docx = [h for h in bad_headers if h in d1_docx]
        bad_hdr_pdf = [h for h in bad_headers if h in d1_pdf]
        if bad_hdr_docx or bad_hdr_pdf:
            leak_problems.append(f"design1:错列头残留 docx={bad_hdr_docx} pdf={bad_hdr_pdf}")
        req_headers = ["修正前 Tf (m)", "修正前 Ta (m)", "修正后 Tf (m)", "修正后 Ta (m)"]
        miss_hdr_docx = [h for h in req_headers if norm(h) not in norm(d1_docx)]
        miss_hdr_pdf = [h for h in req_headers if norm(h) not in norm(d1_pdf)]
        if miss_hdr_docx or miss_hdr_pdf:
            leak_problems.append(f"design1:表4-1/4-2列头缺失 docx={miss_hdr_docx} pdf={miss_hdr_pdf}")
        req_titles = {
            "design1": ["表4-1 r=1.25 m 中拱工况麦卡尔法波浪平衡迭代过程",
                        "表4-2 r=1.25 m 中垂工况麦卡尔法波浪平衡迭代过程"],
            "structure": ["表1-1 船体结构设计主要工程假设与边界条件（28 项）"],
            "modulus": ["表2-1 全船中横剖面 19 项纵向连续构件几何要素计算表"],
        }
        miss_titles = {}
        for k, titles in req_titles.items():
            dn = norm(docx_texts.get(k, ""))
            pn = norm("\n".join(pdf_texts_all.get(k, [])))
            md = [t for t in titles if norm(t) not in dn]
            mp = [t for t in titles if norm(t) not in pn]
            if md or mp:
                miss_titles[k] = {"docx": md, "pdf": mp}
                leak_problems.append(f"{k}:精确表题缺失 docx={md} pdf={mp}")

        eq_labels = ["波轴艏吃水", "波轴艉吃水", "波轴平均吃水", "波轴纵倾值",
                     "0–20站型排水体积", "尾悬体排水体积", "总型排水体积",
                     "计入附体系数总排水量", "排水量闭合误差", "浮心距舯",
                     "浮心距尾垂线", "浮心位置误差"]
        eq_miss_docx = [s for s in eq_labels if norm(s) not in norm(d1_docx)]
        eq_miss_pdf = [s for s in eq_labels if norm(s) not in norm(d1_pdf)]
        if eq_miss_docx or eq_miss_pdf:
            leak_problems.append(f"design1:表4-3中文项名缺失 docx={eq_miss_docx} pdf={eq_miss_pdf}")

        mod_docx = docx_texts.get("modulus", "")
        mod_headers = ["局部惯性矩 i0 (cm²·m²)", "平行轴移轴项 (cm²·m²)", "总惯性矩贡献 (cm²·m²)"]
        mod_hdr_miss = [h for h in mod_headers if norm(h) not in norm(mod_docx)]
        if mod_hdr_miss:
            leak_problems.append(f"modulus:表2-1新列头缺失 docx={mod_hdr_miss}")

        ok_leaks = (len(leak_problems) == 0 and all(v["docx_captions"] > 0 for v in cap_counts.values()))
        chk("R4.07_no_code_leaks",
            "3份DOCX与PDF全文无JSON/Python文件名、英文变量与内部流水线代号（含M1/M2、。。、科学计数法、裸cm2/cm3/cm4）；三份封面计算依据为正式表述；全部表X-Y/图X-Y题注含非空中文标题且DOCX/PDF一致；表4-1/4-2列头为修正前/修正后Tf/Ta且无ΔTf/ΔTa；表4-3为12项中文工程项名；表2-1列头含局部惯性矩i0/平行轴移轴项/总惯性矩贡献",
            ok_leaks,
            f"problems={leak_problems[:8]}; caps={cap_counts}; leaks={ {k: v for k, v in leaks.items()} }",
            {"problems": leak_problems, "caption_counts": cap_counts, "leaks": leaks,
             "cover_required": cover_req, "required_titles": req_titles,
             "eq_labels": eq_labels, "eq_miss_docx": eq_miss_docx, "eq_miss_pdf": eq_miss_pdf,
             "required_headers_design1": req_headers, "modulus_headers": mod_headers,
             "modulus_header_missing": mod_hdr_miss})

    except Exception as exc:
        chk("R4.99_gate_exception", "门禁执行无异常", False, f"{exc}\n{traceback.format_exc()[-1600:]}")

    overall = all(c["pass"] for c in CHECKS) and len(CHECKS) > 0
    failures = [c["id"] for c in CHECKS if not c["pass"]]
    report = {
        "gate": "R4",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "overall_pass": overall,
        "summary": {"total_checks": len(CHECKS), "passed": len(CHECKS) - len(failures),
                    "failed": len(failures), "failures": failures},
        "checks": CHECKS,
    }
    GATE.parent.mkdir(parents=True, exist_ok=True)
    GATE.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[R4 GATE] {'PASS' if overall else 'FAIL'}  checks={len(CHECKS)} passed={len(CHECKS)-len(failures)} failed={len(failures)}")
    for c in CHECKS:
        print(f"  {'PASS' if c['pass'] else 'FAIL'} {c['id']} — {c['detail'][:320]}")
    print(f"report -> {GATE}")
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())
